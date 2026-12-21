/* MIT. Single writer in the 50 ms clock thread. */
#ifndef REDWOOD_INTERACTIVE_H
#define REDWOOD_INTERACTIVE_H

#define RW_IDLE_TICKS 20u

/* Give sustained activity the full memory bandwidth again immediately.
 * Require one second of low work to enter, use a wider band to stay there. */
static inline int
rw_frame_active(uint64_t now, uint64_t frame, uint64_t hold)
{
    return frame != 0 && now >= frame && now - frame < hold;
}

static inline unsigned
rw_idle_next(unsigned ticks, int interactive, int peak_cpu, int gpu)
{
    if (interactive || peak_cpu < 0 || gpu < 0) return 0;
    if (ticks >= RW_IDLE_TICKS) {
        return peak_cpu >= 50 || gpu >= 25 ? 0 : RW_IDLE_TICKS;
    }
    return peak_cpu <= 25 && gpu <= 10 ? ticks + 1 : 0;
}

/* A single clock update on the Home Screen should not boost every cluster. */
static inline int
rw_frame_boost(int quiet, int touching, int waking, int recent, int burst)
{
    return waking || (recent && (!quiet || touching || burst));
}

static inline unsigned
rw_mif_limit(unsigned requested, int idle)
{
    return idle && requested > 1352000u ? 1352000u : requested;
}
#endif
