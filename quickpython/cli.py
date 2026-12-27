import asyncio
import builtins
import keyword
import os
import pydoc
import re
import shutil
import subprocess
import sys
import types
from asyncio import Future, ensure_future
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Optional

from prompt_toolkit import Application
from prompt_toolkit.application import in_terminal
from prompt_toolkit.completion import PathCompleter, WordCompleter
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.formatted_text import AnyFormattedText, Template
from prompt_toolkit.key_binding.bindings.focus import focus_next, focus_previous
from prompt_toolkit.key_binding.key_bindings import KeyBindings
from prompt_toolkit.layout.containers import (
    AnyContainer,
    ConditionalContainer,
    Container,
    DynamicContainer,
    Float,
    HSplit,
    VSplit,
    Window,
)
from prompt_toolkit.layout.dimension import AnyDimension, Dimension
from prompt_toolkit.layout.layout import Layout
from prompt_toolkit.layout.menus import CompletionsMenu
from prompt_toolkit.lexers import PygmentsLexer
from prompt_toolkit.search import start_search
from prompt_toolkit.shortcuts import clear
from prompt_toolkit.styles import Style
from prompt_toolkit.widgets import Dialog, MenuContainer, MenuItem, SearchToolbar, TextArea
from prompt_toolkit.widgets.base import Border, Button, Label
from pygments.lexers.python import PythonLexer

from quickpython import __version__
from quickpython.clipboard import copy_to_desktop
from quickpython.formatting import format_python, remove_unused_imports
from quickpython.runner import run_source

ABOUT_MESSAGE = f"""QuickPython version {__version__}

Copyright (c) 2020 Timothy Crosley. Few rights reserved. MIT Licensed.
Simultanously distributed to the US and Canada.
And you know, the rest of the world.

A productive parody.
Made in Seattle.
"""

kb = KeyBindings()
current_file: Optional[Path] = None
saved_text = ""
ASSISTANTS = {
    "ChatGPT (Codex)": "codex",
    "Claude Code": "claude",
    "Antigravity": "agy",
    "Qwen Code": "qwen",
}
HELP = """Esc        Browse menus and examples
Ctrl+O     Open a file
Ctrl+S     Save (formats Python)
Ctrl+F/G   Find / go to line
Ctrl+A     Select all
Ctrl+C/X   Copy / cut selection to the system clipboard
Ctrl+Z     Undo
Ctrl+Space Complete a name or keyword
F5         Run the current text, even before saving
F6         Launch an assistant in the project folder
Ctrl+Q     Quit

Save first so assistants can see your edits.
Exit the assistant to return to QuickPython."""


style = Style.from_dict(
    {
        "pygments": "#ffffff",
        "pygments.name.namespace": "#55ffff",
        "pygments.name.class": "#55ffff",
        "pygments.name.decorator": "#ff99ff",
        "pygments.keyword": "#ffff55",
        "pygments.name.builtin": "#55ffff",
        "pygments.name.function": "#55ffff",
        "pygments.literal.string": "#55ff55",
        "pygments.literal.number": "#ff99ff",
        "pygments.comment": "#88ccff italic",
        "button.focused": "bg:#0000aa #ffffff reverse",
        "menu-bar": "bg:#aaaaaa black bold",
        "menu-bar.selected-item": "bg:black #aaaaaa bold",
        "menu": "bg:#aaaaaa black bold",
        "menu.border shadow": "black",
        "shadow": "bg:black",
        "dialog": "bg:#0000AA",
        "frame.label": "fg:#AAAAAA bold",
        "dialog frame.label": "fg:black bold bg:#AAAAAA",
        "code-frame frame.label": "bg:#AAAAAA fg:#0000aa",
        "dialog.body": "bg:#AAAAAA fg:#000000",
        "dialog shadow": "bg:#000000",
        "scrollbar.background": "bg:#AAAAAA",
        "scrollbar.button": "bg:black fg:black",
        "scrollbar.arrow": "bg:#AAAAAA fg:black bold",
        "": "bg:#0000AA fg:#AAAAAA bold",
    }
)


@kb.add("escape", eager=True)
def _(event):
    """Focus the menu"""
    if code.buffer.complete_state:
        code.buffer.cancel_completion()
    elif event.app.layout.has_focus(root_container.window):
        event.app.layout.focus(code)
    else:
        event.app.layout.focus(root_container.window)


