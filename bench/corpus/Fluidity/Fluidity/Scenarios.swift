// The four Fluidity scenarios. Each one starts its FrameRecorder (or, for input, its own display link) once its view is
// on screen; see FluidityApp.swift for what is printed.

import SwiftUI
import UIKit

// MARK: - animation: SwiftUI views changed every frame

struct AnimationScene: View {
    @State private var pulse = false
    @State private var start: Date?

    var body: some View {
        ZStack {
            Color(white: 0.08)
            TimelineView(.animation) { context in
                let t = start.map { context.date.timeIntervalSince($0) } ?? 0
                ZStack {
                    ForEach(0..<24, id: \.self) { i in
                        Petal(index: i, time: t)
                    }
                    Text(String(format: "%06.2f", t))
                        .font(.system(size: 30, weight: .semibold, design: .monospaced))
                        .foregroundStyle(.white)
                    Capsule()
                        .fill(Color.orange)
                        .frame(width: 90, height: 18)
                        .offset(x: 140 * sin(t * 2), y: 230)
                }
            }
            Circle()
                .fill(Color.cyan.opacity(0.85))
                .frame(width: 70, height: 70)
                .scaleEffect(pulse ? 1.4 : 0.7)
                .offset(y: -260)
                .animation(.easeInOut(duration: 0.6).repeatForever(autoreverses: true), value: pulse)
        }
        .onAppear {
            start = Date()
            pulse = true
            let r = FrameRecorder(scenario: "animation")
            r.extra = { ["views": 27] }
            Bench.recorder = r
            r.start()
        }
    }
}

struct Petal: View {
    let index: Int
    let time: Double

    var body: some View {
        let fi = Double(index)
        let angle: Double = fi * 15.0 + time * 90.0
        let wave: Double = sin(time * 3.0 + fi)
        return RoundedRectangle(cornerRadius: 6)
            .fill(Color(hue: fi / 24.0, saturation: 0.7, brightness: 0.95))
            .frame(width: 18, height: 64)
            .offset(y: -112)
            .rotationEffect(.degrees(angle))
            .scaleEffect(CGFloat(1.0 + 0.15 * wave))
    }
}

// MARK: - core-animation: layers animated by the render server

final class CoreAnimationController: UIViewController {
    private let ring = CALayer()

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(white: 0.08, alpha: 1)
        ring.bounds = CGRect(x: 0, y: 0, width: 300, height: 300)
        for i in 0..<12 {
            let bar = CALayer()
            let angle = CGFloat(i) / 12 * 2 * .pi
            bar.bounds = CGRect(x: 0, y: 0, width: 22, height: 84)
            bar.cornerRadius = 8
            bar.backgroundColor = UIColor(hue: CGFloat(i) / 12, saturation: 0.7, brightness: 0.95, alpha: 1).cgColor
            bar.position = CGPoint(x: 150 + 105 * sin(angle), y: 150 - 105 * cos(angle))
            bar.transform = CATransform3DMakeRotation(angle, 0, 0, 1)
            let fade = CABasicAnimation(keyPath: "opacity")
            fade.fromValue = 1.0
            fade.toValue = 0.25
            fade.duration = 0.6
            fade.autoreverses = true
            fade.repeatCount = .infinity
            fade.timeOffset = Double(i) * 0.1
            bar.add(fade, forKey: "fade")
            ring.addSublayer(bar)
        }
        view.layer.addSublayer(ring)
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        ring.position = CGPoint(x: view.bounds.midX, y: view.bounds.midY)
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        let spin = CABasicAnimation(keyPath: "transform.rotation.z")
        spin.fromValue = 0
        spin.toValue = 2 * Double.pi
        spin.duration = 2
        spin.repeatCount = .infinity
        ring.add(spin, forKey: "spin")
        let r = FrameRecorder(scenario: "core-animation")
        r.extra = { ["layers": 13] }
        Bench.recorder = r
        r.start()
    }
}

// MARK: - scroll: a long table scrolled at constant speed

