import Foundation

/// The macOS permission that lets Módulo Piloto press and type in other apps.
/// macOS 27.3 moved it from Accessibility to "System & App Protection
/// Override" (support.apple.com/149699), and the Accessibility link opens
/// that page. The app names the page the user lands on, and says that it can
/// be limited to chosen apps.
public enum ControlPermission {
    /// The page's name in System Settings (kept as macOS shows it).
    public static let overrideName = "System & App Protection Override"
    public static let accessibilityName = "Accesibilidad"

    static func movesToOverride(_ v: OperatingSystemVersion) -> Bool {
        v.majorVersion > 27 || (v.majorVersion == 27 && v.minorVersion >= 3)
    }

    /// The name System Settings shows for it on macOS `v`.
    public static func name(_ v: OperatingSystemVersion = ProcessInfo.processInfo.operatingSystemVersion) -> String {
        movesToOverride(v) ? overrideName : accessibilityName
    }

    /// One line under the permission row, nil where the old name still holds.
    public static func note(_ v: OperatingSystemVersion = ProcessInfo.processInfo.operatingSystemVersion) -> String? {
        guard movesToOverride(v) else { return nil }
        return "En esta versión de macOS, la Accesibilidad para apps como Módulo Piloto se llama \(overrideName). "
            + "Puedes elegir solo las apps que Módulo Piloto puede controlar (Ask First o At Any Time) "
            + "en vez de Bypass System Protections."
    }
}
