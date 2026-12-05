// The probe suites. Each one prints its probes through OPProbe.

#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

FOUNDATION_EXTERN void OPRunAppProbes(UIViewController *controller);  // AppProbes.m
FOUNDATION_EXTERN void OPRunRuntimeProbes(void);                      // RuntimeProbes.m
FOUNDATION_EXTERN void OPRunFoundationProbes(void);                   // FoundationProbes.m
FOUNDATION_EXTERN void OPRunDispatchProbes(void);                     // DispatchProbes.m
FOUNDATION_EXTERN void OPRunCxxProbes(void);                          // CxxProbes.mm (Objective-C++)
FOUNDATION_EXTERN void OPRunCProbes(void);                            // AppProbes.m, over cprobes.c

NS_ASSUME_NONNULL_END
