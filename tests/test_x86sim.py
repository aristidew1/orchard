"""x86sim backend helpers that need no x86sim installation (runtime choice, version, Metal shims)."""

import os
import subprocess
from pathlib import Path

import pytest

from orchard.backends import DeviceSpec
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
    b = X86simBackend(["x86sim"])
    assert b.runtime_for("26") == "26.5"
    assert b.runtime_for("27") == "27.2"
    assert b.runtime_for("18") is None


@pytest.fixture
def x020(tmp_path, monkeypatch, data_home):
    """An x86sim 0.20 beside the installed 0.11.0: a wrapper with a data root of its own, as scripts/x86sim-v020.sh
    makes it. Returns (wrapper, data root)."""
    monkeypatch.delenv("X86SIM_DATA", raising=False)
    data = tmp_path / "v020/data"
    (data / "runtimes/ios-27.3-24C1-arm64/RuntimeRoot").mkdir(parents=True)
    for v in ("0.9.0", "0.20.0"):
        (data / "app" / v / "darling-userns").mkdir(parents=True)
    dzn, lvp = tmp_path / "v020/dzn_icd.x86_64.json", tmp_path / "v020/x86sim_lvp_icd.json"
    dzn.write_text("{}")
    lvp.write_text("{}")
    (data / "x86sim.env").write_text(f"# comment VK=1\nexport VK_ADD_DRIVER_FILES={dzn}:{lvp}\nexport LD_LIBRARY_PATH=/usr/lib/wsl/lib\n")
    w = tmp_path / "x020"
    w.write_text(f"#!/bin/bash\n# X86SIM_DATA=/not/this\nexport X86SIM_DATA={data} X86SIM_CACHE={tmp_path}/v020/cache\nexec AppRun \"$@\"\n")
    return str(w), data


def test_a_wrapper_with_its_own_data_root_is_followed(x020, data_home):
    from orchard.backends import x86sim
    w, data = x020
    b = X86simBackend([w])
    assert b.data() == data
    assert b.version() == (0, 20, 0)                 # not 0.9.0, which sorts after it as text
    assert b.upstream_gpu() is True
    assert b.runtime_for("27") == "27.3" and b.runtime_for("26") is None
    assert b.describe()["version"].startswith("0.20.0") and b.describe()["runtimes"] == ["ios-27.3-24C1-arm64"]
    assert x86sim.env_file(data)["LD_LIBRARY_PATH"] == "/usr/lib/wsl/lib"
    old = X86simBackend(["/root/x86sim/x27-that-does-not-exist"])
    assert old.data() == data_home and old.version() == (0, 11, 0) and old.upstream_gpu() is False


def test_metal_shims_take_the_darling_of_the_x86sim_in_use(x020, tmp_path, monkeypatch):
    script = tmp_path / "linux-metal.sh"
    script.write_text("#!/bin/sh\n")
    monkeypatch.setenv("ORCHARD_X86SIM_METAL", str(script))
    monkeypatch.setenv("ORCHARD_SCRATCH", str(tmp_path / "scratch"))
    monkeypatch.delenv("X86SIM_PREFIX", raising=False)
    env = {}
    X86simBackend._metal_shims(env, x020[1])
    assert env["X86SIM_PREFIX"] == str(x020[1] / "app/0.20.0/darling-userns")


def test_command_order_orchard_x86sim_then_deployed_wrapper_then_path(tmp_path, monkeypatch):
    from orchard.backends import x86sim
    monkeypatch.setenv("X86SIM_DEPLOY", str(tmp_path / "deploy"))
    monkeypatch.delenv("ORCHARD_X86SIM", raising=False)
    monkeypatch.setattr(x86sim, "which", lambda name: "/usr/bin/x86sim")
    assert x86sim._find_x86sim() == ["/usr/bin/x86sim"]          # no deployment: PATH
    w = tmp_path / "deploy" / "x86sim"
    w.parent.mkdir()
    w.write_text("#!/bin/sh\n")
    assert x86sim._find_x86sim() == ["/usr/bin/x86sim"]          # not executable: not a deployment
    w.chmod(0o755)
    assert x86sim._find_x86sim() == [str(w)]                     # scripts/x86sim-deploy.sh's wrapper
    monkeypatch.setenv("ORCHARD_X86SIM", "/x/x86sim-0.11.0-x86_64.AppImage")
    assert x86sim._find_x86sim() == ["/x/x86sim-0.11.0-x86_64.AppImage", "x86sim"]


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
    body = (d / "metal").read_text()
    assert body.startswith("#!/bin/sh\n") and body.endswith(f'exec "{script}" metal "$@"\n')
    assert os.access(d / "metallib", os.X_OK)
    # one Metal container per Darling tree, unless the user names one
    script.write_text('#!/bin/sh\necho "$X86SIM_METAL_DPREFIX"\n')
    script.chmod(0o755)
    run = lambda **e: subprocess.run([str(d / "metal")], env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), **e},
                                     capture_output=True, text=True).stdout.strip()
    a, b = run(X86SIM_PREFIX="/root/x86sim/ios26/dar/darling-userns", X86SIM_SCRATCH="/s"), run(X86SIM_PREFIX="/other", X86SIM_SCRATCH="/s")
    assert a.startswith("/s/metal-prefix-") and b.startswith("/s/metal-prefix-") and a != b
    assert run(X86SIM_PREFIX="/other", X86SIM_SCRATCH="/s") == b
    assert run(X86SIM_PREFIX="/other").startswith(f"{tmp_path}/.cache/x86sim/metal-prefix-")
    assert run(X86SIM_PREFIX="/other", X86SIM_METAL_DPREFIX="/mine") == "/mine"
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


