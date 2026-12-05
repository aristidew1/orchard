// Foundation behaviour seen from Objective-C: string formatting, KVC collection operators,
// -description of the collection classes, NSNumber, NSScanner, NSCharacterSet, NSError.
// Every input is fixed (locales and dates are explicit) so that two conforming implementations
// must print exactly the same values.

#import <Foundation/Foundation.h>

#include <errno.h>
#include <float.h>
#include <math.h>

#import "OPProbe.h"
#import "ProbeSuites.h"

// MARK: - KVC model

@interface OPItem : NSObject
@property (nonatomic, copy) NSString *name;
@property (nonatomic, copy) NSString *category;
@property (nonatomic, strong) NSNumber *price;
@property (nonatomic) int quantity;
@property (nonatomic) double weight;
@property (nonatomic, copy) NSArray<NSString *> *tags;
+ (instancetype)itemWithName:(NSString *)name category:(NSString *)category price:(double)price quantity:(int)quantity tags:(NSArray *)tags;
@end

@implementation OPItem
+ (instancetype)itemWithName:(NSString *)name category:(NSString *)category price:(double)price quantity:(int)quantity tags:(NSArray *)tags {
    OPItem *item = [[OPItem alloc] init];
    item.name = name;
    item.category = category;
    item.price = @(price);
    item.quantity = quantity;
    item.weight = quantity * 0.25;
    item.tags = tags;
    return item;
}
@end

static NSArray<OPItem *> *OPItems(void) {
    return @[
        [OPItem itemWithName:@"apple" category:@"fruit" price:1.25 quantity:4 tags:@[@"red", @"sweet"]],
        [OPItem itemWithName:@"banana" category:@"fruit" price:0.5 quantity:6 tags:@[@"yellow"]],
        [OPItem itemWithName:@"carrot" category:@"vegetable" price:0.75 quantity:10 tags:@[@"orange", @"crunchy"]],
        [OPItem itemWithName:@"dill" category:@"herb" price:2.0 quantity:1 tags:@[@"green"]],
        [OPItem itemWithName:@"eggplant" category:@"vegetable" price:3.1 quantity:2 tags:@[@"purple", @"sweet"]],
    ];
}

static OPJ OPJDescribe(id value) {
    return value ? OPJString([value description]) : OPJNull();
}

static OPJ OPJClassName(id value) {
    return value ? OPJString(NSStringFromClass([value class])) : OPJNull();
}

/// Whether value is (a subclass of) NSDecimalNumber, plus its description.
static OPJ OPJKVCResult(id value) {
    return OPJObject("description", OPJDescribe(value),
                     "isDecimalNumber", OPJBool([value isKindOfClass:[NSDecimalNumber class]]),
                     "isNumber", OPJBool([value isKindOfClass:[NSNumber class]]), NULL);
}

// MARK: - probes

