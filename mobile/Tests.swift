import Foundation

@main
struct Tests {
    static func main() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: folder) }
        let store = Store(directory: folder)
        let note = Note(title: "Shopping", body: "- [ ] 1 cup oil")
        try store.transaction { try $0.save(note) }
        var book = try store.transaction()
        precondition(book.notes[note.id]?.body == note.body && book.dirty.contains(note.id))

        var result = note
        result.rev = String(repeating: "a", count: 64)
        var newer = note
        newer.body = Markdown.toggle(note.body)
        try book.save(newer)
        try book.acknowledge(note, result: result)
        precondition(book.dirty.contains(note.id) && book.notes[note.id]?.body == "- [x] 1 cup oil")
        precondition(book.notes[note.id]?.rev == result.rev)
        book.uploads[note.id] = [String(repeating: "c", count: 64)]
        result.title = "Changed elsewhere"
        result.rev = String(repeating: "b", count: 64)
        try book.reconcile([result])
        precondition(book.notes.count == 1 && book.notes[note.id]?.body == newer.body)
        precondition(book.notes[note.id]?.title == result.title && book.notes[note.id]?.rev == result.rev)
        precondition(book.uploads[note.id]?.count == 1 && book.dirty == [note.id])
        result.body = "Simultaneous edit"
        result.state = "trash"
        result.rev = String(repeating: "d", count: 64)
        try book.reconcile([result])
        precondition(book.notes[note.id]?.body == newer.body && book.notes[note.id]?.state == "trash")
        let accepted = book.notes[note.id]!
        try book.reconcile([accepted])
        precondition(book.notes.count == 1 && book.dirty.isEmpty)
        try book.save(accepted)
        try book.reconcile([])
        precondition(book.notes.isEmpty && book.dirty.isEmpty && book.uploads.isEmpty)
        try book.save(note)
        try book.reconcile([])
        precondition(book.notes[note.id] != nil && book.dirty.contains(note.id))

        let previousCover = String(repeating: "a", count: 64)
        let replacementCover = String(repeating: "b", count: 64)
        var withCover = result
        withCover.cover = previousCover
        var photos = Notebook()
        try photos.reconcile([withCover])
        photos.uploads[withCover.id] = [Notebook.removeCover]
        photos = try JSONDecoder().decode(Notebook.self, from: JSONEncoder().encode(photos))
        try photos.reconcile([withCover])
        photos.acknowledgeCoverChange(replacementCover, for: withCover.id)
        precondition(photos.cover(for: photos.notes[withCover.id]!) == nil)
        photos.uploads[withCover.id]?.append(replacementCover)
        photos.acknowledgeCoverChange(Notebook.removeCover, for: withCover.id)
        precondition(photos.notes[withCover.id]?.cover == nil)
        precondition(photos.cover(for: photos.notes[withCover.id]!) == replacementCover)
        photos.acknowledgeCoverChange(replacementCover, for: withCover.id)
        precondition(photos.notes[withCover.id]?.cover == replacementCover && photos.uploads.isEmpty)

        let users = try JSONDecoder().decode(Directory.self, from: Data(
            #"{"me":"owner","users":[{"id":"owner","name":"Owner"},{"id":"second","name":"Second"}]}"#.utf8))
        precondition(users.others.map(\.id) == ["second"])
        var shared = Note(title: "Groceries", rev: result.rev, mine: false, ownerName: "Second")
        try book.reconcile([shared])
        precondition(book.notes[shared.id]?.sharingLabel == "Shared by Second")
        shared.body = "Offline edit"
        shared.state = "trash"
        try book.save(shared)
        var remote = shared
        remote.state = "active"
        remote.body = ""
        try book.reconcile([remote])
        precondition(book.notes[shared.id]?.state == "active")
        book.uploads[shared.id] = [result.rev]
        try book.reconcile([])
        precondition(book.notes[shared.id] == nil && book.uploads[shared.id] == nil)
        precondition(!book.dirty.contains(shared.id))
        var bad = result
        bad.id = "../bad"
        do { try book.reconcile([bad]); fatalError("Invalid ID accepted") }
        catch NotebookError.invalid {}
        var pinned = Note(title: "Pinned", pinned: true)
        try book.save(pinned)
        precondition(book.visible().first?.id == pinned.id)
        pinned.state = "trash"
        try book.save(pinned)
        precondition(book.visible("trash", query: "PIN").count == 1)

        precondition(Markdown.scale("  * [x] 1 1/2 cups\n½ tsp\n⅓ oz\n1–2\n2/0 cups\n", by: 2)
                     == "  * [x] 3 cups\n1 tsp\n0.667 oz\n1–2\n2/0 cups\n")
        precondition(Markdown.format("  - [ ] Bread", .bullet) == "  - Bread")
        precondition(Markdown.toggle("  * [X] Milk") == "  * [ ] Milk")
        precondition(Markdown.clearChecked("Heading\n- [x] Done\n  * [X] Done too\n  - [ ] Keep\n- Ordinary bullet\n")
                     == "Heading\n  - [ ] Keep\n- Ordinary bullet\n")
        precondition(Markdown.clearChecked("- [x]") == "")
        precondition(Markdown.format("- item", .checklist) == "- [ ] item")
        precondition(Markdown.groups(Markdown.link, "[Test](https://example.org)")?[1] == "Test")
        let pairing = try Pairing(address: "https://notebook.example:8443/", token: "test")
        precondition(pairing.origin.appendingPathComponent("notes").path == "/api/notes")
        for invalid in ["http://example.org", "https://user@example.org", "https://example.org/path"] {
            do { _ = try Pairing(address: invalid, token: "test"); fatalError("Invalid origin accepted") }
            catch NotebookError.invalid {}
        }
        let legacy = Data(#"{"origin":"https://notes.example.com/api","key":"test","account":"owner"}"#.utf8)
        let oldPairing = try JSONDecoder().decode(Pairing.self, from: legacy)
        precondition(oldPairing.accessID == nil && oldPairing.accessSecret == nil)
        let protected = try Pairing(address: "https://notes.example.com", token: "test",
                                    accessID: " client-id ", accessSecret: " client-secret ")
        let stored = try JSONDecoder().decode(Pairing.self, from: JSONEncoder().encode(protected))
        precondition(stored.accessID == "client-id" && stored.accessSecret == "client-secret")
        try protected.checkAddressChange(from: pairing)
        do {
            _ = try Pairing(address: "https://notes.example.com", token: "test", accessID: "client-id")
            fatalError("Incomplete service token accepted")
        } catch CloudflareError.invalidCredentials {}
        do {
            let other = try Pairing(address: "https://elsewhere.example.com", token: "another-key")
            try other.checkAddressChange(from: protected)
            fatalError("Address change with a different key accepted")
        } catch CloudflareError.addressChange {}

        func response(_ code: Int, _ headers: [String: String]) -> CloudflareError? {
            let response = HTTPURLResponse(url: protected.origin, statusCode: code,
                                           httpVersion: nil, headerFields: headers)!
            return CloudflareError.responseError(response)
        }
        precondition(response(401, ["Content-Type": "text/html; charset=utf-8"]) == .refused)
        precondition(response(403, ["Content-Type": "text/html"]) == .refused)
        precondition(response(502, ["Content-Type": "text/html"]) == .unreachable)
        precondition(response(401, ["Content-Type": "application/json"]) == nil)
        precondition(response(503, ["Content-Type": "application/json"]) == nil)
        precondition(response(302, ["Location": "//example.cloudflareaccess.com/cdn-cgi/access/login"]) == .refused)
        precondition(response(302, ["Location": "https://example.cloudflareaccess.com.example.com/"]) == nil)
        print("Notebook storage, conflicts, editing and pairing checks passed")
    }
}
