import importlib
import json
import os
import subprocess
import time
from pathlib import Path

import pytest

from nix_shell_gui import store
from nix_shell_gui.classify import nix_system
from nix_shell_gui.search import Package


class FakeProc:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


@pytest.fixture(autouse=True)
def clear_store_caches():
    store._store_paths.clear()
    store._availability = {}
    yield
    store._store_paths.clear()
    store._availability = {}


@pytest.fixture
def reloaded_store(monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    original_home = os.environ.get("HOME")
    monkeypatch.setenv("HOME", str(home))
    importlib.reload(store)
    yield store, home
    if original_home is None:
        os.environ.pop("HOME", None)
    else:
        os.environ["HOME"] = original_home
    importlib.reload(store)


def serve_subprocess(monkeypatch, stdout="{}", stderr="", returncode=0):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return FakeProc(stdout=stdout, stderr=stderr, returncode=returncode)

    monkeypatch.setattr(store.subprocess, "run", fake_run)
    return calls


def pairs_hook(pairs):
    return pairs


# INVENTORY: store.1.1
def test_config_dir(reloaded_store):
    module, home = reloaded_store
    assert module.CONFIG_DIR == home / ".config" / "nix-shell-gui"


# INVENTORY: store.1.2
def test_state_file_names(reloaded_store):
    module, _home = reloaded_store
    assert module.FAVOURITES_FILE.name == "favourites.json"
    assert module.CONFIG_FILE.name == "config.json"
    assert module.CATALOG_FILE.name == "catalog.json"
    assert module.OFFLINE_FILE.name == "offline.json"


# INVENTORY: store.1.3
def test_state_paths_under_config(reloaded_store):
    module, _home = reloaded_store
    for path in (
        module.FAVOURITES_FILE,
        module.CONFIG_FILE,
        module.CATALOG_FILE,
        module.OFFLINE_FILE,
    ):
        assert path.parent == module.CONFIG_DIR


# INVENTORY: store.1.4
def test_state_names_match_readme(reloaded_store):
    module, _home = reloaded_store
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text()
    for name in (
        module.FAVOURITES_FILE.name,
        module.CATALOG_FILE.name,
        module.OFFLINE_FILE.name,
        module.CONFIG_FILE.name,
    ):
        assert name in readme


# INVENTORY: store.1.5
def test_home_expanded_at_import(reloaded_store):
    module, home = reloaded_store
    parts = module.CONFIG_DIR.parts
    assert home.name in parts
    assert ".config" in parts
    assert parts.index(home.name) < parts.index(".config")


# INVENTORY: store.2.1
def test_load_config_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "CONFIG_FILE", tmp_path / "missing.json")
    assert store.load_config() == {}


