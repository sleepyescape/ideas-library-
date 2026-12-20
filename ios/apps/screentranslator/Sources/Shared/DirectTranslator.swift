import Foundation
import Translation

/// Перевод английский → русский на самом iPhone (Apple Translation, без интернета).
/// Работает без интерфейса начиная с iOS 26, когда языки уже скачаны.
/// На более старых iOS возвращает nil, и приложение переводит через сессию из SwiftUI.
final class DirectTranslator: @unchecked Sendable {
    private let lock = NSLock()
    private var cache: [String: String] = [:]
    private var session: AnyObject?

    func cached(_ text: String) -> String? {
        lock.lock(); defer { lock.unlock() }
        return cache[text]
    }

    func store(_ text: String, _ translation: String) {
        lock.lock(); defer { lock.unlock() }
        if cache.count > 2000 { cache.removeAll() }
        cache[text] = translation
    }

    func translate(_ text: String) async -> String? {
        if let hit = cached(text) { return hit }
        guard #available(iOS 26.0, *) else { return nil }
        guard let session = makeSession() as? TranslationSession else { return nil }
        do {
            let response = try await session.translate(text)
            store(text, response.targetText)
            return response.targetText
        } catch {
            resetSession()
            return nil
        }
    }

    private func resetSession() {
        lock.lock(); defer { lock.unlock() }
        session = nil
    }

    @available(iOS 26.0, *)
    private func makeSession() -> AnyObject {
        lock.lock(); defer { lock.unlock() }
        if let session { return session }
        let created = TranslationSession(
            installedSource: Locale.Language(identifier: "en"),
            target: Locale.Language(identifier: "ru")
        )
        session = created
        return created
    }
}
