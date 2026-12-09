# VieLift's main screens on iOS 27.2 (x86sim, GPU), 2026-12-09

How smooth a real SwiftUI app's screens are on x86sim, measured from the phone's own frame ring, against Apple's
Settings app on the same phone with the same gestures. VieLift is a private app: its code, labels and screenshots are
not published here, only measurements and the measuring scripts (the scenario driver with its labels replaced).

**Setup.** Phone `orchard-fl-27` (iPhone 16 Pro, 402 x 874 pt at 3x), Apple's iOS 27.2 (24B8117), x86sim 0.11.0 on the
GPU (RTX 5070 Ti through the patched Dozen), translator a5fcd6d0 (`fp16-dynarmic.diff`), display path at nice -5,
host load 1.7-4.3, one phone. VieLift at 03aaffb built on Linux with Apple's SDK (Swift Build through
`x86sim tool xcodebuild`, Kotlin/Native core), first Debug, then Release with an optimised Kotlin core. The app's state:
onboarding done offline, a 4-workout program accepted, a workout in progress (so a floating banner is on every tab).

## Method

- **Scroll**: a constant-speed drag, 500 pt up in 1.5 s (333 pt/s), then 450 pt back down; the new frames on screen
  while the finger moves (orchard's `RingSampler`: simfb publishes a frame only when the screen changes, so every new
  frame is a change). Apple's Settings scrolled the same way gives the ceiling of this gesture on this phone.
- **Transition** (tab switch, push, full-screen cover, sheet): `framelog.py` copies every published frame and counts
  the pixel rows that changed. The latency is from the tap command to the first frame that changes 1000 rows or more
  (of 2622: a push, a sheet or a tab switch changes most rows; a tapped cell about 150, a looping dot a few dozen); the
  animation is the 1000-row frames in the next 350 ms (21 at 60 Hz), and its longest interval.
- **Continuous** (a timer, a looping video): every new frame in a fixed 4 s window.
- Medians of 3 rounds; the longest interval over all rounds. The Release run did 4 rounds and the first (code not yet
  translated) is left out.

Learned on the way: a fling is no measure of smoothness (its tail moves less than a pixel per frame, so frames
legitimately stop changing, and the scroll indicator fades about 1 s after the scroll ends: a 1000 ms "interval" in
every fling); a tap during a fling's deceleration only stops the list. Reading every frame (`framelog.py`) instead of
the ring's slots alone costs the screen 0-4 frames per second (`dragtest.py`: Settings 53.0-53.9 light, 49.0-53.1
heavy).

## Results

**Scroll**, frames per second while the finger moves (up / down), p95 interval, hitches (> 33 ms) per round:

| | fps | p95 (ms) | hitches / round |
|---|---|---|---|
| Apple's Settings (root list) | **52.3 / 56.4** | 22.8 / 21.1 | 0 / 0 |
| VieLift Home, Debug | 22.9 / 28.6 | 57.2 / 40.1 | 27 / 23 |
| VieLift Home, Release | 20.4 / 24.4 | 65.6 / 46.4 | 24 / 29 |
| VieLift program editor, Debug | 22.9 / 23.7 | 52.3 / 46.2 | 24 / 28 |
| VieLift program editor, Release | 20.4 / 20.4 | 55.5 / 57.0 | 24 / 24 |
| VieLift workout, Debug | 31.8 / 18.0 | 39.8 / 84.5 | 10 / 13 |
| VieLift workout, Release | 18.7 / 27.7 | 46.9 / 41.7 | 18 / 24 |

**Transitions**, Release (Debug in brackets): latency to the first full-screen frame; frames in the first 350 ms;
longest interval among them:

| | latency (ms) | frames (fps) | longest (ms) |
|---|---|---|---|
| Apple's Settings: push General | 863 | 13 (37) | 48 |
| Apple's Settings: pop | 559 | 18 (51) | 31 |
| Tab switches (no animation: one frame) | 404-604 (407-561) | 1 | - |
| Program editor, full-screen cover: open | 1391 (1336) | 9 (26) | 46 |
| Program editor: close | 1206 (1148) | 8 (23) | 58 |
| Stats: Calendar view | 740 (692) | 7 (20) | 78 |
| Stats: Records view | 387 (358) | 5 (14) | 59 |
| Log a set -> the rest screen | 1119 (762) | 1 (one frame) | - |
| Skip the rest | 306 (267) | 1 | - |
| Technique sheet (exercise video): open, one recorded run | 1263 | 2 | - |
| Technique sheet: swipe down | 278 (282) | 4 (11) | 167 |

