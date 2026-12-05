// Metal: the system default device, the default library compiled from Shaders.metal, compute kernels
// with exact results, and a render pipeline drawing one triangle into an offscreen 32x32 BGRA texture
// that is read back (blit into a shared buffer, then getBytes through a linear texture over that buffer).

import Metal
import MetalKit

extension PV {
    static func ints(_ xs: [Int]) -> PV { .a(xs.map { .i($0) }) }
    static func floats(_ xs: [Float]) -> PV { .a(xs.map { .d(Double($0)) }) }
}

enum MetalProbeError: Error, CustomStringConvertible {
    case missing(String)
    var description: String {
        switch self {
        case .missing(let what): return "missing \(what)"
        }
    }
}

/// FNV-1a 64-bit over raw bytes, printed as hex.
func fnv1a(_ bytes: [UInt8]) -> String {
    var h: UInt64 = 0xcbf2_9ce4_8422_2325
    for b in bytes {
        h ^= UInt64(b)
        h = h &* 0x100_0000_01b3
    }
    let hex = String(h, radix: 16)
    return String(repeating: "0", count: 16 - hex.count) + hex
}

struct Readback {
    let bufferPixels: [UInt8]   // tightly packed rows, from the blit destination buffer
    let getBytesPixels: [UInt8] // the same image through MTLTexture.getBytes

    func pixel(_ x: Int, _ y: Int) -> PV {
        let i = (y * 32 + x) * 4
        return .ints([Int(bufferPixels[i]), Int(bufferPixels[i + 1]), Int(bufferPixels[i + 2]), Int(bufferPixels[i + 3])])
    }

    func coverage(background: [UInt8]) -> Int {
        var n = 0
        for i in stride(from: 0, to: bufferPixels.count, by: 4) where Array(bufferPixels[i..<(i + 4)]) != background {
            n += 1
        }
        return n
    }
}

@MainActor
enum MetalProbes {
    static let side = 32

