import ReplayKit
import SwiftUI

/// Системная кнопка «Начать трансляцию». Сама кнопка спрятана, нажимаем её из своей.
@MainActor
final class BroadcastPickerHost {
    let view: RPSystemBroadcastPickerView = {
        let view = RPSystemBroadcastPickerView(frame: CGRect(x: 0, y: 0, width: 44, height: 44))
        view.showsMicrophoneButton = false
        view.preferredExtension = BroadcastPickerHost.extensionBundleID()
        return view
    }()

    func tap() {
        func find(_ view: UIView) -> UIButton? {
            if let button = view as? UIButton { return button }
            for sub in view.subviews { if let found = find(sub) { return found } }
            return nil
        }
        find(view)?.sendActions(for: .touchUpInside)
    }

    /// Bundle id расширения читаем из самого приложения: при переподписи на телефоне он может поменяться.
    static func extensionBundleID() -> String? {
        guard let plugins = Bundle.main.builtInPlugInsURL,
              let items = try? FileManager.default.contentsOfDirectory(at: plugins, includingPropertiesForKeys: nil) else {
            return nil
        }
        for url in items where url.pathExtension == "appex" {
            if let id = Bundle(url: url)?.bundleIdentifier { return id }
        }
        return nil
    }
}

struct BroadcastPickerView: UIViewRepresentable {
    let host: BroadcastPickerHost
    func makeUIView(context: Context) -> RPSystemBroadcastPickerView { host.view }
    func updateUIView(_ uiView: RPSystemBroadcastPickerView, context: Context) {}
}
