import multiprocessing

from scout.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main(["desktop"]))
