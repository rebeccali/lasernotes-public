import BackgroundTasks
import SwiftUI

@main
struct LaserNotesApp: App {
    @StateObject private var library = Library()
    @Environment(\.scenePhase) private var phase
    private let refresh = "org.gbre.lasernotes.refresh"

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(library)
                .tint(Solarized.swiftAccent)
                .onOpenURL { url in
                    guard url.scheme == "lasernotes" else { return }
                    library.reload()
                    switch url.host {
                    case "pair": Task { await library.openInvite(url) }
                    case "note":
                        let id = url.lastPathComponent
                        if library.book.notes[id] != nil { library.selection = id }
                    case "new": library.create(list: url.path == "/list")
                    default: library.selection = nil
                    }
                }
        }
        .onChange(of: phase, initial: true) { _, next in
            if next == .active {
                library.reload()
                Task { await library.sync() }
            } else if next == .background {
                schedule()
            }
        }
        .backgroundTask(.appRefresh(refresh)) {
            await schedule()
            await library.reload()
            await library.sync()
        }
    }

    private func schedule() {
        let request = BGAppRefreshTaskRequest(identifier: refresh)
        request.earliestBeginDate = Date(timeIntervalSinceNow: 900)
        try? BGTaskScheduler.shared.submit(request)
    }
}
