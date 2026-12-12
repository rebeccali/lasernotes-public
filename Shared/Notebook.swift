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

    mutating func fork() {
        id = UUID().uuidString.lowercased()
        title = String(title.unicodeScalars.prefix(480)) + " (conflict copy)"
        rev = ""
        cover = nil
    }
}

enum NotebookError: Error {
    case invalid, unavailable, tooLong, stale, unauthorized
}

struct Notebook: Codable, Equatable {
    var notes: [String: Note] = [:]
    var dirty: Set<String> = []
    // Content hashes point to app-private files. Bytes never enter the notes API.
    var uploads: [String: [String]] = [:]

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
        var edited = note
        edited.updated = Int64(Date().timeIntervalSince1970 * 1000)
        notes[note.id] = edited
        dirty.insert(note.id)
    }

    // Merge against the current disk state, including edits made while GET was running.
    mutating func reconcile(_ incoming: [Note]) throws -> [String: String] {
        var remote: [String: Note] = [:]
        for note in incoming {
            try note.validate()
            guard remote.updateValue(note, forKey: note.id) == nil else { throw NotebookError.invalid }
        }
        var forks: [String: String] = [:]
        for (id, var local) in notes {
            let server = remote.removeValue(forKey: id)
            if dirty.contains(id), server?.sameContent(as: local) != true {
                if local.rev == (server?.rev ?? "") {
                    local.cover = server?.cover
                    notes[id] = local
                    continue
                }
            } else if server != nil || uploads[id]?.isEmpty != false {
                dirty.remove(id)
                notes[id] = server
                continue
            }
            // Revision mismatch or a deleted remote note with unsent photos.
            local.fork()
            try save(local)
            forks[id] = local.id
            uploads[local.id] = uploads.removeValue(forKey: id)
            dirty.remove(id)
            notes[id] = server
        }
        notes.merge(remote) { _, new in new }
        return forks
    }

    mutating func acknowledge(_ sent: Note, result: Note) throws {
        try result.validate()
        guard result.id == sent.id, result.sameContent(as: sent),
              var current = notes[sent.id], current.rev == sent.rev else { throw NotebookError.invalid }
        current.rev = result.rev
        if current.sameContent(as: sent) {
            dirty.remove(sent.id)
            current.updated = result.updated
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
