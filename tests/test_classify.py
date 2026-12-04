import json
import subprocess
from pathlib import Path

import pytest

from nix_shell_gui import classify
from nix_shell_gui.classify import (
    EVAL_TIMEOUT,
    SYSTEMS,
    _build_input_names,
    _classify,
    _desktop_files,
    _desktop_terminal_true,
    _has_desktop_file,
    _is_terminal_app,
    _query_build_inputs,
    nix_system,
)


class FakeProc:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def reset_caches():
    classify._mode_cache.clear()
    classify._build_input_cache.clear()


@pytest.fixture(autouse=True)
def clear_classify_caches():
    reset_caches()
    yield
    reset_caches()


def allow_eval(monkeypatch, stdout="[]", returncode=0):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return FakeProc(stdout=stdout, returncode=returncode)

    monkeypatch.setattr(classify.subprocess, "run", fake_run)
    return calls


def stub_inputs(monkeypatch, names):
    monkeypatch.setattr(classify, "_build_input_names", lambda _nix_bin, _attr: names)


def stub_no_store_path(monkeypatch):
    monkeypatch.setattr(
        classify.store, "store_paths", lambda _nix_bin, attrs: {a: None for a in attrs}
    )


# INVENTORY: classify.1.1
def test_systems_mapping(monkeypatch):
    for (system, machine), expected in SYSTEMS.items():
        monkeypatch.setattr(classify.platform, "system", lambda value=system: value)
        monkeypatch.setattr(classify.platform, "machine", lambda value=machine: value)
        assert nix_system() == expected


