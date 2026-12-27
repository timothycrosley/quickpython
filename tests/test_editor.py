import asyncio
from types import SimpleNamespace

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import DummyInput
from prompt_toolkit.output import DummyOutput

# Windows CI may not have an attached console.
with create_app_session(input=DummyInput(), output=DummyOutput()):
    from quickpython import cli


@pytest.fixture(autouse=True)
def reset_editor():
    cli.load_document(None, "")


def test_start_directly_in_editor(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.app, "run", lambda: calls.append(cli.app.layout.has_focus(cli.code)))
    cli.start(["qpython"])
    assert calls == [True]
    assert "F1" in cli.immediate.text


@pytest.mark.parametrize(
    "before, after",
    [
        ("x=1+2", "x = 1 + 2\n"),
        ("if x:", "if x:\n    "),
        ("if x:\n    y=3", "if x:\n    y = 3\n    "),
        ("def f():\n    if x:", "def f():\n    if x:\n        "),
        ("answer=(", "answer=(\n"),
        ("x=1\n", "x=1\n\n"),
    ],
)
def test_enter_formats_complete_code_and_indents(before, after):
    cli.code.text = before
    cli.code.buffer.cursor_position = len(before)
    status = cli.immediate.text
    cli.enter(None)
    assert cli.code.text == after
    assert cli.code.buffer.cursor_position == len(after)
    assert cli.immediate.text == status
    assert cli.dirty()


def test_enter_preserves_suffix_and_cursor():
    cli.code.text = "x=1\ny=2"
    cli.code.buffer.cursor_position = 3
    cli.enter(None)
    assert cli.code.text == "x = 1\n\ny=2"
    assert cli.code.buffer.cursor_position == len("x = 1\n")


def test_splitting_a_line_does_not_reformat():
    cli.code.text = "x=1+2"
    cli.code.buffer.cursor_position = 3
    cli.enter(None)
    assert cli.code.text == "x=1\n+2"


def test_enter_uses_file_ruff_settings(tmp_path):
    (tmp_path / "ruff.toml").write_text("[format]\nquote-style = 'single'\n")
    cli.load_document(tmp_path / "demo.py", 'msg="hello"')
    cli.code.buffer.cursor_position = len(cli.code.text)
    cli.enter(None)
    assert cli.code.text == "msg = 'hello'\n"


def test_save_sorts_imports_and_formats(tmp_path):
    path = tmp_path / "demo.py"
    cli.code.text = "import sys\nimport os\nx=1"
    asyncio.run(cli.save(path))
    assert path.read_text() == "import os\nimport sys\n\nx = 1\n"


def test_dataclass_import_follows_future_import():
    source = "from __future__ import annotations\n@dataclass\nclass A:\n    pass"
    text = cli.format_code(source, add_dataclass=True)
    assert text.startswith(
        "from __future__ import annotations\n\nfrom dataclasses import dataclass"
    )
    assert cli.format_code(text, add_dataclass=True) == text


def test_missing_ruff_does_not_lose_edits(monkeypatch, tmp_path):
    def missing():
        raise FileNotFoundError

    monkeypatch.setattr("quickpython.formatting.find_ruff_bin", missing)
    cli.code.text = "x=1"
    cli.code.buffer.cursor_position = 3
    cli.enter(None)
    path = tmp_path / "scratch.py"
    asyncio.run(cli.save(path))
    assert path.read_text() == cli.code.text == "x=1\n"


def test_non_python_file_is_left_alone(tmp_path):
    path = tmp_path / "notes.txt"
    cli.load_document(path, "x=2")
    cli.code.buffer.cursor_position = 3
    cli.enter(None)
    asyncio.run(cli.save(path))
    assert path.read_text() == "x=2\n"


def test_save_and_failed_save_as(tmp_path):
    path = tmp_path / "project.py"
    cli.code.text = "x=3"
    asyncio.run(cli.save(path))
    assert path.read_text() == cli.code.text == "x = 3\n"
    assert not cli.dirty()
    cli.code.text = "x=4"
    asyncio.run(cli.save(tmp_path / "missing" / "other.py"))
    assert cli.current_file == path
    assert cli.dirty()
    assert "Save failed" in cli.immediate.text


def test_cancel_overwrite(tmp_path, monkeypatch):
    async def cancel(dialog):
        return "Cancel"

    monkeypatch.setattr(cli, "show_dialog_as_float", cancel)
    path = tmp_path / "project.py"
    cli.load_document(path, "original")
    path.write_text("external")
    cli.code.text = "unsaved"
    asyncio.run(cli.save(path))
    assert path.read_text() == "external"
    assert cli.code.text == "unsaved"


