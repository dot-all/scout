import multiprocessing
import sys

from scout.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # macOS adds a -psn_* process serial number when an app is opened from Finder
    options = [arg for arg in sys.argv[1:] if not arg.startswith("-psn_")]
    raise SystemExit(main(["desktop", *options]))
