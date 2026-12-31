#ifndef REDWOOD_BIPLANAR_H
#define REDWOOD_BIPLANAR_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#if defined(__aarch64__) && defined(__ARM_NEON)
#include <arm_neon.h>
#endif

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

/* ARM64 Clang rounds the luma product first, then uses a fused multiply-add
 * for each chroma contribution. Match vfmaq even when a compiler chooses
 * another contraction order for the last few pixels of a row. */
static inline float
rw_add_chroma(float base, float coefficient, float channel)
{
#if defined(__aarch64__) && defined(__ARM_NEON)
    return vfmas_lane_f32(base, coefficient, vdup_n_f32(channel), 0);
#elif defined(__aarch64__)
    return __builtin_fmaf(coefficient, channel, base);
#else
    return base + coefficient * channel;
#endif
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
        const float green = rw_add_chroma(yy, matrix[3], cb);
        dst[0] = rw_u8(rw_add_chroma(yy, matrix[1], cr) + matrix[2]);
        dst[1] = rw_u8(rw_add_chroma(green, matrix[4], cr) + matrix[5]);
        dst[2] = rw_u8(rw_add_chroma(yy, matrix[6], cb) + matrix[7]);
    }
    dst[3] = 255;
}

#if defined(__aarch64__) && defined(__ARM_NEON) && !defined(RW_BIPLANAR_SCALAR)

/* Eight interleaved CbCr samples cover sixteen luma pixels. Keep the two
 * channels separate and delay rounding until after both 3:1 filters. */
static inline uint16x8x2_t
rw_neon_vertical(const uint8_t *near_row, const uint8_t *far_row)
{
    const uint8x8x2_t a = vld2_u8(near_row), b = vld2_u8(far_row);
    const uint8x8_t three = vdup_n_u8(3);
    uint16x8x2_t v;
    v.val[0] = vmlal_u8(vmovl_u8(b.val[0]), a.val[0], three);
    v.val[1] = vmlal_u8(vmovl_u8(b.val[1]), a.val[1], three);
    return v;
}

static inline uint16x8x2_t
rw_neon_horizontal(uint16x8_t previous, uint16x8_t current, uint16x8_t next)
{
    const uint16x8_t center = vmulq_n_u16(current, 3);
    const uint16x8_t even = vaddq_u16(center, vextq_u16(previous, current, 7));
    const uint16x8_t odd = vaddq_u16(center, vextq_u16(current, next, 1));
    return vzipq_u16(even, odd);
}

static inline uint8x16_t
rw_neon_rounded(uint16x8x2_t pair)
{
    return vcombine_u8(vrshrn_n_u16(pair.val[0], 4), vrshrn_n_u16(pair.val[1], 4));
}

static inline uint16x4_t
rw_neon_u8(float32x4_t v)
{
    /* Match rw_u8: add half then truncate, saturating the final byte. */
    const float32x4_t positive = vmaxq_f32(v, vdupq_n_f32(0.f));
    return vmovn_u32(vcvtq_u32_f32(vaddq_f32(positive, vdupq_n_f32(0.5f))));
}

static inline uint16x4x3_t
rw_neon_rgb4(uint16x4_t y, uint16x4_t cb, uint16x4_t cr, const float *m)
{
    const float32x4_t l = vmulq_n_f32(vcvtq_f32_u32(vmovl_u16(y)), m[0]);
    const float32x4_t u = vcvtq_n_f32_u32(vmovl_u16(cb), 4);
    const float32x4_t v = vcvtq_n_f32_u32(vmovl_u16(cr), 4);
    const float32x4_t r = vfmaq_n_f32(l, v, m[1]);
    const float32x4_t g = vfmaq_n_f32(vfmaq_n_f32(l, u, m[3]), v, m[4]);
    const float32x4_t b = vfmaq_n_f32(l, u, m[6]);
    uint16x4x3_t rgb;
    rgb.val[0] = rw_neon_u8(vaddq_f32(r, vdupq_n_f32(m[2])));
    rgb.val[1] = rw_neon_u8(vaddq_f32(g, vdupq_n_f32(m[5])));
    rgb.val[2] = rw_neon_u8(vaddq_f32(b, vdupq_n_f32(m[7])));
    return rgb;
}

static inline void
rw_neon_rgba8(uint8_t *dst, uint8x8_t luma, uint16x8_t cb, uint16x8_t cr, const float *m)
{
    const uint16x8_t y = vmovl_u8(luma);
    const uint16x4x3_t a = rw_neon_rgb4(vget_low_u16(y), vget_low_u16(cb), vget_low_u16(cr), m);
    const uint16x4x3_t b = rw_neon_rgb4(vget_high_u16(y), vget_high_u16(cb), vget_high_u16(cr), m);
    uint8x8x4_t rgba;
    for (unsigned c = 0; c < 3; ++c)
        rgba.val[c] = vqmovn_u16(vcombine_u16(a.val[c], b.val[c]));
    rgba.val[3] = vdup_n_u8(255);
    vst4_u8(dst, rgba);
}

/* Slide by one block and reuse the next values. Require an entire block
 * ahead for vld2, even for an unpadded final row. Replicate lane zero at
 * the left border. The existing scalar code clamps the right border. */
static inline size_t
rw_neon_row(uint8_t *dst, const uint8_t *luma, const uint8_t *near_row,
            const uint8_t *far_row, size_t width, const float *matrix)
{
    if (width < 32) return 0;
    uint16x8x2_t current = rw_neon_vertical(near_row, far_row), previous;
    previous.val[0] = vdupq_laneq_u16(current.val[0], 0);
    previous.val[1] = vdupq_laneq_u16(current.val[1], 0);
    size_t x = 0;
    for (; width - x >= 32; x += 16) {
        const uint16x8x2_t next = rw_neon_vertical(near_row + x + 16, far_row + x + 16);
        const uint16x8x2_t cb = rw_neon_horizontal(previous.val[0], current.val[0], next.val[0]);
        const uint16x8x2_t cr = rw_neon_horizontal(previous.val[1], current.val[1], next.val[1]);
        const uint8x16_t y = vld1q_u8(luma + x);
        if (!matrix) {
            uint8x16x4_t rgba;
            rgba.val[0] = rw_neon_rounded(cr);
            rgba.val[1] = y;
            rgba.val[2] = rw_neon_rounded(cb);
            rgba.val[3] = vdupq_n_u8(255);
            vst4q_u8(dst + 4 * x, rgba);
        } else {
            rw_neon_rgba8(dst + 4 * x, vget_low_u8(y), cb.val[0], cr.val[0], matrix);
            rw_neon_rgba8(dst + 4 * x + 32, vget_high_u8(y), cb.val[1], cr.val[1], matrix);
        }
        previous = current;
        current = next;
    }
    return x;
}
#endif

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
        size_t x = 0;
#if defined(__aarch64__) && defined(__ARM_NEON) && !defined(RW_BIPLANAR_SCALAR)
        x = rw_neon_row(dst, l, near_row, far_row, width, m);
#endif
        uint32_t current = rw_vertical_pair(near_row, far_row, x / 2);
        uint32_t left = x ? rw_vertical_pair(near_row, far_row, x / 2 - 1) : current;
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
