"""``gvrun install``: write a `sh` wrapper called ``gvrun`` that runs this checkout of the package.

For programs that call the command by name (the TypeScript client of ``gvrun.quota/1``). The wrapper points at the
folder that holds the running package, so moving or deleting that checkout breaks it; running ``install`` again (from
any checkout) replaces it. Only a file that starts with `HEADER` is ever replaced."""
from __future__ import annotations

import argparse
import os
import shlex
import stat
import sys
from pathlib import Path

from . import fsutil, i18n
from .doctor import _plain
from .errors import GvrunError

NAME = "gvrun"
HEADER = "#!/bin/sh\n# gvrun-wrapper: written by `gvrun install`, which replaces it.\n"
ROOT = Path(__file__).resolve().parent.parent
# Not `PYTHONPATH=... python3 -m gvrun`: `-m` looks in the current folder first (a consumer that vendors gvrun would run
# its own copy), and the variable would reach the command that `gvrun hold` wraps. Also good for a `:` in the path.
BOOT = ("import sys; root = sys.argv.pop(1); sys.path[:] = [root] + [p for p in sys.path if p]; "
        "import runpy; runpy.run_module('gvrun', run_name='__main__', alter_sys=True)")


def script(root: Path) -> str:
    """The text of the wrapper that runs the package inside `root`."""
    return HEADER + 'exec python3 -c %s %s "$@"\n' % (shlex.quote(BOOT), shlex.quote(str(root)))


def install(folder: str) -> Path:
    """Write the wrapper in `folder` (created if missing) and return its path.

    Raises `GvrunError` ``install.symlink`` / ``install.not_file`` / ``install.foreign`` when something that
    ``install`` did not write is already there, and OSError or UnicodeError when it cannot be written."""
    target = Path(os.path.abspath(folder)) / NAME
    try:
        found = os.lstat(target)
    except FileNotFoundError:
        found = None
    if found is not None:
        if stat.S_ISLNK(found.st_mode):
            raise GvrunError("install.symlink", path=_plain(target))
        if not stat.S_ISREG(found.st_mode):
            raise GvrunError("install.not_file", path=_plain(target))
        with open(target, "rb") as fh:
            if fh.read(len(HEADER)) != HEADER.encode("ascii"):
                raise GvrunError("install.foreign", path=_plain(target))
    fsutil.write_text(target, script(ROOT), mode=0o755)
    return target


def on_path(folder: Path) -> bool:
    """Is `folder` one of the absolute entries of ``PATH``?"""
    wanted = os.path.realpath(folder)
    return any(os.path.isabs(entry) and os.path.realpath(entry) == wanted
               for entry in os.environ.get("PATH", "").split(os.pathsep))


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        raise SystemExit(2)


def main(argv=None) -> int:
    """``python -m gvrun install [--dir DIR]``: exit 0 on success, 1 on a refusal or a write error, 2 on bad usage."""
    parser = _Parser(prog="gvrun install", allow_abbrev=False)
    parser.add_argument("--dir", default=os.path.join(os.path.expanduser("~"), ".local", "bin"),
                        help="folder for the gvrun command (default: ~/.local/bin)")
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
        if not args.dir:
            parser.error("--dir is empty")
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    try:
        target = install(args.dir)
    except GvrunError as exc:
        print(exc.message(), file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as exc:
        print(i18n.t("error.install.failed", path=_plain(os.path.abspath(args.dir)), reason=_plain(exc)),
              file=sys.stderr)
        return 1
    print(i18n.t("install.done", path=_plain(target), root=_plain(ROOT)))
    if not on_path(target.parent):
        print(i18n.t("install.not_on_path", folder=_plain(target.parent)), file=sys.stderr)
    return 0
