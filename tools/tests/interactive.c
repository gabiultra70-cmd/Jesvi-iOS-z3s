#include <assert.h>
#include <stdint.h>
#include "redwood_interactive.h"

int main(void)
{
    assert(rw_serial_gpu_pct(1927 + 518, 5036) == 48);
    assert(rw_serial_gpu_pct(700, 500) == 100);
    assert(rw_serial_gpu_pct(0, 100) == 0);
    assert(rw_serial_gpu_pct(0, 0) == -1);
    assert(rw_light_gpu_floor(0, 1) == 260000);
    assert(rw_light_gpu_floor(1, 0) == 377000);
    assert(rw_light_gpu_floor(1, 1) == 455000);
    assert(rw_touch_fallback_us(50000, 1, 0, 1) == 250000);
    assert(rw_touch_fallback_us(50000, 1, 1, 1) == 50000);
    assert(rw_touch_fallback_us(50000, 1, 0, 0) == 50000);
    assert(rw_touch_fallback_us(8000, 1, 0, 1) == 8000);
    assert(rw_touch_fallback_us(50000, 0, 0, 1) == 50000);
    assert(rw_battery_stage(0, -999) == 0);
    assert(rw_battery_stage(0, 399) == 0);
    assert(rw_battery_stage(0, 400) == 1);
    assert(rw_battery_stage(1, 381) == 1);
    assert(rw_battery_stage(1, 380) == 0);
    assert(rw_battery_stage(1, 420) == 2);
    assert(rw_battery_stage(0, 428) == 2);
    assert(rw_battery_stage(2, -999) == 2);
    assert(rw_battery_stage(2, 401) == 2);
    assert(rw_battery_stage(2, 400) == 1);
    assert(rw_battery_stage(2, 370) == 0);
    unsigned streak = 0;
    int zones[4] = {71, 55, 60, 72};
    assert(!rw_warm_next(0, &streak, zones));
    zones[3] = 60;
    assert(!rw_warm_next(0, &streak, zones) && streak == 0);
    zones[1] = 72;
    assert(!rw_warm_next(0, &streak, zones));
    assert(!rw_warm_next(0, &streak, zones));
    assert(rw_warm_next(0, &streak, zones));
    zones[1] = 64;
    assert(rw_warm_next(1, &streak, zones) && streak == 0);
    zones[0] = -1;
    assert(rw_warm_next(1, &streak, zones));
    zones[0] = 64;
    assert(!rw_warm_next(1, &streak, zones));
    assert(rw_animation_floor(572000, 377000, 29, 30) == 377000);
    assert(rw_animation_floor(572000, 377000, 30, 30) == 572000);
    assert(rw_animation_floor(572000, 377000, -1, 30) == 572000);
    assert(rw_animation_floor(260000, 377000, 0, 30) == 260000);
    assert(rw_animation_floor(2106000, 1794000, 44, 45) == 1794000);
    assert(rw_animation_floor(2106000, 1794000, 45, 45) == 2106000);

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
