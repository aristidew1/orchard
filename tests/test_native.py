"""`ios native` argument handling (no x86sim needed: the x86sim call is captured)."""

import pytest

from orchard import native
from orchard.cli import build_parser


def parse(*argv):
    return build_parser().parse_args(["native", *argv])


def test_phone_name_and_defaults():
    a = parse("stop")
    assert (a.model, a.os, a.gpu) == ("iphone16pro", "26", False)
    assert native.phone_name(a) == "orchard-iphone16pro-26"
    assert native.phone_name(parse("stop", "--model", "iphone17pro", "--os", "27")) == "orchard-iphone17pro-27"


def test_run_needs_an_app_or_a_project(capsys, monkeypatch):
    monkeypatch.setenv("ORCHARD_X86SIM", "/nonexistent/x86sim")
    a = parse("run")
    assert a.func(a) == 2
    assert "give --app" in capsys.readouterr().err


@pytest.mark.parametrize("argv,phone", [
    (["screenshot", "s.png"], "orchard-iphone16pro-26"),
    (["logs", "dev.orchard.App", "--follow"], "orchard-iphone16pro-26"),
    (["device", "list"], None),
])
def test_x_passes_through_with_the_phone(monkeypatch, argv, phone):
    monkeypatch.setenv("ORCHARD_X86SIM", "/opt/x86sim/cli")
    seen = {}
    monkeypatch.setattr(native.subprocess, "call", lambda cmd, env=None: seen.setdefault("cmd", cmd) and 0)
    a = parse("x", *argv)
    a.func(a)
    cmd = seen["cmd"]
    assert cmd[0] == "/opt/x86sim/cli"
    assert cmd[1:] == (["--phone", phone] if phone else []) + argv


def test_x_other_phone(monkeypatch):
    monkeypatch.setenv("ORCHARD_X86SIM", "/opt/x86sim/cli")
    seen = {}
    monkeypatch.setattr(native.subprocess, "call", lambda cmd, env=None: seen.setdefault("cmd", cmd) and 0)
    a = parse("x", "--phone", "other", "screenshot", "s.png")
    a.func(a)
    assert seen["cmd"][1:] == ["--phone", "other", "screenshot", "s.png"]


def test_gpu_needs_an_icd(monkeypatch, tmp_path):
    monkeypatch.setenv("ORCHARD_X86SIM", "/opt/x86sim/cli")
    monkeypatch.setenv("ORCHARD_X86SIM_GPU_ICD", str(tmp_path / "missing.json"))
    with pytest.raises(SystemExit, match="ORCHARD_X86SIM_GPU_ICD"):
        native._backend(parse("stop", "--gpu"))
    icd = tmp_path / "dzn_icd.json"
    icd.write_text("{}")
    monkeypatch.setenv("ORCHARD_X86SIM_GPU_ICD", str(icd))
    b = native._backend(parse("stop", "--gpu"))
    assert b.env["VK_ADD_DRIVER_FILES"] == str(icd)


def test_gpu_is_the_default_with_dozen_and_mtlvk(monkeypatch, tmp_path):
    icd, mtlvk = tmp_path / "dzn_icd.json", tmp_path / "mtlvk"
    icd.write_text("{}")
    mtlvk.write_text("")
    monkeypatch.setenv("ORCHARD_X86SIM_GPU_ICD", str(icd))
    monkeypatch.setenv("ORCHARD_X86SIM_MTLVK", str(mtlvk))
    assert native.use_gpu(parse("stop", "--os", "27")) is True
    assert native.use_gpu(parse("stop", "--os", "26")) is True           # 26.5 too since x86sim-26-gpu-final
    assert native.use_gpu(parse("stop", "--os", "26", "--cpu")) is False
    assert native.use_gpu(parse("stop", "--os", "27", "--cpu")) is False
    assert native.use_gpu(parse("stop", "--os", "26", "--gpu")) is True
    monkeypatch.setenv("ORCHARD_X86SIM_MTLVK", str(tmp_path / "none"))  # no patched mtlvk: no GPU by default
    assert native.use_gpu(parse("stop", "--os", "27")) is False


@pytest.fixture
def x020(monkeypatch, tmp_path):
    """x86sim 0.20 on a data root of its own, whose x86sim.env names Dozen (scripts/x86sim-v020.sh)."""
    data = tmp_path / "data"
    (data / "app/0.20.0").mkdir(parents=True)
    dzn = tmp_path / "dzn_icd.x86_64.json"
    dzn.write_text("{}")
    (data / "x86sim.env").write_text(f"export VK_ADD_DRIVER_FILES={dzn}:/lvp.json\n")
    w = tmp_path / "x020"
    w.write_text(f"#!/bin/bash\nexport X86SIM_DATA={data}\n")
    monkeypatch.setenv("ORCHARD_X86SIM", str(w))
    monkeypatch.delenv("VK_ADD_DRIVER_FILES", raising=False)
    monkeypatch.delenv("ORCHARD_X86SIM_GPU_ICD", raising=False)
    # orchard's own Dozen and mtlvk are installed too, for 0.11.0
    old = tmp_path / "old"
    old.mkdir()
    (old / "mtlvk").write_text("")
    monkeypatch.setenv("ORCHARD_X86SIM_MTLVK", str(old / "mtlvk"))
    return dzn


