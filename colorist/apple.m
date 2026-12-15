#import <AVFoundation/AVFoundation.h>
#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>

static BOOL saveFrame(AVAssetImageGenerator *generator, CMTime time, NSURL *destination, size_t width) {
    NSError *error = nil;
    CMTime actual;
    CGImageRef frame = [generator copyCGImageAtTime:time actualTime:&actual error:&error];
    if (!frame || CMTimeCompare(time, actual) != 0) {
        NSLog(@"Expected %.6fs, got %@ (%@)", CMTimeGetSeconds(time),
              frame ? @(CMTimeGetSeconds(actual)) : @"no frame", error);
        if (frame) CGImageRelease(frame);
        return NO;
    }
    size_t height = lround((double)width * CGImageGetHeight(frame) / CGImageGetWidth(frame));
    CGColorSpaceRef display = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef context = CGBitmapContextCreate(NULL, width, height, 8, 0, display,
                                                 kCGImageAlphaPremultipliedLast | kCGBitmapByteOrder32Big);
    CGColorSpaceRelease(display);
    if (!context) {
        CGImageRelease(frame);
        return NO;
    }
    // Let ColorSync interpret the frame's embedded profile before writing an sRGB proof.
    CGContextSetInterpolationQuality(context, kCGInterpolationHigh);
    CGContextDrawImage(context, CGRectMake(0, 0, width, height), frame);
    CGImageRelease(frame);
    CGImageRef proof = CGBitmapContextCreateImage(context);
    CGContextRelease(context);
    CGImageDestinationRef out = CGImageDestinationCreateWithURL((__bridge CFURLRef)destination,
                                                               CFSTR("public.png"), 1, NULL);
    if (!out) {
        CGImageRelease(proof);
        return NO;
    }
    CGImageDestinationAddImage(out, proof, NULL);
    BOOL saved = CGImageDestinationFinalize(out);
    CFRelease(out);
    CGImageRelease(proof);
    return saved;
}

int main(int argc, const char *argv[]) {
    if (argc < 7) return 2;
    @autoreleasepool {
        NSURL *src = [NSURL fileURLWithPath:@(argv[1])];
        NSURL *folder = [NSURL fileURLWithPath:@(argv[2]) isDirectory:YES];
        AVURLAsset *asset = [AVURLAsset URLAssetWithURL:src options:@{
            AVURLAssetPreferPreciseDurationAndTimingKey: @YES
        }];
        AVAssetImageGenerator *generator = [AVAssetImageGenerator assetImageGeneratorWithAsset:asset];
        generator.appliesPreferredTrackTransform = YES;
        generator.requestedTimeToleranceBefore = kCMTimeZero;
        generator.requestedTimeToleranceAfter = kCMTimeZero;
        int width = atoi(argv[3]), numerator = atoi(argv[4]), denominator = atoi(argv[5]);
        if (width <= 0 || numerator <= 0 || denominator <= 0) return 2;
        for (int i = 6; i < argc; ++i) @autoreleasepool {
            long long frame = atoll(argv[i]);
            CMTime time = CMTimeMake(frame * denominator, numerator);
            NSString *name = [NSString stringWithFormat:@"%06lld.png", frame];
            if (!saveFrame(generator, time, [folder URLByAppendingPathComponent:name], width)) return 1;
        }
    }
    return 0;
}
