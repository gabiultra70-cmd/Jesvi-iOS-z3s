#ifndef REDWOOD_BIPLANAR_H
#define REDWOOD_BIPLANAR_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* One 4:2:0 surface (plane 0 Y, plane 1 interleaved Cb Cr at half size each way) into RGBA8
 * pixels r = Cr, g = Y, b = Cb, a = 255, the chroma filtered as an Apple GPU does it: chroma
 * sample k sits between luma 2k and 2k+1, so luma 2k takes 1/4 of k-1 and 3/4 of k, luma 2k+1
 * 3/4 of k and 1/4 of k+1, edges clamped; both directions, rounded to the nearest. */
/*
 * Format 500 (YCbCr to RGB over a 4:2:0 surface), as an Apple M4 computes it (~/s20-probes/f500 on
 * the Mac, 13 December; fitted to within 0.12/255 over independent Y, Cb and Cr): the chroma filtered
 * as for format 540 above, then R = kY Y + kRCr Cr + cR, G = kY Y + kGCb Cb + kGCr Cr + cG,
 * B = kY Y + kBCb Cb + cB, in 0-255 units. BT.601 unless the surface's IOSurfaceYCbCrMatrix says
 * ITU_R_709_2; video range for 420v, full range for 420f (whose chroma Apple scales by 255/256).
 * Order: kY, kRCr, cR, kGCb, kGCr, cG, kBCb, cB.
 */
static const float rw_ycbcr_to_rgb[4][8] = {
	{ 1.1644f, 1.5956f, -222.72f, -0.3913f, -0.8131f, 135.56f, 2.0176f, -277.06f },   /* 601 video */
	{ 1.0000f, 1.3961f, -178.57f, -0.3426f, -0.7114f, 134.88f, 1.7653f, -226.10f },   /* 601 full */
	{ 1.1644f, 1.7928f, -248.10f, -0.2133f, -0.5328f,  76.88f, 2.1122f, -289.00f },   /* 709 video */
	{ 1.0000f, 1.5686f, -200.72f, -0.1863f, -0.4663f,  83.53f, 1.8481f, -236.53f },   /* 709 full */
};

static inline uint8_t
rw_u8(float v)
{
	return v <= 0.0f ? 0 : v >= 255.0f ? 255 : (uint8_t)(v + 0.5f);
}

/*
 * Keep Cb and Cr in two 16-bit lanes. Even after both filters the largest
 * sum is 16 * 255, so multiplication by 3 cannot carry between lanes.
 * The two vertical samples are shared by both pixels of a horizontal pair.
 */
static inline uint32_t
rw_chroma_pair(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 16);
}

static inline uint32_t
rw_vertical_pair(const uint8_t *near_row, const uint8_t *far_row, size_t x)
{
    return 3u * rw_chroma_pair(near_row + 2 * x) + rw_chroma_pair(far_row + 2 * x);
}

static inline void
rw_store_pixel(uint8_t *dst, uint8_t y, uint32_t pair, const float *matrix)
{
    if (matrix == NULL) {
        dst[0] = (uint8_t)(((pair >> 16) + 8) >> 4);
        dst[1] = y;
        dst[2] = (uint8_t)(((pair & 0xffffu) + 8) >> 4);
    } else {
        const float yy = matrix[0] * y;
        const float cb = (pair & 0xffffu) * (1.0f / 16);
        const float cr = (pair >> 16) * (1.0f / 16);
        dst[0] = rw_u8(yy + matrix[1] * cr + matrix[2]);
        dst[1] = rw_u8(yy + matrix[3] * cb + matrix[4] * cr + matrix[5]);
        dst[2] = rw_u8(yy + matrix[6] * cb + matrix[7]);
    }
    dst[3] = 255;
}

static inline size_t
rw_rgba_size(size_t width, size_t height)
{
    return height && width <= SIZE_MAX / 4 / height ? width * height * 4 : 0;
}

static inline bool
rw_biplanar_to_rgba(uint8_t *out, size_t width, size_t height, const uint8_t *luma, size_t luma_row,
                    const uint8_t *chroma, size_t chroma_row, size_t chroma_width, size_t chroma_height,
                    int matrix)
{
    if (!out || !luma || !chroma || !rw_rgba_size(width, height) || matrix < 0 || matrix > 4 ||
        luma_row < width || luma_row > SIZE_MAX / height || chroma_width < (width + 1) / 2 ||
        chroma_height < height / 2 + height % 2 || chroma_width > chroma_row / 2 ||
        chroma_row > SIZE_MAX / chroma_height) {
        return false;
    }
    const float *m = matrix ? rw_ycbcr_to_rgb[matrix - 1] : NULL;
    for (size_t y = 0; y < height; ++y) {
        const size_t k = y / 2;
        const size_t far_y = (y & 1) ? (k + 1 < chroma_height ? k + 1 : k) : (k ? k - 1 : 0);
        const uint8_t *near_row = chroma + k * chroma_row;
        const uint8_t *far_row = chroma + far_y * chroma_row;
        const uint8_t *l = luma + y * luma_row;
        uint8_t *dst = out + y * width * 4;
        uint32_t current = rw_vertical_pair(near_row, far_row, 0), left = current;

        size_t x = 0;
        for (; x + 1 < width; x += 2) {
            const size_t j = x / 2 + 1;
            const uint32_t right = j < chroma_width ? rw_vertical_pair(near_row, far_row, j) : current;
            rw_store_pixel(dst + 4 * x, l[x], 3 * current + left, m);
            rw_store_pixel(dst + 4 * x + 4, l[x + 1], 3 * current + right, m);
            left = current;
            current = right;
        }
        if (x != width) rw_store_pixel(dst + 4 * x, l[x], 3 * current + left, m);
    }
    return true;
}

#endif
