import AppKit
import CryptoKit
import ServiceManagement
import WebKit

// MARK: - Bài đang phát

struct Track: Equatable {
    var title = ""
    var artist = ""
    var album = ""
    var playing = false
    var position = 0.0
    var duration = 0.0
    var artworkURL = ""
    var limited = false // trình duyệt chưa cho đọc trạng thái phát

    var key: String { title + "\u{1}" + artist + "\u{1}" + album }
}

enum Player: String, CaseIterable {
    case spotify = "com.spotify.client"
    case music = "com.apple.Music"
    case chrome = "com.google.Chrome"
    case safari = "com.apple.Safari"
    case edge = "com.microsoft.edgemac"
    case brave = "com.brave.Browser"
    case arc = "company.thebrowser.Browser"

    /// Tên nguồn lưu trong cài đặt; mọi trình duyệt đều là "youtube".
    var source: String {
        switch self {
        case .spotify: return "spotify"
        case .music: return "music"
        default: return "youtube"
        }
    }

    var isBrowser: Bool { source == "youtube" }

    var notification: Notification.Name? {
        switch self {
        case .spotify: return Notification.Name("com.spotify.client.PlaybackStateChanged")
        case .music: return Notification.Name("com.apple.Music.playerInfo")
        default: return nil
        }
    }

    var isRunning: Bool {
        !NSRunningApplication.runningApplications(withBundleIdentifier: rawValue).isEmpty
    }

    /// Chỉ gọi khi app đang mở, nếu không AppleScript sẽ tự bật app lên.
    func run(_ body: String) -> NSAppleEventDescriptor? {
        guard isRunning else { return nil }
        let source = """
        with timeout of 3 seconds
        tell application id "\(rawValue)"
        \(body)
        end tell
        end timeout
        """
        var error: NSDictionary?
        let result = NSAppleScript(source: source)?.executeAndReturnError(&error)
        if let error = error {
            NSLog("Quay: AppleScript %@: %@", rawValue, error)
            return nil
        }
        return result
    }

    // MARK: YouTube trong trình duyệt

    /// Chạy JavaScript trong từng tab YouTube. Mã JS không được chứa dấu nháy kép.
    private func eachYouTubeTab(_ javascript: String) -> NSAppleEventDescriptor? {
        let safari = self == .safari
        return run("""
        set found to {}
        repeat with w in windows
        repeat with t in tabs of w
        try
        set u to URL of t
        if u contains "youtube.com/watch" or u contains "music.youtube.com" then
        set js to ""
        try
        set js to (\(safari ? "do JavaScript \"\(javascript)\" in t" : "execute t javascript \"\(javascript)\"")) as text
        end try
        set end of found to {u, \(safari ? "name" : "title") of t, js}
        end if
        end try
        end repeat
        end repeat
        return found
        """)
    }

