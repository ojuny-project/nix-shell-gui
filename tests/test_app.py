import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "3.0")

from nix_shell_gui import app as app_module


# INVENTORY: gui.1.4
def test_gui_1_4(monkeypatch):
    events = []

    class FakeWindow:
        def show_all(self):
            events.append("show_all")

    class FakeApp:
        window = FakeWindow()

    monkeypatch.setattr(app_module, "NixAppStore", FakeApp)
    monkeypatch.setattr(app_module.Gtk, "main", lambda: events.append("main"))
    app_module.main()
    assert events == ["show_all", "main"]


# INVENTORY: gui.6.1
def test_gui_6_1():
    assert app_module.PAGE_SIZE == 200


# INVENTORY: gui.20.1
def test_gui_20_1():
    assert app_module.MODE_LABELS["gui"] == "launches directly"


# INVENTORY: gui.20.2
def test_gui_20_2():
    assert app_module.MODE_LABELS["tui"] == "launches in an external terminal"


# INVENTORY: gui.20.3
def test_gui_20_3():
    assert app_module.MODE_LABELS["cli"] == "opens a shell in an external terminal"


# INVENTORY: gui.20.4
def test_gui_20_4():
    assert set(app_module.MODE_LABELS) == {"gui", "tui", "cli"}


# INVENTORY: cli.2.1
def test_find_nix_path(monkeypatch):
    monkeypatch.setattr(
        app_module.shutil,
        "which",
        lambda name: "/usr/bin/nix" if name == "nix" else None,
    )
    assert app_module.find_nix() == "nix"


# INVENTORY: cli.2.2
def test_find_nix_system_path(monkeypatch):
    system_path = "/run/current-system/sw/bin/nix"
    monkeypatch.setattr(app_module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(app_module.os.path, "exists", lambda path: path == system_path)
    assert app_module.find_nix() == system_path


# INVENTORY: cli.2.3
def test_find_nix_user_profile(monkeypatch):
    user_path = app_module.NIX_BIN_CANDIDATES[2]
    monkeypatch.setattr(app_module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(app_module.os.path, "exists", lambda path: path == user_path)
    assert app_module.find_nix() == user_path
    assert "/etc/profiles/per-user/" in user_path


# INVENTORY: cli.2.4
def test_find_nix_default_profile(monkeypatch):
    default_path = "/nix/var/nix/profiles/default/bin/nix"
    monkeypatch.setattr(app_module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(app_module.os.path, "exists", lambda path: path == default_path)
    assert app_module.find_nix() == default_path


# INVENTORY: cli.2.5
def test_find_nix_absolute_requires_exist(monkeypatch):
    system_path = "/run/current-system/sw/bin/nix"
    user_path = app_module.NIX_BIN_CANDIDATES[2]
    monkeypatch.setattr(app_module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        app_module.os.path,
        "exists",
        lambda path: path != system_path and path == user_path,
    )
    assert app_module.find_nix() == user_path


# INVENTORY: cli.2.6
def test_find_nix_none(monkeypatch):
    monkeypatch.setattr(app_module.shutil, "which", lambda _name: None)
    monkeypatch.setattr(app_module.os.path, "exists", lambda _path: False)
    assert app_module.find_nix() is None
