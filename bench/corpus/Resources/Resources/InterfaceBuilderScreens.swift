// The storyboard (Showcase.storyboard) and XIB (CardView.xib) screens.

import SwiftUI
import UIKit

/// The initial view controller of Showcase.storyboard (outlets and an action connected in the storyboard).
final class ShowcaseViewController: UIViewController {
    @IBOutlet private weak var titleLabel: UILabel!
    @IBOutlet private weak var countLabel: UILabel!
    private var taps = 0

    override func viewDidLoad() {
        super.viewDidLoad()
        titleLabel.text = "Storyboard"
    }

    @IBAction private func tapped(_ sender: UIButton) {
        taps += 1
        countLabel.text = "Count: \(taps)"
    }
}

/// The root view of CardView.xib.
final class CardView: UIView {
    @IBOutlet weak var titleLabel: UILabel!
    @IBOutlet weak var subtitleLabel: UILabel!

    static func load() -> CardView? {
        UINib(nibName: "CardView", bundle: .main).instantiate(withOwner: nil, options: nil).first as? CardView
    }
}

struct StoryboardScreen: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> UIViewController {
        let storyboard = UIStoryboard(name: "Showcase", bundle: .main)
        return storyboard.instantiateInitialViewController() ?? UIViewController()
    }

    func updateUIViewController(_ uiViewController: UIViewController, context: Context) {}
}

/// Hosts the card from the XIB at its designed size (320x180), centered.
struct CardHost: UIViewRepresentable {
    func makeUIView(context: Context) -> UIView {
        let container = UIView()
        guard let card = CardView.load() else {
            let label = UILabel()
            label.text = "CardView.xib did not load"
            label.translatesAutoresizingMaskIntoConstraints = false
            container.addSubview(label)
            NSLayoutConstraint.activate([
                label.centerXAnchor.constraint(equalTo: container.centerXAnchor),
                label.centerYAnchor.constraint(equalTo: container.centerYAnchor),
            ])
            return container
        }
        card.translatesAutoresizingMaskIntoConstraints = false
        container.addSubview(card)
        NSLayoutConstraint.activate([
            card.centerXAnchor.constraint(equalTo: container.centerXAnchor),
            card.centerYAnchor.constraint(equalTo: container.centerYAnchor),
            card.widthAnchor.constraint(equalToConstant: 320),
            card.heightAnchor.constraint(equalToConstant: 180),
        ])
        return container
    }

    func updateUIView(_ uiView: UIView, context: Context) {}
}

struct XibScreen: View {
    private let outlets: String = {
        guard let card = CardView.load() else { return "outlets: XIB missing" }
        return "outlets: \(card.titleLabel?.text ?? "nil") / \(card.subtitleLabel?.text ?? "nil")"
    }()

    var body: some View {
        VStack(spacing: 24) {
            Text(verbatim: "XIB").font(.largeTitle).bold()
            CardHost().frame(height: 200)
            Text(outlets).font(.footnote).foregroundStyle(.secondary)
        }
        .padding()
    }
}
