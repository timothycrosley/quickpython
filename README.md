[![QuickPYTHON - Educational Interactive Coding Environment](https://raw.githubusercontent.com/timothycrosley/quickpython/main/art/logo_large.png)](https://timothycrosley.github.io/quickpython/)
_________________

[![PyPI version](https://badge.fury.io/py/quickpython.svg)](http://badge.fury.io/py/quickpython)
[![Test Status](https://github.com/timothycrosley/quickpython/workflows/Test/badge.svg?branch=main)](https://github.com/timothycrosley/quickpython/actions?query=workflow%3ATest)
[![Lint Status](https://github.com/timothycrosley/quickpython/workflows/Lint/badge.svg?branch=main)](https://github.com/timothycrosley/quickpython/actions?query=workflow%3ALint)
[![License](https://img.shields.io/github/license/mashape/apistatus.svg)](https://pypi.python.org/pypi/quickpython/)
[![Downloads](https://pepy.tech/badge/quickpython)](https://pepy.tech/project/quickpython)
[![Ruff](https://img.shields.io/badge/formatter-Ruff-261230)](https://github.com/astral-sh/ruff)
[![codecov](https://codecov.io/gh/timothycrosley/quickpython/branch/main/graph/badge.svg)](https://codecov.io/gh/timothycrosley/quickpython)
[![Join the chat at https://gitter.im/timothycrosley/quickpython](https://badges.gitter.im/timothycrosley/quickpython.svg)](https://gitter.im/timothycrosley/quickpython?utm_source=badge&utm_medium=badge&utm_campaign=pr-badge&utm_content=badge)
_________________

[Read Latest Documentation](https://timothycrosley.github.io/quickpython/) - [Browse GitHub Code Repository](https://github.com/timothycrosley/quickpython/)
_________________

![Example Usage](https://raw.githubusercontent.com/timothycrosley/quickpython/main/art/example.gif)

**QuickPYTHON** A retro-futuristic educational interactive coding environment. Powered by Python and nostalgia.

Key features

- Mouse support
- Futuristic blue color scheme
- Auto-formatting
- Integrated Debugging Support
- Quick shortcuts for creating new dataclasses, static methods, etc
- Built-in help
- Games!

## Quick start

Use Python 3.9 or newer in a virtual environment.

```bash
python -m pip install --upgrade quickpython
qp hello.py
```

To run a local checkout, install it from the repository root instead.

```bash
python -m pip install -e .
qp hello.py
```

The commands `qp`, `qpython` and `quickpython` all start the editor.
Omit the filename for a scratch buffer. For a quick demo, press **Esc**, use the
arrow keys to choose **Examples → Zig Zag**, and press **F5**. Stop it with
**Ctrl+C**, press **Enter** to return, change the stars or the speed, and run again.

| Shortcut | Action |
| --- | --- |
| F1 / Esc | Show shortcuts / browse menus |
| Ctrl+O / Ctrl+S | Open / save a UTF-8 file |
| Ctrl+Space | Suggest Python keywords, built-ins and names in this buffer. Choose with arrows and Enter. |
| Ctrl+F / Ctrl+G | Find text / go to a line |
| Ctrl+A | Select all |
| Ctrl+C / Ctrl+X | Copy / cut the selection to the system clipboard |
| Ctrl+Z | Undo |
| F5 or Ctrl+R | Run the current buffer with QuickPython's interpreter |
| F6 | Choose a coding assistant |
| Ctrl+Q | Quit |

Press **Enter** at the end of a line to format Python and sort imports with
Ruff. QuickPython adds four spaces after a colon and leaves incomplete code
alone. When code follows the cursor, only formatting and import fixes run
above it.

At the end of the buffer and on **Ctrl+S**, QuickPython enables all Ruff
rule groups and applies safe fixes before formatting, including formatting
Python examples in docstrings. It keeps unused imports
so you can use them later, and preserves trailing returns while typing.
Use Ruff's `lint.unfixable` setting to exclude individual fixes.

Choose **Edit → Remove Unused Imports** to run Ruff's unused import fix on the
current buffer. Review the changes before saving or press **Ctrl+Z** to undo.
For imports needed only for side effects, add `# noqa: F401` to keep them.

An asterisk in the title marks unsaved changes. F5 runs a temporary copy, so it works before saving and
leaves your file alone. Relative paths and sibling imports use the file's folder
(or the launch folder for untitled buffers). The script's `__file__` points to
the temporary copy.

## Copy code into another app

Drag to select text or use **Shift+Arrow**, then press **Ctrl+C** or choose
**Edit → Copy**. For the whole file, press **Ctrl+A** followed by **Ctrl+C**.
Paste in the destination app with its usual shortcut. QuickPython copies the
source text without line numbers or editor borders.

On Linux, install `wl-clipboard` for Wayland or `xclip` or `xsel` for X11.
macOS uses `pbcopy` and Windows uses PowerShell. If the desktop clipboard is
unavailable, the status message says so and **Edit → Paste** still works inside
QuickPython. In many terminals you can also hold **Shift** while dragging to
select terminal text, then use the terminal's Copy command.

## Coding assistants

Install and sign in to the CLI you want to use, and make sure its command is
on your PATH. Save your script, press **F6**, select a tool with the arrow keys
and press **Enter**. You can also use **AI → Assistant**.

| Choice | Command |
| --- | --- |
| ChatGPT via Codex | `codex` |
| Claude Code | `claude` |
| Antigravity | `agy` |
| Qwen Code | `qwen` |

The CLI opens in the script's folder. Ask it about your file by name, then exit
the CLI to resume editing. Each tool uses its own permissions and model settings.
QuickPython sends no prompt or buffer automatically. The CLI can read or edit
files according to its permissions. QuickPython reloads disk changes when the
editor is clean. If you have unsaved edits, it keeps them and warns you before
overwriting the changed file.

### Local models with Qwen Code

By default F6 starts `qwen` with your existing configuration. To select a local
model for QuickPython, start your OpenAI-compatible local server and set
`QUICKPYTHON_QWEN_MODEL` to a model ID it serves. For example, in Bash you can run

```bash
QUICKPYTHON_QWEN_MODEL=my-model qp hello.py
```

In Windows Command Prompt use

```bat
set QUICKPYTHON_QWEN_MODEL=my-model
qp hello.py
```

Replace `my-model` with your model ID. The default endpoint is
`http://127.0.0.1:11434/v1`. Set `QUICKPYTHON_QWEN_URL` to use another local
endpoint. This shortcut passes a dummy key of `local`. If your server requires a
real key, configure it in Qwen Code and leave `QUICKPYTHON_QWEN_MODEL` unset.
