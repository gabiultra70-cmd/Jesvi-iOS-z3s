/* MIT. Single writer in the 50 ms clock thread. */
#ifndef REDWOOD_INTERACTIVE_H
#define REDWOOD_INTERACTIVE_H

#define RW_IDLE_TICKS 20u

/* Battery thermistor in tenths of a degree. Missing readings keep the
 * previous state. This is a clock policy only, independent of charging. */
static inline int
rw_battery_stage(int previous, int c10)
{
    if (c10 == -999) return previous;
    if (c10 >= 420 || (previous == 2 && c10 > 400)) return 2;
    if (c10 >= 400 || (previous && c10 > 380)) return 1;
    return 0;
}

/* Use existing TMU samples. A missing reading cannot clear a warm latch.
 * The regular over-temperature controls are independent of this hint. */
static inline int
rw_warm_next(int warm, unsigned *streak, const int temperatures[4])
{
    int hot = 0, cool = 1;
    for (unsigned i = 0; i < 4; i++) {
        if (temperatures[i] >= 72) hot = 1;
        if (temperatures[i] < 0 || temperatures[i] > 64) cool = 0;
    }
    if (warm || !hot) {
        *streak = 0;
        return warm && !cool;
    }
    return ++*streak >= 3;
}

/* Only lower minimum requests. Utilization can still ask for a faster rung. */
static inline uint32_t
rw_animation_floor(uint32_t requested, uint32_t light, int busy, int threshold)
{
    return busy >= 0 && busy < threshold && requested > light ? light : requested;
}

static inline int
rw_frame_active(uint64_t now, uint64_t frame, uint64_t hold)
{
    return frame != 0 && now >= frame && now - frame < hold;
}

/* Give sustained activity the full memory bandwidth again immediately.
 * Require one second of low work to enter, use a wider band to stay there. */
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