def test_x86sim_0_18_and_later_get_none_of_orchards_gpu_parts(x020):
    b = native._backend(parse("stop", "--os", "27"))
    assert b.wants_gpu() is True
    assert not {"VK_ADD_DRIVER_FILES", "X86SIM_MTLVK", "MESA_VK_IGNORE_CONFORMANCE_WARNING"} & set(b.env)
    b = native._backend(parse("stop", "--os", "27", "--cpu"))
    assert b.wants_gpu() is False


def test_x86sim_0_20_without_a_gpu_renders_on_the_cpu_by_default(x020, monkeypatch):
    x020.unlink()                                              # no Dozen
    monkeypatch.setattr(native, "host_gpu", lambda b, f=native.host_gpu: f(b) and not list(native.Path("/dev/dri").glob("renderD*")))
    assert native._backend(parse("stop", "--os", "27")).wants_gpu() is False
    assert native._backend(parse("stop", "--os", "27", "--gpu")).wants_gpu() is True   # asked: x86sim says what it finds


def test_run_sdk_option_reaches_the_build(monkeypatch, tmp_path):
    from orchard.backends import BuildOutcome
    from orchard.backends.x86sim import X86simBackend
    monkeypatch.setenv("ORCHARD_X86SIM", "/nonexistent/x86sim")
    seen = {}

    def build(self, *args, **kw):
        seen.update(sdk=self.sdk, os=self.device_spec.os, defaulted=self.sdk_defaulted)
        return BuildOutcome(False, 0.0, 2, None, ["stop here"], [], "", [])

    monkeypatch.setattr(X86simBackend, "build", build)
    monkeypatch.delenv("ORCHARD_X86SIM_SDK", raising=False)
    a = parse("run", "-project", str(tmp_path / "App.xcodeproj"), "-scheme", "App", "--sdk", "26.5", "--os", "26")
    assert a.func(a) == 1
    # an explicit --sdk is taken as given: the default's "only with a fitting Swift" guard does not apply
    assert seen == {"sdk": "26.5", "os": "26", "defaulted": False}
    monkeypatch.setenv("ORCHARD_X86SIM_SDK", "auto")
    a = parse("run", "-project", str(tmp_path / "App.xcodeproj"), "-scheme", "App")
    assert a.func(a) == 1 and seen["sdk"] == "auto"


class _Gpu:
    """A backend whose `x86sim gpu --json` answers from a list (one answer per call) and records restarts."""

    def __init__(self, *labels):
        self.labels, self.calls = list(labels), []

    def x(self, *args, phone=None, timeout=600):
        import json
        from types import SimpleNamespace
        self.calls.append(list(args))
        if args[:2] == ("gpu", "--json"):
            label = self.labels.pop(0) if len(self.labels) > 1 else self.labels[0]
            return SimpleNamespace(ok=True, stdout=json.dumps({"phone": phone, "renders_on": label}), stderr="")
        return SimpleNamespace(ok=True, stdout="", stderr="")


def test_a_running_phone_on_the_cpu_is_restarted_on_the_gpu(capsys, monkeypatch):
    a = parse("stop")
    a.gpu = True
    # the new helper's record comes a moment after the boot: CPU once more, then the GPU
    b = _Gpu("CPU (llvmpipe)", "CPU (llvmpipe)", "Microsoft Direct3D12 (NVIDIA GeForce RTX 5070 Ti Laptop GPU) · discrete")
    monkeypatch.setattr(native.time, "sleep", lambda s: None)
    label = native.ensure_renderer(b, a, "orchard-iphone16pro-26")
    assert "NVIDIA" in label
    start = b.calls.index(["start", "orchard-iphone16pro-26", "--wait", "1800"])
    assert ["stop", "orchard-iphone16pro-26"] in b.calls[:start]
    out = capsys.readouterr()
    assert "renders on CPU (llvmpipe); restarting it on the GPU" in out.out and "warning" not in out.err


def test_a_phone_already_on_the_gpu_is_left_alone_and_a_fallback_is_said(capsys, monkeypatch):
    a = parse("stop")
    a.gpu = True
    b = _Gpu("Microsoft Direct3D12 (NVIDIA GeForce RTX 5070 Ti Laptop GPU) · discrete")
    native.ensure_renderer(b, a, "p")
    assert not any(c[0] == "start" for c in b.calls)
    # restarted, still on the CPU: read again for a while (the new helper says what it opened a few seconds after the
    # boot), then said, never hidden
    monkeypatch.setattr(native.time, "sleep", lambda s: None)
    b = _Gpu("CPU (llvmpipe)", "CPU (llvmpipe)")
    native.ensure_renderer(b, a, "p")
    assert sum(1 for c in b.calls if c[:2] == ["gpu", "--json"]) == 31
    assert "asked for the GPU but renders on the CPU" in capsys.readouterr().err
    a.gpu = False                                    # --cpu: a phone on the CPU stays
    b = _Gpu("CPU (llvmpipe)")
    native.ensure_renderer(b, a, "p")
    assert not any(c[0] == "start" for c in b.calls)
