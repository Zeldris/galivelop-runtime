"""``python -m gvrun doctor ...``, ``python -m gvrun status ...``, ``python -m gvrun vendor ...``, ``python -m gvrun hold ...``, ``python -m gvrun quota ...`` and ``python -m gvrun install ...``"""
import sys

from . import doctor, hold, install, quota_cli, status, vendor


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "vendor":
        return vendor.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "hold":
        return hold.cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "quota":
        return quota_cli.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        return status.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "install":
        return install.main(sys.argv[2:])
    return doctor.main()


if __name__ == "__main__":
    sys.exit(main())