# -- tests: x86sim test's results.json read as xcodebuild's log is ------------------------------------------------------
RESULTS = {"targets": [
    {"name": "ProbeKitTests", "kind": "hosted", "tests": [
        {"class": "ProbeKitTests.ProbeKitTests", "name": "testJSONRoundTrip", "result": "passed"},
        {"class": "ProbeKitTests.ProbeKitTests", "name": "testExpectedFailureIsReported", "result": "expected_failure"},
        {"class": "ProbeKitTests.ProbeKitTests", "name": "testSkipped", "result": "skipped"},
        {"class": "ProbeKitTests.ProbeKitTests", "name": "testIntentionalFailure", "result": "failed"},
        {"class": "ProbeKitTests.ProbeKitSwiftTesting", "name": "addition()", "result": "passed", "swift_testing": True},
        {"class": "ProbeKitTests.ProbeKitSwiftTesting", "name": "positive(_:)", "result": "passed", "swift_testing": True},
    ]},
    {"name": "ProbeKitUITests", "kind": "ui", "tests": [
        {"class": "ProbeKitUITests.ProbeKitUITests", "name": "testTapIncrementsCounter", "result": "passed"},
    ]},
]}

XCODEBUILD_LOG = """\
Test Case '-[ProbeKitTests.ProbeKitTests testJSONRoundTrip]' passed (0.001 seconds).
Test Case '-[ProbeKitTests.ProbeKitTests testExpectedFailureIsReported]' passed (0.152 seconds).
Test Case '-[ProbeKitTests.ProbeKitTests testSkipped]' skipped (0.006 seconds).
Test Case '-[ProbeKitTests.ProbeKitTests testIntentionalFailure]' failed (0.016 seconds).
✔ Test addition() passed after 0.007 seconds.
✔ Test positive(_:) with 3 test cases passed after 0.008 seconds.
Test Case '-[ProbeKitUITests.ProbeKitUITests testTapIncrementsCounter]' passed (8.607 seconds).
"""


def test_results_cases_match_what_parse_test_cases_reads_from_xcodebuild():
    from orchard.backends.common import parse_test_cases
    cases = X86simBackend._results_cases(RESULTS)
    assert cases == parse_test_cases(XCODEBUILD_LOG)
    assert cases["ProbeKitTests/testExpectedFailureIsReported"] == "passed"
    assert cases["swift-testing/positive"] == "passed"
    assert cases["ProbeKitUITests/testTapIncrementsCounter"] == "passed"


def test_results_cases_a_failing_argument_wins_and_unknown_words_stay():
    cases = X86simBackend._results_cases({"targets": [{"name": "T", "tests": [
        {"class": "M.S", "name": "p(_:)", "result": "failed", "swift_testing": True},
        {"class": "M.S", "name": "p(_:)", "result": "passed", "swift_testing": True},
        {"name": "testCrash", "result": "crashed"}]}]})
    assert cases == {"swift-testing/p": "failed", "T/testCrash": "crashed"}


def _platforms(root):
    d = root / "swift-sdks/darwin.artifactbundle/Developer/Platforms"
    (d / "iPhoneSimulator.platform/Developer/Library/Frameworks/XCTest.framework").mkdir(parents=True)
    return d