def format_code(contents, filename=None, **options):
    target = filename or current_file or Path.cwd() / "untitled.py"
    return format_python(contents, target, **options)


def dialog_keys(future):
    bindings = KeyBindings()
    bindings.add("up")(focus_previous)
    bindings.add("down")(focus_next)

    @bindings.add("escape", eager=True)
    def cancel(event):
        if not future.done():
            future.set_result(None)

    return bindings


class TextInputDialog:
    def __init__(self, title="", label_text="", completer=None):
        self.future = Future()

        def accept_text(buf):
            accept()
            return True

        def accept():
            self.future.set_result(self.text_area.text)

        def cancel():
            self.future.set_result(None)

        self.text_area = TextArea(
            completer=completer,
            multiline=False,
            width=Dimension(preferred=40),
            accept_handler=accept_text,
        )

        ok_button = Button(text="OK", handler=accept)
        cancel_button = Button(text="Cancel", handler=cancel)

        self.dialog = Dialog(
            title=title,
            body=HSplit(
                [Label(text=label_text), self.text_area], key_bindings=dialog_keys(self.future)
            ),
            buttons=[ok_button, cancel_button],
            width=Dimension(preferred=80),
            modal=True,
        )

    def __pt_container__(self):
        return self.dialog


class ChoiceDialog:
    def __init__(self, title, text, choices=("OK",)):
        self.future = Future()
        buttons = [
            Button(text=name, width=22, handler=partial(self.future.set_result, name))
            for name in choices
        ]
        self.dialog = Dialog(
            title=title,
            body=HSplit(
                [Label(text=text), *buttons], padding=1, key_bindings=dialog_keys(self.future)
            ),
            width=Dimension(preferred=68),
            modal=True,
        )

    def __pt_container__(self):
        return self.dialog


async def show_dialog_as_float(dialog):
    float_ = Float(content=dialog)
    root_container.floats.insert(0, float_)

    focused_before = app.layout.current_window
    app.layout.focus(dialog)
    app.invalidate()
    try:
        return await dialog.future
    finally:
        app.layout.focus(focused_before)
        root_container.floats.remove(float_)
        app.invalidate()


def feedback(text):
    immediate.text = text
    app.invalidate()


def dirty():
    return code.text != saved_text


async def confirm(message, action):
    dialog = ChoiceDialog("QuickPython", message, ("Cancel", action))
    return await show_dialog_as_float(dialog) == action


def load_document(path, text):
    global current_file, saved_text
    current_file = path
    saved_text = text
    code.buffer.reset(Document(text, 0))
    app.layout.focus(code)
    feedback(f"Opened {path}" if path else "Ready. Press F1 for shortcuts or Esc for examples.")


async def can_discard():
    return not dirty() or await confirm("Discard unsaved edits?", "Discard")


@kb.add("c-o")
def open_file(event=None):
    async def coroutine():
        filename = await show_dialog_as_float(
            TextInputDialog("Open file", "File path", PathCompleter(expanduser=True))
        )
        if filename and await can_discard():
            try:
                path = Path(filename).expanduser().resolve()
                load_document(path, path.read_text(encoding="utf8"))
            except (OSError, UnicodeError, RuntimeError) as error:
                feedback(f"Open failed: {error}")

    ensure_future(coroutine())


def new(content=""):
    async def coroutine():
        if await can_discard():
            load_document(None, content)

    ensure_future(coroutine())


@kb.add("c-q")
def exit(event=None):
    async def coroutine():
        if await can_discard():
            app.exit()

    ensure_future(coroutine())


@Condition
def is_code_focused() -> bool:
    return app.layout.has_focus(code)


@kb.add("tab", filter=is_code_focused)
def indent(event):
    code.buffer.insert_text("    ")


@kb.add("enter", filter=is_code_focused)
def enter(event):
    if code.buffer.complete_state and code.buffer.complete_state.current_completion:
        code.buffer.complete_state = None
        return
    doc = code.document
    line = doc.current_line_before_cursor
    prefix = doc.text_before_cursor
    # Only reformat completed lines. Splitting a line or adding a deliberate
    # blank line should behave like ordinary editing.
    if line.strip() and not doc.current_line_after_cursor:
        formatted = format_code(prefix, on_enter=True, partial=bool(doc.text_after_cursor.strip()))
        if formatted != prefix:
            prefix = formatted.rstrip("\n")
            line = prefix.rsplit("\n", 1)[-1]

    spaces = line[: len(line) - len(line.lstrip())]
    if line.rstrip().endswith(":"):
        spaces += "    "
    prefix += "\n" + spaces
    code.buffer.document = Document(prefix + doc.text_after_cursor, len(prefix))


