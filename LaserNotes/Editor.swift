import PhotosUI
import SwiftUI
import UniformTypeIdentifiers

struct Editor: View {
    let initial: Note
    private var note: Note { library.book.notes[initial.id] ?? initial }
    @EnvironmentObject private var library: Library
    @State private var selection = NSRange(location: 0, length: 0)
    @State private var reading = false
    @State private var scale = false
    @State private var sharing = false
    @State private var link = false
    @State private var label = ""
    @State private var address = ""
    @State private var linkRange = NSRange()
    @State private var original = ""
    @State private var picked: PhotosPickerItem?
    @State private var browse = false
    @State private var cover: UIImage?
    @State private var expanded = false
    @State private var bodyFocused = false
    @FocusState private var titleFocused: Bool

    private var hash: String? { library.book.cover(for: note) }
    private var coverHeight: CGFloat { titleFocused || bodyFocused ? 56 : 132 }

    private func field(_ key: WritableKeyPath<Note, String>) -> Binding<String> {
        Binding(get: { library.book.notes[note.id]?[keyPath: key] ?? note[keyPath: key] },
                set: { value in
                    guard let current = library.book.notes[note.id] else { return }
                    library.edit(current) { $0[keyPath: key] = value }
                })
    }

    var body: some View {
        VStack(spacing: 10) {
            if hash != nil {
                ZStack(alignment: .topTrailing) {
                    if let cover {
                        Button { expanded = true } label: {
                            CoverImage(image: cover, height: coverHeight)
                        }.accessibilityLabel("Open cover photo")
                    }
                    Button(role: .destructive) {
                        picked = nil
                        library.deleteCover(note.id)
                    } label: {
                        Label("Delete photo", systemImage: "trash")
                            .labelStyle(.iconOnly)
                            .frame(width: 44, height: 44)
                            .background(.regularMaterial, in: Circle())
                    }.buttonStyle(.plain)
                        .padding(4)
                }.frame(maxWidth: .infinity, alignment: .trailing)
            }
            TextField("Title", text: field(\.title)).font(.system(.title, design: .serif, weight: .bold))
                .focused($titleFocused)
            HStack {
                ForEach(Rules.colors, id: \.self) { color in
                    Button { library.edit(note) { $0.color = color } } label: {
                        Circle().fill(Solarized.paper(color))
                            .overlay(Circle().stroke(Solarized.swiftMuted.opacity(0.5)))
                            .overlay { if note.color == color { Image(systemName: "checkmark") } }
                            .frame(height: 32).frame(maxWidth: .infinity)
                    }.accessibilityLabel(color).accessibilityValue(note.color == color ? "Selected" : "")
                }
            }
            actions
            if reading {
                rows
            } else {
                BodyEditor(text: field(\.body), selection: $selection, editing: $bodyFocused, focus: note.rev.isEmpty)
            }
            if Markdown.lines(note.body).contains(where: Markdown.isCheckedTask) {
                Button("Clear checked items") {
                    library.edit(note) { $0.body = Markdown.clearChecked($0.body) }
                    selection = NSRange(location: note.body.utf16.count, length: 0)
                }.buttonStyle(.bordered).controlSize(.small)
            }
            if note.isOwner {
                locationActions
            }
            Text(library.status).font(.caption).foregroundStyle(Solarized.swiftMuted)
        }
        .padding(.horizontal).padding(.bottom, 6)
        .foregroundStyle(Solarized.ink)
        .background(Solarized.paper(note.color))
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            Button(reading ? "Edit text" : "List view") {
                reading.toggle()
                if reading { bodyFocused = false }
            }
            Button { library.edit(note) { $0.pinned.toggle() } } label: {
                Image(systemName: note.pinned ? "pin.fill" : "pin")
            }.accessibilityLabel(note.pinned ? "Unpin note" : "Pin note")
            if note.state == "active" {
                Menu("Options", systemImage: "ellipsis.circle") {
                    if note.isOwner {
                        Button("Share note…", systemImage: "person.badge.plus") { sharing = true }
                    } else {
                        Text(note.sharingLabel ?? "Shared note")
                    }
                }
            }
        }
        .onAppear {
            selection = NSRange(location: note.body.utf16.count, length: 0)
            reading = !note.rev.isEmpty && Markdown.lines(note.body).contains { Markdown.groups(Markdown.row, $0) != nil }
        }
        .task(id: hash) {
            cover = nil
            guard let hash else { return }
            if let data = try? await library.photo(note, hash: hash), !Task.isCancelled {
                cover = UIImage(data: data)
            }
        }
        .sheet(isPresented: $sharing) {
            SharingView(noteID: note.id)
        }
        .sheet(isPresented: $expanded) {
            if let cover { Image(uiImage: cover).resizable().scaledToFit() }
        }
        .sheet(isPresented: $scale) {
            ScaleRecipe(text: note.body) { result in
                library.edit(note) { $0.body = result }
            }
        }
        .alert("Edit link", isPresented: $link) {
            TextField("Display name", text: $label)
            TextField("https://", text: $address).keyboardType(.URL).textInputAutocapitalization(.never)
            Button("Insert") { insertLink() }
            Button("Cancel", role: .cancel) {}
        }
        .onChange(of: picked) { _, item in
            guard let item else { return }
            Task {
                defer { if picked == item { picked = nil } }
                do {
                    let data = try await item.loadTransferable(type: Data.self)
                    if picked == item { try addPhoto(data) }
                } catch {
                    if picked == item { photoError() }
                }
            }
        }
        .fileImporter(isPresented: $browse, allowedContentTypes: [.image]) { result in
            guard case let .success(url) = result else { return }
            let scoped = url.startAccessingSecurityScopedResource()
            defer { if scoped { url.stopAccessingSecurityScopedResource() } }
            do { try addPhoto(Data(contentsOf: url, options: .mappedIfSafe)) }
            catch { photoError() }
        }
    }

    private var locationActions: some View {
        HStack {
            if note.state != "active" { Button("Restore") { move("active") } }
            if note.state != "archived" { Button("Archive") { move("archived") } }
            if note.state != "trash" { Button("Trash", role: .destructive) { move("trash") } }
        }.buttonStyle(.bordered).controlSize(.small)
    }

    private var actions: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack {
                Button("Scale recipe") { scale = true }
                if !reading {
                    Button("Checklist") { format(.checklist) }
                    Menu("Format") {
                        Button("Bullet") { format(.bullet) }
                        Button("Indent") { format(.indent) }
                        Button("Outdent") { format(.outdent) }
                        Button("Link") { editLink() }
                    }
                }
                PhotosPicker(selection: $picked, matching: .images) { Label("Photo", systemImage: "photo") }
                Button("Files") { browse = true }
            }.buttonStyle(.bordered).controlSize(.small)
        }
    }

    private var rows: some View {
        let lines = Markdown.lines(note.body)
        return ScrollView {
            LazyVStack(alignment: .leading, spacing: 8) {
                ForEach(lines.indices, id: \.self) { index in
                    let line = lines[index]
                    let row = Markdown.groups(Markdown.row, line)
                    let task = Markdown.groups(Markdown.task, line)
                    HStack(alignment: .firstTextBaseline, spacing: 6) {
                        if let row {
                            Text("⠿").font(.title2).padding(.horizontal, 4)
                                .accessibilityLabel("Indent row")
                                .accessibilityAdjustableAction { direction in
                                    change(index, Markdown.format(line, direction == .increment ? .indent : .outdent))
                                }
                                .gesture(DragGesture(minimumDistance: 16).onEnded { drag in
                                    let x = drag.translation.width
                                    if abs(x) > 18 { change(index, Markdown.format(line, x > 0 ? .indent : .outdent)) }
                                })
                                .padding(.leading, CGFloat(min(row[1].count, 12)) * 6)
                            if let task {
                                Button { change(index, Markdown.toggle(line)) } label: {
                                    Image(systemName: task[2] == " " ? "square" : "checkmark.square.fill")
                                        .font(.title2)
                                }.accessibilityLabel(task[2] == " " ? "Check item" : "Uncheck item")
                            } else { Text("•") }
                        }
                        Text(render(row?[3] ?? line)).frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
            }
        }
    }

    private func render(_ text: String) -> AttributedString {
        var result = AttributedString()
        let raw = text as NSString
        var start = 0
        for match in Markdown.link.matches(in: text, range: NSRange(location: 0, length: raw.length)) {
            result += AttributedString(raw.substring(with: NSRange(location: start, length: match.range.location - start)))
            let plain = match.range(at: 1).location == NSNotFound
            var name = AttributedString(raw.substring(with: match.range(at: plain ? 3 : 1)))
            name.link = URL(string: raw.substring(with: match.range(at: plain ? 3 : 2)))
            result += name
            start = NSMaxRange(match.range)
        }
        return result + AttributedString(raw.substring(from: start))
    }

    private func change(_ index: Int, _ line: String) {
        var lines = Markdown.lines(note.body)
        lines[index] = line
        library.edit(note) { $0.body = lines.joined(separator: "\n") }
    }

    private func move(_ state: String) {
        library.edit(note) { $0.state = state }
        if library.book.notes[note.id]?.state == state { library.selection = nil }
    }

    private func format(_ style: Markdown.Style) {
        let text = note.body as NSString
        guard NSMaxRange(selection) <= text.length else { return }
        var range = text.lineRange(for: selection)
        if range.length > 0, text.character(at: NSMaxRange(range) - 1) == 10 { range.length -= 1 }
        let result = Markdown.lines(text.substring(with: range)).map { Markdown.format($0, style) }.joined(separator: "\n")
        replace(range, with: result)
    }

    private func replace(_ range: NSRange, with text: String) {
        selection = NSRange(location: range.location + text.utf16.count, length: 0)
        library.edit(note) { $0.body = (note.body as NSString).replacingCharacters(in: range, with: text) }
    }

    private func editLink() {
        let raw = note.body as NSString
        guard NSMaxRange(selection) <= raw.length else { return }
        original = note.body
        linkRange = selection
        label = raw.substring(with: selection)
        address = "https://"
        for match in Markdown.link.matches(in: note.body, range: NSRange(location: 0, length: raw.length))
        where match.range.location <= selection.location && NSMaxRange(selection) <= NSMaxRange(match.range) {
            linkRange = match.range
            let plain = match.range(at: 1).location == NSNotFound
            label = raw.substring(with: match.range(at: plain ? 3 : 1))
            address = raw.substring(with: match.range(at: plain ? 3 : 2))
            break
        }
        link = true
    }

    private func insertLink() {
        guard note.body == original, !label.contains("]"), !address.contains(")"),
              let url = URL(string: address), ["http", "https"].contains(url.scheme?.lowercased() ?? ""),
              url.host != nil, !address.contains(where: \.isWhitespace) else {
            library.warning = "Select the link again and use an HTTP or HTTPS address."
            return
        }
        replace(linkRange, with: "[\(label.isEmpty ? address : label)](\(address))")
    }

    private func addPhoto(_ data: Data?) throws {
        guard let data, data.count <= Rules.photoBytes, let image = UIImage(data: data),
              let clean = image.jpegData(compressionQuality: 0.88),
              let current = library.book.notes[note.id] else { throw NotebookError.invalid }
        let hash = try Photos.store(clean)
        library.edit(current, photo: hash) { _ in }
    }

    private func photoError() { library.warning = "Choose a photo that fits within 6 MiB." }
}

private struct CoverImage: View {
    let image: UIImage
    let height: CGFloat
    var body: some View {
        GeometryReader { proxy in
            Image(uiImage: image).resizable().scaledToFill()
                .frame(width: proxy.size.width, height: proxy.size.height)
                .clipShape(RoundedRectangle(cornerRadius: 12))
        }.frame(height: height)
    }
}

private struct ScaleRecipe: View {
    let text: String
    let apply: (String) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var input = "2"
    var body: some View {
        NavigationStack {
            Form {
                TextField("Multiplier", text: $input).keyboardType(.decimalPad)
                HStack {
                    ForEach(["0.5", "2", "3"], id: \.self) { n in
                        Button(n + "×") { input = n }.buttonStyle(.bordered)
                    }
                }
                if let n = Double(input.replacingOccurrences(of: ",", with: ".")), n > 0, n.isFinite {
                    let result = Markdown.scale(text, by: n)
                    Section("Preview") { Text(verbatim: result) }
                    Button("Apply") { apply(result); dismiss() }.disabled(result == text)
                } else { Text("Enter a positive multiplier.") }
            }
            .navigationTitle("Scale recipe")
            .toolbar { Button("Cancel") { dismiss() } }
        }
    }
}
