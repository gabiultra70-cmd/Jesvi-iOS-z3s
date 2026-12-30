/* Touch coordinates use the full 16-bit range at either panel resolution. */
#ifndef REDWOOD_TAP_WAKE_H
#define REDWOOD_TAP_WAKE_H

#include <stdbool.h>
#include "redwood_input.h"

struct rw_wake_tap {
    uint32_t down;
    uint32_t finger;
    uint32_t x, y;
    uint64_t at;
    bool eligible;
};

static inline uint32_t
rw_tap_distance(uint32_t a, uint32_t b)
{
    return a < b ? b - a : a - b;
}

/* Return true only on the release of a single, deliberate tap. The time
 * limit is in the event source's monotonic clock units. */
static inline bool
rw_tap_wakes(struct rw_wake_tap *tap, const struct redwood_touch *t, uint64_t limit)
{
    if (t->finger >= 32) return false;
    const uint32_t bit = 1u << t->finger;
    if (t->type == REDWOOD_TOUCH_DOWN) {
        /* Recover a reused tracking ID after a lost release. A separate
         * finger that is still down always disqualifies the gesture. */
        if (tap->down == bit && t->time >= tap->at && t->time - tap->at > limit)
            tap->down = 0;
        if (tap->down) {
            tap->eligible = false;
        } else {
            tap->finger = t->finger;
            tap->at = t->time;
            tap->x = t->x;
            tap->y = t->y;
            /* Exclude 8% on each curved edge and 4% at each end. */
            tap->eligible = t->x >= 5243 && t->x <= 60292 && t->y >= 2622 && t->y <= 62913;
        }
        tap->down |= bit;
        return false;
    }
    if (!(tap->down & bit)) return false;
    if (t->type == REDWOOD_TOUCH_UP) tap->down &= ~bit;
    if (tap->finger != t->finger) return false;
    /* At most 5% horizontal and 2.5% vertical movement. */
    if (rw_tap_distance(t->x, tap->x) > 3276 || rw_tap_distance(t->y, tap->y) > 1638)
        tap->eligible = false;
    if (t->type != REDWOOD_TOUCH_UP) return false;
    bool wake = tap->eligible && !tap->down && t->time >= tap->at && t->time - tap->at <= limit;
    tap->eligible = false;
    return wake;
}

#endif
