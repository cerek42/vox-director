// cutout.swift: free, local background removal with Apple Vision (macOS 14 or later).
//
//   cutout <in-image> <out-dir> [--merged]
//
// Writes one RGBA PNG per foreground instance Vision finds (full image size, soft mask),
// named inst_0.png, inst_1.png, ... and prints a JSON list of the files. With --merged it
// writes a single all.png holding every instance (a plain background removal).
// Exit 3 when Vision finds no foreground. Built and cached by scripts/cutout.py.
import Foundation
import Vision
import CoreImage

func fail(_ msg: String, _ code: Int32) -> Never {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
    exit(code)
}

let args = CommandLine.arguments
if args.count < 3 { fail("usage: cutout <in-image> <out-dir> [--merged]", 2) }
let inURL = URL(fileURLWithPath: args[1])
let outDir = URL(fileURLWithPath: args[2], isDirectory: true)
let merged = args.contains("--merged")
guard let image = CIImage(contentsOf: inURL) else { fail("cannot read \(args[1])", 1) }
try? FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)

let request = VNGenerateForegroundInstanceMaskRequest()
let handler = VNImageRequestHandler(ciImage: image)
do { try handler.perform([request]) } catch { fail("vision: \(error)", 1) }
guard let result = request.results?.first, !result.allInstances.isEmpty else {
    fail("no foreground found", 3)
}

let ctx = CIContext()
let srgb = CGColorSpace(name: CGColorSpace.sRGB)!
var written: [String] = []

func write(_ instances: IndexSet, _ name: String) throws {
    let buf = try result.generateMaskedImage(ofInstances: instances, from: handler,
                                             croppedToInstancesExtent: false)
    let url = outDir.appendingPathComponent(name)
    try ctx.writePNGRepresentation(of: CIImage(cvPixelBuffer: buf), to: url,
                                   format: .RGBA8, colorSpace: srgb)
    written.append(url.path)
}

do {
    if merged {
        try write(result.allInstances, "all.png")
    } else {
        for (n, idx) in result.allInstances.enumerated() {
            try write(IndexSet(integer: idx), "inst_\(n).png")
        }
    }
} catch { fail("mask: \(error)", 1) }

let json = try! JSONSerialization.data(withJSONObject: written, options: [])
print(String(data: json, encoding: .utf8)!)
