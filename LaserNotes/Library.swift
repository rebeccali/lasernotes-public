import Combine
import Foundation
#if os(iOS)
import WidgetKit
#endif

@MainActor
final class Library: ObservableObject {
    @Published private(set) var book = Notebook()
    @Published private(set) var status = "On this device"
    @Published private(set) var busy = false
    @Published var warning: String?
    @Published var selection: String?
    private var pairing: Pairing?
    private var delay: Task<Void, Never>?
    private var again = false
    var address: String { pairing?.origin.deletingLastPathComponent().absoluteString ?? "" }

    func reload() {
        do {
            book = try Store.shared().transaction()
            pairing = try Pairing.load()
        } catch {
            warning = "Notebook unavailable. Unlock the device and try again."
        }
    }

    func connect(address: String, key: String) async throws {
        guard !busy else { throw NotebookError.unavailable }
        let next = try Pairing(address: address, token: key)
        if let pairing, pairing.origin != next.origin { throw NotebookError.invalid }
        busy = true
        defer { busy = false }
        let incoming = try await API(pairing: next).notes()
        for note in incoming { try note.validate() }
        try next.save()
        pairing = next
        schedule()
    }

    func create(list: Bool) {
        let note = Note(body: list ? "- [ ] " : "")
        edit(note, creating: true) { _ in }
        if book.notes[note.id] != nil { selection = note.id }
    }

    func edit(_ previous: Note, creating: Bool = false, photo: String? = nil,
              _ update: (inout Note) -> Void) {
        do {
            var note = previous
            update(&note)
            book = try Store.shared().transaction { disk in
                if let latest = disk.notes[previous.id], latest.sameContent(as: previous) {
                    note.rev = latest.rev
                    note.cover = latest.cover
                } else if !creating {
                    note.fork()
                }
                try disk.save(note)
                if let photo { disk.uploads[note.id, default: []].append(photo) }
            }
            if previous.id != note.id {
                selection = note.id
                warning = "Another editor changed this note. Your edit is in a conflict copy."
            }
            status = "Saved on this device"
            refreshWidget()
            schedule()
        } catch NotebookError.tooLong {
            warning = "Edit rejected. Use a single-line title up to 512 characters and up to 256 KiB of text."
        } catch {
            warning = "Could not save this change. Check available device storage."
        }
    }

    private func refreshWidget() {
        #if os(iOS)
        WidgetCenter.shared.reloadAllTimelines()
        #endif
    }

    private func schedule() {
        guard pairing != nil else { return }
        delay?.cancel()
        delay = Task {
            do { try await Task.sleep(for: .seconds(1.4)) } catch { return }
            delay = nil
            await sync()
        }
    }

    func sync() async {
        if busy { again = true; return }
        guard let pairing else { return }
        busy = true
        defer {
            busy = false
            refreshWidget()
            if again { again = false; schedule() }
        }
        status = "Syncing…"
        do {
            let api = API(pairing: pairing)
            let store = try Store.shared()
            let remote = try await api.notes()
            var forks: [String: String] = [:]
            book = try store.transaction { forks = try $0.reconcile(remote) }
            if let selection, let copy = forks[selection] { self.selection = copy }
            if !forks.isEmpty { warning = "Concurrent edits saved as separate conflict copies." }
            for id in book.dirty {
                guard let sent = book.notes[id] else { continue }
                let result = try await api.send(sent)
                book = try store.transaction { try $0.acknowledge(sent, result: result) }
            }
            for (id, queue) in book.uploads {
                guard let note = book.notes[id], !note.rev.isEmpty else { continue }
                for hash in queue {
                    try await api.upload(id, hash: hash)
                    book = try store.transaction { disk in
                        guard disk.uploads[id]?.first == hash else { throw NotebookError.stale }
                        disk.notes[id]?.cover = hash
                        disk.uploads[id]?.removeFirst()
                        if disk.uploads[id]?.isEmpty == true { disk.uploads[id] = nil }
                    }
                }
            }
            let pending = !book.dirty.isEmpty || !book.uploads.isEmpty
            status = pending ? "Sync pending" : "Synced"
            again = again || pending
        } catch NotebookError.unauthorized {
            status = "Connect again to update the pairing key"
        } catch {
            status = "Sync pending · Tap to retry"
        }
    }

    func photo(_ note: Note, hash: String) async throws -> Data {
        if let cached = try? Data(contentsOf: Photos.file(hash)) { return cached }
        guard let pairing else { throw NotebookError.unavailable }
        let data = try await API(pairing: pairing).request("photos/\(note.id)/\(hash)", limit: Rules.photoBytes)
        _ = try Photos.store(data, expected: hash)
        return data
    }
}