def test_xctest_platforms_finds_the_darwin_sdk(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.delenv("X86SIM_XCTEST_PLATFORMS", raising=False)
    assert X86simBackend._xctest_platforms() is None
    swiftpm = _platforms(tmp_path / ".swiftpm")              # where SwiftPM registers it (x86sim test misses it)
    assert X86simBackend._xctest_platforms() == str(swiftpm)
    config = _platforms(tmp_path / "cfg" / "swiftpm")        # where x86sim test looks itself
    assert X86simBackend._xctest_platforms() == str(config)
    monkeypatch.setenv("X86SIM_XCTEST_PLATFORMS", str(swiftpm))
    assert X86simBackend._xctest_platforms() is None          # x86sim reads it


FAKE_TEST = r'''
echo "$@" >> "$FAKE_LOG"
case "$*" in
  "dev status"*) echo "ok      iOS SDK            iPhoneSimulator" ;;
  *build-for-testing*)
    [ -n "$FAKE_BUILD_FAIL" ] && { echo "x.swift:1:1: error: nope"; exit 65; }
    while [ $# -gt 0 ]; do [ "$1" = -derivedDataPath ] && dd=$2; shift; done
    mkdir -p "$dd/Build/Products" && touch "$dd/Build/Products/App_iphonesimulator27.2-arm64.xctestrun"
    echo "** TEST BUILD SUCCEEDED **" ;;
  *" test "*)
    while [ $# -gt 0 ]; do [ "$1" = --out ] && out=$2; shift; done
    mkdir -p "$out"
    [ -n "$FAKE_RESULTS" ] && cp "$FAKE_RESULTS" "$out/results.json"
    echo "Test Case '-[AppTests.AppTests testA]' failed (0.1 seconds)."
    exit 1 ;;
esac
'''


@pytest.fixture
def fake_test(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "argv.log"))
    monkeypatch.delenv("X86SIM_XCTEST_PLATFORMS", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("ORCHARD_X86SIM_METAL", raising=False)
    b = _fake_x86sim(tmp_path, FAKE_TEST)
    b.device = lambda spec: "the-phone"
    work = tmp_path / "work"
    work.mkdir()
    return b, work, tmp_path


def test_test_builds_for_testing_then_runs_the_xctestrun(fake_test, monkeypatch):
    import json
    b, work, tmp = fake_test
    platforms = _platforms(tmp / ".swiftpm")
    (tmp / "results.json").write_text(json.dumps(RESULTS))
    monkeypatch.setenv("FAKE_RESULTS", str(tmp / "results.json"))
    t = b.test(work, "App.xcodeproj", "App")
    assert not t.ok and t.returncode == 1
    assert t.cases == X86simBackend._results_cases(RESULTS)
    argv = (tmp / "argv.log").read_text().splitlines()
    build = next(l for l in argv if "build-for-testing" in l)
    assert f"-project App.xcodeproj -scheme App -destination generic/platform=iOS Simulator -derivedDataPath {work}/build/DerivedData" in build
    run_ = next(l for l in argv if " test " in l)
    assert run_.startswith("--phone the-phone test --xctestrun ")
    assert f"{work}/build/DerivedData/Build/Products/App_iphonesimulator27.2-arm64.xctestrun" in run_
    assert f"--platform {platforms}" in run_


def test_test_without_results_json_reads_the_printed_lines(fake_test, monkeypatch):
    b, work, tmp = fake_test
    monkeypatch.delenv("FAKE_RESULTS", raising=False)
    t = b.test(work, "App.xcworkspace", "App")
    assert t.cases == {"AppTests/testA": "failed"}
    assert "--platform" not in (tmp / "argv.log").read_text()


def test_test_build_failure_runs_nothing(fake_test, monkeypatch):
    b, work, tmp = fake_test
    monkeypatch.setenv("FAKE_BUILD_FAIL", "1")
    b.device = lambda spec: pytest.fail("no phone for a failed build")
    t = b.test(work, "App.xcodeproj", "App")
    assert (t.ok, t.returncode, t.cases) == (False, 65, {})
    assert "error: nope" in t.log_tail


def test_app_process_regex_tells_phones_apart(tmp_path):
    b = _fake_x86sim(tmp_path, 'echo /root/.local/share/x86sim/var/device-a64-orchard-bench-iphone1-2')
    rx = b._app_process("orchard-bench-iphone16pro-27", "Screens.app")
    root = "/Volumes/SystemRoot/root/.local/share/x86sim/var/"
    assert rx.search(root + "device-a64-orchard-bench-iphone1-2/data/Containers/Bundle/Application/AB-12/Screens.app/Screens")
    assert not rx.search(root + "device-a64-orchard-bench-iphone16pr/data/Containers/Bundle/Application/AB-12/Screens.app/Screens")
    # the AOT installer's command line names the bundle without a path inside it
    assert not rx.search("x86sim aot app install " + root + "device-a64-orchard-bench-iphone1-2/data/Containers/Bundle/Application/AB-12/Screens.app")


def test_sample_ps_accepts_a_regex():
    import re
    from orchard.procmon import _sample_ps
    rss, cpu = _sample_ps(re.compile(r"^\Z-never"))
    assert rss == 0.0 and cpu == {}


def _fake_screens(tmp_path, frames):
    """A fake x86sim whose `screenshot PATH` writes the next of `frames` (PIL images), then repeats the last."""
    from PIL import Image
    for i, im in enumerate(frames):
        im.save(tmp_path / f"frame{i}.png")
    counter = tmp_path / "n"
    counter.write_text("0")
    body = f'''c=$(cat {counter}); n=$c; last={len(frames) - 1}; [ "$n" -gt "$last" ] && n=$last
for a; do out="$a"; done
cp {tmp_path}/frame$n.png "$out"; echo $((c + 1)) > {counter}'''
    return _fake_x86sim(tmp_path, body)


def test_wait_frame_skips_black_and_waits_for_a_still_frame(tmp_path):
    from PIL import Image, ImageDraw
    black = Image.new("RGB", (120, 260), (0, 0, 0))
    half = Image.new("RGB", (120, 260), (0, 0, 0)); ImageDraw.Draw(half).rectangle((0, 0, 119, 100), fill=(255, 255, 255))
    full = Image.new("RGB", (120, 260), (0, 0, 0)); ImageDraw.Draw(full).rectangle((0, 0, 119, 200), fill=(255, 255, 255))
    b = _fake_screens(tmp_path, [black, black, half, full])
    assert b._wait_frame("p", cap=30, interval=0.01) == "stable"
    assert int((tmp_path / "n").read_text()) >= 6   # black, black, half, full, full, full


def test_wait_frame_gives_up_at_the_cap(tmp_path):
    from PIL import Image
    b = _fake_screens(tmp_path, [Image.new("RGB", (40, 80), (0, 0, 0))])
    assert b._wait_frame("p", cap=0.5, interval=0.01) == "cap"


def test_x86sim_tap_uses_device_pixels_and_the_phone_named_for_the_run(tmp_path, monkeypatch):
    log = tmp_path / "args"
    script = tmp_path / "fake-x86sim"
    script.write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
    script.chmod(0o755)
    monkeypatch.setenv("ORCHARD_X86SIM_PHONE", "orchard-fluid-iphone16pro-27")
    b = X86simBackend([str(script)])
    monkeypatch.setattr(b, "runtime_for", lambda os_major: "27.2")
    from orchard.backends import DeviceSpec
    spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "27", 3)
    assert b.tap(201, 437, spec) == {"ok": True}
    calls = log.read_text().splitlines()
    assert "--phone orchard-fluid-iphone16pro-27 tap 603 1311" in calls
    assert not any("orchard-bench" in c for c in calls)


