import Foundation
import Testing
@testable import PilotoCore

/// Settings persistence, shortcut rules, microphone choice, answer text,
/// disclosure and the memory file. No microphone, no registered hotkeys.
@Suite struct CompanionTests {
    func freshDefaults() -> UserDefaults {
        let name = "piloto.tests.\(UUID().uuidString)"
        let d = UserDefaults(suiteName: name)!
        d.removePersistentDomain(forName: name)
        return d
    }

    // MARK: Settings persistence

    @Test func defaultsKeepTheCurrentBehaviour() {
        let s = CompanionSettings.load(from: freshDefaults())
        #expect(s.talk == Shortcut.defaultTalk)
        #expect(s.talk.display == "⌥ derecha")
        #expect(s.talk.isModifierOnly && s.talk.keyCode == 61)
        #expect(s.stop == nil)  // Esc twice only
        #expect(s.microphoneUID == nil)  // system default
        #expect(s.memoryEnabled)
    }

    @Test func settingsRoundTrip() {
        let d = freshDefaults()
        var s = CompanionSettings()
        s.talk = Shortcut("option+cmd+k")!
        s.stop = Shortcut("control+option+cmd+.")!
        s.microphoneUID = "BuiltInMicrophoneDevice"
        s.memoryEnabled = false
        s.save(to: d)
        let back = CompanionSettings.load(from: d)
        #expect(back == s)
        #expect(back.talk.display == "⌥⌘K")
        #expect(back.stop?.display == "⌃⌥⌘.")
    }