static void formatting(void) {
    OPRun("format.nilObject", ^OPJ {
        id nothing = nil;
        return OPJString([NSString stringWithFormat:@"[%@]", nothing]);
    });
    OPRun("format.integers", ^OPJ {
        long big = -1234567890123L;
        return OPJStrings(@[
            [NSString stringWithFormat:@"%ld", big],
            [NSString stringWithFormat:@"%lu", (unsigned long)18446744073709551615UL],
            [NSString stringWithFormat:@"%d|%5d|%-5d|%05d|%+d", 42, 42, 42, 42, 42],
            [NSString stringWithFormat:@"%x|%X|%#x|%o|%#o", 255, 255, 255, 8, 8],
            [NSString stringWithFormat:@"%lld|%llu", -9223372036854775807LL - 1, 0ULL],
            [NSString stringWithFormat:@"%zd|%td", (ssize_t)-3, (ptrdiff_t)12],
            [NSString stringWithFormat:@"%ld items", (long)NSIntegerMax],
        ]);
    });
    OPRun("format.floats", ^OPJ {
        return OPJStrings(@[
            [NSString stringWithFormat:@"%.2f", 3.14159],
            [NSString stringWithFormat:@"%.2f", 2.675],
            [NSString stringWithFormat:@"%.2f", 0.125],
            [NSString stringWithFormat:@"%.0f|%.0f|%.0f", 0.5, 1.5, 2.5],
            [NSString stringWithFormat:@"%10.3f|%-10.3f|", -1.5, 1.5],
            [NSString stringWithFormat:@"%e|%E", 12345.678, 0.000123],
            [NSString stringWithFormat:@"%g|%g|%g|%g", 100000.0, 1000000.0, 0.0001, 0.00001],
            [NSString stringWithFormat:@"%f", 1e20],
            [NSString stringWithFormat:@"%a", 1.0],
            [NSString stringWithFormat:@"%f|%f|%f", (double)NAN, (double)INFINITY, -(double)INFINITY],
            [NSString stringWithFormat:@"%.3f", (double)0.1f],
        ]);
    });
    OPRun("format.characters", ^OPJ {
        return OPJStrings(@[
            [NSString stringWithFormat:@"%C", (unichar)0x00E9],
            [NSString stringWithFormat:@"%C%C%C", (unichar)0x20AC, (unichar)0x00DF, (unichar)0x4E2D],
            [NSString stringWithFormat:@"%c%c", 'O', 'K'],
            [NSString stringWithFormat:@"%s", "c-string"],
            [NSString stringWithFormat:@"%S", (const unichar[]){0x0041, 0x00C5, 0}],
            [NSString stringWithFormat:@"100%%"],
        ]);
    });
    OPRun("format.objects", ^OPJ {
        return OPJStrings(@[
            [NSString stringWithFormat:@"%@|%@|%@", @42, @"str", @3.5],
            [NSString stringWithFormat:@"%2$@ %1$@", @"world", @"hello"],
            [NSString stringWithFormat:@"%@", [NSNull null]],
        ]);
    });
    OPRun("format.locale", ^OPJ {
        NSLocale *fr = [NSLocale localeWithLocaleIdentifier:@"fr_FR"];
        NSLocale *de = [NSLocale localeWithLocaleIdentifier:@"de_DE"];
        return OPJStrings(@[
            [[NSString alloc] initWithFormat:@"%.2f" locale:fr, 1234.5],
            [[NSString alloc] initWithFormat:@"%.2f" locale:de, 1234.5],
            [[NSString alloc] initWithFormat:@"%@" locale:fr, @1234.5],
            [[NSString alloc] initWithFormat:@"%d" locale:fr, 1234567],
            [[NSString alloc] initWithFormat:@"%.1f" locale:nil, 1234.5],
        ]);
    });
}

