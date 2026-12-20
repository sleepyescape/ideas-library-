import Foundation
import CoreVideo
import ImageIO

/// Грубый «отпечаток» области кадра: яркость в сетке точек.
/// Нужен, чтобы запускать распознавание только когда картинка поменялась и успокоилась
/// (текст в игре печатается по букве, читать его надо после того, как он допечатался).
enum FrameSignature {
    static let columns = 32
    static let rows = 12

    static func make(_ buffer: CVPixelBuffer, orientation: CGImagePropertyOrientation, region: CGRect) -> [UInt8] {
        CVPixelBufferLockBaseAddress(buffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }

        let format = CVPixelBufferGetPixelFormatType(buffer)
        let planar = CVPixelBufferIsPlanar(buffer)
        let base: UnsafeMutableRawPointer?
        let bytesPerRow: Int
        let width: Int
        let height: Int
        let step: Int
        let offset: Int
        if planar {
            base = CVPixelBufferGetBaseAddressOfPlane(buffer, 0)
            bytesPerRow = CVPixelBufferGetBytesPerRowOfPlane(buffer, 0)
            width = CVPixelBufferGetWidthOfPlane(buffer, 0)
            height = CVPixelBufferGetHeightOfPlane(buffer, 0)
            step = 1
            offset = 0
        } else {
            base = CVPixelBufferGetBaseAddress(buffer)
            bytesPerRow = CVPixelBufferGetBytesPerRow(buffer)
            width = CVPixelBufferGetWidth(buffer)
            height = CVPixelBufferGetHeight(buffer)
            step = format == kCVPixelFormatType_32BGRA ? 4 : 1
            offset = format == kCVPixelFormatType_32BGRA ? 1 : 0 // зелёный канал
        }
        guard let base, width > 0, height > 0 else { return [] }
        let pixels = base.assumingMemoryBound(to: UInt8.self)

        var result = [UInt8]()
        result.reserveCapacity(columns * rows)
        for r in 0..<rows {
            for c in 0..<columns {
                // Точка в «правильно повёрнутой» картинке, начало в левом верхнем углу.
                let u = region.minX + region.width * (CGFloat(c) + 0.5) / CGFloat(columns)
                let v = region.minY + region.height * (CGFloat(r) + 0.5) / CGFloat(rows)
                let (x, y) = rawPoint(u: u, v: v, orientation: orientation)
                let px = min(width - 1, max(0, Int(x * CGFloat(width))))
                let py = min(height - 1, max(0, Int(y * CGFloat(height))))
                result.append(pixels[py * bytesPerRow + px * step + offset])
            }
        }
        return result
    }

    /// Средняя разница яркости 0…255.
    static func difference(_ a: [UInt8], _ b: [UInt8]) -> Double {
        guard a.count == b.count, !a.isEmpty else { return 255 }
        var sum = 0
        for i in 0..<a.count { sum += abs(Int(a[i]) - Int(b[i])) }
        return Double(sum) / Double(a.count)
    }

    /// Переводит точку из повёрнутой картинки в координаты буфера ReplayKit
    /// (буфер всегда портретный, ориентация приходит отдельно).
    private static func rawPoint(u: CGFloat, v: CGFloat, orientation: CGImagePropertyOrientation) -> (CGFloat, CGFloat) {
        switch orientation {
        case .down, .downMirrored: return (1 - u, 1 - v)
        case .right, .rightMirrored: return (v, 1 - u)
        case .left, .leftMirrored: return (1 - v, u)
        default: return (u, v)
        }
    }
}
