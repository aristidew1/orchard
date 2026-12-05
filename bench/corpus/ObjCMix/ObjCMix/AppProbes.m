// The app itself (bundle, delegates, view hierarchy) and the plain C helpers of cprobes.c.

#import <UIKit/UIKit.h>

#import "OPProbe.h"
#import "ProbeSuites.h"
#import "cprobes.h"

#include <stdio.h>
#include <string.h>

void OPRunAppProbes(UIViewController *controller) {
    OPRun("app.bundle", ^OPJ {
        NSBundle *main = [NSBundle mainBundle];
        return OPJObject("identifier", OPJString(main.bundleIdentifier),
                         "name", OPJString([main objectForInfoDictionaryKey:@"CFBundleName"]),
                         "executable", OPJString([main objectForInfoDictionaryKey:@"CFBundleExecutable"]),
                         "version", OPJString([main objectForInfoDictionaryKey:@"CFBundleShortVersionString"]),
                         "build", OPJString([main objectForInfoDictionaryKey:@"CFBundleVersion"]), NULL);
    });
    OPRun("app.sceneManifest", ^OPJ {
        NSDictionary *manifest = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"UIApplicationSceneManifest"];
        NSArray *configs = manifest[@"UISceneConfigurations"][@"UIWindowSceneSessionRoleApplication"];
        NSDictionary *first = configs.firstObject;
        return OPJObject("multipleScenes", OPJBool([manifest[@"UIApplicationSupportsMultipleScenes"] boolValue]),
                         "configurationName", OPJString(first[@"UISceneConfigurationName"]),
                         "delegateClass", OPJString(first[@"UISceneDelegateClassName"]), NULL);
    });
    OPRun("app.delegates", ^OPJ {
        UIApplication *app = [UIApplication sharedApplication];
        UIWindowScene *scene = controller.view.window.windowScene;
        return OPJObject("appDelegate", OPJString(NSStringFromClass([app.delegate class])),
                         "sceneDelegate", OPJString(NSStringFromClass([scene.delegate class])),
                         "connectedScenes", OPJInt((long long)app.connectedScenes.count),
                         "rootController", OPJString(NSStringFromClass([controller.view.window.rootViewController class])),
                         "topController", OPJString(NSStringFromClass([controller class])),
                         "navigationTitle", OPJString(controller.navigationItem.title),
                         "isKeyWindow", OPJBool(controller.view.window.isKeyWindow),
                         "systemName", OPJString([UIDevice currentDevice].systemName), NULL);
    });
    OPRun("app.viewHierarchy", ^OPJ {
        UIStackView *stack = nil;
        for (UIView *v in controller.view.subviews) {
            if ([v isKindOfClass:[UIStackView class]]) stack = (UIStackView *)v;
        }
        NSMutableArray *kinds = [NSMutableArray array];
        for (UIView *v in stack.arrangedSubviews) [kinds addObject:NSStringFromClass([v class])];
        return OPJObject("arranged", OPJStrings(kinds), "axisVertical", OPJBool(stack.axis == UILayoutConstraintAxisVertical),
                         "spacing", OPJDouble(stack.spacing), NULL);
    });
    OPEmit("info.screenScale", OPJDouble([UIScreen mainScreen].scale));
    OPEmit("info.systemVersion", OPJString([UIDevice currentDevice].systemVersion));
}

void OPRunCProbes(void) {
    OPRun("c.crc32", ^OPJ {
        const char *text = "The quick brown fox jumps over the lazy dog";
        return OPJObject("fox", OPJUInt(op_c_crc32(text, strlen(text))), "check", OPJUInt(op_c_crc32("123456789", 9)),
                         "empty", OPJUInt(op_c_crc32("", 0)), NULL);
    });
    OPRun("c.fnv1a", ^OPJ {
        char hex[32];
        snprintf(hex, sizeof hex, "%016llx", (unsigned long long)op_c_fnv1a("orchard"));
        return OPJCString(hex);
    });
    OPRun("c.format", ^OPJ {
        char buf[128];
        int n = op_c_format(buf, sizeof buf);
        return OPJObject("text", OPJCString(buf), "length", OPJInt(n), NULL);
    });
    OPRun("c.qsort", ^OPJ {
        char buf[128];
        op_c_sorted(buf, sizeof buf);
        return OPJCString(buf);
    });
    OPRun("c.parse", ^OPJ {
        char buf[256];
        op_c_parse(buf, sizeof buf);
        return OPJCString(buf);
    });
    OPRun("c.math", ^OPJ {
        char buf[512];
        op_c_math(buf, sizeof buf);
        return OPJCString(buf);
    });
    OPRun("c.integers", ^OPJ {
        char buf[256];
        op_c_integers(buf, sizeof buf);
        return OPJCString(buf);
    });
    // Struct layout and pointer sizes depend on the CPU architecture (x86_64 vs arm64): informational.
    char layout[128];
    op_c_layout(layout, sizeof layout);
    OPEmit("info.c.layout", OPJCString(layout));
#if defined(__arm64__)
    OPEmit("info.arch", OPJCString("arm64"));
#elif defined(__x86_64__)
    OPEmit("info.arch", OPJCString("x86_64"));
#else
    OPEmit("info.arch", OPJCString("other"));
#endif
}
