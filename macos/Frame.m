#import "Frame.h"

// Capture exactly one WindowServer surface. Never fall back to the display.
CGImageRef selectedFrame(CGWindowID window) {
    if (window == kCGNullWindowID) return NULL;
    return CGWindowListCreateImage(CGRectNull, kCGWindowListOptionIncludingWindow, window,
        kCGWindowImageBoundsIgnoreFraming | kCGWindowImageNominalResolution);
}
