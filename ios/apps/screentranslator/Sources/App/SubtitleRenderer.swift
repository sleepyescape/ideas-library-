import UIKit
import CoreMedia
import CoreVideo

/// Что показать в окне перевода.
struct SubtitleContent: Equatable {
    var speaker: String?
    var text: String
    var original: String?
    var isHint = false

    static let idle = SubtitleContent(
        text: "Жду текст на экране…",
        original: "Включи запись экрана и открой игру",
        isHint: true
    )
}

/// Форма окна «картинка в картинке». Окно повторяет пропорции картинки.
enum WindowShape: String, CaseIterable, Identifiable {
    case wide, tall
    var id: String { rawValue }
    var title: String { self == .wide ? "Широкое" : "Повыше" }
    var size: CGSize { self == .wide ? CGSize(width: 1280, height: 400) : CGSize(width: 1200, height: 560) }
}

/// Рисует субтитр в кадр видео (CMSampleBuffer), который показывает окно «картинка в картинке».
enum SubtitleRenderer {
    static let background = UIColor(red: 0.055, green: 0.06, blue: 0.08, alpha: 1)
    static let accent = UIColor(red: 1.0, green: 0.74, blue: 0.33, alpha: 1)

    static func sampleBuffer(for content: SubtitleContent, size: CGSize) -> CMSampleBuffer? {
        let width = Int(size.width), height = Int(size.height)
        let attributes: [String: Any] = [
            kCVPixelBufferIOSurfacePropertiesKey as String: [String: Any](),
            kCVPixelBufferCGImageCompatibilityKey as String: true,
            kCVPixelBufferCGBitmapContextCompatibilityKey as String: true
        ]
        var pixelBuffer: CVPixelBuffer?
        guard CVPixelBufferCreate(nil, width, height, kCVPixelFormatType_32BGRA, attributes as CFDictionary, &pixelBuffer) == kCVReturnSuccess,
              let buffer = pixelBuffer else { return nil }

        CVPixelBufferLockBaseAddress(buffer, [])
        if let context = CGContext(
            data: CVPixelBufferGetBaseAddress(buffer),
            width: width, height: height, bitsPerComponent: 8,
            bytesPerRow: CVPixelBufferGetBytesPerRow(buffer),
            space: CGColorSpace(name: CGColorSpace.sRGB)!,
            bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
        ) {
            context.translateBy(x: 0, y: CGFloat(height))
            context.scaleBy(x: 1, y: -1)
            UIGraphicsPushContext(context)
            draw(content, in: CGRect(origin: .zero, size: size))
            UIGraphicsPopContext()
        }
        CVPixelBufferUnlockBaseAddress(buffer, [])

        var format: CMVideoFormatDescription?
        CMVideoFormatDescriptionCreateForImageBuffer(allocator: nil, imageBuffer: buffer, formatDescriptionOut: &format)
        guard let format else { return nil }
        var timing = CMSampleTimingInfo(
            duration: .invalid,
            presentationTimeStamp: CMClockGetTime(CMClockGetHostTimeClock()),
            decodeTimeStamp: .invalid
        )
        var sample: CMSampleBuffer?
        CMSampleBufferCreateReadyWithImageBuffer(
            allocator: nil, imageBuffer: buffer, formatDescription: format,
            sampleTiming: &timing, sampleBufferOut: &sample
        )
        guard let sample else { return nil }
        if let attachments = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: true),
           CFArrayGetCount(attachments) > 0 {
            let dict = unsafeBitCast(CFArrayGetValueAtIndex(attachments, 0), to: CFMutableDictionary.self)
            CFDictionarySetValue(
                dict,
                Unmanaged.passUnretained(kCMSampleAttachmentKey_DisplayImmediately).toOpaque(),
                Unmanaged.passUnretained(kCFBooleanTrue).toOpaque()
            )
        }
        return sample
    }

    static func draw(_ content: SubtitleContent, in bounds: CGRect) {
        background.setFill()
        UIRectFill(bounds)

        let scale = bounds.height / 400
        let padX = 44 * scale, padY = 30 * scale
        var area = bounds.insetBy(dx: padX, dy: padY)

        if let speaker = content.speaker, !speaker.isEmpty {
            let font = UIFont.systemFont(ofSize: 30 * scale, weight: .bold)
            let name = NSAttributedString(string: speaker, attributes: [.font: font, .foregroundColor: accent])
            name.draw(at: CGPoint(x: area.minX, y: area.minY))
            let used = font.lineHeight + 8 * scale
            area.origin.y += used
            area.size.height -= used
        }

        var originalArea: CGRect?
        if let original = content.original, !original.isEmpty {
            let share: CGFloat = 0.28
            let h = area.height * share
            originalArea = CGRect(x: area.minX, y: area.maxY - h, width: area.width, height: h)
            area.size.height -= h + 8 * scale
        }

        let mainColor = content.isHint ? UIColor(white: 1, alpha: 0.55) : .white
        let main = fitted(content.text, in: area.size, maxSize: 64 * scale, minSize: 16 * scale,
                          weight: .semibold, color: mainColor)
        let mainHeight = main.boundingRect(with: CGSize(width: area.width, height: .greatestFiniteMagnitude),
                                           options: [.usesLineFragmentOrigin, .usesFontLeading], context: nil).height
        let mainRect = CGRect(x: area.minX, y: area.minY + max(0, (area.height - mainHeight) / 2),
                              width: area.width, height: min(area.height, mainHeight + 2))
        main.draw(with: mainRect, options: [.usesLineFragmentOrigin, .usesFontLeading, .truncatesLastVisibleLine], context: nil)

        if let originalArea, let original = content.original {
            let line = UIBezierPath(rect: CGRect(x: originalArea.minX, y: originalArea.minY - 6 * scale,
                                                 width: 60 * scale, height: 2 * scale))
            UIColor(white: 1, alpha: 0.18).setFill()
            line.fill()
            let text = fitted(original, in: originalArea.size, maxSize: 26 * scale, minSize: 12 * scale,
                              weight: .regular, color: UIColor(white: 1, alpha: 0.5))
            text.draw(with: originalArea, options: [.usesLineFragmentOrigin, .usesFontLeading, .truncatesLastVisibleLine], context: nil)
        }
    }

    /// Подбирает самый крупный шрифт, при котором текст влезает в область.
    private static func fitted(_ text: String, in size: CGSize, maxSize: CGFloat, minSize: CGFloat,
                               weight: UIFont.Weight, color: UIColor) -> NSAttributedString {
        let paragraph = NSMutableParagraphStyle()
        paragraph.lineBreakMode = .byWordWrapping
        paragraph.lineHeightMultiple = 1.05
        var fontSize = maxSize
        while true {
            let string = NSAttributedString(string: text, attributes: [
                .font: UIFont.systemFont(ofSize: fontSize, weight: weight),
                .foregroundColor: color,
                .paragraphStyle: paragraph
            ])
            let height = string.boundingRect(with: CGSize(width: size.width, height: .greatestFiniteMagnitude),
                                             options: [.usesLineFragmentOrigin, .usesFontLeading], context: nil).height
            if height <= size.height || fontSize <= minSize { return string }
            fontSize = max(minSize, fontSize - 2)
        }
    }
}
