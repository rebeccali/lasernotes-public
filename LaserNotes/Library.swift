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
    @Published var pendingInvite: PairInvite?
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

    func openInvite(_ url: URL) async {
        do {
            let invite = try PairInvite(url: url)
            let next = try Pairing(address: invite.address, token: invite.token)
            while busy { try await Task.sleep(for: .milliseconds(100)) }
            let existing = pairing?.origin == next.origin ? pairing : nil
            do {
                try await connect(address: invite.address, key: "", accessID: existing?.accessID ?? "",
                                  accessSecret: existing?.accessSecret ?? "", invite: invite)
            } catch CloudflareError.refused {
                pendingInvite = invite
            }
        } catch {
            warning = connectionMessage(error, usingInvite: true)
        }
    }

    func connectionMessage(_ error: Error, usingInvite: Bool) -> String {
        if let error = error as? InviteError { return error.message }
        if let error = error as? CloudflareError { return error.localizedDescription }
        if case NotebookError.wrongAccount = error {
            return "This device is already paired to another user."
        }
        return usingInvite ? "Could not pair with this invite. Check the link and connection."
                           : "Check the HTTPS address, pairing key and connection."
    }

    func connect(address: String, key: String, accessID: String, accessSecret: String,
                 invite: PairInvite? = nil) async throws {
        guard !busy else { throw NotebookError.unavailable }
        let address = invite?.address ?? address
        var next = try Pairing(address: address, token: invite?.token ?? key,
                               accessID: accessID, accessSecret: accessSecret)
        if let pairing { try next.checkAddressChange(from: pairing) }
        busy = true
        defer { busy = false }
        if let invite {
            let deviceKey = try await API(pairing: next).redeem(invite.token)
            next = try Pairing(address: address, token: deviceKey, accessID: accessID, accessSecret: accessSecret)
        }
        do {
            let directory = try await API(pairing: next).directory()
            next.account = directory.me
        } catch NotebookError.legacyServer {
            next.account = "owner"
        }
        let incoming = try await API(pairing: next).notes()
        for note in incoming { try note.validate() }
        try next.save()
        pairing = next
        schedule()
    }

    func people(for id: String) async throws -> [ServerUser] {
        guard let pairing else { throw NotebookError.unauthorized }
        let directory = try await API(pairing: pairing).directory()
        while busy { try await Task.sleep(for: .milliseconds(100)) }
        await sync()
        guard let note = book.notes[id], note.isOwner, !note.rev.isEmpty, note.state == "active"
        else { throw NotebookError.unavailable }
        return directory.others
    }

    func share(_ id: String, with user: String, enabled: Bool) async throws {
        guard let pairing, !busy else { throw NotebookError.unavailable }
        if enabled && (book.dirty.contains(id) || book.uploads[id] != nil) {
            throw NotebookError.unavailable
        }
        busy = true
        defer {
            busy = false
            if again { again = false; schedule() }
        }
        let saved = try await API(pairing: pairing).share(id: id, user: user, enabled: enabled)
        // Sharing must not replace an unsent edit or advance its base revision.
        book = try Store.shared().transaction { disk in
            disk.notes[id]?.sharedWith = saved.sharedWith
        }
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
                if let latest = disk.notes[previous.id] {
                    note = note.merged(over: latest, base: previous)
                } else if !creating {
                    return
                }
                try disk.save(note)
                if let photo { disk.uploads[note.id, default: []].append(photo) }
            }
            guard book.notes[previous.id] != nil else { selection = nil; return }
            status = "Saved on this device"
            refreshWidget()
            schedule()
        } catch NotebookError.tooLong {
            warning = "Edit rejected. Use a single-line title up to 512 characters and up to 256 KiB of text."
        } catch {
            warning = "Could not save this change. Check available device storage."
        }
    }

    func deleteCover(_ id: String) {
        do {
            book = try Store.shared().transaction { disk in
                guard disk.notes[id] != nil else { return }
                disk.uploads[id] = [Notebook.removeCover]
            }
            status = "Saved on this device"
            schedule()
        } catch {
            warning = "Could not delete this photo. Check available device storage."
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
            // Another writer may land between GET and POST. Refresh and retry
            // without changing IDs, then leave edits queued if contention persists.
            for attempt in 0..<3 {
                do {
                    let remote = try await api.notes()
                    book = try store.transaction { try $0.reconcile(remote) }
                    if let selection, book.notes[selection] == nil { self.selection = nil }
                    for id in book.dirty {
                        guard let sent = book.notes[id] else { continue }
                        let result = try await api.send(sent)
                        book = try store.transaction { try $0.acknowledge(sent, result: result) }
                    }
                    break
                } catch NotebookError.stale where attempt < 2 { continue }
            }
            for id in book.uploads.keys {
                guard let note = book.notes[id], !note.rev.isEmpty else { continue }
                while let change = book.uploads[id]?.first {
                    if change == Notebook.removeCover {
                        try await api.deleteCover(id)
                    } else {
                        try await api.upload(id, hash: change)
                    }
                    book = try store.transaction { disk in
                        disk.acknowledgeCoverChange(change, for: id)
                    }
                }
            }
            let pending = !book.dirty.isEmpty || !book.uploads.isEmpty
            status = pending ? "Sync pending" : "Synced"
            again = again || pending
        } catch let error as CloudflareError {
            status = error.localizedDescription
        } catch NotebookError.unauthorized {
            status = "Connect again to update the pairing key"
        } catch {
            status = "Sync pending · Tap to retry"
        }
    }

    func photo(_ note: Note, hash: String) async throws -> Data {
        if let cached = try? Data(contentsOf: Photos.file(hash)) { return cached }
        guard let pairing else { throw NotebookError.unavailable }
        do {
            let data = try await API(pairing: pairing).request("photos/\(note.id)/\(hash)", limit: Rules.photoBytes)
            _ = try Photos.store(data, expected: hash)
            return data
        } catch let error as CloudflareError {
            status = error.localizedDescription
            throw error
        }
    }
}
