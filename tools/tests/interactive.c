#include <assert.h>
#include <stdint.h>
#include "redwood_interactive.h"

int main(void)
{
    assert(!rw_frame_active(100,0,20));
    assert(!rw_frame_active(90,91,20));
    assert(rw_frame_active(91,91,20));
    assert(rw_frame_active(110,91,20));
    assert(!rw_frame_active(111,91,20));
    unsigned ticks = 0;
    for (unsigned i = 1; i < 20; i++) {
        ticks = rw_idle_next(ticks, 0, 20, 2);
        assert(ticks < RW_IDLE_TICKS);
    }
    ticks = rw_idle_next(ticks, 0, 20, 3);
    assert(ticks == RW_IDLE_TICKS);
    assert(rw_idle_next(ticks, 0, 40, 16) == ticks);
    assert(!rw_idle_next(ticks, 1, 0, 0));
    assert(!rw_idle_next(ticks, 0, 50, 0));
    assert(!rw_idle_next(ticks, 0, 0, 25));
    assert(!rw_idle_next(ticks, 0, -1, 0));
    assert(!rw_idle_next(ticks, 0, 0, -1));
    assert(!rw_frame_boost(1, 0, 0, 1, 0));
    assert(rw_frame_boost(0, 0, 0, 1, 0));
    assert(rw_frame_boost(1, 1, 0, 1, 0));
    assert(rw_frame_boost(1, 0, 1, 0, 0));
    assert(rw_frame_boost(1, 0, 0, 1, 1));
    assert(!rw_frame_boost(1, 0, 0, 0, 1));
    assert(rw_mif_limit(2028000, 1) == 1352000);
    assert(rw_mif_limit(2028000, 0) == 2028000);
    assert(rw_mif_limit(421000, 1) == 421000);
    assert(!rw_mif_limit(0, 1));
    return 0;
}
