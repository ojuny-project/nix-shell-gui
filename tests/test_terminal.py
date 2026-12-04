import subprocess

import pytest

from nix_shell_gui import store
from nix_shell_gui.terminal import (
    COMMAND_PLACEHOLDER,
    COMMAND_STRING_PLACEHOLDER,
    DEFAULT_TERMINALS,
    _terminal_template,
    expand_command,
    launch_direct,
    launch_in_terminal,
)


class FakePopen:
    def __init__(self, argv, **kwargs):
        self.argv = argv
        self.kwargs = kwargs

    def wait(self):
        pytest.fail("launch must not wait for the child")


def record_popen(monkeypatch):
    calls = []

    def fake_popen(argv, **kwargs):
        process = FakePopen(argv, **kwargs)
        calls.append(process)
        return process

    monkeypatch.setattr("nix_shell_gui.terminal.subprocess.Popen", fake_popen)
    return calls


def patch_config(monkeypatch, value):
    monkeypatch.setattr("nix_shell_gui.store.load_config", lambda: value)


def patch_which(monkeypatch, found):
    monkeypatch.setattr(
        "nix_shell_gui.terminal.shutil.which",
        lambda name: f"/usr/bin/{name}" if name == found else None,
    )


# INVENTORY: terminal.1.1
def test_default_terminal_order():
    assert [template[0] for template in DEFAULT_TERMINALS] == [
        "ghostty",
        "kitty",
        "alacritty",
        "foot",
        "xterm",
    ]


# INVENTORY: terminal.1.2
def test_ghostty_template():
    assert DEFAULT_TERMINALS[0] == [
        "ghostty",
        "-e",
        "zsh",
        "-c",
        COMMAND_STRING_PLACEHOLDER,
    ]


# INVENTORY: terminal.1.3
def test_kitty_template():
    assert DEFAULT_TERMINALS[1] == ["kitty", "--", COMMAND_PLACEHOLDER]


# INVENTORY: terminal.1.4
def test_e_terminals():
    assert DEFAULT_TERMINALS[2] == ["alacritty", "-e", COMMAND_PLACEHOLDER]
    assert DEFAULT_TERMINALS[4] == ["xterm", "-e", COMMAND_PLACEHOLDER]


# INVENTORY: terminal.1.5
def test_foot_template():
    assert DEFAULT_TERMINALS[3] == ["foot", COMMAND_PLACEHOLDER]


# INVENTORY: terminal.1.6
def test_all_templates_have_placeholder():
    for template in DEFAULT_TERMINALS:
        count = sum(
            1
            for token in template
            if token in {COMMAND_PLACEHOLDER, COMMAND_STRING_PLACEHOLDER}
        )
        assert count == 1


# INVENTORY: terminal.2.1
def test_launch_direct_argv(monkeypatch):
    calls = record_popen(monkeypatch)
    launch_direct("nix", "firefox")
    assert calls[0].argv == ["nix", "run", "nixpkgs#firefox"]


# INVENTORY: terminal.2.2
def test_launch_direct_stdio(monkeypatch):
    calls = record_popen(monkeypatch)
    launch_direct("nix", "firefox")
    assert calls[0].kwargs["stdin"] == subprocess.DEVNULL
    assert calls[0].kwargs["stdout"] == subprocess.DEVNULL
    assert calls[0].kwargs["stderr"] == subprocess.DEVNULL


# INVENTORY: terminal.2.3
def test_launch_direct_session(monkeypatch):
    calls = record_popen(monkeypatch)
    launch_direct("nix", "firefox")
    assert calls[0].kwargs["start_new_session"] is True


# INVENTORY: terminal.2.4
def test_launch_direct_no_wait(monkeypatch):
    record_popen(monkeypatch)
    process = launch_direct("nix", "firefox")
    assert isinstance(process, FakePopen)


# INVENTORY: terminal.2.5
def test_launch_direct_missing_binary(monkeypatch):
    def fail(*_args, **_kwargs):
        raise FileNotFoundError

    monkeypatch.setattr("nix_shell_gui.terminal.subprocess.Popen", fail)
    with pytest.raises(FileNotFoundError):
        launch_direct("nix", "firefox")


# INVENTORY: terminal.3.1
def test_terminal_tui_run(monkeypatch):
    calls = record_popen(monkeypatch)
    monkeypatch.setattr(
        "nix_shell_gui.terminal._terminal_template",
        lambda: ["kitty", "--", COMMAND_PLACEHOLDER],
    )
    launch_in_terminal("nix", "btop", "tui")
    assert calls[0].argv == ["kitty", "--", "nix", "run", "nixpkgs#btop"]


# INVENTORY: terminal.3.2
def test_terminal_cli_shell(monkeypatch):
    calls = record_popen(monkeypatch)
    monkeypatch.setattr(
        "nix_shell_gui.terminal._terminal_template",
        lambda: ["kitty", "--", COMMAND_PLACEHOLDER],
    )
    launch_in_terminal("nix", "htop", "cli")
    assert calls[0].argv[3] == "shell"


# INVENTORY: terminal.3.3
def test_terminal_gui_shell(monkeypatch):
    calls = record_popen(monkeypatch)
    monkeypatch.setattr(
        "nix_shell_gui.terminal._terminal_template",
        lambda: ["kitty", "--", COMMAND_PLACEHOLDER],
    )
    launch_in_terminal("nix", "firefox", "gui")
    assert calls[0].argv[3] == "shell"


# INVENTORY: terminal.3.4
def test_terminal_nix_arg_order(monkeypatch):
    calls = record_popen(monkeypatch)
    monkeypatch.setattr(
        "nix_shell_gui.terminal._terminal_template",
        lambda: ["kitty", "--", COMMAND_PLACEHOLDER],
    )
    launch_in_terminal("nix", "btop", "tui")
    assert calls[0].argv[2:] == ["nix", "run", "nixpkgs#btop"]


