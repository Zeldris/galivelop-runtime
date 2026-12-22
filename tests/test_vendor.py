import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from gvrun import __version__, vendor
from gvrun.errors import GvrunError

ROOT = Path(__file__).resolve().parent.parent


def codes(problems):
    return sorted((p["code"], p["params"].get("file")) for p in problems)


class VendorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dest = Path(self._tmp.name)

    def export(self):
        return vendor.export(self.dest, source="test@abc")

    def test_failed_swap_keeps_the_old_copy(self):
        self.export()
        target = self.dest / "gvrun"
        before = vendor.collect(target)
        real = Path.rename

        def flaky(self_, to):
            if self_.name.startswith(".gvrun.tmp-"):
                raise OSError("boom")
            return real(self_, to)
        with mock.patch.object(Path, "rename", flaky):
            with self.assertRaises(OSError) as cm:
                self.export()
        self.assertIn("boom", str(cm.exception))
        self.assertEqual(vendor.collect(target), before)
        self.assertEqual(vendor.verify(target), [])
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), ["gvrun"])

    def test_export_copies_the_package_and_writes_the_manifest(self):
        manifest = self.export()
        target = self.dest / "gvrun"
        self.assertEqual(manifest["version"], __version__)
        self.assertEqual(manifest["source"], "test@abc")
        self.assertEqual(manifest["files"], vendor.collect(target))
        self.assertEqual(manifest["files"], vendor.collect(vendor.PACKAGE))
        self.assertIn("vendor.py", manifest["files"])
        self.assertIn("locales/en.json", manifest["files"])
        self.assertEqual(json.loads((target / "VENDOR.json").read_text()), manifest)
        self.assertEqual(manifest["fingerprint"], vendor.fingerprint(manifest["files"]))
        self.assertEqual(vendor.verify(target), [])

    def test_the_copy_leaves_out_caches_and_the_manifest_is_not_fingerprinted(self):
        self.export()
        (self.dest / "gvrun" / "__pycache__").mkdir()
        (self.dest / "gvrun" / "__pycache__" / "x.pyc").write_bytes(b"x")
        self.assertEqual(vendor.verify(self.dest / "gvrun"), [])
        self.assertFalse(any("__pycache__" in n or n == "VENDOR.json" for n in vendor.collect(self.dest / "gvrun")))

    def test_the_fingerprint_is_stable_and_depends_on_names_and_contents(self):
        a = {"a.py": "1" * 64, "b.py": "2" * 64}
        self.assertEqual(vendor.fingerprint(a), vendor.fingerprint(dict(reversed(list(a.items())))))
        self.assertNotEqual(vendor.fingerprint(a), vendor.fingerprint({"a.py": "1" * 64, "c.py": "2" * 64}))
        self.assertNotEqual(vendor.fingerprint(a), vendor.fingerprint({"a.py": "2" * 64, "b.py": "1" * 64}))

    def test_a_changed_missing_and_extra_file_are_reported_by_name(self):
        self.export()
        t = self.dest / "gvrun"
        (t / "paths.py").write_text("# tampered\n")
        (t / "errors.py").unlink()
        (t / "new.py").write_text("x = 1\n")
        self.assertEqual(codes(vendor.verify(t)), [("vendor.changed", "paths.py"), ("vendor.extra", "new.py"),
                                                   ("vendor.missing", "errors.py")])

    def test_a_manifest_edited_to_hide_a_change_fails_its_own_fingerprint(self):
        self.export()
        t = self.dest / "gvrun"
        (t / "paths.py").write_text("# tampered\n")
        manifest = json.loads((t / "VENDOR.json").read_text())
        manifest["files"]["paths.py"] = vendor.collect(t)["paths.py"]
        (t / "VENDOR.json").write_text(json.dumps(manifest))
        self.assertEqual(codes(vendor.verify(t)), [("vendor.fingerprint", None)])

    def test_a_pinned_fingerprint_must_match_the_copy(self):
        manifest = self.export()
        t = self.dest / "gvrun"
        self.assertEqual(vendor.verify(t, pinned=manifest["fingerprint"]), [])
        found = vendor.verify(t, pinned="0" * 64)
        self.assertEqual(codes(found), [("vendor.pinned", None)])
        self.assertEqual(found[0]["params"], {"expected": "0" * 64, "found": manifest["fingerprint"]})

    def test_a_missing_or_broken_manifest_is_one_problem_and_nothing_else(self):
        t = self.dest / "gvrun"
        t.mkdir()
        self.assertEqual(codes(vendor.verify(t)), [("vendor.no_manifest", None)])
        for bad in ("not json", "[]", json.dumps({"schema": "other/0", "files": {}}),
                    json.dumps({"schema": vendor.SCHEMA, "files": {"a.py": 3}})):
            (t / "VENDOR.json").write_text(bad)
            self.assertEqual(codes(vendor.verify(t)), [("vendor.bad_manifest", None)], bad)

    def test_a_manifest_nested_too_deep_is_bad_manifest(self):
        t = self.dest / "gvrun"
        t.mkdir()
        (t / "VENDOR.json").write_text("[" * 100000)
        self.assertEqual(codes(vendor.verify(t)), [("vendor.bad_manifest", None)])

    def test_an_unreadable_py_is_a_controlled_error(self):
        self.export()
        t = self.dest / "gvrun"
        real = Path.read_bytes

        def read_bytes(path):
            if path.name == "paths.py":
                raise PermissionError("denied")
            return real(path)
        with mock.patch.object(Path, "read_bytes", read_bytes):
            self.assertEqual(codes(vendor.verify(t)), [("vendor.unreadable", str(t / "paths.py"))])
            with self.assertRaises(GvrunError) as cm:
                vendor.collect(t)
        self.assertEqual(cm.exception.code, "vendor.unreadable")

    def test_a_pinned_fingerprint_in_capitals_matches(self):
        manifest = self.export()
        self.assertEqual(vendor.verify(self.dest / "gvrun", pinned=manifest["fingerprint"].upper()), [])

    def test_a_broken_symlink_at_the_target_is_refused_and_left_alone(self):
        (self.dest / "gvrun").symlink_to(self.dest / "nowhere")
        with self.assertRaises(GvrunError) as cm:
            self.export()
        self.assertEqual(cm.exception.code, "vendor.not_vendored")
        self.assertTrue((self.dest / "gvrun").is_symlink())

    def test_a_failure_half_way_leaves_the_old_copy_and_no_temporary(self):
        self.export()
        before = vendor.collect(self.dest / "gvrun")
        with mock.patch("gvrun.vendor.shutil.copyfile", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.export()
        self.assertEqual(vendor.verify(self.dest / "gvrun"), [])
        self.assertEqual(vendor.collect(self.dest / "gvrun"), before)
        self.assertEqual([p.name for p in self.dest.iterdir()], ["gvrun"])

    def test_exporting_again_replaces_a_vendored_copy(self):
        self.export()
        stale = self.dest / "gvrun" / "stale.py"
        stale.write_text("x = 1\n")
        self.export()
        self.assertFalse(stale.exists())
        self.assertEqual(vendor.verify(self.dest / "gvrun"), [])

    def test_a_folder_that_is_not_a_vendored_copy_is_never_touched(self):
        target = self.dest / "gvrun"
        target.mkdir()
        keep = target / "mine.py"
        keep.write_text("keep\n")
        with self.assertRaises(GvrunError) as cm:
            self.export()
        self.assertEqual(cm.exception.code, "vendor.not_vendored")
        self.assertEqual(cm.exception.params, {"path": str(target)})
        self.assertEqual(keep.read_text(), "keep\n")
        self.assertEqual([p.name for p in target.iterdir()], ["mine.py"])

    def test_it_never_deletes_the_package_that_is_running(self):
        # A copy exported into `self.dest` is vendored (has a manifest) and, run from there, is its own source.
        self.export()
        copy = self.dest / "gvrun"
        before = vendor.collect(copy)
        code = ("import sys; from gvrun import vendor; "
                "from gvrun.errors import GvrunError\n"
                "try: vendor.export(%r)\nexcept GvrunError as e: print(e.code); sys.exit(0)\n"
                "sys.exit(1)" % str(self.dest))
        out = subprocess.run([sys.executable, "-c", code], cwd=self.dest, capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "vendor.is_source"), out.stderr)
        self.assertEqual(vendor.collect(copy), before)
        self.assertEqual(vendor.verify(copy), [])

    def dead_pid(self):
        proc = subprocess.Popen([sys.executable, "-c", ""], start_new_session=True)
        proc.wait()
        return proc.pid

    def outside(self):
        """A folder outside the destination that a followed symlink would damage."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        (folder / "keep").write_text("keep\n")
        return folder

    def assert_the_export_gets_past(self, leftover, outside):
        for make in (lambda: leftover.write_text("x"), lambda: leftover.symlink_to(outside),
                     lambda: leftover.symlink_to(outside / "keep"),
                     lambda: leftover.symlink_to(self.dest / "nowhere")):
            make()
            self.export()
            self.assertEqual(vendor.verify(self.dest / "gvrun"), [])
            self.assertEqual([p.name for p in self.dest.iterdir()], ["gvrun"])
            self.assertEqual((outside / "keep").read_text(), "keep\n")
            self.assertEqual([p.name for p in outside.iterdir()], ["keep"])

    def test_a_file_or_symlink_at_the_temporary_is_removed_not_followed(self):
        self.assert_the_export_gets_past(self.dest / (".gvrun.tmp-%d" % os.getpid()), self.outside())

    def test_a_file_or_symlink_at_the_old_name_is_removed_not_followed(self):
        outside = self.outside()
        self.export()
        self.assert_the_export_gets_past(self.dest / (".gvrun.old-%d" % os.getpid()), outside)

    def test_a_temporary_of_a_dead_process_is_swept(self):
        outside = self.outside()
        (self.dest / (".gvrun.tmp-%d" % self.dead_pid()) / "locales").mkdir(parents=True)
        (self.dest / (".gvrun.tmp-%d" % self.dead_pid())).symlink_to(outside)
        self.export()
        self.assertEqual([p.name for p in self.dest.iterdir()], ["gvrun"])
        self.assertEqual((outside / "keep").read_text(), "keep\n")

    def test_the_sweep_keeps_live_processes_old_copies_and_other_names(self):
        dead = self.dead_pid()
        names = [".gvrun.old-%d" % dead, ".gvrun.tmp-%dx" % dead, ".gvrun.tmp-", ".gvrun.tmp-" + "9" * 40,
                 ".gvrun.tmp-%d" % os.getppid()]
        for name in names:
            (self.dest / name).mkdir()
        (self.dest / (".gvrun.tmp-%d" % dead)).mkdir()  # the one that goes
        self.export()
        self.assertEqual(sorted(p.name for p in self.dest.iterdir()), sorted(names + ["gvrun"]))

    def test_the_sweep_keeps_a_temporary_whose_process_cannot_be_probed(self):
        kept, gone = (self.dest / (".gvrun.tmp-%d" % self.dead_pid()) for _ in range(2))
        kept.mkdir()
        gone.mkdir()

        def kill(pid, signal):
            if kept.name.endswith("-%d" % pid):
                raise PermissionError("not yours")
            raise ProcessLookupError("gone")
        with mock.patch("gvrun.vendor.os.kill", side_effect=kill):
            self.export()
        self.assertEqual((kept.is_dir(), gone.exists()), (True, False))

    def test_a_refused_export_sweeps_nothing(self):
        stale = self.dest / (".gvrun.tmp-%d" % self.dead_pid())
        stale.mkdir()
        (self.dest / "gvrun").mkdir()
        with self.assertRaises(GvrunError) as cm:
            self.export()
        self.assertEqual(cm.exception.code, "vendor.not_vendored")
        self.assertTrue(stale.is_dir())
        (self.dest / "gvrun").rmdir()
        self.export()  # accepted: now it is swept
        self.assertFalse(stale.exists())

    def test_a_failed_sweep_does_not_fail_the_export(self):
        stale = self.dest / (".gvrun.tmp-%d" % self.dead_pid())
        stale.mkdir()
        real = vendor.shutil.rmtree

        def rmtree(path, *args, **kwargs):
            if Path(path) == stale:
                raise PermissionError("denied")
            return real(path, *args, **kwargs)
        with mock.patch("gvrun.vendor.shutil.rmtree", side_effect=rmtree) as spy:
            self.export()
        self.assertIn(mock.call(stale), spy.call_args_list)
        self.assertTrue(stale.is_dir())
        self.assertEqual(vendor.verify(self.dest / "gvrun"), [])

    def test_a_pinned_problem_reports_the_expected_value_in_lower_case(self):
        self.export()
        found = vendor.verify(self.dest / "gvrun", pinned="AB" * 32)
        self.assertEqual(codes(found), [("vendor.pinned", None)])
        self.assertEqual(found[0]["params"]["expected"], "ab" * 32)

    def test_the_vendored_copy_runs_on_its_own(self):
        self.export()
        out = subprocess.run([sys.executable, "-c", "import gvrun, gvrun.vendor; print(gvrun.__version__)"],
                             cwd=self.dest, capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, __version__), out.stderr)


class VendorCliTextTests(unittest.TestCase):
    HOSTILE = "a\x7f\u202e\u2028b"
    SHOWN = "a\\x7f\\u202e\\u2028b"

    def setUp(self):
        lang = mock.patch.dict("os.environ", {"GALIVELOP_LANG": "en"})
        lang.start()
        self.addCleanup(lang.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / self.HOSTILE

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = vendor.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def assert_clean(self, text):
        self.assertIn(self.SHOWN, text)
        for char in "\x7f\u202e\u2028":
            self.assertNotIn(char, text)

    def test_the_success_line_and_the_problem_lines_are_printable(self):
        code, out, _ = self.run_main("--dest", str(self.dest))
        self.assertEqual(code, 0)
        self.assert_clean(out)
        missing = str(self.dest / "nothing")
        code, out, _ = self.run_main("--verify", missing)
        self.assertEqual(code, 1)
        self.assertIn("vendor.no_manifest", out)
        self.assert_clean(out)
        code, out, _ = self.run_main("--verify", missing, "--json")
        self.assertEqual(json.loads(out)[0]["params"]["path"], missing)

    def test_a_refusal_is_printable(self):
        (self.dest / "gvrun").mkdir(parents=True)
        code, _, err = self.run_main("--dest", str(self.dest))
        self.assertEqual(code, 1)
        self.assertIn("is not a vendored gvrun copy", err)
        self.assert_clean(err)

    def test_an_os_error_is_printable(self):
        with mock.patch.object(vendor, "export", side_effect=OSError("cannot " + self.HOSTILE)):
            code, _, err = self.run_main("--dest", str(self.dest))
        self.assertEqual(code, 1)
        self.assertIn("gvrun vendor: cannot", err)
        self.assert_clean(err)


class VendorCliTests(unittest.TestCase):
    def setUp(self):
        lang = mock.patch.dict("os.environ", {"GALIVELOP_LANG": "en"})  # the tests read the English messages
        lang.start()
        self.addCleanup(lang.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dest = Path(self._tmp.name)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = vendor.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_dest_then_verify_round_trip_with_json(self):
        code, out, _ = self.run_cli("--dest", str(self.dest), "--json")
        manifest = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(manifest["schema"], vendor.SCHEMA)
        code, out, _ = self.run_cli("--verify", str(self.dest / "gvrun"), "--pinned", manifest["fingerprint"])
        self.assertEqual((code, out.strip()), (0, "ok"))

    def test_verify_exits_1_and_names_the_problem(self):
        self.run_cli("--dest", str(self.dest))
        (self.dest / "gvrun" / "paths.py").write_text("# tampered\n")
        code, out, _ = self.run_cli("--verify", str(self.dest / "gvrun"))
        self.assertEqual(code, 1)
        self.assertIn('vendor.changed {"file": "paths.py"}', out)

    def test_dest_over_a_foreign_folder_exits_1_with_the_reason(self):
        (self.dest / "gvrun").mkdir()
        code, _, err = self.run_cli("--dest", str(self.dest))
        self.assertEqual(code, 1)
        self.assertIn("not a vendored gvrun copy", err)

    def test_dest_that_is_a_file_exits_1_with_a_message_not_a_traceback(self):
        f = self.dest / "afile"
        f.write_text("x")
        code, _, err = self.run_cli("--dest", str(f))
        self.assertEqual(code, 1)
        self.assertIn("gvrun vendor:", err)

    def test_bad_usage_exits_2(self):
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("one of the arguments --dest --verify is required", err)
        code, _, err = self.run_cli("--dest", "a", "--verify", "b")
        self.assertEqual(code, 2)
        self.assertIn("not allowed with argument", err)
        code, _, err = self.run_cli("--dest", str(self.dest), "--pinned", "x")
        self.assertEqual((code, "--pinned needs --verify" in err), (2, True))
        code, _, err = self.run_cli("--dest", str(self.dest), "--pinned", "")  # empty is still a --pinned
        self.assertEqual((code, "--pinned needs --verify" in err), (2, True))

    def test_the_module_dispatches_vendor_and_still_runs_doctor(self):
        run = lambda *a: subprocess.run([sys.executable, "-m", "gvrun", *a], cwd=ROOT, capture_output=True, text=True)
        out = run("vendor", "--dest", str(self.dest))
        self.assertEqual(out.returncode, 0, out.stderr)
        out = run("vendor")
        self.assertEqual(out.returncode, 2)
        self.assertIn("gvrun vendor: error: one of the arguments --dest --verify is required", out.stderr)
        out = run("doctor")
        self.assertEqual(out.returncode, 2)
        self.assertIn("gvrun doctor: error: the following arguments are required: --data", out.stderr)


class VendorFakePackageTests(unittest.TestCase):
    """R15.2: `vendor.PACKAGE` is a temporary folder here, so no failure of these tests can reach the real repo."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.package = self.tmp / "src" / "gvrun"
        self.package.mkdir(parents=True)
        (self.package / "__init__.py").write_text("x = 1\n")
        patch = mock.patch.object(vendor, "PACKAGE", self.package)
        patch.start()
        self.addCleanup(patch.stop)
        # No GIT_* of a hook that runs the suite, and no repository above the temporary folder.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env["GIT_CEILING_DIRECTORIES"] = str(self.tmp)
        clean = mock.patch.dict(os.environ, env, clear=True)
        clean.start()
        self.addCleanup(clean.stop)

    def test_the_running_package_is_refused_and_untouched(self):
        """Invariant that already held (not a fix): the package itself, a folder inside it or one that holds it."""
        holder = self.tmp / "holder"
        (holder / "gvrun" / "sub").mkdir(parents=True)
        cases = (("itself", self.package.parent, self.package),
                 ("inside it", self.package, self.package),
                 ("holds it", holder, holder / "gvrun" / "sub"))
        for name, dest, package in cases:
            with self.subTest(name), mock.patch.object(vendor, "PACKAGE", package):
                with self.assertRaises(GvrunError) as cm:
                    vendor.export(dest, source="test@abc")
                self.assertEqual((cm.exception.code, cm.exception.params),
                                 ("vendor.is_source", {"path": str(dest / "gvrun")}))
        self.assertEqual([p.name for p in self.package.iterdir()], ["__init__.py"])

    def test_a_package_outside_git_has_no_source(self):
        """Invariant that already held (not a fix): ``git rev-parse`` fails and the manifest says ``None``."""
        with mock.patch("gvrun.vendor.subprocess.run", wraps=subprocess.run) as run:
            manifest = vendor.export(self.tmp / "dest")
        self.assertIsNone(manifest["source"])
        self.assertEqual(run.call_count, 1)  # nothing is asked after the failed rev-parse

    def test_without_git_there_is_no_source_and_the_export_goes_on(self):
        """Invariant that already held (not a fix): no ``git`` in the ``PATH``, or a ``git`` that hangs."""
        with mock.patch.dict(os.environ, {"PATH": str(self.tmp / "nothing")}):
            self.assertIsNone(vendor.export(self.tmp / "dest")["source"])
        with mock.patch("gvrun.vendor.subprocess.run", side_effect=subprocess.TimeoutExpired("git", 30)) as run:
            self.assertIsNone(vendor.export(self.tmp / "dest")["source"])
        run.assert_called_once()
        self.assertEqual(vendor.verify(self.tmp / "dest" / "gvrun"), [])


if __name__ == "__main__":
    unittest.main()
