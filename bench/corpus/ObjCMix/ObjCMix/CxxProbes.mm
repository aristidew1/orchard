// Objective-C++: std::string / std::vector / std::map, C++ exceptions thrown and caught inside C++
// (with RAII unwinding), C++ objects as Objective-C instance variables, and string bridging.

#import <Foundation/Foundation.h>

#include <algorithm>
#include <cctype>
#include <exception>
#include <iomanip>
#include <map>
#include <memory>
#include <numeric>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#import "OPProbe.h"
#import "ProbeSuites.h"

namespace orchard {

static std::vector<std::string> &lifecycleLog() {
    static std::vector<std::string> log;
    return log;
}

/// Logs construction and destruction, so that unwinding order is visible.
struct Tracer {
    std::string name;
    explicit Tracer(std::string n) : name(std::move(n)) { lifecycleLog().push_back("ctor:" + name); }
    Tracer() : Tracer("box") {}
    ~Tracer() { lifecycleLog().push_back("dtor:" + name); }
    Tracer(const Tracer &) = delete;
    Tracer &operator=(const Tracer &) = delete;
};

struct ProbeError : std::runtime_error {
    int code;
    ProbeError(const std::string &what, int c) : std::runtime_error(what), code(c) {}
};

static std::string join(const std::vector<std::string> &parts, const std::string &sep) {
    std::string out;
    for (size_t i = 0; i < parts.size(); i++) {
        if (i) out += sep;
        out += parts[i];
    }
    return out;
}

static OPJ strings(const std::vector<std::string> &values) {
    OPJList list;
    OPJListInit(&list);
    for (const auto &v : values) OPJListAdd(&list, OPJCString(v.c_str()));
    return OPJListFinish(&list);
}

static OPJ ints(const std::vector<int> &values) {
    OPJList list;
    OPJListInit(&list);
    for (int v : values) OPJListAdd(&list, OPJInt(v));
    return OPJListFinish(&list);
}

static void throwNested(int depth) {
    Tracer t("level" + std::to_string(depth));
    if (depth == 2) throw ProbeError("too deep", depth);
    throwNested(depth + 1);
}

}  // namespace orchard

/// An Objective-C class with C++ instance variables: the runtime must run their constructors
/// (.cxx_construct) on alloc and their destructors (.cxx_destruct) on dealloc.
@interface OPCxxBox : NSObject
- (void)add:(NSString *)item;
- (NSUInteger)count;
- (NSString *)joined;
@end

@implementation OPCxxBox {
    std::vector<std::string> _items;
    orchard::Tracer _tracer;
}

- (instancetype)init {
    self = [super init];
    return self;
}

- (void)add:(NSString *)item {
    _items.push_back(item.UTF8String);
}

- (NSUInteger)count {
    return _items.size();
}

- (NSString *)joined {
    return [NSString stringWithUTF8String:orchard::join(_items, "/").c_str()];
}

@end