static void strings(void) {
    OPRun("string.case", ^OPJ {
        NSLocale *tr = [NSLocale localeWithLocaleIdentifier:@"tr_TR"];
        return OPJStrings(@[
            @"straße".uppercaseString,
            @"ÉCOLE".lowercaseString,
            @"hello wORLD foo-bar".capitalizedString,
            [@"istanbul" uppercaseStringWithLocale:tr],
            [@"ISTANBUL" lowercaseStringWithLocale:tr],
            [@"ǆemal" capitalizedStringWithLocale:[NSLocale localeWithLocaleIdentifier:@"en_US"]],
        ]);
    });
    OPRun("string.unicode", ^OPJ {
        NSString *family = @"a\U0001F468‍\U0001F469‍\U0001F467b";
        NSString *composed = @"é";
        NSString *decomposed = @"é";
        NSRange r = [family rangeOfComposedCharacterSequenceAtIndex:2];
        return OPJObject("utf16Length", OPJInt((long long)family.length),
                         "utf8Length", OPJInt((long long)[family lengthOfBytesUsingEncoding:NSUTF8StringEncoding]),
                         "composedRange", OPJArray(OPJInt((long long)r.location), OPJInt((long long)r.length), NULL),
                         "equalLiteral", OPJBool([composed isEqualToString:decomposed]),
                         "compareEqual", OPJBool([composed compare:decomposed] == NSOrderedSame),
                         "nfdLength", OPJInt((long long)composed.decomposedStringWithCanonicalMapping.length),
                         "nfcLength", OPJInt((long long)decomposed.precomposedStringWithCanonicalMapping.length),
                         "firstUnit", OPJInt([family characterAtIndex:1]), NULL);
    });
    OPRun("string.compare", ^OPJ {
        return OPJObject("numeric", OPJInt([@"file10" compare:@"file9" options:NSNumericSearch]),
                         "literal", OPJInt([@"file10" compare:@"file9"]),
                         "caseInsensitive", OPJInt([@"Apple" caseInsensitiveCompare:@"apple"]),
                         "diacritic", OPJInt([@"résumé" compare:@"resume" options:NSDiacriticInsensitiveSearch]),
                         "upperFirst", OPJInt([@"Zebra" compare:@"apple"]),
                         "sorted", OPJStrings([@[@"b10", @"B2", @"a", @"b1", @"Á"] sortedArrayUsingSelector:@selector(localizedStandardCompare:)]), NULL);
    });
    OPRun("string.search", ^OPJ {
        NSString *s = @"The quick brown fox jumps over the lazy dog";
        NSRange r1 = [s rangeOfString:@"the" options:NSCaseInsensitiveSearch | NSBackwardsSearch];
        NSRange r2 = [s rangeOfString:@"cat"];
        return OPJObject("backwards", OPJArray(OPJInt((long long)r1.location), OPJInt((long long)r1.length), NULL),
                         "missingIsNotFound", OPJBool(r2.location == NSNotFound),
                         "components", OPJStrings([@"a,b,,c" componentsSeparatedByString:@","]),
                         "replaced", OPJString([s stringByReplacingOccurrencesOfString:@"o" withString:@"0"]),
                         "padded", OPJString([@"abc" stringByPaddingToLength:7 withString:@"12" startingAtIndex:1]),
                         "trimmed", OPJString([@"  \t hi there \n" stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]]),
                         "prefix", OPJBool([s hasPrefix:@"The quick"]),
                         "pathExtension", OPJString(@"/tmp/archive.tar.gz".pathExtension),
                         "lastPath", OPJString(@"/tmp/dir/".lastPathComponent),
                         "intValue", OPJInt(@"  42abc".intValue),
                         "doubleValue", OPJDouble(@"3.5e2xyz".doubleValue),
                         "boolValue", OPJArray(OPJBool(@"YES".boolValue), OPJBool(@"t".boolValue), OPJBool(@"no".boolValue), OPJBool(@"9".boolValue), NULL), NULL);
    });
}

