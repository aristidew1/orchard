// Objective-C runtime behaviour: classes, protocols, method lists, swizzling, associated objects,
// exceptions, weak references under ARC, blocks.

#import <Foundation/Foundation.h>
#import <objc/message.h>
#import <objc/runtime.h>

#import "OPProbe.h"
#import "ProbeSuites.h"

// MARK: - test classes

@protocol OPGreeter <NSObject>
- (NSString *)greet;
@optional
- (NSString *)farewell;
@end

@interface OPAnimal : NSObject
@property (nonatomic, copy) NSString *name;
@property (nonatomic, readonly) NSInteger legs;
- (NSString *)speak;
+ (NSString *)kingdom;
@end

@implementation OPAnimal
- (NSInteger)legs { return 4; }
- (NSString *)speak { return @"..."; }
+ (NSString *)kingdom { return @"Animalia"; }
@end

@interface OPDog : OPAnimal <OPGreeter>
@end

@implementation OPDog
- (NSString *)speak { return @"Woof"; }
- (NSString *)greet { return [NSString stringWithFormat:@"Hello from %@", self.name]; }
@end

/// A private class (declared only in this file) whose methods get swizzled.
@interface _OPSecretGreeter : NSObject
- (NSString *)original;
- (NSString *)replacement;
@end

@implementation _OPSecretGreeter
- (NSString *)original { return @"original"; }
- (NSString *)replacement { return @"replacement"; }
@end

/// Records deallocation order in a shared log.
static NSMutableArray<NSString *> *OPDeallocLog;

@interface OPTracked : NSObject
@property (nonatomic, copy) NSString *tag;
@property (nonatomic, strong) OPTracked *child;
@end

@implementation OPTracked
- (void)dealloc {
    [OPDeallocLog addObject:self.tag ?: @"?"];
}
@end

// MARK: - helpers

static OPJ OPJSortedMethodNames(Class cls) {
    unsigned int n = 0;
    Method *methods = class_copyMethodList(cls, &n);
    NSMutableArray<NSString *> *names = [NSMutableArray array];
    for (unsigned int i = 0; i < n; i++) {
        [names addObject:NSStringFromSelector(method_getName(methods[i]))];
    }
    free(methods);
    [names sortUsingSelector:@selector(compare:)];
    return OPJStrings(names);
}

/// Exception reasons can contain object addresses ("... sent to instance 0x6000..."); keep the text before them.
static NSString *OPStripAddress(NSString *reason) {
    if (!reason) return nil;
    NSRange r = [reason rangeOfString:@" 0x"];
    return r.location == NSNotFound ? reason : [reason substringToIndex:r.location];
}

static OPJ OPJException(NSException *e) {
    return OPJObject("name", OPJString(e.name), "reason", OPJString(OPStripAddress(e.reason)), NULL);
}

// MARK: - probes