    private func fetchYouTube() -> Track? {
        let javascript = """
        (()=>{const a=[...document.querySelectorAll('video')],v=a.find(x=>x.duration>0)||a[0];if(!v)return '{}';\
        const m=navigator.mediaSession.metadata;return JSON.stringify({title:m?m.title:'',artist:m?m.artist:'',\
        art:m&&m.artwork.length?m.artwork[m.artwork.length-1].src:'',playing:!v.paused&&!v.ended,\
        position:v.currentTime,duration:v.duration})})()
        """
        guard let list = eachYouTubeTab(javascript), list.numberOfItems > 0 else { return nil }
        var tracks: [Track] = []
        for index in 1...list.numberOfItems {
            guard let tab = list.atIndex(index), let address = tab.atIndex(1)?.stringValue,
                  let page = URLComponents(string: address) else { continue }
            let video = page.queryItems?.first { $0.name == "v" }?.value ?? ""
            let isMusic = page.host == "music.youtube.com"
            let raw = tab.atIndex(3)?.stringValue ?? ""
            let info = (try? JSONSerialization.jsonObject(with: Data(raw.utf8))) as? [String: Any]

            var track = Track()
            track.album = video
            track.title = info?["title"] as? String ?? ""
            track.artist = info?["artist"] as? String ?? ""
            if track.title.isEmpty && !video.isEmpty {
                track.title = (tab.atIndex(2)?.stringValue ?? "")
                    .replacingOccurrences(of: #"^\(\d+\+?\) "#, with: "", options: .regularExpression)
                    .replacingOccurrences(of: #" [-|–] YouTube( Music)?$"#, with: "", options: .regularExpression)
                track.artist = "YouTube"
            }
            track.limited = info == nil
            // Chưa có quyền đọc trang thì coi tab đang mở là đang phát.
            track.playing = info.map { $0["playing"] as? Bool ?? false } ?? true
            track.position = info?["position"] as? Double ?? 0
            track.duration = info?["duration"] as? Double ?? 0
            track.artworkURL = info?["art"] as? String ?? ""
            if !isMusic && !video.isEmpty { track.artworkURL = "https://i.ytimg.com/vi/\(video)/maxresdefault.jpg" }
            if !track.title.isEmpty { tracks.append(track) }
        }
        return tracks.first { $0.playing && !$0.limited } ?? tracks.first { $0.playing } ?? tracks.first
    }

    func control(_ command: String, track: Track) {
        guard isBrowser else { _ = run(command); return }
        let action: String
        switch command {
        case "playpause": action = "v.paused?v.play():v.pause()"
        case "next track": action = "document.querySelector('.ytp-next-button,ytmusic-player-bar .next-button').click()"
        default: action = "document.querySelector('ytmusic-player-bar .previous-button,.ytp-prev-button').click()"
        }
        // Chỉ tác động đúng tab đang hiện trên đĩa.
        let video = track.album.filter { $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" }
        _ = eachYouTubeTab("""
        (()=>{const a=[...document.querySelectorAll('video')],v=a.find(x=>x.duration>0)||a[0];\
        if(v&&location.href.includes('\(video)')){\(action)}return ''})()
        """)
    }

    // MARK: Spotify và Apple Music

    func fetch() -> Track? {
        if isBrowser { return fetchYouTube() }
        let art = self == .spotify ? "artwork url of t" : "\"\""
        // Trả về list thay vì chuỗi để số thập phân không lệ thuộc ngôn ngữ máy.
        let body = """
        if player state is stopped then return {}
        set t to current track
        return {name of t, artist of t, album of t, (player state is playing), player position, duration of t, \(art)}
        """
        guard let list = run(body), list.numberOfItems >= 7 else { return nil }
        func text(_ index: Int) -> String { list.atIndex(index)?.stringValue ?? "" }
        var track = Track()
        track.title = text(1)
        track.artist = text(2)
        track.album = text(3)
        track.playing = list.atIndex(4)?.booleanValue ?? false
        track.position = list.atIndex(5)?.doubleValue ?? 0
        track.duration = list.atIndex(6)?.doubleValue ?? 0
        if self == .spotify { track.duration /= 1000 } // Spotify trả mili giây
        track.artworkURL = text(7)
        return track.title.isEmpty ? nil : track
    }
}

// MARK: - Cửa sổ nằm dưới icon desktop

@MainActor
final class DesktopWindow: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
    let window: NSWindow
    let screen: NSScreen
    private let web: WKWebView
    private let container: NSView
    private var ready = false
    private var pending: [String] = []

    init(screen: NSScreen) {
        window = NSWindow(contentRect: screen.frame, styleMask: .borderless, backing: .buffered, defer: false)
        self.screen = screen
        container = NSView(frame: NSRect(origin: .zero, size: screen.frame.size))
        let configuration = WKWebViewConfiguration()
        configuration.preferences.inactiveSchedulingPolicy = .none
        web = WKWebView(frame: NSRect(origin: .zero, size: screen.frame.size), configuration: configuration)
        super.init()

        configuration.userContentController.add(self, name: "quay")
        web.setValue(false, forKey: "drawsBackground") // để thấy wallpaper phía sau
        web.autoresizingMask = [.width, .height]
        web.navigationDelegate = self

        window.isReleasedWhenClosed = false
        window.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopIconWindow)) - 1)
        window.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
        window.ignoresMouseEvents = true
        window.isOpaque = false
        window.backgroundColor = .clear
        window.hasShadow = false
        container.wantsLayer = true
        container.layer?.contentsGravity = .resize
        container.addSubview(web)
        window.contentView = container
        keepRendered()
        window.setFrame(screen.frame, display: true)
        window.orderFront(nil)
        load()
    }

    /// WebKit bỏ hình khi cửa sổ bị che, nên lúc quay lại desktop sẽ trống một nhịp.
    /// Tắt việc đó đi; Quay tự dừng chuyển động khi bị che nên không tốn thêm pin.
    private func keepRendered() {
        let selector = NSSelectorFromString("_setWindowOcclusionDetectionEnabled:")
        guard web.responds(to: selector), let method = web.method(for: selector) else { return }
        typealias Setter = @convention(c) (AnyObject, Selector, Bool) -> Void
        unsafeBitCast(method, to: Setter.self)(web, selector, false)
    }

    /// Ảnh tĩnh nằm sau trang web, hiện ngay nếu trang chưa kịp vẽ lại.
    func setBackstop(_ image: CGImage?) { container.layer?.contents = image }

    func snapshot(_ completion: @escaping (CGImage?) -> Void) {
        guard ready else { return completion(nil) }
        web.takeSnapshot(with: nil) { image, error in
            if let error = error { NSLog("Quay: snapshot %@", error.localizedDescription) }
            completion(image?.cgImage(forProposedRect: nil, context: nil, hints: nil))
        }
    }

    private func load() {
        guard let url = Bundle.main.url(forResource: "scene", withExtension: "html") else { return }
        web.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
    }

    var onReload: (() -> Void)?

    func call(_ function: String, _ argument: Any) {
        // Bọc trong mảng để chuỗi và số đơn lẻ cũng mã hoá JSON được.
        guard let data = try? JSONSerialization.data(withJSONObject: [argument]),
              let json = String(data: data, encoding: .utf8) else { return }
        let script = "quay.\(function)(...\(json))"
        if ready { web.evaluateJavaScript(script, completionHandler: nil) } else { pending.append(script) }
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        ready = true
        pending.forEach { web.evaluateJavaScript($0, completionHandler: nil) }
        pending = []
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        ready = false
        pending = []
        load()
        onReload?()
    }

    func close() {
        web.configuration.userContentController.removeScriptMessageHandler(forName: "quay")
        window.close()
    }
}

