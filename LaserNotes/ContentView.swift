import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var library: Library
    @State private var folder = "active"
    @State private var query = ""
    @State private var pairing = false

    var body: some View {
        NavigationStack {
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 12) {
                    Picker("Folder", selection: $folder) {
                        Text("Notebook").tag("active")
                        Text("Archive").tag("archived")
                        Text("Trash").tag("trash")
                    }
                    .pickerStyle(.segmented)
                    let visible = library.book.visible(folder, query: query)
                    if visible.isEmpty {
                        ContentUnavailableView(query.isEmpty ? "No notes here yet" : "No matching notes",
                                               systemImage: "note.text")
                    }
                    ForEach(visible) { note in
                        Button { library.selection = note.id } label: {
                            VStack(alignment: .leading, spacing: 6) {
                                HStack {
                                    Text(note.name).font(.system(.title2, design: .serif, weight: .semibold))
                                    Spacer()
                                    if note.pinned { Image(systemName: "pin.fill").accessibilityLabel("Pinned") }
                                }
                                if let label = note.sharingLabel {
                                    Label(label, systemImage: "person.2").font(.caption)
                                }
                                if !note.body.isEmpty {
                                    Text(verbatim: String(note.body.prefix(500))
                                        .replacingOccurrences(of: "- [ ]", with: "☐")
                                        .replacingOccurrences(of: "- [x]", with: "☑"))
                                        .lineLimit(4).multilineTextAlignment(.leading)
                                }
                            }
                            .foregroundStyle(Solarized.ink)
                            .padding()
                            .background(Solarized.paper(note.color), in: RoundedRectangle(cornerRadius: 16))
                        }
                        .buttonStyle(.plain)
                    }
                }.padding()
            }
            .background(Solarized.swiftBackground)
            .refreshable { await library.sync() }
            .navigationTitle("LaserNotes")
            .searchable(text: $query, prompt: "Search notes")
            .toolbar {
                Button("Connect") { pairing = true }
            }
            .safeAreaInset(edge: .bottom) {
                VStack(spacing: 10) {
                    Button(library.status) {
                        if library.address.isEmpty { pairing = true }
                        else { Task { await library.sync() } }
                    }.font(.footnote).disabled(library.busy)
                    HStack {
                        Button { library.create(list: false) } label: {
                            Label("Note", systemImage: "square.and.pencil").frame(maxWidth: .infinity)
                        }
                        Button { library.create(list: true) } label: {
                            Label("List", systemImage: "checklist").frame(maxWidth: .infinity)
                        }
                    }.buttonStyle(.borderedProminent)
                }.padding().background(.regularMaterial)
            }
            .navigationDestination(item: $library.selection) { id in
                if let note = library.book.notes[id] {
                    Editor(initial: note).id(id)
                } else {
                    ContentUnavailableView("Note unavailable", systemImage: "note.text")
                }
            }
            .sheet(isPresented: $pairing, onDismiss: { library.pendingInvite = nil }) {
                Connect(address: library.pendingInvite?.address ?? library.address, invite: library.pendingInvite)
                    .id(library.pendingInvite?.token)
            }
            .onChange(of: library.pendingInvite?.token) { _, token in
                if token != nil { pairing = true }
            }
            .alert("LaserNotes", isPresented: Binding(get: { library.warning != nil },
                                                       set: { if !$0 { library.warning = nil } })) {
                Button("OK") { library.warning = nil }
            } message: { Text(library.warning ?? "") }
        }
    }
}

private struct Connect: View {
    @EnvironmentObject private var library: Library
    @Environment(\.dismiss) private var dismiss
    @State var address: String
    let invite: PairInvite?
    @State private var key = ""
    @State private var accessID = ""
    @State private var accessSecret = ""
    @State private var problem = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("https://notebook.example", text: $address)
                        .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                        .disabled(invite != nil)
                    if invite == nil { SecureField("Pairing key", text: $key) }
                } footer: {
                    Text("Connecting uploads notes and photos saved on this device. Use your own notebook’s HTTPS address.")
                }
                Section("Cloudflare Access (optional)") {
                    TextField("Client ID", text: $accessID)
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                    SecureField("Client secret", text: $accessSecret)
                }
                if !problem.isEmpty { Text(problem) }
                Button("Connect") {
                    Task {
                        do {
                            try await library.connect(address: address, key: key,
                                                      accessID: accessID, accessSecret: accessSecret, invite: invite)
                            key = ""
                            dismiss()
                        } catch {
                            problem = library.connectionMessage(error, usingInvite: invite != nil)
                        }
                    }
                }.disabled((invite == nil && key.isEmpty) || address.isEmpty || library.busy)
            }
            .navigationTitle("Connect notebook")
            .toolbar { Button("Cancel") { dismiss() } }
        }
    }
}