def test_display_fps_reads_the_frame_ring(tmp_path, monkeypatch):
    from orchard.backends import DeviceSpec
    body = ('[ "$3" = fps ] && echo " [ring]: 150 frames seen (150 published) in 5.0 s; peak 1 s window 32 fps; '
            'gaps ms p50 33.3 p90 40.1 max 120.5"; exit 0')
    b = _fake_x86sim(tmp_path, body)
    b._phones["orchard-bench-iphone16pro-27"] = "27"
    monkeypatch.delenv("ORCHARD_X86SIM_PHONE", raising=False)
    d = b.display_fps(5, DeviceSpec("iphone16pro", "iPhone 16 Pro", "27", 3))
    assert d["fps"] == 30.0 and d["gap_ms_max"] == 120.5


def test_display_fps_without_a_frame_is_reported_not_raised(tmp_path, monkeypatch):
    from orchard.backends import DeviceSpec
    b = _fake_x86sim(tmp_path, '[ "$3" = fps ] && echo ": no frames"; exit 0')
    b._phones["orchard-bench-iphone16pro-27"] = "27"
    monkeypatch.delenv("ORCHARD_X86SIM_PHONE", raising=False)
    d = b.display_fps(5, DeviceSpec("iphone16pro", "iPhone 16 Pro", "27", 3))
    assert d["fps"] is None and "no frames" in d["error"]


def test_wait_frame_ignores_the_status_bar(tmp_path):
    from PIL import Image, ImageDraw
    # black content with a green battery in the status bar (x86sim-26-final navigation-light), then a drawn screen
    def phone(content):
        im = Image.new("RGB", (402, 874), (0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((340, 15, 370, 30), fill=(52, 199, 89))          # status bar battery (y < 54 pt at scale 1)
        if content:
            d.rectangle((20, 100, 380, 600), fill=(255, 255, 255))
        return im
    b = _fake_screens(tmp_path, [phone(False), phone(False), phone(False), phone(False), phone(True)])
    assert b._wait_frame("p", cap=30, interval=0.01, scale=1) == "stable"
    assert int((tmp_path / "n").read_text()) >= 7   # the 4 black frames are not taken as drawn


def test_launch_retries_an_install_that_got_no_answer_once(tmp_path, monkeypatch):
    import plistlib
    from orchard.backends import DeviceSpec
    app = tmp_path / "Fluidity.app"
    app.mkdir()
    (app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "dev.orchard.bench.Fluidity"}))
    n = tmp_path / "installs"
    n.write_text("0")
    body = f'''for a; do last="$a"; done
case " $* " in
  *" device list "*) echo "device-a64-p iPhone 16 Pro 1206x2622 iOS 27.2 orchard-bench-iphone16pro-27";;
  *" install "*) c=$(cat {n}); echo $((c + 1)) > {n}
     [ "$c" = 0 ] && {{ echo "x86sim install: no answer in 120 s (is the device booted?)" >&2; exit 1; }};;
  *" launch "*) echo "ORCHARD-EVENT appear x"; echo "ORCHARD-FLUIDITY-DONE";;
esac
exit 0'''
    b = _fake_x86sim(tmp_path, body)
    monkeypatch.delenv("ORCHARD_X86SIM_PHONE", raising=False)
    l = b.launch(app, device=DeviceSpec("iphone16pro", "iPhone 16 Pro", "27", 3), stop_when="ORCHARD-FLUIDITY-DONE")
    assert n.read_text().strip() == "2"
    assert l.lines[0].startswith("x86sim install retried after:") and "no answer" in l.lines[0]
    assert "ORCHARD-FLUIDITY-DONE" in l.lines


def test_launch_retries_a_launch_that_got_no_answer_once(tmp_path, monkeypatch):
    # x86sim-26-kotlin-pre: the first launch after the phone booted got "no answer in 50 s" and the run scored 0 of 81
    import plistlib
    from orchard.backends import DeviceSpec
    app = tmp_path / "KotlinKit.app"
    app.mkdir()
    (app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "dev.orchard.bench.KotlinKit"}))
    n = tmp_path / "launches"
    n.write_text("0")
    body = f'''case " $* " in
  *" device list "*) echo "device-a64-p iPhone 16 Pro 1206x2622 iOS 26.5 orchard-bench-iphone16pro-26";;
  *" launch "*) c=$(cat {n}); echo $((c + 1)) > {n}
     [ "$c" = 0 ] && {{ echo "x86sim launch: no answer in 50 s (is the device booted? see x86sim-openurl.log)" >&2; exit 1; }}
     echo "ORCHARD-PROBE-BEGIN"; echo "ORCHARD-PROBE-DONE";;
esac
exit 0'''
    b = _fake_x86sim(tmp_path, body)
    monkeypatch.delenv("ORCHARD_X86SIM_PHONE", raising=False)
    spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
    l = b.launch(app, device=spec, stop_when="ORCHARD-PROBE-DONE")
    assert n.read_text().strip() == "2"
    assert l.lines[0].startswith("x86sim launch retried after: x86sim launch: no answer in 50 s")
    assert "ORCHARD-PROBE-DONE" in l.lines and l.ok
    # a launch that answered is not repeated
    n.write_text("5")
    l = b.launch(app, device=spec, stop_when="ORCHARD-PROBE-DONE")
    assert n.read_text().strip() == "6" and not any("retried" in x for x in l.lines)


