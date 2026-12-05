// EXPECT(apple): compiles (NSNumber.intValue is Int32, integerValue is Int)
import Foundation

let a: Int32 = NSNumber(value: 3).intValue
let b: Int = NSNumber(value: 3).integerValue