static void classes(void) {
    OPRun("runtime.class.names", ^OPJ {
        return OPJObject("dog", OPJCString(class_getName([OPDog class])),
                         "super", OPJCString(class_getName(class_getSuperclass([OPDog class]))),
                         "root", OPJCString(class_getName(class_getSuperclass([OPAnimal class]))),
                         "fromString", OPJString(NSStringFromClass(NSClassFromString(@"OPDog"))),
                         "missing", OPJBool(NSClassFromString(@"OPNoSuchClass") == Nil),
                         "metaIsMeta", OPJBool(class_isMetaClass(object_getClass([OPDog class]))),
                         "instanceSize", OPJInt((long long)class_getInstanceSize([OPAnimal class])), NULL);
    });
    OPRun("runtime.respondsToSelector", ^OPJ {
        OPDog *dog = [[OPDog alloc] init];
        return OPJObject("speak", OPJBool([dog respondsToSelector:@selector(speak)]),
                         "greet", OPJBool([dog respondsToSelector:@selector(greet)]),
                         "farewell", OPJBool([dog respondsToSelector:@selector(farewell)]),
                         "setName", OPJBool([dog respondsToSelector:@selector(setName:)]),
                         "setLegs", OPJBool([dog respondsToSelector:NSSelectorFromString(@"setLegs:")]),
                         "classKingdom", OPJBool([OPDog respondsToSelector:@selector(kingdom)]),
                         "instancesGreet", OPJBool([OPAnimal instancesRespondToSelector:@selector(greet)]), NULL);
    });
    OPRun("runtime.protocols", ^OPJ {
        unsigned int n = 0;
        Protocol * __unsafe_unretained *list = class_copyProtocolList([OPDog class], &n);
        NSMutableArray *names = [NSMutableArray array];
        for (unsigned int i = 0; i < n; i++) [names addObject:@(protocol_getName(list[i]))];
        free(list);
        struct objc_method_description req = protocol_getMethodDescription(@protocol(OPGreeter), @selector(greet), YES, YES);
        struct objc_method_description opt = protocol_getMethodDescription(@protocol(OPGreeter), @selector(farewell), NO, YES);
        return OPJObject("dogConforms", OPJBool([OPDog conformsToProtocol:@protocol(OPGreeter)]),
                         "animalConforms", OPJBool([OPAnimal conformsToProtocol:@protocol(OPGreeter)]),
                         "nsobjectProtocol", OPJBool([OPDog conformsToProtocol:@protocol(NSObject)]),
                         "list", OPJStrings(names),
                         "requiredTypes", OPJCString(req.types),
                         "optionalTypes", OPJCString(opt.types), NULL);
    });
    OPRun("runtime.methods", ^OPJ {
        return OPJObject("animal", OPJSortedMethodNames([OPAnimal class]),
                         "dog", OPJSortedMethodNames([OPDog class]),
                         "animalClassMethods", OPJSortedMethodNames(object_getClass([OPAnimal class])),
                         "speakTypes", OPJCString(method_getTypeEncoding(class_getInstanceMethod([OPDog class], @selector(speak)))),
                         "setNameTypes", OPJCString(method_getTypeEncoding(class_getInstanceMethod([OPAnimal class], @selector(setName:)))),
                         "legsArgs", OPJInt(method_getNumberOfArguments(class_getInstanceMethod([OPAnimal class], @selector(legs)))), NULL);
    });
    OPRun("runtime.properties", ^OPJ {
        unsigned int n = 0;
        objc_property_t *props = class_copyPropertyList([OPAnimal class], &n);
        NSMutableArray *rows = [NSMutableArray array];
        for (unsigned int i = 0; i < n; i++) {
            [rows addObject:[NSString stringWithFormat:@"%s=%s", property_getName(props[i]), property_getAttributes(props[i])]];
        }
        free(props);
        [rows sortUsingSelector:@selector(compare:)];
        unsigned int ni = 0;
        Ivar *ivars = class_copyIvarList([OPAnimal class], &ni);
        NSMutableArray *ivarRows = [NSMutableArray array];
        for (unsigned int i = 0; i < ni; i++) {
            [ivarRows addObject:[NSString stringWithFormat:@"%s:%s", ivar_getName(ivars[i]), ivar_getTypeEncoding(ivars[i])]];
        }
        free(ivars);
        [ivarRows sortUsingSelector:@selector(compare:)];
        return OPJObject("properties", OPJStrings(rows), "ivars", OPJStrings(ivarRows), NULL);
    });
    OPRun("runtime.typeEncodings", ^OPJ {
        return OPJStrings(@[@(@encode(int)), @(@encode(long)), @(@encode(unsigned long long)), @(@encode(BOOL)),
                            @(@encode(double)), @(@encode(CGRect)), @(@encode(id)), @(@encode(SEL)), @(@encode(Class)),
                            @(@encode(char *)), @(@encode(NSRange))]);
    });
}

