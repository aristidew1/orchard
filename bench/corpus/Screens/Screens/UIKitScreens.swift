import SwiftUI
import UIKit

// MARK: UIKit controls stack

struct UIKitControlsScreen: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> UIViewController { ControlsViewController() }
    func updateUIViewController(_ vc: UIViewController, context: Context) {}
}

final class ControlsViewController: UIViewController {
    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        let stack = UIStackView()
        stack.axis = .vertical
        stack.spacing = 16
        stack.alignment = .leading
        stack.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 20),
            stack.leadingAnchor.constraint(equalTo: view.layoutMarginsGuide.leadingAnchor),
            stack.trailingAnchor.constraint(equalTo: view.layoutMarginsGuide.trailingAnchor),
        ])

        let on = UISwitch()
        on.isOn = true
        let off = UISwitch()
        let switches = UIStackView(arrangedSubviews: [on, off])
        switches.spacing = 12
        stack.addArrangedSubview(switches)

        let seg = UISegmentedControl(items: ["First", "Second", "Third"])
        seg.selectedSegmentIndex = 0
        stack.addArrangedSubview(seg)

        let slider = UISlider()
        slider.value = 0.7
        stack.addArrangedSubview(slider)
        slider.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true

        let stepper = UIStepper()
        stepper.value = 2
        stack.addArrangedSubview(stepper)

        var buttons: [UIView] = []
        for (title, config) in [("Plain", UIButton.Configuration.plain()), ("Gray", .gray()), ("Tinted", .tinted()), ("Filled", .filled())] {
            var c = config
            c.title = title
            buttons.append(UIButton(configuration: c))
        }
        let buttonRow = UIStackView(arrangedSubviews: buttons)
        buttonRow.spacing = 8
        stack.addArrangedSubview(buttonRow)

        var capsule = UIButton.Configuration.filled()
        capsule.title = "Continue"
        capsule.image = UIImage(systemName: "arrow.right")
        capsule.imagePlacement = .trailing
        capsule.imagePadding = 8
        capsule.cornerStyle = .capsule
        capsule.buttonSize = .large
        stack.addArrangedSubview(UIButton(configuration: capsule))

        let system = UIButton(type: .system)
        system.setTitle("System button", for: .normal)
        stack.addArrangedSubview(system)

        let progress = UIProgressView(progressViewStyle: .default)
        progress.progress = 0.4
        stack.addArrangedSubview(progress)
        progress.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true

        let page = UIPageControl()
        page.numberOfPages = 5
        page.currentPage = 1
        page.pageIndicatorTintColor = .systemGray3
        page.currentPageIndicatorTintColor = .label
        stack.addArrangedSubview(page)

        let field = UITextField()
        field.borderStyle = .roundedRect
        field.placeholder = "Rounded text field"
        stack.addArrangedSubview(field)
        field.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true

        let label = UILabel()
        label.text = "UILabel body text"
        label.font = .preferredFont(forTextStyle: .body)
        stack.addArrangedSubview(label)
    }
}

// MARK: UITableView, inset grouped

struct UIKitTableScreen: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> UIViewController {
        let nav = UINavigationController(rootViewController: TableViewController(style: .insetGrouped))
        nav.navigationBar.prefersLargeTitles = true
        return nav
    }
    func updateUIViewController(_ vc: UIViewController, context: Context) {}
}

final class TableViewController: UITableViewController {
    let rows: [[(String, String?, UITableViewCell.AccessoryType)]] = [
        [("General", nil, .disclosureIndicator), ("Accessibility", nil, .disclosureIndicator), ("Privacy", "On", .disclosureIndicator)],
        [("Checked", nil, .checkmark), ("Detail button", nil, .detailButton), ("Value", "42", .none)],
    ]

    override func viewDidLoad() {
        super.viewDidLoad()
        title = "Settings"
    }

