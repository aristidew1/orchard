"""MCP protocol handling without a device: tool schemas, errors as results, unknown methods."""

from __future__ import annotations

from orchard.mcp import server


def test_tools_have_valid_schemas():
    r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = r["result"]["tools"]
    assert len(tools) >= 30
    names = {t["name"] for t in tools}
    # the two compatibility families
    assert {"mobile_list_available_devices", "mobile_click_on_screen_at_coordinates", "mobile_take_screenshot",
            "mobile_list_elements_on_screen", "mobile_type_keys", "mobile_swipe_on_screen"} <= names
    assert {"session_set_defaults", "build_sim", "build_run_sim", "test_sim", "snapshot_ui", "tap", "screenshot"} <= names
    for t in tools:
        schema = t["inputSchema"]
        assert schema["type"] == "object"
        assert set(schema["required"]) <= set(schema["properties"]), t["name"]
        assert t["description"]
        assert set(t["annotations"]) == {"readOnlyHint", "destructiveHint", "openWorldHint"}


def test_initialize_and_unknown_method():
    r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
    assert r["result"]["protocolVersion"] == "2025-03-26"
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    r = server.handle({"jsonrpc": "2.0", "id": 2, "method": "resources/list"})
    assert r["error"]["code"] == -32601


def test_tool_errors_are_results(tmp_path, monkeypatch):
    monkeypatch.setenv("ORCHARD_DATA", str(tmp_path))
    r = server.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                       "params": {"name": "mobile_take_screenshot", "arguments": {"device": "nope"}}})
    assert r["result"]["isError"] is True and "nope" in r["result"]["content"][0]["text"]
    r = server.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "no_such_tool"}})
    assert r["error"]["code"] == -32602