def test_wait_appear_stops_when_the_launch_ended(tmp_path):
    import threading, time
    b = _fake_x86sim(tmp_path, "sleep 60")
    t = time.monotonic()
    assert b._wait_appear("p", threading.Event(), 60, alive=lambda: False) == "exited"
    assert time.monotonic() - t < 5


def test_screenshot_goes_through_the_linux_filesystem(tmp_path):
    from PIL import Image
    Image.new("RGB", (4, 4), (1, 2, 3)).save(tmp_path / "frame0.png")
    b = _fake_screens(tmp_path, [Image.open(tmp_path / "frame0.png")])
    out = tmp_path / "results" / "shot.png"
    assert b._screenshot("p", str(out)) is True
    assert out.read_bytes() == (tmp_path / "frame0.png").read_bytes()
    empty = _fake_x86sim(tmp_path, "true")          # writes nothing: no shot
    assert empty._screenshot("p", str(tmp_path / "none.png")) is False


def test_device_does_not_reboot_a_running_phone(tmp_path, monkeypatch, data_home):
    log = tmp_path / "calls"
    # device list names the phone; `wait home 5` succeeds: no `start`
    b = _fake_x86sim(tmp_path, f'echo "$@" >> {log}; case "$*" in *"device list"*) echo "device-a64-x iPhone 16 Pro orchard-bench-iphone16pro-26";; esac; exit 0')
    b.device(__import__("orchard.backends", fromlist=["DeviceSpec"]).DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3))
    calls = log.read_text()
    assert "wait home 5" in calls and " start " not in f" {calls} "


def _renderer_phone(tmp_path, renders_on):
    log = tmp_path / "calls"
    body = (f'echo "$@" >> {log}; case "$*" in *"device list"*) echo "device-a64-x iPhone 16 Pro orchard-bench-iphone16pro-26";; '
            f'*"gpu --json"*) echo \'{{"renders_on": "{renders_on}"}}\';; esac; exit 0')
    return _fake_x86sim(tmp_path, body), log


def _phone_with_an_app_in_front(tmp_path, home_button_works):
    """A running phone on the CPU whose `wait home` fails until the home button is pressed or it is started again."""
    log, home = tmp_path / "calls", tmp_path / "home"
    log.write_text("")
    home.unlink(missing_ok=True)
    press = f"touch {home}" if home_button_works else "true"
    body = (f'echo "$@" >> {log}; case "$*" in *"device list"*) echo "device-a64-x iPhone 16 Pro orchard-bench-iphone16pro-26";; '
            f'*"gpu --json"*) echo \'{{"renders_on": "CPU (llvmpipe)"}}\';; *"button home"*) {press};; '
            f'start*) touch {home};; *"wait home"*) test -e {home}; exit;; esac; exit 0')
    return _fake_x86sim(tmp_path, body), log


def test_device_sends_a_running_phone_home_instead_of_rebooting_it(tmp_path, monkeypatch, data_home):
    # `ios native run` twice: the second time the app of the first is in front
    monkeypatch.delenv("VK_ADD_DRIVER_FILES", raising=False)
    monkeypatch.delenv("ORCHARD_X86SIM_PHONE", raising=False)
    spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
    b, log = _phone_with_an_app_in_front(tmp_path, home_button_works=True)
    b.device(spec)
    calls = log.read_text()
    assert "button home" in calls and "start orchard-bench" not in calls and "stop orchard-bench" not in calls
    # it does not come home: stopped, then started (after `start` alone, 0.20's `wait home` does not see the home screen)
    b, log = _phone_with_an_app_in_front(tmp_path, home_button_works=False)
    b.device(spec)
    calls = log.read_text()
    assert 0 < calls.index("stop orchard-bench") < calls.index("start orchard-bench")


def test_device_sets_the_benchmark_phone_to_the_cpu_and_restarts_one_on_the_gpu(tmp_path, monkeypatch, data_home):
    # x86sim.env may give every phone of the data root the GPU's environment (for the hub): the benchmark keeps lavapipe
    monkeypatch.delenv("VK_ADD_DRIVER_FILES", raising=False)
    monkeypatch.delenv("ORCHARD_X86SIM_PHONE", raising=False)
    spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
    b, log = _renderer_phone(tmp_path, "Microsoft Direct3D12 (NVIDIA GeForce RTX 5070 Ti Laptop GPU) · discrete")
    b.device(spec)
    calls = log.read_text()
    assert "--phone orchard-bench-iphone16pro-26 gpu set cpu" in calls
    assert "start orchard-bench-iphone16pro-26 --wait" in calls             # running on the GPU: restarted on the CPU
    b, log = _renderer_phone(tmp_path, "CPU (llvmpipe)")
    log.write_text("")
    b.device(spec)
    assert "start orchard-bench" not in log.read_text()                     # already on the CPU: used as it is


def test_device_sets_the_gpu_when_a_vulkan_driver_is_named(tmp_path, monkeypatch, data_home):
    monkeypatch.delenv("ORCHARD_X86SIM_PHONE", raising=False)
    monkeypatch.setenv("VK_ADD_DRIVER_FILES", "/opt/mesa-dzn/share/vulkan/icd.d/dzn_icd.x86_64.json")
    b, log = _renderer_phone(tmp_path, "CPU (llvmpipe)")
    b.device(DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3))
    calls = log.read_text()
    assert "gpu set auto" in calls and "start orchard-bench-iphone16pro-26 --wait" in calls


