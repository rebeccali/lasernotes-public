import SwiftUI
import UIKit

/// The one place raw colours live (CI lint bans them everywhere else). Every semantic colour is a dynamic
/// UIColor that resolves itself against the current trait collection, so light/dark follows the system.
enum Solarized {
    private static func hex(_ v: UInt32) -> UIColor {
        UIColor(red: CGFloat((v >> 16) & 0xFF) / 255, green: CGFloat((v >> 8) & 0xFF) / 255,
                blue: CGFloat(v & 0xFF) / 255, alpha: 1)
    }

    private static func dynamic(light: UInt32, dark: UInt32) -> UIColor {
        UIColor { trait in trait.userInterfaceStyle == .dark ? hex(dark) : hex(light) }
    }

    // Palette (https://ethanschoonover.com/solarized/)
    static let base03 = hex(0x002B36)
    static let base02 = hex(0x073642)
    static let base01 = hex(0x586E75)
    static let base00 = hex(0x657B83)
    static let base0 = hex(0x839496)
    static let base1 = hex(0x93A1A1)
    static let base2 = hex(0xEEE8D5)
    static let base3 = hex(0xFDF6E3)
    static let blue = hex(0x268BD2)

    // Keyboard roles
    static let keyboardBackground = dynamic(light: 0xEEE8D5, dark: 0x002B36)   // base2 / base03
    static let keyLetter = dynamic(light: 0xFDF6E3, dark: 0x073642)            // base3 / base02
    static let keyText = dynamic(light: 0x657B83, dark: 0x839496)              // base00 / base0
    // Function keys (shift, delete, 123, return) sit a tone away from letter keys, like Apple's:
    // darker than the letters in dark mode (base03 shaded), darker than the paper in light mode (base1 tint).
    static let keyFunction = dynamic(light: 0xC9CFC7, dark: 0x001F27)
    static let keyFunctionText = dynamic(light: 0x657B83, dark: 0x93A1A1)      // base00 / base1
    static let keyShiftOn = dynamic(light: 0xFDF6E3, dark: 0xEEE8D5)           // base3 / base2
    static let keyShiftOnText = dynamic(light: 0x073642, dark: 0x002B36)       // base02 / base03
    static let keyShadow = hex(0x000000).withAlphaComponent(0.45)              // 1pt under-key edge
    static let keyAccent = hex(0x268BD2)                                       // blue (actionable return only)
    static let keyAccentText = hex(0xFDF6E3)                                   // base3

    // App roles
    static let appBackground = dynamic(light: 0xFDF6E3, dark: 0x002B36)
    static let appSurface = dynamic(light: 0xEEE8D5, dark: 0x073642)
    static let appText = dynamic(light: 0x586E75, dark: 0x93A1A1)              // base01 / base1 (emphasised)
    static let appMuted = dynamic(light: 0x657B83, dark: 0x839496)

    // SwiftUI bridges
    static var swiftBackground: Color { Color(uiColor: appBackground) }
    static var swiftSurface: Color { Color(uiColor: appSurface) }
    static var swiftText: Color { Color(uiColor: appText) }
    static var swiftMuted: Color { Color(uiColor: appMuted) }
    static var swiftAccent: Color { Color(uiColor: keyAccent) }
}

extension Solarized {
    static func paper(_ name: String) -> Color {
        let index = Rules.colors.firstIndex(of: name) ?? 0
        let dark: [UInt32] = [0x073642, 0x183e37, 0x493322, 0x123c51, 0x372f50, 0x4c2a34, 0x47401f]
        return Color(uiColor: dynamic(light: Rules.palette[index], dark: dark[index]))
    }
    static var ink: Color { Color(uiColor: dynamic(light: 0x002B36, dark: 0xFDF6E3)) }
}
