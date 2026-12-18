"""Runs every test: the Outlook script in Python, the Gmail script in Node. No network."""
import pathlib
import shutil
import subprocess
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent


def main():
    suite = unittest.defaultTestLoader.discover(str(HERE), pattern="test_*.py")
    py_ok = unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()

    node = shutil.which("node")
    if not node:
        print("node not found: install Node 18 or later to test gmail/tidy.gs")
        return 1
    js_ok = subprocess.run([node, "--test", str(HERE / "gmail.test.js")]).returncode == 0

    print("ALL PASS" if py_ok and js_ok else "FAILED")
    return 0 if py_ok and js_ok else 1


if __name__ == "__main__":
    sys.exit(main())
