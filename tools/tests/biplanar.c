/* Independent per-pixel reference for Metal formats 540 and 500. */
#include <assert.h>
#include <stdio.h>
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
        dst[0] = rw_u8(yy + m[1] * cr + m[2]);
        dst[1] = rw_u8(yy + m[3] * cb + m[4] * cr + m[5]);
        dst[2] = rw_u8(yy + m[6] * cb + m[7]);
    }
    dst[3] = 255;
}

int main(void)
{
    uint8_t y[48 * 24], uv[48 * 12], rgba[48 * 24 * 4 + 1], expected[4];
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
    printf("PASS: %u pixel comparisons across 540 and all four 500 color matrices\n", pixels);
    return 0;
}