    static func run(device: MTLDevice?) {
        guard let device else {
            Probes.emit("metal.device.available", .b(false))
            return
        }
        Probes.emit("metal.device.available", .b(true))
        Probes.emit("info.metal.device.name", .s(device.name))
        let families: [(String, MTLGPUFamily)] = [("apple4", .apple4), ("apple5", .apple5), ("apple6", .apple6),
                                                  ("apple7", .apple7), ("common3", .common3), ("metal3", .metal3)]
        Probes.emit("info.metal.device.families", .strings(families.filter { device.supportsFamily($0.1) }.map { $0.0 }))
        Probes.emit("info.metal.device.maxThreadsPerThreadgroup", .i(device.maxThreadsPerThreadgroup.width))

        guard let library = device.makeDefaultLibrary() else {
            Probes.emit("metal.library", .o([("error", .s("makeDefaultLibrary returned nil"))]))
            return
        }
        Probes.run("metal.library") {
            let names = library.functionNames.sorted()
            let types = names.map { name -> PV in .i(Int(library.makeFunction(name: name)?.functionType.rawValue ?? 0)) }
            return .o([("functions", .strings(names)), ("types", .a(types))])
        }
        guard let queue = device.makeCommandQueue() else {
            Probes.emit("metal.queue", .b(false))
            return
        }
        Probes.run("metal.compute.addMultiply.exact") {
            let n = 64
            let a: [Float] = (0..<n).map { Float($0) * 0.5 }
            let b: [Float] = (0..<n).map { Float(n - $0) * 0.25 + 1.0 }
            let (sum, product) = try addMultiply(device, queue, library, a, b)
            return .o([("sumFirst8", .floats(Array(sum.prefix(8)))), ("productFirst8", .floats(Array(product.prefix(8)))),
                       ("sumTotal", .d(sum.reduce(0.0) { $0 + Double($1) })), ("productTotal", .d(product.reduce(0.0) { $0 + Double($1) })),
                       ("matchesCPU", .b(sum == zip(a, b).map { $0 + $1 } && product == zip(a, b).map { $0 * $1 }))])
        }
        Probes.run("metal.compute.addMultiply.rounding") {
            let a: [Float] = (0..<16).map { Float($0) * 0.1 }
            let b: [Float] = (0..<16).map { _ in Float(1.0 / 3.0) }
            let (sum, product) = try addMultiply(device, queue, library, a, b)
            return .o([("sum", .floats(sum)), ("product", .floats(product)),
                       ("matchesCPU", .b(sum == zip(a, b).map { $0 + $1 } && product == zip(a, b).map { $0 * $1 }))])
        }
        Probes.run("metal.compute.hash") {
            let input: [UInt32] = (0..<256).map { UInt32($0) }
            let (hashes, total) = try hashReduce(device, queue, library, input)
            return .o([("first4", .ints(hashes.prefix(4).map { Int($0) })), ("xor", .i(Int(hashes.reduce(0, ^)))),
                       ("atomicTotal", .i(Int(total)))])
        }
        Probes.run("metal.render.gradientTriangle") {
            let r = try render(device, queue, library, fragment: "triangle_fragment", clear: MTLClearColor(red: 0, green: 0, blue: 0.25, alpha: 1))
            return .o([("checksum", .s(fnv1a(r.bufferPixels))), ("coverage", .i(r.coverage(background: [64, 0, 0, 255]))),
                       ("center", r.pixel(16, 16)), ("nearTop", r.pixel(16, 6)), ("nearBottomLeft", r.pixel(6, 26)),
                       ("nearBottomRight", r.pixel(25, 26)), ("corner", r.pixel(0, 0)),
                       ("getBytesMatches", .b(r.bufferPixels == r.getBytesPixels))])
        }
        Probes.run("metal.render.solidTriangle") {
            let r = try render(device, queue, library, fragment: "solid_fragment", clear: MTLClearColor(red: 0, green: 0, blue: 0, alpha: 0))
            var rows: [String] = []
            for y in stride(from: 0, to: side, by: 4) {
                var row = ""
                for x in 0..<side {
                    row += r.bufferPixels[(y * side + x) * 4 + 3] == 0 ? "." : "#"
                }
                rows.append(row)
            }
            return .o([("checksum", .s(fnv1a(r.bufferPixels))), ("coverage", .i(r.coverage(background: [0, 0, 0, 0]))),
                       ("inside", r.pixel(16, 16)), ("everyFourthRow", .strings(rows)),
                       ("getBytesMatches", .b(r.bufferPixels == r.getBytesPixels))])
        }
        Probes.run("metal.texture.descriptor") {
            let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: side, height: side, mipmapped: true)
            d.usage = [.renderTarget, .shaderRead]
            d.storageMode = .private
            guard let t = device.makeTexture(descriptor: d) else { throw MetalProbeError.missing("texture") }
            return .o([("width", .i(t.width)), ("height", .i(t.height)), ("mipmapLevels", .i(t.mipmapLevelCount)),
                       ("pixelFormat", .i(Int(t.pixelFormat.rawValue))), ("textureType", .i(Int(t.textureType.rawValue))),
                       ("storageMode", .i(Int(t.storageMode.rawValue))), ("usage", .i(Int(t.usage.rawValue))),
                       ("arrayLength", .i(t.arrayLength)), ("sampleCount", .i(t.sampleCount))])
        }
    }

    // MARK: compute

    static func addMultiply(_ device: MTLDevice, _ queue: MTLCommandQueue, _ library: MTLLibrary,
                            _ a: [Float], _ b: [Float]) throws -> ([Float], [Float]) {
        guard let fn = library.makeFunction(name: "add_multiply") else { throw MetalProbeError.missing("add_multiply") }
        let pipeline = try device.makeComputePipelineState(function: fn)
        let n = a.count
        let length = n * MemoryLayout<Float>.stride
        guard let ba = device.makeBuffer(bytes: a, length: length, options: .storageModeShared),
              let bb = device.makeBuffer(bytes: b, length: length, options: .storageModeShared),
              let sum = device.makeBuffer(length: length, options: .storageModeShared),
              let product = device.makeBuffer(length: length, options: .storageModeShared),
              let cb = queue.makeCommandBuffer(),
              let enc = cb.makeComputeCommandEncoder() else { throw MetalProbeError.missing("compute resources") }
        var count = UInt32(n)
        enc.setComputePipelineState(pipeline)
        enc.setBuffer(ba, offset: 0, index: 0)
        enc.setBuffer(bb, offset: 0, index: 1)
        enc.setBuffer(sum, offset: 0, index: 2)
        enc.setBuffer(product, offset: 0, index: 3)
        enc.setBytes(&count, length: MemoryLayout<UInt32>.stride, index: 4)
        let width = threadgroupWidth(pipeline, total: n)
        enc.dispatchThreadgroups(MTLSize(width: n / width, height: 1, depth: 1),
                                 threadsPerThreadgroup: MTLSize(width: width, height: 1, depth: 1))
        enc.endEncoding()
        cb.commit()
        cb.waitUntilCompleted()
        if let error = cb.error { throw error }
        let s = Array(UnsafeBufferPointer(start: sum.contents().bindMemory(to: Float.self, capacity: n), count: n))
        let p = Array(UnsafeBufferPointer(start: product.contents().bindMemory(to: Float.self, capacity: n), count: n))
        return (s, p)
    }

    static func hashReduce(_ device: MTLDevice, _ queue: MTLCommandQueue, _ library: MTLLibrary,
                           _ input: [UInt32]) throws -> ([UInt32], UInt32) {
        guard let fn = library.makeFunction(name: "hash_reduce") else { throw MetalProbeError.missing("hash_reduce") }
        let pipeline = try device.makeComputePipelineState(function: fn)
        let n = input.count
        let length = n * MemoryLayout<UInt32>.stride
        var zero: UInt32 = 0
        guard let bin = device.makeBuffer(bytes: input, length: length, options: .storageModeShared),
              let bhash = device.makeBuffer(length: length, options: .storageModeShared),
              let btotal = device.makeBuffer(bytes: &zero, length: MemoryLayout<UInt32>.stride, options: .storageModeShared),
              let cb = queue.makeCommandBuffer(),
              let enc = cb.makeComputeCommandEncoder() else { throw MetalProbeError.missing("compute resources") }
        enc.setComputePipelineState(pipeline)
        enc.setBuffer(bin, offset: 0, index: 0)
        enc.setBuffer(bhash, offset: 0, index: 1)
        enc.setBuffer(btotal, offset: 0, index: 2)
        let width = threadgroupWidth(pipeline, total: n)
        enc.dispatchThreadgroups(MTLSize(width: n / width, height: 1, depth: 1),
                                 threadsPerThreadgroup: MTLSize(width: width, height: 1, depth: 1))
        enc.endEncoding()
        cb.commit()
        cb.waitUntilCompleted()
        if let error = cb.error { throw error }
        let hashes = Array(UnsafeBufferPointer(start: bhash.contents().bindMemory(to: UInt32.self, capacity: n), count: n))
        let total = btotal.contents().load(as: UInt32.self)
        return (hashes, total)
    }

    /// The largest power of two <= 16 that the pipeline allows and that divides `total`.
    static func threadgroupWidth(_ pipeline: MTLComputePipelineState, total: Int) -> Int {
        var w = 16
        while w > 1 && (w > pipeline.maxTotalThreadsPerThreadgroup || total % w != 0) {
            w /= 2
        }
        return w
    }

    // MARK: render

    static func render(_ device: MTLDevice, _ queue: MTLCommandQueue, _ library: MTLLibrary,
                       fragment: String, clear: MTLClearColor) throws -> Readback {
        let desc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: side, height: side, mipmapped: false)
        desc.usage = [.renderTarget, .shaderRead]
        desc.storageMode = .private
        guard let target = device.makeTexture(descriptor: desc) else { throw MetalProbeError.missing("render target") }

        let pd = MTLRenderPipelineDescriptor()
        pd.vertexFunction = library.makeFunction(name: "triangle_vertex")
        pd.fragmentFunction = library.makeFunction(name: fragment)
        pd.colorAttachments[0].pixelFormat = .bgra8Unorm
        let pipeline = try device.makeRenderPipelineState(descriptor: pd)

        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = target
        pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].storeAction = .store
        pass.colorAttachments[0].clearColor = clear

        let positions: [SIMD2<Float>] = [SIMD2(-0.75, -0.75), SIMD2(0.75, -0.75), SIMD2(0.0, 0.75)]
        let colors: [SIMD4<Float>] = [SIMD4(1, 0, 0, 1), SIMD4(0, 1, 0, 1), SIMD4(0, 0, 1, 1)]
        var solid = SIMD4<Float>(1.0, 0.5, 0.0, 1.0)

        let alignment = device.minimumLinearTextureAlignment(for: .bgra8Unorm)
        let packedRow = side * 4
        let bytesPerRow = (packedRow + alignment - 1) / alignment * alignment
        guard let readback = device.makeBuffer(length: bytesPerRow * side, options: .storageModeShared),
              let cb = queue.makeCommandBuffer(),
              let enc = cb.makeRenderCommandEncoder(descriptor: pass) else { throw MetalProbeError.missing("render resources") }
        enc.setRenderPipelineState(pipeline)
        enc.setVertexBytes(positions, length: MemoryLayout<SIMD2<Float>>.stride * positions.count, index: 0)
        enc.setVertexBytes(colors, length: MemoryLayout<SIMD4<Float>>.stride * colors.count, index: 1)
        enc.setFragmentBytes(&solid, length: MemoryLayout<SIMD4<Float>>.stride, index: 0)
        enc.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        enc.endEncoding()
        guard let blit = cb.makeBlitCommandEncoder() else { throw MetalProbeError.missing("blit encoder") }
        blit.copy(from: target, sourceSlice: 0, sourceLevel: 0, sourceOrigin: MTLOrigin(x: 0, y: 0, z: 0),
                  sourceSize: MTLSize(width: side, height: side, depth: 1), to: readback, destinationOffset: 0,
                  destinationBytesPerRow: bytesPerRow, destinationBytesPerImage: bytesPerRow * side)
        blit.endEncoding()
        cb.commit()
        cb.waitUntilCompleted()
        if let error = cb.error { throw error }

        var packed = [UInt8](repeating: 0, count: packedRow * side)
        let raw = readback.contents().bindMemory(to: UInt8.self, capacity: bytesPerRow * side)
        for y in 0..<side {
            for x in 0..<packedRow {
                packed[y * packedRow + x] = raw[y * bytesPerRow + x]
            }
        }

        // The same image again, through MTLTexture.getBytes on a shared texture filled by a blit. (A linear texture over a
        // shared buffer fails an assertion in Apple's simulator: "Linear texture can only be created on buffers with
        // MTLStorageModePrivate in the simulator" — orchard reference run, Xcode 26.3.)
        let sharedDesc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: side, height: side, mipmapped: false)
        sharedDesc.usage = [.shaderRead]
        sharedDesc.storageMode = .shared
        guard let shared = device.makeTexture(descriptor: sharedDesc), let cb2 = queue.makeCommandBuffer(),
              let blit2 = cb2.makeBlitCommandEncoder() else { throw MetalProbeError.missing("shared texture") }
        blit2.copy(from: target, sourceSlice: 0, sourceLevel: 0, sourceOrigin: MTLOrigin(x: 0, y: 0, z: 0),
                   sourceSize: MTLSize(width: side, height: side, depth: 1), to: shared, destinationSlice: 0,
                   destinationLevel: 0, destinationOrigin: MTLOrigin(x: 0, y: 0, z: 0))
        blit2.endEncoding()
        cb2.commit()
        cb2.waitUntilCompleted()
        if let error = cb2.error { throw error }
        var viaGetBytes = [UInt8](repeating: 0, count: packedRow * side)
        viaGetBytes.withUnsafeMutableBytes { ptr in
            shared.getBytes(ptr.baseAddress!, bytesPerRow: packedRow, from: MTLRegionMake2D(0, 0, side, side), mipmapLevel: 0)
        }
        return Readback(bufferPixels: packed, getBytesPixels: viaGetBytes)
    }

    // MARK: on-screen view

    static func viewProbes(_ view: MTKView?, _ renderer: TriangleRenderer?) {
        guard let view, let renderer else {
            Probes.emit("metal.mtkview", .o([("present", .b(false))]))
            return
        }
        Probes.emit("metal.mtkview", .o([("present", .b(true)), ("hasDevice", .b(view.device != nil)),
                                         ("colorPixelFormat", .i(Int(view.colorPixelFormat.rawValue))),
                                         ("depthStencilPixelFormat", .i(Int(view.depthStencilPixelFormat.rawValue))),
                                         ("framebufferOnly", .b(view.framebufferOnly)), ("sampleCount", .i(view.sampleCount)),
                                         ("preferredFramesPerSecond", .i(view.preferredFramesPerSecond)),
                                         ("drew", .b(renderer.drawCount > 0)), ("pipelineReady", .b(renderer.pipelineReady))]))
        Probes.emit("info.metal.mtkview.drawCount", .i(renderer.drawCount))
        Probes.emit("info.metal.mtkview.drawableSize", .ints([Int(view.drawableSize.width), Int(view.drawableSize.height)]))
    }
}