static void kvc(void) {
    NSArray<OPItem *> *items = OPItems();
    OPRun("kvc.sum", ^OPJ { return OPJKVCResult([items valueForKeyPath:@"@sum.price"]); });
    OPRun("kvc.avg", ^OPJ { return OPJKVCResult([items valueForKeyPath:@"@avg.price"]); });
    OPRun("kvc.avgScalar", ^OPJ { return OPJKVCResult([items valueForKeyPath:@"@avg.quantity"]); });
    OPRun("kvc.sumScalar", ^OPJ { return OPJKVCResult([items valueForKeyPath:@"@sum.weight"]); });
    OPRun("kvc.max", ^OPJ { return OPJKVCResult([items valueForKeyPath:@"@max.price"]); });
    OPRun("kvc.min", ^OPJ { return OPJKVCResult([items valueForKeyPath:@"@min.quantity"]); });
    OPRun("kvc.maxString", ^OPJ { return OPJDescribe([items valueForKeyPath:@"@max.name"]); });
    OPRun("kvc.count", ^OPJ { return OPJKVCResult([items valueForKeyPath:@"@count"]); });
    OPRun("kvc.distinctUnion", ^OPJ {
        NSArray *distinct = [items valueForKeyPath:@"@distinctUnionOfObjects.category"];
        return OPJObject("count", OPJInt((long long)distinct.count),
                         "sorted", OPJStrings([distinct sortedArrayUsingSelector:@selector(compare:)]), NULL);
    });
    OPRun("kvc.union", ^OPJ { return OPJStrings([items valueForKeyPath:@"@unionOfObjects.category"]); });
    OPRun("kvc.unionOfArrays", ^OPJ {
        NSArray *tags = [items valueForKeyPath:@"tags"];
        NSArray *flat = [tags valueForKeyPath:@"@unionOfArrays.self"];
        NSArray *distinct = [tags valueForKeyPath:@"@distinctUnionOfArrays.self"];
        return OPJObject("flatCount", OPJInt((long long)flat.count), "flatFirst", OPJDescribe(flat.firstObject),
                         "distinctSorted", OPJStrings([distinct sortedArrayUsingSelector:@selector(compare:)]), NULL);
    });
    OPRun("kvc.empty", ^OPJ {
        NSArray *empty = @[];
        return OPJObject("sum", OPJKVCResult([empty valueForKeyPath:@"@sum.price"]),
                         "avg", OPJKVCResult([empty valueForKeyPath:@"@avg.price"]),
                         "max", OPJKVCResult([empty valueForKeyPath:@"@max.price"]),
                         "count", OPJKVCResult([empty valueForKeyPath:@"@count"]), NULL);
    });
    OPRun("kvc.scalars", ^OPJ {
        OPItem *item = items[0];
        id q = [item valueForKey:@"quantity"];
        [item setValue:@"7" forKey:@"quantity"];
        int fromString = item.quantity;
        [item setValue:@12.9 forKey:@"quantity"];
        int fromDouble = item.quantity;
        return OPJObject("boxedClass", OPJBool([q isKindOfClass:[NSNumber class]]),
                         "boxedType", OPJCString([(NSNumber *)q objCType]),
                         "fromString", OPJInt(fromString), "fromDouble", OPJInt(fromDouble),
                         "names", OPJStrings([items valueForKey:@"name"]), NULL);
    });
    OPRun("kvc.dictionary", ^OPJ {
        NSDictionary *d = @{@"user": @{@"name": @"Ada", @"langs": @[@"en", @"fr"]}, @"n": @3};
        NSMutableDictionary *m = [d mutableCopy];
        [m setValue:nil forKey:@"n"];
        return OPJObject("path", OPJDescribe([d valueForKeyPath:@"user.name"]),
                         "count", OPJDescribe([d valueForKeyPath:@"user.langs.@count"]),
                         "missing", OPJBool([d valueForKeyPath:@"user.age"] == nil),
                         "setNilRemoves", OPJBool(m[@"n"] == nil),
                         "atKey", OPJDescribe([d valueForKey:@"@count"]), NULL);
    });
}

