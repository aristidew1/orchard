// EXPECT(apple): compiles (NSDictionary/NSArray conform to ExpressibleBy*Literal in Apple's Foundation overlay)
import Foundation

let people: [NSDictionary] = [["name": "Alice", "age": 31], ["name": "bob", "age": 40]]
let dict: NSDictionary = ["k": 1]
let array: NSArray = [1, "two", 3.0]
let set: NSSet = [1, 2]