static void swizzling(void) {
    OPRun("runtime.swizzle", ^OPJ {
        Class cls = NSClassFromString(@"_OPSecretGreeter");
        id obj = [[cls alloc] init];
        NSString *before = [obj original];
        Method m1 = class_getInstanceMethod(cls, @selector(original));
        Method m2 = class_getInstanceMethod(cls, @selector(replacement));
        method_exchangeImplementations(m1, m2);
        NSString *afterOriginal = [obj original];
        NSString *afterReplacement = [obj replacement];
        method_exchangeImplementations(m1, m2);
        NSString *restored = [obj original];
        return OPJObject("before", OPJString(before), "afterOriginal", OPJString(afterOriginal),
                         "afterReplacement", OPJString(afterReplacement), "restored", OPJString(restored), NULL);
    });
    OPRun("runtime.setImplementation", ^OPJ {
        Class cls = [_OPSecretGreeter class];
        Method m = class_getInstanceMethod(cls, @selector(replacement));
        IMP block = imp_implementationWithBlock(^NSString *(id self_) { return @"from block"; });
        IMP old = method_setImplementation(m, block);
        NSString *patched = [[[_OPSecretGreeter alloc] init] replacement];
        method_setImplementation(m, old);
        NSString *back = [[[_OPSecretGreeter alloc] init] replacement];
        return OPJObject("patched", OPJString(patched), "back", OPJString(back), NULL);
    });
    OPRun("runtime.addMethod", ^OPJ {
        SEL sel = NSSelectorFromString(@"opDynamicGreeting");
        BOOL before = [OPDog instancesRespondToSelector:sel];
        IMP imp = imp_implementationWithBlock(^NSString *(OPDog *dog) { return [@"dynamic " stringByAppendingString:dog.name]; });
        BOOL added = class_addMethod([OPDog class], sel, imp, "@@:");
        BOOL addedAgain = class_addMethod([OPDog class], sel, imp, "@@:");
        OPDog *dog = [[OPDog alloc] init];
        dog.name = @"Rex";
        NSString *result = ((NSString * (*)(id, SEL))objc_msgSend)(dog, sel);
        return OPJObject("before", OPJBool(before), "added", OPJBool(added), "addedAgain", OPJBool(addedAgain),
                         "result", OPJString(result), NULL);
    });
    OPRun("runtime.allocateClassPair", ^OPJ {
        Class cls = objc_allocateClassPair([NSObject class], "OPRuntimeMadeClass", 0);
        if (!cls) cls = NSClassFromString(@"OPRuntimeMadeClass");  // already registered by an earlier run
        else {
            class_addIvar(cls, "_value", sizeof(int), 2 /* log2(alignof(int)) */, @encode(int));
            class_addMethod(cls, NSSelectorFromString(@"answer"),
                            imp_implementationWithBlock(^NSInteger(id self_) { return 42; }), "q@:");
            objc_registerClassPair(cls);
        }
        id obj = [[cls alloc] init];
        NSInteger answer = ((NSInteger (*)(id, SEL))objc_msgSend)(obj, NSSelectorFromString(@"answer"));
        Ivar ivar = class_getInstanceVariable(cls, "_value");
        return OPJObject("name", OPJString(NSStringFromClass([obj class])),
                         "super", OPJCString(class_getName(class_getSuperclass(cls))),
                         "answer", OPJInt(answer),
                         "ivar", OPJCString(ivar ? ivar_getName(ivar) : NULL),
                         "ivarType", OPJCString(ivar ? ivar_getTypeEncoding(ivar) : NULL), NULL);
    });
}

static const void *OPKeyRetain = &OPKeyRetain;
static const void *OPKeyCopy = &OPKeyCopy;
static const void *OPKeyAssign = &OPKeyAssign;