static void descriptions(void) {
    OPRun("describe.array", ^OPJ {
        return OPJString([@[@1, @"two", @"with space", @[@3, @4.5], @{@"k": @"v"}, [NSNull null]] description]);
    });
    OPRun("describe.dictionary", ^OPJ {
        return OPJString([@{@"b": @2, @"a": @"x y", @"c": @[@1], @"d": @{@"z": @YES}, @"e": @"plain"} description]);
    });
    OPRun("describe.emptyCollections", ^OPJ {
        return OPJStrings(@[[@[] description], [@{} description], [[NSSet set] description], [[NSOrderedSet orderedSet] description]]);
    });
    OPRun("describe.data", ^OPJ {
        unsigned char bytes[40];
        for (int i = 0; i < 40; i++) bytes[i] = (unsigned char)(i * 7);
        return OPJStrings(@[
            [[NSData dataWithBytes:"\x01\x02\xab\xff" length:4] description],
            [[NSData data] description],
            [[NSData dataWithBytes:bytes length:40] description],
            [[NSData dataWithBytes:"hello" length:5] base64EncodedStringWithOptions:0],
        ]);
    });
    OPRun("describe.numbers", ^OPJ {
        NSArray<NSNumber *> *numbers = @[@(42), @(-7), @(3.14), @(0.1f), @(0.1 + 0.2), @(1e100), @(-0.0), @YES, @NO, @('A'),
                                         @(1.0), @(123456789012345678LL), @(UINT64_MAX), @((double)NAN), @((double)INFINITY),
                                         @(FLT_MAX), @(1e-7), @(100.0f / 3.0f)];
        NSMutableArray *out = [NSMutableArray array];
        for (NSNumber *n in numbers) [out addObject:n.description];
        return OPJStrings(out);
    });
    OPRun("describe.decimalNumbers", ^OPJ {
        NSDecimalNumber *a = [NSDecimalNumber decimalNumberWithString:@"123.4500"];
        NSDecimalNumber *b = [NSDecimalNumber decimalNumberWithString:@"0.1"];
        NSDecimalNumber *third = [[NSDecimalNumber one] decimalNumberByDividingBy:[NSDecimalNumber decimalNumberWithString:@"3"]];
        NSDecimalNumberHandler *round2 = [NSDecimalNumberHandler decimalNumberHandlerWithRoundingMode:NSRoundBankers scale:2
                                          raiseOnExactness:NO raiseOnOverflow:NO raiseOnUnderflow:NO raiseOnDivideByZero:NO];
        return OPJStrings(@[a.description, [a decimalNumberByAdding:b].description, third.description,
                            [[NSDecimalNumber decimalNumberWithString:@"2.345"] decimalNumberByRoundingAccordingToBehavior:round2].description,
                            [[NSDecimalNumber decimalNumberWithString:@"2.355"] decimalNumberByRoundingAccordingToBehavior:round2].description,
                            [NSDecimalNumber notANumber].description,
                            [[NSDecimalNumber decimalNumberWithString:@"1,5" locale:@{NSLocaleDecimalSeparator: @","}] description]]);
    });
    OPRun("describe.misc", ^OPJ {
        NSDate *date = [NSDate dateWithTimeIntervalSince1970:1709214330];  // 2024-02-29T13:45:30Z
        NSUUID *uuid = [[NSUUID alloc] initWithUUIDString:@"e621e1f8-c36c-495a-93fc-0c247a3e6e5f"];
        return OPJStrings(@[[NSNull null].description, date.description, uuid.UUIDString,
                            [NSURL URLWithString:@"https://example.com/a%20b?q=1#frag"].description,
                            [NSURL fileURLWithPath:@"/tmp/x y.txt"].absoluteString,
                            [NSValue valueWithRange:NSMakeRange(3, 4)].description,
                            NSStringFromRange(NSMakeRange(5, 6)),
                            [@[@"a", @"b"] componentsJoinedByString:@"+"],
                            [[NSOrderedSet orderedSetWithArray:@[@"x", @"y", @"x"]] description]]);
    });
}

static void numbers(void) {
    OPRun("number.objCType", ^OPJ {
        NSArray<NSNumber *> *numbers = @[@YES, @'a', @((short)7), @7, @7L, @7LL, @7U, @7UL, @((unsigned char)200),
                                         @((unsigned short)60000), @1.5f, @1.5, @(UINT64_MAX), @(LLONG_MAX),
                                         [NSNumber numberWithUnsignedInt:4000000000U], [NSDecimalNumber one], @(NSIntegerMin)];
        NSMutableArray *types = [NSMutableArray array];
        for (NSNumber *n in numbers) [types addObject:@(n.objCType)];
        return OPJStrings(types);
    });
    OPRun("number.equality", ^OPJ {
        NSNumber *one = @(1), *oneDouble = @(1.0);
        return OPJObject("intEqualsDouble", OPJBool([one isEqualToNumber:oneDouble]),
                         "yesEqualsOne", OPJBool([@YES isEqual:one]),
                         "hashesMatch", OPJBool(one.hash == oneDouble.hash),
                         "compare", OPJInt([@(2) compare:@(1.5)]),
                         "stringEqualsNumber", OPJBool([@"1" isEqual:@1]),
                         "unsignedVsSigned", OPJInt([@(UINT64_MAX) compare:@(-1)]), NULL);
    });
    OPRun("number.conversions", ^OPJ {
        NSNumber *d = @(3.99);
        NSNumber *neg = @(-3.99);
        NSNumber *big = @(300);
        NSDecimal dec = [[NSDecimalNumber decimalNumberWithString:@"-12.50"] decimalValue];
        NSDecimal fromDouble = [@(0.1) decimalValue];
        return OPJObject("intValue", OPJInt(d.intValue), "negIntValue", OPJInt(neg.intValue),
                         "charValue", OPJInt(big.charValue), "unsignedCharValue", OPJInt(big.unsignedCharValue),
                         "boolValue", OPJBool(@(0.4).boolValue), "stringValue", OPJString(@(2.50).stringValue),
                         "floatDouble", OPJDouble(@(0.1f).doubleValue),
                         "decimalString", OPJString(NSDecimalString(&dec, nil)),
                         "decimalFromDouble", OPJString(NSDecimalString(&fromDouble, nil)), NULL);
    });
}

