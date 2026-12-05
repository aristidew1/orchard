// UIKit metric probes: screen, safe areas, fonts, control sizes, bars, table layout, semantic colours.
// These values are what make an app "look like iOS"; Apple's simulator is the ground truth.

import UIKit

@MainActor
enum UIKitProbes {
    static func insets(_ i: UIEdgeInsets) -> PV {
        .o([("t", PV.cg(i.top)), ("l", PV.cg(i.left)), ("b", PV.cg(i.bottom)), ("r", PV.cg(i.right))])
    }
    static func dinsets(_ i: NSDirectionalEdgeInsets) -> PV {
        .o([("t", PV.cg(i.top)), ("l", PV.cg(i.leading)), ("b", PV.cg(i.bottom)), ("r", PV.cg(i.trailing))])
    }
    static func intrinsic(_ v: UIView) -> PV { PV.size(v.intrinsicContentSize) }
    static func fits(_ v: UIView, width: CGFloat = 402) -> PV {
        PV.size(v.sizeThatFits(CGSize(width: width, height: 10_000)))
    }
    static func fontMetrics(_ f: UIFont) -> PV {
        .o([("pointSize", PV.cg(f.pointSize)), ("lineHeight", PV.cg(f.lineHeight)), ("ascender", PV.cg(f.ascender)),
            ("descender", PV.cg(f.descender)), ("leading", PV.cg(f.leading)), ("capHeight", PV.cg(f.capHeight)),
            ("xHeight", PV.cg(f.xHeight))])
    }
    static func weight(_ f: UIFont) -> PV {
        let traits = f.fontDescriptor.object(forKey: .traits) as? [UIFontDescriptor.TraitKey: Any]
        return (traits?[.weight] as? NSNumber).map { PV.rounded($0.doubleValue, 3) } ?? .null
    }
    static func rgba(_ c: UIColor) -> PV {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        guard c.getRed(&r, green: &g, blue: &b, alpha: &a) else { return .s("not-rgb") }
        return .a([r, g, b, a].map { PV.rounded(Double($0), 4) })
    }

    /// Installs `vc` as the window's root for the duration of `body`, laid out, then restores the original root.
    static func withRoot(_ window: UIWindow, _ vc: UIViewController, _ body: () -> PV) -> PV {
        let original = window.rootViewController
        window.rootViewController = vc
        window.layoutIfNeeded()
        vc.view.layoutIfNeeded()
        let result = body()
        window.rootViewController = original
        window.layoutIfNeeded()
        return result
    }