static void associatedObjects(void) {
    OPRun("runtime.associatedObjects", ^OPJ {
        NSObject *host = [[NSObject alloc] init];
        NSMutableString *mutable = [NSMutableString stringWithString:@"first"];
        objc_setAssociatedObject(host, OPKeyRetain, mutable, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        objc_setAssociatedObject(host, OPKeyCopy, mutable, OBJC_ASSOCIATION_COPY_NONATOMIC);
        objc_setAssociatedObject(host, OPKeyAssign, @"constant", OBJC_ASSOCIATION_ASSIGN);
        [mutable appendString:@"+more"];
        NSString *retained = objc_getAssociatedObject(host, OPKeyRetain);
        NSString *copied = objc_getAssociatedObject(host, OPKeyCopy);
        NSString *assigned = objc_getAssociatedObject(host, OPKeyAssign);
        objc_setAssociatedObject(host, OPKeyRetain, nil, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        BOOL clearedOne = objc_getAssociatedObject(host, OPKeyRetain) == nil;
        objc_removeAssociatedObjects(host);
        BOOL clearedAll = objc_getAssociatedObject(host, OPKeyCopy) == nil;
        return OPJObject("retained", OPJString(retained), "copied", OPJString(copied), "assigned", OPJString(assigned),
                         "clearedOne", OPJBool(clearedOne), "clearedAll", OPJBool(clearedAll), NULL);
    });
    OPRun("runtime.associatedObjects.releasedWithHost", ^OPJ {
        __weak id weakValue = nil;
        @autoreleasepool {
            NSObject *host = [[NSObject alloc] init];
            NSObject *value = [[NSObject alloc] init];
            weakValue = value;
            objc_setAssociatedObject(host, OPKeyRetain, value, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            value = nil;
            BOOL keptByHost = weakValue != nil;
            if (!keptByHost) return OPJCString("released too early");
            host = nil;
        }
        return OPJObject("releasedWithHost", OPJBool(weakValue == nil), NULL);
    });
}

static void exceptions(void) {
    OPRun("runtime.exception.raise", ^OPJ {
        __block BOOL finallyRan = NO;
        NSException *caught = nil;
        @try {
            [NSException raise:@"OPCustomException" format:@"code %d: %@", 42, @"boom"];
        } @catch (NSException *e) {
            caught = e;
        } @finally {
            finallyRan = YES;
        }
        return OPJObject("name", OPJString(caught.name), "reason", OPJString(caught.reason),
                         "userInfoNil", OPJBool(caught.userInfo == nil), "finally", OPJBool(finallyRan),
                         "isNSException", OPJBool([caught isMemberOfClass:[NSException class]]), NULL);
    });
    OPRun("runtime.exception.userInfo", ^OPJ {
        @try {
            @throw [NSException exceptionWithName:@"OPInfoException" reason:@"with info" userInfo:@{@"answer": @42}];
        } @catch (NSException *e) {
            return OPJObject("name", OPJString(e.name), "reason", OPJString(e.reason),
                             "answer", OPJInt([e.userInfo[@"answer"] integerValue]), NULL);
        }
        return OPJNull();
    });
    OPRun("runtime.exception.range", ^OPJ {
        NSArray *array = [NSArray arrayWithObjects:@"a", @"b", nil];
        @try {
            (void)[array objectAtIndex:5];
        } @catch (NSException *e) {
            return OPJException(e);
        }
        return OPJNull();
    });
    OPRun("runtime.exception.emptyArray", ^OPJ {
        NSArray *array = [NSArray array];
        @try {
            (void)array[0];
        } @catch (NSException *e) {
            return OPJException(e);
        }
        return OPJNull();
    });
    OPRun("runtime.exception.nilKey", ^OPJ {
        NSMutableDictionary *d = [NSMutableDictionary dictionary];
        NSString *key = [[NSArray array] firstObject];  // nil at run time
        @try {
            [d setObject:@1 forKey:key];
        } @catch (NSException *e) {
            return OPJException(e);
        }
        return OPJNull();
    });
    OPRun("runtime.exception.unrecognizedSelector", ^OPJ {
        id target = [NSMutableArray array];
        @try {
            ((id (*)(id, SEL))objc_msgSend)(target, NSSelectorFromString(@"opNoSuchMethod"));
        } @catch (NSException *e) {
            return OPJException(e);
        }
        return OPJNull();
    });
    OPRun("runtime.exception.undefinedKey", ^OPJ {
        @try {
            (void)[[[OPDog alloc] init] valueForKey:@"wings"];
        } @catch (NSException *e) {
            return OPJObject("name", OPJString(e.name), NULL);
        }
        return OPJNull();
    });
    OPRun("runtime.exception.nested", ^OPJ {
        NSMutableArray *trace = [NSMutableArray array];
        @try {
            @try {
                [trace addObject:@"inner-try"];
                @throw [NSException exceptionWithName:@"OPInner" reason:@"inner" userInfo:nil];
            } @catch (NSException *e) {
                [trace addObject:[@"inner-catch:" stringByAppendingString:e.name]];
                @throw;
            } @finally {
                [trace addObject:@"inner-finally"];
            }
        } @catch (NSException *e) {
            [trace addObject:[@"outer-catch:" stringByAppendingString:e.reason]];
        } @finally {
            [trace addObject:@"outer-finally"];
        }
        return OPJStrings(trace);
    });
    OPRun("runtime.exception.subclass", ^OPJ {
        @try {
            @throw [NSException exceptionWithName:NSInvalidArgumentException reason:@"bad" userInfo:nil];
        } @catch (NSString *notThis) {
            return OPJCString("wrong handler");
        } @catch (NSException *e) {
            return OPJObject("name", OPJString(e.name), "isInvalidArgument",
                             OPJBool([e.name isEqualToString:@"NSInvalidArgumentException"]), NULL);
        }
        return OPJNull();
    });
}

static void weakReferences(void) {
    OPRun("runtime.weak.zeroing", ^OPJ {
        __weak id weakRef = nil;
        BOOL aliveBefore = NO;
        @autoreleasepool {
            NSObject *strong = [[NSObject alloc] init];
            weakRef = strong;
            aliveBefore = weakRef != nil;
            strong = nil;
        }
        return OPJObject("aliveBefore", OPJBool(aliveBefore), "nilAfter", OPJBool(weakRef == nil), NULL);
    });
    OPRun("runtime.weak.collections", ^OPJ {
        NSHashTable *table = [NSHashTable weakObjectsHashTable];
        NSMapTable *map = [NSMapTable strongToWeakObjectsMapTable];
        NSPointerArray *pointers = [NSPointerArray weakObjectsPointerArray];
        NSUInteger tableBefore = 0, pointersBefore = 0;
        @autoreleasepool {
            NSObject *a = [[NSObject alloc] init];
            NSObject *b = [[NSObject alloc] init];
            [table addObject:a];
            [table addObject:b];
            [map setObject:a forKey:@"a"];
            [pointers addPointer:(__bridge void *)a];
            tableBefore = table.allObjects.count;
            pointersBefore = pointers.count;
            a = nil;
            b = nil;
        }
        [pointers compact];
        return OPJObject("tableBefore", OPJInt((long long)tableBefore), "tableAfter", OPJInt((long long)table.allObjects.count),
                         "mapAfterIsNil", OPJBool([map objectForKey:@"a"] == nil),
                         "pointersBefore", OPJInt((long long)pointersBefore), "pointersAfterCompact", OPJInt((long long)pointers.count), NULL);
    });
    OPRun("runtime.dealloc.order", ^OPJ {
        OPDeallocLog = [NSMutableArray array];
        @autoreleasepool {
            OPTracked *parent = [[OPTracked alloc] init];
            parent.tag = @"parent";
            parent.child = [[OPTracked alloc] init];
            parent.child.tag = @"child";
            OPTracked *other = [[OPTracked alloc] init];
            other.tag = @"other";
            other = nil;
            [OPDeallocLog addObject:@"--"];
            parent = nil;
        }
        NSArray *log = [OPDeallocLog copy];
        OPDeallocLog = nil;
        return OPJStrings(log);
    });
}

typedef NSInteger (^OPFib)(NSInteger);

static void blocks(void) {
    OPRun("runtime.blocks.capture", ^OPJ {
        __block NSInteger counter = 0;
        void (^increment)(void) = ^{ counter += 1; };
        increment();
        increment();
        increment();
        NSInteger byValue = 10;
        NSInteger (^readValue)(void) = ^{ return byValue; };
        byValue = 20;
        __block NSMutableArray *log = [NSMutableArray array];
        void (^append)(NSString *) = ^(NSString *s) { [log addObject:s]; };
        append(@"a");
        log = [NSMutableArray arrayWithObject:@"replaced"];
        append(@"b");
        return OPJObject("counter", OPJInt(counter), "capturedByValue", OPJInt(readValue()), "currentValue", OPJInt(byValue),
                         "blockSeesReassignedVar", OPJStrings(log), NULL);
    });
    OPRun("runtime.blocks.heapCopy", ^OPJ {
        NSMutableArray *stored = [NSMutableArray array];
        for (NSInteger i = 0; i < 3; i++) {
            [stored addObject:[^NSInteger { return i * 10; } copy]];
        }
        NSMutableArray *values = [NSMutableArray array];
        for (id item in stored) {
            NSInteger (^b)(void) = item;
            [values addObject:[NSString stringWithFormat:@"%ld", (long)b()]];
        }
        __block NSInteger shared = 0;
        void (^bump)(void) = [^{ shared += 5; } copy];
        void (^bumpCopy)(void) = [bump copy];
        bump();
        bumpCopy();
        return OPJObject("values", OPJStrings(values), "sharedAfterTwoCopies", OPJInt(shared), NULL);
    });
    OPRun("runtime.blocks.classes", ^OPJ {
        void (^global)(void) = ^{};
        int local = 3;
        int (^capturing)(void) = ^{ return local; };
        return OPJObject("global", OPJCString(class_getName(object_getClass(global))),
                         "heap", OPJCString(class_getName(object_getClass(capturing))),
                         "isNSObject", OPJBool([capturing isKindOfClass:[NSObject class]]), NULL);
    });
    OPRun("runtime.blocks.recursive", ^OPJ {
        __block __weak OPFib weakFib = nil;
        OPFib fib = ^NSInteger(NSInteger n) { return n < 2 ? n : weakFib(n - 1) + weakFib(n - 2); };
        weakFib = fib;
        return OPJObject("fib10", OPJInt(fib(10)), "fib20", OPJInt(fib(20)), NULL);
    });
    OPRun("runtime.blocks.enumerate", ^OPJ {
        __block NSInteger sum = 0;
        __block NSUInteger stoppedAt = 0;
        [@[@1, @2, @3, @4, @5] enumerateObjectsUsingBlock:^(NSNumber *n, NSUInteger idx, BOOL *stop) {
            sum += n.integerValue;
            if (sum >= 6) {
                stoppedAt = idx;
                *stop = YES;
            }
        }];
        NSArray *sorted = [@[@"pear", @"Apple", @"fig", @"banana"] sortedArrayUsingComparator:^NSComparisonResult(NSString *a, NSString *b) {
            if (a.length != b.length) return a.length < b.length ? NSOrderedAscending : NSOrderedDescending;
            return [a compare:b];
        }];
        NSIndexSet *idx = [@[@3, @8, @1, @9] indexesOfObjectsPassingTest:^BOOL(NSNumber *n, NSUInteger i, BOOL *stop) { return n.intValue > 2; }];
        NSMutableArray *indexes = [NSMutableArray array];
        [idx enumerateIndexesUsingBlock:^(NSUInteger i, BOOL *stop) { [indexes addObject:[NSString stringWithFormat:@"%lu", (unsigned long)i]]; }];
        return OPJObject("sum", OPJInt(sum), "stoppedAt", OPJInt((long long)stoppedAt), "sortedByLength", OPJStrings(sorted),
                         "indexes", OPJStrings(indexes), NULL);
    });
}

void OPRunRuntimeProbes(void) {
    classes();
    swizzling();
    associatedObjects();
    exceptions();
    weakReferences();
    blocks();
}
