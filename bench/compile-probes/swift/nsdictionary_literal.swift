// EXPECT(apple): compiles (NSDictionary, NSArray, NSOrderedSet have init(dictionaryLiteral:/arrayLiteral:) in Apple's docs)
import Foundation

let people: [NSDictionary] = [["name": "Alice", "age": 31], ["name": "bob", "age": 40]]
let dict: NSDictionary = ["k": 1]
let array: NSArray = [1, "two", 3.0]
let ordered: NSOrderedSet = ["a", "b"]