# -- ORCHARD_X86SIM_SDK: another Xcode's SDK beside the registered one --------------------------------------------

@pytest.fixture(autouse=True)
def _no_sdk_choice(monkeypatch):
    monkeypatch.delenv("ORCHARD_X86SIM_SDK", raising=False)
    monkeypatch.delenv("ORCHARD_X86SIM_SWIFT", raising=False)


def _bundle(root, version, xcode=None):
    import plistlib
    b = root / "darwin.artifactbundle"
    plat = b / "Developer/Platforms/iPhoneSimulator.platform/Developer"
    (plat / f"SDKs/iPhoneSimulator{version}.sdk").mkdir(parents=True)
    (plat / "SDKs/iPhoneSimulator.sdk").mkdir()                          # the version-less one does not count
    (plat / "Library/Frameworks/XCTest.framework").mkdir(parents=True)
    if xcode:
        (b / "version.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": xcode[0], "ProductBuildVersion": xcode[1]}))
    return b


@pytest.fixture
def sdks(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("SSU_RESOURCES", raising=False)
    reg = _bundle(tmp_path / ".swiftpm/swift-sdks", "27.2", ("27.2", "27B52"))
    side = tmp_path / "x86sim/sdk266"
    b265 = _bundle(side / "swiftpm/swift-sdks", "26.5", ("26.6", "17F113"))
    (side / "darwin-iPhoneOS26.5.xtoolsdk.SiriSSUKitModel/prefix").mkdir(parents=True)
    monkeypatch.delenv("ORCHARD_X86SIM_SDKS", raising=False)               # default: ~/x86sim/sdk*
    return reg, b265, side


def test_sdk_default_keeps_the_registered_bundle_and_sets_nothing(sdks, monkeypatch):
    from orchard.backends import x86sim
    reg, b265, _ = sdks
    monkeypatch.setenv("ORCHARD_X86SIM_SDK", "default")
    b = X86simBackend(["/x/x86sim"])
    b.device_spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
    assert b.sdk_bundle() is None and b._sdk_env() == {}
    assert "DARWIN_SDK_BUNDLE" not in b._build_env()
    assert b.describe_sdk() == {"choice": "default", "bundle": str(reg), "ios_sdk": "27.2", "xcode": "27.2 (27B52)"}
    assert x86sim.sdk_bundles() == [reg, b265]


def _sdk_swift(bundle, version):
    d = bundle / "Developer/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator.sdk/usr/lib/swift/Swift.swiftmodule"
    d.mkdir(parents=True)
    (d / "arm64-apple-ios-simulator.swiftinterface").write_text(
        f"// swift-interface-format-version: 1.0\n// swift-compiler-version: Apple Swift version {version} (swiftlang)\n")


def test_sdk_unset_is_auto_the_phones_ios_sdk_when_its_swift_is_at_hand(sdks, monkeypatch, tmp_path):
    # the default since x86sim-26-sdk265-swift633: Xcode 26.6's SDK with Swift 6.3.3 for the iOS 26.5 phone
    reg, b265, _ = sdks
    _sdk_swift(b265, "6.3.3")
    tc = tmp_path / "opt/swift-6.3.3/usr/bin"
    tc.mkdir(parents=True)
    (tc / "swiftc").write_text("#!/bin/sh\n")
    (tc / "swiftc").chmod(0o755)
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFTS", str(tmp_path / "opt/swift-6.3.3"))
    b = X86simBackend(["/x/x86sim"])
    assert (b.sdk, b.swift) == ("auto", "auto")
    b.device_spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
    assert b.sdk_bundle() == b265
    assert b._swift_settings() == [f"SWIFT_EXEC={tc / 'swiftc'}"]
    b.device_spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "27", 3)
    assert b.sdk_bundle() is None                    # no 27.x beside: the registered 27.2 SDK, as before
    # a build-only app (bench runner: no device) still builds for the run's iOS
    b.device_spec, b.run_os = None, "26"
    assert b.sdk_bundle() == b265 and b._swift_settings() == [f"SWIFT_EXEC={tc / 'swiftc'}"]


def test_runner_gives_the_backend_the_run_s_ios(monkeypatch, tmp_path):
    from orchard.bench import runner

    class Backend:
        device_spec = None
        run_os = None

    monkeypatch.setattr(runner, "get_backend", lambda name: Backend())
    r = runner.Runner("x86sim", tmp_path, os_version="26")
    assert r.backend.run_os == "26" and r.backend.device_spec.os == "26"


def test_sdk_unset_keeps_the_registered_bundle_without_a_fitting_swift(sdks, monkeypatch, tmp_path):
    # no Swift 6.3 installed: the default does not pair Xcode 26.6's SDK with Swift 6.4 (Swift Testing would not build),
    # while an explicit choice is taken as given
    reg, b265, _ = sdks
    _sdk_swift(b265, "6.3.3")
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFTS", str(tmp_path / "nowhere"))
    b = X86simBackend(["/x/x86sim"])
    b.device_spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
    assert b.sdk_bundle() is None
    monkeypatch.setenv("ORCHARD_X86SIM_SDK", "auto")
    b = X86simBackend(["/x/x86sim"])
    b.device_spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
    assert b.sdk_bundle() == b265


