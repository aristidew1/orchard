# Real devices, signing and distribution

## Why this is not done on Linux

Building for `iphoneos` (arm64) means compiling and linking against Apple's iOS SDK. The *Xcode and Apple SDKs
Agreement* allows that SDK only on Apple-branded computers running macOS ([LIMITATIONS.md](../LIMITATIONS.md)). isim's
clean-room SDK targets the simulator only (x86_64), and App Store Connect requires builds made with current Xcode. So
orchard does not produce device builds, archives or IPAs on Linux, and `ios build -sdk iphoneos`, `ios archive` and
`ios export` say so instead of pretending.

## The compliant route today

The project you develop and test on Linux is an ordinary Xcode project. A macOS CI runner builds, signs and uploads
it with Xcode:

```yaml
# .github/workflows/ios-release.yml (in your app's repository)
on: { push: { tags: ['v*'] } }
jobs:
  release:
    runs-on: macos-15
    steps:
      - uses: actions/checkout@v4
      - run: xcodebuild -project MyApp.xcodeproj -scheme MyApp -configuration Release -sdk iphoneos -archivePath build/MyApp.xcarchive archive
      - run: xcodebuild -exportArchive -archivePath build/MyApp.xcarchive -exportOptionsPlist ExportOptions.plist -exportPath build/ipa
      # signing: import your distribution certificate and profile from repository secrets first
      # (e.g. kolabs-dev/mobile-actions ios-upload, as isim's docs/DISTRIBUTION.md describes)
```

## Opt-in, user's responsibility (roadmap M8)

Two options are planned, both off by default:

- An external-SDK backend in the style of xtool. It would use the user's own Xcode-provided SDK, show a licence notice,
  sign with apple-codesign, and install, launch and debug with idevice, go-ios or pymobiledevice3 over iOS 17+ tunnels.
- A remote-Mac backend: the same `ios` commands run on a Mac over SSH.

orchard will never download, extract or redistribute Apple's SDK, Xcode or Developer Disk Images itself.
