import CryptoKit
import Foundation
import Security

struct Pairing: Codable {
    let origin: URL
    let key: String
    var account: String?

    init(address: String, token: String) throws {
        let input = address.trimmingCharacters(in: .whitespacesAndNewlines)
        let trimmed = token.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let parts = URLComponents(string: input), parts.scheme == "https",
              let host = parts.host, !host.isEmpty, parts.user == nil, parts.password == nil,
              ["", "/"].contains(parts.path), parts.query == nil, parts.fragment == nil,
              let url = parts.url, !trimmed.isEmpty, trimmed.utf8.allSatisfy({ (33...126).contains($0) })
        else { throw NotebookError.invalid }
        origin = url.appendingPathComponent("api")
        key = trimmed
    }

    private static var query: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: "LaserNotes",
         kSecAttrAccount as String: "pairing"]
    }

    static func load() throws -> Pairing? {
        var query = Self.query
        query[kSecReturnData as String] = true
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data else { throw NotebookError.unavailable }
        return try JSONDecoder().decode(Self.self, from: data)
    }

    func save() throws {
        if let old = try Self.load() {
            guard old.origin == origin else { throw NotebookError.invalid }
            guard (old.account ?? "owner") == (account ?? "owner") else { throw NotebookError.wrongAccount }
        }
        let attributes: [String: Any] = [
            kSecValueData as String: try JSONEncoder().encode(self),
            kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        ]
        let status = SecItemUpdate(Self.query as CFDictionary, attributes as CFDictionary)
        if status == errSecItemNotFound {
            let item = Self.query.merging(attributes) { _, new in new }
            guard SecItemAdd(item as CFDictionary, nil) == errSecSuccess else { throw NotebookError.unavailable }
        } else if status != errSecSuccess { throw NotebookError.unavailable }
    }
}

private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

struct ServerUser: Codable, Identifiable {
    let id: String
    let name: String
}

struct Directory: Decodable {
    let me: String
    let users: [ServerUser]
    var others: [ServerUser] { users.filter { $0.id != me } }
}

struct API {
    let pairing: Pairing
    private static let session = URLSession(configuration: .ephemeral, delegate: NoRedirect(), delegateQueue: nil)

    func request(_ path: String, post: Data? = nil, limit: Int = 32 << 20) async throws -> Data {
        var request = URLRequest(url: pairing.origin.appendingPathComponent(path), timeoutInterval: 20)
        request.cachePolicy = .reloadIgnoringLocalCacheData
        request.setValue("Bearer " + pairing.key, forHTTPHeaderField: "Authorization")
        if let account = pairing.account {
            request.setValue(account, forHTTPHeaderField: "X-Laser-User")
        }
        if let post {
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = post
        }
        let (bytes, response) = try await Self.session.bytes(for: request)
        guard let http = response as? HTTPURLResponse else { throw NotebookError.invalid }
        switch http.statusCode {
        case 200: break
        case 401: throw NotebookError.unauthorized
        case 404 where path == "users": throw NotebookError.legacyServer
        case 409: throw NotebookError.stale
        default: throw NotebookError.unavailable
        }
        guard response.expectedContentLength <= limit else { throw NotebookError.tooLong }
        var data = Data()
        for try await byte in bytes {
            guard data.count < limit else { throw NotebookError.tooLong }
            data.append(byte)
        }
        return data
    }

    func directory() async throws -> Directory {
        try JSONDecoder().decode(Directory.self, from: await request("users"))
    }

    func share(id: String, user: String, enabled: Bool) async throws -> Note {
        struct Change: Encodable { let user: String; let enabled: Bool }
        let body = try JSONEncoder().encode(Change(user: user, enabled: enabled))
        let note = try JSONDecoder().decode(Note.self, from: await request("shares/" + id, post: body))
        try note.validate()
        guard note.id == id, note.mine == true else { throw NotebookError.invalid }
        return note
    }

    func notes() async throws -> [Note] {
        try JSONDecoder().decode([Note].self, from: await request("notes"))
    }

    func send(_ note: Note) async throws -> Note {
        let result = try await request("notes", post: JSONEncoder().encode(note))
        return try JSONDecoder().decode(Note.self, from: result)
    }

    func deleteCover(_ id: String) async throws {
        _ = try await request("photos/" + id, post: JSONEncoder().encode(["removeCover": true]))
    }

    func upload(_ id: String, hash: String) async throws {
        let data = try Data(contentsOf: Photos.file(hash))
        let encoder = JSONEncoder()
        encoder.outputFormatting = .withoutEscapingSlashes
        let result = try await request("photos/" + id, post: encoder.encode(["data": data]))
        guard try JSONDecoder().decode([String: String].self, from: result)["id"] == hash
        else { throw NotebookError.invalid }
    }
}

enum Photos {
    static func file(_ hash: String) throws -> URL {
        guard Note.isHash(hash) else { throw NotebookError.invalid }
        let manager = FileManager.default
        var folder = try manager.url(for: .applicationSupportDirectory, in: .userDomainMask,
                                     appropriateFor: nil, create: true).appendingPathComponent("Photos")
        try manager.createDirectory(at: folder, withIntermediateDirectories: true)
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try folder.setResourceValues(values)
        return folder.appendingPathComponent(hash)
    }

    static func store(_ data: Data, expected: String? = nil) throws -> String {
        guard data.count <= Rules.photoBytes else { throw NotebookError.tooLong }
        let hash = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        guard expected == nil || hash == expected else { throw NotebookError.invalid }
        try data.write(to: file(hash), options: [.atomic, .completeFileProtection])
        return hash
    }
}
