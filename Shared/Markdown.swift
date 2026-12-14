import Foundation

enum Markdown {
    static let task = try! NSRegularExpression(pattern: Rules.task)
    static let row = try! NSRegularExpression(pattern: Rules.row)
    static let link = try! NSRegularExpression(pattern: Rules.link)
    static let amount = try! NSRegularExpression(pattern: Rules.amount)

    static func groups(_ pattern: NSRegularExpression, _ line: String) -> [String]? {
        let text = line as NSString
        guard let match = pattern.firstMatch(in: line, range: NSRange(location: 0, length: text.length))
        else { return nil }
        return (0..<match.numberOfRanges).map {
            let range = match.range(at: $0)
            return range.location == NSNotFound ? "" : text.substring(with: range)
        }
    }

    static func lines(_ text: String) -> [String] { text.components(separatedBy: "\n") }

    static func isCheckedTask(_ line: String) -> Bool {
        guard let parts = groups(task, line) else { return false }
        return parts[2] == "x" || parts[2] == "X"
    }

    static func clearChecked(_ text: String) -> String {
        lines(text).filter { !isCheckedTask($0) }.joined(separator: "\n")
    }

    static func toggle(_ line: String) -> String {
        guard let parts = groups(task, line) else { return line }
        return (line as NSString).replacingCharacters(
            in: NSRange(location: parts[1].utf16.count + 3, length: 1),
            with: parts[2] == " " ? "x" : " ")
    }

    enum Style { case bullet, checklist, indent, outdent }

    static func format(_ line: String, _ style: Style) -> String {
        if style == .indent { return "  " + line }
        if style == .outdent { return String(line.dropFirst(line.prefix(2).prefix(while: { $0 == " " }).count)) }
        let space = String(line.prefix { $0 == " " || $0 == "\t" })
        var prefix = style == .checklist ? "- [ ] " : "- "
        if let parts = groups(row, line) {
            if (style == .checklist) == (groups(task, line) != nil) { prefix = "" }
            return space + prefix + parts[3]
        }
        return space + prefix + line.dropFirst(space.count)
    }

    static func scale(_ text: String, by factor: Double) -> String {
        guard factor.isFinite, factor > 0 else { return text }
        return lines(text).map { line -> String in
            guard let g = groups(amount, line) else { return line }
            func number(_ index: Int) -> Double { Double(g[index]) ?? 0 }
            let value: Double
            if !g[2].isEmpty { value = number(2) + number(3) / number(4) }
            else if !g[5].isEmpty { value = number(5) / number(6) }
            else if let glyph = g[8].first, let index = Rules.glyphs.firstIndex(of: glyph) {
                value = number(7) + Rules.fractions[index]
            } else { value = number(9) }
            let product = value * factor
            guard product.isFinite, let decimal = Decimal(string: String(product)) else { return line }
            var input = decimal, rounded = Decimal()
            NSDecimalRound(&rounded, &input, 3, .plain)
            return g[1] + NSDecimalNumber(decimal: rounded).stringValue + line.dropFirst(g[0].count)
        }.joined(separator: "\n")
    }
}
