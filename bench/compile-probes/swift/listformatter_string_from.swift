// EXPECT(apple): compiles (Apple: `func string(from items: [Any]) -> String?`)
import Foundation

let joined = ListFormatter().string(from: ["a", "b", "c"])
