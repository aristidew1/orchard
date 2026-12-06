"""orchard MCP server (stdio, JSON-RPC 2.0, MCP protocol 2025-06-18), dependency-free.

Tool names follow the two most used iOS MCP servers so existing agent prompts work unchanged:
  * mobile-mcp (`mobile_*`, every device tool takes `device` = a simulator UDID or name, refs `@eN`)
  * XcodeBuildMCP (`session_set_defaults`, `build_sim`, `build_run_sim`, `test_sim`, `snapshot_ui`, `tap`, ...)
plus a few orchard tools (`orchard_doctor`, `orchard_view_tree`, `orchard_send`).

Coordinates are in points (the screen size tool returns the scale). Every action tool can return the screen
afterwards (`screenshot_after: true`), which saves agents a round trip.

Run:  orchard-mcp        (or: python -m orchard.mcp.server)
"""

from __future__ import annotations

import base64
import io
import json
import os
import plistlib
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Callable

from .. import __version__, sim
from ..backends import DEVICES
from ..util import run

PROTOCOL = "2025-06-18"
TOOLS: dict[str, dict[str, Any]] = {}
HANDLERS: dict[str, Callable[[dict[str, Any]], list[dict[str, Any]]]] = {}
SESSION: dict[str, Any] = {}


def tool(name: str, description: str, props: dict[str, Any] | None = None, required: list[str] | None = None,
         read_only: bool = False, destructive: bool = False):
    def deco(fn):
        TOOLS[name] = {"name": name, "description": description,
                       "inputSchema": {"type": "object", "properties": props or {}, "required": required or []},
                       "annotations": {"readOnlyHint": read_only, "destructiveHint": destructive, "openWorldHint": False}}
        HANDLERS[name] = fn
        return fn
    return deco