    override func numberOfSections(in tableView: UITableView) -> Int { rows.count }
    override func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int { rows[section].count }
    override func tableView(_ tableView: UITableView, titleForHeaderInSection section: Int) -> String? {
        section == 0 ? "Device" : "Accessories"
    }
    override func tableView(_ tableView: UITableView, titleForFooterInSection section: Int) -> String? {
        section == 1 ? "Footer text below the second section." : nil
    }
    override func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        let (title, value, accessory) = rows[indexPath.section][indexPath.row]
        let cell = UITableViewCell(style: .default, reuseIdentifier: nil)
        var content = value == nil ? UIListContentConfiguration.cell() : UIListContentConfiguration.valueCell()
        content.text = title
        content.secondaryText = value
        if indexPath.section == 0 {
            content.image = UIImage(systemName: ["gear", "figure.walk", "hand.raised.fill"][indexPath.row])
        }
        cell.contentConfiguration = content
        cell.accessoryType = accessory
        return cell
    }
}

// MARK: UICollectionView, compositional list

struct UIKitCollectionScreen: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> UIViewController { CollectionViewController() }
    func updateUIViewController(_ vc: UIViewController, context: Context) {}
}

final class CollectionViewController: UIViewController {
    var dataSource: UICollectionViewDiffableDataSource<Int, String>!

    override func viewDidLoad() {
        super.viewDidLoad()
        var config = UICollectionLayoutListConfiguration(appearance: .insetGrouped)
        config.headerMode = .supplementary
        let layout = UICollectionViewCompositionalLayout.list(using: config)
        let cv = UICollectionView(frame: view.bounds, collectionViewLayout: layout)
        cv.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        view.addSubview(cv)

        let cellReg = UICollectionView.CellRegistration<UICollectionViewListCell, String> { cell, _, item in
            var c = cell.defaultContentConfiguration()
            c.text = item
            c.secondaryText = "Subtitle for \(item)"
            c.image = UIImage(systemName: "doc.text")
            cell.contentConfiguration = c
            cell.accessories = [.disclosureIndicator()]
        }
        let headerReg = UICollectionView.SupplementaryRegistration<UICollectionViewListCell>(elementKind: UICollectionView.elementKindSectionHeader) { header, _, indexPath in
            var c = header.defaultContentConfiguration()
            c.text = "Section \(indexPath.section + 1)"
            header.contentConfiguration = c
        }
        dataSource = UICollectionViewDiffableDataSource<Int, String>(collectionView: cv) { cv, indexPath, item in
            cv.dequeueConfiguredReusableCell(using: cellReg, for: indexPath, item: item)
        }
        dataSource.supplementaryViewProvider = { cv, _, indexPath in
            cv.dequeueConfiguredReusableSupplementary(using: headerReg, for: indexPath)
        }
        var snap = NSDiffableDataSourceSnapshot<Int, String>()
        snap.appendSections([0, 1])
        snap.appendItems(["Alpha", "Beta", "Gamma"], toSection: 0)
        snap.appendItems(["Delta", "Epsilon"], toSection: 1)
        dataSource.apply(snap, animatingDifferences: false)
    }
}

// MARK: UINavigationController with a search controller and toolbar

struct UIKitNavigationScreen: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> UIViewController {
        let root = UIViewController()
        root.view.backgroundColor = .systemBackground
        root.title = "Documents"
        root.navigationItem.rightBarButtonItem = UIBarButtonItem(systemItem: .add)
        root.navigationItem.leftBarButtonItem = UIBarButtonItem(title: "Select", style: .plain, target: nil, action: nil)
        root.navigationItem.searchController = UISearchController(searchResultsController: nil)
        root.navigationItem.hidesSearchBarWhenScrolling = false
        root.toolbarItems = [UIBarButtonItem(systemItem: .trash), UIBarButtonItem(systemItem: .flexibleSpace),
                             UIBarButtonItem(title: "3 items", style: .plain, target: nil, action: nil),
                             UIBarButtonItem(systemItem: .flexibleSpace), UIBarButtonItem(systemItem: .compose)]
        let label = UILabel()
        label.text = "UIKit navigation content"
        label.translatesAutoresizingMaskIntoConstraints = false
        root.view.addSubview(label)
        NSLayoutConstraint.activate([
            label.centerXAnchor.constraint(equalTo: root.view.centerXAnchor),
            label.centerYAnchor.constraint(equalTo: root.view.centerYAnchor),
        ])
        let nav = UINavigationController(rootViewController: root)
        nav.navigationBar.prefersLargeTitles = true
        nav.isToolbarHidden = false
        return nav
    }
    func updateUIViewController(_ vc: UIViewController, context: Context) {}
}
