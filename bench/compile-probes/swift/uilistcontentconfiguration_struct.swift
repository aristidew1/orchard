// EXPECT(apple): compiles without warnings; UIListContentConfiguration and UIBackgroundConfiguration are structs,
// so `var` is required and `let` + mutation is an error.
import UIKit

func make() -> UIListContentConfiguration {
    var c = UIListContentConfiguration.cell()
    c.text = "x"
    return c
}

func valueSemantics() -> Bool {
    let a = UIListContentConfiguration.cell()
    var b = a
    b.text = "changed"
    return a.text == nil
}
