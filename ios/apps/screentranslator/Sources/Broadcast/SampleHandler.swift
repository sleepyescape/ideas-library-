import ReplayKit
import Vision
import CoreMedia

/// Расширение записи экрана: получает кадры, ищет английский текст и шлёт его приложению.
/// Лимит памяти у таких расширений около 50 МБ, поэтому кадры не копируем,
/// держим максимум один и распознаём только когда картинка изменилась и замерла.
final class SampleHandler: RPBroadcastSampleHandler {
    private let state = DispatchQueue(label: "translator.state")
    private let ocrQueue = DispatchQueue(label: "translator.ocr", qos: .userInitiated)

    private lazy var sender = LocalUDPSender(port: Ports.toApp, queue: state)
    private lazy var settingsReceiver = LocalUDPReceiver(port: Ports.toExtension, queue: state) { [weak self] data in
        guard let self, let settings = JSON.decode(ScanSettings.self, data) else { return }
        if settings != self.settings {
            self.settings = settings
            self.lastSignature = []
            self.lastKey = nil
        }
    }
    private let translator = DirectTranslator()

    // Всё ниже меняется только на очереди `state`.
    private var settings = ScanSettings()
    private var lastSignature: [UInt8] = []
    private var latest: (buffer: CVPixelBuffer, orientation: CGImagePropertyOrientation)?
    private var changedSinceOCR = false
    private var busy = false
    private var lastOCRTime: CFAbsoluteTime = 0
    private var pending: DispatchWorkItem?
    private var lastKey: String?
    private var seq = 0

    /// Сколько картинка должна простоять без изменений, чтобы её читать.
    private let settleDelay: TimeInterval = 0.3
    /// Если картинка всё время шевелится, читаем не чаще, чем раз в столько секунд.
    private let maxInterval: TimeInterval = 1.2
    /// Порог изменения яркости (0…255), ниже которого кадр считаем тем же.
    private let changeThreshold = 1.5

    override func broadcastStarted(withSetupInfo setupInfo: [String: NSObject]?) {
        settingsReceiver.start()
        send(RecognizedMessage(kind: .started))
    }

    override func broadcastFinished() {
        send(RecognizedMessage(kind: .finished))
        settingsReceiver.stop()
    }

    override func processSampleBuffer(_ sampleBuffer: CMSampleBuffer, with sampleBufferType: RPSampleBufferType) {
        guard sampleBufferType == .video, let buffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
        let orientation = Self.orientation(of: sampleBuffer)
        state.async { [self] in
            let signature = FrameSignature.make(buffer, orientation: orientation, region: settings.region.topLeftRect)
            guard FrameSignature.difference(signature, lastSignature) > changeThreshold else { return }
            lastSignature = signature
            latest = (buffer, orientation)
            changedSinceOCR = true

            pending?.cancel()
            let item = DispatchWorkItem { [weak self] in self?.runOCR() }
            pending = item
            state.asyncAfter(deadline: .now() + settleDelay, execute: item)

            if CFAbsoluteTimeGetCurrent() - lastOCRTime > maxInterval { runOCR() }
        }
    }

    // MARK: - Распознавание

    private func runOCR() {
        guard !busy, changedSinceOCR, let frame = latest else { return }
        busy = true
        changedSinceOCR = false
        latest = nil
        lastOCRTime = CFAbsoluteTimeGetCurrent()
        let settings = self.settings

        ocrQueue.async { [weak self] in
            let lines = autoreleasepool { Self.recognize(frame.buffer, frame.orientation, settings) }
            let result = TextAssembler.assemble(lines, ignored: settings.ignored)
            guard let self else { return }
            self.state.async {
                self.busy = false
                self.publish(result)
                if self.changedSinceOCR {
                    self.state.asyncAfter(deadline: .now() + 0.1) { self.runOCR() }
                }
            }
        }
    }

    private static func recognize(_ buffer: CVPixelBuffer, _ orientation: CGImagePropertyOrientation, _ settings: ScanSettings) -> [OCRLine] {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = settings.fast ? .fast : .accurate
        request.recognitionLanguages = ["en-US"]
        request.usesLanguageCorrection = true
        request.regionOfInterest = settings.region.visionRect
        let handler = VNImageRequestHandler(cvPixelBuffer: buffer, orientation: orientation, options: [:])
        do { try handler.perform([request]) } catch { return [] }
        return (request.results ?? []).compactMap { observation in
            guard let candidate = observation.topCandidates(1).first, candidate.confidence >= 0.3 else { return nil }
            return OCRLine(text: candidate.string, box: observation.boundingBox)
        }
    }

    // MARK: - Отправка

    private func publish(_ result: TextAssembler.Result?) {
        guard let result else {
            if lastKey != "" {
                lastKey = ""
                seq += 1
                send(RecognizedMessage(kind: .text, seq: seq, text: ""))
            }
            return
        }
        let key = result.key
        guard key != lastKey else { return }
        lastKey = key
        seq += 1
        let message = RecognizedMessage(kind: .text, seq: seq, speaker: result.speaker, text: result.text)
        let translator = self.translator

        Task { [weak self] in
            var message = message
            if let ru = await translator.translate(message.text) {
                message.textRU = ru
                if let speaker = message.speaker {
                    message.speakerRU = await translator.translate(speaker) ?? speaker
                }
            }
            self?.state.async { self?.send(message) }
        }
    }

    private func send(_ message: RecognizedMessage) {
        guard let data = JSON.encode(message) else { return }
        sender.send(data)
    }

    private static func orientation(of sampleBuffer: CMSampleBuffer) -> CGImagePropertyOrientation {
        if let number = CMGetAttachment(sampleBuffer, key: RPVideoSampleOrientationKey as CFString, attachmentModeOut: nil) as? NSNumber,
           let orientation = CGImagePropertyOrientation(rawValue: number.uint32Value) {
            return orientation
        }
        return .up
    }
}
