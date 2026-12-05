"""xcrun / xcodebuild shims: translation of macOS invocations, and loud refusal of what cannot be done on Linux."""

from __future__ import annotations

import orchard.shims as shims


def test_device_builds_refused(capsys):
    assert shims.xcodebuild(["-project", "A.xcodeproj", "-scheme", "A", "-sdk", "iphoneos", "build"]) == 70
    assert shims.xcodebuild(["-project", "A.xcodeproj", "-scheme", "A", "archive"]) == 70
    assert shims.xcodebuild(["-workspace", "A.xcworkspace", "-scheme", "A", "-destination", "generic/platform=iOS", "build"]) == 70
    assert shims.xcrun(["--sdk", "iphoneos", "clang", "a.c"]) == 72
    assert "Apple-branded hardware" in capsys.readouterr().err


def test_unknown_tool_fails_loudly(capsys):
    assert shims.xcrun(["actool", "--version"]) == 72
    assert "unable to find utility" in capsys.readouterr().err


def test_build_translation(monkeypatch):
    calls = []
    monkeypatch.setattr(shims, "_isim", lambda *a, env=None: calls.append(a) or 0)
    assert shims.xcodebuild(["-project", "A.xcodeproj", "-scheme", "A", "-configuration", "Release",
                             "-derivedDataPath", "DD", "-sdk", "iphonesimulator", "build", "test",
                             "-only-testing:ATests/Case/testX"]) == 0
    assert calls[0] == ("build", "-project", "A.xcodeproj", "-scheme", "A", "-configuration", "Release",
                        "-o", "DD/Build/Products/Release-iphonesimulator")
    assert calls[1] == ("test", "-project", "A.xcodeproj", "-scheme", "A", "-only-testing:ATests/Case/testX")


def test_simctl_lifecycle(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ORCHARD_DATA", str(tmp_path))
    assert shims.simctl(["create", "x", "iPhone 16 Pro", "com.apple.CoreSimulator.SimRuntime.iOS-18-2"]) == 0
    udid = capsys.readouterr().out.strip()
    assert shims.simctl(["list", "-j"]) == 0
    out = capsys.readouterr().out
    assert udid in out and "iOS-18-0" in out
    assert shims.simctl(["delete", udid]) == 0
