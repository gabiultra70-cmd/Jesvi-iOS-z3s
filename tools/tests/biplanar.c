/* Independent per-pixel reference for Metal formats 540 and 500. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "redwood_biplanar.h"

static void
reference(uint8_t dst[4], unsigned x, unsigned y, uint8_t luma,
          const uint8_t *uv, unsigned cw, unsigned ch, unsigned pitch, int matrix)
{
    unsigned j = x / 2, k = y / 2;
    unsigned px = x % 2 ? (j + 1 < cw ? j + 1 : j) : (j ? j - 1 : 0);
    unsigned py = y % 2 ? (k + 1 < ch ? k + 1 : k) : (k ? k - 1 : 0);
    unsigned c[2];
    for (unsigned i = 0; i < 2; ++i) {
        c[i] = 9u * uv[k * pitch + j * 2 + i] + 3u * uv[k * pitch + px * 2 + i] +
               3u * uv[py * pitch + j * 2 + i] + uv[py * pitch + px * 2 + i];
    }
    if (!matrix) {
        dst[0] = (uint8_t)((c[1] + 8) / 16);
        dst[1] = luma;
        dst[2] = (uint8_t)((c[0] + 8) / 16);
    } else {
        const float *m = rw_ycbcr_to_rgb[matrix - 1];
        float yy = m[0] * luma, cb = c[0] / 16.f, cr = c[1] / 16.f;
#if defined(__aarch64__)
        /* Independent oracle. These products of a binary32 coefficient and a
         * 12-bit fixed-point sample fit in binary64. Round to single once per
         * addition, regardless of the optimizer's FP contraction policy. */
        float r = (float)((double)yy + (double)m[1] * cr);
        float g = (float)((double)yy + (double)m[3] * cb);
        g = (float)((double)g + (double)m[4] * cr);
        float b = (float)((double)yy + (double)m[6] * cb);
        dst[0] = rw_u8(r + m[2]);
        dst[1] = rw_u8(g + m[5]);
        dst[2] = rw_u8(b + m[7]);
#else
        dst[0] = rw_u8(yy + m[1] * cr + m[2]);
        dst[1] = rw_u8(yy + m[3] * cb + m[4] * cr + m[5]);
        dst[2] = rw_u8(yy + m[6] * cb + m[7]);
#endif
    }
    dst[3] = 255;
}

/* Cover multiple sliding blocks and the transition to the scalar tail.
 * The last row has no padding. A 5-byte pitch increment shifts the start
 * of successive rows relative to the vector load boundary. */
static unsigned
check_rows(unsigned w, unsigned h, unsigned pad)
{
    unsigned cw = (w + 1) / 2, ch = (h + 1) / 2;
    unsigned yp = w + pad, cp = 2 * cw + pad;
    unsigned ys = (h - 1) * yp + w, cs = (ch - 1) * cp + 2 * cw;
    unsigned size = w * h * 4;
    uint8_t *y = malloc(ys), *uv = malloc(cs), *buf = malloc(size + 2);
    assert(y && uv && buf);
    unsigned state = 17 + 97 * w + h;
    for (unsigned i = 0; i < ys + cs; ++i) {
        state = state * 1664525u + 1013904223u;
        if (i < ys) y[i] = (uint8_t)(state >> 24);
        else uv[i - ys] = (uint8_t)(state >> 24);
    }
    for (int matrix = 0; matrix <= 4; ++matrix) {
        buf[0] = 77;
        buf[size + 1] = 33;
        assert(rw_biplanar_to_rgba(buf + 1, w, h, y, yp, uv, cp, cw, ch, matrix));
        assert(buf[0] == 77 && buf[size + 1] == 33);
        for (unsigned row = 0; row < h; ++row) {
            for (unsigned col = 0; col < w; ++col) {
                uint8_t expected[4];
                reference(expected, col, row, y[row * yp + col], uv, cw, ch, cp, matrix);
                assert(memcmp(buf + 1 + (row * w + col) * 4, expected, 4) == 0);
            }
        }
    }
    free(y);
    free(uv);
    free(buf);
    return 5 * w * h;
}

