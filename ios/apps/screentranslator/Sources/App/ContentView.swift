import SwiftUI
import Translation

@main
struct ScreenTranslatorApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(model)
                .environmentObject(model.pip)
                .preferredColorScheme(.dark)
        }
    }
}

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var pip: PiPController
    @State private var picker = BroadcastPickerHost()
    @State private var ignoredText = ""

    var body: some View {
        NavigationStack {
            List {
                Section {
                    PiPPreview(layer: pip.displayLayer)
                        .aspectRatio(model.shape.size.width / model.shape.size.height, contentMode: .fit)
                        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                        .listRowInsets(EdgeInsets(top: 8, leading: 8, bottom: 8, trailing: 8))
                } footer: {
                    Text("Так будет выглядеть окно поверх игры.")
                }

                Section("Запуск") {
                    StepRow(number: 1, title: pip.isActive ? "Окно перевода открыто" : "Открыть окно перевода",
                            done: pip.isActive) {
                        pip.toggle()
                    }
                    .disabled(!pip.isPossible && !pip.isActive)

                    StepRow(number: 2, title: model.broadcasting ? "Экран читается" : "Включить чтение экрана",
                            done: model.broadcasting) {
                        picker.tap()
                    }
                    .overlay(alignment: .trailing) {
                        BroadcastPickerView(host: picker)
                            .frame(width: 1, height: 1)
                            .opacity(0.02)
                            .allowsHitTesting(false)
                    }

                    VStack(alignment: .leading, spacing: 6) {
                        Text("3. Открой игру")
                            .font(.headline)
                        Text("Перетащи окно к верхнему краю экрана, над головами персонажей. Английскую плашку внизу не закрывай, иначе её нечем читать. Размер окна меняется двумя пальцами.")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                    .padding(.vertical, 4)
                }

                Section {
                    HStack {
                        Label("Английский → русский", systemImage: "character.bubble")
                        Spacer()
                        switch model.languagesReady {
                        case .some(true):
                            Text("Скачаны").foregroundStyle(.green)
                        case .some(false):
                            Button("Скачать") { model.requestDownload() }
                        case .none:
                            ProgressView()
                        }
                    }
                } header: {
                    Text("Перевод")
                } footer: {
                    Text("Перевод делает сам iPhone, без интернета. Языки скачиваются один раз.")
                }

                Section("Настройки") {
                    Toggle("Показывать английский оригинал", isOn: $model.showOriginal)
                        .disabled(model.shape == .line)
                    Picker("Где искать текст", selection: $model.settings.region) {
                        ForEach(ScanSettings.Region.allCases) { Text($0.title).tag($0) }
                    }
                    Picker("Форма окна", selection: $model.shape) {
                        ForEach(WindowShape.allCases) { Text($0.title).tag($0) }
                    }
                    Toggle("Быстрое распознавание", isOn: $model.settings.fast)
                    Button("Показать пример") { model.showSample() }
                }

                Section {
                    TextField("Press, Present, Court Record", text: $ignoredText, axis: .vertical)
                        .lineLimit(2...5)
                        .autocorrectionDisabled()
                        .textInputAutocapitalization(.never)
                        .onSubmit(saveIgnored)
                    Button("Сохранить список", action: saveIgnored)
                } header: {
                    Text("Не переводить надписи")
                } footer: {
                    Text("Названия кнопок игры через запятую. Такие строки пропускаются целиком.")
                }

                if !model.lastOriginal.isEmpty {
                    Section("Последний текст") {
                        Text(model.lastOriginal).font(.footnote).foregroundStyle(.secondary)
                        Text(model.lastTranslation).font(.footnote)
                    }
                }
            }
            .navigationTitle("Переводчик экрана")
        }
        .translationTask(model.translationConfig) { session in
            await model.sessionReady(session)
        }
        .onAppear {
            model.start()
            ignoredText = model.settings.ignored.joined(separator: ", ")
        }
    }

    private func saveIgnored() {
        model.settings.ignored = ignoredText
            .split(separator: ",")
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
    }
}

private struct StepRow: View {
    let number: Int
    let title: String
    let done: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 14) {
                ZStack {
                    Circle()
                        .fill(done ? Color.green : Color.accentColor)
                        .frame(width: 30, height: 30)
                    if done {
                        Image(systemName: "checkmark").font(.footnote.bold())
                    } else {
                        Text("\(number)").font(.footnote.bold())
                    }
                }
                .foregroundStyle(.white)
                Text(title).font(.headline)
                Spacer()
            }
            .padding(.vertical, 4)
        }
    }
}
