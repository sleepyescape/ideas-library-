import Foundation
import CoreGraphics

/// Приложение и расширение записи экрана общаются UDP-пакетами через 127.0.0.1.
/// Так не нужна App Group, и подпись на телефоне (SideStore, Feather, TrollStore) ничего не ломает.
enum Ports {
    /// Расширение → приложение: распознанный текст.
    static let toApp: UInt16 = 47821
    /// Приложение → расширение: настройки распознавания.
    static let toExtension: UInt16 = 47822
}

/// Сообщение от расширения.
struct RecognizedMessage: Codable {
    enum Kind: String, Codable { case started, finished, text }

    var kind: Kind
    var seq: Int = 0
    var speaker: String?
    /// Английский текст. Пустая строка — текст с экрана пропал.
    var text: String = ""
    /// Готовый перевод, если расширение смогло перевести само (iOS 26+).
    var speakerRU: String?
    var textRU: String?
}

/// Настройки распознавания, которые приложение шлёт расширению.
struct ScanSettings: Codable, Equatable {
    enum Region: String, Codable, CaseIterable, Identifiable {
        case bottom, full
        var id: String { rawValue }

        var title: String {
            switch self {
            case .bottom: return "Нижняя половина"
            case .full: return "Весь экран"
            }
        }

        /// Область в координатах Vision: нормированная, начало в левом нижнем углу.
        var visionRect: CGRect {
            switch self {
            case .bottom: return CGRect(x: 0, y: 0, width: 1, height: 0.5)
            case .full: return CGRect(x: 0, y: 0, width: 1, height: 1)
            }
        }

        /// Та же область, но начало в левом верхнем углу (для сравнения кадров).
        var topLeftRect: CGRect {
            switch self {
            case .bottom: return CGRect(x: 0, y: 0.5, width: 1, height: 0.5)
            case .full: return CGRect(x: 0, y: 0, width: 1, height: 1)
            }
        }
    }

    var region: Region = .bottom
    var fast: Bool = false
    var ignored: [String] = ScanSettings.defaultIgnored

    /// Надписи на кнопках игры, которые не надо переводить как реплику.
    static let defaultIgnored = [
        "Press", "Present", "Court Record", "Options", "Menu", "Back", "Skip", "Auto",
        "Log", "Save", "Settings", "Profiles", "Evidence", "Talk", "Move", "Examine",
        "OK", "Next", "Return"
    ]
}

enum JSON {
    static func encode<T: Encodable>(_ value: T) -> Data? { try? JSONEncoder().encode(value) }
    static func decode<T: Decodable>(_ type: T.Type, _ data: Data) -> T? { try? JSONDecoder().decode(type, from: data) }
}