int main(void)
{
    uint8_t y[48 * 24], uv[48 * 12], rgba[48 * 24 * 4 + 1], expected[4];
#if defined(__aarch64__)
    /* A real boundary case found with the no-padding fixtures. The blue
     * channel is 222.499969 with one rounding, 222.5 with two. Check both
     * the first vector block and the scalar tail against Clang's ARM64 bytes. */
    const uint8_t golden[4] = {255, 216, 222, 255};
    memset(y, 247, 34);
    for (unsigned j = 0; j < 17; ++j) {
        uv[2 * j] = 106;
        uv[2 * j + 1] = (j == 4 || j == 12) ? 236 : 237;
    }
    assert(rw_biplanar_to_rgba(rgba, 34, 1, y, 34, uv, 34, 17, 1, 3));
    assert(!memcmp(rgba + 4 * 7, golden, 4));
    assert(!memcmp(rgba + 4 * 23, golden, 4));
#endif
    for (size_t i = 0; i < sizeof(y); ++i) y[i] = (uint8_t)(i * 13 + 19);
    for (size_t i = 0; i < sizeof(uv); ++i) uv[i] = (uint8_t)(i * 67 + i * i + 193);
    assert(rw_rgba_size(SIZE_MAX, 2) == 0);
    assert(rw_rgba_size(1080, 2400) == 10368000);
    assert(!rw_biplanar_to_rgba(rgba, 4, 4, y, 4, NULL, 4, 2, 2, 0));
    assert(!rw_biplanar_to_rgba(rgba, 4, 4, y, 3, uv, 4, 2, 2, 0));
    assert(!rw_biplanar_to_rgba(rgba, 4, 4, y, 4, uv, 3, 2, 2, 0));
    assert(!rw_biplanar_to_rgba(rgba, 4, 4, y, 4, uv, 4, 2, 1, 0));
    assert(!rw_biplanar_to_rgba(rgba, 4, 4, y, 4, uv, 4, 2, 0, 0));
    assert(!rw_biplanar_to_rgba(rgba, 4, 4, y, 4, uv, 4, 2, 2, 5));
    unsigned pixels = 0;
    for (unsigned h = 1; h <= 24; h++) {
        for (unsigned w = 1; w <= 45; w++) {
            unsigned cw = (w + 1) / 2, ch = (h + 1) / 2;
            for (int matrix = 0; matrix <= 4; ++matrix) {
                rgba[w * h * 4] = 123;
                assert(rw_biplanar_to_rgba(rgba, w, h, y, 48, uv, 48, cw, ch, matrix));
                assert(rgba[w * h * 4] == 123);
                for (unsigned row = 0; row < h; ++row) {
                    for (unsigned col = 0; col < w; ++col) {
                        reference(expected, col, row, y[row * 48 + col], uv, cw, ch, 48, matrix);
                        assert(memcmp(rgba + (row * w + col) * 4, expected, 4) == 0);
                        ++pixels;
                    }
                }
            }
        }
    }
    const unsigned widths[] = {1,2,3,7,15,16,17,30,31,32,33,45,47,48,49,61,62,63,64,65,66,
                               79,80,81,91,129,255,320,539,540,720,1080,1081,1440,1920};
    const unsigned heights[] = {1,2,3,7,14};
    for (size_t w = 0; w < sizeof(widths) / sizeof(*widths); ++w) {
        for (size_t h = 0; h < sizeof(heights) / sizeof(*heights); ++h) {
            pixels += check_rows(widths[w], heights[h], 0);
            pixels += check_rows(widths[w], heights[h], 5);
        }
    }
#if defined(__aarch64__) && defined(__ARM_NEON) && !defined(RW_BIPLANAR_SCALAR)
    puts("PASS: ARM64 NEON and scalar tail, including unaligned and unpadded rows");
#endif
    printf("PASS: %u pixel comparisons across 540 and all four 500 color matrices\n", pixels);
    return 0;
}
