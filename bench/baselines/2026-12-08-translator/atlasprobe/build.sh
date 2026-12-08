#!/bin/bash
# Builds AtlasProbe.app (Objective-C, arm64 iOS simulator) on Linux with the iPhoneSimulator 27.2 SDK (x86sim's
# build/linux-env.sh). main.o stays in obj/ so the executable's debug map (N_OSO) names a file that exists on this host,
# as an Xcode Debug build's does on a Mac. libatlascap.dylib goes into the bundle (linked, loaded at launch).
set -eu
W=/root/work/translator/atlasprobe
export X86SIM_ROOT=/root/audit/x86sim
export SDK_IOS=/root/.swiftpm/swift-sdks/darwin.artifactbundle/Developer/Platforms/iPhoneSimulator.platform/Developer/SDKs/iPhoneSimulator.sdk
. /root/audit/x86sim/build/linux-env.sh
O=$W/out/AtlasProbe.app
rm -rf "$O"; mkdir -p "$O" $W/obj
CC="xcrun -sdk iphonesimulator clang -target arm64-apple-ios17.0-simulator"
$CC -O1 -g -Wall -dynamiclib -install_name @executable_path/libatlascap.dylib -o "$O/libatlascap.dylib" $W/atlascap.c
$CC -fobjc-arc -O1 -g -Wall -c -o $W/obj/main.o $W/main.m
$CC -framework UIKit -framework Foundation -o "$O/AtlasProbe" $W/obj/main.o "$O/libatlascap.dylib"
python3 -I - "$O/Info.plist" <<'EOF'
import plistlib, sys
plistlib.dump({
    "CFBundleIdentifier": "dev.orchard.atlasprobe", "CFBundleExecutable": "AtlasProbe", "CFBundleName": "AtlasProbe",
    "CFBundleDisplayName": "AtlasProbe", "CFBundlePackageType": "APPL", "CFBundleVersion": "1",
    "CFBundleShortVersionString": "1.0", "CFBundleInfoDictionaryVersion": "6.0", "LSRequiresIPhoneOS": True,
    "UIDeviceFamily": [1, 2], "MinimumOSVersion": "17.0", "CFBundleSupportedPlatforms": ["iPhoneSimulator"],
    "DTPlatformName": "iphonesimulator", "DTSDKName": "iphonesimulator27.2", "UILaunchScreen": {},
    "UIApplicationSceneManifest": {"UIApplicationSupportsMultipleScenes": False, "UISceneConfigurations": {
        "UIWindowSceneSessionRoleApplication": [{"UISceneConfigurationName": "Default", "UISceneDelegateClassName": "SceneDelegate"}]}},
}, open(sys.argv[1], "wb"))
EOF
printf 'APPL????' > "$O/PkgInfo"
echo "built $O"
dsymutil -s "$O/AtlasProbe" | grep N_OSO || true
