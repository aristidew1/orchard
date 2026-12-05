# Benchmarks

## Method

The same corpus runs on two backends with the same harness code:

- **candidate**: the Linux backend (isim), `ios bench run --backend isim`;
- **reference**: Xcode + Apple's iOS Simulator on a GitHub macOS runner (Apple hardware, as the Xcode licence
  requires), `.github/workflows/reference-macos.yml` → `ios bench run --backend xcode`.

`ios bench compare CANDIDATE --reference REFERENCE` writes `comparison-vs-<ref>.json`;
`ios bench dashboard` renders it.

### Controls for comparability

| Variable | How it is fixed |
|---|---|
| Device | iPhone 16 Pro (402×874 pt @3x) on both sides; screenshots at the native 3x scale (`ISIM_SHOT_SCALE=3`) |
| OS | iOS 18 (`--os 18` / the newest iOS 18 runtime); iOS 26 as a second lane |
| Locale, language, time zone | `-AppleLanguages (en) -AppleLocale en_US` as launch arguments on both sides; `ISIM_LANGUAGES`/`ISIM_LOCALE`; `TZ=UTC` |
| Animations | disabled by the apps (`-OrchardNoAnimations YES` → `UIView.setAnimationsEnabled(false)`); `ISIM_ANIMATIONS=0` |
| Status bar | `simctl status_bar override --time 9:41 …` on Apple; on isim the status bar is masked for the content score (no override exists yet) |
| Content | fixed dates (2024-02-29T13:45:30Z), no network, no randomness; values that legitimately differ live under `info.` keys and are not scored |
| Isolation | fresh device data per launch on isim; a dedicated simulator on Apple; builds in scratch copies, never in the repository |
| Stillness | two screenshots per screen (3.0 s and 3.8 s); a screen that changed between them is reported, not compared silently |

### Metrics and scores

| Score | Computed from | Needs reference |
|---|---|---|
| Compilation parity | corpus apps and compile probes that build where Xcode builds them | yes |
| Runtime parity | per-test outcome agreement (XCTest, Swift Testing, XCUITest) | yes (by-design expectations shown meanwhile, labelled) |
| Framework compatibility | probe agreement: equal / close (≤1e-6) = 1, near (≤0.5 pt or 1%) = 0.5, different / missing = 0, per framework | yes |
| Rendering parity | mean SSIM (Gaussian, skimage) of the content area (status bar and home indicator masked); also pixel-difference ratio, MAE, diff heat maps, full-frame SSIM; LPIPS when torch is installed | yes |
| Performance | geometric mean of min(1, reference/candidate) for clean build, incremental build, launch-to-first-appearance, peak RSS (hosts differ: indicative) | yes |
| Stability | repeated probe runs identical, screens rendered without crash and still | no |

Binary parity (platform, minimum OS, linked dylibs, exported and imported symbol overlap) and bundle parity (files,
Info.plist keys and values) are reported per app.

## Results

### 2026-12-05 — baseline, upstream isim 0.36.0 (release tarball)

Host: WSL2 Kali on Windows 11, Intel Core Ultra 7 255HX (20 threads), 15 GB given to WSL.

| | |
|---|---|
| Corpus builds | 1/2. **ProbeKit fails**: `ListFormatter.string(from:)` is named `string(fromItems:)` in isim |
| Compile probes | 2/5 pass (ListFormatter name, NSDictionary literal and representable isolation fail) |
| Screens | 24/24 rendered, still, no crash; about 4.2 s per launch, 130–155 MB peak RSS |
| Stability | 24/24 |
| Parity scores | untested (no reference) |

### 2026-12-05 — isim 0.36.0 + orchard patches (`orchard/fixes`, 3 commits)

| | |
|---|---|
| Corpus builds | **2/2**. ProbeKit clean 3.5 s, incremental 2.5 s; Screens clean 1.1 s, incremental 0.9 s |
| ProbeKit | 408 probes, done, none threw, identical in 2 runs; launch to first appearance ≈ 0.33 s; peak RSS 162 MB |
| Tests | exit 65 (one intentional failure); 13/14 outcomes as designed; the 14th (a parameterised Swift Testing test) was missed by the harness's parser, fixed since |
| Screens | 24/24 rendered, still, no crash; launch to appearance ≈ 0.19 s; 137 MB median peak RSS |
| Compile probes | 4/5 (`NSSet` literal remains; whether Apple has it is for the reference to decide) |
| Stability | 25/25 |
| Parity scores | untested (no reference) |

Dashboards are written to `bench/results/<run>/dashboard.html`. Runs are regenerated, not committed; curated runs go
to `bench/baselines/`.

## Running the reference

The workflow needs this repository on GitHub. macOS minutes are free on public repositories and limited on private
ones (GitHub bills macOS at 10× the Linux rate against the free allowance). The artifact contains only measurements
and screenshots of the corpus apps: no Xcode-built binaries and no Apple files. The legal review
([docs/audit/swift-toolchain-legal.md](docs/audit/swift-toolchain-legal.md) §4.4) asks for exactly this.

```bash
gh workflow run "reference (Xcode + iOS Simulator)" -f runner=macos-15 -f os=18
gh run download --name reference-xcode-ios18 --dir bench/results/reference-xcode-ios18
ios bench compare bench/results/<candidate> --reference bench/results/reference-xcode-ios18
```