@pytest.mark.parametrize("choice", ["26.5", "26", str(Path("x86sim/sdk266")), "BUNDLE"])
def test_sdk_choice_by_version_or_path(sdks, monkeypatch, tmp_path, choice):
    reg, b265, side = sdks
    choice = str(b265) if choice == "BUNDLE" else (str(tmp_path / choice) if "/" in choice else choice)
    monkeypatch.setenv("ORCHARD_X86SIM_SDK", choice)
    b = X86simBackend(["/x/x86sim"])
    assert b.sdk_bundle() == b265
    env = b._build_env()
    assert env["DARWIN_SDK_BUNDLE"] == env["SWEETPAD_DARWIN_SDK"] == str(b265)
    assert env["SSU_RESOURCES"] == str(side / "darwin-iPhoneOS26.5.xtoolsdk.SiriSSUKitModel")
    assert b.describe_sdk()["xcode"] == "26.6 (17F113)" and b.describe_sdk()["ios_sdk"] == "26.5"
    assert X86simBackend._xctest_platforms(b265) == str(b265 / "Developer/Platforms")


def test_sdk_the_registered_bundle_by_version_gets_no_side_resources(sdks, monkeypatch):
    reg, _, _ = sdks
    monkeypatch.setenv("SSU_RESOURCES", "/mine")
    b = X86simBackend(["/x/x86sim"], sdk="27.2")
    assert b.sdk_bundle() == reg
    assert b._sdk_env() == {"DARWIN_SDK_BUNDLE": str(reg), "SWEETPAD_DARWIN_SDK": str(reg)}


def test_sdk_auto_follows_the_phone_and_falls_back_to_the_registered_one(sdks):
    from orchard.backends import DeviceSpec
    reg, b265, _ = sdks
    b = X86simBackend(["/x/x86sim"], sdk="auto")
    assert b.sdk_bundle() is None                                          # no phone yet: the registered SDK
    b.device_spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "26", 3)
    assert b.sdk_bundle() == b265
    b.device_spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "27", 3)
    assert b.sdk_bundle() == reg
    b.device_spec = DeviceSpec("iphone16pro", "iPhone 16 Pro", "18", 3)
    assert b.sdk_bundle() is None


@pytest.mark.parametrize("choice", ["18.4", "26.4", "nope", "/nonexistent/sdk"])
def test_sdk_a_choice_nothing_matches_fails_the_build_without_falling_back(sdks, tmp_path, choice):
    b = _fake_x86sim(tmp_path, 'echo "$@" >> ' + str(tmp_path / "argv.log"))
    b.sdk = choice
    o = b.build(tmp_path, "App.xcodeproj", "App")
    assert not o.ok and o.returncode == 2 and "ORCHARD_X86SIM_SDK=" in o.errors[0]
    assert not (tmp_path / "argv.log").exists()                            # nothing was built
    assert "error" in b.describe_sdk()
    t = b.test(tmp_path, "App.xcodeproj", "App")
    assert not t.ok and "ORCHARD_X86SIM_SDK=" in t.log_tail


# -- ORCHARD_X86SIM_SWIFT: another Swift compiler (opt-in) ----------------------------------------------------------

def _swiftc(root):
    s = root / "usr/bin/swiftc"
    s.parent.mkdir(parents=True)
    s.write_text("#!/bin/sh\necho 'Swift version 6.3.3 (swift-6.3.3-RELEASE)'\n")
    s.chmod(0o755)
    return s


def test_swift_empty_adds_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFT", "")
    b = X86simBackend(["/x/x86sim"])
    assert b._swift_settings() == [] and "swift" not in b.describe()


def test_swift_unset_is_auto_and_adds_nothing_for_the_registered_sdk(tmp_path, monkeypatch):
    monkeypatch.delenv("ORCHARD_X86SIM_SWIFT", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))                  # no SDK with interfaces of another Swift here
    b = X86simBackend(["/x/x86sim"])
    assert b.swift == "auto" and b._swift_settings() == []


def test_swift_toolchain_dir_becomes_swift_exec_on_the_build_line(tmp_path, monkeypatch, sdks):
    swiftc = _swiftc(tmp_path / "swift-6.3.3")
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFT", str(tmp_path / "swift-6.3.3"))
    log = tmp_path / "argv.log"
    b = _fake_x86sim(tmp_path, f'echo "$@" >> {log}')
    b.sdk = "26.5"                                                          # a chosen bundle: no `dev status`
    b.build(tmp_path, "App.xcodeproj", "App")
    line = log.read_text().strip().splitlines()[-1]
    assert line.endswith(f"SWIFT_EXEC={swiftc} build")
    assert b.describe_swift() == {"choice": str(tmp_path / "swift-6.3.3"), "swiftc": str(swiftc),
                                  "version": "Swift version 6.3.3 (swift-6.3.3-RELEASE)"}


