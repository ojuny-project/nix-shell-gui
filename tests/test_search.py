import dataclasses
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nix_shell_gui.search import (
    Package,
    SEARCH_TIMEOUT,
    SearchError,
    _attr_path,
    _dedupe,
    filter_catalog,
    load_catalog,
    parse_search_json,
    run_search,
)


class FakeProc:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def serve(monkeypatch, stdout="{}", stderr="", returncode=0):
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return FakeProc(stdout=stdout, stderr=stderr, returncode=returncode)

    monkeypatch.setattr("nix_shell_gui.search.subprocess.run", fake_run)
    return calls


def records(count, name_prefix="pkg"):
    return {
        f"nixpkgs:{name_prefix}{index}": {
            "pname": f"{name_prefix}{index:03d}",
            "version": "1.0",
        }
        for index in range(count)
    }


# INVENTORY: search.1.1
def test_package_field_order():
    fields = [field.name for field in dataclasses.fields(Package)]
    assert fields == ["attr_path", "name", "version", "description"]
    package = Package("firefox", "Firefox", "1.0", "browser")
    assert (
        package.attr_path,
        package.name,
        package.version,
        package.description,
    ) == ("firefox", "Firefox", "1.0", "browser")


# INVENTORY: search.1.2
def test_package_equality():
    base = Package("firefox", "Firefox", "1.0", "browser")
    assert base == Package("firefox", "Firefox", "1.0", "browser")
    assert base != Package("other", "Firefox", "1.0", "browser")
    assert base != Package("firefox", "Other", "1.0", "browser")
    assert base != Package("firefox", "Firefox", "2.0", "browser")
    assert base != Package("firefox", "Firefox", "1.0", "other")


# INVENTORY: search.1.3
def test_package_empty_version_and_description():
    package = Package("firefox", "Firefox", "", "")
    assert package.version == ""
    assert package.description == ""


# INVENTORY: search.1.4
def test_package_requires_all_fields():
    with pytest.raises(TypeError, match="missing 2 required"):
        Package("firefox", "Firefox")


# INVENTORY: search.2.1
def test_load_catalog_argv(monkeypatch):
    calls = serve(
        monkeypatch, stdout=json.dumps({"nixpkgs:firefox": {"pname": "firefox"}})
    )
    load_catalog("nix")
    assert calls[0][0] == ["nix", "search", "nixpkgs", "", "--json"]


# INVENTORY: search.2.2
def test_load_catalog_dedupes(monkeypatch):
    data = {
        "nixpkgs:firefox": {"pname": "firefox", "version": "1.0"},
        "nixpkgs:librewolf": {"pname": "firefox", "version": "1.0"},
    }
    serve(monkeypatch, stdout=json.dumps(data))
    result = load_catalog("nix")
    assert len(result) == 1
    assert result[0].attr_path == "firefox"


# INVENTORY: search.2.3
def test_load_catalog_has_no_limit(monkeypatch):
    serve(monkeypatch, stdout=json.dumps(records(201)))
    assert len(load_catalog("nix")) == 201


# INVENTORY: search.2.4
def test_load_catalog_error_message(monkeypatch):
    serve(monkeypatch, stderr="  boom  \n", returncode=1)
    with pytest.raises(SearchError, match="^boom$"):
        load_catalog("nix")


# INVENTORY: search.2.5
def test_load_catalog_blank_stderr(monkeypatch):
    serve(monkeypatch, stderr="   \n", returncode=1)
    with pytest.raises(SearchError, match="^nix search failed$"):
        load_catalog("nix")


# INVENTORY: search.3.1
def test_run_search_strips_query(monkeypatch):
    calls = serve(monkeypatch)
    run_search("nix", "  firefox  ")
    assert calls[0][0][3] == "firefox"


# INVENTORY: search.3.2
def test_run_search_empty_skips_subprocess(monkeypatch):
    def fail(*_args, **_kwargs):
        raise AssertionError("subprocess must not run")

    monkeypatch.setattr("nix_shell_gui.search.subprocess.run", fail)
    assert run_search("nix", "   ") == []


# INVENTORY: search.3.3
def test_run_search_argv(monkeypatch):
    calls = serve(monkeypatch)
    run_search("nix", "firefox")
    assert calls[0][0] == ["nix", "search", "nixpkgs", "firefox", "--json"]