final class ScrollController: UIViewController, UITableViewDataSource {
    static let rows = 500
    static let rowHeight: CGFloat = 64
    static let speed: CGFloat = 1200   // points per second
    static let symbols = ["star.fill", "heart.fill", "bolt.fill", "leaf.fill", "flame.fill", "cloud.fill",
                          "moon.fill", "sun.max.fill", "drop.fill", "bell.fill"]
    static let colors: [UIColor] = [.systemRed, .systemOrange, .systemYellow, .systemGreen, .systemTeal,
                                    .systemBlue, .systemIndigo, .systemPurple, .systemPink, .systemBrown]
    static let phrases = ["Fixed content, no network", "The same rows on every backend", "Scrolled by the display link",
                          "1200 points per second", "Cells are reused as they leave the screen",
                          "Each row has a symbol and two labels", "Nothing here is random"]

    private let table = UITableView(frame: .zero, style: .plain)
    private var configured = 0

    override func viewDidLoad() {
        super.viewDidLoad()
        table.frame = view.bounds
        table.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        table.dataSource = self
        table.rowHeight = Self.rowHeight
        table.estimatedRowHeight = Self.rowHeight
        table.register(UITableViewCell.self, forCellReuseIdentifier: "row")
        view.addSubview(table)
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        let r = FrameRecorder(scenario: "scroll")
        let top = -table.adjustedContentInset.top
        let maxY = CGFloat(Self.rows) * Self.rowHeight - table.bounds.height
        r.onFrame = { [weak self] t in
            guard let self else { return }
            self.table.contentOffset = CGPoint(x: 0, y: min(maxY, top + Self.speed * CGFloat(t)))
        }
        r.extra = { [weak self] in
            ["rows": Self.rows, "speed_pt_s": Double(Self.speed), "cells_configured": self?.configured ?? 0,
             "offset_end": Double(self?.table.contentOffset.y ?? 0)]
        }
        Bench.recorder = r
        r.start()
    }

    func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int { Self.rows }

    func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        configured += 1
        let row = indexPath.row
        let cell = tableView.dequeueReusableCell(withIdentifier: "row", for: indexPath)
        var content = UIListContentConfiguration.subtitleCell()
        content.text = "Row \(row + 1)"
        content.secondaryText = Self.phrases[row % Self.phrases.count]
        content.image = UIImage(systemName: Self.symbols[row % Self.symbols.count])
        content.imageProperties.tintColor = Self.colors[row % Self.colors.count]
        cell.contentConfiguration = content
        cell.accessoryType = .disclosureIndicator
        return cell
    }
}

// MARK: - input: touch-down to the frame that shows it

final class TapPad: UIView {
    var onTouchDown: ((UITouch) -> Void)?

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        if let touch = touches.first {
            onTouchDown?(touch)
        }
    }
}

/// Each touch-down changes the pad's colour and counter. The app notes the touch (the event's own timestamp and when
/// UIKit delivered it), when Core Animation committed the change (the main run loop's next sleep), and the first
/// display-link callback after that commit (with the link's target timestamp, Core Animation's own estimate of when that
/// frame reaches the display). Wall-clock times (the host's clock on both backends) let the harness add the time from
/// its tap command to the delivery.
final class InputController: UIViewController {
    private struct Pending {
        let index: Int
        let touch: CFTimeInterval
        let wall: Double
        let event: CFTimeInterval
        var commit: CFTimeInterval?
    }

    private let pad = TapPad()
    private let label = UILabel()
    private let expected = Int(Bench.number("OrchardFluidityTaps", 10))
    private let timeout = Bench.number("OrchardFluidityTapTimeout", 60)
    private let palette: [UIColor] = [UIColor(red: 0.12, green: 0.35, blue: 0.85, alpha: 1),
                                      UIColor(red: 0.90, green: 0.45, blue: 0.10, alpha: 1)]
    private var link: CADisplayLink?
    private var pending: Pending?
    private var taps: [[String: Any]] = []
    private var count = 0
    private var done = false

