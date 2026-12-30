/* IOSurface metadata shared by the DRM bridge and its host tests. */
#ifndef REDWOOD_PRIME_H
#define REDWOOD_PRIME_H

#include <stdint.h>
#include <stddef.h>

struct redwood_drm_surface {
	uint32_t surface;                       /* the IOSurface's ID */
	uint32_t handle;                        /* (the kernel's: which of the two is asked) */
	uint64_t size;                          /* back: how big the buffer is, */
	uint32_t offset, row_bytes;             /* where the pixels start in it and how long a row of them is, */
	uint32_t width, height, pixel_format, planes;   /* and what they are */
};

/* The Mali service owns one buffer per live IOSurface. A cache entry
 * contains the exact metadata returned by the import, including its handle.
 * The caller holds prime_lock for lookup, import and close. */
enum { RW_PRIME_SLOTS = 1024, RW_MALI_HANDLES = 8192 };
struct rw_prime_cache {
    struct redwood_drm_surface slots[RW_PRIME_SLOTS];
    /* One-based slot. Zero means uncached, including ordinary private BOs. */
    uint16_t by_handle[RW_MALI_HANDLES + 1];
};

static inline unsigned
rw_prime_index(uint32_t surface)
{
    return (surface * 2654435761u) % RW_PRIME_SLOTS;
}

static inline const struct redwood_drm_surface *
rw_prime_find(const struct rw_prime_cache *cache, uint32_t surface)
{
    const struct redwood_drm_surface *entry = &cache->slots[rw_prime_index(surface)];
    return surface && entry->surface == surface && entry->handle ? entry : NULL;
}

static inline void
rw_prime_forget(struct rw_prime_cache *cache, uint32_t handle)
{
    if (!handle || handle > RW_MALI_HANDLES) return;
    unsigned slot = cache->by_handle[handle];
    if (!slot) return;
    struct redwood_drm_surface *entry = &cache->slots[slot - 1];
    if (entry->handle == handle) {
        entry->surface = entry->handle = 0;
    }
    cache->by_handle[handle] = 0;
}

static inline void
rw_prime_store(struct rw_prime_cache *cache, const struct redwood_drm_surface *request)
{
    if (!request->surface || !request->handle || request->handle > RW_MALI_HANDLES) return;
    unsigned slot = rw_prime_index(request->surface);
    /* Invalidate the handle's old slot and the displaced slot's reverse
     * mapping. Closing the displaced buffer must leave the new one intact. */
    rw_prime_forget(cache, request->handle);
    rw_prime_forget(cache, cache->slots[slot].handle);
    cache->slots[slot] = *request;
    cache->by_handle[request->handle] = (uint16_t)(slot + 1);
}

#endif
