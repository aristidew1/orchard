// Fluidity: frame pacing and input latency, measured inside the app the same way on every backend.
//
// Launch with `-OrchardFluidity <scenario>`:
//   animation       SwiftUI views changed every frame (TimelineView) plus a repeating SwiftUI animation
//   core-animation  Core Animation layers animated by the render server; the app's main thread stays idle
//   scroll          a 500-row UITableView scrolled at a constant 1200 pt/s from the display link
//   input           a full-screen pad: each touch-down changes its colour and counter; the harness taps it
//
// Animations stay enabled (this app never takes -OrchardNoAnimations). Every frame scenario runs a 2 s warm-up, then
// measures 5 s, and prints `ORCHARD-FLUIDITY {json}` with each frame's display-link interval in microseconds; the
// harness (orchard/bench/fluidity.py) computes fps, percentiles and hitches from them, identically for both backends.
// Content is fixed (no network, no randomness); positions are a function of the time since the first frame.

import SwiftUI
import UIKit

@main
struct FluidityApp: App {
    init() {
        setvbuf(stdout, nil, _IOLBF, 0)
        print("ORCHARD-EVENT init")
    }

    var body: some Scene {
        WindowGroup {
            RootView()
        }
    }
}

enum Bench {
    static let scenario = UserDefaults.standard.string(forKey: "OrchardFluidity") ?? "animation"
    static let warmup = number("OrchardFluidityWarmup", 2.0)
    static let duration = number("OrchardFluidityDuration", 5.0)
    /// The recorder of the running scenario (kept alive here: a display link does not retain its owner's owner).
    @MainActor static var recorder: FrameRecorder?

    static func number(_ key: String, _ fallback: Double) -> Double {
        let v = UserDefaults.standard.double(forKey: key)   // launch arguments arrive as strings; double() parses them
        return v > 0 ? v : fallback
    }

    static func emit(_ tag: String, _ object: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: object, options: [.sortedKeys]) else {
            print("\(tag) {\"error\":\"unserialisable\"}")
            return
        }
        print("\(tag) \(String(decoding: data, as: UTF8.self))")
    }

    @MainActor static func maximumFramesPerSecond() -> Int {
        for scene in UIApplication.shared.connectedScenes {
            if let ws = scene as? UIWindowScene {
                return ws.screen.maximumFramesPerSecond
            }
        }
        return 0
    }
}

struct RootView: View {
    var body: some View {
        content
            .ignoresSafeArea()
            .onAppear {
                print("ORCHARD-EVENT appear \(Bench.scenario)")
            }
    }

    @ViewBuilder private var content: some View {
        switch Bench.scenario {
        case "animation":
            AnimationScene()
        case "core-animation":
            UIKitHost { CoreAnimationController() }
        case "scroll":
            UIKitHost { ScrollController() }
        case "input":
            UIKitHost { InputController() }
        default:
            Text("Unknown scenario: \(Bench.scenario)")
        }
    }
}

struct UIKitHost<Controller: UIViewController>: UIViewControllerRepresentable {
    let make: () -> Controller

    init(_ make: @escaping () -> Controller) {
        self.make = make
    }

    func makeUIViewController(context: Context) -> Controller { make() }
    func updateUIViewController(_ controller: Controller, context: Context) {}
}

/// How long the main thread was awake (not waiting in its run loop) while it is measured: the app's own work per
/// frame (event handling, SwiftUI updates, layout, Core Animation commits), whatever the backend.
@MainActor
final class MainThreadBusy {
    private var observers: [CFRunLoopObserver] = []
    private var wokeAt: CFTimeInterval = 0
    private var asleep = false
    private(set) var busy: CFTimeInterval = 0
    private(set) var wakeups = 0
    private var startedAt: CFTimeInterval = 0

