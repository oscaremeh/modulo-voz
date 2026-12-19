#!/usr/bin/env swift
// Generate Módulo Piloto's macOS AppIcon.icns: the artwork PNG (transparent)
// on a dark macOS-style rounded square.
// Usage: swift app/scripts/make_icon.swift ARTWORK.png [output.icns]
import AppKit
import CoreGraphics
import Foundation

let args = CommandLine.arguments
guard args.count > 1, let art = NSImage(contentsOfFile: args[1]),
      let artCG = art.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
    FileHandle.standardError.write("usage: make_icon.swift ARTWORK.png [output.icns]\n".data(using: .utf8)!)
    exit(2)
}
let outPath = args.count > 2 ? args[2] : "app/Resources/AppIcon.icns"
let srgb = CGColorSpace(name: CGColorSpace.sRGB)!

func color(_ hex: UInt32) -> CGColor {
    CGColor(colorSpace: srgb, components: [CGFloat((hex >> 16) & 0xFF) / 255, CGFloat((hex >> 8) & 0xFF) / 255,
                                           CGFloat(hex & 0xFF) / 255, 1])!
}

func drawIcon(size px: Int) -> Data {
    let s = CGFloat(px)
    let ctx = CGContext(data: nil, width: px, height: px, bitsPerComponent: 8, bytesPerRow: 0, space: srgb,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    ctx.interpolationQuality = .high
    // macOS icon grid: an 824/1024 rounded square, centred, radius ~185/1024.
    let inset = s * 100 / 1024
    let tile = CGRect(x: inset, y: inset, width: s - 2 * inset, height: s - 2 * inset)
    let path = CGPath(roundedRect: tile, cornerWidth: s * 185 / 1024, cornerHeight: s * 185 / 1024, transform: nil)
    // Soft shadow under the tile (skipped where it would only blur).
    if px >= 64 {
        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -s * 0.01), blur: s * 0.025, color: color(0x000000).copy(alpha: 0.35))
        ctx.addPath(path)
        ctx.setFillColor(color(0x15171C))
        ctx.fillPath()
        ctx.restoreGState()
    }
    ctx.saveGState()
    ctx.addPath(path)
    ctx.clip()
    let gradient = CGGradient(colorsSpace: srgb, colors: [color(0x2A2D35), color(0x101216)] as CFArray, locations: [0, 1])!
    ctx.drawLinearGradient(gradient, start: CGPoint(x: 0, y: tile.maxY), end: CGPoint(x: 0, y: tile.minY), options: [])
    // The artwork, larger at small sizes so the cursor still reads at 16 and 32 px.
    let fill: CGFloat = px <= 32 ? 1.0 : px <= 64 ? 0.94 : 0.86
    let side = tile.width * fill
    let art = CGRect(x: tile.midX - side / 2, y: tile.midY - side / 2, width: side, height: side)
    ctx.draw(artCG, in: art)
    ctx.restoreGState()
    // Hairline edge.
    ctx.addPath(path)
    ctx.setStrokeColor(CGColor(colorSpace: srgb, components: [1, 1, 1, 0.08])!)
    ctx.setLineWidth(max(1, s / 512))
    ctx.strokePath()
    let rep = NSBitmapImageRep(cgImage: ctx.makeImage()!)
    return rep.representation(using: .png, properties: [:])!
}

let fm = FileManager.default
let iconset = fm.temporaryDirectory.appendingPathComponent("AppIcon-\(UUID().uuidString).iconset")
try! fm.createDirectory(at: iconset, withIntermediateDirectories: true)
for base in [16, 32, 128, 256, 512] {
    try! drawIcon(size: base).write(to: iconset.appendingPathComponent("icon_\(base)x\(base).png"))
    try! drawIcon(size: base * 2).write(to: iconset.appendingPathComponent("icon_\(base)x\(base)@2x.png"))
}
let p = Process()
p.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
p.arguments = ["-c", "icns", iconset.path, "-o", outPath]
try! p.run()
p.waitUntilExit()
try? fm.removeItem(at: iconset)
guard p.terminationStatus == 0 else { exit(1) }
print("wrote \(outPath)")
