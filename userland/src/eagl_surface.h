#ifndef RW_EAGL_SURFACE_H
#define RW_EAGL_SURFACE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#if defined(__aarch64__)
#include <arm_neon.h>
#endif

/* Spread silent changes over about 33 ms of continuous rendering.
 * z3s uses two frames at 60 Hz. The original 120 Hz path uses four. */
#ifndef RW_EAGL_WRAP_PERIOD
#define RW_EAGL_WRAP_PERIOD 4
#endif
#if RW_EAGL_WRAP_PERIOD != 2 && RW_EAGL_WRAP_PERIOD != 4
#error "Unsupported wrapped surface sampling interval"
#endif

static inline bool
rw_wrapped_due(unsigned frame, unsigned slot)
{
	return (frame + slot) % RW_EAGL_WRAP_PERIOD == 0;
}

/*
 * What a surface's memory adds up to (surface_changed()), at the speed memory is read: sixteen 32-bit lanes, each a
 * polynomial of its words (sum * odd + word), so any one changed word changes the result, and the lanes do not wait
 * for each other. (Was one 64-bit multiply chain, a word at a time: ~1 ms a frame of the window server's drawing
 * thread on a full-screen surface, 2026-12-08.)
 */
static inline uint64_t
surface_sum(const uint8_t *base, size_t size)
{
	uint64_t sum = size, word;
	size_t at = 0;
#if defined(__aarch64__)
	const uint32x4_t k = vdupq_n_u32(0x9e3779b1u);
	uint32x4_t a0 = vdupq_n_u32(1), a1 = vdupq_n_u32(2), a2 = vdupq_n_u32(3), a3 = vdupq_n_u32(4);

	for (; at + 64 <= size; at += 64) {
		a0 = vmlaq_u32(vreinterpretq_u32_u8(vld1q_u8(base + at)), a0, k);
		a1 = vmlaq_u32(vreinterpretq_u32_u8(vld1q_u8(base + at + 16)), a1, k);
		a2 = vmlaq_u32(vreinterpretq_u32_u8(vld1q_u8(base + at + 32)), a2, k);
		a3 = vmlaq_u32(vreinterpretq_u32_u8(vld1q_u8(base + at + 48)), a3, k);
	}
	{
		uint32_t lanes[16];

		vst1q_u32(lanes, a0);
		vst1q_u32(lanes + 4, a1);
		vst1q_u32(lanes + 8, a2);
		vst1q_u32(lanes + 12, a3);
		for (unsigned i = 0; i < 16; i++) {
			sum = (sum ^ lanes[i]) * 0x9e3779b97f4a7c15ull;
			sum ^= sum >> 29;
		}
	}
#endif
	for (; at + 8 <= size; at += 8) {
		memcpy(&word, base + at, 8);
		sum = (sum ^ word) * 0x9e3779b97f4a7c15ull;
		sum ^= sum >> 29;
	}
	/* The last visible row can end partway through a word. Read exactly
	 * the remaining bytes, even on an unaligned wrapped surface. */
	if (at < size) {
		word = 0;
		memcpy(&word, base + at, size - at);
		sum = (sum ^ word) * 0x9e3779b97f4a7c15ull;
		sum ^= sum >> 29;
	}
	return sum;
}

#endif