static void scanner(void) {
    OPRun("scanner.mixed", ^OPJ {
        NSScanner *s = [NSScanner scannerWithString:@"  42 apples, 3.5e2 pears; 0x1F rest"];
        NSInteger integer = 0;
        NSString *word = nil, *letters = nil, *skipped = nil;
        double dbl = 0;
        unsigned int hex = 0;
        BOOL okInt = [s scanInteger:&integer];
        BOOL okWord = [s scanUpToString:@"," intoString:&word];
        BOOL okComma = [s scanString:@"," intoString:NULL];
        BOOL okDouble = [s scanDouble:&dbl];
        BOOL okLetters = [s scanCharactersFromSet:[NSCharacterSet letterCharacterSet] intoString:&letters];
        BOOL okSkip = [s scanUpToCharactersFromSet:[NSCharacterSet decimalDigitCharacterSet] intoString:&skipped];
        BOOL okHex = [s scanHexInt:&hex];
        BOOL atEnd = s.isAtEnd;
        return OPJObject("integer", OPJInt(integer), "word", OPJString(word), "double", OPJDouble(dbl), "letters", OPJString(letters),
                         "skipped", OPJString(skipped), "hex", OPJInt(hex), "atEnd", OPJBool(atEnd),
                         "ok", OPJArray(OPJBool(okInt), OPJBool(okWord), OPJBool(okComma), OPJBool(okDouble), OPJBool(okLetters),
                                        OPJBool(okSkip), OPJBool(okHex), NULL), NULL);
    });
    OPRun("scanner.failures", ^OPJ {
        NSScanner *s = [NSScanner scannerWithString:@"abc 12"];
        int value = -1;
        BOOL okInt = [s scanInt:&value];
        s.charactersToBeSkipped = nil;
        NSString *rest = nil;
        [s scanUpToString:@"zzz" intoString:&rest];
        NSScanner *overflow = [NSScanner scannerWithString:@"99999999999999999999"];
        long long ll = 0;
        BOOL okOverflow = [overflow scanLongLong:&ll];
        NSScanner *caseScan = [NSScanner scannerWithString:@"HELLO world"];
        caseScan.caseSensitive = NO;
        BOOL okCase = [caseScan scanString:@"hello" intoString:NULL];
        return OPJObject("intOnLetters", OPJBool(okInt), "valueUntouched", OPJInt(value), "rest", OPJString(rest),
                         "overflowOk", OPJBool(okOverflow), "overflowValue", OPJInt(ll),
                         "caseInsensitive", OPJBool(okCase), NULL);
    });
    OPRun("scanner.decimal", ^OPJ {
        NSScanner *dec = [NSScanner scannerWithString:@"12.345000 x"];
        NSDecimal decimal;
        BOOL okDecimal = [dec scanDecimal:&decimal];
        return OPJObject("ok", OPJBool(okDecimal), "decimal", OPJString(okDecimal ? NSDecimalString(&decimal, nil) : nil), NULL);
    });
}

