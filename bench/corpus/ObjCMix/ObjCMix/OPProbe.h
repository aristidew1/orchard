// OPProbe: the Objective-C counterpart of ProbeKit's ProbeCore.
//
// Every probe prints one line:   ORCHARD-PROBE {"k":"<key>","v":<value>}
// and the run ends with:         ORCHARD-PROBE-DONE {"count":N}
// Keys starting with "info." are recorded but excluded from parity scoring.
//
// JSON is built from C strings with a hand-written escaper (no NSJSONSerialization, no -description,
// no NSString formatting), so that the output channel never depends on the behaviour being measured.

#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

#ifdef __cplusplus
extern "C" {
#endif

/// A JSON fragment (UTF-8). Fragments live until the process exits; a probe run is short.
typedef const char *OPJ;

OPJ OPJNull(void);
OPJ OPJBool(BOOL v);
OPJ OPJInt(long long v);
OPJ OPJUInt(unsigned long long v);
/// Shortest representation that round-trips (like Swift's description); NaN/Inf become strings.
OPJ OPJDouble(double v);
/// A JSON string from UTF-8 bytes; NULL becomes null.
OPJ OPJCString(const char *_Nullable s);
/// A JSON string from an NSString (through -UTF8String only); nil becomes null.
OPJ OPJString(NSString *_Nullable s);
/// [a, b, ...]: fragments, terminated by NULL.
OPJ OPJArray(OPJ _Nullable first, ...) __attribute__((sentinel));
/// {"k1": v1, "k2": v2, ...}: alternating C-string keys and fragments, terminated by NULL.
OPJ OPJObject(const char *_Nullable firstKey, ...) __attribute__((sentinel));
/// An array of strings (elements that are not NSString are reported as null).
OPJ OPJStrings(NSArray *_Nullable strings);
/// A growable array builder for loops: Init, Add..., Finish.
typedef struct OPJList { char *_Nullable buf; size_t len, cap; int n; } OPJList;
void OPJListInit(OPJList *list);
void OPJListAdd(OPJList *list, OPJ item);
OPJ OPJListFinish(OPJList *list);

void OPBegin(const char *app);
void OPEmit(const char *key, OPJ value);
/// Runs body; an Objective-C exception escaping it is reported as {"exception": name, "reason": reason}.
void OPRun(const char *key, OPJ (^body)(void));
void OPDone(void);
int OPCount(void);

#ifdef __cplusplus
}
#endif

NS_ASSUME_NONNULL_END
