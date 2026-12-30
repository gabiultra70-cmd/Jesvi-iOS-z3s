/* Exercise the exact DECON timing helper used by MiniIOMobileFramebuffer. */
#include <assert.h>
#include <stdio.h>
#include "MiniIOMobileFramebufferTiming.h"

static void
test_refresh(unsigned hz)
{
    const uint64_t period = 1000000000 / hz, offset = 300000;
    const uint64_t now = 400 * period, prev = now - period;
    assert(rw_next_vsync(now, 0, period, 0, offset) == now + period);
    assert(rw_next_vsync(now, prev, period, now, offset) == now + offset);
    /* A later sample for this refresh must not cause another notification. */
    assert(rw_next_vsync(now, now, period, now, offset) == now + period + offset);
    /* Ignore stale/future interrupts and a leftover 250 ms standby deadline. */
    assert(rw_next_vsync(now, prev, period, now - 120 * period, offset) == now + period);
    assert(rw_next_vsync(now, prev, period, now + 1, offset) == now + period);
    assert(rw_next_vsync(now, now + 250000000, period, 0, offset) == now + period);
    /* Recover from a late callback on phase, without replaying missed frames. */
    assert(rw_next_vsync(now + 4 * period + 1, prev, period, 0, offset) == now + 5 * period);
    uint64_t sent = now + offset;
    for (unsigned i = 0; i < 10000; ++i) {
        uint64_t callback = sent + i * 139u % (period / 4);
        uint64_t irq = now + i * period + (i % 5) * 4000;
        uint64_t next = rw_next_vsync(callback, sent, period, irq, offset);
        assert(next > callback && next > sent + period / 2);
        assert(next == irq + period + offset);
        sent = next;
    }
}

int main(void)
{
    test_refresh(60);
    test_refresh(120);
    puts("PASS: DECON phase, duplicate suppression, delayed callbacks and standby recovery");
    return 0;
}