# INVENTORY: search.3.4
def test_run_search_default_limit(monkeypatch):
    serve(monkeypatch, stdout=json.dumps(records(250)))
    assert len(run_search("nix", "pkg")) == 200


# INVENTORY: search.3.5
def test_run_search_passes_limit(monkeypatch):
    serve(monkeypatch, stdout=json.dumps(records(3)))
    assert len(run_search("nix", "pkg", limit=2)) == 2


# INVENTORY: search.3.6
def test_run_search_raises(monkeypatch):
    serve(monkeypatch, stderr="boom", returncode=1)
    with pytest.raises(SearchError, match="boom"):
        run_search("nix", "firefox")


# INVENTORY: search.4.1
def test_parse_prefers_pname_over_name(monkeypatch):
    data = {"nixpkgs:attr": {"pname": "p", "name": "n"}}
    result = parse_search_json(json.dumps(data))
    assert result[0].name == "p"


# INVENTORY: search.4.4
def test_parse_missing_version_is_empty(monkeypatch):
    data = {"nixpkgs:firefox": {"pname": "firefox"}}
    result = parse_search_json(json.dumps(data))
    assert result[0].version == ""


# INVENTORY: search.4.5
def test_parse_missing_description_is_empty(monkeypatch):
    data = {"nixpkgs:firefox": {"pname": "firefox"}}
    result = parse_search_json(json.dumps(data))
    assert result[0].description == ""


# INVENTORY: search.4.6
def test_parse_sorts_case_insensitively(monkeypatch):
    data = {
        "nixpkgs:beta": {"pname": "beta"},
        "nixpkgs:alpha": {"pname": "Alpha"},
    }
    result = parse_search_json(json.dumps(data))
    assert [package.name for package in result] == ["Alpha", "beta"]


# INVENTORY: search.4.7
def test_parse_empty_object(monkeypatch):
    assert parse_search_json("{}") == []


# INVENTORY: search.4.8
def test_parse_invalid_json(monkeypatch):
    with pytest.raises(json.JSONDecodeError):
        parse_search_json("{")


# INVENTORY: search.5.2
def test_version_like_requires_two_segments(monkeypatch):
    data = {
        "nixpkgs:one.first": {"pname": "1.2"},
        "nixpkgs:two.second": {"pname": "1"},
        "nixpkgs:three.third": {"pname": "12.3.4"},
    }
    names = {
        package.attr_path: package.name
        for package in parse_search_json(json.dumps(data))
    }
    assert names == {"one.first": "first", "two.second": "1", "three.third": "third"}


# INVENTORY: search.5.3
def test_parse_keeps_plain_pname(monkeypatch):
    data = {"nixpkgs:curl": {"pname": "curl"}}
    assert parse_search_json(json.dumps(data))[0].name == "curl"


# INVENTORY: search.5.5
def test_version_like_pname_keeps_version(monkeypatch):
    data = {
        "nixpkgs:linuxKernel.packages.ajantv2": {"pname": "17.5.0", "version": "0.23.4"}
    }
    result = parse_search_json(json.dumps(data))
    assert result[0].name == "ajantv2"
    assert result[0].version == "0.23.4"


# INVENTORY: search.6.5
def test_packages_key_strips_prefix():
    assert _attr_path("packages.x86_64-linux.htop") == "htop"


# INVENTORY: search.6.8
def test_empty_segments_dropped():
    assert _attr_path("nixpkgs#a..b") == "a.b"
    assert _attr_path("...") == ""


# INVENTORY: search.6.9
def test_plain_attr_unchanged():
    assert _attr_path("firefox") == "firefox"


# INVENTORY: search.7.2
def test_dedupe_keeps_versions():
    catalog = [
        Package("firefox", "firefox", "1.0", ""),
        Package("firefox", "firefox", "2.0", ""),
    ]
    assert len(_dedupe(catalog)) == 2


