#include <assert.h>
#include <stdio.h>
#include "redwood_prime.h"

int main(void)
{
    static struct rw_prime_cache cache;
    struct redwood_drm_surface a = { .surface = 1, .handle = 2,
        .size = 4352 * 2400, .width = 1080, .height = 2400, .row_bytes = 4352 };
    struct redwood_drm_surface b = { .surface = a.surface + RW_PRIME_SLOTS,
        .handle = RW_MALI_HANDLES, .width = 1920, .height = 1080, .planes = 2 };
    assert(!rw_prime_find(&cache, a.surface));
    rw_prime_store(&cache, &a);
    const struct redwood_drm_surface *entry = rw_prime_find(&cache, a.surface);
    assert(entry && entry->handle == a.handle && entry->size == a.size);
    assert(entry->height == 2400 && entry->row_bytes == 4352);
    /* Colliding IDs evict by slot. Closing the old buffer must be harmless. */
    assert(rw_prime_index(a.surface) == rw_prime_index(b.surface));
    rw_prime_store(&cache, &b);
    assert(!rw_prime_find(&cache, a.surface));
    assert(!cache.by_handle[a.handle]);
    rw_prime_forget(&cache, a.handle);
    assert(rw_prime_find(&cache, b.surface)->planes == 2);
    /* A handle can later represent another IOSurface at a different slot. */
    a.surface = RW_PRIME_SLOTS;
    a.handle = b.handle;
    rw_prime_store(&cache, &a);
    assert(!rw_prime_find(&cache, b.surface));
    assert(rw_prime_find(&cache, a.surface)->width == 1080);
    rw_prime_forget(&cache, a.handle);
    assert(!rw_prime_find(&cache, a.surface));
    rw_prime_forget(&cache, 0);
    rw_prime_forget(&cache, UINT32_MAX);
    a.handle = RW_MALI_HANDLES + 1;
    rw_prime_store(&cache, &a);
    assert(!rw_prime_find(&cache, a.surface));
    a.handle = 0;
    rw_prime_store(&cache, &a);
    assert(!rw_prime_find(&cache, a.surface));
    a.surface = 0;
    a.handle = 1;
    rw_prime_store(&cache, &a);
    assert(!rw_prime_find(&cache, 0));

    /* Exercise every valid kernel handle and repeated full-cache turnover. */
    for (unsigned n = 1; n <= RW_MALI_HANDLES; ++n) {
        a.handle = a.surface = n;
        rw_prime_store(&cache, &a);
    }
    for (unsigned n = 1; n <= RW_MALI_HANDLES; ++n) {
        if (n <= RW_MALI_HANDLES - RW_PRIME_SLOTS) {
            assert(!cache.by_handle[n] && !rw_prime_find(&cache, n));
        } else {
            assert(rw_prime_find(&cache, n)->handle == n);
        }
        rw_prime_forget(&cache, n);
        assert(!rw_prime_find(&cache, n));
    }
    puts("PASS: Mali import metadata, collisions, handle reuse and 8192 closes");
    return 0;
}
