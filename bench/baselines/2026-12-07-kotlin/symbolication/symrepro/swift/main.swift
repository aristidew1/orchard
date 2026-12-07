// SwiftSym: Thread.callStackSymbols and backtrace_symbols from Swift, each timed (CoreSymbolication: SymRepro).
// Prints "SWIFTSYM ..." lines on stdout.
import Foundation
import UIKit

func say(_ s: String) {
    print("SWIFTSYM \(s)")
    fflush(stdout)
}

func ms(_ t: Date) -> Int { Int(Date().timeIntervalSince(t) * 1000) }

@inline(never) func probeCallStackSymbols() {
    let t = Date()
    let s = Thread.callStackSymbols
    say("callStackSymbols frames=\(s.count) ms=\(ms(t))")
    for l in s.prefix(5) { say("callStackSymbols \(l)") }
}

@inline(never) func probeBacktraceSymbols() {
    let t = Date()
    var frames = [UnsafeMutableRawPointer?](repeating: nil, count: 64)
    let n = backtrace(&frames, 64)
    guard let syms = backtrace_symbols(&frames, n) else { say("backtrace_symbols nil"); return }
    say("backtrace_symbols frames=\(n) ms=\(ms(t))")
    for i in 0..<min(Int(n), 5) { say("backtrace_symbols \(String(cString: syms[i]!))") }
    free(syms)
}

// iOS 27 requires the scene life cycle (UIApplicationSceneManifest in Info.plist names this class)
@objc(SceneDelegate) final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options connectionOptions: UIScene.ConnectionOptions) {
        guard let ws = scene as? UIWindowScene else { return }
        window = UIWindow(windowScene: ws)
        let vc = UIViewController()
        vc.view.backgroundColor = .systemOrange
        window?.rootViewController = vc
        window?.makeKeyAndVisible()
    }
}

final class AppDelegate: UIResponder, UIApplicationDelegate {
    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        DispatchQueue.global().async {
            say("begin")
            probeBacktraceSymbols()
            probeCallStackSymbols()

            say("done")
        }
        return true
    }
}

UIApplicationMain(CommandLine.argc, CommandLine.unsafeArgv, nil, NSStringFromClass(AppDelegate.self))