@pytest.mark.parametrize("name,command", cli.ASSISTANTS.items())
@pytest.mark.parametrize("dirty", [True, False])
def test_assistant(tmp_path, monkeypatch, name, command, dirty):
    monkeypatch.delenv("QUICKPYTHON_QWEN_MODEL", raising=False)
    path = tmp_path / "my project.py"
    path.write_text("old")
    cli.load_document(path, "old")
    if dirty:
        cli.code.text = "unsaved"

    async def select(dialog):
        return name

    def launch(argv, cwd):
        assert argv == [f"/bin/{command}"]
        assert cwd == tmp_path
        path.write_text("new")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(cli, "show_dialog_as_float", select)
    monkeypatch.setattr(cli.shutil, "which", lambda cmd: f"/bin/{cmd}")
    monkeypatch.setattr(cli.subprocess, "run", launch)
    asyncio.run(cli.launch_assistant())
    assert cli.code.text == ("unsaved" if dirty else "new")
    assert cli.dirty() == dirty


def test_missing_assistant(monkeypatch):
    async def select(dialog):
        return "Qwen Code"

    monkeypatch.setattr(cli, "show_dialog_as_float", select)
    monkeypatch.setattr(cli.shutil, "which", lambda cmd: None)
    asyncio.run(cli.launch_assistant())
    assert "qwen" in cli.immediate.text


def test_completion_includes_project_names_and_omits_exact_prefix():
    cli.code.text = "prize = 1\npri"
    cli.code.buffer.cursor_position = len(cli.code.text)
    words = cli.python_words()
    assert "print" in words and "prize" in words
    assert "pri" not in words


def test_local_model_only_affects_qwen(monkeypatch):
    monkeypatch.setenv("QUICKPYTHON_QWEN_MODEL", "my-local-model")
    monkeypatch.delenv("QUICKPYTHON_QWEN_URL", raising=False)
    args = cli.assistant_command("qwen", "/path with spaces/qwen")
    assert args[0] == "/path with spaces/qwen"
    assert args[args.index("--model") + 1] == "my-local-model"
    assert args[args.index("--openai-base-url") + 1] == "http://127.0.0.1:11434/v1"
    assert cli.assistant_command("claude", "claude") == ["claude"]


def test_incomplete_code_is_saved_verbatim(tmp_path):
    path = tmp_path / "scratch.py"
    cli.code.text = "print("
    asyncio.run(cli.save(path))
    assert path.read_text() == "print("


def test_first_frame_displays_editor_and_shortcuts():
    frames = []

    def capture(app):
        screen = app.renderer.last_rendered_screen
        if screen is not None:
            frames.append(
                "\n".join(
                    "".join(row[x].char for x in range(80)) for row in screen.data_buffer.values()
                )
            )

    cli.app.after_render += capture
    try:
        with pytest.raises(EOFError):  # DummyInput closes after the initial render.
            cli.start(["qpython"])
    finally:
        cli.app.after_render -= capture
    assert "Untitled" in frames[0]
    assert "F5=Run" in frames[0]
    assert "F6=AI" in frames[0]


@pytest.mark.parametrize("suffix", ["", "\nprint(os.name)"])
def test_enter_sorts_and_splits_new_imports(suffix):
    imports = "import sys,os"
    cli.code.text = imports + suffix
    cli.code.buffer.cursor_position = len(imports)
    cli.enter(None)
    expected = "import os\nimport sys\n"
    assert cli.code.text == expected + suffix
    assert cli.code.buffer.cursor_position == len(expected)


@pytest.mark.parametrize("on_enter", [True, False])
def test_ruff_safe_fixes_beyond_import_sorting(tmp_path, on_enter):
    # F541 removes an extraneous f-prefix. T201's unsafe fix would delete print.
    (tmp_path / "ruff.toml").write_text("unsafe-fixes = true\n")
    path = tmp_path / "demo.py"
    cli.load_document(path, 'print(f"hello")')
    if on_enter:
        cli.code.buffer.cursor_position = len(cli.code.text)
        cli.enter(None)
    else:
        asyncio.run(cli.save(path))
    assert cli.code.text == 'print("hello")\n'


def test_enter_keeps_return_before_following_statements():
    prefix = "def example():\n    print(1)\n    return"
    suffix = "\n    print(2)"
    cli.code.text = prefix + suffix
    cli.code.buffer.cursor_position = len(prefix)
    cli.enter(None)
    assert cli.code.text == prefix + "\n    " + suffix


