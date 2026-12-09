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
