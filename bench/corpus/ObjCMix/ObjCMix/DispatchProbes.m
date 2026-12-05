// libdispatch and NSOperationQueue ordering. Only orderings that the APIs guarantee are printed
// (serial queues, groups, barriers, dependencies); concurrent results are collected by index.

#import <Foundation/Foundation.h>

#import "OPProbe.h"
#import "ProbeSuites.h"

static int OPOnceCounter = 0;

static void OPCallOnce(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{ OPOnceCounter += 1; });
}

static OPJ OPJIntArray(const long *values, int n) {
    OPJList list;
    OPJListInit(&list);
    for (int i = 0; i < n; i++) OPJListAdd(&list, OPJInt(values[i]));
    return OPJListFinish(&list);
}

void OPRunDispatchProbes(void) {
    OPRun("dispatch.once", ^OPJ {
        for (int i = 0; i < 5; i++) OPCallOnce();
        dispatch_apply(16, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t i) { OPCallOnce(); });
        return OPJObject("counter", OPJInt(OPOnceCounter), NULL);
    });
    OPRun("dispatch.serialOrder", ^OPJ {
        dispatch_queue_t q = dispatch_queue_create("dev.orchard.serial", DISPATCH_QUEUE_SERIAL);
        NSMutableArray *order = [NSMutableArray array];
        for (int i = 0; i < 6; i++) {
            dispatch_async(q, ^{ [order addObject:[NSString stringWithFormat:@"async%d", i]]; });
            if (i == 2) dispatch_sync(q, ^{ [order addObject:@"sync"]; });
        }
        dispatch_sync(q, ^{});
        return OPJObject("order", OPJStrings(order), "label", OPJCString(dispatch_queue_get_label(q)), NULL);
    });
    OPRun("dispatch.group", ^OPJ {
        dispatch_group_t group = dispatch_group_create();
        dispatch_queue_t concurrent = dispatch_queue_create("dev.orchard.concurrent", DISPATCH_QUEUE_CONCURRENT);
        long squares[9] = {0};
        long *out = squares;
        for (long i = 0; i < 8; i++) {
            dispatch_group_async(group, concurrent, ^{ out[i] = i * i; });
        }
        dispatch_group_enter(group);
        dispatch_async(concurrent, ^{
            out[8] = 100;
            dispatch_group_leave(group);
        });
        long waited = dispatch_group_wait(group, dispatch_time(DISPATCH_TIME_NOW, 10 * NSEC_PER_SEC));
        dispatch_semaphore_t notified = dispatch_semaphore_create(0);
        __block BOOL notifyRan = NO;
        dispatch_group_notify(group, dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0), ^{
            notifyRan = YES;
            dispatch_semaphore_signal(notified);
        });
        long semaphoreResult = dispatch_semaphore_wait(notified, dispatch_time(DISPATCH_TIME_NOW, 10 * NSEC_PER_SEC));
        return OPJObject("waitResult", OPJInt(waited), "squares", OPJIntArray(squares, 9),
                         "notifyRan", OPJBool(notifyRan), "semaphoreResult", OPJInt(semaphoreResult), NULL);
    });
    OPRun("dispatch.barrier", ^OPJ {
        dispatch_queue_t q = dispatch_queue_create("dev.orchard.rw", DISPATCH_QUEUE_CONCURRENT);
        NSMutableArray *log = [NSMutableArray array];
        NSLock *lock = [[NSLock alloc] init];
        __block int readers = 0;
        for (int i = 0; i < 4; i++) dispatch_async(q, ^{ [lock lock]; readers += 1; [lock unlock]; });
        dispatch_barrier_async(q, ^{ [log addObject:[NSString stringWithFormat:@"barrier saw %d readers", readers]]; });
        for (int i = 0; i < 4; i++) dispatch_async(q, ^{ [lock lock]; readers += 10; [lock unlock]; });
        dispatch_barrier_sync(q, ^{ [log addObject:[NSString stringWithFormat:@"final %d", readers]]; });
        return OPJStrings(log);
    });
    OPRun("dispatch.apply", ^OPJ {
        long values[10];
        long *v = values;
        dispatch_apply(10, DISPATCH_APPLY_AUTO, ^(size_t i) { v[i] = (long)(i * 3 + 1); });
        long sum = 0;
        for (int i = 0; i < 10; i++) sum += values[i];
        return OPJObject("values", OPJIntArray(values, 10), "sum", OPJInt(sum), NULL);
    });
    OPRun("dispatch.targetQueue", ^OPJ {
        dispatch_queue_t root = dispatch_queue_create("dev.orchard.root", DISPATCH_QUEUE_SERIAL);
        dispatch_queue_t a = dispatch_queue_create("dev.orchard.a", DISPATCH_QUEUE_SERIAL);
        dispatch_queue_t b = dispatch_queue_create("dev.orchard.b", DISPATCH_QUEUE_SERIAL);
        dispatch_set_target_queue(a, root);
        dispatch_set_target_queue(b, root);
        dispatch_suspend(root);
        NSMutableArray *order = [NSMutableArray array];
        dispatch_async(a, ^{ [order addObject:@"a1"]; });
        dispatch_async(b, ^{ [order addObject:@"b1"]; });
        dispatch_async(a, ^{ [order addObject:@"a2"]; });
        NSUInteger whileSuspended = order.count;
        dispatch_resume(root);
        dispatch_sync(a, ^{});
        dispatch_sync(b, ^{});
        NSArray *sorted = [order sortedArrayUsingSelector:@selector(compare:)];
        NSUInteger a1 = [order indexOfObject:@"a1"], a2 = [order indexOfObject:@"a2"];
        return OPJObject("whileSuspended", OPJInt((long long)whileSuspended), "all", OPJStrings(sorted),
                         "a1BeforeA2", OPJBool(a1 < a2), NULL);
    });
    OPRun("dispatch.specific", ^OPJ {
        static char key;
        dispatch_queue_t q = dispatch_queue_create("dev.orchard.specific", DISPATCH_QUEUE_SERIAL);
        dispatch_queue_set_specific(q, &key, (void *)"queue-value", NULL);
        __block const char *inside = NULL;
        dispatch_sync(q, ^{ inside = dispatch_get_specific(&key); });
        const char *outside = dispatch_get_specific(&key);
        return OPJObject("inside", OPJCString(inside), "outsideNull", OPJBool(outside == NULL),
                         "mainLabel", OPJCString(dispatch_queue_get_label(dispatch_get_main_queue())),
                         "currentLabelOnMain", OPJCString(dispatch_queue_get_label(DISPATCH_CURRENT_QUEUE_LABEL)),
                         "isMainThread", OPJBool([NSThread isMainThread]), NULL);
    });
    OPRun("operationQueue.dependencies", ^OPJ {
        NSOperationQueue *queue = [[NSOperationQueue alloc] init];
        queue.name = @"dev.orchard.ops";
        queue.maxConcurrentOperationCount = 1;
        NSMutableArray *order = [NSMutableArray array];
        NSBlockOperation *download = [NSBlockOperation blockOperationWithBlock:^{ [order addObject:@"download"]; }];
        NSBlockOperation *parse = [NSBlockOperation blockOperationWithBlock:^{ [order addObject:@"parse"]; }];
        NSBlockOperation *save = [NSBlockOperation blockOperationWithBlock:^{ [order addObject:@"save"]; }];
        NSBlockOperation *cancelled = [NSBlockOperation blockOperationWithBlock:^{ [order addObject:@"cancelled-ran"]; }];
        [save addDependency:parse];
        [parse addDependency:download];
        [cancelled cancel];
        [queue addOperations:@[save, parse, cancelled, download] waitUntilFinished:YES];
        return OPJObject("order", OPJStrings(order), "saveFinished", OPJBool(save.isFinished),
                         "cancelledFinished", OPJBool(cancelled.isFinished), "cancelledFlag", OPJBool(cancelled.isCancelled),
                         "name", OPJString(queue.name), "dependencies", OPJInt((long long)save.dependencies.count), NULL);
    });
}
