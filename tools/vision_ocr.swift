// Reads image paths from stdin, prints "path<TAB>text" using macOS Vision.
// Usage: swiftc -O tools/vision_ocr.swift -o build/vision_ocr
import Foundation
import Vision

let language = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "ja-JP"
while let path = readLine() {
    let handler = VNImageRequestHandler(url: URL(fileURLWithPath: path))
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = [language]
    request.usesLanguageCorrection = false
    try? handler.perform([request])
    let text = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined()
    print("\(path)\t\(text)")
}
