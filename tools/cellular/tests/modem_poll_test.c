#include <assert.h>
#include "../modem_poll.h"

int
main(void)
{
    assert(cellular_poll_delay_us(1, 1, 0) == CELLULAR_POLL_IDLE_US);
    assert(cellular_poll_delay_us(1, 1, 1) == CELLULAR_POLL_ACTIVE_US);
    assert(cellular_poll_delay_us(1, 0, 0) == CELLULAR_POLL_ACTIVE_US);
    assert(cellular_poll_delay_us(0, 1, 0) == CELLULAR_POLL_ACTIVE_US);
    assert(cellular_watchdog_restart_allowed(10000, 0));
    assert(!cellular_watchdog_restart_allowed(899, 0));
    assert(!cellular_watchdog_restart_allowed(10000, 10000));
    assert(!cellular_watchdog_restart_allowed(10899, 10000));
    assert(cellular_watchdog_restart_allowed(10900, 10000));
    assert(!cellular_watchdog_restart_allowed(9999, 10000));
    return 0;
}
