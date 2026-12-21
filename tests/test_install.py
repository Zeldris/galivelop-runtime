"""R13.6: `gvrun install` writes a `sh` wrapper called `gvrun`. Everything runs `python -m gvrun install` as a child
process with a temporary HOME, so the real ~/.local/bin is never touched."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.bin = self.tmp / "bin"
        self.env = dict(os.environ, HOME=str(self.tmp), GALIVELOP_LANG="en",
                        GALIVELOP_STATE_HOME=str(self.tmp / "state"), PYTHONDONTWRITEBYTECODE="1")
        self.env.pop("PYTHONPATH", None)

    def run_child(self, args, cwd=None, **env):
        child = subprocess.Popen(args, cwd=str(cwd or self.tmp), env=dict(self.env, **env), text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)

        def kill():
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.communicate()

        self.addCleanup(kill)
        out, err = child.communicate(timeout=60)
        return child.returncode, out, err

    def install(self, *args, root=ROOT, cwd=None, **env):
        code = "import sys; sys.path.insert(0, sys.argv.pop(1)); from gvrun.__main__ import main; sys.exit(main())"
        return self.run_child([sys.executable, "-c", code, str(root), "install", *args], cwd=cwd, **env)

    def assert_wrapper_runs(self, wrapper, root=ROOT, cwd=None, **env):
        """The wrapper answers from another folder, and it is the package in `root` that answers."""
        code, out, err = self.run_child([str(wrapper), "install", "--dir", str(self.tmp / "again")],
                                        cwd=cwd, **env)
        self.assertEqual(code, 0, err)
        self.assertIn(str(root), out)

    def test_writes_an_executable_wrapper_that_runs_from_another_folder(self):
        code, out, err = self.install("--dir", str(self.bin))
        self.assertEqual(code, 0, err)
        wrapper = self.bin / "gvrun"
        self.assertIn(str(wrapper), out)
        self.assertTrue(wrapper.read_text(encoding="utf-8").startswith("#!/bin/sh\n# gvrun-wrapper:"))
        self.assertTrue(os.access(wrapper, os.X_OK))
        self.assertEqual(os.listdir(self.bin), ["gvrun"], "no temporary file is left")
        self.assert_wrapper_runs(wrapper)
        code, out, err = self.run_child([str(wrapper), "quota", "status", "--json"])
        self.assertEqual(code, 0, err)
        self.assertIn('"quotas"', out)

    def test_default_folder_is_local_bin_of_home(self):
        code, _, err = self.install()
        self.assertEqual(code, 0, err)
        self.assertTrue((self.tmp / ".local" / "bin" / "gvrun").is_file())

    def test_missing_and_relative_folder(self):
        work = self.tmp / "work"
        work.mkdir()
        code, out, err = self.install("--dir", "a/b", cwd=work)
        self.assertEqual(code, 0, err)
        self.assertIn(str(work / "a" / "b" / "gvrun"), out)
        self.assert_wrapper_runs(work / "a" / "b" / "gvrun")

    def test_repository_and_folder_with_spaces_quotes_and_shell_characters(self):
        root = self.tmp / "re po 'x' \"y\" $(false) `z` a:b ñ"
        shutil.copytree(ROOT / "gvrun", root / "gvrun", ignore=shutil.ignore_patterns("__pycache__"))
        folder = self.tmp / "my 'bin' $HOME"
        code, _, err = self.install("--dir", str(folder), root=root)
        self.assertEqual(code, 0, err)
        self.assert_wrapper_runs(folder / "gvrun", root=root)

    def test_a_gvrun_in_the_current_folder_or_in_pythonpath_does_not_replace_the_package(self):
        self.install("--dir", str(self.bin))
        decoy = self.tmp / "consumer"
        (decoy / "gvrun").mkdir(parents=True)
        (decoy / "gvrun" / "__init__.py").write_text("raise SystemExit('decoy')\n", encoding="utf-8")
        self.assert_wrapper_runs(self.bin / "gvrun", cwd=decoy, PYTHONPATH=str(decoy))

    def test_the_callers_pythonpath_reaches_the_wrapped_command_untouched(self):
        self.install("--dir", str(self.bin))
        probe = 'printf "%s" "${PYTHONPATH-unset}"'
        for value, env in (("unset", {}), ("/x:/y", {"PYTHONPATH": "/x:/y"})):
            with self.subTest(value=value):
                code, out, err = self.run_child([str(self.bin / "gvrun"), "hold", "cpu", "--", "sh", "-c", probe],
                                                **env)
                self.assertEqual((code, out), (0, value), err)

    def test_the_exit_code_of_the_package_is_the_wrappers(self):
        self.install("--dir", str(self.bin))
        code, _, err = self.run_child([str(self.bin / "gvrun"), "hold", "cpu", "--", "sh", "-c", "exit 7"])
        self.assertEqual(code, 7, err)

    def test_running_again_replaces_our_own_wrapper(self):
        self.install("--dir", str(self.bin))
        wrapper = self.bin / "gvrun"
        fresh = wrapper.read_text(encoding="utf-8")
        head = "".join(fresh.splitlines(True)[:2])
        wrapper.write_text(head + "exit 9\n", encoding="utf-8")
        wrapper.chmod(0o600)
        code, _, err = self.install("--dir", str(self.bin))
        self.assertEqual(code, 0, err)
        self.assertEqual(wrapper.read_text(encoding="utf-8"), fresh)
        self.assertTrue(os.access(wrapper, os.X_OK))

    def refused(self, reason):
        code, out, err = self.install("--dir", str(self.bin))
        self.assertEqual((code, out), (1, ""), err)
        self.assertIn(reason, err)
        self.assertNotIn("Traceback", err)

    def test_a_foreign_file_is_not_overwritten(self):
        self.bin.mkdir()
        wrapper = self.bin / "gvrun"
        for text in (b"#!/bin/sh\necho mine\n", b"", b"#!/bin/sh\n# gvrun-wrapper\n", b"\xff\x00"):
            with self.subTest(text=text):
                wrapper.write_bytes(text)
                self.refused("was not written by gvrun install")
                self.assertEqual(wrapper.read_bytes(), text)

    def test_a_symlink_is_not_replaced_even_to_our_own_wrapper_or_to_nothing(self):
        self.install("--dir", str(self.tmp / "other"))
        self.bin.mkdir()
        wrapper = self.bin / "gvrun"
        for target in (self.tmp / "other" / "gvrun", self.tmp / "nothing"):
            with self.subTest(target=target.name):
                wrapper.symlink_to(target)
                self.refused("is a symlink")
                self.assertEqual(os.readlink(wrapper), str(target))
                wrapper.unlink()
        self.assertFalse((self.tmp / "nothing").exists())

    def test_a_folder_or_a_fifo_is_not_replaced(self):
        wrapper = self.bin / "gvrun"
        wrapper.mkdir(parents=True)
        self.refused("is not a file")
        self.assertTrue(wrapper.is_dir())
        wrapper.rmdir()
        os.mkfifo(wrapper)
        self.refused("is not a file")

    def test_dir_that_is_a_file(self):
        self.bin.write_text("mine", encoding="utf-8")
        self.refused("could not write in")
        self.assertEqual(self.bin.read_text(encoding="utf-8"), "mine")

    @unittest.skipIf(os.geteuid() == 0, "root writes anywhere")
    def test_unwritable_folder(self):
        self.bin.mkdir()
        self.bin.chmod(0o500)
        self.addCleanup(self.bin.chmod, 0o700)
        self.refused("could not write in")
        self.assertEqual(os.listdir(self.bin), [])

    def test_warns_only_when_the_folder_is_not_on_path(self):
        code, _, err = self.install("--dir", str(self.bin))
        self.assertEqual(code, 0, err)
        self.assertIn("is not on PATH", err)
        link = self.tmp / "link"
        link.symlink_to(self.bin)
        for entry in (str(self.bin) + "/", str(link)):
            with self.subTest(entry=entry):
                code, _, err = self.install("--dir", str(self.bin), PATH=entry + os.pathsep + os.environ["PATH"])
                self.assertEqual((code, err), (0, ""))
        # A relative entry only works from one folder: still a warning.
        code, _, err = self.install("--dir", str(self.bin), PATH="bin")
        self.assertIn("is not on PATH", err)

    def test_messages_follow_the_language(self):
        code, out, err = self.install("--dir", str(self.bin), GALIVELOP_LANG="es")
        self.assertEqual(code, 0, err)
        self.assertIn("gvrun instalado en", out)
        self.assertIn("no está en el PATH", err)

    def test_bad_usage_is_2_and_writes_nothing(self):
        for args, reason in ((["--dir"], "expected one argument"), (["--dir", ""], "--dir is empty"),
                             (["--uninstall"], "unrecognized arguments"), (["--di", "x"], "unrecognized arguments")):
            with self.subTest(args=args):
                code, _, err = self.install(*args)
                self.assertEqual(code, 2, err)
                self.assertIn(reason, err)
        self.assertEqual(os.listdir(self.tmp), [])


if __name__ == "__main__":
    unittest.main()
