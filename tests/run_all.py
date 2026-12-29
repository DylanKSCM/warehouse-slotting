"""Runs every test. python tests/run_all.py"""
import shutil, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parent)]
if __name__ == "__main__":
    tempfile.tempdir = tempfile.mkdtemp(prefix="slotting_tests_")       # every test file goes here and is removed after
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover(str(HERE)))
    shutil.rmtree(tempfile.tempdir, ignore_errors=True)
    sys.exit(not result.wasSuccessful())