def text(s: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": s}]


DEVICE = {"device": {"type": "string", "description": "simulator UDID or name ('booted' = the last booted)"}}
SHOT_AFTER = {"screenshot_after": {"type": "boolean", "description": "return a screenshot after the action"}}


def _device(args: dict[str, Any]) -> sim.Device:
    ident = args.get("device") or args.get("simulatorId") or args.get("udid") or SESSION.get("simulatorId") or "booted"
    return sim.get(ident)


def _png(d: sim.Device, scale: float | None = None, max_size: int | None = None) -> dict[str, Any]:
    path = Path(tempfile.mkdtemp(prefix="orchard-mcp-")) / "screen.png"
    sim.screenshot(d, path)
    data = path.read_bytes()
    if scale or max_size:
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        w, h = im.size
        f = scale or 1.0
        if max_size:
            f = min(f, max_size / max(w, h))
        if f < 1:
            im = im.resize((max(1, int(w * f)), max(1, int(h * f))), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="PNG", optimize=True)
            data = buf.getvalue()
    return {"type": "image", "data": base64.b64encode(data).decode(), "mimeType": "image/png"}


def _after(d: sim.Device, args: dict[str, Any], msg: str) -> list[dict[str, Any]]:
    out = text(msg)
    if args.get("screenshot_after"):
        time.sleep(float(args.get("settle", 0.6)))
        out.append(_png(d, max_size=1200))
    return out


def _elements_text(els: list[dict[str, Any]]) -> str:
    lines = []
    for e in els:
        bits = [f'{k}="{e[k]}"' for k in ("identifier", "label", "value", "placeholder") if e[k]]
        lines.append(f"{e['ref']} {'  ' * e['depth']}{e['type']} [{e['x']:.0f},{e['y']:.0f} {e['width']:.0f}x{e['height']:.0f}]"
                     f"{'' if e['enabled'] else ' disabled'} {' '.join(bits)}".rstrip())
    return "\n".join(lines) or "(no accessibility elements)"


def _center_of(d: sim.Device, ref: str) -> tuple[float, float]:
    for e in sim.snapshot(d):
        if ref in (e["ref"], e["identifier"]) or (e["label"] and ref == e["label"]):
            return e["x"] + e["width"] / 2, e["y"] + e["height"] / 2
    raise LookupError(f"no element {ref!r} on screen; list them with mobile_list_elements_on_screen")


def _point(d: sim.Device, args: dict[str, Any], prefix: str = "") -> tuple[float, float]:
    ref = args.get(f"{prefix}ref") or args.get(f"{prefix}Ref") or args.get("elementRef")
    if ref:
        return _center_of(d, ref)
    x, y = args.get(f"{prefix}x"), args.get(f"{prefix}y")
    if x is None or y is None:
        raise ValueError("give x and y (points) or a ref (@eN)")
    return float(x), float(y)


def _installed(d: sim.Device) -> dict[str, str]:
    apps = {}
    for app in sorted((d.data / "Applications").glob("*.app")):
        try:
            with open(app / "Info.plist", "rb") as f:
                apps[plistlib.load(f)["CFBundleIdentifier"]] = str(app)
        except (OSError, KeyError, plistlib.InvalidFileException):
            pass
    return apps


# ---------------------------------------------------------------------------------------------- mobile-mcp profile
@tool("mobile_list_available_devices", "List simulator devices (create them with ios simulator create).", read_only=True)
def _(args):
    return text(json.dumps([{"id": d.udid, "name": d.name, "platform": "ios", "type": "simulator", "model": d.model,
                             "version": d.os, "state": d.state.lower()} for d in sim.list_devices()], indent=2))


@tool("mobile_list_apps", "List apps installed on the device.", DEVICE, ["device"], read_only=True)
def _(args):
    return text(json.dumps(_installed(_device(args)), indent=2))


@tool("mobile_install_app", "Install a .app on the device.", {**DEVICE, "path": {"type": "string"}}, ["device", "path"])
def _(args):
    return text(f"installed {sim.install(_device(args), args['path'])}")


@tool("mobile_uninstall_app", "Uninstall an app.", {**DEVICE, "packageName": {"type": "string"}}, ["device", "packageName"], destructive=True)
def _(args):
    sim.uninstall(_device(args), args["packageName"])
    return text("uninstalled")


@tool("mobile_launch_app", "Launch an installed app. If the device is not booted, it boots with that app alone.",
      {**DEVICE, "packageName": {"type": "string"}, "arguments": {"type": "array", "items": {"type": "string"}},
       "environment": {"type": "object"}, "locale": {"type": "string"}, **SHOT_AFTER}, ["device", "packageName"])
def _(args):
    d = _device(args)
    bid = args["packageName"]
    env = {k: str(v) for k, v in (args.get("environment") or {}).items()}
    if args.get("locale"):
        langs = args["locale"].split(",")
        env["ISIM_LANGUAGES"] = ",".join(l.split("-")[0] for l in langs)
        env["ISIM_LOCALE"] = langs[0].replace("-", "_")
    if d.refresh().state == "Booted" and d.mode == "springboard" and not args.get("arguments") and not env:
        sim.send(d, f"launch {bid}")
    else:
        app = _installed(d).get(bid)
        if not app:
            raise LookupError(f"{bid} is not installed on {d.name}")
        if d.state == "Booted":
            sim.shutdown(d)
        sim.boot(d, app=app, args=args.get("arguments"), env=env)
    return _after(d, args, f"launched {bid} on {d.name}")


@tool("mobile_terminate_app", "Terminate an app (the system ends it, like iOS reclaiming memory).",
      {**DEVICE, "packageName": {"type": "string"}}, ["device", "packageName"])
def _(args):
    d = _device(args)
    if d.mode == "app":
        sim.shutdown(d)
    else:
        sim.send(d, f"terminate {args['packageName']}")
    return text("terminated")


@tool("mobile_get_screen_size", "Screen size in points and the pixel scale.", DEVICE, ["device"], read_only=True)
def _(args):
    d = _device(args)
    spec = DEVICES[d.model]
    sizes = {"iphone16pro": (402, 874), "iphone16promax": (440, 956), "iphone16e": (390, 844), "iphone17": (402, 874),
             "iphone17pro": (402, 874), "iphonese": (375, 667), "ipadpro11": (834, 1210)}
    w, h = sizes.get(d.model, (402, 874))
    return text(json.dumps({"width": w, "height": h, "scale": spec.scale, "units": "points"}))


@tool("mobile_click_on_screen_at_coordinates", "Tap at (x, y) in points, or on an element ref (@eN).",
      {**DEVICE, "x": {"type": "number"}, "y": {"type": "number"}, "ref": {"type": "string"}, **SHOT_AFTER}, ["device"])
def _(args):
    d = _device(args)
    x, y = _point(d, args)
    sim.send(d, f"tap {x:.1f} {y:.1f}")
    return _after(d, args, f"tapped ({x:.0f}, {y:.0f})")


@tool("mobile_double_tap_on_screen", "Double tap at (x, y) or on a ref.",
      {**DEVICE, "x": {"type": "number"}, "y": {"type": "number"}, "ref": {"type": "string"}, **SHOT_AFTER}, ["device"])
def _(args):
    d = _device(args)
    x, y = _point(d, args)
    sim.send(d, f"tap {x:.1f} {y:.1f}")
    sim.send(d, f"tap {x:.1f} {y:.1f}")
    return _after(d, args, f"double-tapped ({x:.0f}, {y:.0f})")


@tool("mobile_long_press_on_screen_at_coordinates", "Long press (duration in ms, default 500).",
      {**DEVICE, "x": {"type": "number"}, "y": {"type": "number"}, "ref": {"type": "string"}, "duration": {"type": "number"}, **SHOT_AFTER},
      ["device"])
def _(args):
    d = _device(args)
    x, y = _point(d, args)
    hold = float(args.get("duration", 500)) / 1000
    sim.send(d, f"drag {x:.1f} {y:.1f} {x:.1f} {y:.1f} 0 {hold:.2f}")
    return _after(d, args, f"long-pressed ({x:.0f}, {y:.0f}) for {hold:.2f} s")


@tool("mobile_drag_on_screen", "Drag between two points or refs (hold in ms before lifting).",
      {**DEVICE, "x1": {"type": "number"}, "y1": {"type": "number"}, "x2": {"type": "number"}, "y2": {"type": "number"},
       "fromRef": {"type": "string"}, "toRef": {"type": "string"}, "hold": {"type": "number"}, **SHOT_AFTER}, ["device"])
def _(args):
    d = _device(args)
    x1, y1 = _center_of(d, args["fromRef"]) if args.get("fromRef") else (float(args["x1"]), float(args["y1"]))
    x2, y2 = _center_of(d, args["toRef"]) if args.get("toRef") else (float(args["x2"]), float(args["y2"]))
    hold = float(args.get("hold", 0)) / 1000
    sim.send(d, f"drag {x1:.1f} {y1:.1f} {x2:.1f} {y2:.1f} 0.4 {hold:.2f}")
    return _after(d, args, "dragged")


@tool("mobile_swipe_on_screen", "Swipe up/down/left/right from (x, y) (default: screen centre) by distance points.",
      {**DEVICE, "direction": {"type": "string", "enum": ["up", "down", "left", "right"]}, "x": {"type": "number"},
       "y": {"type": "number"}, "distance": {"type": "number"}, **SHOT_AFTER}, ["device", "direction"])
def _(args):
    d = _device(args)
    x, y = float(args.get("x", 201)), float(args.get("y", 437))
    dist = float(args.get("distance", 300))
    dx, dy = {"up": (0, -dist), "down": (0, dist), "left": (-dist, 0), "right": (dist, 0)}[args["direction"]]
    sim.send(d, f"drag {x:.1f} {y:.1f} {x + dx:.1f} {y + dy:.1f} 0.3")
    return _after(d, args, f"swiped {args['direction']}")


@tool("mobile_type_keys", "Type text into the focused field; submit presses return.",
      {**DEVICE, "text": {"type": "string"}, "submit": {"type": "boolean"}, **SHOT_AFTER}, ["device", "text"])
def _(args):
    d = _device(args)
    sim.send(d, "type " + args["text"].replace(";", "\\;"))
    if args.get("submit"):
        sim.send(d, "key return")
    return _after(d, args, "typed")


@tool("mobile_press_button", "Press HOME, LOCK, VOLUME_UP, VOLUME_DOWN or ENTER.",
      {**DEVICE, "button": {"type": "string", "enum": ["HOME", "LOCK", "VOLUME_UP", "VOLUME_DOWN", "ENTER"]}, **SHOT_AFTER},
      ["device", "button"])
def _(args):
    d = _device(args)
    sim.send(d, {"HOME": "home", "LOCK": "lock", "VOLUME_UP": "volume up", "VOLUME_DOWN": "volume down",
                 "ENTER": "key return"}[args["button"]])
    return _after(d, args, f"pressed {args['button']}")


@tool("mobile_open_url", "Open a URL (custom scheme or universal link) on the device.", {**DEVICE, "url": {"type": "string"}, **SHOT_AFTER},
      ["device", "url"])
def _(args):
    d = _device(args)
    sim.send(d, f"openurl {args['url']}")
    return _after(d, args, "opened")


@tool("mobile_set_orientation", "Rotate the device.", {**DEVICE, "orientation": {"type": "string", "enum": ["portrait", "landscape"]}, **SHOT_AFTER},
      ["device", "orientation"])
def _(args):
    d = _device(args)
    sim.send(d, "rotate " + ("portrait" if args["orientation"] == "portrait" else "landscapeleft"))
    return _after(d, args, f"rotated to {args['orientation']}")


@tool("mobile_set_location", "Simulated location (omit both to clear).", {**DEVICE, "latitude": {"type": "number"}, "longitude": {"type": "number"}},
      ["device"])
def _(args):
    d = _device(args)
    if args.get("latitude") is None:
        sim.send(d, "location none")
        return text("location cleared")
    sim.send(d, f"location {args['latitude']} {args['longitude']}")
    return text("location set")


@tool("mobile_list_elements_on_screen", "The accessibility tree, with refs (@eN) usable by tap/drag tools.",
      {**DEVICE, "format": {"type": "string", "enum": ["text", "json"]}}, ["device"], read_only=True)
def _(args):
    els = sim.snapshot(_device(args))
    return text(json.dumps(els, indent=1) if args.get("format") == "json" else _elements_text(els))


@tool("mobile_take_screenshot", "A screenshot of the device (PNG).",
      {**DEVICE, "scale": {"type": "number"}, "maxSize": {"type": "number"}}, ["device"], read_only=True)
def _(args):
    return [_png(_device(args), args.get("scale"), int(args["maxSize"]) if args.get("maxSize") else None)]


@tool("mobile_save_screenshot", "Save a screenshot to a file.", {**DEVICE, "saveTo": {"type": "string"}}, ["device", "saveTo"])
def _(args):
    return text(str(sim.screenshot(_device(args), args["saveTo"])))


@tool("mobile_get_device_logs", "Recent device and app output (os_log, print, crash backtraces).",
      {**DEVICE, "limit": {"type": "number"}, "filter": {"type": "array", "items": {"type": "string"}}}, ["device"], read_only=True)
def _(args):
    lines = sim.logs(_device(args), int(args.get("limit", 200)) * 4).splitlines()
    for f in args.get("filter") or []:
        neg = "!=" in f
        needle = f.split("!=" if neg else "=", 1)[-1]
        lines = [l for l in lines if (needle in l) != neg]
    return text("\n".join(lines[-int(args.get("limit", 200)):]))


@tool("mobile_list_crashes", "Crash backtraces found in the device log.", DEVICE, ["device"], read_only=True)
def _(args):
    log = sim.logs(_device(args), 100_000).splitlines()
    hits = [i for i, l in enumerate(log) if any(s in l for s in ("Crashed", "Fatal error:", "uncaught exception", "SIGSEGV", "SIGABRT"))]
    return text(json.dumps([{"id": str(i), "line": log[i][:200]} for i in hits], indent=1))


@tool("mobile_get_crash", "The log around one crash (id from mobile_list_crashes).", {**DEVICE, "id": {"type": "string"}}, ["device", "id"], read_only=True)
def _(args):
    log = sim.logs(_device(args), 100_000).splitlines()
    i = int(args["id"])
    return text("\n".join(log[max(0, i - 5):i + 80]))


@tool("mobile_batch_commands", "Run several tools in one call: steps = [{name, arguments}] ({name: 'delay', arguments: {milliseconds}}).",
      {"steps": {"type": "array"}, "stopOnError": {"type": "boolean"}, "listElementsAtEnd": {"type": "boolean"}, **DEVICE}, ["steps"])
def _(args):
    out: list[dict[str, Any]] = []
    for i, step in enumerate(args["steps"]):
        name, sargs = step.get("name"), dict(step.get("arguments") or {})
        if name == "delay":
            time.sleep(float(sargs.get("milliseconds", 500)) / 1000)
            continue
        if "device" not in sargs and args.get("device"):
            sargs["device"] = args["device"]
        try:
            res = HANDLERS[name](sargs)
            out += [c for c in res if c["type"] == "text"]
        except Exception as e:  # noqa: BLE001
            out += text(f"step {i} ({name}) failed: {e}")
            if args.get("stopOnError", True):
                break
    if args.get("listElementsAtEnd"):
        out += text(_elements_text(sim.snapshot(_device(args))))
    return out


# ---------------------------------------------------------------------------------------------- XcodeBuildMCP profile
PROJECT = {"projectPath": {"type": "string"}, "workspacePath": {"type": "string"}, "scheme": {"type": "string"},
           "configuration": {"type": "string"}}


@tool("session_set_defaults", "Defaults for later calls: projectPath|workspacePath, scheme, configuration, simulatorId.",
      {**PROJECT, "simulatorId": {"type": "string"}, "simulatorName": {"type": "string"}, "bundleId": {"type": "string"}})
def _(args):
    SESSION.update({k: v for k, v in args.items() if v is not None})
    if "simulatorName" in args and "simulatorId" not in args:
        SESSION["simulatorId"] = sim.get(args["simulatorName"]).udid
    return text(json.dumps(SESSION, indent=2))


@tool("list_sims", "List simulators.", read_only=True)
def _(args):
    return HANDLERS["mobile_list_available_devices"](args)


@tool("boot_sim", "Boot a simulator (home screen); creates it when simulatorName is new.",
      {"simulatorId": {"type": "string"}, "simulatorName": {"type": "string"}, "model": {"type": "string"}, "os": {"type": "string"}})
def _(args):
    ident = args.get("simulatorId") or args.get("simulatorName") or SESSION.get("simulatorId")
    try:
        d = sim.get(ident or "agent")
    except LookupError:
        d = sim.create(args.get("simulatorName") or "agent", args.get("model", "iphone16pro"), args.get("os"))
    if d.refresh().state != "Booted":
        sim.boot(d)
    SESSION["simulatorId"] = d.udid
    return text(f"booted {d.name} ({d.udid})")


def _build(args: dict[str, Any]) -> tuple[bool, str, str | None]:
    a = {**SESSION, **{k: v for k, v in args.items() if v is not None}}
    argv = [sim.isim_bin(), "build"]
    if a.get("workspacePath"):
        argv += ["-workspace", a["workspacePath"]]
    elif a.get("projectPath"):
        argv += ["-project", a["projectPath"]]
    else:
        raise ValueError("projectPath or workspacePath (or session_set_defaults)")
    if a.get("scheme"):
        argv += ["-scheme", a["scheme"]]
    argv += ["-configuration", a.get("configuration", "Debug")]
    cwd = str(Path(a.get("workspacePath") or a.get("projectPath")).resolve().parent)
    r = run(argv, cwd=cwd, timeout=3600)
    app = None
    for line in reversed((r.stdout + r.stderr).splitlines()):
        if "done:" in line:
            app = line.split("done:", 1)[1].strip()
            break
    return r.ok and app is not None, r.tail(80), app


@tool("build_sim", "Build an Xcode project/workspace for the simulator (isim build).", PROJECT)
def _(args):
    ok, log, app = _build(args)
    return text(("BUILD SUCCEEDED\n" if ok else "BUILD FAILED\n") + log + (f"\napp: {app}" if app else ""))


@tool("build_run_sim", "Build, install and launch on the session simulator (booted with the app alone).",
      {**PROJECT, "simulatorId": {"type": "string"}, "launchArgs": {"type": "array", "items": {"type": "string"}}, **SHOT_AFTER})
def _(args):
    ok, log, app = _build(args)
    if not ok:
        return text("BUILD FAILED\n" + log)
    ident = args.get("simulatorId") or SESSION.get("simulatorId")
    try:
        d = sim.get(ident or "agent")
    except LookupError:
        d = sim.create("agent")
    if d.refresh().state == "Booted":
        sim.shutdown(d)
    sim.boot(d, app=app, args=args.get("launchArgs"))
    SESSION["simulatorId"] = d.udid
    return _after(d, args, f"BUILD SUCCEEDED; running {Path(app).name} on {d.name} ({d.udid})")


@tool("test_sim", "Run the scheme's tests (XCTest, Swift Testing, XCUITest) like xcodebuild test.",
      {**PROJECT, "onlyTesting": {"type": "array", "items": {"type": "string"}}})
def _(args):
    a = {**SESSION, **{k: v for k, v in args.items() if v is not None}}
    argv = [sim.isim_bin(), "test", "-workspace" if a.get("workspacePath") else "-project", a.get("workspacePath") or a["projectPath"]]
    if a.get("scheme"):
        argv += ["-scheme", a["scheme"]]
    for t in a.get("onlyTesting") or []:
        argv.append(f"-only-testing:{t}")
    cwd = str(Path(a.get("workspacePath") or a["projectPath"]).resolve().parent)
    r = run(argv, cwd=cwd, timeout=3600, env={"ISIM_DATA": tempfile.mkdtemp(prefix="orchard-test-")})
    return text(f"exit {r.returncode}\n" + r.tail(150))


@tool("debug_app", "Run an app (a Debug build) under LLDB in batch mode and return the session: breakpoints on source lines "
      "(\"b File.swift:42\"), run, bt, frame variable, expr. Example commands: [\"b ContentView.swift:30\", \"run\", \"bt\", "
      "\"frame variable\", \"continue\"].",
      {"appPath": {"type": "string"}, "commands": {"type": "array", "items": {"type": "string"}},
       "timeoutSeconds": {"type": "number"}}, ["appPath", "commands"])
def _(args):
    from ..commands import lldb_env
    argv = [sim.isim_bin(), "debug", "-b", "--headless"]
    for c in args["commands"]:
        argv += ["-o", c]
    argv.append(args["appPath"])
    r = run(argv, timeout=float(args.get("timeoutSeconds") or 300),
            env={**lldb_env(), "ISIM_DATA": tempfile.mkdtemp(prefix="orchard-debug-")})
    return text(f"exit {r.returncode}{' (timed out)' if r.timed_out else ''}\n" + r.tail(200))


@tool("snapshot_ui", "Accessibility rows: ref|action|role|label|value|id.", {"simulatorId": {"type": "string"}}, read_only=True)
def _(args):
    rows = ["ref|action|role|label|value|id"]
    for e in sim.snapshot(_device(args)):
        action = "tap" if e["enabled"] and e["type"] in ("Button", "Cell", "Link", "Switch", "TextField", "SecureTextField",
                                                          "SegmentedControl", "Slider", "Tab") else ""
        rows.append(f"{e['ref']}|{action}|{e['type']}|{e['label']}|{e['value']}|{e['identifier']}")
    return text("\n".join(rows))


@tool("tap", "Tap an element by ref (from snapshot_ui).", {"elementRef": {"type": "string"}, "simulatorId": {"type": "string"}, **SHOT_AFTER},
      ["elementRef"])
def _(args):
    d = _device(args)
    x, y = _center_of(d, args["elementRef"])
    sim.send(d, f"tap {x:.1f} {y:.1f}")
    return _after(d, args, f"tapped {args['elementRef']}")


@tool("type_text", "Type text (optionally into an element, tapping it first).",
      {"text": {"type": "string"}, "elementRef": {"type": "string"}, "simulatorId": {"type": "string"}}, ["text"])
def _(args):
    d = _device(args)
    if args.get("elementRef"):
        x, y = _center_of(d, args["elementRef"])
        sim.send(d, f"tap {x:.1f} {y:.1f}")
    sim.send(d, "type " + args["text"].replace(";", "\\;"))
    return text("typed")


@tool("screenshot", "A screenshot (returnFormat path|base64).", {"returnFormat": {"type": "string", "enum": ["path", "base64"]},
                                                                  "simulatorId": {"type": "string"}}, read_only=True)
def _(args):
    d = _device(args)
    if args.get("returnFormat") == "path":
        p = Path(tempfile.mkdtemp(prefix="orchard-mcp-")) / "screen.png"
        return text(str(sim.screenshot(d, p)))
    return [_png(d, max_size=1600)]


@tool("stop_app_sim", "Stop the running app (shuts the app-session simulator down).", {"simulatorId": {"type": "string"}})
def _(args):
    sim.shutdown(_device(args))
    return text("stopped")


# ---------------------------------------------------------------------------------------------- orchard extras
@tool("orchard_doctor", "Host and toolchain check, with what each capability needs.", read_only=True)
def _(args):
    from ..doctor import capabilities, checks
    rows = checks()
    return text(json.dumps({"checks": rows, "capabilities": capabilities(rows)}, indent=1))


@tool("orchard_view_tree", "The UIView tree (classes, frames, identifiers, text).", DEVICE, read_only=True)
def _(args):
    return text(sim.view_tree(_device(args)))


@tool("orchard_send", "Send a raw isim script command (see isim docs/SCRIPTING.md), e.g. 'appearance dark'.",
      {**DEVICE, "command": {"type": "string"}, **SHOT_AFTER}, ["command"])
def _(args):
    d = _device(args)
    sim.send(d, args["command"])
    return _after(d, args, f"sent: {args['command']}")


# ---------------------------------------------------------------------------------------------- protocol
def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:  # notification
        return None
    try:
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion", PROTOCOL) if params.get("protocolVersion") in
                      ("2024-11-05", "2025-03-26", "2025-06-18") else PROTOCOL,
                      "capabilities": {"tools": {"listChanged": False}},
                      "serverInfo": {"name": "orchard", "version": __version__},
                      "instructions": "iOS simulator on Linux (isim backend). Create a device (mobile_list_available_devices, "
                                      "boot_sim), build_run_sim, then observe with mobile_take_screenshot / "
                                      "mobile_list_elements_on_screen and act with tap tools. Coordinates are points."}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": list(TOOLS.values())}
        elif method == "tools/call":
            name = params.get("name")
            if name not in HANDLERS:
                return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {name}"}}
            try:
                result = {"content": HANDLERS[name](params.get("arguments") or {}), "isError": False}
            except Exception as e:  # tool errors are results, not protocol errors (MCP spec)
                result = {"content": text(f"{type(e).__name__}: {e}"), "isError": True}
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    except Exception as e:  # pragma: no cover
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(e), "data": traceback.format_exc()[-2000:]}}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        batch = msg if isinstance(msg, list) else [msg]
        replies = [r for r in (handle(m) for m in batch) if r is not None]
        for r in replies:
            sys.stdout.write(json.dumps(r) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
