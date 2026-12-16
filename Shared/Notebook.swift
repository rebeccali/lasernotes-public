import Foundation

struct Note: Codable, Identifiable, Equatable {
    var id = UUID().uuidString.lowercased()
    var title = ""
    var body = ""
    var color = "paper"
    var state = "active"
    var pinned = false
    var rev = ""
    var updated: Int64 = 0
    var cover: String?
    // Optional so existing caches and single-user servers keep working.
    var mine: Bool?
    var ownerName: String?
    var sharedWith: [String]?

    var isOwner: Bool { mine != false }
    var sharingLabel: String? {
        if !isOwner { return "Shared by " + (ownerName ?? "another user") }
        return sharedWith?.isEmpty == false ? "Shared" : nil
    }

    var name: String { title.isEmpty ? "Untitled" : title }

    func sameContent(as other: Note) -> Bool {
        title == other.title && body == other.body && color == other.color
            && state == other.state && pinned == other.pinned
    }

    func validate() throws {
        guard UUID(uuidString: id)?.uuidString.lowercased() == id,
              Rules.colors.contains(color), ["active", "archived", "trash"].contains(state),
              cover.map(Self.isHash) ?? true, Self.isHash(rev) else { throw NotebookError.invalid }
    }

    static func isHash(_ text: String) -> Bool {
        text.utf8.count == 64 && text.allSatisfy { "0123456789abcdef".contains($0) }
    }

    // Apply only fields changed since the edit began to the newest revision.
    func merged(over latest: Note, base: Note?) -> Note {
        var merged = latest
        if title != base?.title { merged.title = title }
        if body != base?.body { merged.body = body }
        if color != base?.color { merged.color = color }
        if latest.isOwner && state != base?.state { merged.state = state }
        if pinned != base?.pinned { merged.pinned = pinned }
        merged.updated = updated
        return merged
    }
}

enum NotebookError: Error {
    case invalid, unavailable, tooLong, stale, unauthorized, wrongAccount, legacyServer
}

struct Notebook: Codable, Equatable {
    var notes: [String: Note] = [:]
    var dirty: Set<String> = []
    private var bases: [String: Note] = [:]
    // Content hashes point to app-private files. An empty entry clears the cover.
    static let removeCover = ""
    var uploads: [String: [String]] = [:]

    func cover(for note: Note) -> String? {
        guard let pending = uploads[note.id]?.last else { return note.cover }
        return pending == Self.removeCover ? nil : pending
    }

    mutating func acknowledgeCoverChange(_ change: String, for id: String) {
        guard uploads[id]?.first == change else { return }
        notes[id]?.cover = change == Self.removeCover ? nil : change
        uploads[id]?.removeFirst()
        if uploads[id]?.isEmpty == true { uploads[id] = nil }
    }

    func visible(_ state: String = "active", query: String = "") -> [Note] {
        notes.values.filter {
            $0.state == state && (query.isEmpty || ($0.title + " " + $0.body).localizedCaseInsensitiveContains(query))
        }.sorted {
            if $0.pinned != $1.pinned { return $0.pinned }
            return $0.updated != $1.updated ? $0.updated > $1.updated : $0.id < $1.id
        }
    }

    mutating func save(_ note: Note) throws {
        guard note.title.unicodeScalars.count <= Rules.titleLength,
              !note.title.contains(where: \.isNewline),
              note.body.utf8.count <= Rules.bodyBytes else { throw NotebookError.tooLong }
        if !dirty.contains(note.id) { bases[note.id] = notes[note.id] }
        var edited = note
        edited.updated = Int64(Date().timeIntervalSince1970 * 1000)
        notes[note.id] = edited
        dirty.insert(note.id)
    }

    // Merge against the current disk state, including edits made while GET was running.
    mutating func reconcile(_ incoming: [Note]) throws {
        var remote: [String: Note] = [:]
        for note in incoming {
            try note.validate()
            guard remote.updateValue(note, forKey: note.id) == nil else { throw NotebookError.invalid }
        }
        for (id, local) in notes {
            guard let server = remote.removeValue(forKey: id) else {
                // Never resurrect an externally deleted file. A brand new note has no revision.
                if local.rev.isEmpty && dirty.contains(id) { continue }
                notes[id] = nil
                dirty.remove(id)
                bases[id] = nil
                uploads[id] = nil
                continue
            }
            if dirty.contains(id) {
                let merged = local.merged(over: server, base: bases[id])
                if !merged.sameContent(as: server) {
                    notes[id] = merged
                    bases[id] = server
                    continue
                }
            }
            notes[id] = server
            dirty.remove(id)
            bases[id] = nil
        }
        notes.merge(remote) { _, new in new }
    }

    mutating func acknowledge(_ sent: Note, result: Note) throws {
        try result.validate()
        guard result.id == sent.id, result.sameContent(as: sent),
              var current = notes[sent.id], current.rev == sent.rev else { throw NotebookError.invalid }
        current.rev = result.rev
        current.mine = result.mine
        current.ownerName = result.ownerName
        current.sharedWith = result.sharedWith
        if current.sameContent(as: sent) {
            dirty.remove(sent.id)
            current.updated = result.updated
            bases[sent.id] = nil
        } else {
            bases[sent.id] = result
        }
        notes[sent.id] = current
    }
}

// The widget and app use the same short read-modify-write transaction. Never hold
// the lock while awaiting a network request or processing an image.
struct Store {
    let directory: URL

    static func shared() throws -> Store {
        guard let root = FileManager.default.containerURL(
            forSecurityApplicationGroupIdentifier: "group.org.gbre.lasernotes"
        ) else { throw NotebookError.unavailable }
        return Store(directory: root.appendingPathComponent("Notebook", isDirectory: true))
    }

    @discardableResult
    func transaction(_ change: (inout Notebook) throws -> Void = { _ in }) throws -> Notebook {
        let manager = FileManager.default
        try manager.createDirectory(at: directory, withIntermediateDirectories: true)
        var folder = directory
        var attributes = URLResourceValues()
        attributes.isExcludedFromBackup = true
        try folder.setResourceValues(attributes)
        let lock = open(directory.appendingPathComponent("lock").path, O_CREAT | O_RDWR, 0o600)
        guard lock >= 0 else { throw NotebookError.unavailable }
        defer { close(lock) }
        guard flock(lock, LOCK_EX) == 0 else { throw NotebookError.unavailable }
        let file = directory.appendingPathComponent("notes.json")
        let saved = manager.fileExists(atPath: file.path)
            ? try JSONDecoder().decode(Notebook.self, from: Data(contentsOf: file)) : Notebook()
        var next = saved
        try change(&next)
        if saved != next {
            try JSONEncoder().encode(next).write(to: file, options: [.atomic, .completeFileProtection])
        }
        return next
    }
}