// MARK: - Cập nhật từ GitHub Releases

struct Update: Decodable {
    let build: Int
    let sha256: String

    private static let releases = "https://github.com/nnghiavo911-cyber/quay-app/releases"

    static var currentBuild: Int {
        Int(Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "") ?? 0
    }

    static func latest() async throws -> Update {
        var request = URLRequest(url: URL(string: releases + "/latest/download/latest.json")!)
        request.cachePolicy = .reloadIgnoringLocalCacheData
        let (data, response) = try await URLSession.shared.data(for: request)
        try check(response)
        return try JSONDecoder().decode(Update.self, from: data)
    }

    /// Tải, đối chiếu mã SHA-256, kiểm tra chữ ký rồi mới thay app đang cài.
    func install() async throws {
        let url = URL(string: Update.releases + "/download/build-\(build)/Quay-app.zip")!
        let (zip, response) = try await URLSession.shared.download(from: url)
        try Update.check(response)
        let digest = SHA256.hash(data: try Data(contentsOf: zip)).map { String(format: "%02x", $0) }.joined()
        guard digest == sha256.lowercased() else { throw Failure("The download does not match the published checksum.") }

        let manager = FileManager.default
        let installed = Bundle.main.bundleURL
        let folder = try manager.url(for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: installed, create: true)
        defer { try? manager.removeItem(at: folder) }
        try Update.run("/usr/bin/ditto", "-x", "-k", zip.path, folder.path)
        let fresh = folder.appendingPathComponent("Quay.app")
        try Update.run("/usr/bin/codesign", "--verify", "--deep", "--strict", fresh.path)
        guard let bundle = Bundle(url: fresh), bundle.bundleIdentifier == Bundle.main.bundleIdentifier,
              bundle.object(forInfoDictionaryKey: "CFBundleVersion") as? String == String(build) else {
            throw Failure("The download is not the expected version of Quay.")
        }
        NSLog("Quay: build %d verified, replacing %@", build, installed.path)
        do {
            _ = try manager.replaceItemAt(installed, withItemAt: fresh)
        } catch {
            NSLog("Quay: replace failed, moving instead: %@", String(describing: error))
            let old = folder.appendingPathComponent("Old.app")
            try manager.moveItem(at: installed, to: old)
            do { try manager.moveItem(at: fresh, to: installed) } catch {
                try? manager.moveItem(at: old, to: installed) // trả bản cũ về nếu không thay được
                throw error
            }
        }
    }

    /// Chờ bản cũ thoát hẳn rồi mở bản mới.
    static func relaunchAfterQuit() throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sh")
        process.arguments = ["-c", "while kill -0 \"$1\" 2>/dev/null; do sleep 0.2; done; open \"$2\"", "sh",
                             String(ProcessInfo.processInfo.processIdentifier), Bundle.main.bundlePath]
        try process.run()
    }

    private static func check(_ response: URLResponse) throws {
        guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw Failure("GitHub did not return the update.") }
    }

    private static func run(_ tool: String, _ arguments: String...) throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: tool)
        process.arguments = arguments
        try process.run()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { throw Failure("The update could not be unpacked or verified.") }
    }

    struct Failure: LocalizedError {
        let errorDescription: String?
        init(_ text: String) { errorDescription = text }
    }
}

// MARK: - App

