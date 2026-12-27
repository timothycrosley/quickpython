Install the latest
===================

To install the latest version of quickpython simply run:

`pip3 install quickpython`

OR

`poetry add quickpython`

OR

`pipenv install quickpython`


Changelog
=========
## 0.2.2 - 2026-12-27

- Copy and cut selected code to the system clipboard with Ctrl+C, Ctrl+X or the Edit menu. Keep an internal copy when the desktop clipboard is unavailable.
- Extend selections across line breaks with Shift+Left and Shift+Right.

## 0.2.1 - 2026-12-26

- Improve syntax highlighting contrast on the blue editor background, especially for imports, classes and decorators.

## 0.2.0 - 2026-12-26

- Start directly in the editor with syntax highlighting, smart indentation, Ctrl+Space completion and F1 help.
- Format Python and sort imports with Ruff on Enter and save. Remove unused imports explicitly from the Edit menu.
- Open Codex, Claude Code, Antigravity or Qwen Code with F6. Reload changed files while protecting unsaved edits.
- Run unsaved code with F5 using temporary UTF-8 scripts. Update Windows startup and console clearing.
- Require Python 3.9 or newer.