async def save(path=None):
    global current_file, saved_text
    try:
        if path is None:
            filename = await show_dialog_as_float(
                TextInputDialog("Save as", "File path", PathCompleter(expanduser=True))
            )
            if not filename:
                return
            path = Path(filename).expanduser().resolve()
            if not path.suffix and not path.exists():
                path = path.with_suffix(".py")

        if path.exists() and (
            path != current_file or path.read_text(encoding="utf8") != saved_text
        ):
            if not await confirm(f"Overwrite {path.name} on disk?", "Overwrite"):
                return

        text = format_code(code.text, path)
        path.write_text(text, encoding="utf8")
    except (OSError, UnicodeError, RuntimeError) as error:
        feedback(f"Save failed: {error}")
        return
    current_file = path
    saved_text = text
    if text != code.text:
        code.buffer.save_to_undo_stack()
        code.text = text
    feedback(f"Saved {path}")


def save_as_file():
    ensure_future(save())


@kb.add("c-s")
def save_file(event=None):
    ensure_future(save(current_file))


async def _run_buffer(debug: bool = False):
    try:
        async with in_terminal():
            clear()
            status = run_source(code.text, current_file, debug)
            input(f"\nExit {status}  |  Enter to return to QuickPython ")
        feedback(f"Program exited with status {status}")
    except KeyboardInterrupt:
        feedback("Program interrupted")
    except (OSError, EOFError) as error:
        feedback(f"Run failed: {error}")


async def _view_buffer():
    async with in_terminal():
        input("Enter to return to QuickPython ")


@kb.add("f1")
def help_shortcuts(event=None):
    async def coroutine():
        await show_dialog_as_float(ChoiceDialog("QuickPython shortcuts", HELP))

    ensure_future(coroutine())


def assistant_command(command, executable):
    args = [executable]
    model = os.getenv("QUICKPYTHON_QWEN_MODEL")
    if command == "qwen" and model:
        url = os.getenv("QUICKPYTHON_QWEN_URL", "http://127.0.0.1:11434/v1")
        args.extend(
            [
                "--auth-type",
                "openai",
                "--openai-base-url",
                url,
                "--openai-api-key",
                "local",
                "--model",
                model,
            ]
        )
    return args


async def launch_assistant():
    directory = current_file.parent if current_file else Path.cwd()
    note = "Unsaved edits stay in the editor." if dirty() else "Exit the CLI to return."
    if os.getenv("QUICKPYTHON_QWEN_MODEL"):
        note += f"\nQwen model: {os.environ['QUICKPYTHON_QWEN_MODEL']}"
    choice = await show_dialog_as_float(
        ChoiceDialog("Assistant", f"Open in {directory}\n{note}", [*ASSISTANTS, "Cancel"])
    )
    if choice not in ASSISTANTS:
        return
    command = ASSISTANTS[choice]
    executable = shutil.which(command)
    if not executable:
        feedback(f"Install {choice} and put '{command}' on PATH, then retry F6.")
        return
    try:
        async with in_terminal():
            result = subprocess.run(assistant_command(command, executable), cwd=directory)
        feedback(f"{choice} exited with status {result.returncode}")
        if current_file:
            updated = current_file.read_text(encoding="utf8")
            if updated != saved_text:
                if dirty():
                    feedback("File changed on disk. Your edits are intact. Ctrl+O to reload.")
                else:
                    cursor = code.buffer.cursor_position
                    load_document(current_file, updated)
                    code.buffer.cursor_position = min(cursor, len(updated))
                    feedback(f"Reloaded {current_file.name} after {choice}")
    except KeyboardInterrupt:
        feedback("Assistant interrupted")
    except (OSError, UnicodeError) as error:
        feedback(f"{choice}: {error}")


@kb.add("f6")
def assistant(event=None):
    ensure_future(launch_assistant())


@kb.add("c-r")
@kb.add("f5")
def run_buffer(event=None):
    asyncio.ensure_future(_run_buffer())


def debug():
    asyncio.ensure_future(_run_buffer(debug=True))


def view_buffer(event=None):
    asyncio.ensure_future(_view_buffer())