@main
@MainActor
final class QuayApp: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private static var shared: QuayApp?

    static func main() {
        let app = NSApplication.shared
        let delegate = QuayApp()
        shared = delegate
        app.delegate = delegate
        app.setActivationPolicy(.accessory)
        app.run()
    }

    private let scenes = [("wood", "Walnut"), ("tile", "Encaustic Tile"), ("clear", "Clear")]
    private let sizes = [(0.8, "Small"), (1.0, "Medium"), (1.08, "Large")]
    private let store = UserDefaults.standard
    private var statusItem: NSStatusItem?
    private var windows: [String: DesktopWindow] = [:]
    private var track = Track()
    private var player: Player?
    private var artwork = ""
    private var artworkTask: Task<Void, Never>?
    private var timer: Timer?
    private var editingColor = "color1"
    private var available: Update?
    private var updating = false
    private var updateTimer: Timer?
    private var wallpaperFiles: [String: URL] = [:]

    private var lyricsFolder: URL {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Music/Quay Lyrics", isDirectory: true)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        store.register(defaults: ["scene": "wood", "backdrop": "scene", "color1": "#b5121b", "color2": "#060203", "lyrics": true, "size": 1.0, "matchWallpaper": false, "hidden": [String](), "source": "auto"])

        let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.image = NSImage(systemSymbolName: "record.circle", accessibilityDescription: "Quay")
        let menu = NSMenu()
        menu.delegate = self
        item.menu = menu
        statusItem = item

        for name in Player.allCases.compactMap(\.notification) {
            DistributedNotificationCenter.default().addObserver(
                self, selector: #selector(playerChanged), name: name, object: nil,
                suspensionBehavior: .deliverImmediately)
        }
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(screensChanged),
                           name: NSApplication.didChangeScreenParametersNotification, object: nil)
        center.addObserver(self, selector: #selector(occlusionChanged),
                           name: NSWindow.didChangeOcclusionStateNotification, object: nil)
        for name in [NSWorkspace.didLaunchApplicationNotification, NSWorkspace.didTerminateApplicationNotification] {
            NSWorkspace.shared.notificationCenter.addObserver(
                self, selector: #selector(playerChanged), name: name, object: nil)
        }

        NSWorkspace.shared.notificationCenter.addObserver(
            self, selector: #selector(spaceChanged), name: NSWorkspace.activeSpaceDidChangeNotification, object: nil)

        rebuildWindows()
        refresh()
        checkQuietly()
        updateTimer = Timer.scheduledTimer(timeInterval: 24 * 3600, target: self, selector: #selector(checkQuietly), userInfo: nil, repeats: true)
        if CommandLine.arguments.contains("--install-update") { installLatest(asking: false) }
        // YouTube không tự báo khi đổi bài nên phải hỏi định kỳ, chỉ khi desktop đang hiện.
        timer = Timer.scheduledTimer(timeInterval: 2, target: self, selector: #selector(poll), userInfo: nil, repeats: true)
        timer?.tolerance = 0.5
    }

    // MARK: Màn hình

    private func id(of screen: NSScreen) -> String { screen.localizedName }

    @objc private func screensChanged() { rebuildWindows() }

    private func rebuildWindows() {
        windows.values.forEach { $0.close() }
        windows = [:]
        if !scenes.contains(where: { $0.0 == store.string(forKey: "scene") }) { store.set("wood", forKey: "scene") }
        let hidden = store.stringArray(forKey: "hidden") ?? []
        for (index, screen) in NSScreen.screens.enumerated() where !hidden.contains(id(of: screen)) {
            let window = DesktopWindow(screen: screen)
            window.onReload = { [weak self, weak window] in
                if let window = window { self?.sendAll(to: window) }
            }
            windows["\(index)-\(id(of: screen))"] = window
            sendAll(to: window)
        }
        scheduleSnapshot()
    }

    private func sendAll(to window: DesktopWindow) {
        window.call("config", configuration)
        window.call("track", payload)
        window.call("art", artwork)
        window.call("lyrics", lyrics())
    }

    private var configuration: [String: Any] {
        ["scene": store.string(forKey: "scene") ?? "wood", "bg": backdrop.id, "c1": backdrop.top, "c2": backdrop.bottom,
         "lyrics": store.bool(forKey: "lyrics"), "size": store.double(forKey: "size")]
    }

    private let gradients = [
        ("crimson", "Crimson", "#b5121b", "#060203"), ("midnight", "Midnight", "#3a3fc4", "#05060f"),
        ("ember", "Ember", "#e0602a", "#1a0712"), ("forest", "Forest", "#2f7d5b", "#04100c"),
        ("mist", "Mist", "#ffffff", "#c3c8d4"),
    ]

    /// Nền đang chọn và hai màu gradient. Theme Clear không có cảnh nền riêng nên mặc định là Crimson.
    private var backdrop: (id: String, top: String, bottom: String) {
        let id = store.string(forKey: "backdrop") ?? "scene"
        if let preset = gradients.first(where: { $0.0 == id }) { return (id, preset.2, preset.3) }
        if id == "custom" {
            return (id, store.string(forKey: "color1") ?? "#b5121b", store.string(forKey: "color2") ?? "#060203")
        }
        return (id, gradients[0].2, gradients[0].3)
    }

    private var payload: [String: Any] {
        ["title": track.title, "artist": track.artist, "playing": track.playing,
         "position": track.position, "duration": track.duration]
    }

    private func broadcast(_ function: String, _ argument: Any) {
        windows.values.forEach { $0.call(function, argument) }
        if function == "config" || function == "art" { scheduleSnapshot() }
    }

    // MARK: Hình nền và màn hình khóa

    private var wallpaperFolder: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Quay/Wallpaper", isDirectory: true)
    }

    private var matching: Bool { store.bool(forKey: "matchWallpaper") && backdrop.id != "wallpaper" }

    private func scheduleSnapshot() {
        NSObject.cancelPreviousPerformRequests(withTarget: self, selector: #selector(takeSnapshots), object: nil)
        perform(#selector(takeSnapshots), with: nil, afterDelay: 2) // đợi ảnh tải xong và cần đĩa hạ xuống
    }

    @objc private func takeSnapshots() {
        for (key, window) in windows {
            // Dùng wallpaper của người dùng thì nền phải trong suốt, không đặt ảnh tĩnh phía sau.
            guard backdrop.id != "wallpaper" else { window.setBackstop(nil); continue }
            window.snapshot { [weak self, weak window] image in
                guard let self = self, let window = window, let image = image,
                      self.backdrop.id != "wallpaper" else { return }
                window.setBackstop(image)
                if self.matching { self.saveWallpaper(image, key: key, screen: window.screen) }
            }
        }
    }

    private func saveWallpaper(_ image: CGImage, key: String, screen: NSScreen) {
        let manager = FileManager.default
        try? manager.createDirectory(at: wallpaperFolder, withIntermediateDirectories: true)
        rememberOriginal(screen)
        let prefix = key.map { $0.isLetter || $0.isNumber ? String($0) : "_" }.joined()
        // macOS giữ bản cũ nếu tên file không đổi, nên mỗi lần dùng một tên mới.
        let file = wallpaperFolder.appendingPathComponent("\(prefix)-\(Int(Date().timeIntervalSince1970)).jpg")
        guard let data = NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: 0.92]),
              (try? data.write(to: file)) != nil else { return }
        let old = wallpaperFiles[key]
        wallpaperFiles[key] = file
        applyWallpaper(file, to: screen)
        for name in (try? manager.contentsOfDirectory(atPath: wallpaperFolder.path)) ?? []
        where name.hasPrefix(prefix + "-") && name != file.lastPathComponent && name != old?.lastPathComponent {
            try? manager.removeItem(at: wallpaperFolder.appendingPathComponent(name))
        }
    }

    private func applyWallpaper(_ file: URL, to screen: NSScreen) {
        do {
            try NSWorkspace.shared.setDesktopImageURL(file, for: screen, options: [
                .imageScaling: NSImageScaling.scaleProportionallyUpOrDown.rawValue, .allowClipping: true,
            ])
        } catch { NSLog("Quay: wallpaper %@", error.localizedDescription) }
    }

    private func rememberOriginal(_ screen: NSScreen) {
        guard let current = NSWorkspace.shared.desktopImageURL(for: screen),
              !current.path.hasPrefix(wallpaperFolder.path) else { return }
        var originals = store.dictionary(forKey: "originalWallpapers") as? [String: String] ?? [:]
        originals[id(of: screen)] = current.path
        store.set(originals, forKey: "originalWallpapers")
    }

    private func restoreWallpaper() {
        let originals = store.dictionary(forKey: "originalWallpapers") as? [String: String] ?? [:]
        for screen in NSScreen.screens {
            guard let path = originals[id(of: screen)],
                  let current = NSWorkspace.shared.desktopImageURL(for: screen),
                  current.path.hasPrefix(wallpaperFolder.path) else { continue }
            try? NSWorkspace.shared.setDesktopImageURL(URL(fileURLWithPath: path), for: screen, options: [:])
        }
    }

    /// Hình nền macOS đặt riêng cho từng Space, nên đặt lại khi sang Space khác.
    @objc private func spaceChanged() {
        guard matching else { return }
        for (key, window) in windows {
            guard let file = wallpaperFiles[key],
                  NSWorkspace.shared.desktopImageURL(for: window.screen)?.path != file.path else { continue }
            applyWallpaper(file, to: window.screen)
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        if store.bool(forKey: "matchWallpaper") { restoreWallpaper() }
    }

    @objc private func toggleWallpaper() {
        if store.bool(forKey: "matchWallpaper") {
            store.set(false, forKey: "matchWallpaper")
            restoreWallpaper()
            return
        }
        let alert = NSAlert()
        alert.messageText = "Match your wallpaper and Lock Screen to Quay?"
        alert.informativeText = """
        Quay will set a still picture of the current theme as your Mac wallpaper, and update it when the song changes. \
        The song title and cover will also be visible on the Lock Screen.

        Turning this off or quitting Quay brings back your previous picture. \
        If you use a moving or dynamic wallpaper, you may need to choose it again in System Settings.
        """
        alert.addButton(withTitle: "Match")
        alert.addButton(withTitle: "Cancel")
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        store.set(true, forKey: "matchWallpaper")
        takeSnapshots()
    }

    @objc private func occlusionChanged(_ notification: Notification) {
        for window in windows.values {
            window.call("active", window.window.occlusionState.contains(.visible))
        }
        playerChanged(notification)
    }

    // MARK: Trình phát

    @objc private func playerChanged(_ notification: Notification) {
        // Đợi một nhịp để trình phát cập nhật xong vị trí và ảnh bìa.
        NSObject.cancelPreviousPerformRequests(withTarget: self, selector: #selector(refresh), object: nil)
        perform(#selector(refresh), with: nil, afterDelay: 0.25)
    }

    /// Các trình phát thuộc nguồn nhạc người dùng đã chọn.
    private var players: [Player] {
        let source = store.string(forKey: "source") ?? "auto"
        return Player.allCases.filter { source == "auto" || $0.source == source }
    }

    @objc private func poll() {
        let visible = windows.values.contains { $0.window.occlusionState.contains(.visible) }
        let browsing = players.contains { $0.isBrowser && $0.isRunning }
        if visible && (track.playing || browsing) { refresh() }
    }

    @objc private func refresh() {
        var found: (Player, Track)?
        for candidate in players {
            guard let current = candidate.fetch() else { continue }
            if current.playing { found = (candidate, current); break }
            if found == nil || candidate == player { found = (candidate, current) }
        }
        let next = found?.1 ?? Track()
        let changed = next.key != track.key
        player = found?.0
        track = next
        broadcast("track", payload)
        if changed {
            broadcast("lyrics", lyrics())
            loadArtwork()
        }
    }

    private func loadArtwork() {
        artworkTask?.cancel()
        let current = track
        guard !current.title.isEmpty else { return setArtwork(nil) }

        if player == .music,
           let data = player?.run("return raw data of artwork 1 of current track")?.data, NSImage(data: data) != nil {
            return setArtwork(data)
        }
        artworkTask = Task { [weak self] in
            let data = await QuayApp.downloadArtwork(for: current)
            guard !Task.isCancelled, let self = self, self.track.key == current.key else { return }
            self.setArtwork(data)
        }
    }

    private nonisolated static func downloadArtwork(for track: Track) async -> Data? {
        var address = track.artworkURL
        if address.isEmpty { // Apple Music bản stream đôi khi không kèm ảnh: tra iTunes Search
            var query = URLComponents(string: "https://itunes.apple.com/search")
            query?.queryItems = [URLQueryItem(name: "term", value: "\(track.artist) \(track.title)"),
                                 URLQueryItem(name: "entity", value: "song"), URLQueryItem(name: "limit", value: "1")]
            if let url = query?.url, let (data, _) = try? await URLSession.shared.data(from: url),
               let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let first = (json["results"] as? [[String: Any]])?.first,
               let small = first["artworkUrl100"] as? String {
                address = small.replacingOccurrences(of: "100x100", with: "600x600")
            }
        }
        // Video cũ không có ảnh lớn thì dùng ảnh nhỏ.
        for candidate in [address, address.replacingOccurrences(of: "maxresdefault", with: "mqdefault")] {
            guard let url = URL(string: candidate), url.scheme == "https",
                  let (data, response) = try? await URLSession.shared.data(from: url),
                  (response as? HTTPURLResponse)?.statusCode == 200 else { continue }
            return data
        }
        return nil
    }

    private func setArtwork(_ data: Data?) {
        artwork = ""
        if let data = data, let image = NSBitmapImageRep(data: data),
           let jpeg = image.representation(using: .jpeg, properties: [.compressionFactor: 0.9]) {
            artwork = "data:image/jpeg;base64," + jpeg.base64EncodedString()
        }
        broadcast("art", artwork)
    }

    /// Đọc file "Nghệ sĩ - Tên bài.lrc" do người dùng tự bỏ vào thư mục.
    private func lyrics() -> String {
        guard !track.title.isEmpty else { return "" }
        let name = "\(track.artist) - \(track.title)"
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: ":", with: "_")
        let file = lyricsFolder.appendingPathComponent(name + ".lrc")
        return (try? String(contentsOf: file, encoding: .utf8)) ?? ""
    }

    // MARK: Cập nhật

    @objc private func checkQuietly() {
        Task {
            guard let latest = try? await Update.latest() else { return }
            available = latest.build > Update.currentBuild ? latest : nil
        }
    }

    @objc private func checkForUpdates() { installLatest(asking: true) }

    private func installLatest(asking: Bool) {
        guard !updating else { return }
        updating = true
        Task {
            defer { updating = false }
            do {
                let latest = try await Update.latest()
                NSLog("Quay: have build %d, latest is %d", Update.currentBuild, latest.build)
                guard latest.build > Update.currentBuild else {
                    available = nil
                    if asking { _ = ask("Quay is up to date", "You have build \(Update.currentBuild).", ["OK"]) }
                    return
                }
                available = latest
                if asking {
                    let detail = "You have build \(Update.currentBuild). Quay will download the update and reopen. macOS may ask again for permission to control your browser."
                    guard ask("Install Quay build \(latest.build)?", detail, ["Install and Reopen", "Not Now"]) else { return }
                }
                try await latest.install()
                try Update.relaunchAfterQuit()
                NSApp.terminate(nil)
            } catch {
                NSLog("Quay: update failed: %@", String(describing: error))
                if asking { _ = ask("Quay could not update", error.localizedDescription, ["OK"]) }
            }
        }
    }

    private func ask(_ title: String, _ detail: String, _ buttons: [String]) -> Bool {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = detail
        buttons.forEach { alert.addButton(withTitle: $0) }
        NSApp.activate(ignoringOtherApps: true)
        return alert.runModal() == .alertFirstButtonReturn
    }

    // MARK: Menu

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        let heading = track.title.isEmpty ? "Nothing playing" : "\(track.title) · \(track.artist)"
        menu.addItem(withTitle: heading, action: nil, keyEquivalent: "")
        if player != nil {
            add(to: menu, track.playing ? "Pause" : "Play", #selector(control), "playpause")
            add(to: menu, "Next", #selector(control), "next track")
            add(to: menu, "Previous", #selector(control), "previous track")
        }
        if track.limited { add(to: menu, "Sync Pause with YouTube…", #selector(explainYouTube), "") }
        let sourceMenu = NSMenu()
        for (id, name) in [("auto", "Automatic"), ("youtube", "YouTube / YouTube Music"), ("spotify", "Spotify"), ("music", "Apple Music")] {
            add(to: sourceMenu, name, #selector(pickSource), id, on: store.string(forKey: "source") == id)
        }
        attach(sourceMenu, "Music Source", to: menu)
        add(to: menu, "Open YouTube Music", #selector(openYouTube), "")
        menu.addItem(.separator())
        let themeMenu = NSMenu()
        for (id, name) in scenes { add(to: themeMenu, name, #selector(pickScene), id, on: store.string(forKey: "scene") == id) }
        attach(themeMenu, "Theme", to: menu)

        let sizeMenu = NSMenu()
        for (value, name) in sizes { add(to: sizeMenu, name, #selector(pickSize), value, on: store.double(forKey: "size") == value) }
        attach(sizeMenu, "Turntable Size", to: menu)

        let screenMenu = NSMenu()
        let hidden = store.stringArray(forKey: "hidden") ?? []
        for screen in NSScreen.screens {
            add(to: screenMenu, screen.localizedName, #selector(toggleScreen), id(of: screen), on: !hidden.contains(id(of: screen)))
        }
        attach(screenMenu, "Displays", to: menu)

        let backdropMenu = NSMenu()
        let chosen = backdrop.id
        add(to: backdropMenu, store.string(forKey: "scene") == "clear" ? "Theme Default" : "Theme Scene", #selector(pickBackdrop), "scene", on: chosen == "scene")
        add(to: backdropMenu, "My Wallpaper", #selector(pickBackdrop), "wallpaper", on: chosen == "wallpaper")
        backdropMenu.addItem(.separator())
        for preset in gradients { add(to: backdropMenu, preset.1, #selector(pickBackdrop), preset.0, on: chosen == preset.0) }
        backdropMenu.addItem(.separator())
        add(to: backdropMenu, "Custom Gradient", #selector(pickBackdrop), "custom", on: chosen == "custom")
        add(to: backdropMenu, "Choose Color 1…", #selector(editColor), "color1")
        add(to: backdropMenu, "Choose Color 2…", #selector(editColor), "color2")
        attach(backdropMenu, "Background", to: menu)
        add(to: menu, "Match Wallpaper & Lock Screen", #selector(toggleWallpaper), "", on: store.bool(forKey: "matchWallpaper"))
        add(to: menu, "Show Lyrics", #selector(toggle), "lyrics", on: store.bool(forKey: "lyrics"))
        add(to: menu, "Open Lyrics Folder (.lrc)", #selector(openLyrics), "")
        menu.addItem(.separator())
        add(to: menu, "Launch at Login", #selector(toggleLogin), "", on: SMAppService.mainApp.status == .enabled)
        let updateTitle = updating ? "Updating…" : available.map { "Update to Build \($0.build)…" } ?? "Check for Updates…"
        add(to: menu, updateTitle, #selector(checkForUpdates), "")
        menu.addItem(withTitle: "Quit Quay", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
    }

    private func add(to menu: NSMenu, _ title: String, _ action: Selector, _ value: Any, on: Bool = false) {
        let item = NSMenuItem(title: title, action: action, keyEquivalent: "")
        item.target = self
        item.representedObject = value
        item.state = on ? .on : .off
        menu.addItem(item)
    }

    private func attach(_ submenu: NSMenu, _ title: String, to menu: NSMenu) {
        let item = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        item.submenu = submenu
        menu.addItem(item)
    }

    @objc private func control(_ sender: NSMenuItem) {
        guard let command = sender.representedObject as? String else { return }
        player?.control(command, track: track)
        playerChanged(Notification(name: Notification.Name("quay.control")))
    }

    @objc private func pickSource(_ sender: NSMenuItem) {
        store.set(sender.representedObject as? String, forKey: "source")
        refresh()
    }

    @objc private func openYouTube() {
        if let url = URL(string: "https://music.youtube.com") { NSWorkspace.shared.open(url) }
    }

    @objc private func explainYouTube() {
        let alert = NSAlert()
        alert.messageText = "Let Quay see when YouTube is playing"
        alert.informativeText = """
        Chrome, Edge, Brave: View > Developer > Allow JavaScript from Apple Events.
        Safari: Settings > Developer > Allow JavaScript from Apple Events.

        This lets any app you have allowed to control your browser run code in web pages. \
        Quay only uses it on YouTube tabs. Without it the record still spins, but it will not stop when you pause.
        """
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
    }

    @objc private func pickScene(_ sender: NSMenuItem) {
        store.set(sender.representedObject as? String, forKey: "scene")
        broadcast("config", configuration)
    }

    @objc private func pickBackdrop(_ sender: NSMenuItem) {
        store.set(sender.representedObject as? String, forKey: "backdrop")
        if store.bool(forKey: "matchWallpaper") && backdrop.id == "wallpaper" { restoreWallpaper() }
        broadcast("config", configuration)
    }

    @objc private func editColor(_ sender: NSMenuItem) {
        guard let key = sender.representedObject as? String else { return }
        let current = backdrop // bắt đầu từ gradient đang thấy
        store.set(current.top, forKey: "color1")
        store.set(current.bottom, forKey: "color2")
        store.set("custom", forKey: "backdrop")
        editingColor = key
        let panel = NSColorPanel.shared
        panel.setTarget(nil) // không nhận sự kiện khi đang đặt màu ban đầu
        panel.showsAlpha = false
        panel.isContinuous = true
        panel.color = color(from: key == "color1" ? current.top : current.bottom)
        panel.setTarget(self)
        panel.setAction(#selector(colorChanged))
        NSApp.activate(ignoringOtherApps: true)
        panel.makeKeyAndOrderFront(nil)
        broadcast("config", configuration)
    }

    @objc private func colorChanged(_ sender: NSColorPanel) {
        guard let rgb = sender.color.usingColorSpace(.sRGB) else { return }
        let parts = [rgb.redComponent, rgb.greenComponent, rgb.blueComponent].map { Int((min(max($0, 0), 1) * 255).rounded()) }
        store.set(String(format: "#%02x%02x%02x", parts[0], parts[1], parts[2]), forKey: editingColor)
        broadcast("config", configuration)
    }

    private func color(from hex: String) -> NSColor {
        let value = Int(hex.dropFirst(), radix: 16) ?? 0
        return NSColor(srgbRed: CGFloat(value >> 16 & 255) / 255, green: CGFloat(value >> 8 & 255) / 255,
                       blue: CGFloat(value & 255) / 255, alpha: 1)
    }

    @objc private func pickSize(_ sender: NSMenuItem) {
        store.set(sender.representedObject as? Double ?? 1.0, forKey: "size")
        broadcast("config", configuration)
    }

    @objc private func toggle(_ sender: NSMenuItem) {
        guard let key = sender.representedObject as? String else { return }
        store.set(!store.bool(forKey: key), forKey: key)
        broadcast("config", configuration)
    }

    @objc private func toggleScreen(_ sender: NSMenuItem) {
        guard let name = sender.representedObject as? String else { return }
        var hidden = store.stringArray(forKey: "hidden") ?? []
        if let index = hidden.firstIndex(of: name) { hidden.remove(at: index) } else { hidden.append(name) }
        store.set(hidden, forKey: "hidden")
        rebuildWindows()
    }

    @objc private func openLyrics() {
        try? FileManager.default.createDirectory(at: lyricsFolder, withIntermediateDirectories: true)
        NSWorkspace.shared.open(lyricsFolder)
    }

    @objc private func toggleLogin() {
        do {
            if SMAppService.mainApp.status == .enabled { try SMAppService.mainApp.unregister() } else { try SMAppService.mainApp.register() }
        } catch {
            NSApp.activate(ignoringOtherApps: true)
            NSAlert(error: error).runModal()
        }
    }
}
