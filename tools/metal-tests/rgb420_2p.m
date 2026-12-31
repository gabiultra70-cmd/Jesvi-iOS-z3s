/* rgb420_2p: what a GPU returns for MTLPixelFormatRGB8_420_2P (540) / YCBCR8_420_2P (500) over a two-plane
 * 4:2:0 IOSurface. Run on a Mac (clang -fobjc-arc -framework Metal -framework IOSurface -framework Foundation)
 * for Apple's answer and on the phone (YUV_LIB=yuv.metallib, built from rgb420_2p.metal) for ours; the
 * two outputs for 540 must be identical (12 December 2026: identical, 420v and 420f, all 64 pixels). */
#import <Metal/Metal.h>
#import <IOSurface/IOSurfaceRef.h>
#import <CoreVideo/CoreVideo.h>
#include <TargetConditionals.h>
/* What an Apple GPU returns for a texture of a 2-plane 4:2:0 surface in private format N (500, 540):
 * read() at integer coords, sample() at pixel centres, and what write() does to both planes. */
static id<MTLLibrary> loadLibrary(id<MTLDevice> device, NSError **error) {
  const char *custom = getenv("YUV_LIB");
  NSString *library = custom ? @(custom) : @"yuv.metallib";
#if TARGET_OS_OSX
  if (!custom && ![[NSFileManager defaultManager] fileExistsAtPath:library]) {
    // On a Mac the standalone reference test can also compile the same source.
    NSString *path = [[@(__FILE__) stringByDeletingPathExtension] stringByAppendingPathExtension:@"metal"];
    NSString *src = [NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:error];
    if (src) return [device newLibraryWithSource:src options:nil error:error];
    return nil;
  }
#endif
  return [device newLibraryWithURL:[NSURL fileURLWithPath:library] error:error];
}
int main(int argc, char **argv) {
  unsigned fmt = argc > 1 ? atoi(argv[1]) : 540; uint32_t four = argc > 2 ? '420f' : '420v';
  id<MTLDevice> d = MTLCreateSystemDefaultDevice();
  NSDictionary *p0 = @{(id)kIOSurfacePlaneWidth:@8,(id)kIOSurfacePlaneHeight:@8,(id)kIOSurfacePlaneBytesPerElement:@1,(id)kIOSurfacePlaneBytesPerRow:@64,(id)kIOSurfacePlaneOffset:@0,(id)kIOSurfacePlaneSize:@512};
  NSDictionary *p1 = @{(id)kIOSurfacePlaneWidth:@4,(id)kIOSurfacePlaneHeight:@4,(id)kIOSurfacePlaneBytesPerElement:@2,(id)kIOSurfacePlaneBytesPerRow:@64,(id)kIOSurfacePlaneOffset:@512,(id)kIOSurfacePlaneSize:@256};
  IOSurfaceRef s = IOSurfaceCreate((__bridge CFDictionaryRef)@{(id)kIOSurfaceWidth:@8,(id)kIOSurfaceHeight:@8,(id)kIOSurfacePixelFormat:@(four),(id)kIOSurfaceAllocSize:@768,(id)kIOSurfacePlaneInfo:@[p0,p1]});
  if (!s) { printf("no surface\n"); return 1; }
  IOSurfaceLock(s,0,0); uint8_t *b = IOSurfaceGetBaseAddress(s);
  for (int y=0;y<8;y++) for(int x=0;x<8;x++) b[y*64+x] = 16+x*16+y;          /* Y = 16+16x+y */
  for (int y=0;y<4;y++) for(int x=0;x<4;x++){ b[512+y*64+2*x]=64+x*16+y; b[512+y*64+2*x+1]=192-x*16-y; }  /* Cb, Cr */
  IOSurfaceUnlock(s,0,0);
  MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:(MTLPixelFormat)fmt width:8 height:8 mipmapped:NO];
  td.usage = MTLTextureUsageShaderRead|MTLTextureUsageShaderWrite; td.storageMode = MTLStorageModeShared;
  id<MTLTexture> t = [d newTextureWithDescriptor:td iosurface:s plane:0];
  printf("format %u over %s: texture %s\n", fmt, four=='420f'?"420f":"420v", t ? "made" : "REFUSED"); if (!t) return 1;
  NSError *e = nil; id<MTLLibrary> L = loadLibrary(d, &e);
  if (!L) { NSLog(@"Could not open YUV test library: %@", e); return 1; }
  id<MTLCommandQueue> q = [d newCommandQueue]; id<MTLBuffer> o = [d newBufferWithLength:64*16 options:0];
  if (!q || !o) { fprintf(stderr, "No queue or output buffer\n"); return 1; }
  for (NSString *fn in @[@"rd",@"sm"]) {
    id<MTLComputePipelineState> ps = [d newComputePipelineStateWithFunction:[L newFunctionWithName:fn] error:&e];
    if (!ps) { NSLog(@"%@ pipeline failed: %@", fn, e); return 1; }
    id<MTLCommandBuffer> cb=[q commandBuffer]; id<MTLComputeCommandEncoder> ce=[cb computeCommandEncoder];
    [ce setComputePipelineState:ps]; [ce setTexture:t atIndex:0]; [ce setBuffer:o offset:0 atIndex:0];
    [ce dispatchThreads:MTLSizeMake(8,8,1) threadsPerThreadgroup:MTLSizeMake(8,8,1)]; [ce endEncoding]; [cb commit]; [cb waitUntilCompleted];
    if (cb.status != MTLCommandBufferStatusCompleted) { NSLog(@"%@ failed: %@", fn, cb.error); return 1; }
    float *f = o.contents; printf("%s (x,y: r g b a *255):\n", fn.UTF8String);
    for (int y=0;y<8;y++){ for(int x=0;x<8;x++){ float *v=f+4*(y*8+x); printf(" (%d,%d)=%.1f %.1f %.1f %.1f", x,y,v[0]*255,v[1]*255,v[2]*255,v[3]*255);} printf("\n"); }
  }
  id<MTLComputePipelineState> ps = [d newComputePipelineStateWithFunction:[L newFunctionWithName:@"wr"] error:&e];
  if (!ps) { NSLog(@"Write pipeline failed: %@", e); return 1; }
  id<MTLCommandBuffer> cb=[q commandBuffer]; id<MTLComputeCommandEncoder> ce=[cb computeCommandEncoder];
  [ce setComputePipelineState:ps]; [ce setTexture:t atIndex:0]; [ce dispatchThreads:MTLSizeMake(8,8,1) threadsPerThreadgroup:MTLSizeMake(8,8,1)]; [ce endEncoding]; [cb commit]; [cb waitUntilCompleted];
  if (cb.status != MTLCommandBufferStatusCompleted) { NSLog(@"Write failed: %@", cb.error); return 1; }
  printf("write status %ld; Y plane rows 0-2:\n", (long)cb.status);
  IOSurfaceLock(s,kIOSurfaceLockReadOnly,0);
  for (int y=0;y<3;y++){ for(int x=0;x<8;x++) printf(" %3u", b[y*64+x]); printf("\n"); }
  printf("CbCr plane rows 0-1 (Cb,Cr):\n");
  for (int y=0;y<2;y++){ for(int x=0;x<4;x++) printf(" %3u,%3u", b[512+y*64+2*x], b[512+y*64+2*x+1]); printf("\n"); }
  IOSurfaceUnlock(s,kIOSurfaceLockReadOnly,0);
  CFRelease(s);
  printf("expected written: Y(x,y)=16x+y; Cb=100+x+8y; Cr=200-x-8y\n");
  return 0;
}