# INVENTORY: search.7.4
def test_dedupe_strips_all_runtime_prefixes():
    catalog = [
        Package("foo", "foo", "1.0", ""),
        Package("lua5.4.foo", "lua5.4-foo", "1.0", ""),
        Package("luajit.foo", "luajit-foo", "1.0", ""),
        Package("ocaml.foo", "ocaml5.2.0-foo", "1.0", ""),
        Package("node.foo", "node20-foo", "1.0", ""),
        Package("perl.foo", "perl5.38-foo", "1.0", ""),
        Package("ruby.foo", "ruby3-foo", "1.0", ""),
        Package("php.foo", "php8-foo", "1.0", ""),
    ]
    result = _dedupe(catalog)
    assert [package.attr_path for package in result] == ["foo"]


# INVENTORY: search.7.6
def test_dedupe_empty():
    assert _dedupe([]) == []


# INVENTORY: search.7.7
def test_dedupe_keeps_non_runtime_names():
    catalog = [
        Package("one", "lua-foo", "1.0", ""),
        Package("two", "lua-foo", "1.0", ""),
    ]
    result = _dedupe(catalog)
    assert len(result) == 1
    assert result[0].name == "lua-foo"


# INVENTORY: search.8.1
def test_filter_matches_attr_only():
    catalog = [Package("python3Packages.zed", "unrelated", "1.0", "nothing")]
    assert filter_catalog(catalog, "python3") == catalog


# INVENTORY: search.8.2
def test_filter_matches_name_only():
    catalog = [Package("unrelated.attr", "zebra", "1.0", "x")]
    assert filter_catalog(catalog, "zeb") == catalog


# INVENTORY: search.8.6
def test_filter_no_match():
    catalog = [
        Package("firefox", "firefox", "1.0", ""),
        Package("htop", "htop", "2.0", ""),
    ]
    assert filter_catalog(catalog, "zzzz") == []


# INVENTORY: search.8.7
def test_filter_returns_copy():
    catalog = [
        Package("firefox", "firefox", "1.0", ""),
        Package("htop", "htop", "2.0", ""),
    ]
    result = filter_catalog(catalog, "   ")
    assert result is not catalog
    result.clear()
    assert len(catalog) == 2


# INVENTORY: search.8.8
def test_filter_none_description():
    catalog = [Package("firefox", "firefox", "1.0", None)]
    assert filter_catalog(catalog, "fire") == catalog


# INVENTORY: search.9.1
def test_search_error_type():
    assert issubclass(SearchError, RuntimeError)


# INVENTORY: search.9.4
def test_both_search_functions_raise(monkeypatch):
    serve(monkeypatch, stderr="boom", returncode=1)
    with pytest.raises(SearchError):
        run_search("nix", "firefox")
    with pytest.raises(SearchError):
        load_catalog("nix")


# INVENTORY: search.10.1
def test_search_timeout_constant():
    assert SEARCH_TIMEOUT == 180


# INVENTORY: search.10.2
def test_both_calls_pass_timeout(monkeypatch):
    calls = serve(monkeypatch)
    run_search("nix", "firefox")
    load_catalog("nix")
    assert [call[1]["timeout"] for call in calls] == [180, 180]


