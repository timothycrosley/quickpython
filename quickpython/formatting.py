"""Format editor text in memory with the Ruff installed alongside QuickPython."""

import subprocess
from pathlib import Path

from ruff import find_ruff_bin


def _run_ruff(source, path, *args, timeout=2):
    result = subprocess.run(
        [find_ruff_bin(), *args, "--no-cache", "--stdin-filename", str(path), "-"],
        input=source,
        capture_output=True,
        encoding="utf-8",
        check=True,
        timeout=timeout,
    )
    return result.stdout


def remove_unused_imports(source: str, path: Path) -> str:
    # An imports-only buffer can legitimately become empty.
    return _run_ruff(
        source,
        path,
        "check",
        "--fix-only",
        "--no-unsafe-fixes",
        "--select",
        "F401",
        "--fixable",
        "F401",
    )


def format_python(
    source: str, path: Path, *, on_enter=False, partial=False, add_dataclass=False
) -> str:
    if path.suffix not in (".py", ".pyi") or not source.strip():
        return source

    def run(text, *args):
        output = _run_ruff(text, path, *args, timeout=0.25 if on_enter else 2)
        return output if output.strip() else text

    try:
        # Never prune newly typed imports. A prefix is not a complete program:
        # whole-file fixes could remove a return or rename a binding used below.
        if partial:
            options = ["--select", "I,E401"]
        else:
            protected = "F401,PLR1711" if on_enter else "F401"
            options = ["--extend-select", "ALL", "--unfixable", protected]
        if add_dataclass:
            options.extend(
                ["--config", 'lint.isort.required-imports=["from dataclasses import dataclass"]']
            )
        text = run(source, "check", "--fix-only", "--no-unsafe-fixes", *options)
        return run(text, "format", "--config", "format.docstring-code-format=true")
    except (OSError, subprocess.SubprocessError, UnicodeError):
        # Incomplete code is normal while typing. Keep even the original import order.
        return source
