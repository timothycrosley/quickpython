"""Send explicit copy and cut operations to the desktop clipboard."""

import os
import shutil
import subprocess
import sys


def _commands():
    if sys.platform == "darwin":
        yield ["pbcopy"]
    elif sys.platform == "win32":
        yield [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "[Console]::InputEncoding = [Text.Encoding]::UTF8; "
            "Set-Clipboard -Value ([Console]::In.ReadToEnd()) -ErrorAction Stop",
        ]
    else:
        if os.environ.get("WAYLAND_DISPLAY"):
            yield ["wl-copy", "--type", "text/plain;charset=utf-8"]
        if os.environ.get("DISPLAY"):
            yield ["xclip", "-selection", "clipboard", "-in"]
            yield ["xsel", "--clipboard", "--input"]


def copy_to_desktop(text: str) -> bool:
    for command in _commands():
        executable = shutil.which(command[0])
        if not executable:
            continue
        try:
            # These tools may fork to serve future paste requests. Don't let
            # the child inherit the terminal or keep a capture pipe open.
            subprocess.run(
                [executable, *command[1:]],
                input=text.encode("utf-8"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=True,
            )
            return True
        except (OSError, subprocess.SubprocessError):
            continue
    return False