# INVENTORY: terminal.3.5
def test_terminal_uses_template(monkeypatch):
    calls = record_popen(monkeypatch)
    monkeypatch.setattr(
        "nix_shell_gui.terminal._terminal_template",
        lambda: ["wezterm", "start", "--", COMMAND_PLACEHOLDER],
    )
    launch_in_terminal("nix", "btop", "tui")
    assert calls[0].argv[:3] == ["wezterm", "start", "--"]


# INVENTORY: terminal.3.6
def test_terminal_stdio(monkeypatch):
    calls = record_popen(monkeypatch)
    monkeypatch.setattr(
        "nix_shell_gui.terminal._terminal_template",
        lambda: ["kitty", "--", COMMAND_PLACEHOLDER],
    )
    launch_in_terminal("nix", "btop", "tui")
    assert calls[0].kwargs["stdin"] == subprocess.DEVNULL
    assert calls[0].kwargs["stdout"] == subprocess.DEVNULL
    assert calls[0].kwargs["stderr"] == subprocess.DEVNULL
    assert calls[0].kwargs["start_new_session"] is True


# INVENTORY: terminal.4.4
def test_expand_multiple():
    template = [COMMAND_PLACEHOLDER, "and", COMMAND_PLACEHOLDER]
    nix_args = ["nix", "run", "nixpkgs#x"]
    assert expand_command(template, nix_args) == [
        "nix",
        "run",
        "nixpkgs#x",
        "and",
        "nix",
        "run",
        "nixpkgs#x",
    ]


# INVENTORY: terminal.4.5
def test_expand_larger_token():
    assert expand_command(["pre{command}"], ["nix", "run", "x"]) == ["pre{command}"]


# INVENTORY: terminal.4.6
def test_expand_empty():
    assert expand_command([], ["nix", "run", "x"]) == []


# INVENTORY: terminal.4.7
def test_expand_quotes_spaces():
    nix_args = ["nix", "run", "nixpkgs#a b"]
    result = expand_command([COMMAND_STRING_PLACEHOLDER], nix_args)
    assert result[0] == "nix run 'nixpkgs#a b'"


# INVENTORY: terminal.5.2
def test_config_non_list(monkeypatch):
    patch_config(monkeypatch, {"terminal": "kitty"})
    patch_which(monkeypatch, "alacritty")
    assert _terminal_template() == DEFAULT_TERMINALS[2]


# INVENTORY: terminal.5.3
def test_config_empty_list(monkeypatch):
    patch_config(monkeypatch, {"terminal": []})
    patch_which(monkeypatch, "xterm")
    assert _terminal_template() == DEFAULT_TERMINALS[4]


# INVENTORY: terminal.5.4
def test_config_non_string_token(monkeypatch):
    patch_config(monkeypatch, {"terminal": ["kitty", 3]})
    patch_which(monkeypatch, "foot")
    assert _terminal_template() == DEFAULT_TERMINALS[3]


# INVENTORY: terminal.5.5
def test_detection_first_match(monkeypatch):
    patch_config(monkeypatch, {})
    patch_which(monkeypatch, "foot")
    assert _terminal_template() == DEFAULT_TERMINALS[3]


# INVENTORY: terminal.5.6
def test_detection_fallback(monkeypatch):
    patch_config(monkeypatch, {})
    monkeypatch.setattr("nix_shell_gui.terminal.shutil.which", lambda _name: None)
    assert _terminal_template() == DEFAULT_TERMINALS[0]


# INVENTORY: terminal.5.7
def test_detection_missing_config(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "CONFIG_FILE", tmp_path / "missing.json")
    patch_which(monkeypatch, "alacritty")
    assert _terminal_template() == DEFAULT_TERMINALS[2]


# INVENTORY: terminal.4.1
def test_expand_command_replaces_placeholder_with_nix_args():
    template = ["kitty", "--", COMMAND_PLACEHOLDER]
    nix_args = ["/nix/var/nix/profiles/default/bin/nix", "run", "nixpkgs#adb"]
    assert expand_command(template, nix_args) == [
        "kitty",
        "--",
        "/nix/var/nix/profiles/default/bin/nix",
        "run",
        "nixpkgs#adb",
    ]


# INVENTORY: terminal.4.2
def test_expand_command_shell_quotes_command_string_placeholder():
    template = ["ghostty", "-e", "zsh", "-c", COMMAND_STRING_PLACEHOLDER]
    nix_args = ["/nix/var/nix/profiles/default/bin/nix", "shell", "nixpkgs#cowsay"]
    assert expand_command(template, nix_args) == [
        "ghostty",
        "-e",
        "zsh",
        "-c",
        "/nix/var/nix/profiles/default/bin/nix shell 'nixpkgs#cowsay'",
    ]


def test_terminal_template_defaults_are_known_terminals(monkeypatch):
    monkeypatch.setattr("nix_shell_gui.store.load_config", lambda: {})
    monkeypatch.setattr("nix_shell_gui.terminal.shutil.which", lambda name: None)
    template = _terminal_template()
    assert COMMAND_PLACEHOLDER in template or COMMAND_STRING_PLACEHOLDER in template
    assert template[0] in {"ghostty", "kitty", "alacritty", "foot", "xterm"}


# INVENTORY: terminal.5.1
def test_terminal_template_prefers_configured_list(monkeypatch):
    monkeypatch.setattr(
        "nix_shell_gui.store.load_config",
        lambda: {"terminal": ["wezterm", "start", "--", COMMAND_PLACEHOLDER]},
    )
    assert _terminal_template() == ["wezterm", "start", "--", COMMAND_PLACEHOLDER]