void OPRunCxxProbes(void) {
    using namespace orchard;

    OPRun("cxx.vector", ^OPJ {
        std::vector<int> v{5, 3, 9, 1, 7, 3};
        std::sort(v.begin(), v.end());
        auto last = std::unique(v.begin(), v.end());
        v.erase(last, v.end());
        int sum = std::accumulate(v.begin(), v.end(), 0);
        std::vector<int> squares(v.size());
        std::transform(v.begin(), v.end(), squares.begin(), [](int x) { return x * x; });
        auto found = std::lower_bound(v.begin(), v.end(), 6);
        std::vector<int> reversed(v.rbegin(), v.rend());
        return OPJObject("sortedUnique", ints(v), "sum", OPJInt(sum), "squares", ints(squares),
                         "lowerBound6", OPJInt(found == v.end() ? -1 : *found), "reversed", ints(reversed), NULL);
    });
    OPRun("cxx.string", ^OPJ {
        std::string s = "Hello";
        s += ", C++";
        s.insert(0, ">> ");
        std::string upper = s;
        std::transform(upper.begin(), upper.end(), upper.begin(), [](unsigned char c) { return (char)std::toupper(c); });
        size_t pos = s.find("C++");
        std::string sub = s.substr(3, 5);
        std::vector<std::string> words{"pear", "apple", "fig"};
        std::sort(words.begin(), words.end());
        return OPJObject("value", OPJCString(s.c_str()), "upper", OPJCString(upper.c_str()), "find", OPJInt((long long)pos),
                         "substr", OPJCString(sub.c_str()), "npos", OPJBool(s.find("zzz") == std::string::npos),
                         "toString", strings({std::to_string(42), std::to_string(-7L), std::to_string(3.5), std::to_string(1e-7)}),
                         "stoi", OPJInt(std::stoi("  -123xyz")), "joined", OPJCString(join(words, ",").c_str()), NULL);
    });
    OPRun("cxx.stream", ^OPJ {
        std::ostringstream os;
        os << std::fixed << std::setprecision(3) << 3.14159 << ' ' << std::hex << 255 << ' ' << std::dec << std::setw(6)
           << std::setfill('*') << 42 << ' ' << std::scientific << 12345.678 << ' ' << std::boolalpha << true;
        std::istringstream is("10 20 thirty 40");
        std::vector<int> parsed;
        int n;
        while (is >> n) parsed.push_back(n);
        return OPJObject("formatted", OPJCString(os.str().c_str()), "parsedUntilFailure", ints(parsed), NULL);
    });
    OPRun("cxx.map", ^OPJ {
        std::map<std::string, int> counts;
        for (const char *w : {"delta", "alpha", "charlie", "alpha", "bravo", "delta", "alpha"}) counts[w] += 1;
        std::vector<std::string> rows;
        for (const auto &kv : counts) rows.push_back(kv.first + "=" + std::to_string(kv.second));
        return OPJObject("ordered", strings(rows), "size", OPJInt((long long)counts.size()),
                         "hasEcho", OPJBool(counts.count("echo") != 0), NULL);
    });
    OPRun("cxx.exception.caught", ^OPJ {
        std::string what;
        std::string type;
        try {
            throw std::runtime_error("boom from C++");
        } catch (const std::logic_error &e) {
            type = "logic_error";
            what = e.what();
        } catch (const std::exception &e) {
            type = "exception";
            what = e.what();
        }
        return OPJObject("type", OPJCString(type.c_str()), "what", OPJCString(what.c_str()), NULL);
    });
    OPRun("cxx.exception.outOfRange", ^OPJ {
        std::vector<int> v{1, 2, 3};
        try {
            (void)v.at(10);
        } catch (const std::out_of_range &e) {
            return OPJObject("caught", OPJBool(true), "isLogicError", OPJBool(dynamic_cast<const std::logic_error *>(&e) != nullptr), NULL);
        }
        return OPJObject("caught", OPJBool(false), NULL);
    });
    OPRun("cxx.exception.unwinding", ^OPJ {
        lifecycleLog().clear();
        int code = 0;
        std::string what;
        try {
            Tracer outer("outer");
            throwNested(0);
        } catch (const ProbeError &e) {
            code = e.code;
            what = e.what();
            lifecycleLog().push_back("caught");
        }
        std::vector<std::string> log = lifecycleLog();
        lifecycleLog().clear();
        return OPJObject("code", OPJInt(code), "what", OPJCString(what.c_str()), "log", strings(log), NULL);
    });
    OPRun("cxx.exception.rethrow", ^OPJ {
        std::vector<std::string> trace;
        try {
            try {
                throw 42;
            } catch (int value) {
                trace.push_back("inner:" + std::to_string(value));
                throw;
            }
        } catch (...) {
            trace.push_back("outer:any");
        }
        try {
            std::rethrow_exception(std::make_exception_ptr(ProbeError("stored", 7)));
        } catch (const ProbeError &e) {
            trace.push_back(std::string("ptr:") + e.what() + ":" + std::to_string(e.code));
        }
        return strings(trace);
    });
    OPRun("cxx.exception.objcInCatchAll", ^OPJ {
        std::string result = "not caught";
        try {
            [NSException raise:@"OPObjCFromCxx" format:@"raised inside C++ try"];
        } catch (...) {
            result = "caught by catch(...)";
        }
        return OPJCString(result.c_str());
    });
    OPRun("cxx.smartPointers", ^OPJ {
        lifecycleLog().clear();
        long useCount = 0;
        {
            auto shared = std::make_shared<Tracer>("shared");
            std::weak_ptr<Tracer> weak = shared;
            {
                auto copy = shared;
                useCount = shared.use_count();
            }
            auto unique = std::make_unique<Tracer>("unique");
            unique.reset();
            lifecycleLog().push_back(weak.expired() ? "weak-expired" : "weak-alive");
        }
        std::vector<std::string> log = lifecycleLog();
        lifecycleLog().clear();
        return OPJObject("useCount", OPJInt(useCount), "log", strings(log), NULL);
    });
    OPRun("cxx.objcIvars", ^OPJ {
        lifecycleLog().clear();
        NSString *joined = nil;
        NSUInteger count = 0;
        @autoreleasepool {
            OPCxxBox *box = [[OPCxxBox alloc] init];
            [box add:@"alpha"];
            [box add:@"béta"];
            [box add:@"gamma"];
            count = box.count;
            joined = box.joined;
            box = nil;
        }
        std::vector<std::string> log = lifecycleLog();
        lifecycleLog().clear();
        return OPJObject("count", OPJInt((long long)count), "joined", OPJString(joined), "tracerLog", strings(log), NULL);
    });
    OPRun("cxx.bridging", ^OPJ {
        NSString *ns = @"café ☕";
        std::string utf8 = ns.UTF8String;
        std::u16string utf16;
        for (NSUInteger i = 0; i < ns.length; i++) utf16.push_back((char16_t)[ns characterAtIndex:i]);
        NSString *back = [[NSString alloc] initWithBytes:utf8.data() length:utf8.size() encoding:NSUTF8StringEncoding];
        auto lambdaCount = [&](char c) { return std::count(utf8.begin(), utf8.end(), c); };
        return OPJObject("utf8Bytes", OPJInt((long long)utf8.size()), "utf16Units", OPJInt((long long)utf16.size()),
                         "roundTrip", OPJBool([back isEqualToString:ns]), "countC", OPJInt((long long)lambdaCount('c')), NULL);
    });
}
