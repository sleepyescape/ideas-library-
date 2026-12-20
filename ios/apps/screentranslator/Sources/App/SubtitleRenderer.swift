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
    /// Низкая полоса: встаёт над плашкой диалога и не закрывает лица.
    case line, strip, wide, tall
    var id: String { rawValue }
    var title: String {
        switch self {
        case .line: return "Строка сверху"
        case .strip: return "Полоса над диалогом"
        case .wide: return "Широкое"
        case .tall: return "Повыше"
        }
    }
    var size: CGSize {
        switch self {
        case .line: return CGSize(width: 2000, height: 220)
        case .strip: return CGSize(width: 1680, height: 260)
        case .wide: return CGSize(width: 1280, height: 400)
        case .tall: return CGSize(width: 1200, height: 560)
        }
    }
}

/// Рисует субтитр в кадр видео (CMSampleBuffer), который показывает окно «картинка в картинке».
enum SubtitleRenderer {
    static let boxTop = UIColor(red: 0.08, green: 0.12, blue: 0.28, alpha: 1)
    static let boxBottom = UIColor(red: 0.02, green: 0.04, blue: 0.12, alpha: 1)
    static let tabColor = UIColor(red: 0.16, green: 0.34, blue: 0.68, alpha: 1)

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
        UIColor.black.setFill()
        UIRectFill(bounds)

        // Плашка в духе диалогового окна игры: тёмно-синий градиент, светлая рамка, табличка с именем.
        let s = bounds.height / 400
        let box = bounds.insetBy(dx: 6 * s, dy: 6 * s)
        let path = UIBezierPath(roundedRect: box, cornerRadius: 18 * s)
        if let context = UIGraphicsGetCurrentContext(),
           let gradient = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB),
                                     colors: [boxTop.cgColor, boxBottom.cgColor] as CFArray,
                                     locations: [0, 1]) {
            context.saveGState()
            path.addClip()
            context.drawLinearGradient(gradient, start: CGPoint(x: 0, y: box.minY),
                                       end: CGPoint(x: 0, y: box.maxY), options: [])
            context.restoreGState()
        }
        UIColor(white: 0.93, alpha: 0.95).setStroke()
        path.lineWidth = 4 * s
        path.stroke()

        if bounds.width / bounds.height > 6 {
            drawLine(content, box: box, scale: bounds.height / 220)
            return
        }

        var area = box.insetBy(dx: 34 * s, dy: 24 * s)

        if let speaker = content.speaker, !speaker.isEmpty {
            let font = UIFont.systemFont(ofSize: 34 * s, weight: .bold)
            let name = NSAttributedString(string: speaker, attributes: [.font: font, .foregroundColor: UIColor.white])
            let nameSize = name.size()
            let tab = CGRect(x: box.minX + 22 * s, y: box.minY + 16 * s,
                             width: nameSize.width + 36 * s, height: nameSize.height + 10 * s)
            let tabPath = UIBezierPath(roundedRect: tab, cornerRadius: 10 * s)
            tabColor.setFill()
            tabPath.fill()
            UIColor(white: 0.93, alpha: 0.95).setStroke()
            tabPath.lineWidth = 2.5 * s
            tabPath.stroke()
            name.draw(at: CGPoint(x: tab.midX - nameSize.width / 2, y: tab.midY - nameSize.height / 2))
            let used = tab.maxY + 10 * s - area.minY
            area.origin.y += used
            area.size.height -= used
        }

        var originalArea: CGRect?
        if let original = content.original, !original.isEmpty {
            let h = area.height * 0.28
            originalArea = CGRect(x: area.minX, y: area.maxY - h, width: area.width, height: h)
            area.size.height -= h + 6 * s
        }

        let mainColor = content.isHint ? UIColor(white: 1, alpha: 0.55) : .white
        let main = fitted(content.text, in: area.size, maxSize: 72 * s, minSize: 14 * s,
                          weight: .semibold, color: mainColor)
        // Как в игре: текст прижат к верхнему левому углу.
        main.draw(with: area, options: [.usesLineFragmentOrigin, .usesFontLeading, .truncatesLastVisibleLine], context: nil)

        if let originalArea, let original = content.original {
            let text = fitted(original, in: originalArea.size, maxSize: 24 * s, minSize: 11 * s,
                              weight: .regular, color: UIColor(white: 1, alpha: 0.5))
            text.draw(with: originalArea, options: [.usesLineFragmentOrigin, .usesFontLeading, .truncatesLastVisibleLine], context: nil)
        }
    }

    /// Тонкая полоса: имя слева, перевод в одну-две строки справа.
    private static func drawLine(_ content: SubtitleContent, box: CGRect, scale k: CGFloat) {
        var area = box.insetBy(dx: 22 * k, dy: 14 * k)

        if let speaker = content.speaker, !speaker.isEmpty {
            let font = UIFont.systemFont(ofSize: 40 * k, weight: .bold)
            let name = NSAttributedString(string: speaker, attributes: [.font: font, .foregroundColor: UIColor.white])
            let nameSize = name.size()
            let width = min(nameSize.width + 36 * k, area.width * 0.3)
            let tab = CGRect(x: area.minX, y: box.midY - (nameSize.height + 14 * k) / 2,
                             width: width, height: nameSize.height + 14 * k)
            let tabPath = UIBezierPath(roundedRect: tab, cornerRadius: 12 * k)
            tabColor.setFill()
            tabPath.fill()
            UIColor(white: 0.93, alpha: 0.95).setStroke()
            tabPath.lineWidth = 3 * k
            tabPath.stroke()
            name.draw(with: tab.insetBy(dx: 18 * k, dy: 7 * k),
                      options: [.usesLineFragmentOrigin, .truncatesLastVisibleLine], context: nil)
            let used = tab.width + 24 * k
            area.origin.x += used
            area.size.width -= used
        }

        let color = content.isHint ? UIColor(white: 1, alpha: 0.55) : .white
        let main = fitted(content.text, in: area.size, maxSize: 64 * k, minSize: 18 * k,
                          weight: .semibold, color: color)
        let height = main.boundingRect(with: CGSize(width: area.width, height: .greatestFiniteMagnitude),
                                       options: [.usesLineFragmentOrigin, .usesFontLeading], context: nil).height
        let rect = CGRect(x: area.minX, y: area.minY + max(0, (area.height - height) / 2),
                          width: area.width, height: min(area.height, height + 2))
        main.draw(with: rect, options: [.usesLineFragmentOrigin, .usesFontLeading, .truncatesLastVisibleLine], context: nil)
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
