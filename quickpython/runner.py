"""Launch an editor snapshot without changing the user's source file."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

# Load QuickPython's builtins without rewriting the script or shifting line numbers.
_BOOTSTRAP = """import runpy, sys
import quickpython.extensions
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def run_source(source, filename=None, debug=False):
    directory = filename.parent if filename else Path.cwd()
    env = os.environ.copy()
    if debug:
        env["PYTHONBREAKPOINT"] = "ipdb.set_trace"
        source += "\nbreakpoint()\n"

    with TemporaryDirectory(prefix="quickpython-") as temp:
        script = Path(temp) / (filename.name if filename else "untitled.py")
        script.write_text(source, encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-c", _BOOTSTRAP, str(script)], cwd=directory, env=env
        ).returncode
