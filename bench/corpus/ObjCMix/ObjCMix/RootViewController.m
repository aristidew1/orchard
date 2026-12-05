#import "RootViewController.h"
#import "OPProbe.h"
#import "ProbeSuites.h"

@interface RootViewController ()
@property (nonatomic, strong) UILabel *statusLabel;
@property (nonatomic, strong) UILabel *countLabel;
@property (nonatomic) NSInteger taps;
@property (nonatomic) BOOL started;
@end

@implementation RootViewController

- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"ObjCMix";
    self.view.backgroundColor = [UIColor systemBackgroundColor];

    UILabel *title = [[UILabel alloc] init];
    title.text = @"Objective-C · C++ · C";
    title.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle2];

    self.statusLabel = [[UILabel alloc] init];
    self.statusLabel.text = @"Running probes…";
    self.statusLabel.accessibilityIdentifier = @"statusLabel";

    self.countLabel = [[UILabel alloc] init];
    self.countLabel.text = @"Count: 0";
    self.countLabel.accessibilityIdentifier = @"countLabel";

    UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
    [button setTitle:@"Tap me" forState:UIControlStateNormal];
    button.accessibilityIdentifier = @"tapButton";
    [button addTarget:self action:@selector(tapped:) forControlEvents:UIControlEventTouchUpInside];

    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[title, self.statusLabel, self.countLabel, button]];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.alignment = UIStackViewAlignmentCenter;
    stack.spacing = 16;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:stack];
    [NSLayoutConstraint activateConstraints:@[
        [stack.centerXAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerXAnchor],
        [stack.centerYAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.centerYAnchor],
    ]];
}

- (void)viewDidAppear:(BOOL)animated {
    [super viewDidAppear:animated];
    if (self.started) {
        return;
    }
    self.started = YES;
    // Let the first layout pass finish so that the window and its scene exist.
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.5 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        [self runProbes];
    });
}

- (void)runProbes {
    OPBegin("ObjCMix");
    OPRunAppProbes(self);
    OPRunRuntimeProbes();
    OPRunFoundationProbes();
    OPRunDispatchProbes();
    OPRunCxxProbes();
    OPRunCProbes();
    OPDone();
    self.statusLabel.text = [NSString stringWithFormat:@"Done: %d probes", OPCount()];
    if ([[NSUserDefaults standardUserDefaults] boolForKey:@"OrchardExitAfterProbes"]) {
        exit(0);
    }
}

- (void)tapped:(id)sender {
    self.taps += 1;
    self.countLabel.text = [NSString stringWithFormat:@"Count: %ld", (long)self.taps];
}

@end
