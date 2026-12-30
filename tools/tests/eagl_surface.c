/* Exercise EAGL's production sampling and surface checksum on the host. */
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include "eagl_surface.h"

int main(void)
{
    uint8_t bytes[3 * 64 + 9];
    for (size_t i = 0; i < sizeof(bytes); ++i) bytes[i] = (uint8_t)(i * 13 + 19);
    for (unsigned alignment = 0; alignment < 8; ++alignment) {
        uint8_t *base = bytes + alignment;
        for (size_t size = 0; size <= 192; ++size) {
            uint64_t original = surface_sum(base, size);
            base[size] ^= 0x80;
            assert(surface_sum(base, size) == original);
            base[size] ^= 0x80;
            for (size_t i = 0; i < size; ++i) {
                base[i] ^= 0x40;
                assert(surface_sum(base, size) != original);
                base[i] ^= 0x40;
            }
        }
    }

    /* Exactly one scan per slot per interval, also across frame rollover. */
    for (unsigned frame = 0; frame < RW_EAGL_WRAP_PERIOD; ++frame) {
        unsigned count = 0;
        for (unsigned slot = 0; slot < 24; ++slot) count += rw_wrapped_due(frame, slot);
        assert(count == 24 / RW_EAGL_WRAP_PERIOD);
    }
    for (unsigned slot = 0; slot < 24; ++slot) {
        unsigned seen = 0;
        for (unsigned i = 0; i < RW_EAGL_WRAP_PERIOD; ++i)
            seen += rw_wrapped_due(UINT_MAX - 1 + i, slot);
        assert(seen == 1);
    }
    printf("PASS: EAGL byte coverage and staggered scans every %d frames\n", RW_EAGL_WRAP_PERIOD);
    return 0;
}
