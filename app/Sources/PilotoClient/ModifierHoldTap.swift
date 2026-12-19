import AppKit
import CoreGraphics
import Foundation
import PilotoCore

/// Push to talk on a modifier key held alone (the right Option key by
/// default). Carbon hot keys need a non-modifier key, so this listens to
/// `flagsChanged` and `keyDown` with a listen-only CGEventTap (the same kind
/// as `UserInputTap`: it never blocks or changes an event) and feeds them to
/// `ModifierHold`. Events Módulo Piloto posts carry `Piloto.eventTag` and are
/// ignored, so an Option-click the agent makes never starts listening.
/// When the system refuses the tap, NSEvent monitors are used instead.
public final class ModifierHoldTap {
    private var hold: ModifierHold
    private let down: () -> Void
    private let up: () -> Void
    private var tap: CFMachPort?
    private var source: CFRunLoopSource?
    private var monitors: [Any] = []
    /// False when neither the tap nor the monitors could be installed.
    public private(set) var registered = false

    public init?(_ shortcut: Shortcut, down: @escaping () -> Void, up: @escaping () -> Void) {
        guard let h = ModifierHold(shortcut) else { return nil }
        hold = h
        self.down = down
        self.up = up
        registered = startTap() || startMonitors()
    }

    deinit { stop() }

    func feed(_ edge: ModifierHold.Edge?) {
        switch edge {
        case .down: down()
        case .up: up()
        case nil: break
        }
    }

    func handle(type: CGEventType, keyCode: UInt16, flags: UInt64, userData: Int64) {
        guard userData != Piloto.eventTag else { return }
        switch type {
        case .flagsChanged: feed(hold.flagsChanged(keyCode: keyCode, flags: flags))
        case .keyDown: feed(hold.keyDown(keyCode: keyCode))
        default: break
        }
    }

    private func startTap() -> Bool {
        let mask = (CGEventMask(1) << CGEventType.flagsChanged.rawValue) | (CGEventMask(1) << CGEventType.keyDown.rawValue)
        let ref = Unmanaged.passUnretained(self).toOpaque()
        let cb: CGEventTapCallBack = { _, type, event, refcon in
            guard let refcon else { return Unmanaged.passUnretained(event) }
            let me = Unmanaged<ModifierHoldTap>.fromOpaque(refcon).takeUnretainedValue()
            if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
                if let t = me.tap { CGEvent.tapEnable(tap: t, enable: true) }
            } else {
                me.handle(type: type, keyCode: UInt16(event.getIntegerValueField(.keyboardEventKeycode)),
                          flags: event.flags.rawValue, userData: event.getIntegerValueField(.eventSourceUserData))
            }
            return Unmanaged.passUnretained(event)
        }
        guard let t = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .headInsertEventTap, options: .listenOnly,
                                        eventsOfInterest: mask, callback: cb, userInfo: ref)
        else { return false }
        tap = t
        source = CFMachPortCreateRunLoopSource(nil, t, 0)
        CFRunLoopAddSource(CFRunLoopGetMain(), source, .commonModes)
        CGEvent.tapEnable(tap: t, enable: true)
        return true
    }

    private func startMonitors() -> Bool {
        let types: NSEvent.EventTypeMask = [.flagsChanged, .keyDown]
        let take: (NSEvent) -> Void = { [weak self] e in
            let type: CGEventType = e.type == .flagsChanged ? .flagsChanged : .keyDown
            self?.handle(type: type, keyCode: e.keyCode, flags: UInt64(e.modifierFlags.rawValue),
                         userData: e.cgEvent?.getIntegerValueField(.eventSourceUserData) ?? 0)
        }
        if let g = NSEvent.addGlobalMonitorForEvents(matching: types, handler: take) { monitors.append(g) }
        if let l = NSEvent.addLocalMonitorForEvents(matching: types, handler: { take($0); return $0 }) { monitors.append(l) }
        return !monitors.isEmpty
    }

    public func stop() {
        if let t = tap { CGEvent.tapEnable(tap: t, enable: false) }
        if let s = source { CFRunLoopRemoveSource(CFRunLoopGetMain(), s, .commonModes) }
        tap = nil
        source = nil
        monitors.forEach(NSEvent.removeMonitor)
        monitors = []
    }
}