# INVENTORY: search.10.3
def test_timeout_propagates(monkeypatch):
    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired("nix", SEARCH_TIMEOUT)

    monkeypatch.setattr("nix_shell_gui.search.subprocess.run", timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        run_search("nix", "firefox")


# INVENTORY: search.10.4
def test_timeout_covers_capture(monkeypatch):
    calls = serve(monkeypatch)
    run_search("nix", "firefox")
    assert calls[0][1]["timeout"] == 180
    assert calls[0][1]["capture_output"] is True
    assert calls[0][1]["text"] is True


# INVENTORY: search.11.3
def test_limit_above_count(monkeypatch):
    serve(monkeypatch, stdout=json.dumps(records(2)))
    assert len(parse_search_json(json.dumps(records(2)), limit=5)) == 2


# INVENTORY: search.11.4
def test_limit_zero(monkeypatch):
    assert parse_search_json(json.dumps(records(3)), limit=0) == []


# INVENTORY: search.6.1
def test_colon_key_parses_attr_path():
    assert _attr_path("nixpkgs:firefox") == "firefox"


# INVENTORY: search.6.2
def test_hash_key_parses_attr_path():
    assert _attr_path("nixpkgs#python3Packages.requests") == "python3Packages.requests"


# INVENTORY: search.6.3
def test_gt_key_parses_attr_path():
    assert _attr_path("nixpkgs>gimp") == "gimp"


# INVENTORY: search.6.4
def test_legacy_key_strips_system():
    assert _attr_path("legacyPackages.x86_64-linux.htop") == "htop"


# INVENTORY: search.6.6
# INVENTORY: search.6.7
def test_legacy_key_keeps_nested_attr():
    assert (
        _attr_path("legacyPackages.aarch64-linux.python3Packages.requests")
        == "python3Packages.requests"
    )


# INVENTORY: search.4.3
# INVENTORY: search.5.4
def test_parse_falls_back_to_attr_path_as_name():
    data = {
        "nixpkgs:mystery": {"description": "no name field"},
    }
    results = parse_search_json(json.dumps(data))
    assert results[0].name == "mystery"
    assert results[0].description == "no name field"


# INVENTORY: search.4.2
# INVENTORY: search.11.1
def test_parse_uses_pname_and_sorts_and_limits():
    data = {
        "nixpkgs:firefox": {
            "pname": "firefox",
            "version": "133.0.3",
            "description": "browser",
        },
        "nixpkgs:htop": {
            "pname": "htop",
            "version": "3.3.0",
            "description": "process viewer",
        },
        "nixpkgs:curl": {
            "name": "curl",
            "version": "8.9.0",
            "description": "transfer tool",
        },
    }
    results = parse_search_json(json.dumps(data), limit=2)
    assert [package.attr_path for package in results] == ["curl", "firefox"]
    assert results[0].name == "curl"
    assert results[1].version == "133.0.3"


# INVENTORY: search.7.1
# INVENTORY: search.7.5
def test_dedupe_keeps_first_of_duplicate_name_and_version():
    catalog = [
        Package("firefox", "firefox", "138.0", ""),
        Package("librewolf", "firefox", "138.0", ""),
        Package("foo", "foo", "1.0", ""),
        Package("python312Packages.foo", "foo", "1.0", ""),
    ]
    result = _dedupe(catalog)
    assert [package.attr_path for package in result] == ["firefox", "foo"]


# INVENTORY: search.5.1
def test_version_like_pname_falls_back_to_attr_basename():
    data = {
        "nixpkgs:linuxKernel.packages.linux_6_12.ajantv2": {
            "pname": "17.5.0",
            "version": "0.23.4",
        }
    }
    result = parse_search_json(json.dumps(data))
    assert result[0].name == "ajantv2"


# INVENTORY: search.7.3
def test_dedupe_collapses_runtime_scoped_python_duplicates():
    catalog = [
        Package("python313Packages.adb-shell", "python3.13-adb-shell", "0.4.4", ""),
        Package("python314Packages.adb-shell", "python3.14-adb-shell", "0.4.4", ""),
        Package(
            "python313Packages.adb-enhanced", "python3.13-adb-enhanced", "2.8.0", ""
        ),
    ]
    result = _dedupe(catalog)
    assert [package.attr_path for package in result] == [
        "python313Packages.adb-shell",
        "python313Packages.adb-enhanced",
    ]


# INVENTORY: search.8.3
# INVENTORY: search.8.4
def test_filter_matches_name_attr_and_description_case_insensitive():
    catalog = [
        Package("Firefox", "firefox", "1.0", "web browser"),
        Package("htop", "htop", "2.0", "process viewer"),
        Package("python3Packages.requests", "requests", "3.0", "HTTP library"),
    ]
    assert [p.attr_path for p in filter_catalog(catalog, "FIREFOX")] == ["Firefox"]
    assert [p.attr_path for p in filter_catalog(catalog, "process")] == ["htop"]
    assert [p.attr_path for p in filter_catalog(catalog, "requests")] == [
        "python3Packages.requests"
    ]


# INVENTORY: search.8.5
def test_filter_empty_query_returns_all():
    catalog = [
        Package("firefox", "firefox", "1.0", ""),
        Package("htop", "htop", "2.0", ""),
    ]
    assert len(filter_catalog(catalog, "   ")) == 2


# INVENTORY: search.11.2
def test_parse_with_no_limit_returns_all():
    data = {
        "nixpkgs:a": {"pname": "a"},
        "nixpkgs:b": {"pname": "b"},
    }
    assert len(parse_search_json(json.dumps(data), limit=None)) == 2