def test_ruff_respects_unfixable_project_rules(tmp_path):
    (tmp_path / "ruff.toml").write_text('[lint]\nunfixable = ["F541"]\n')
    assert cli.format_code('x=f"hello"', tmp_path / "demo.py") == 'x = f"hello"\n'


def test_ruff_formats_doctest_examples():
    source = '"""Example.\n\n>>> print( 1+2 )\n"""'
    assert ">>> print(1 + 2)" in cli.format_code(source)


def test_remove_unused_imports_from_menu_is_undoable(tmp_path):
    path = tmp_path / "demo.py"
    original = "import os\nimport sys\nimport plugin  # noqa: F401\nprint( sys.version )\n"
    path.write_text(original)
    cli.load_document(path, original)
    cli.code.buffer.cursor_position = original.index("print")
    edit = next(item for item in cli.root_container.menu_items if item.text.strip() == "Edit")
    action = next(item for item in edit.children if item.text == "Remove Unused Imports")
    action.handler()
    assert cli.code.text == original.removeprefix("import os\n")
    assert cli.code.document.text_after_cursor == "print( sys.version )\n"
    assert cli.dirty()
    assert path.read_text() == original
    cli.undo()
    assert cli.code.text == original
    assert not cli.dirty()


def test_remove_only_import_in_scratch_buffer():
    cli.code.text = "import os\n"
    cli.clean_imports()
    assert cli.code.text == ""
    cli.undo()
    assert cli.code.text == "import os\n"


def test_clean_imports_no_change():
    cli.code.text = "import sys\nprint(sys.version)\n"
    cli.clean_imports()
    assert cli.code.text == "import sys\nprint(sys.version)\n"
    assert "No unused imports" in cli.immediate.text


def test_syntax_contrast_on_blue_background():
    def luminance(rgb):
        channels = [int(rgb[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return sum(c * weight for c, weight in zip(linear, (0.2126, 0.7152, 0.0722)))

    cli.code.text = (
        "from data import datetime\n"
        "@dataclass\n"
        "class Session:\n"
        "    recorded: datetime\n"
        "    activity: str = 'coding'\n"
        "    minutes: int = 30  # duration\n"
        "    def seconds(self):\n"
        "        return self.minutes * 60\n"
    )
    lex = cli.code.lexer.lex_document(cli.code.document)
    for row in range(cli.code.document.line_count):
        for style, token in lex(row):
            if token.strip():
                attrs = cli.app.renderer.style.get_attrs_for_style_str(style)
                ratio = (luminance(attrs.color) + 0.05) / (luminance(attrs.bgcolor) + 0.05)
                assert ratio >= 4.5, (token, style, ratio)


def test_copy_all_to_desktop(monkeypatch):
    copied = []
    monkeypatch.setattr(cli, "copy_to_desktop", lambda text: copied.append(text) or True)
    source = "print('café')\n# hello\n"
    cli.load_document(None, source)
    cli.select_all()
    cli.copy()
    assert copied == [source]
    assert cli.app.clipboard.get_data().text == source
    assert cli.code.text == source
    assert not cli.dirty()
    assert "system clipboard" in cli.immediate.text


def test_no_selection_preserves_clipboard(monkeypatch):
    monkeypatch.setattr(cli, "copy_to_desktop", lambda text: pytest.fail("empty copy"))
    cli.app.clipboard.set_text("preserved")
    cli.copy()
    cli.cut()
    assert cli.app.clipboard.get_data().text == "preserved"


def test_cut_selection_without_desktop_can_undo(monkeypatch):
    monkeypatch.setattr(cli, "copy_to_desktop", lambda text: False)
    cli.load_document(None, "first second")
    cli.code.buffer.cursor_position = 5
    cli.code.buffer.start_selection()
    cli.code.buffer.cursor_position = 0
    cli.cut()
    assert cli.code.text == " second"
    assert cli.app.clipboard.get_data().text == "first"
    assert "QuickPython only" in cli.immediate.text
    cli.undo()
    assert cli.code.text == "first second"


def test_shift_arrows_cross_line_boundaries():
    cli.load_document(None, "abc\n")
    cli.code.buffer.cursor_position = 4
    left = SimpleNamespace(key_sequence=[SimpleNamespace(key="s-left")])
    right = SimpleNamespace(key_sequence=[SimpleNamespace(key="s-right")])
    cli.extend_selection(left)
    cli.extend_selection(left)
    assert cli.code.document.cut_selection()[1].text == "c\n"
    cli.extend_selection(right)
    cli.extend_selection(right)
    assert cli.code.buffer.selection_state is None
