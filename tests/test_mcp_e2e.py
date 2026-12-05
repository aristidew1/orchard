"""End-to-end MCP session against a real isim device (skipped when isim or the built Screens app is missing)."""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

APP = os.environ.get("ORCHARD_TEST_APP", "/var/tmp/orchard-work/screens-isim/build/Screens.app")
ISIM = os.environ.get("ORCHARD_ISIM") or shutil.which("isim") or "/opt/orchard/bin/isim"

pytestmark = pytest.mark.skipif(not (Path(APP).is_dir() and Path(ISIM).exists()), reason="needs isim and a built Screens.app")


class Client:
    def __init__(self, env):
        self.p = subprocess.Popen([sys.executable, "-m", "orchard.mcp.server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, env=env)
        self.n = 0

    def call(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def tool(self, name, **args):
        r = self.call("tools/call", {"name": name, "arguments": args})
        assert "result" in r, r
        return r["result"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(10)


def test_agent_loop(tmp_path):
    env = dict(os.environ, ORCHARD_DATA=str(tmp_path / "orchard"), ORCHARD_ISIM=ISIM)
    c = Client(env)
    try:
        init = c.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})
        assert init["result"]["serverInfo"]["name"] == "orchard"
        names = {t["name"] for t in c.call("tools/list")["result"]["tools"]}
        assert {"mobile_take_screenshot", "mobile_list_elements_on_screen", "build_run_sim", "snapshot_ui", "tap"} <= names
        from orchard import sim
        os.environ["ORCHARD_DATA"] = env["ORCHARD_DATA"]
        d = sim.create("e2e")
        c.tool("mobile_install_app", device="e2e", path=APP)
        r = c.tool("mobile_launch_app", device="e2e", packageName="dev.orchard.bench.Screens", arguments=["-OrchardScreen", "controls"])
        assert not r["isError"], r
        els = c.tool("mobile_list_elements_on_screen", device="e2e")["content"][0]["text"]
        assert "Toggle on" in els or "Prominent" in els, els
        shot = c.tool("mobile_take_screenshot", device="e2e", maxSize=600)["content"][0]
        assert shot["type"] == "image" and base64.b64decode(shot["data"])[:4] == b"\x89PNG"
        rows = c.tool("snapshot_ui", simulatorId="e2e")["content"][0]["text"].splitlines()
        assert rows[0] == "ref|action|role|label|value|id" and len(rows) > 3
        ref = next(r.split("|")[0] for r in rows[1:] if "Prominent" in r)
        tapped = c.tool("tap", elementRef=ref, simulatorId="e2e")
        assert not tapped["isError"], tapped
        logs = c.tool("mobile_get_device_logs", device="e2e", limit=50)["content"][0]["text"]
        assert "ORCHARD-EVENT appear controls" in logs
    finally:
        try:
            c.tool("stop_app_sim", simulatorId="e2e")
        finally:
            c.close()
