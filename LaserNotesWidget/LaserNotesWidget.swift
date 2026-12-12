import AppIntents
import SwiftUI
import WidgetKit

struct ToggleItem: AppIntent {
    static var title: LocalizedStringResource = "Toggle checklist item"
    @Parameter(title: "Note") var id: String
    @Parameter(title: "Line") var index: Int
    @Parameter(title: "Version") var version: String

    init() {}
    init(_ note: Note, _ line: Int) {
        id = note.id
        index = line
        version = "\(note.updated)-\(note.rev)"
    }

    func perform() async throws -> some IntentResult {
        try Store.shared().transaction { book in
            guard var note = book.notes[id], note.state == "active",
                  "\(note.updated)-\(note.rev)" == version else { return }
            var lines = Markdown.lines(note.body)
            guard lines.indices.contains(index), Markdown.groups(Markdown.task, lines[index]) != nil else { return }
            lines[index] = Markdown.toggle(lines[index])
            note.body = lines.joined(separator: "\n")
            try book.save(note)
        }
        WidgetCenter.shared.reloadAllTimelines()
        return .result()
    }
}

struct Entry: TimelineEntry {
    var date = Date()
    let notes: [Note]
}

struct Provider: TimelineProvider {
    func placeholder(in context: Context) -> Entry {
        Entry(notes: [Note(title: "Groceries", body: "- [ ] Apples\n- [x] Bread", color: "sage")])
    }

    private func current() -> Entry {
        let notes = (try? Store.shared().transaction().visible()) ?? []
        return Entry(notes: Array(notes.prefix(3)))
    }

    func getSnapshot(in context: Context, completion: @escaping (Entry) -> Void) {
        completion(context.isPreview ? placeholder(in: context) : current())
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<Entry>) -> Void) {
        completion(Timeline(entries: [current()], policy: .after(Date().addingTimeInterval(900))))
    }
}

struct WidgetView: View {
    let entry: Entry
    @Environment(\.widgetFamily) private var family

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Link("LaserNotes", destination: URL(string: "lasernotes://home")!)
                    .font(.headline)
                Spacer()
                if family != .systemSmall {
                    Link(destination: URL(string: "lasernotes://new/list")!) {
                        Image(systemName: "checklist").accessibilityLabel("New list")
                    }
                }
                Link(destination: URL(string: "lasernotes://new/note")!) {
                    Image(systemName: "plus").accessibilityLabel("New note")
                }
            }
            if entry.notes.isEmpty { Text("Open your notebook").font(.caption) }
            ForEach(entry.notes.prefix(family == .systemLarge ? 3 : 1)) { note in
                let url = URL(string: "lasernotes://note/" + note.id)!
                Link(destination: url) {
                    Text(note.name).font(.system(.body, design: .serif, weight: .bold)).lineLimit(1)
                }
                let lines = Markdown.lines(note.body)
                ForEach(0..<min(3, lines.count), id: \.self) { index in
                    if let task = Markdown.groups(Markdown.task, lines[index]) {
                        Button(intent: ToggleItem(note, index)) {
                            HStack {
                                Image(systemName: task[2] == " " ? "square" : "checkmark.square.fill")
                                Text(task[3]).lineLimit(1)
                            }
                        }.buttonStyle(.plain).font(.caption)
                    } else if !lines[index].isEmpty {
                        Link(destination: url) { Text(lines[index]).lineLimit(1).font(.caption) }
                    }
                }
            }
            Spacer(minLength: 0)
        }
        .privacySensitive()
        .foregroundStyle(Solarized.ink)
        .containerBackground(Solarized.paper(entry.notes.first?.color ?? "paper"), for: .widget)
    }
}

@main
struct LaserNotesWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "LaserNotesWidget", provider: Provider()) { entry in
            WidgetView(entry: entry)
        }
        .configurationDisplayName("LaserNotes")
        .description("Open recent and pinned notes or check off tasks.")
        .supportedFamilies([.systemSmall, .systemMedium, .systemLarge])
    }
}