    static func run(window: UIWindow) {
        let P = Probes.self
        P.run("uikit.screen") {
            .a([PV.rect(UIScreen.main.bounds), PV.cg(UIScreen.main.scale), PV.cg(UIScreen.main.nativeScale),
                PV.rect(UIScreen.main.nativeBounds), .i(UIScreen.main.maximumFramesPerSecond)])
        }
        P.run("uikit.window") { .a([PV.rect(window.bounds), insets(window.safeAreaInsets), .b(window.isKeyWindow)]) }
        P.run("uikit.traits") {
            let t = window.traitCollection
            return .o([("idiom", .i(t.userInterfaceIdiom.rawValue)), ("hsc", .i(t.horizontalSizeClass.rawValue)),
                       ("vsc", .i(t.verticalSizeClass.rawValue)), ("scale", PV.cg(t.displayScale)),
                       ("style", .i(t.userInterfaceStyle.rawValue)), ("category", .s(t.preferredContentSizeCategory.rawValue)),
                       ("layoutDirection", .i(t.layoutDirection.rawValue)), ("gamut", .i(t.displayGamut.rawValue)),
                       ("legibility", .i(t.legibilityWeight.rawValue)), ("level", .i(t.userInterfaceLevel.rawValue))])
        }
        P.run("uikit.device") {
            let d = UIDevice.current
            return .a([.s(d.systemName), .s(d.model), .s(d.localizedModel), .i(d.userInterfaceIdiom.rawValue),
                       .b(d.isMultitaskingSupported), .i(d.orientation.rawValue)])
        }
        P.run("info.uikit.device") { .a([.s(UIDevice.current.systemVersion), .s(UIDevice.current.name)]) }
        P.run("uikit.application") {
            let a = UIApplication.shared
            return .a([.i(a.applicationState.rawValue), .b(a.isIdleTimerDisabled), .i(a.applicationIconBadgeNumber),
                       .b(a.supportsAlternateIcons), .b(a.supportsMultipleScenes), .i(a.connectedScenes.count),
                       .s(a.preferredContentSizeCategory.rawValue)])
        }

        // Fonts
        let styles: [(String, UIFont.TextStyle)] = [("largeTitle", .largeTitle), ("title1", .title1), ("title2", .title2),
                                                    ("title3", .title3), ("headline", .headline), ("subheadline", .subheadline),
                                                    ("body", .body), ("callout", .callout), ("footnote", .footnote),
                                                    ("caption1", .caption1), ("caption2", .caption2)]
        for (name, style) in styles {
            P.run("uikit.font.\(name).pointSize") { PV.cg(UIFont.preferredFont(forTextStyle: style).pointSize) }
            P.run("uikit.font.\(name).weight") { weight(UIFont.preferredFont(forTextStyle: style)) }
            P.run("uikit.font.\(name).metrics") { fontMetrics(UIFont.preferredFont(forTextStyle: style)) }
        }
        P.run("uikit.font.dynamicType.xxxl") {
            let t = UITraitCollection(preferredContentSizeCategory: .extraExtraExtraLarge)
            let a11y = UITraitCollection(preferredContentSizeCategory: .accessibilityExtraExtraExtraLarge)
            return .a([PV.cg(UIFont.preferredFont(forTextStyle: .body, compatibleWith: t).pointSize),
                       PV.cg(UIFont.preferredFont(forTextStyle: .body, compatibleWith: a11y).pointSize),
                       PV.cg(UIFont.preferredFont(forTextStyle: .largeTitle, compatibleWith: a11y).pointSize),
                       PV.cg(UIFontMetrics(forTextStyle: .body).scaledValue(for: 10, compatibleWith: a11y))])
        }
        P.run("uikit.font.system17") { fontMetrics(UIFont.systemFont(ofSize: 17)) }
        P.run("uikit.font.system17.weights") {
            .a([UIFont.Weight.ultraLight, .thin, .light, .regular, .medium, .semibold, .bold, .heavy, .black].map {
                weight(UIFont.systemFont(ofSize: 17, weight: $0))
            })
        }
        P.run("uikit.font.monospaced") { fontMetrics(UIFont.monospacedSystemFont(ofSize: 17, weight: .regular)) }
        P.run("uikit.font.labelSizes") {
            .a([PV.cg(UIFont.labelFontSize), PV.cg(UIFont.buttonFontSize), PV.cg(UIFont.smallSystemFontSize),
                PV.cg(UIFont.systemFontSize)])
        }
        P.run("info.uikit.font.names") {
            let f = UIFont.systemFont(ofSize: 17)
            let b = UIFont.boldSystemFont(ofSize: 17)
            return PV.strings([f.fontName, f.familyName, b.fontName, UIFont.preferredFont(forTextStyle: .body).fontName])
        }
        P.run("uikit.font.availableFamilies.helvetica") { .b(UIFont.familyNames.contains("Helvetica Neue")) }
        P.run("uikit.text.size.hello17") {
            PV.size(("Hello, World!" as NSString).size(withAttributes: [.font: UIFont.systemFont(ofSize: 17)]))
        }
        P.run("uikit.text.boundingRect.paragraph") {
            let s = String(repeating: "The quick brown fox jumps over the lazy dog. ", count: 4)
            let r = (s as NSString).boundingRect(with: CGSize(width: 300, height: CGFloat.greatestFiniteMagnitude),
                                                 options: [.usesLineFragmentOrigin, .usesFontLeading],
                                                 attributes: [.font: UIFont.preferredFont(forTextStyle: .body)], context: nil)
            return PV.size(r.size)
        }

        // Controls
        P.run("uikit.intrinsic.UISwitch") { intrinsic(UISwitch()) }
        P.run("uikit.intrinsic.UISlider") { intrinsic(UISlider()) }
        P.run("uikit.intrinsic.UISegmentedControl") { intrinsic(UISegmentedControl(items: ["One", "Two"])) }
        P.run("uikit.intrinsic.UIStepper") { intrinsic(UIStepper()) }
        P.run("uikit.intrinsic.UIProgressView") { intrinsic(UIProgressView(progressViewStyle: .default)) }
        P.run("uikit.intrinsic.UIActivityIndicatorView.medium") { intrinsic(UIActivityIndicatorView(style: .medium)) }
        P.run("uikit.intrinsic.UIActivityIndicatorView.large") { intrinsic(UIActivityIndicatorView(style: .large)) }
        P.run("uikit.intrinsic.UIPageControl") {
            let p = UIPageControl()
            p.numberOfPages = 5
            return intrinsic(p)
        }
        P.run("uikit.intrinsic.UIButton.system") {
            let b = UIButton(type: .system)
            b.setTitle("Button", for: .normal)
            return intrinsic(b)
        }
        for (name, config) in [("plain", UIButton.Configuration.plain()), ("tinted", .tinted()), ("gray", .gray()),
                               ("filled", .filled()), ("borderedProminent", .borderedProminent())] {
            P.run("uikit.intrinsic.UIButton.\(name)") {
                var c = config
                c.title = "Button"
                return intrinsic(UIButton(configuration: c))
            }
        }
        P.run("uikit.intrinsic.UIButton.filled.large") {
            var c = UIButton.Configuration.filled()
            c.title = "Continue"
            c.buttonSize = .large
            c.cornerStyle = .capsule
            return intrinsic(UIButton(configuration: c))
        }
        P.run("uikit.intrinsic.UITextField.rounded") {
            let t = UITextField()
            t.borderStyle = .roundedRect
            t.placeholder = "Placeholder"
            return intrinsic(t)
        }
        P.run("uikit.intrinsic.UILabel.body") {
            let l = UILabel()
            l.font = .preferredFont(forTextStyle: .body)
            l.text = "Hello"
            return intrinsic(l)
        }
        P.run("uikit.intrinsic.UISearchBar") { intrinsic(UISearchBar()) }
        P.run("uikit.intrinsic.UIDatePicker.compact") {
            let d = UIDatePicker()
            d.preferredDatePickerStyle = .compact
            d.datePickerMode = .date
            d.timeZone = TimeZone(identifier: "UTC")
            d.locale = Locale(identifier: "en_US")
            d.date = FoundationProbes.fixed
            return intrinsic(d)
        }
        P.run("uikit.intrinsic.UIImageView.symbol") {
            intrinsic(UIImageView(image: UIImage(systemName: "star")))
        }
        P.run("uikit.symbol.sizes") {
            let cfgs: [UIImage.SymbolConfiguration] = [.init(textStyle: .body), .init(pointSize: 17, weight: .regular, scale: .large),
                                                       .init(pointSize: 17, weight: .regular, scale: .small)]
            return .a(cfgs.map { c in UIImage(systemName: "heart.fill", withConfiguration: c).map { PV.size($0.size) } ?? .null })
        }
        P.run("uikit.sizeThatFits.bars") {
            .a([fits(UINavigationBar()), fits(UIToolbar()), fits(UITabBar()), fits(UISearchBar())])
        }
        P.run("uikit.view.layoutMargins.default") {
            let v = UIView()
            return .a([insets(v.layoutMargins), dinsets(v.directionalLayoutMargins), .b(v.preservesSuperviewLayoutMargins)])
        }
        P.run("uikit.stackview.defaults") {
            let s = UIStackView()
            return .a([PV.cg(s.spacing), .i(s.axis.rawValue), .i(s.alignment.rawValue), .i(s.distribution.rawValue)])
        }
        P.run("uikit.view.defaults") {
            let v = UIView()
            return .a([.b(v.backgroundColor == nil), .b(v.clipsToBounds), .b(v.isOpaque), .d(Double(v.alpha)),
                       .b(v.translatesAutoresizingMaskIntoConstraints), .i(v.contentMode.rawValue),
                       PV.cg(v.layer.cornerRadius), .s(v.layer.cornerCurve.rawValue)])
        }

        // Containers inside the real window
        P.run("uikit.root.viewController") {
            withRoot(window, UIViewController()) { () -> PV in
                guard let vc = window.rootViewController else { return .null }
                return .a([insets(vc.view.safeAreaInsets), dinsets(vc.view.directionalLayoutMargins),
                           dinsets(vc.systemMinimumLayoutMargins), .b(vc.viewRespectsSystemMinimumLayoutMargins),
                           PV.rect(vc.view.frame)])
            }
        }
        P.run("uikit.navigation.standard") {
            let root = UIViewController()
            root.title = "Title"
            let nav = UINavigationController(rootViewController: root)
            return withRoot(window, nav) {
                .a([PV.rect(nav.navigationBar.frame), insets(root.view.safeAreaInsets), insets(root.additionalSafeAreaInsets),
                    .b(nav.navigationBar.isTranslucent), dinsets(root.view.directionalLayoutMargins)])
            }
        }
        P.run("uikit.navigation.largeTitle") {
            let root = UITableViewController(style: .plain)
            root.title = "Large Title"
            let nav = UINavigationController(rootViewController: root)
            nav.navigationBar.prefersLargeTitles = true
            return withRoot(window, nav) {
                .a([PV.rect(nav.navigationBar.frame), insets(root.view.safeAreaInsets),
                    insets(root.tableView.adjustedContentInset)])
            }
        }
        P.run("uikit.tabbar") {
            let tabs = UITabBarController()
            let a = UIViewController()
            a.tabBarItem = UITabBarItem(title: "One", image: UIImage(systemName: "house"), tag: 0)
            let b = UIViewController()
            b.tabBarItem = UITabBarItem(title: "Two", image: UIImage(systemName: "gear"), tag: 1)
            tabs.viewControllers = [a, b]
            return withRoot(window, tabs) {
                .a([PV.rect(tabs.tabBar.frame), insets(a.view.safeAreaInsets), .b(tabs.tabBar.isTranslucent)])
            }
        }
        P.run("uikit.tableview.insetGrouped") {
            let vc = ProbeTableController(style: .insetGrouped)
            return withRoot(window, vc) {
                let tv = vc.tableView!
                tv.layoutIfNeeded()
                let cell = tv.cellForRow(at: IndexPath(row: 0, section: 0))
                return .o([("rowHeight", PV.cg(tv.rowHeight)), ("estimatedRowHeight", PV.cg(tv.estimatedRowHeight)),
                           ("row0", PV.rect(tv.rectForRow(at: IndexPath(row: 0, section: 0)))),
                           ("row1", PV.rect(tv.rectForRow(at: IndexPath(row: 1, section: 0)))),
                           ("header0", PV.rect(tv.rectForHeader(inSection: 0))),
                           ("section1", PV.rect(tv.rect(forSection: 1))),
                           ("separatorInset", insets(tv.separatorInset)), ("layoutMargins", insets(tv.layoutMargins)),
                           ("sectionHeaderTopPadding", PV.cg(tv.sectionHeaderTopPadding)),
                           ("cellContentView", cell.map { PV.rect($0.contentView.frame) } ?? .null),
                           ("cellLayoutMargins", cell.map { insets($0.contentView.layoutMargins) } ?? .null),
                           ("adjustedContentInset", insets(tv.adjustedContentInset)),
                           ("contentSize", PV.size(tv.contentSize))])
            }
        }
        P.run("uikit.tableview.plain") {
            let vc = ProbeTableController(style: .plain)
            return withRoot(window, vc) {
                let tv = vc.tableView!
                tv.layoutIfNeeded()
                return .a([PV.rect(tv.rectForRow(at: IndexPath(row: 0, section: 0))), PV.rect(tv.rectForHeader(inSection: 0)),
                           insets(tv.separatorInset), PV.size(tv.contentSize)])
            }
        }
        P.run("uikit.listContentConfiguration") {
            let cell = UIListContentConfiguration.cell()
            let sub = UIListContentConfiguration.subtitleCell()
            let val = UIListContentConfiguration.valueCell()
            return .a([PV.cg(cell.textProperties.font.pointSize), PV.cg(sub.secondaryTextProperties.font.pointSize),
                       PV.cg(val.secondaryTextProperties.font.pointSize), dinsets(cell.directionalLayoutMargins),
                       PV.cg(cell.imageToTextPadding), PV.cg(sub.textToSecondaryTextVerticalPadding)])
        }

        // Value semantics: these configuration types are Swift structs in Apple's SDK.
        P.run("uikit.valueSemantics.UIListContentConfiguration") {
            var a = UIListContentConfiguration.cell()
            a.text = "original"
            var b = a
            b.text = "changed"
            return .a([.s(a.text ?? "nil"), .s(b.text ?? "nil")])
        }
        P.run("uikit.valueSemantics.UIButtonConfiguration") {
            var a = UIButton.Configuration.filled()
            a.title = "original"
            var b = a
            b.title = "changed"
            return .a([.s(a.title ?? "nil"), .s(b.title ?? "nil")])
        }
        P.run("uikit.valueSemantics.UIBackgroundConfiguration") {
            var a = UIBackgroundConfiguration.clear()
            a.cornerRadius = 4
            var b = a
            b.cornerRadius = 9
            return .a([PV.cg(a.cornerRadius), PV.cg(b.cornerRadius)])
        }

        // Semantic colours, light and dark
        let colors: [(String, UIColor)] = [("systemBackground", .systemBackground), ("secondarySystemBackground", .secondarySystemBackground),
                                           ("tertiarySystemBackground", .tertiarySystemBackground),
                                           ("systemGroupedBackground", .systemGroupedBackground),
                                           ("secondarySystemGroupedBackground", .secondarySystemGroupedBackground),
                                           ("label", .label), ("secondaryLabel", .secondaryLabel), ("tertiaryLabel", .tertiaryLabel),
                                           ("quaternaryLabel", .quaternaryLabel), ("placeholderText", .placeholderText),
                                           ("separator", .separator), ("opaqueSeparator", .opaqueSeparator), ("link", .link),
                                           ("systemFill", .systemFill), ("secondarySystemFill", .secondarySystemFill),
                                           ("systemBlue", .systemBlue), ("systemRed", .systemRed), ("systemGreen", .systemGreen),
                                           ("systemOrange", .systemOrange), ("systemYellow", .systemYellow), ("systemPink", .systemPink),
                                           ("systemPurple", .systemPurple), ("systemTeal", .systemTeal), ("systemIndigo", .systemIndigo),
                                           ("systemMint", .systemMint), ("systemCyan", .systemCyan), ("systemBrown", .systemBrown),
                                           ("systemGray", .systemGray), ("systemGray2", .systemGray2), ("systemGray3", .systemGray3),
                                           ("systemGray4", .systemGray4), ("systemGray5", .systemGray5), ("systemGray6", .systemGray6),
                                           ("tintColor", .tintColor), ("lightText", .lightText), ("darkText", .darkText)]
        for (styleName, style) in [("light", UIUserInterfaceStyle.light), ("dark", .dark)] {
            let traits = UITraitCollection(userInterfaceStyle: style)
            for (name, color) in colors {
                P.run("uikit.color.\(styleName).\(name)") { rgba(color.resolvedColor(with: traits)) }
            }
        }
        P.run("uikit.color.elevated.dark") {
            let t = UITraitCollection(traitsFrom: [UITraitCollection(userInterfaceStyle: .dark),
                                                   UITraitCollection(userInterfaceLevel: .elevated)])
            return .a([rgba(UIColor.systemBackground.resolvedColor(with: t)), rgba(UIColor.secondarySystemBackground.resolvedColor(with: t))])
        }
        P.run("uikit.color.highContrast") {
            let t = UITraitCollection(accessibilityContrast: .high)
            return .a([rgba(UIColor.systemBlue.resolvedColor(with: t)), rgba(UIColor.secondaryLabel.resolvedColor(with: t))])
        }
    }
}

final class ProbeTableController: UITableViewController {
    override func numberOfSections(in tableView: UITableView) -> Int { 2 }
    override func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int { 2 }
    override func tableView(_ tableView: UITableView, titleForHeaderInSection section: Int) -> String? { "Section \(section)" }
    override func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        let cell = UITableViewCell(style: .default, reuseIdentifier: nil)
        var c = cell.defaultContentConfiguration()
        c.text = "Row \(indexPath.row)"
        c.secondaryText = "Detail"
        c.image = UIImage(systemName: "star")
        cell.contentConfiguration = c
        cell.accessoryType = .disclosureIndicator
        return cell
    }
}