@kb.add("c-z")
def undo(event=None):
    code.buffer.undo()


def clean_imports():
    path = current_file or Path.cwd() / "untitled.py"
    if path.suffix not in (".py", ".pyi"):
        feedback("Remove Unused Imports is available for Python files.")
        return
    doc = code.document
    try:
        text = remove_unused_imports(doc.text, path)
    except (OSError, subprocess.SubprocessError, UnicodeError) as error:
        feedback(f"Could not remove unused imports: {error}")
        return
    if text == doc.text:
        feedback("No unused imports removed.")
        return

    cursor = min(doc.cursor_position, len(text))
    if text.endswith(doc.text_after_cursor):
        cursor = len(text) - len(doc.text_after_cursor)
    code.buffer.save_to_undo_stack()
    code.buffer.document = Document(text, cursor)
    feedback("Removed unused imports. Ctrl+Z to undo.")


@kb.add("s-left", filter=is_code_focused)
@kb.add("s-right", filter=is_code_focused)
def extend_selection(event):
    # Prompt Toolkit's horizontal movement normally stops at line boundaries.
    buffer = code.buffer
    step = -1 if event.key_sequence[-1].key == "s-left" else 1
    position = buffer.cursor_position + step
    if not 0 <= position <= len(buffer.text):
        return
    if buffer.selection_state is None:
        buffer.start_selection()
    buffer.selection_state.enter_shift_mode()
    buffer.cursor_position = position
    if position == buffer.selection_state.original_cursor_position:
        buffer.exit_selection()


def copy_selection(*, remove=False):
    if not code.buffer.selection_state:
        feedback("Select text first. Ctrl+A selects all.")
        return
    if remove:
        code.buffer.save_to_undo_stack()
        data = code.buffer.cut_selection()
    else:
        data = code.buffer.copy_selection()
    if not data.text:
        feedback("Select text first. Ctrl+A selects all.")
        return
    app.clipboard.set_data(data)
    action = "Cut" if remove else "Copied"
    if copy_to_desktop(data.text):
        feedback(f"{action} {len(data.text)} characters to the system clipboard.")
    else:
        feedback(f"{action} inside QuickPython only. System clipboard unavailable.")


@kb.add("c-x", filter=is_code_focused, eager=True)
def cut(event=None):
    copy_selection(remove=True)


@kb.add("c-c", filter=is_code_focused, eager=True)
def copy(event=None):
    copy_selection()


def delete():
    code.buffer.cut_selection()


def paste():
    code.buffer.paste_clipboard_data(app.clipboard.get_data())


@kb.add("c-a")
def select_all(event=None):
    code.buffer.cursor_position = 0
    code.buffer.start_selection()
    code.buffer.cursor_position = len(code.buffer.text)


def insert_time_and_date():
    code.buffer.insert_text(datetime.now().isoformat())


def python_words():
    names = set(re.findall(r"\b[a-zA-Z_]\w*\b", code.text))
    names.update(keyword.kwlist)
    names.update(name for name in vars(builtins) if not name.startswith("_"))
    names.discard(code.document.get_word_before_cursor())
    return sorted(names)


@kb.add("c-space", filter=is_code_focused)
def complete(event):
    if code.buffer.complete_state:
        code.buffer.complete_next()
    else:
        code.buffer.start_completion(select_first=False)


search_toolbar = SearchToolbar()
code = TextArea(
    completer=WordCompleter(python_words),
    complete_while_typing=False,
    lexer=PygmentsLexer(PythonLexer),
    scrollbar=True,
    wrap_lines=False,
    focus_on_click=True,
    line_numbers=True,
    search_field=search_toolbar,
)
code.window.right_margins[0].up_arrow_symbol = "↑"  # type: ignore
code.window.right_margins[0].down_arrow_symbol = "↓"  # type: ignore