The technique sheet's opening took longer than the suite's 1.8 s window in all 6 rounds (no frame recorded); one run
recorded alone (`techdump-ios27.log`) shows the sheet in 2 frames after 1.26 s: almost no slide on screen. "Stats: Overview" changes fewer than 1000 rows (an empty Stats screen) and "workout open" ran while
the list was still decelerating: both left out.

**Continuous screens**, Release (Debug): the rest timer 21.8 (25.8) frames per second, 52 hitches in 4 s (its dot
ring is capped at 30 per second by the app); the exercise video in the technique sheet (a 30 fps loop) 21.5 (24.2),
22.8 in the recorded run; Home untouched 55-60 frames per second (a small looping animation drawn at every display
frame), Nutrition 56, Stats and Programs 30 (a looping dot capped at 30 per second, and the banner's clock).

## Where the time goes

- **Not in the app's own code.** Release is no faster than Debug (above). A 4 s CPU profile over two drags
  (`x86sim profile`, Release): the app spent 2.5 s of CPU, 89 % on its main thread, in Apple's frameworks: SwiftUI's
  AttributeGraph updates (17 % of the total), gesture handling (13 %, almost all the scroll's own pan action and the
  SwiftUI updates it drives), live os_log streaming (6.3 %, UIKit's own messages: accessibility notifications and event
  dispatch, with dyld image lookups for each message); the app's own code is 3 of 2714 samples. backboardd spent 1.6 s:
  preparing layers (`prepare_layer` 12.5 % of its total, layer nodes, the hit-test tree), Metal draws 7 %.
- **Neither process saturates a core**: about 45 % each for the app's main thread and backboardd's render thread
  (`top -H`), untouched as while dragging. Untouched, the screen gets 59 frames per second; while dragging 23-29. So a
  scrolling frame costs each side about 16 ms instead of 8, and the two run one after the other.
- **iOS's accessibility switches, no code change** (Home, VieLift relaunched per arm, 2 rounds x 3 drags each way).
  First run: base 26.5 / 28.9 fps, Reduce Motion 30.2 / 31.8, Reduce Transparency 33.0 / 36.7. Second run: both
  switches 28.5 / 31.4, base 31.0 / 32.2. The differences are within the spread between runs (3-5 fps): neither switch
  closes the gap with Settings. Untouched Home drops from 55-60 to 1.5 frames per second with Reduce Motion, and the
  app's CPU from 23-30 % to 0 %.
- **What the phone adds that a device does not have**: the accessibility runtime is loaded in the app (x86sim's
  `snapshot` reads the accessibility tree; a device without VoiceOver does not load it), and os_log messages are
  streamed live (diagnosticd at 10-17 % CPU; the client was not identified).

Not measured: iOS 26.5; Apple's Simulator on a Mac (no Mac here); a SwiftUI app of known content scrolled the same way,
which would separate SwiftUI's own per-frame cost on x86sim from this app's content.

## x86sim agent: what got in the way

- With an app's sheet up, `snapshot` reports SpringBoard in front with 4 elements and none of the app's; label taps
  then fail (the scripts tap such sheets by position).
- `snapshot` lists elements that a floating view covers (the tab bar, a pinned banner), and `tap LABEL` taps the
  element's centre, so the covering view gets the tap (a header button opened the workout through the banner).
- An element whose label changes (a live timer in a button's label) gets a new `@ref` every second: "no element @eN on
  screen now" (the scripts tap it by the snapshot's position).

## Files

- `settings-ref-ios27.{json,log}`: Apple's Settings (`method/vlref.py`, 3 rounds).
- `vielift-debug-ios27.{json,log}`, `vielift-release-ios27.{json,log}`: the screens (`method/vlscreens.py`).
- `ab-motion-transparency-ios27.{json,log}`, `ab-both-ios27.json`: the accessibility switches (`method/abtest.py`).
- `techdump-ios27.log` (`method/techdump.py`): the technique sheet's opening and its video, frame by frame.
- `method/framelog.py` (rows changed per frame), `dragtest.py` (light vs heavy reader), `pushdump.py` (a push's frame
  timeline), `idlediff.py` (what changes on an untouched screen). The profiles stay local: they name the app's symbols.