# INVENTORY: classify.1.2
def test_darwin_arm64(monkeypatch):
    monkeypatch.setattr(classify.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(classify.platform, "machine", lambda: "arm64")
    assert nix_system() == "aarch64-darwin"


# INVENTORY: classify.1.3
def test_unknown_platform_fallback(monkeypatch):
    monkeypatch.setattr(classify.platform, "system", lambda: "Windows")
    monkeypatch.setattr(classify.platform, "machine", lambda: "AMD64")
    assert nix_system() == "x86_64-linux"


# INVENTORY: classify.1.4
def test_system_in_eval_target(monkeypatch):
    monkeypatch.setattr(classify.platform, "system", lambda: "Linux")
    monkeypatch.setattr(classify.platform, "machine", lambda: "aarch64")
    calls = allow_eval(monkeypatch)
    _query_build_inputs("nix", "firefox")
    assert calls[0][0][3] == "nixpkgs#legacyPackages.aarch64-linux.firefox"


# INVENTORY: classify.2.1
def test_cache_stores_first_result(monkeypatch):
    monkeypatch.setattr(classify, "_classify", lambda _nix_bin, _attr: "gui")
    assert classify.classify("nix", "firefox") == "gui"
    assert classify._mode_cache == {"firefox": "gui"}


# INVENTORY: classify.2.2
def test_cache_second_call(monkeypatch):
    calls = []
    monkeypatch.setattr(
        classify,
        "_classify",
        lambda _nix_bin, _attr: calls.append(_attr) or "gui",
    )
    assert classify.classify("nix", "firefox") == "gui"
    assert classify.classify("nix", "firefox") == "gui"
    assert calls == ["firefox"]


# INVENTORY: classify.2.3
def test_cache_per_attr(monkeypatch):
    modes = {"firefox": "gui", "htop": "cli"}
    monkeypatch.setattr(classify, "_classify", lambda _nix_bin, attr: modes[attr])
    classify.classify("nix", "firefox")
    classify.classify("nix", "htop")
    assert classify._mode_cache == {"firefox": "gui", "htop": "cli"}


# INVENTORY: classify.2.4
def test_cache_ignores_nix_bin(monkeypatch):
    calls = []
    monkeypatch.setattr(
        classify,
        "_classify",
        lambda _nix_bin, _attr: calls.append(_nix_bin) or "gui",
    )
    classify.classify("/usr/bin/nix", "firefox")
    classify.classify("/run/current-system/sw/bin/nix", "firefox")
    assert calls == ["/usr/bin/nix"]


# INVENTORY: classify.3.1
def test_desktop_fast_path(tmp_path, monkeypatch):
    applications = tmp_path / "share" / "applications"
    applications.mkdir(parents=True)
    (applications / "gui.desktop").write_text("[Desktop Entry]\nName=Gui\n")
    monkeypatch.setattr(
        classify.store,
        "store_paths",
        lambda _nix_bin, attrs: {"firefox": str(tmp_path)},
    )
    monkeypatch.setattr(
        classify,
        "_build_input_names",
        lambda *_args: pytest.fail("build inputs must not be queried"),
    )
    assert _classify("nix", "firefox") == "gui"


# INVENTORY: classify.3.2
def test_terminal_desktop_blocks_fast_path(tmp_path, monkeypatch):
    applications = tmp_path / "share" / "applications"
    applications.mkdir(parents=True)
    (applications / "btop.desktop").write_text("[Desktop Entry]\nTerminal=true\n")
    monkeypatch.setattr(
        classify.store, "store_paths", lambda _nix_bin, attrs: {"btop": str(tmp_path)}
    )
    stub_inputs(monkeypatch, [])
    assert _classify("nix", "btop") == "cli"


# INVENTORY: classify.3.3
def test_no_store_path_skips_desktop(monkeypatch):
    stub_no_store_path(monkeypatch)
    monkeypatch.setattr(
        classify,
        "_desktop_files",
        lambda _path: pytest.fail("desktop files must not be read"),
    )
    stub_inputs(monkeypatch, [])
    assert _classify("nix", "firefox") == "cli"


# INVENTORY: classify.3.4
def test_missing_applications_dir(tmp_path):
    assert _has_desktop_file(str(tmp_path)) is False


# INVENTORY: classify.3.5
def test_non_desktop_ignored(tmp_path):
    applications = tmp_path / "share" / "applications"
    applications.mkdir(parents=True)
    (applications / "notes.txt").write_text("not a desktop file")
    assert _desktop_files(str(tmp_path)) == []
    assert _has_desktop_file(str(tmp_path)) is False


# INVENTORY: classify.3.6
def test_one_terminal_file_blocks(tmp_path, monkeypatch):
    applications = tmp_path / "share" / "applications"
    applications.mkdir(parents=True)
    (applications / "gui.desktop").write_text("[Desktop Entry]\nName=Gui\n")
    (applications / "btop.desktop").write_text("[Desktop Entry]\nTerminal=true\n")
    monkeypatch.setattr(
        classify.store, "store_paths", lambda _nix_bin, attrs: {"mixed": str(tmp_path)}
    )
    stub_inputs(monkeypatch, [])
    assert _is_terminal_app(str(tmp_path)) is True
    assert _classify("nix", "mixed") == "cli"


# INVENTORY: classify.4.1
def test_gui_prefix_group_one(monkeypatch):
    stub_no_store_path(monkeypatch)
    for name in ["gtk", "gtk3", "gtk4", "gtkmm", "libadwaita"]:
        stub_inputs(monkeypatch, [name])
        assert _classify("nix", "pkg") == "gui"


# INVENTORY: classify.4.2
def test_gui_prefix_group_two(monkeypatch):
    stub_no_store_path(monkeypatch)
    for name in [
        "qtbase",
        "qt5",
        "qt6",
        "libx11",
        "libxcb",
        "sdl2",
        "webkitgtk",
        "wxgtk",
        "electron",
        "gtksourceview",
    ]:
        stub_inputs(monkeypatch, [name])
        assert _classify("nix", "pkg") == "gui"


# INVENTORY: classify.4.3
def test_gui_prefix_case(monkeypatch):
    stub_no_store_path(monkeypatch)
    stub_inputs(monkeypatch, ["GTK3"])
    assert _classify("nix", "pkg") == "gui"


# INVENTORY: classify.4.4
def test_gui_prefix_anchored(monkeypatch):
    stub_no_store_path(monkeypatch)
    stub_inputs(monkeypatch, ["python-gtk"])
    assert _classify("nix", "pkg") == "cli"


# INVENTORY: classify.4.5
def test_gui_wins_over_tui(monkeypatch):
    stub_no_store_path(monkeypatch)
    stub_inputs(monkeypatch, ["gtk3", "ncurses"])
    assert _classify("nix", "pkg") == "gui"


# INVENTORY: classify.4.6
def test_empty_inputs_cli(monkeypatch):
    stub_no_store_path(monkeypatch)
    stub_inputs(monkeypatch, [])
    assert _classify("nix", "pkg") == "cli"


# INVENTORY: classify.5.1
def test_tui_prefixes(monkeypatch):
    stub_no_store_path(monkeypatch)
    for name in ["ncurses", "pdcurses", "termbox", "tvision"]:
        stub_inputs(monkeypatch, [name])
        assert _classify("nix", "pkg") == "tui"


# INVENTORY: classify.5.2
def test_tui_prefix_case(monkeypatch):
    stub_no_store_path(monkeypatch)
    stub_inputs(monkeypatch, ["NCURSES"])
    assert _classify("nix", "pkg") == "tui"


# INVENTORY: classify.5.3
def test_no_library_cli(monkeypatch):
    stub_no_store_path(monkeypatch)
    stub_inputs(monkeypatch, ["zlib", "openssl"])
    assert _classify("nix", "pkg") == "cli"


# INVENTORY: classify.6.1
def test_eval_target(monkeypatch):
    calls = allow_eval(monkeypatch, stdout='["gtk3"]')
    _query_build_inputs("nix", "firefox")
    assert calls[0][0][3] == f"nixpkgs#legacyPackages.{nix_system()}.firefox"
    assert calls[0][0][4] == "--apply"


# INVENTORY: classify.6.2
def test_apply_collects_three_inputs(monkeypatch):
    calls = allow_eval(monkeypatch, stdout='["gtk3", "ncurses", "openssl"]')
    assert _query_build_inputs("nix", "firefox") == ["gtk3", "ncurses", "openssl"]
    expression = calls[0][0][5]
    assert "buildInputs" in expression
    assert "nativeBuildInputs" in expression
    assert "propagatedBuildInputs" in expression


# INVENTORY: classify.6.3
def test_apply_filters_null(monkeypatch):
    calls = allow_eval(monkeypatch, stdout='["gtk3"]')
    result = _query_build_inputs("nix", "firefox")
    assert None not in result
    assert "builtins.filter (x: x != null)" in calls[0][0][5]


# INVENTORY: classify.6.4
def test_parse_json_list(monkeypatch):
    allow_eval(monkeypatch, stdout='["gtk3", "ncurses"]')
    result = _query_build_inputs("nix", "firefox")
    assert result == ["gtk3", "ncurses"]
    assert isinstance(result, list)


# INVENTORY: classify.6.5
def test_build_input_cache(monkeypatch):
    calls = allow_eval(monkeypatch)
    first = _build_input_names("nix", "firefox")
    second = _build_input_names("nix", "firefox")
    assert first == second == []
    assert len(calls) == 1
    assert classify._build_input_cache["firefox"] == []


# INVENTORY: classify.6.6
def test_classify_twice_one_eval(monkeypatch):
    stub_no_store_path(monkeypatch)
    calls = allow_eval(monkeypatch)
    _classify("nix", "firefox")
    _classify("nix", "firefox")
    assert len(calls) == 1


# INVENTORY: classify.6.7
def test_uninspectable_attr(monkeypatch):
    allow_eval(monkeypatch, stdout="{}", returncode=1)
    assert _query_build_inputs("nix", "firefox") == []


# INVENTORY: classify.7.1
def test_eval_timeout(monkeypatch):
    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("nix", EVAL_TIMEOUT)

    monkeypatch.setattr(classify.subprocess, "run", timeout)
    assert _query_build_inputs("nix", "firefox") == []


# INVENTORY: classify.7.2
def test_eval_nonzero(monkeypatch):
    allow_eval(monkeypatch, stdout='["gtk3"]', returncode=1)
    assert _query_build_inputs("nix", "firefox") == []


# INVENTORY: classify.7.3
def test_eval_invalid_json(monkeypatch):
    allow_eval(monkeypatch, stdout="not-json")
    assert _query_build_inputs("nix", "firefox") == []


# INVENTORY: classify.7.4
def test_eval_empty_output(monkeypatch):
    allow_eval(monkeypatch, stdout="")
    assert _query_build_inputs("nix", "firefox") == []


# INVENTORY: classify.7.5
def test_eval_timeout_constant():
    assert EVAL_TIMEOUT == 60


# INVENTORY: classify.8.1
def test_desktop_files_lists_all(tmp_path):
    applications = tmp_path / "share" / "applications"
    applications.mkdir(parents=True)
    first = applications / "gui.desktop"
    second = applications / "btop.desktop"
    first.write_text("[Desktop Entry]\n")
    second.write_text("[Desktop Entry]\n")
    assert sorted(_desktop_files(str(tmp_path))) == sorted([first, second])


# INVENTORY: classify.8.2
def test_desktop_files_missing_dir(tmp_path):
    assert _desktop_files(str(tmp_path)) == []


# INVENTORY: classify.8.4
def test_terminal_one(tmp_path):
    desktop = tmp_path / "app.desktop"
    desktop.write_text("[Desktop Entry]\nTerminal=1\n")
    assert _desktop_terminal_true(desktop) is True


# INVENTORY: classify.8.7
def test_terminal_case_and_space(tmp_path):
    desktop = tmp_path / "app.desktop"
    desktop.write_text("[Desktop Entry]\n  terminal=TRUE\n")
    assert _desktop_terminal_true(desktop) is True


# INVENTORY: classify.8.8
def test_terminal_invalid_utf8(tmp_path):
    desktop = tmp_path / "app.desktop"
    desktop.write_bytes(b"Terminal=true\n\xff\xfe")
    assert _desktop_terminal_true(desktop) is True


# INVENTORY: classify.8.3
def test_desktop_terminal_true_detects_terminal_flag(tmp_path: Path) -> None:
    desktop = tmp_path / "btop.desktop"
    desktop.write_text(
        "[Desktop Entry]\nType=Application\nName=btop\nExec=btop\nTerminal=true\n"
    )
    assert _desktop_terminal_true(desktop)


# INVENTORY: classify.8.5
# INVENTORY: classify.8.6
def test_desktop_terminal_true_false_and_missing(tmp_path: Path) -> None:
    false_file = tmp_path / "firefox.desktop"
    false_file.write_text("[Desktop Entry]\nType=Application\nTerminal=false\n")
    assert not _desktop_terminal_true(false_file)
    missing = tmp_path / "no-terminal.desktop"
    missing.write_text("[Desktop Entry]\nType=Application\nExec=firefox\n")
    assert not _desktop_terminal_true(missing)


# INVENTORY: classify.8.9
def test_is_terminal_app_checks_any_desktop_file(tmp_path: Path) -> None:
    applications = tmp_path / "share" / "applications"
    applications.mkdir(parents=True)
    (applications / "btop.desktop").write_text(
        "[Desktop Entry]\nType=Application\nTerminal=true\n"
    )
    assert _is_terminal_app(str(tmp_path))


def test_is_terminal_app_false_when_no_terminal_flag(tmp_path: Path) -> None:
    applications = tmp_path / "share" / "applications"
    applications.mkdir(parents=True)
    (applications / "firefox.desktop").write_text(
        "[Desktop Entry]\nType=Application\nTerminal=false\n"
    )
    assert not _is_terminal_app(str(tmp_path))