class CodeFrame:
    """A custom frame for the quick python code container to match desired styling"""

    def __init__(
        self,
        body: AnyContainer,
        title: AnyFormattedText = "",
        style: str = "",
        width: AnyDimension = None,
        height: AnyDimension = None,
        key_bindings: Optional[KeyBindings] = None,
        modal: bool = False,
    ) -> None:

        self.title = title
        self.body = body

        fill = partial(Window, style="class:frame.border")
        style = "class:frame " + style

        top_row_with_title = VSplit(
            [
                fill(width=1, height=1, char=Border.TOP_LEFT),
                fill(char=Border.HORIZONTAL),
                Label(
                    lambda: Template(" {} ").format(
                        self.title() if callable(self.title) else self.title
                    ),
                    style="class:frame.label",
                    dont_extend_width=True,
                ),
                fill(char=Border.HORIZONTAL),
                fill(width=1, height=1, char=Border.TOP_RIGHT),
            ],
            height=1,
        )

        top_row_without_title = VSplit(
            [
                fill(width=1, height=1, char=Border.TOP_LEFT),
                fill(char=Border.HORIZONTAL),
                fill(width=1, height=1, char=Border.TOP_RIGHT),
            ],
            height=1,
        )

        @Condition
        def has_title() -> bool:
            return bool(self.title)

        self.container = HSplit(
            [
                ConditionalContainer(content=top_row_with_title, filter=has_title),
                ConditionalContainer(content=top_row_without_title, filter=~has_title),
                VSplit(
                    [
                        fill(width=1, char=Border.VERTICAL),
                        DynamicContainer(lambda: self.body),
                        fill(width=1, char=Border.VERTICAL),
                        # Padding is required to make sure that if the content is
                        # too small, the right frame border is still aligned.
                    ],
                    padding=0,
                ),
            ],
            width=width,
            height=height,
            style=style,
            key_bindings=key_bindings,
            modal=modal,
        )

    def __pt_container__(self) -> Container:
        return self.container


class ImmediateFrame:
    """
    Draw a border around any container, optionally with a title text.
    Changing the title and body of the frame is possible at runtime by
    assigning to the `body` and `title` attributes of this class.
    :param body: Another container object.
    :param title: Text to be displayed in the top of the frame (can be formatted text).
    :param style: Style string to be applied to this widget.
    """

    def __init__(
        self,
        body: AnyContainer,
        title: AnyFormattedText = "",
        style: str = "",
        width: AnyDimension = None,
        height: AnyDimension = None,
        key_bindings: Optional[KeyBindings] = None,
        modal: bool = False,
    ) -> None:

        self.title = title
        self.body = body

        fill = partial(Window, style="class:frame.border")
        style = "class:frame " + style

        top_row_with_title = VSplit(
            [
                fill(width=1, height=1, char="├"),
                fill(char=Border.HORIZONTAL),
                # Notice: we use `Template` here, because `self.title` can be an
                # `HTML` object for instance.
                Label(
                    lambda: Template(" {} ").format(
                        self.title() if callable(self.title) else self.title
                    ),
                    style="class:frame.label",
                    dont_extend_width=True,
                ),
                fill(char=Border.HORIZONTAL),
                fill(width=1, height=1, char="┤"),
            ],
            height=1,
        )

        top_row_without_title = VSplit(
            [
                fill(width=1, height=1, char=Border.TOP_LEFT),
                fill(char=Border.HORIZONTAL),
                fill(width=1, height=1, char=Border.TOP_RIGHT),
            ],
            height=1,
        )

        @Condition
        def has_title() -> bool:
            return bool(self.title)

        self.container = HSplit(
            [
                ConditionalContainer(content=top_row_with_title, filter=has_title),
                ConditionalContainer(content=top_row_without_title, filter=~has_title),
                VSplit(
                    [
                        fill(width=1, char=Border.VERTICAL),
                        DynamicContainer(lambda: self.body),
                        fill(width=1, char=Border.VERTICAL),
                        # Padding is required to make sure that if the content is
                        # too small, the right frame border is still aligned.
                    ],
                    padding=0,
                ),
            ],
            width=width,
            height=height,
            style=style,
            key_bindings=key_bindings,
            modal=modal,
        )

    def __pt_container__(self) -> Container:
        return self.container


open_file_frame = CodeFrame(
    HSplit(
        [
            # One window that holds the BufferControl with the default buffer on
            # the left.
            code,
            # A vertical line in the middle. We explicitly specify the width, to
            # make sure that the layout engine will not try to divide the whole
            # width by three for all these windows. The window will simply fill its
            # content by repeating this character.
        ],
    ),
    title=lambda: ("* " if dirty() else "") + (current_file.name if current_file else "Untitled"),
    style="class:code-frame",
)


