#!/bin/bash
# Builds SymRepro.app (Objective-C), libsymdiag.dylib and SwiftSym.app (Swift), arm64 iOS simulator, on Linux with
# the iPhoneSimulator 27.2 SDK (x86sim's build/linux-env.sh). Output: /root/work/symbolicate/out/
set -eu
S=$(dirname "$(readlink -f "$0")")
W=/root/work/symbolicate
export X86SIM_ROOT=/root/audit/x86sim
export SDK_IOS=/root/.swiftpm/swift-sdks/darwin.artifactbundle/Developer/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator.sdk
. /root/audit/x86sim/build/linux-env.sh

plist() {  # plist OUT NAME BUNDLEID
python3 -I - "$1" "$2" "$3" <<'EOF'
import plistlib, sys
out, name, bid = sys.argv[1:4]
plistlib.dump({
    "CFBundleIdentifier": bid, "CFBundleExecutable": name, "CFBundleName": name,
    "CFBundleDisplayName": name, "CFBundlePackageType": "APPL", "CFBundleVersion": "1",
    "CFBundleShortVersionString": "1.0", "CFBundleInfoDictionaryVersion": "6.0", "LSRequiresIPhoneOS": True,
    "UIDeviceFamily": [1, 2], "MinimumOSVersion": "17.0", "CFBundleSupportedPlatforms": ["iPhoneSimulator"],
    "DTPlatformName": "iphonesimulator", "DTSDKName": "iphonesimulator27.2", "UILaunchScreen": {},
    "UIApplicationSceneManifest": {"UIApplicationSupportsMultipleScenes": False, "UISceneConfigurations": {
        "UIWindowSceneSessionRoleApplication": [{"UISceneConfigurationName": "Default", "UISceneDelegateClassName": "SceneDelegate"}]}},
}, open(out, "wb"))
EOF
}

O=$W/out/SymRepro.app
mkdir -p "$O"
xcrun -sdk iphonesimulator clang -target arm64-apple-ios17.0-simulator -fobjc-arc -O1 -g -Wall \
  -framework UIKit -framework Foundation -o "$O/SymRepro" "$S/main.m"
rm -rf "$O/SymRepro.dSYM"
plist "$O/Info.plist" SymRepro dev.orchard.symrepro
printf 'APPL????' > "$O/PkgInfo"
echo "built $O"
# libsymdiag.dylib: inserted with X86SIM_A64_DYLD_INSERT_LIBRARIES=<the phone's own list>:<this dylib> (diagnostics)
xcrun -sdk iphonesimulator clang -target arm64-apple-ios17.0-simulator -dynamiclib -O1 -o "$W/out/libsymdiag.dylib" "$S/symdiag.c"
echo "built $W/out/libsymdiag.dylib"

if [ "${1:-}" != "objc" ]; then
  O=$W/out/SwiftSym.app
  mkdir -p "$O"
  # x86sim's build/linux-swiftc.sh with the swift.org toolchain of x86sim dev setup and the Darwin resource dir
  export SWIFT_TOOLCHAIN=/root/.local/share/x86sim-dev/swift
  export SWIFT_RESOURCE_DIR=/root/.swiftpm/swift-sdks/darwin.artifactbundle/Developer/Toolchains/XcodeDefault.xctoolchain/usr/lib/swift
  xcrun -sdk iphonesimulator swiftc -target arm64-apple-ios17.0-simulator -Onone -g \
    -o "$O/SwiftSym" "$S/swift/main.swift"
  rm -rf "$O/SwiftSym.dSYM"
  plist "$O/Info.plist" SwiftSym dev.orchard.swiftsym
  printf 'APPL????' > "$O/PkgInfo"
  echo "built $O"
fi