    override func viewDidLoad() {
        super.viewDidLoad()
        pad.frame = view.bounds
        pad.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        pad.backgroundColor = palette[0]
        pad.accessibilityIdentifier = "tap-pad"
        pad.onTouchDown = { [weak self] touch in self?.touched(touch) }
        label.text = "Taps: 0"
        label.font = .monospacedDigitSystemFont(ofSize: 44, weight: .bold)
        label.textColor = .white
        label.textAlignment = .center
        label.frame = CGRect(x: 0, y: 0, width: 300, height: 60)
        label.autoresizingMask = [.flexibleLeftMargin, .flexibleRightMargin, .flexibleTopMargin, .flexibleBottomMargin]
        pad.addSubview(label)
        view.addSubview(pad)
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        label.center = CGPoint(x: pad.bounds.midX, y: pad.bounds.midY)
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        let l = CADisplayLink(target: self, selector: #selector(tick(_:)))
        l.add(to: .main, forMode: .common)
        link = l
        // Ready once the pad has been on screen for the warm-up; the harness starts tapping then.
        DispatchQueue.main.asyncAfter(deadline: .now() + min(Bench.warmup, 1.0)) { [weak self] in
            guard let self else { return }
            let f = self.pad.convert(self.pad.bounds, to: nil)
            Bench.emit("ORCHARD-FLUIDITY-READY", ["scenario": "input", "taps": self.expected,
                                                  "pad_pt": [f.minX, f.minY, f.width, f.height],
                                                  "wall": Date().timeIntervalSince1970])
            DispatchQueue.main.asyncAfter(deadline: .now() + self.timeout) { [weak self] in
                self?.finish(timedOut: true)
            }
        }
    }

    private func touched(_ touch: UITouch) {
        let now = CACurrentMediaTime()
        let wall = Date().timeIntervalSince1970
        count += 1
        pad.backgroundColor = palette[count % palette.count]
        label.text = "Taps: \(count)"
        pending = Pending(index: count, touch: now, wall: wall, event: touch.timestamp)
        // Core Animation commits the change when the main run loop is about to sleep; this observer runs after it.
        let observer = CFRunLoopObserverCreateWithHandler(nil, CFRunLoopActivity.beforeWaiting.rawValue, false, Int.max) { [weak self] _, _ in
            MainActor.assumeIsolated {
                if self?.pending?.commit == nil {
                    self?.pending?.commit = CACurrentMediaTime()
                }
            }
        }
        CFRunLoopAddObserver(CFRunLoopGetMain(), observer, .commonModes)
    }

    @objc private func tick(_ l: CADisplayLink) {
        // The first display-link callback after the commit: the frame that carries the change starts here. Its time is
        // read from the clock, not from the link's timestamps, whose meaning differs between runtimes (Apple's
        // Simulator calls back about one frame after `timestamp`, x86sim right after it).
        guard !done, let p = pending, let commit = p.commit else { return }
        let now = CACurrentMediaTime()
        pending = nil
        let record: [String: Any] = [
            "i": p.index,
            "touch_wall": p.wall,
            "frame_wall": p.wall + (now - p.touch),
            "event_to_touch_ms": (p.touch - p.event) * 1000,
            "touch_to_commit_ms": (commit - p.touch) * 1000,
            "touch_to_frame_ms": (now - p.touch) * 1000,
            "touch_to_display_est_ms": (l.targetTimestamp - p.touch) * 1000,
            "link_lag_ms": (now - l.timestamp) * 1000,
        ]
        taps.append(record)
        Bench.emit("ORCHARD-FLUIDITY-TAP", record)
        if taps.count >= expected {
            finish(timedOut: false)
        }
    }

    private func finish(timedOut: Bool) {
        guard !done else { return }
        done = true
        link?.invalidate()
        Bench.emit("ORCHARD-FLUIDITY", ["scenario": "input", "taps": taps, "expected": expected, "touches": count,
                                        "timed_out": timedOut, "max_fps": Bench.maximumFramesPerSecond()])
        print("ORCHARD-FLUIDITY-DONE")
    }
}
