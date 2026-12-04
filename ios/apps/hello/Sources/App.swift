import SwiftUI

@main
struct HelloApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}

struct ContentView: View {
    @State private var taps = 0

    var body: some View {
        VStack(spacing: 24) {
            Text("Привет! 👋")
                .font(.largeTitle.bold())
            Text("Это приложение собрал Claude в облаке.")
                .multilineTextAlignment(.center)
                .foregroundStyle(.secondary)
            Button("Нажато: \(taps)") { taps += 1 }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)
        }
        .padding()
    }
}
