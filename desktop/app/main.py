"""Frozen/source entrypoint: dispatch inference children before GUI imports."""

import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from app.startup import run

    run()