@kb.add("c-g")
def goto(event=None):
    async def coroutine():
        dialog = TextInputDialog(title="Go to line", label_text="Line number:")

        line_number = await show_dialog_as_float(dialog)
        if line_number is None:
            return

        try:
            line_number = int(line_number)
        except ValueError:
            feedback("Invalid line number")
        else:
            code.buffer.cursor_position = code.buffer.document.translate_row_col_to_index(
                line_number - 1, 0
            )

    ensure_future(coroutine())


def replace_text():
    async def coroutine():
        to_replace_dialog = TextInputDialog(title="Text to Replace", label_text="original:")
        replacement_dialog = TextInputDialog(title="Replace With", label_text="replacement:")

        to_replace = await show_dialog_as_float(to_replace_dialog)
        if to_replace is None:
            return

        replacement = await show_dialog_as_float(replacement_dialog)
        if replacement is None:
            return

        code.buffer.text = format_code(code.buffer.text.replace(to_replace, replacement))

    ensure_future(coroutine())


def about():
    async def coroutine():
        await show_dialog_as_float(ChoiceDialog("About QuickPython", ABOUT_MESSAGE))

    ensure_future(coroutine())


def add_function():
    async def coroutine():
        dialog = TextInputDialog(title="Add Function", label_text="Function name:")

        function_name = await show_dialog_as_float(dialog)
        if not function_name:
            return

        code.buffer.insert_text(f"""
def {function_name}():
    pass
""")
        code.buffer.text = format_code(code.buffer.text)

    ensure_future(coroutine())


def add_class():
    async def coroutine():
        dialog = TextInputDialog(title="Add Class", label_text="Class name:")

        class_name = await show_dialog_as_float(dialog)
        if not class_name:
            return

        code.buffer.insert_text(f"""
class {class_name}:
    def __init__(self):
        pass
""")
        code.buffer.text = format_code(code.buffer.text)

    ensure_future(coroutine())


def add_data_class():
    async def coroutine():
        dialog = TextInputDialog(title="Add Data Class", label_text="Class name:")

        class_name = await show_dialog_as_float(dialog)
        if not class_name:
            return

        code.buffer.insert_text(f'''
@dataclass
class {class_name}:
    """Comment"""
''')
        code.buffer.text = format_code(code.buffer.text, add_dataclass=True)

    ensure_future(coroutine())


def add_method():
    async def coroutine():
        dialog = TextInputDialog(title="Add Method", label_text="Method name:")

        method_name = await show_dialog_as_float(dialog)
        if not method_name:
            return

        code.buffer.insert_text(f"""
    def {method_name}(self):
        pass
""")
        code.buffer.text = format_code(code.buffer.text)

    ensure_future(coroutine())


def add_static_method():
    async def coroutine():
        dialog = TextInputDialog(title="Add Static Method", label_text="Method name:")

        method_name = await show_dialog_as_float(dialog)
        if not method_name:
            return

        code.buffer.insert_text(f"""
    @staticmethod
    def {method_name}():
        pass
""")
        code.buffer.text = format_code(code.buffer.text)

    ensure_future(coroutine())


def add_class_method():
    async def coroutine():
        dialog = TextInputDialog(title="Add Class Method", label_text="Method name:")

        method_name = await show_dialog_as_float(dialog)
        if not method_name:
            return

        code.buffer.insert_text(f"""
    @classmethod
    def {method_name}(cls):
        pass
""")
        code.buffer.text = format_code(code.buffer.text)

    ensure_future(coroutine())


@kb.add("c-f")
def search(event=None):
    start_search(code.control)


def search_next(event=None):
    search_state = app.current_search_state

    cursor_position = code.buffer.get_search_position(search_state, include_current_position=False)
    code.buffer.cursor_position = cursor_position


def example(game_name: str):
    def expand_example():
        path = Path(__file__).parent / "examples" / f"{game_name}.py"
        new(path.read_text(encoding="utf8"))

    return expand_example


def built_in_functions():
    docs = [
        pydoc.render_doc(builtin, renderer=pydoc.plaintext).split("\n", 1)[1]
        for builtin_name, builtin in vars(builtins).items()
        if type(builtin) in (types.FunctionType, types.BuiltinFunctionType)
        and not builtin_name.startswith("_")
    ]
    new("\n".join(docs))


QLabel = partial(Label, dont_extend_width=True)
SPACE = QLabel(" ")

