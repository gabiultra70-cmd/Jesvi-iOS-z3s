/* Wired charging policy for the 128 GB Exynos S20 Ultra. No I/O here. */
#ifndef REDWOOD_CHARGE_H
#define REDWOOD_CHARGE_H
#include <stdbool.h>
#include <stdint.h>

/* kern.redwood.charge_mode. A request by itself never implies fast charging. */
enum rw_charge_mode {
    RW_CHARGE_UNKNOWN, RW_CHARGE_UNPLUGGED, RW_CHARGE_WIRED, RW_CHARGE_HOST,
    RW_CHARGE_PD9, RW_CHARGE_AFC9, RW_CHARGE_THERMAL, RW_CHARGE_NO_SENSOR,
    RW_CHARGE_FAULT, RW_CHARGE_WIRELESS, RW_CHARGE_FULL, RW_CHARGE_PAUSED
};

/* SM-G988B Hubble3 EUR. The seven board revisions in the z3s DTBOs have
 * distinct tables for ADC channels 4, 3 and 1. Rows run from 90 to -20 C. */
static const uint16_t rw_z3s_batt_adc[] = {
    293, 334, 392, 458, 535, 625, 738, 860, 998, 1164, 1345, 1546,
    1764, 2002, 2238, 2479, 2707, 2931, 3135, 3306, 3443, 3556, 3644
};
static const uint16_t rw_z3s_chg_adc[] = {
    255, 295, 356, 424, 502, 593, 703, 828, 970, 1135, 1322, 1525,
    1748, 1987, 2230, 2474, 2706, 2923, 3123, 3307, 3452, 3577, 3679
};
static const uint16_t rw_z3s_usb_adc[] = {
    275, 322, 380, 450, 530, 624, 734, 861, 1005, 1171, 1354, 1555,
    1775, 2004, 2240, 2468, 2695, 2914, 3103, 3270, 3398, 3514, 3610
};

static inline int32_t
rw_adc_to_deci(int raw, const uint16_t *table)
{
    if (raw < 0) return INT32_MIN;
    if (raw <= table[0]) return 900;
    for (unsigned i = 1; i < 23; ++i) {
        if (raw <= table[i]) {
            int32_t below = 50 * (raw - table[i - 1]) / (table[i] - table[i - 1]);
            return 900 - 50 * (int32_t)(i - 1) - below;
        }
    }
    return -200;
}

enum rw_fast_guard { RW_FAST_OK, RW_FAST_THERMAL, RW_FAST_SENSOR };

/* Use the original driver's narrower high-current battery window for the
 * entire z3s 9 V session. Both charger and port must remain below 60 C.
 * Require 2 C of recovery before trying again, including after a lost sensor. */
static inline enum rw_fast_guard
rw_fast_guard_next(enum rw_fast_guard previous, int32_t battery, int32_t charger, int32_t port)
{
    if (battery == INT32_MIN || charger == INT32_MIN || port == INT32_MIN ||
        battery <= -200 || charger <= -200 || port <= -200) return RW_FAST_SENSOR;
    int margin = previous == RW_FAST_OK ? 0 : 20;
    if (battery < 150 + margin || battery >= 400 - margin ||
        charger >= 600 - margin || port >= 600 - margin) return RW_FAST_THERMAL;
    return RW_FAST_OK;
}

/* PDOs use 50 mV and 10 mA units. Never treat a variable supply or PPS
 * APDO as fixed voltage. Ignore zero-current entries. */
static inline unsigned
rw_fixed_pdo_ma(uint32_t pdo, unsigned mv)
{
    if ((pdo >> 30) != 0 || ((pdo >> 10) & 0x3ffU) * 50 != mv) return 0;
    return (pdo & 0x3ffU) * 10;
}

/* A fixed 9 V PDO may advertise less than the 1650 mA cable group limit.
 * Round down to the MAX77705's 25 mA granularity, including on readback. */
static inline unsigned
rw_fast_input_ma(bool pd, unsigned offer)
{
    if (!pd) return 1650;
    if (offer < 1500) return 0;
    return (offer < 1650 ? offer : 1650) / 25 * 25;
}

static inline bool
rw_fast_wall(bool wired, bool data_host, unsigned type, unsigned polls,
             enum rw_fast_guard guard)
{
    return wired && !data_host && polls >= 3 && guard == RW_FAST_OK &&
        (type == 0 || type == 2 || type == 3);
}

static inline bool
rw_measured_9v(int mv)
{
    return mv >= 8500 && mv <= 9500;
}

static inline bool
rw_measured_5v(int mv)
{
    return mv >= 4500 && mv <= 5500;
}

/* VBYP and IIN are sampled before any changes to the charger. Only label
 * the mode after a new gauge sample independently confirms the 9 V rail. */
static inline enum rw_charge_mode
rw_charge_status(bool wired, bool wireless, bool charging, bool full, bool host,
                 enum rw_fast_guard guard, bool fault, bool active, bool pd, int mv, int ma)
{
    if (!wired) return wireless ? RW_CHARGE_WIRELESS : RW_CHARGE_UNPLUGGED;
    if (fault) return RW_CHARGE_FAULT;
    if (full) return RW_CHARGE_FULL;
    if (guard == RW_FAST_SENSOR) return RW_CHARGE_NO_SENSOR;
    if (!charging) return guard == RW_FAST_THERMAL ? RW_CHARGE_THERMAL : RW_CHARGE_PAUSED;
    if (host) return RW_CHARGE_HOST;
    if (active && rw_measured_9v(mv) && ma > 0) return pd ? RW_CHARGE_PD9 : RW_CHARGE_AFC9;
    return RW_CHARGE_WIRED;
}

#endif