static void characterSets(void) {
    OPRun("charset.membership", ^OPJ {
        NSCharacterSet *letters = [NSCharacterSet letterCharacterSet];
        NSCharacterSet *digits = [NSCharacterSet decimalDigitCharacterSet];
        NSCharacterSet *ws = [NSCharacterSet whitespaceCharacterSet];
        NSCharacterSet *nl = [NSCharacterSet newlineCharacterSet];
        return OPJObject("letter_a", OPJBool([letters characterIsMember:'a']),
                         "letter_eAcute", OPJBool([letters characterIsMember:0x00E9]),
                         "letter_han", OPJBool([letters characterIsMember:0x4E2D]),
                         "letter_digit", OPJBool([letters characterIsMember:'5']),
                         "digit_arabicIndic", OPJBool([digits characterIsMember:0x0663]),
                         "digit_superscript2", OPJBool([digits characterIsMember:0x00B2]),
                         "ws_nbsp", OPJBool([ws characterIsMember:0x00A0]),
                         "ws_tab", OPJBool([ws characterIsMember:'\t']),
                         "ws_newline", OPJBool([ws characterIsMember:'\n']),
                         "nl_lineSeparator", OPJBool([nl characterIsMember:0x2028]),
                         "punct_bang", OPJBool([[NSCharacterSet punctuationCharacterSet] characterIsMember:'!']),
                         "punct_plus", OPJBool([[NSCharacterSet punctuationCharacterSet] characterIsMember:'+']),
                         "symbol_plus", OPJBool([[NSCharacterSet symbolCharacterSet] characterIsMember:'+']),
                         "symbol_emoji", OPJBool([[NSCharacterSet symbolCharacterSet] longCharacterIsMember:0x1F600]),
                         "upper_eAcute", OPJBool([[NSCharacterSet uppercaseLetterCharacterSet] characterIsMember:0x00C9]),
                         "alnum_underscore", OPJBool([[NSCharacterSet alphanumericCharacterSet] characterIsMember:'_']),
                         "control_nul", OPJBool([[NSCharacterSet controlCharacterSet] characterIsMember:0]),
                         "urlQuery_amp", OPJBool([[NSCharacterSet URLQueryAllowedCharacterSet] characterIsMember:'&']),
                         "urlPath_question", OPJBool([[NSCharacterSet URLPathAllowedCharacterSet] characterIsMember:'?']), NULL);
    });
    OPRun("charset.custom", ^OPJ {
        NSCharacterSet *vowels = [NSCharacterSet characterSetWithCharactersInString:@"aeiou"];
        NSCharacterSet *notVowels = vowels.invertedSet;
        NSMutableCharacterSet *range = [NSMutableCharacterSet characterSetWithRange:NSMakeRange('0', 10)];
        [range addCharactersInString:@"ABCDEF"];
        [range removeCharactersInString:@"9"];
        NSString *s = @"programming";
        NSRange first = [s rangeOfCharacterFromSet:vowels];
        NSRange last = [s rangeOfCharacterFromSet:vowels options:NSBackwardsSearch];
        return OPJObject("firstVowel", OPJInt((long long)first.location), "lastVowel", OPJInt((long long)last.location),
                         "invertedHasA", OPJBool([notVowels characterIsMember:'a']), "invertedHasB", OPJBool([notVowels characterIsMember:'b']),
                         "hex9", OPJBool([range characterIsMember:'9']), "hexC", OPJBool([range characterIsMember:'C']),
                         "split", OPJStrings([@"a1b22c333" componentsSeparatedByCharactersInSet:[NSCharacterSet decimalDigitCharacterSet]]),
                         "superset", OPJBool([[NSCharacterSet alphanumericCharacterSet] isSupersetOfSet:[NSCharacterSet decimalDigitCharacterSet]]),
                         "percentEncoded", OPJString([@"a b&c/d?é" stringByAddingPercentEncodingWithAllowedCharacters:[NSCharacterSet URLQueryAllowedCharacterSet]]), NULL);
    });
}