immediate = TextArea(focusable=False)
root_container = MenuContainer(
    body=HSplit(
        [
            open_file_frame,
            search_toolbar,
            ImmediateFrame(
                immediate,
                title="Immediate",
                height=3,
                style="fg:#AAAAAA bold",
            ),
            VSplit(
                [
                    QLabel("<F1=Help>"),
                    SPACE,
                    QLabel("<F5=Run>"),
                    SPACE,
                    QLabel("<F6=AI>  Ctrl+S Save  Ctrl+O Open  Esc Menu  Ctrl+Q Quit"),
                ],
                style="bg:#00AAAA fg:white bold",
                height=1,
            ),
        ]
    ),
    menu_items=[
        MenuItem(
            " File ",
            children=[
                MenuItem("New...", handler=new),
                MenuItem("Open...", handler=open_file),
                MenuItem("Save", handler=save_file),
                MenuItem("Save as...", handler=save_as_file),
                MenuItem("-", disabled=True),
                MenuItem("Exit", handler=exit),
            ],
        ),
        MenuItem(
            " Edit ",
            children=[
                MenuItem("Undo", handler=undo),
                MenuItem("Cut (Ctrl+X)", handler=cut),
                MenuItem("Copy (Ctrl+C)", handler=copy),
                MenuItem("Paste", handler=paste),
                MenuItem("Delete", handler=delete),
                MenuItem("-", disabled=True),
                MenuItem("Remove Unused Imports", handler=clean_imports),
                MenuItem("Go To", handler=goto),
                MenuItem("Select All (Ctrl+A)", handler=select_all),
                MenuItem("Add Time/Date", handler=insert_time_and_date),
                MenuItem("-", disabled=True),
                MenuItem("New Function", handler=add_function),
                MenuItem("New Class", handler=add_class),
                MenuItem("New Data Class", handler=add_data_class),
                MenuItem("New Method", handler=add_method),
                MenuItem("New Static Method", handler=add_static_method),
                MenuItem("New Class Method", handler=add_class_method),
            ],
        ),
        MenuItem(
            " View ",
            children=[MenuItem("Output Screen", handler=view_buffer)],
        ),
        MenuItem(
            " Search ",
            children=[
                MenuItem("Find (CTRL+F)", handler=search),
                MenuItem("Repeat last find", handler=search_next),
                MenuItem("Change", handler=replace_text),
            ],
        ),
        MenuItem(
            " Run ",
            children=[
                MenuItem("Start (F5)", handler=run_buffer),
                MenuItem("Debug", handler=debug),
            ],
        ),
        MenuItem(" AI ", children=[MenuItem("Assistant (F6)", handler=assistant)]),
        MenuItem(
            " Examples ",
            children=[
                MenuItem("Connect", handler=example("connect")),
                MenuItem("Eight Puzzle", handler=example("eightpuzzle")),
                MenuItem("Hang Man", handler=example("hangman")),
                MenuItem("Memory", handler=example("memory")),
                MenuItem("Minesweeper", handler=example("minesweeper")),
                MenuItem("Simon", handler=example("simon")),
                MenuItem("Tic Tac Toe", handler=example("tictactoe")),
                MenuItem("Towers", handler=example("towers")),
                MenuItem("Zig Zag", handler=example("zigzag")),
                MenuItem("Uno", handler=example("uno")),
            ],
        ),
        MenuItem(
            " Help ",
            children=[
                MenuItem("Shortcuts (F1)", handler=help_shortcuts),
                MenuItem("About", handler=about),
                MenuItem("Built-in Functions", handler=built_in_functions),
            ],
        ),
    ],
    floats=[
        Float(
            xcursor=True,
            ycursor=True,
            content=CompletionsMenu(max_height=16, scroll_offset=1),
        ),
    ],
    key_bindings=kb,
)


layout = Layout(root_container)

app: Application = Application(
    layout=layout,
    full_screen=True,
    mouse_support=True,
    style=style,
    # The default Pygments theme assumes a light background.
    include_default_pygments_style=False,
    enable_page_navigation_bindings=True,
)


def start(argv=None):
    argv = sys.argv if argv is None else argv
    if len(argv) > 2:
        sys.exit("Usage: qpython [filename]")
    try:
        path = Path(argv[1]).expanduser().resolve() if len(argv) == 2 else None
        text = path.read_text(encoding="utf8") if path and path.exists() else ""
        load_document(path, text)
    except (OSError, UnicodeError, RuntimeError) as error:
        sys.exit(f"Open failed: {error}")
    app.ttimeoutlen = 0.1
    app.run()


if __name__ == "__main__":
    start()
