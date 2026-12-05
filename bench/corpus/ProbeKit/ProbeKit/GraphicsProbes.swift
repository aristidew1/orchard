// Core Graphics probes: geometry maths (must match exactly) and small rasterisations
// (antialiasing and gradient interpolation, compared with a tolerance).

import CoreGraphics
import UIKit

@MainActor
enum GraphicsProbes {
    static func bitmap(_ w: Int, _ h: Int, _ draw: (CGContext) -> Void) -> [UInt8] {
        let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                            space: CGColorSpace(name: CGColorSpace.sRGB)!,
                            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        draw(ctx)
        let p = ctx.data!.bindMemory(to: UInt8.self, capacity: w * h * 4)
        return Array(UnsafeBufferPointer(start: p, count: w * h * 4))
    }

    static func run() {
        let P = Probes.self
        P.run("cg.affine") {
            let t = CGAffineTransform(translationX: 10, y: 20).rotated(by: .pi / 2).scaledBy(x: 2, y: 3)
            let p = CGPoint(x: 1, y: 1).applying(t)
            return .a([t.a, t.b, t.c, t.d, t.tx, t.ty, p.x, p.y].map { PV.rounded(Double($0), 9) } + [PV.b(t.inverted().isIdentity)])
        }
        P.run("cg.rect.ops") {
            let r = CGRect(x: 0.4, y: 1.6, width: 10.2, height: 5.5)
            return .a([PV.rect(r.integral), PV.rect(r.insetBy(dx: 2, dy: 2)), PV.rect(r.union(CGRect(x: -5, y: -5, width: 1, height: 1))),
                       PV.rect(r.intersection(CGRect(x: 5, y: 3, width: 100, height: 100))),
                       PV.rect(CGRect(x: 10, y: 10, width: -4, height: -6).standardized),
                       .b(CGRect.null.isNull), PV.rect(r.offsetBy(dx: 1, dy: -1)),
                       .b(r.contains(CGPoint(x: 10.6, y: 7.1))), .b(r.contains(CGPoint(x: 10.5, y: 7.0)))])
        }
        P.run("cg.path.bbox") {
            let p = CGMutablePath()
            p.addArc(center: .zero, radius: 10, startAngle: 0, endAngle: .pi / 2, clockwise: false)
            let rr = CGPath(roundedRect: CGRect(x: 0, y: 0, width: 100, height: 50), cornerWidth: 12, cornerHeight: 12, transform: nil)
            return .a([PV.rect(p.boundingBox), PV.rect(p.boundingBoxOfPath), PV.rect(rr.boundingBoxOfPath),
                       .b(rr.contains(CGPoint(x: 1, y: 1))), .b(rr.contains(CGPoint(x: 6, y: 6)))])
        }
        P.run("uikit.bezier.roundedRect.continuous") {
            // UIBezierPath(roundedRect:cornerRadius:) uses Apple's continuous ("squircle") corners.
            let b = UIBezierPath(roundedRect: CGRect(x: 0, y: 0, width: 100, height: 100), cornerRadius: 20)
            return .a([PV.rect(b.bounds), .b(b.contains(CGPoint(x: 3, y: 3))), .b(b.contains(CGPoint(x: 5, y: 5))),
                       .b(b.contains(CGPoint(x: 6.5, y: 6.5)))])
        }
        P.run("cg.raster.circle") {
            let px = bitmap(16, 16) { ctx in
                ctx.setFillColor(red: 1, green: 0, blue: 0, alpha: 1)
                ctx.fillEllipse(in: CGRect(x: 2, y: 2, width: 12, height: 12))
            }
            var sum = 0
            for i in 0..<(16 * 16) { sum += Int(px[i * 4 + 3]) }
            return .o([("alphaSum", .i(sum)), ("row8", .a((0..<16).map { .i(Int(px[(8 * 16 + $0) * 4 + 3])) }))])
        }
        P.run("cg.raster.gradient") {
            let px = bitmap(16, 1) { ctx in
                let cs = CGColorSpace(name: CGColorSpace.sRGB)!
                let g = CGGradient(colorsSpace: cs, colors: [UIColor.red.cgColor, UIColor.blue.cgColor] as CFArray, locations: [0, 1])!
                ctx.drawLinearGradient(g, start: CGPoint(x: 0, y: 0), end: CGPoint(x: 16, y: 0), options: [])
            }
            return .a((0..<16).map { .i(Int(px[$0 * 4])) })
        }
        P.run("cg.raster.line.hairline") {
            let px = bitmap(8, 8) { ctx in
                ctx.setStrokeColor(red: 0, green: 0, blue: 0, alpha: 1)
                ctx.setLineWidth(1)
                ctx.move(to: CGPoint(x: 0, y: 4))
                ctx.addLine(to: CGPoint(x: 8, y: 4))
                ctx.strokePath()
            }
            return .a((0..<8).map { .i(Int(px[($0 * 8 + 3) * 4 + 3])) })
        }
        P.run("cg.color.convert") {
            let c = CGColor(srgbRed: 1, green: 0, blue: 0, alpha: 1)
            let p3 = c.converted(to: CGColorSpace(name: CGColorSpace.displayP3)!, intent: .defaultIntent, options: nil)
            return .a((p3?.components ?? []).map { PV.rounded(Double($0), 4) })
        }
        P.run("uikit.color.hsb") {
            var h: CGFloat = 0, s: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
            _ = UIColor(red: 0.2, green: 0.4, blue: 0.6, alpha: 1).getHue(&h, saturation: &s, brightness: &b, alpha: &a)
            return .a([h, s, b, a].map { PV.rounded(Double($0), 6) })
        }
        P.run("uikit.graphicsRenderer") {
            let r = UIGraphicsImageRenderer(size: CGSize(width: 10, height: 20))
            let img = r.image { ctx in
                UIColor.green.setFill()
                ctx.fill(CGRect(x: 0, y: 0, width: 10, height: 20))
            }
            let fmt = UIGraphicsImageRendererFormat.default()
            return .a([PV.size(img.size), PV.cg(img.scale), .i(img.cgImage?.width ?? -1), PV.cg(fmt.scale),
                       .i(fmt.preferredRange.rawValue), .b(fmt.opaque)])
        }
    }
}
