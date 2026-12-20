import Foundation
import SwiftUI
import Translation

@MainActor
final class AppModel: ObservableObject {
    @Published var settings: ScanSettings { didSet { saveSettings(); pushSettings() } }
    @Published var showOriginal: Bool { didSet { defaults.set(showOriginal, forKey: "showOriginal"); redraw() } }
    @Published var shape: WindowShape { didSet { defaults.set(shape.rawValue, forKey: "shape"); pip.shape = shape } }

    @Published private(set) var broadcasting = false
    @Published private(set) var lastOriginal = ""
    @Published private(set) var lastTranslation = ""
    @Published private(set) var languagesReady: Bool?
    /// Конфигурация для .translationTask: через неё iOS скачивает языки и выдаёт сессию.
    @Published var translationConfig: TranslationSession.Configuration?

    let pip = PiPController()
    /// Сессия из SwiftUI (нужна на iOS 18–25, где нет перевода без интерфейса).
    var uiSession: TranslationSession?

    private let defaults = UserDefaults.standard
    private let direct = DirectTranslator()
    private var receiver: LocalUDPReceiver?
    private let settingsSender = LocalUDPSender(port: Ports.toExtension, queue: DispatchQueue(label: "settings.send"))
    private var settingsTimer: Timer?
    private var clearWork: DispatchWorkItem?
    private var lastSeq = -1
    private var lastShown: (speaker: String?, text: String, original: String)?
    private var started = false

    private let english = Locale.Language(identifier: "en")
    private let russian = Locale.Language(identifier: "ru")

    init() {
        if let data = defaults.data(forKey: "settings"), let saved = JSON.decode(ScanSettings.self, data) {
            settings = saved
        } else {
            settings = ScanSettings()
        }
        showOriginal = defaults.object(forKey: "showOriginal") as? Bool ?? false
        shape = WindowShape(rawValue: defaults.string(forKey: "shape") ?? "") ?? .strip
    }

    func start() {
        guard !started else { return }
        started = true
        pip.shape = shape
        pip.setup()

        let receiver = LocalUDPReceiver(port: Ports.toApp, queue: .main) { [weak self] data in
            MainActor.assumeIsolated { self?.handle(data) }
        }
        receiver.start()
        self.receiver = receiver

        // Расширение могло запуститься раньше приложения, поэтому шлём настройки регулярно.
        settingsTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.pushSettings() }
        }
        pushSettings()
        Task { await checkLanguages() }
        translationConfig = .init(source: english, target: russian)
    }

    // MARK: - Языки

    func checkLanguages() async {
        let status = await LanguageAvailability().status(from: english, to: russian)
        languagesReady = status == .installed
    }

    func requestDownload() {
        if translationConfig == nil {
            translationConfig = .init(source: english, target: russian)
        } else {
            translationConfig?.invalidate()
        }
    }

    func sessionReady(_ session: TranslationSession) async {
        uiSession = session
        try? await session.prepareTranslation()
        await checkLanguages()
    }

    // MARK: - Сообщения от расширения

    private func handle(_ data: Data) {
        guard let message = JSON.decode(RecognizedMessage.self, data) else { return }
        switch message.kind {
        case .started:
            broadcasting = true
            lastSeq = -1
            pushSettings()
        case .finished:
            broadcasting = false
            lastShown = nil
            pip.show(.idle)
        case .text:
            broadcasting = true
            guard message.seq > lastSeq else { return }
            lastSeq = message.seq
            show(message)
        }
    }

    private func show(_ message: RecognizedMessage) {
        clearWork?.cancel()
        if message.text.isEmpty {
            // Текст пропал (смена сцены). Ждём немного, чтобы окно не мигало.
            let work = DispatchWorkItem { [weak self] in
                guard let self else { return }
                self.lastShown = nil
                self.pip.show(SubtitleContent(text: " ", original: nil))
            }
            clearWork = work
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.2, execute: work)
            return
        }

        lastOriginal = (message.speaker.map { $0 + ": " } ?? "") + message.text
        if let ru = message.textRU {
            display(speaker: message.speakerRU ?? message.speaker, text: ru, original: message.text)
            return
        }
        let seq = message.seq
        Task {
            let ru = await translate(message.text)
            var speaker = message.speaker
            if let name = speaker { speaker = await translate(name) ?? name }
            guard seq == lastSeq else { return }
            display(speaker: speaker, text: ru ?? message.text, original: ru == nil ? "Перевод недоступен: скачай языки в приложении" : message.text)
        }
    }

    private func translate(_ text: String) async -> String? {
        if let result = await direct.translate(text) { return result }
        if let cached = direct.cached(text) { return cached }
        guard let session = uiSession else { return nil }
        do {
            let response = try await session.translate(text)
            direct.store(text, response.targetText)
            return response.targetText
        } catch {
            return nil
        }
    }

    private func display(speaker: String?, text: String, original: String) {
        lastTranslation = text
        lastShown = (speaker, text, original)
        redraw()
    }

    private func redraw() {
        guard let shown = lastShown else { return }
        pip.show(SubtitleContent(speaker: shown.speaker, text: shown.text, original: showOriginal ? shown.original : nil))
    }

    func showSample() {
        lastShown = (
            "Феникс",
            "Защита готова, Ваша честь. Я докажу, что мой клиент невиновен!",
            "The defense is ready, Your Honor. I will prove my client is innocent!"
        )
        redraw()
    }

    // MARK: - Настройки

    private func saveSettings() {
        if let data = JSON.encode(settings) { defaults.set(data, forKey: "settings") }
    }

    private func pushSettings() {
        if let data = JSON.encode(settings) { settingsSender.send(data) }
    }
}
