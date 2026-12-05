// EXPECT(apple): compiles. Verified by the Xcode 16.4 reference (2026-12-05): in Swift, NSNumber.intValue is Int,
// int32Value is Int32 (Objective-C's -intValue), and integerValue is renamed to intValue.
import Foundation

let a: Int = NSNumber(value: 3).intValue
let b: Int32 = NSNumber(value: 3).int32Value
let c: Int64 = NSNumber(value: 3).int64Value
let d: UInt = NSNumber(value: 3).uintValue
