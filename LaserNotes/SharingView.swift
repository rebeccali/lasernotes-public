import SwiftUI

struct SharingView: View {
    let noteID: String
    @EnvironmentObject private var library: Library
    @Environment(\.dismiss) private var dismiss
    @State private var people: [ServerUser]?
    @State private var message: String?
    @State private var changing = false

    var body: some View {
        NavigationStack {
            List {
                if let people {
                    Section {
                        if people.isEmpty {
                            Text("There are no other users on this server yet.")
                        }
                        ForEach(people) { person in
                            let shared = library.book.notes[noteID]?.sharedWith?.contains(person.id) == true
                            HStack {
                                Text(person.name)
                                Spacer()
                                Button(shared ? "Stop sharing" : "Share") {
                                    changing = true
                                    Task {
                                        defer { changing = false }
                                        do {
                                            try await library.share(noteID, with: person.id, enabled: !shared)
                                            message = nil
                                        } catch let error as CloudflareError {
                                            message = error.localizedDescription
                                        } catch {
                                            message = "Couldn’t confirm the change. Reopen sharing to check access."
                                        }
                                    }
                                }.disabled(changing || library.busy)
                            }
                        }
                    } footer: {
                        Text("People you choose can edit this note and its cover. Only you can share, archive or trash it. Archiving or trashing ends sharing.")
                    }
                } else if message == nil {
                    ProgressView("Loading people…")
                }
                if let message { Text(message) }
            }
            .navigationTitle("Share note")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { Button("Done") { dismiss() } }
            .task {
                do {
                    people = try await library.people(for: noteID)
                } catch let error as CloudflareError {
                    message = error.localizedDescription
                } catch NotebookError.legacyServer {
                    message = "This server needs an update to support sharing."
                } catch {
                    message = "Connect to your server and sync this note before sharing."
                }
            }
        }
    }
}
