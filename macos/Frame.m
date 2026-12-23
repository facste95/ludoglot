#import "Frame.h"

// Capture exactly one WindowServer surface. Never fall back to the display.
CGImageRef selectedFrame(CGWindowID window) {
    if (window == kCGNullWindowID) return NULL;
    // Keep the native pixels of a Retina screen: at nominal size the small letters are lost.
    return CGWindowListCreateImage(CGRectNull, kCGWindowListOptionIncludingWindow, window,
        kCGWindowImageBoundsIgnoreFraming | kCGWindowImageBestResolution);
}
