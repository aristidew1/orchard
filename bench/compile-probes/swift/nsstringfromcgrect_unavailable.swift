// EXPECT(apple): compiles. NSCoder.string(for:) is the Swift API (Xcode 26.3: NSStringFromCGRect "has been replaced by
// NSCoder.string(for:)", i.e. unavailable in Swift). The UIEdgeInsets / CGAffineTransform overloads exist too.
import UIKit

let r = NSCoder.string(for: CGRect(x: 0, y: 0, width: 1, height: 2))
let i = NSCoder.string(for: UIEdgeInsets(top: 1, left: 2, bottom: 3, right: 4))
let t = NSCoder.string(for: CGAffineTransform.identity)
