// The app's App Intents: three intents (no parameter, a String parameter asked for with a dialog, an AppEnum parameter
// named in phrases) and the AppShortcutsProvider. The phrases below are the English keys of AppShortcuts.xcstrings,
// which translates them into French; the titles and enum cases are keys of Localizable.xcstrings.

import AppIntents

enum LabSection: String, AppEnum {
    case inbox
    case today
    case archive

    static var typeDisplayRepresentation: TypeDisplayRepresentation = "Section"
    static var caseDisplayRepresentations: [LabSection: DisplayRepresentation] = [
        .inbox: "Inbox",
        .today: "Today",
        .archive: "Archive",
    ]
}

struct StartFocusIntent: AppIntent {
    static var title: LocalizedStringResource = "Start Focus"
    static var description = IntentDescription("Starts a 25-minute focus session.")
    static var openAppWhenRun: Bool = false

    init() {}

    func perform() async throws -> some IntentResult & ProvidesDialog {
        .result(dialog: "Focus started.")
    }
}

struct AddNoteIntent: AppIntent {
    static var title: LocalizedStringResource = "Add Note"
    static var description = IntentDescription("Adds a note to the inbox.")
    static var openAppWhenRun: Bool = false

    @Parameter(title: "Text", requestValueDialog: IntentDialog("What should the note say?"))
    var text: String

    init() {}

    func perform() async throws -> some IntentResult & ProvidesDialog {
        .result(dialog: "Added: \(text)")
    }
}

struct OpenSectionIntent: AppIntent {
    static var title: LocalizedStringResource = "Open Section"
    static var description = IntentDescription("Opens a section of the app.")
    static var openAppWhenRun: Bool = true

    @Parameter(title: "Section")
    var section: LabSection

    init() {}

    @MainActor
    func perform() async throws -> some IntentResult {
        LabState.shared.section = section.rawValue
        return .result()
    }
}

struct LabShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: StartFocusIntent(),
            phrases: [
                "Start a focus session in \(.applicationName)",
                "Focus with \(.applicationName)",
            ],
            shortTitle: "Start Focus",
            systemImageName: "timer"
        )
        AppShortcut(
            intent: AddNoteIntent(),
            phrases: [
                "Add a note in \(.applicationName)",
                "New note in \(.applicationName)",
            ],
            shortTitle: "Add Note",
            systemImageName: "square.and.pencil"
        )
        AppShortcut(
            intent: OpenSectionIntent(),
            phrases: [
                "Open \(\.$section) in \(.applicationName)",
                "Show \(\.$section) in \(.applicationName)",
            ],
            shortTitle: "Open Section",
            systemImageName: "tray"
        )
    }
}

@MainActor
final class LabState {
    static let shared = LabState()
    var section = "inbox"
}