# INVENTORY: store.2.2
def test_load_config_invalid_json(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text("{")
    monkeypatch.setattr(store, "CONFIG_FILE", path)
    assert store.load_config() == {}


# INVENTORY: store.2.3
def test_load_config_non_object(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text("[]")
    monkeypatch.setattr(store, "CONFIG_FILE", path)
    assert store.load_config() == {}


# INVENTORY: store.2.4
def test_load_config_valid(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    data = {"terminal": ["kitty", "--", "{command}"]}
    path.write_text(json.dumps(data))
    monkeypatch.setattr(store, "CONFIG_FILE", path)
    assert store.load_config() == data


# INVENTORY: store.2.5
def test_load_config_empty_file(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text("")
    monkeypatch.setattr(store, "CONFIG_FILE", path)
    assert store.load_config() == {}


# INVENTORY: store.2.6
def test_load_config_permission_denied(tmp_path, monkeypatch):
    if os.geteuid() == 0:
        pytest.skip("permission checks need a non-root user")
    path = tmp_path / "config.json"
    path.write_text("{}")
    path.chmod(0)
    monkeypatch.setattr(store, "CONFIG_FILE", path)
    with pytest.raises(PermissionError):
        store.load_config()


# INVENTORY: store.3.1
def test_load_favourites_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "FAVOURITES_FILE", tmp_path / "missing.json")
    assert store.load_favourites() == set()


# INVENTORY: store.3.2
def test_load_favourites_invalid_json(tmp_path, monkeypatch):
    path = tmp_path / "favourites.json"
    path.write_text("{")
    monkeypatch.setattr(store, "FAVOURITES_FILE", path)
    assert store.load_favourites() == set()


# INVENTORY: store.3.3
def test_load_favourites_dedupes(tmp_path, monkeypatch):
    path = tmp_path / "favourites.json"
    path.write_text('["b", "a", "a"]')
    monkeypatch.setattr(store, "FAVOURITES_FILE", path)
    assert store.load_favourites() == {"a", "b"}


# INVENTORY: store.3.4
def test_load_favourites_empty_file(tmp_path, monkeypatch):
    path = tmp_path / "favourites.json"
    path.write_text("")
    monkeypatch.setattr(store, "FAVOURITES_FILE", path)
    assert store.load_favourites() == set()


# INVENTORY: store.3.5
def test_favourites_roundtrip(tmp_path, monkeypatch):
    config = tmp_path / "config"
    monkeypatch.setattr(store, "CONFIG_DIR", config)
    monkeypatch.setattr(store, "FAVOURITES_FILE", config / "favourites.json")
    store.save_favourites({"firefox", "htop"})
    assert store.load_favourites() == {"firefox", "htop"}


# INVENTORY: store.3.6
def test_load_favourites_object(tmp_path, monkeypatch):
    path = tmp_path / "favourites.json"
    path.write_text('{"b": 1, "a": 2}')
    monkeypatch.setattr(store, "FAVOURITES_FILE", path)
    assert store.load_favourites() == {"a", "b"}


# INVENTORY: store.4.1
def test_save_favourites_creates_dir(tmp_path, monkeypatch):
    config = tmp_path / "missing" / "nested"
    monkeypatch.setattr(store, "CONFIG_DIR", config)
    monkeypatch.setattr(store, "FAVOURITES_FILE", config / "favourites.json")
    store.save_favourites({"a"})
    assert config.is_dir()
    assert (config / "favourites.json").is_file()


# INVENTORY: store.4.2
def test_save_favourites_format(tmp_path, monkeypatch):
    config = tmp_path / "config"
    path = config / "favourites.json"
    monkeypatch.setattr(store, "CONFIG_DIR", config)
    monkeypatch.setattr(store, "FAVOURITES_FILE", path)
    store.save_favourites({"b", "a"})
    assert path.read_text() == json.dumps(["a", "b"], indent=2)


# INVENTORY: store.4.3
def test_save_favourites_empty(tmp_path, monkeypatch):
    config = tmp_path / "config"
    path = config / "favourites.json"
    monkeypatch.setattr(store, "CONFIG_DIR", config)
    monkeypatch.setattr(store, "FAVOURITES_FILE", path)
    store.save_favourites(set())
    assert path.read_text() == "[]"


# INVENTORY: store.4.4
def test_save_favourites_overwrites(tmp_path, monkeypatch):
    config = tmp_path / "config"
    path = config / "favourites.json"
    monkeypatch.setattr(store, "CONFIG_DIR", config)
    monkeypatch.setattr(store, "FAVOURITES_FILE", path)
    store.save_favourites({"a"})
    store.save_favourites({"b"})
    assert json.loads(path.read_text()) == ["b"]


# INVENTORY: store.4.5
def test_save_favourites_no_newline(tmp_path, monkeypatch):
    config = tmp_path / "config"
    path = config / "favourites.json"
    monkeypatch.setattr(store, "CONFIG_DIR", config)
    monkeypatch.setattr(store, "FAVOURITES_FILE", path)
    store.save_favourites({"a"})
    assert path.read_bytes()[-1] != 0x0A


# INVENTORY: store.4.7
def test_save_favourites_permission_denied(tmp_path, monkeypatch):
    if os.geteuid() == 0:
        pytest.skip("permission checks need a non-root user")
    config = tmp_path / "config"
    config.mkdir()
    config.chmod(0o500)
    monkeypatch.setattr(store, "CONFIG_DIR", config)
    monkeypatch.setattr(store, "FAVOURITES_FILE", config / "favourites.json")
    with pytest.raises(PermissionError):
        store.save_favourites({"a"})


# INVENTORY: store.5.1
def test_catalog_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "CATALOG_FILE", tmp_path / "missing.json")
    assert store.load_catalog_cache() is None


# INVENTORY: store.5.2
def test_catalog_invalid_json(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    path.write_text("{")
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    assert store.load_catalog_cache() is None


# INVENTORY: store.5.3
def test_catalog_not_list(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    path.write_text("{}")
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    assert store.load_catalog_cache() is None


# INVENTORY: store.5.4
def test_catalog_item_without_attr(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    path.write_text('[{"name": "firefox"}]')
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    assert store.load_catalog_cache() is None


# INVENTORY: store.5.5
def test_catalog_non_object_item(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    path.write_text("[1]")
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    assert store.load_catalog_cache() is None


# INVENTORY: store.5.6
def test_catalog_name_defaults(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    path.write_text('[{"attr_path": "firefox"}]')
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    loaded = store.load_catalog_cache()
    assert loaded[0].name == "firefox"


# INVENTORY: store.5.7
def test_catalog_empty_defaults(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    path.write_text('[{"attr_path": "firefox", "name": "firefox"}]')
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    loaded = store.load_catalog_cache()
    assert loaded[0].version == ""
    assert loaded[0].description == ""


# INVENTORY: store.5.9
def test_catalog_empty_list(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    path.write_text("[]")
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    assert store.load_catalog_cache() == []


# INVENTORY: store.6.1
def test_catalog_one_space_indent(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    store.save_catalog_cache([Package("firefox", "firefox", "1.0", "browser")])
    lines = path.read_text().splitlines()
    assert lines[0] == "["
    assert lines[1] == " {"
    assert lines[2] == '  "attr_path": "firefox",'


# INVENTORY: store.6.2
def test_catalog_write_if_changed(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    catalog = [Package("firefox", "firefox", "1.0", "browser")]
    store.save_catalog_cache(catalog)
    before = path.stat()
    store.save_catalog_cache(catalog)
    after = path.stat()
    assert after.st_mtime_ns == before.st_mtime_ns
    assert after.st_ino == before.st_ino


# INVENTORY: store.6.3
def test_catalog_rewrite_on_change(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    store.save_catalog_cache([Package("firefox", "firefox", "1.0", "browser")])
    before = path.stat().st_mtime_ns
    time.sleep(0.01)
    store.save_catalog_cache([Package("firefox", "firefox", "2.0", "browser")])
    assert path.stat().st_mtime_ns > before
    assert json.loads(path.read_text())[0]["version"] == "2.0"


# INVENTORY: store.6.4
def test_catalog_creates_parent(tmp_path, monkeypatch):
    path = tmp_path / "missing" / "nested" / "catalog.json"
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    store.save_catalog_cache([Package("firefox", "firefox", "1.0", "")])
    assert path.is_file()


# INVENTORY: store.6.5
def test_catalog_unreadable_permission(tmp_path, monkeypatch):
    if os.geteuid() == 0:
        pytest.skip("permission checks need a non-root user")
    path = tmp_path / "catalog.json"
    path.write_text("[]")
    path.chmod(0)
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    with pytest.raises(PermissionError):
        store.save_catalog_cache([Package("firefox", "firefox", "1.0", "")])


# INVENTORY: store.6.6
def test_catalog_key_order(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    monkeypatch.setattr(store, "CATALOG_FILE", path)
    store.save_catalog_cache([Package("firefox", "firefox", "1.0", "browser")])
    loaded = json.loads(path.read_text(), object_pairs_hook=pairs_hook)
    assert [key for key, _value in loaded[0]] == [
        "attr_path",
        "name",
        "version",
        "description",
    ]


# INVENTORY: store.7.1
def test_availability_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "OFFLINE_FILE", tmp_path / "missing.json")
    assert store.load_availability_cache() == {}


# INVENTORY: store.7.2
def test_availability_invalid_json(tmp_path, monkeypatch):
    path = tmp_path / "offline.json"
    path.write_text("{")
    monkeypatch.setattr(store, "OFFLINE_FILE", path)
    assert store.load_availability_cache() == {}


# INVENTORY: store.7.3
def test_availability_not_object(tmp_path, monkeypatch):
    path = tmp_path / "offline.json"
    path.write_text("[]")
    monkeypatch.setattr(store, "OFFLINE_FILE", path)
    assert store.load_availability_cache() == {}


# INVENTORY: store.7.4
def test_availability_missing_key(tmp_path, monkeypatch):
    path = tmp_path / "offline.json"
    path.write_text('{"other": true}')
    monkeypatch.setattr(store, "OFFLINE_FILE", path)
    assert store.load_availability_cache() == {}


# INVENTORY: store.7.5
def test_availability_non_object(tmp_path, monkeypatch):
    path = tmp_path / "offline.json"
    path.write_text('{"available": []}')
    monkeypatch.setattr(store, "OFFLINE_FILE", path)
    assert store.load_availability_cache() == {}


# INVENTORY: store.7.6
def test_availability_coercion(tmp_path, monkeypatch):
    path = tmp_path / "offline.json"
    path.write_text('{"available": {"firefox": 1, "htop": 0, "x": "yes"}}')
    monkeypatch.setattr(store, "OFFLINE_FILE", path)
    assert store.load_availability_cache() == {
        "firefox": True,
        "htop": False,
        "x": True,
    }


# INVENTORY: store.7.7
def test_availability_loaded_at_import(reloaded_store):
    module, home = reloaded_store
    config = home / ".config" / "nix-shell-gui"
    config.mkdir(parents=True)
    (config / "offline.json").write_text('{"available": {"firefox": true}}')
    importlib.reload(module)
    assert module._availability == {"firefox": True}


# INVENTORY: store.8.2
def test_availability_sorted(tmp_path, monkeypatch):
    path = tmp_path / "offline.json"
    monkeypatch.setattr(store, "OFFLINE_FILE", path)
    store.save_availability({"zebra": True, "apple": False, "mango": True})
    loaded = json.loads(path.read_text(), object_pairs_hook=pairs_hook)
    available = dict(loaded)["available"]
    assert [key for key, _value in available] == ["apple", "mango", "zebra"]


# INVENTORY: store.8.3
def test_availability_indent(tmp_path, monkeypatch):
    path = tmp_path / "offline.json"
    monkeypatch.setattr(store, "OFFLINE_FILE", path)
    store.save_availability({"a": True})
    assert path.read_text() == '{\n "available": {\n  "a": true\n }\n}'


# INVENTORY: store.8.4
def test_availability_write_if_changed(tmp_path, monkeypatch):
    path = tmp_path / "offline.json"
    monkeypatch.setattr(store, "OFFLINE_FILE", path)
    store.save_availability({"a": True})
    before = path.stat().st_mtime_ns
    store.save_availability({"a": True})
    assert path.stat().st_mtime_ns == before


# INVENTORY: store.8.5
def test_availability_empty(tmp_path, monkeypatch):
    path = tmp_path / "offline.json"
    monkeypatch.setattr(store, "OFFLINE_FILE", path)
    store.save_availability({})
    assert json.loads(path.read_text()) == {"available": {}}


# INVENTORY: store.9.1
def test_is_available_unknown(monkeypatch):
    monkeypatch.setattr(store, "_availability", {"firefox": True})
    assert store.is_available("htop") is False


# INVENTORY: store.9.2
def test_is_available_true(monkeypatch):
    monkeypatch.setattr(store, "_availability", {"firefox": True})
    assert store.is_available("firefox") is True


# INVENTORY: store.9.3
def test_is_available_false(monkeypatch):
    monkeypatch.setattr(store, "_availability", {"htop": False})
    assert store.is_available("htop") is False


# INVENTORY: store.9.4
def test_is_available_reads_current_map(monkeypatch):
    monkeypatch.setattr(store, "_availability", {"firefox": False})
    store._availability = {"firefox": True}
    assert store.is_available("firefox") is True


# INVENTORY: store.10.1
def test_store_entry_count(monkeypatch):
    monkeypatch.setattr(store.os, "listdir", lambda _path: ["a", "b", "c", "d", "e"])
    assert store.store_entry_count() == 5


# INVENTORY: store.10.2
def test_store_entry_count_oserror(monkeypatch):
    def fail(_path):
        raise OSError

    monkeypatch.setattr(store.os, "listdir", fail)
    assert store.store_entry_count() == 0


# INVENTORY: store.10.3
def test_store_entry_count_empty(monkeypatch):
    monkeypatch.setattr(store.os, "listdir", lambda _path: [])
    assert store.store_entry_count() == 0


# INVENTORY: store.10.4
def test_store_entry_count_mixed(monkeypatch):
    monkeypatch.setattr(
        store.os, "listdir", lambda _path: ["d1", "d2", "d3", "f1", "f2"]
    )
    assert store.store_entry_count() == 5


# INVENTORY: store.11.1
def test_store_names_strip_hash(monkeypatch):
    monkeypatch.setattr(store.os, "listdir", lambda _path: ["abcdef-firefox-157.0"])
    monkeypatch.setattr(store.os.path, "isdir", lambda _path: True)
    assert store.store_names() == {"firefox-157.0"}


# INVENTORY: store.11.2
def test_store_names_skips_files(monkeypatch):
    monkeypatch.setattr(store.os, "listdir", lambda _path: ["abcdef-file"])
    monkeypatch.setattr(store.os.path, "isdir", lambda _path: False)
    assert store.store_names() == set()


# INVENTORY: store.11.3
def test_store_names_no_dash(monkeypatch):
    monkeypatch.setattr(store.os, "listdir", lambda _path: ["nodash"])
    monkeypatch.setattr(store.os.path, "isdir", lambda _path: True)
    assert store.store_names() == {"nodash"}


# INVENTORY: store.11.4
def test_store_names_empty_stripped(monkeypatch):
    monkeypatch.setattr(store.os, "listdir", lambda _path: ["abcdef-"])
    monkeypatch.setattr(store.os.path, "isdir", lambda _path: True)
    assert store.store_names() == set()


# INVENTORY: store.11.5
def test_store_names_oserror(monkeypatch):
    def fail(_path):
        raise OSError

    monkeypatch.setattr(store.os, "listdir", fail)
    assert store.store_names() == set()


# INVENTORY: store.11.6
def test_store_names_type(monkeypatch):
    monkeypatch.setattr(store.os, "listdir", lambda _path: ["abcdef-firefox-1.0"])
    monkeypatch.setattr(store.os.path, "isdir", lambda _path: True)
    assert isinstance(store.store_names(), set)


# INVENTORY: store.12.2
def test_availability_exact_name(monkeypatch):
    monkeypatch.setattr(store, "store_names", lambda: {"firefox"})
    catalog = [Package("firefox", "firefox", "1.0", "")]
    assert store.compute_availability(catalog) == {"firefox": True}


# INVENTORY: store.12.4
def test_availability_runtime_prefix(monkeypatch):
    monkeypatch.setattr(store, "store_names", lambda: {"python3.13-adb-shell-1.0"})
    catalog = [Package("python313Packages.adb-shell", "adb-shell", "1.0", "")]
    assert store.compute_availability(catalog) == {"python313Packages.adb-shell": True}


# INVENTORY: store.12.6
def test_availability_ignores_version(monkeypatch):
    monkeypatch.setattr(store, "store_names", lambda: {"foo-9.9"})
    catalog = [Package("foo", "foo", "1.0", "")]
    assert store.compute_availability(catalog) == {"foo": True}


# INVENTORY: errors.7.3
def test_unreadable_availability(monkeypatch):
    monkeypatch.setattr(store, "store_names", lambda: set())
    catalog = [
        Package("firefox", "firefox", "1.0", ""),
        Package("htop", "htop", "2.0", ""),
    ]
    assert store.compute_availability(catalog) == {"firefox": False, "htop": False}


# INVENTORY: store.13.1
def test_store_path_cache_hit(monkeypatch):
    calls = []
    monkeypatch.setattr(
        store,
        "_query_store_path",
        lambda _nix_bin, attr: calls.append(attr) or "/nix/store/other",
    )
    store._store_paths["firefox"] = "/nix/store/cached"
    assert store.store_path("nix", "firefox") == "/nix/store/cached"
    assert calls == []


# INVENTORY: store.13.2
def test_store_path_caches_none(monkeypatch):
    calls = []

    def query(_nix_bin, attr):
        calls.append(attr)
        return None

    monkeypatch.setattr(store, "_query_store_path", query)
    assert store.store_path("nix", "firefox") is None
    assert store.store_path("nix", "firefox") is None
    assert calls == ["firefox"]
    assert store._store_paths == {"firefox": None}


# INVENTORY: store.14.1
def test_batch_eval_attrs(monkeypatch):
    calls = serve_subprocess(
        monkeypatch,
        stdout=json.dumps(
            [{"name": "firefox", "success": True, "value": "/nix/store/firefox"}]
        ),
    )
    monkeypatch.setattr(
        store, "_existing_store_paths", lambda _nix_bin, paths: set(paths)
    )
    store._query_store_paths("nix", ["firefox", "htop"])
    assert calls[0][0][3] == f"nixpkgs#legacyPackages.{nix_system()}"
    expression = calls[0][0][5]
    assert '[ "firefox" "htop" ]' in expression
    assert "builtins.split" in expression
    assert "builtins.hasAttr" in expression


# INVENTORY: store.14.2
def test_batch_eval_dotted(monkeypatch):
    serve_subprocess(
        monkeypatch,
        stdout=json.dumps(
            [
                {
                    "name": "python3Packages.requests",
                    "success": True,
                    "value": "/nix/store/requests",
                }
            ]
        ),
    )
    monkeypatch.setattr(
        store, "_existing_store_paths", lambda _nix_bin, paths: set(paths)
    )
    result = store._query_store_paths("nix", ["python3Packages.requests"])
    assert result == {"python3Packages.requests": "/nix/store/requests"}


# INVENTORY: store.14.3
def test_batch_eval_drops_failed(monkeypatch):
    calls = serve_subprocess(
        monkeypatch,
        stdout=json.dumps([{"name": "firefox", "success": False, "value": None}]),
    )
    assert store._query_store_paths("nix", ["firefox"]) == {}
    assert len(calls) == 1


# INVENTORY: store.14.4
def test_batch_eval_tryeval(monkeypatch):
    serve_subprocess(
        monkeypatch,
        stdout=json.dumps([{"name": "firefox", "success": True, "value": None}]),
    )
    monkeypatch.setattr(store, "_existing_store_paths", lambda _nix_bin, paths: set())
    assert store._query_store_paths("nix", ["firefox"]) == {"firefox": None}


# INVENTORY: store.14.5
def test_batch_eval_nonzero(monkeypatch):
    serve_subprocess(monkeypatch, returncode=1)
    assert store._query_store_paths("nix", ["firefox"]) == {}


# INVENTORY: store.14.6
def test_batch_eval_invalid_json(monkeypatch):
    serve_subprocess(monkeypatch, stdout="not-json")
    assert store._query_store_paths("nix", ["firefox"]) == {}


# INVENTORY: store.14.7
def test_batch_eval_only_existing(monkeypatch):
    serve_subprocess(
        monkeypatch,
        stdout=json.dumps(
            [{"name": "firefox", "success": True, "value": "/nix/store/missing"}]
        ),
    )
    monkeypatch.setattr(store, "_existing_store_paths", lambda _nix_bin, paths: set())
    assert store._query_store_paths("nix", ["firefox"]) == {"firefox": None}


# INVENTORY: store.14.8
def test_batch_eval_timeout_constant():
    assert store.BATCH_EVAL_TIMEOUT == 300


# INVENTORY: store.14.9
def test_batch_eval_timeout(monkeypatch):
    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("nix", store.BATCH_EVAL_TIMEOUT)

    monkeypatch.setattr(store.subprocess, "run", timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        store._query_store_paths("nix", ["firefox"])


# INVENTORY: store.15.1
def test_existing_empty(monkeypatch):
    calls = serve_subprocess(monkeypatch)
    assert store._existing_store_paths("nix", []) == set()
    assert calls == []


# INVENTORY: store.15.2
def test_existing_argv(monkeypatch):
    calls = serve_subprocess(monkeypatch, stdout='{"/nix/store/a": {}}')
    store._existing_store_paths("nix", ["/nix/store/a"])
    assert calls[0][0] == [
        "nix",
        "path-info",
        "--option",
        "substitute",
        "false",
        "--json",
        "/nix/store/a",
    ]


# INVENTORY: store.15.3
def test_existing_nonzero(monkeypatch):
    serve_subprocess(monkeypatch, returncode=1)
    assert store._existing_store_paths("nix", ["/nix/store/a"]) == set()


# INVENTORY: store.15.4
def test_existing_invalid_json(monkeypatch):
    serve_subprocess(monkeypatch, stdout="not-json")
    assert store._existing_store_paths("nix", ["/nix/store/a"]) == set()


# INVENTORY: store.15.5
def test_existing_null_filter(monkeypatch):
    serve_subprocess(monkeypatch, stdout=json.dumps({"a": None, "b": {"narSize": 1}}))
    assert store._existing_store_paths("nix", ["a", "b"]) == {"b"}


# INVENTORY: store.15.6
def test_existing_timeout_propagates(monkeypatch):
    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("nix", store.PATH_INFO_TIMEOUT)

    monkeypatch.setattr(store.subprocess, "run", timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        store._existing_store_paths("nix", ["/nix/store/a"])


# INVENTORY: store.16.1
def test_single_path_argv(monkeypatch):
    calls = serve_subprocess(monkeypatch, stdout='{"/nix/store/firefox": {}}')
    store._query_store_path("nix", "firefox")
    assert calls[0][0] == ["nix", "path-info", "--json", "nixpkgs#firefox"]


# INVENTORY: store.16.2
def test_single_path_timeout(monkeypatch):
    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("nix", store.PATH_INFO_TIMEOUT)

    monkeypatch.setattr(store.subprocess, "run", timeout)
    assert store._query_store_path("nix", "firefox") is None


# INVENTORY: store.16.3
def test_single_path_nonzero(monkeypatch):
    serve_subprocess(monkeypatch, returncode=1)
    assert store._query_store_path("nix", "firefox") is None


# INVENTORY: store.16.4
def test_single_path_invalid_json(monkeypatch):
    serve_subprocess(monkeypatch, stdout="not-json")
    assert store._query_store_path("nix", "firefox") is None


# INVENTORY: store.16.5
def test_single_path_empty_object(monkeypatch):
    serve_subprocess(monkeypatch, stdout="{}")
    assert store._query_store_path("nix", "firefox") is None


# INVENTORY: store.16.6
def test_single_path_key(monkeypatch):
    serve_subprocess(monkeypatch, stdout=json.dumps({"a1-firefox": {}}))
    assert store._query_store_path("nix", "firefox") == "a1-firefox"


# INVENTORY: store.13.3
def test_store_paths_queries_only_unresolved_attrs(monkeypatch) -> None:
    queried: list[list[str]] = []
    monkeypatch.setattr(
        store,
        "_query_store_paths",
        lambda nix_bin, attrs: queried.append(attrs) or {a: None for a in attrs},
    )
    store._store_paths["firefox"] = "/nix/store/placeholder-firefox"
    result = store.store_paths("nix", ["firefox", "htop", "curl"])
    assert queried == [["htop", "curl"]]
    assert result == {
        "firefox": "/nix/store/placeholder-firefox",
        "htop": None,
        "curl": None,
    }


# INVENTORY: store.13.6
def test_store_paths_caches_between_calls(monkeypatch) -> None:
    queried: list[list[str]] = []
    monkeypatch.setattr(
        store,
        "_query_store_paths",
        lambda nix_bin, attrs: queried.append(attrs) or {a: None for a in attrs},
    )
    first = store.store_paths("nix", ["one", "two"])
    second = store.store_paths("nix", ["one", "two"])
    assert queried == [["one", "two"]]
    assert first == second == {"one": None, "two": None}


# INVENTORY: store.13.4
# INVENTORY: store.13.5
def test_store_paths_tolerates_partial_results(monkeypatch) -> None:
    monkeypatch.setattr(
        store, "_query_store_paths", lambda nix_bin, attrs: {"one": "/nix/store/one"}
    )
    result = store.store_paths("nix", ["one", "two", "three"])
    assert result == {
        "one": "/nix/store/one",
        "two": None,
        "three": None,
    }


# INVENTORY: store.5.8
# INVENTORY: store.6.7
def test_catalog_cache_roundtrip(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(store, "CATALOG_FILE", tmp_path / "catalog.json")
    catalog = [
        Package("firefox", "firefox", "157.0", "browser"),
        Package(
            "python313Packages.adb-shell", "python3.13-adb-shell", "1.0.2", "adb tools"
        ),
    ]
    store.save_catalog_cache(catalog)
    assert store.load_catalog_cache() == catalog


# INVENTORY: store.8.1
def test_availability_roundtrip(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(store, "OFFLINE_FILE", tmp_path / "offline.json")
    store.save_availability({"firefox": True, "htop": False})
    assert store.load_availability_cache() == {"firefox": True, "htop": False}


# INVENTORY: store.12.1
# INVENTORY: store.12.3
# INVENTORY: store.12.5
def test_compute_availability(monkeypatch) -> None:
    monkeypatch.setattr(
        store,
        "store_names",
        lambda: {"firefox-157.0", "nix-2.34.8", "python3.13-adb-shell-1.0.2"},
    )
    catalog = [
        Package("firefox", "firefox", "157.0", ""),
        Package("htop", "htop", "3.3.0", ""),
        Package("python313Packages.adb-shell", "python3.13-adb-shell", "1.0.2", ""),
        Package("nix-prefetch-git", "nix-prefetch-git", "3.1.3", ""),
    ]
    assert store.compute_availability(catalog) == {
        "firefox": True,
        "htop": False,
        "python313Packages.adb-shell": True,
        "nix-prefetch-git": False,
    }
