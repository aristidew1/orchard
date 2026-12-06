"""x86sim backend helpers that need no x86sim installation (runtime choice, version, Metal shims)."""

import os
from pathlib import Path

import pytest

from orchard.backends.x86sim import X86simBackend


@pytest.fixture
def data_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    root = tmp_path / "x86sim"
    for name in ("ios-27.2-24B8117-arm64", "ios-26.4-23E00-arm64", "ios-26.5-23F77-arm64", "tvos-26.5-23L00-arm64"):
        (root / "runtimes" / name / "RuntimeRoot").mkdir(parents=True)
    (root / "runtimes" / "ios-26.6-23G00-arm64").mkdir(parents=True)   # not extracted: no RuntimeRoot
    (root / "app" / "0.11.0" / "darling-userns").mkdir(parents=True)
    return root


def test_runtime_for_picks_newest_extracted_ios_of_that_major(data_home):
    assert X86simBackend.runtime_for("26") == "26.5"
    assert X86simBackend.runtime_for("27") == "27.2"
    assert X86simBackend.runtime_for("18") is None


def test_describe_reads_version_from_appimage_name(data_home):
    d = X86simBackend(["/x/x86sim-0.11.0-x86_64.AppImage", "x86sim"]).describe()
    assert d["version"] == "0.11.0"
    assert "ios-26.5-23F77-arm64" in d["runtimes"] and "tvos-26.5-23L00-arm64" in d["runtimes"]


def test_describe_falls_back_to_installed_app(data_home):
    d = X86simBackend(["/root/x86sim/ios26/x26"]).describe()
    assert d["version"].startswith("0.11.0")


def test_metal_shims_only_with_the_script(data_home, tmp_path, monkeypatch):
    monkeypatch.delenv("ORCHARD_X86SIM_METAL", raising=False)
    monkeypatch.delenv("X86SIM_PREFIX", raising=False)
    assert X86simBackend._metal_shims({}) is None
    script = tmp_path / "linux-metal.sh"
    script.write_text("#!/bin/sh\n")
    monkeypatch.setenv("ORCHARD_X86SIM_METAL", str(script))
    monkeypatch.setenv("ORCHARD_SCRATCH", str(tmp_path / "scratch"))
    env: dict = {}
    d = Path(X86simBackend._metal_shims(env))
    assert (d / "metal").read_text() == f'#!/bin/sh\nexec "{script}" metal "$@"\n'
    assert os.access(d / "metallib", os.X_OK)
    assert env["X86SIM_PREFIX"].endswith("app/0.11.0/darling-userns")
    path = X86simBackend(["x86sim"])._build_env()["PATH"].split(":")
    assert path[0] == str(d)


def _fake_x86sim(tmp_path, body):
    script = tmp_path / "fake-x86sim"
    script.write_text("#!/bin/sh\n" + body + "\n")
    script.chmod(0o755)
    return X86simBackend([str(script)])


def test_wait_appear_marker_first_stops_the_framebuffer_wait(tmp_path):
    import threading, time
    b = _fake_x86sim(tmp_path, "sleep 60")
    ev = threading.Event()
    threading.Timer(0.3, ev.set).start()
    t = time.monotonic()
    assert b._wait_appear("p", ev, 60) == "marker"
    assert time.monotonic() - t < 5


def test_wait_appear_framebuffer_when_no_marker(tmp_path):
    import threading
    b = _fake_x86sim(tmp_path, "exit 0")
    assert b._wait_appear("p", threading.Event(), 60) == "framebuffer"
