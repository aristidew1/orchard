"""The x86sim phone's display-path priority (orchard/backends/x86sim_prio.py): the setting, the report, and renicing
threads of this very process (raising a nice value never needs a privilege). No phone needed."""

import os
import threading

import pytest

from orchard.backends import x86sim_prio as prio


def test_setting(monkeypatch):
    monkeypatch.delenv("ORCHARD_X86SIM_NICE", raising=False)
    assert prio.nice_setting() == -5
    for off in ("0", "off", "no"):
        monkeypatch.setenv("ORCHARD_X86SIM_NICE", off)
        assert prio.nice_setting() is None
    monkeypatch.setenv("ORCHARD_X86SIM_NICE", "-8")
    assert prio.nice_setting() == -8


def test_describe_says_what_was_refused():
    assert prio.describe({}, -5) == "display path priority unchanged"
    s = prio.describe({"backboardd": (13, 0), "mtlvk": (19, 0)}, -5)
    assert s == "display path at nice -5 (threads: backboardd 13, mtlvk 19)"
    assert "2 threads refused" in prio.describe({"backboardd": (11, 2)}, -5)


@pytest.mark.skipif(not os.path.isdir("/proc/self/task"), reason="Linux /proc")
def test_renice_threads_of_a_process_and_no_phone():
    stop = threading.Event()
    th = threading.Thread(target=stop.wait, daemon=True)
    th.start()
    try:
        cur = os.getpriority(os.PRIO_PROCESS, 0)
        ok, bad = prio.renice_threads(os.getpid(), cur)       # the same value: allowed without a privilege
        assert ok >= 2 and bad == 0
    finally:
        stop.set()
    assert prio.display_path_pids("/nonexistent/device-a64-nophone") == {}
    assert prio.boost("/nonexistent/device-a64-nophone", nice=-5) == {}


def test_device_dir_from_a_guest_environment():
    env = (b"HOME=/x\0SIMULATOR_HOST_HOME=/Volumes/SystemRoot/root/.local/share/x86sim/var/device-a64-orchard-a-2/data\0"
           b"X=1")
    assert prio.device_dir_of(env) == "/root/.local/share/x86sim/var/device-a64-orchard-a-2"
    assert prio.device_dir_of(b"SIMULATOR_HOST_HOME=/srv/device-a64-b/data/") == "/srv/device-a64-b"
    assert prio.device_dir_of(b"HOME=/x") is None


def test_keep_renices_every_running_phone_and_its_apps(monkeypatch):
    """Phones found from their render servers (x86sim serve's hub starts them without orchard); an installed app is
    reniced with the display path and logged once, by its executable's name."""
    pids = {"/var/device-a64-p1": {11: "backboardd", 12: "mtlvk", 13: prio.APP_DIR},
            "/var/device-a64-p2": {21: "SpringBoard"}}
    calls = []
    monkeypatch.setattr(prio, "running_device_dirs", lambda: list(pids))
    monkeypatch.setattr(prio, "display_path_pids", lambda d, apps=(): (calls.append(apps), pids[d])[1])
    monkeypatch.setattr(prio, "renice_threads", lambda pid, nice: (pid % 10 + 1, 0))
    monkeypatch.setattr(prio, "_cmdline", lambda pid: "/x/data/Containers/Bundle/Application/U/My.app/My " if pid == 13 else "")
    logs = []
    last = prio.keep(nice=-5, once=True, log=logs.append)
    assert calls == [(prio.APP_DIR,), (prio.APP_DIR,)]
    assert last == {"/var/device-a64-p1": {"backboardd": (2, 0), "mtlvk": (3, 0), "app": (4, 0)},
                    "/var/device-a64-p2": {"SpringBoard": (2, 0)}}
    assert "device-a64-p1: My (pid 13) at nice -5, 4 threads" in logs
    assert len(logs) == 4


def test_keep_does_nothing_when_switched_off(monkeypatch):
    monkeypatch.setenv("ORCHARD_X86SIM_NICE", "off")
    monkeypatch.setattr(prio, "running_device_dirs", lambda: pytest.fail("scanned"))
    logs = []
    assert prio.keep(once=True, log=logs.append) == {}
    assert "unchanged" in logs[0]


def test_gpu_helper_found_by_its_socket_folder(tmp_path, monkeypatch):
    """Since x86sim 0.18 the GPU helper's command line names /run/user/<uid>/x86sim-st-<hash of the run folder>, up to
    0.17 the run folder itself; another phone's helper is not taken for this one's."""
    dev = tmp_path / "var/device-a64-p1"
    run = tmp_path / "var/run-a64-p1"
    run.mkdir(parents=True)
    # x86sim's own value for this folder (core rundir.rs), read from a running phone's helper
    assert prio.socket_dir_name("/root/x86sim/v020/data/var/run-a64-orchard-v020") == "x86sim-st-02b36481"
    cmds = {101: f"/x/release/mtlvk {run}/mtlvk.sock", 102: f"/x/release/mtlvk /run/user/0/{prio.socket_dir_name(str(run))}/mtlvk-1.sock",
            103: "/x/release/mtlvk /run/user/0/x86sim-st-00000000/mtlvk-2.sock"}
    monkeypatch.setattr(prio, "_cmdline", lambda pid: cmds.get(pid, ""))
    monkeypatch.setattr(prio, "_environ", lambda pid: b"")
    proc = tmp_path / "proc"
    for pid in cmds:
        (proc / str(pid)).mkdir(parents=True)
    monkeypatch.setattr(prio, "Path", lambda p: proc)
    assert prio.display_path_pids(str(dev)) == {101: "mtlvk", 102: "mtlvk"}
