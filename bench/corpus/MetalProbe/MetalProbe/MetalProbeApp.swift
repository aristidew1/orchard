// MetalProbe: prints deterministic Metal probes (device, default library, compute, offscreen render
// with readback) and shows an MTKView drawing the same triangle, then stays on screen
// (or exits when launched with -OrchardExitAfterProbes YES).

import MetalKit
import QuartzCore
import SwiftUI
import UIKit

@main
struct MetalProbeApp: App {
    init() {
        setvbuf(stdout, nil, _IOLBF, 0)
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}

/// Draws one interpolated triangle on a dark blue background every frame.
final class TriangleRenderer: NSObject, MTKViewDelegate {
    private let queue: MTLCommandQueue?
    private let pipeline: MTLRenderPipelineState?
    private(set) var drawCount = 0
    private(set) var firstDrawTime: CFTimeInterval?

    var pipelineReady: Bool { pipeline != nil }

    init(device: MTLDevice, pixelFormat: MTLPixelFormat) {
        queue = device.makeCommandQueue()
        var state: MTLRenderPipelineState?
        if let library = device.makeDefaultLibrary() {
            let pd = MTLRenderPipelineDescriptor()
            pd.vertexFunction = library.makeFunction(name: "triangle_vertex")
            pd.fragmentFunction = library.makeFunction(name: "triangle_fragment")
            pd.colorAttachments[0].pixelFormat = pixelFormat
            state = try? device.makeRenderPipelineState(descriptor: pd)
        }
        pipeline = state
        super.init()
    }

    func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}

    func draw(in view: MTKView) {
        guard let pipeline, let queue, let pass = view.currentRenderPassDescriptor, let drawable = view.currentDrawable,
              let cb = queue.makeCommandBuffer(), let enc = cb.makeRenderCommandEncoder(descriptor: pass) else { return }
        let positions: [SIMD2<Float>] = [SIMD2(-0.75, -0.75), SIMD2(0.75, -0.75), SIMD2(0.0, 0.75)]
        let colors: [SIMD4<Float>] = [SIMD4(1, 0, 0, 1), SIMD4(0, 1, 0, 1), SIMD4(0, 0, 1, 1)]
        enc.setRenderPipelineState(pipeline)
        enc.setVertexBytes(positions, length: MemoryLayout<SIMD2<Float>>.stride * positions.count, index: 0)
        enc.setVertexBytes(colors, length: MemoryLayout<SIMD4<Float>>.stride * colors.count, index: 1)
        enc.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        enc.endEncoding()
        cb.present(drawable)
        cb.commit()
        if drawCount == 0 {
            firstDrawTime = CACurrentMediaTime()
        }
        drawCount += 1
    }
}

@MainActor
enum MetalScene {
    static let device = MTLCreateSystemDefaultDevice()
    static weak var view: MTKView?
    static var renderer: TriangleRenderer?
}

struct MetalTriangleView: UIViewRepresentable {
    func makeUIView(context: Context) -> MTKView {
        let view = MTKView(frame: CGRect(x: 0, y: 0, width: 200, height: 200), device: MetalScene.device)
        view.colorPixelFormat = .bgra8Unorm
        view.clearColor = MTLClearColor(red: 0, green: 0, blue: 0.25, alpha: 1)
        view.preferredFramesPerSecond = 30
        view.accessibilityIdentifier = "metalView"
        if let device = MetalScene.device {
            let renderer = TriangleRenderer(device: device, pixelFormat: view.colorPixelFormat)
            view.delegate = renderer
            MetalScene.renderer = renderer
        }
        MetalScene.view = view
        return view
    }

    func updateUIView(_ uiView: MTKView, context: Context) {}
}

struct ContentView: View {
    @State private var status = "Running probes…"

    var body: some View {
        VStack(spacing: 16) {
            Text("MetalProbe").font(.largeTitle).bold()
            MetalTriangleView()
                .frame(width: 200, height: 200)
            Text(status).accessibilityIdentifier("statusLabel")
        }
        .padding()
        .task {
            let n = await ProbeRunner.runAll()
            status = "Done: \(n) probes"
        }
    }
}

@MainActor
enum ProbeRunner {
    static func runAll() async -> Int {
        let start = CACurrentMediaTime()
        // Let the MTKView lay out and draw a few frames first.
        try? await Task.sleep(nanoseconds: 700_000_000)
        // Then, if it has not drawn yet, wait for its first frame, up to 60 s more. How soon an MTKView first draws depends
        // on the host, not on Metal: its display link fires once the main thread is free of the launch's first commit,
        // and the first drawables are the slowest. Apple's simulator drew 1 to 23 frames in the 0.7 s above on GitHub's
        // runners, x86sim 0 to 16. The probe asks whether the view draws; when it first drew is recorded apart (info).
        var waits = 0
        while MetalScene.renderer.map({ $0.drawCount == 0 }) == true && waits < 3000 {
            try? await Task.sleep(nanoseconds: 20_000_000)
            waits += 1
        }
        print("ORCHARD-PROBE-BEGIN {\"app\":\"MetalProbe\",\"schema\":1}")
        MetalProbes.run(device: MetalScene.device)
        MetalProbes.viewProbes(MetalScene.view, MetalScene.renderer)
        // Seconds from this task's start (the view is going on screen) to the end of the first draw(in:).
        let firstDraw = MetalScene.renderer?.firstDrawTime.map { PV.d((($0 - start) * 100).rounded() / 100) } ?? .null
        Probes.emit("info.metal.mtkview.firstDrawSeconds", firstDraw)
        Probes.done()
        if UserDefaults.standard.bool(forKey: "OrchardExitAfterProbes") {
            exit(0)
        }
        return Probes.count
    }
}
