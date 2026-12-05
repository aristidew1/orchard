// ObjCMix: an Objective-C UIKit app (with Objective-C++ and C sources) that prints
// deterministic runtime / Foundation probes, then stays on screen
// (or exits when launched with -OrchardExitAfterProbes YES).

#import <UIKit/UIKit.h>
#import "AppDelegate.h"

int main(int argc, char * argv[]) {
    NSString * appDelegateClassName;
    @autoreleasepool {
        setvbuf(stdout, NULL, _IOLBF, 0);
        appDelegateClassName = NSStringFromClass([AppDelegate class]);
    }
    return UIApplicationMain(argc, argv, nil, appDelegateClassName);
}
