#include <assert.h>
#include <stdio.h>
#include "redwood_tap_wake.h"

static struct rw_wake_tap tap;
static bool
sample(unsigned type, unsigned finger, uint32_t x, uint32_t y, uint64_t time)
{
    struct redwood_touch event = { time, type, finger, x, y };
    return rw_tap_wakes(&tap, &event, 400);
}

int main(void)
{
    const unsigned down = REDWOOD_TOUCH_DOWN, up = REDWOOD_TOUCH_UP, move = REDWOOD_TOUCH_MOVE;
    assert(!sample(up, 0, 32000, 32000, 20));
    assert(!sample(down, 0, 32000, 32000, 100));
    assert(sample(up, 0, 32000, 32000, 176));
    assert(!sample(up, 0, 32000, 32000, 176));
    assert(!sample(down, 2, 5243, 2622, 200));
    assert(sample(up, 2, 5243 + 3276, 2622 + 1638, 600));
    assert(!sample(down, 3, 40000, 30000, 1000));
    assert(!sample(up, 3, 40000, 30000, 1401));
    const unsigned edges[][2] = {{5242,32000}, {60293,32000}, {32000,2621}, {32000,62914}};
    for (unsigned i = 0; i < 4; ++i) {
        assert(!sample(down, 0, edges[i][0], edges[i][1], 2000));
        assert(!sample(up, 0, edges[i][0], edges[i][1], 2100));
    }
    assert(!sample(down, 0, 32000, 32000, 3000));
    assert(!sample(move, 0, 32000, 33639, 3020));
    assert(!sample(up, 0, 32000, 32000, 3050));
    for (unsigned first = 0; first < 2; ++first) {
        assert(!sample(down, 0, 32000, 32000, 4000));
        assert(!sample(down, 1, 32000, 32000, 4020));
        assert(!sample(up, first, 32000, 32000, 4040));
        assert(!sample(up, 1 - first, 32000, 32000, 4060));
        assert(tap.down == 0);
    }
    assert(!sample(down, 0, 32000, 32000, 5000));
    assert(!sample(down, 0, 32000, 32000, 6000)); /* previous lift lost */
    assert(sample(up, 0, 32000, 32000, 6050));
    assert(!sample(down, 0, 32000, 32000, 7000));
    assert(!sample(up, 0, 32000, 32000, 6999));
    assert(!sample(down, 32, 32000, 32000, 8000));
    assert(!sample(up, 32, 32000, 32000, 8070));
    assert(!tap.down);
    puts("PASS: intentional taps, curved edges, motion, multiple contacts and lost releases");
    return 0;
}