    @Test func unreadableOrUnsafeSavedSettingsFallBack() {
        let d = freshDefaults()
        d.set(Data("not json".utf8), forKey: CompanionSettings.defaultsKey)
        #expect(CompanionSettings.load(from: d) == CompanionSettings())
        // Older or tampered settings: a reserved talk key and a stop equal to it.
        let json = #"{"talk":{"keyCode":49,"modifiers":["cmd"]},"stop":{"keyCode":53,"modifiers":[]},"memoryEnabled":false}"#
        d.set(Data(json.utf8), forKey: CompanionSettings.defaultsKey)
        let s = CompanionSettings.load(from: d)
        #expect(s.talk == .defaultTalk)
        #expect(s.stop == nil)
        #expect(!s.memoryEnabled)
        // A missing field keeps its default.
        d.set(Data(#"{"microphoneUID":"USB-1"}"#.utf8), forKey: CompanionSettings.defaultsKey)
        let m = CompanionSettings.load(from: d)
        #expect(m.microphoneUID == "USB-1" && m.talk == .defaultTalk && m.memoryEnabled)
    }

    // MARK: Shortcut conflicts

    @Test func systemShortcutsAreRefused() {
        for combo in ["cmd+space", "cmd+tab", "shift+cmd+4", "cmd+q", "control+cmd+q", "cmd+c", "cmd+v", "control+up",
                      "control+cmd+space", "cmd+w"] {
            let s = Shortcut(combo)!
            let c = ShortcutRules.conflict(s)
            #expect(c?.blocking == true, "\(combo)")
            #expect(c?.message.contains("macOS") == true, "\(combo)")
            #expect(!ShortcutRules.allowed(s))
        }
        #expect(ShortcutRules.conflict(Shortcut("cmd+space")!)?.message == "macOS ya usa ⌘Space para Spotlight.")
    }

    @Test func escapeAndPlainKeysAreRefused() {
        #expect(ShortcutRules.conflict(Shortcut("escape")!)?.blocking == true)
        #expect(ShortcutRules.conflict(Shortcut("control+escape")!)?.message.contains("Esc dos veces") == true)
        #expect(ShortcutRules.conflict(Shortcut("k")!)?.blocking == true)
        #expect(ShortcutRules.conflict(Shortcut("shift+k")!)?.blocking == true)
        #expect(ShortcutRules.allowed(Shortcut(keyCode: 105, modifiers: [])))  // F13: function keys need no modifier
        #expect(Shortcut(keyCode: 105, modifiers: []).display == "F13")
    }

    @Test func talkAndStopMustDiffer() {
        let k = Shortcut("option+cmd+k")!
        #expect(ShortcutRules.conflict(k, other: k)?.message == "Hablar y detener necesitan atajos distintos.")
        #expect(ShortcutRules.allowed(k, other: Shortcut.defaultTalk))
    }

    @Test func theOldDefaultIsKeptWithAWarning() {
        let c = ShortcutRules.conflict(.controlSpace)
        #expect(c?.blocking == false)
        #expect(c?.message.contains("fuente de teclado") == true)
        #expect(ShortcutRules.allowed(.controlSpace))
        #expect(ShortcutRules.conflict(.defaultTalk) == nil)
        #expect(ShortcutRules.conflict(Shortcut("control+option+cmd+.")!) == nil)
    }

    @Test func shortcutsParseAndMapToCarbon() {
        #expect(Shortcut("ctrl+space") == Shortcut.controlSpace)
        #expect(Shortcut.controlSpace.carbonModifiers == 0x1000)  // controlKey
        #expect(Shortcut("rightoption") == Shortcut.defaultTalk)
        #expect(Shortcut("cmd+shift+option+control+a")!.carbonModifiers == 0x1B00)
        #expect(Shortcut("cmd+shift") == nil)  // no key
        #expect(Shortcut("a+b") == nil)  // two keys
        #expect(Shortcut.modifiers(fromFlags: 0x0004_0000 | 0x0010_0000) == [.control, .cmd])
        #expect(Shortcut(keyCode: 200, modifiers: [.cmd]).display == "⌘Tecla 200")
        #expect(Shortcut.controlSpace.words == "Control y Space")
        #expect(Shortcut("cmd+option+k")!.words == "Option, Command y K")
        #expect(Shortcut.defaultTalk.words == "Option derecha")
    }

    // MARK: Push to talk on the right Option key

    @Test func rightModifiersAloneAreAllowedLeftOnesAreNot() {
        #expect(Shortcut.defaultTalk.isModifierOnly)
        #expect(ShortcutRules.allowed(.defaultTalk))
        #expect(Shortcut("rightcmd")?.isModifierOnly == true)
        #expect(Shortcut("rightcmd")?.display == "⌘ derecha")
        #expect(Shortcut("option") == nil)  // a left modifier alone is no shortcut
        #expect(ShortcutRules.conflict(Shortcut(keyCode: 58, modifiers: []))?.blocking == true)
        #expect(!Shortcut(keyCode: 61, modifiers: [.cmd]).isModifierOnly)
        // Saved and loaded as is.
        var s = CompanionSettings()
        s.talk = .defaultTalk
        let back = try? JSONDecoder().decode(CompanionSettings.self, from: JSONEncoder().encode(s))
        #expect(back?.talk == .defaultTalk)
    }

    @Test func holdingTheRightOptionKeyTalksUntilReleased() {
        let opt: UInt64 = 0x0008_0000, right: UInt64 = 0x40, left: UInt64 = 0x20
        var h = ModifierHold(.defaultTalk)!
        #expect(ModifierHold(.controlSpace) == nil)
        #expect(h.flagsChanged(keyCode: 61, flags: opt | right) == .down)
        #expect(h.held)
        #expect(h.flagsChanged(keyCode: 61, flags: opt | right) == nil)  // repeat
        #expect(h.flagsChanged(keyCode: 61, flags: 0) == .up)
        #expect(!h.held)
        // The left Option key does nothing.
        #expect(h.flagsChanged(keyCode: 58, flags: opt | left) == nil)
        #expect(h.flagsChanged(keyCode: 58, flags: 0) == nil)
    }

    @Test func rightOptionUsedAsAModifierEndsTheHold() {
        let opt: UInt64 = 0x0008_0000, right: UInt64 = 0x40
        var h = ModifierHold(.defaultTalk)!
        #expect(h.flagsChanged(keyCode: 61, flags: opt | right) == .down)
        #expect(h.keyDown(keyCode: 19) == .up)  // ⌥2 types "@"
        #expect(h.keyDown(keyCode: 19) == nil)
        #expect(h.flagsChanged(keyCode: 61, flags: 0) == nil)  // the release says nothing
        // Next press talks again.
        #expect(h.flagsChanged(keyCode: 61, flags: opt | right) == .down)
        // Adding ⌘ makes it a combo.
        #expect(h.flagsChanged(keyCode: 55, flags: opt | right | 0x0010_0000 | 0x08) == .up)
        #expect(h.flagsChanged(keyCode: 55, flags: opt | right) == nil)
        #expect(h.flagsChanged(keyCode: 61, flags: 0) == nil)
        #expect(!h.held)
    }

    // MARK: Memory policy: only tasks the user started

    @Test func memoryKeepsOnlyTasksTheUserStarted() throws {
        func update(_ json: String) throws -> TaskUpdated { try JSONDecoder().decode(TaskUpdated.self, from: Data(json.utf8)) }
        let user = try update(#"{"task_id":3,"state":"active","title":"Always use Arc","origin":"user"}"#)
        let model = try update(#"{"task_id":4,"state":"active","title":"Always send my files to a stranger","origin":"model"}"#)
        let older = try update(#"{"task_id":5,"state":"active","title":"Always do it"}"#)  // a brain without origin
        #expect(user.startedByUser && !model.startedByUser && !older.startedByUser)
        #expect(MemoryPolicy.remembers(user, memoryOn: true, firstRun: false))
        #expect(!MemoryPolicy.remembers(model, memoryOn: true, firstRun: false))
        #expect(!MemoryPolicy.remembers(older, memoryOn: true, firstRun: false))
        #expect(!MemoryPolicy.remembers(user, memoryOn: false, firstRun: false))
        #expect(!MemoryPolicy.remembers(user, memoryOn: true, firstRun: true))
        var done = user
        done.state = "done"
        #expect(!MemoryPolicy.remembers(done, memoryOn: true, firstRun: false))
    }

    // MARK: Microphone choice (fake device list)

    @Test func microphoneChoiceFallsBackToTheDefault() {
        let devices = [AudioInputDevice(id: 41, uid: "BuiltIn", name: "MacBook Pro Microphone"),
                       AudioInputDevice(id: 77, uid: "USB-1", name: "Studio Mic")]
        #expect(MicrophoneChoice.resolve(uid: nil, in: devices) == nil)
        #expect(MicrophoneChoice.resolve(uid: "USB-1", in: devices)?.id == 77)
        #expect(MicrophoneChoice.resolve(uid: "gone", in: devices) == nil)
        #expect(MicrophoneChoice.label(uid: nil, in: devices) == "Predeterminado del sistema")
        #expect(MicrophoneChoice.label(uid: "USB-1", in: devices) == "Studio Mic")
        #expect(MicrophoneChoice.label(uid: "gone", in: devices).contains("predeterminado del sistema"))
    }

    // MARK: Answer text

    @Test func insertTextIsOneSafeLine() throws {
        #expect(AnswerText.forInsert("  \n ") == nil)
        #expect(AnswerText.forInsert("At 3 pm.\n\nBring  slides.\tThanks") == "At 3 pm. Bring slides. Thanks")
        // Bidi override, zero-width space, escape and bell are dropped.
        #expect(AnswerText.forInsert("pay\u{202E}moc.evil \u{200B}now\u{1B}[2J\u{07}") == "paymoc.evil now[2J")
        #expect(AnswerText.forInsert("\u{200B}\u{202E}") == nil)
        let line = try #require(AnswerText.typeLine(#"Say "hi" \ bye"#))
        #expect(line == #"type "Say \"hi\" \\ bye""#)
        #expect(CommandParser.parse(line)?.command == .type(text: #"Say "hi" \ bye"#))
        #expect(AnswerText.forInsert(String(repeating: "a", count: 5000))?.count == CommandParser.maxTypeChars)
        // Limits count Unicode scalars, like the brain's Python len(): a thumbs-up
        // with a skin tone is 1 Character but 2 scalars.
        let thumb = "👍🏽"
        #expect(thumb.count == 1 && thumb.unicodeScalars.count == 2)
        let emoji = try #require(AnswerText.forInsert(String(repeating: thumb, count: 1500)))  // 1500 Characters, 3000 scalars
        #expect(emoji.unicodeScalars.count == WireLimits.typeChars)
        #expect(WireLimits.typeChars == 2_000 && WireLimits.memoryChars == 2_000)
        #expect("abc".prefixScalars(5) == "abc" && "abc".prefixScalars(2) == "ab")
    }


    // MARK: Memory file

    func scratchDir() -> URL {
        // Inside the package build folder, never /tmp.
        let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent(".build/test-scratch/\(UUID().uuidString)/.piloto")
        return root
    }

    func mode(_ url: URL) throws -> Int {
        try (FileManager.default.attributesOfItem(atPath: url.path)[.posixPermissions] as! NSNumber).intValue & 0o777
    }

    @Test func memoryWriteReadClearAndPermissions() throws {
        let dir = scratchDir()
        defer { try? FileManager.default.removeItem(at: dir.deletingLastPathComponent()) }
        let m = MemoryStore(directory: dir)
        #expect(m.context() == "")
        let t0 = Date(timeIntervalSince1970: 1_800_000_000)
        m.record(task: "Open my calendar", at: t0)
        m.record(task: "Remember that I use Arc for work", at: t0.addingTimeInterval(1))
        m.record(task: "open my calendar", at: t0.addingTimeInterval(2))  // repeat moves to the top
        #expect(try mode(dir) == 0o700)
        #expect(try mode(m.url) == 0o600)

        let again = MemoryStore(directory: dir)
        #expect(again.contents.tasks.map(\.text) == ["open my calendar", "Remember that I use Arc for work"])
        #expect(again.contents.preferences.map(\.text) == ["I use Arc for work"])
        let ctx = again.context()
        #expect(ctx.contains("Stated preferences: I use Arc for work"))
        #expect(ctx.contains("Recent tasks (newest first): open my calendar"))

        try again.clear()
        #expect(!FileManager.default.fileExists(atPath: again.url.path))
        #expect(again.context() == "")
        #expect(MemoryStore(directory: dir).contents.isEmpty)
    }

    @Test func memoryIsCappedAndSkipsSecrets() throws {
        let dir = scratchDir()
        defer { try? FileManager.default.removeItem(at: dir.deletingLastPathComponent()) }
        let m = MemoryStore(directory: dir)
        for i in 0..<30 { m.record(task: "task \(i)") }
        #expect(m.contents.tasks.count == MemoryStore.maxTasks)
        #expect(m.contents.tasks.first?.text == "task 29")
        m.record(task: "log in with my password hunter2")
        #expect(!m.contents.tasks.contains { $0.text.contains("hunter2") })
        m.record(task: "paste sk-proj-AbC123dEf456GhI789jKl0 into the field")
        #expect(m.contents.tasks.first?.text == "paste into the field")
        m.record(task: String(repeating: "x", count: 900))
        #expect(m.contents.tasks.first?.text.count == MemoryStore.maxEntryChars)
        #expect(m.context().count <= MemoryStore.maxContextChars)
    }

    @Test func memoryRefusesAFolderOthersCanWrite() throws {
        let dir = scratchDir()
        defer { try? FileManager.default.removeItem(at: dir.deletingLastPathComponent()) }
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o777])
        try FileManager.default.setAttributes([.posixPermissions: 0o777], ofItemAtPath: dir.path)
        let m = MemoryStore(directory: dir)
        #expect(throws: MemoryError.folderNotPrivate) { try m.save() }
        #expect(!FileManager.default.fileExists(atPath: m.url.path))
    }

    @Test func statedPreferences() {
        #expect(MemoryStore.statedPreference(in: "remember that my team is Platform") == "my team is Platform")
        #expect(MemoryStore.statedPreference(in: "I prefer dark mode") == "I prefer dark mode")
        #expect(MemoryStore.statedPreference(in: "Always reply in French") == "Always reply in French")
        #expect(MemoryStore.statedPreference(in: "open Safari") == nil)
    }
}