static void errors(void) {
    OPRun("error.userInfo", ^OPJ {
        NSError *inner = [NSError errorWithDomain:NSPOSIXErrorDomain code:2 userInfo:nil];
        NSError *error = [NSError errorWithDomain:@"dev.orchard.bench" code:42 userInfo:@{
            NSLocalizedDescriptionKey: @"Something failed",
            NSLocalizedFailureReasonErrorKey: @"Because of a test",
            NSLocalizedRecoverySuggestionErrorKey: @"Try again",
            NSUnderlyingErrorKey: inner,
            @"custom": @7,
        }];
        NSArray *keys = [error.userInfo.allKeys sortedArrayUsingSelector:@selector(compare:)];
        return OPJObject("domain", OPJString(error.domain), "code", OPJInt(error.code),
                         "localizedDescription", OPJString(error.localizedDescription),
                         "failureReason", OPJString(error.localizedFailureReason),
                         "recoverySuggestion", OPJString(error.localizedRecoverySuggestion),
                         "recoveryOptionsNil", OPJBool(error.localizedRecoveryOptions == nil),
                         "keys", OPJStrings(keys),
                         "underlyingCode", OPJInt([error.userInfo[NSUnderlyingErrorKey] code]),
                         "underlyingErrors", OPJInt((long long)error.underlyingErrors.count),
                         "custom", OPJInt([error.userInfo[@"custom"] integerValue]), NULL);
    });
    OPRun("error.defaultDescriptions", ^OPJ {
        return OPJStrings(@[
            [NSError errorWithDomain:@"dev.orchard.bench" code:7 userInfo:nil].localizedDescription,
            [NSError errorWithDomain:NSCocoaErrorDomain code:NSFileNoSuchFileError userInfo:nil].localizedDescription,
            [NSError errorWithDomain:NSCocoaErrorDomain code:NSFileReadNoSuchFileError userInfo:@{NSFilePathErrorKey: @"/tmp/missing.txt"}].localizedDescription,
            [NSError errorWithDomain:NSPOSIXErrorDomain code:ENOENT userInfo:nil].localizedDescription,
            [NSError errorWithDomain:NSOSStatusErrorDomain code:-50 userInfo:nil].localizedDescription,
            [NSError errorWithDomain:@"dev.orchard.bench" code:3 userInfo:@{NSLocalizedFailureErrorKey: @"Saving failed"}].localizedDescription,
        ]);
    });
    OPRun("error.description", ^OPJ {
        NSError *e = [NSError errorWithDomain:@"dev.orchard.bench" code:5 userInfo:@{NSLocalizedDescriptionKey: @"Single key"}];
        return OPJStrings(@[e.description, [NSError errorWithDomain:@"dev.orchard.bench" code:-1 userInfo:nil].description]);
    });
    OPRun("error.valueProvider", ^OPJ {
        [NSError setUserInfoValueProviderForDomain:@"dev.orchard.provided" provider:^id(NSError *err, NSErrorUserInfoKey key) {
            if ([key isEqualToString:NSLocalizedDescriptionKey]) {
                return [NSString stringWithFormat:@"Provided description for %ld", (long)err.code];
            }
            return nil;
        }];
        NSError *e = [NSError errorWithDomain:@"dev.orchard.provided" code:9 userInfo:nil];
        NSString *desc = e.localizedDescription;
        NSString *reason = e.localizedFailureReason;
        [NSError setUserInfoValueProviderForDomain:@"dev.orchard.provided" provider:nil];
        return OPJObject("description", OPJString(desc), "reasonNil", OPJBool(reason == nil),
                         "userInfoEmpty", OPJBool(e.userInfo.count == 0), NULL);
    });
    OPRun("error.fromFoundation", ^OPJ {
        NSError *error = nil;
        NSString *content = [NSString stringWithContentsOfFile:@"/nonexistent-orchard/file.txt" encoding:NSUTF8StringEncoding error:&error];
        NSError *underlying = error.userInfo[NSUnderlyingErrorKey];
        NSData *data = [NSData dataWithContentsOfFile:@"/nonexistent-orchard/data.bin" options:0 error:&error];
        return OPJObject("contentNil", OPJBool(content == nil), "dataNil", OPJBool(data == nil),
                         "domain", OPJString(error.domain), "code", OPJInt(error.code),
                         "keys", OPJStrings([error.userInfo.allKeys sortedArrayUsingSelector:@selector(compare:)]),
                         "path", OPJString(error.userInfo[NSFilePathErrorKey]),
                         "underlyingDomain", OPJString(underlying.domain), "underlyingCode", OPJInt(underlying.code), NULL);
    });
}

void OPRunFoundationProbes(void) {
    formatting();
    strings();
    kvc();
    descriptions();
    numbers();
    scanner();
    characterSets();
    errors();
}
