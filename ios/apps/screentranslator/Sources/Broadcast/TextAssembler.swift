import Foundation
import CoreGraphics

/// Одна строка, найденная Vision.
struct OCRLine {
    var text: String
    /// Нормированная рамка Vision (начало в левом нижнем углу).
    var box: CGRect
}

/// Собирает строки в реплику: имя говорящего + текст.
enum TextAssembler {
    struct Result: Equatable {
        var speaker: String?
        var text: String

        /// Ключ для сравнения: только буквы и цифры, без регистра.
        var key: String {
            let all = (speaker ?? "") + "|" + text
            return String(all.lowercased().unicodeScalars.filter {
                CharacterSet.alphanumerics.contains($0) || $0 == "|"
            }.map(Character.init))
        }
    }

    static func assemble(_ lines: [OCRLine], ignored: [String]) -> Result? {
        let ignoredSet = Set(ignored.map { $0.lowercased() })

        let clean = lines.compactMap { line -> OCRLine? in
            let text = line.text.trimmingCharacters(in: .whitespacesAndNewlines)
            guard isEnglish(text), !ignoredSet.contains(text.lowercased()) else { return nil }
            return OCRLine(text: text, box: line.box)
        }
        guard !clean.isEmpty else { return nil }

        // Сверху вниз (у Vision y растёт вверх), строки на одной высоте склеиваем слева направо.
        let sorted = clean.sorted { $0.box.midY > $1.box.midY }
        var rows: [[OCRLine]] = []
        for line in sorted {
            if let last = rows.last?.first,
               abs(last.box.midY - line.box.midY) < min(last.box.height, line.box.height) * 0.5 {
                rows[rows.count - 1].append(line)
            } else {
                rows.append([line])
            }
        }
        let rowTexts = rows.map { row in
            row.sorted { $0.box.minX < $1.box.minX }.map(\.text).joined(separator: " ")
        }

        var speaker: String?
        var body = rowTexts
        if rowTexts.count >= 2, looksLikeName(rowTexts[0]) {
            speaker = rowTexts[0]
            body.removeFirst()
        }

        var text = body.joined(separator: " ")
        text = text.replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression)
        text = text.replacingOccurrences(of: "(\\w)- (\\w)", with: "$1$2", options: .regularExpression)
        text = text.trimmingCharacters(in: .whitespaces)
        guard text.count >= 2 else { return nil }
        return Result(speaker: speaker, text: text)
    }

    /// Строка похожа на английский текст, а не на мусор или наш же русский перевод в окне.
    static func isEnglish(_ text: String) -> Bool {
        var latin = 0, other = 0
        for scalar in text.unicodeScalars where CharacterSet.letters.contains(scalar) {
            if scalar.isASCII { latin += 1 } else { other += 1 }
        }
        guard latin >= 2 else { return false }
        return Double(latin) / Double(latin + other) >= 0.8
    }

    /// Имя на табличке над диалогом: короткое, с заглавной буквы, без знаков препинания.
    static func looksLikeName(_ text: String) -> Bool {
        let words = text.split(separator: " ")
        guard (1...3).contains(words.count), text.count <= 24 else { return false }
        guard let first = text.first, first.isUppercase else { return false }
        return text.rangeOfCharacter(from: CharacterSet(charactersIn: ".,!?…:;\"“”")) == nil
    }
}