def test_the_build_s_swift_resolves_packages_and_swift_build_keeps_x86sim_s(tmp_path, monkeypatch, sdks):
    """sweetpad's `swift package` runs the toolchain of SWIFT_EXEC (SwiftPM 6.3's dump-pif with --build-system
    swiftbuild, its libxml2.so.2 from ORCHARD_X86SIM_SWIFT_LIBS), swbuild gets the PATH without it."""
    root = tmp_path / "swift-6.3.3"
    _swiftc(root)
    libs = tmp_path / "libxml2"
    libs.mkdir()
    for tool in ("swift", "swift-package", "swift-build"):     # starts only with the libxml2 directory, echoes its argv
        f = root / "usr/bin" / tool
        f.write_text(f'#!/bin/sh\n[ "$LD_LIBRARY_PATH" = "{libs}" ] || exit 127\necho {tool} "$@"\n')
        f.chmod(0o755)
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFT", str(root))
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFT_LIBS", f"{tmp_path / 'none'}:{libs}")
    monkeypatch.setenv("ORCHARD_SCRATCH", str(tmp_path / "scratch"))
    monkeypatch.delenv("ORCHARD_X86SIM_METAL", raising=False)
    monkeypatch.delenv("X86SIM_SWBUILD_REAL", raising=False)
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
    b = X86simBackend(["/x/x86sim"], sdk="26.5")
    env = b._build_env()
    shim = env["PATH"].split(":")[0]
    assert shim.startswith(str(tmp_path / "scratch/orchard-x86sim-swiftpm-"))
    sh = lambda *argv, path=env["PATH"]: subprocess.run(list(argv), env={"PATH": path, "HOME": str(tmp_path)},
                                                        capture_output=True, text=True).stdout.strip()
    assert sh("swift", "package", "--package-path", "p", "dump-pif") == \
        "swift package --build-system swiftbuild --package-path p dump-pif"
    assert sh("swift", "package", "--build-system", "native", "dump-pif") == "swift package --build-system native dump-pif"
    assert sh("swift", "package", "resolve") == "swift package resolve"
    assert sh("swift-package", "dump-package") == "swift-package dump-package"
    # swbuild: the real one (here a script printing its PATH), without the shim directory
    real = tmp_path / "swbuild"
    real.write_text('#!/bin/sh\necho "$PATH"\n')
    real.chmod(0o755)
    monkeypatch.setenv("X86SIM_SWBUILD_REAL", str(real))
    env = b._build_env()
    assert sh(env["X86SIM_SWBUILD_REAL"]) == ":".join(env["PATH"].split(":")[1:])
    # a SwiftPM that does not start: x86sim's own resolves, as before
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFT_LIBS", str(tmp_path / "none"))
    from orchard.backends import x86sim
    x86sim._swiftpm_libs.cache_clear()
    env = b._build_env()
    assert not env["PATH"].split(":")[0].startswith(str(tmp_path / "scratch")) and "X86SIM_SWBUILD_REAL" not in env
    # x86sim's own Swift (no SWIFT_EXEC): nothing
    b.swift = ""
    assert "orchard-x86sim-swiftpm" not in b._build_env()["PATH"]


def test_swift_that_names_no_compiler_fails_the_build(tmp_path, monkeypatch, sdks):
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFT", str(tmp_path / "nowhere"))
    b = _fake_x86sim(tmp_path, 'echo "$@" >> ' + str(tmp_path / "argv.log"))
    o = b.build(tmp_path, "App.xcodeproj", "App")
    assert not o.ok and "ORCHARD_X86SIM_SWIFT=" in o.errors[0] and not (tmp_path / "argv.log").exists()


def _interface(bundle, version):
    d = bundle / "Developer/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator.sdk/usr/lib/swift/Swift.swiftmodule"
    d.mkdir(parents=True, exist_ok=True)
    (d / "arm64-apple-ios-simulator.swiftinterface").write_text(
        "// swift-interface-format-version: 1.0\n"
        f"// swift-compiler-version: Apple Swift version {version} effective-5.10 (swiftlang-{version}.1.2)\n")


def test_swift_auto_follows_the_sdk_s_swift(tmp_path, monkeypatch, sdks):
    from orchard.backends import x86sim
    reg, b265, _ = sdks
    _interface(reg, "6.4.2")
    _interface(b265, "6.3.2")
    own = tmp_path / ".local/share/x86sim-dev/toolchains/swift-6.4.2-RELEASE-ubuntu24.04"
    own.mkdir(parents=True)
    (tmp_path / ".local/share/x86sim-dev/swift").symlink_to(own)
    for v in ("6.2.4", "6.3.1", "6.3.3"):
        _swiftc(tmp_path / f"opt/swift-{v}")
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFTS", ":".join(str(tmp_path / f"opt/swift-{v}") for v in ("6.2.4", "6.3.1", "6.3.3")))
    assert x86sim.sdk_swift_version(b265) == "6.3"
    assert x86sim.swift_compiler("auto", b265) == str(tmp_path / "opt/swift-6.3.3/usr/bin/swiftc")   # the newest 6.3
    assert x86sim.swift_compiler("auto", reg) is None                   # x86sim's own 6.4.2 fits the 27.2 SDK
    assert x86sim.swift_compiler("auto") is None                        # no bundle chosen: the registered one
    b = X86simBackend(["/x/x86sim"], sdk="26.5")
    b.swift = "auto"
    assert b._swift_settings() == [f"SWIFT_EXEC={tmp_path / 'opt/swift-6.3.3/usr/bin/swiftc'}"]
    b.sdk = ""
    assert b._swift_settings() == [] and b.describe_swift()["swiftc"] is None
    monkeypatch.setenv("ORCHARD_X86SIM_SWIFTS", str(tmp_path / "opt/swift-6.2.4"))
    assert x86sim.swift_compiler("auto", b265) is None                  # no 6.3 installed: x86sim's own
