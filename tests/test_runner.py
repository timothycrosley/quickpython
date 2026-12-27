import os
import subprocess
import sys
from pathlib import Path

from quickpython import extensions, runner


def test_run_snapshot_with_spaces_and_sibling_import(tmp_path):
    project = tmp_path / "home & games"
    project.mkdir()
    script = project / "my game.py"
    script.write_text("original")
    (project / "helper.py").write_text("answer = 42")
    source = """from __future__ import annotations
from helper import answer
from pathlib import Path
@main
def play():
    Path("result").write_text(f"✓{answer}", encoding="utf8")
"""
    assert runner.run_source(source, script) == 0
    assert script.read_text() == "original"
    assert (project / "result").read_text(encoding="utf8") == "✓42"


def test_windows_cls_uses_command_interpreter(monkeypatch):
    calls = []
    monkeypatch.setattr(extensions.platform, "system", lambda: "Windows")
    monkeypatch.setattr(extensions, "run", calls.append)
    extensions.cls()
    assert calls == [["cmd.exe", "/d", "/c", "cls"]]


def test_debug_snapshot_cleanup_and_environment(monkeypatch):
    original = os.environ.get("PYTHONBREAKPOINT")
    executable = r"C:\Program Files\Python\python.exe"
    snapshots = []

    def launch(args, cwd, env):
        assert args[0] == executable
        snapshot = Path(args[-1])
        snapshots.append(snapshot)
        assert snapshot.read_text().endswith("breakpoint()\n")
        assert env["PYTHONBREAKPOINT"] == "ipdb.set_trace"
        return subprocess.CompletedProcess(args, 1)

    monkeypatch.setattr(sys, "executable", executable)
    monkeypatch.setattr(subprocess, "run", launch)
    assert runner.run_source("pass", debug=True) == 1
    assert not snapshots[0].exists()
    assert os.environ.get("PYTHONBREAKPOINT") == original


def test_bundled_example(monkeypatch, tmp_path):
    example = Path(runner.__file__).parent / "examples" / "connect.py"
    run = subprocess.run

    def play(*args, **kwargs):
        result = run(*args, input="\nn\n", text=True, capture_output=True, timeout=15, **kwargs)
        assert "enter to play" in result.stdout, result.stderr
        return result

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(subprocess, "run", play)
    assert runner.run_source(example.read_text(encoding="utf8")) == 0
