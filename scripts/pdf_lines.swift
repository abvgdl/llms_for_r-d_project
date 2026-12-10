import Foundation
import PDFKit

struct Line: Encodable {
    let text: String
    let x: Double
    let right: Double
    let y: Double
}
struct Page: Encodable {
    let width: Double
    let height: Double
    let lines: [Line]
}

guard CommandLine.arguments.count == 2,
      let document = PDFDocument(url: URL(fileURLWithPath: CommandLine.arguments[1])),
      document.pageCount > 0 else {
    FileHandle.standardError.write(Data("Could not open local PDF\n".utf8))
    exit(1)
}
let pages = (0..<document.pageCount).map { index -> Page in
    let page = document.page(at: index)!
    let bounds = page.bounds(for: .cropBox)
    let selections = page.selection(for: bounds)?.selectionsByLine() ?? []
    let lines = selections.compactMap { selection -> Line? in
        guard let text = selection.string, !text.isEmpty else { return nil }
        let rect = selection.bounds(for: page)
        return Line(text: text, x: rect.minX - bounds.minX,
                    right: rect.maxX - bounds.minX, y: bounds.maxY - rect.midY)
    }
    return Page(width: bounds.width, height: bounds.height, lines: lines)
}
try FileHandle.standardOutput.write(contentsOf: JSONEncoder().encode(pages))