    func start() {
        startedAt = CACurrentMediaTime()
        wokeAt = startedAt          // called from a display-link callback: the thread is awake now
        let wake = CFRunLoopObserverCreateWithHandler(nil, CFRunLoopActivity.afterWaiting.rawValue, true, Int.min) { [unowned self] _, _ in
            MainActor.assumeIsolated {
                self.wokeAt = CACurrentMediaTime()
                self.asleep = false
                self.wakeups += 1
            }
        }
        let sleep = CFRunLoopObserverCreateWithHandler(nil, CFRunLoopActivity.beforeWaiting.rawValue, true, Int.max) { [unowned self] _, _ in
            MainActor.assumeIsolated {
                if !self.asleep {
                    self.busy += CACurrentMediaTime() - self.wokeAt
                    self.asleep = true
                }
            }
        }
        for o in [wake, sleep] {
            if let o {
                CFRunLoopAddObserver(CFRunLoopGetMain(), o, .commonModes)
                observers.append(o)
            }
        }
    }

    func stop() -> (busy: Double, wall: Double, wakeups: Int) {
        let now = CACurrentMediaTime()
        if !asleep {
            busy += now - wokeAt
        }
        for o in observers {
            CFRunLoopObserverInvalidate(o)
        }
        observers.removeAll()
        return (busy, now - startedAt, wakeups)
    }
}

/// Records every display-link frame of the measured window. `onFrame` gets the time from the first frame to the
/// frame being prepared (the link's target timestamp), so animated positions depend on time, not on frame counts.
@MainActor
final class FrameRecorder: NSObject {
    let scenario: String
    var onFrame: ((CFTimeInterval) -> Void)?
    var extra: () -> [String: Any] = { [:] }
    private var link: CADisplayLink?
    private var first: CFTimeInterval = -1
    private var measureStart: CFTimeInterval = -1
    private var stamps: [CFTimeInterval] = []
    private var budgets: [CFTimeInterval] = []
    private var lags: [CFTimeInterval] = []
    private let busy = MainThreadBusy()
    private(set) var finished = false

    init(scenario: String) {
        self.scenario = scenario
    }

    func start() {
        let l = CADisplayLink(target: self, selector: #selector(tick(_:)))
        l.add(to: .main, forMode: .common)
        link = l
    }

    @objc private func tick(_ l: CADisplayLink) {
        if first < 0 {
            first = l.timestamp
        }
        if !finished {
            onFrame?(l.targetTimestamp - first)
        }
        guard !finished else { return }
        if measureStart < 0 {
            guard l.timestamp - first >= Bench.warmup else { return }
            measureStart = l.timestamp
            busy.start()
            Bench.emit("ORCHARD-FLUIDITY-MEASURE", ["scenario": scenario, "seconds": Bench.duration,
                                                    "wall": Date().timeIntervalSince1970])
        }
        stamps.append(l.timestamp)
        budgets.append(l.targetTimestamp - l.timestamp)
        lags.append(CACurrentMediaTime() - l.timestamp)
        if l.timestamp - measureStart >= Bench.duration {
            finish(l)
        }
    }

    private func finish(_ l: CADisplayLink) {
        finished = true
        let b = busy.stop()
        var frames: [Int] = []
        for i in 1..<stamps.count {
            frames.append(Int(((stamps[i] - stamps[i - 1]) * 1e6).rounded()))
        }
        let sortedBudgets = budgets.sorted()
        let sortedLags = lags.sorted()
        var object: [String: Any] = [
            "scenario": scenario,
            "warmup_s": Bench.warmup,
            "window_s": (stamps.last ?? 0) - (stamps.first ?? 0),
            "frame_us": frames,
            "nominal_frame_us": Int((sortedBudgets[sortedBudgets.count / 2] * 1e6).rounded()),
            "link_duration_us": Int((l.duration * 1e6).rounded()),
            "callback_lag_p50_us": Int((sortedLags[sortedLags.count / 2] * 1e6).rounded()),
            "max_fps": Bench.maximumFramesPerSecond(),
            "main_busy_s": b.busy,
            "main_wall_s": b.wall,
            "main_wakeups": b.wakeups,
        ]
        object.merge(extra()) { _, new in new }
        Bench.emit("ORCHARD-FLUIDITY", object)
        print("ORCHARD-FLUIDITY-DONE")
    }
}
