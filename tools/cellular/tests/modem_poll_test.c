#include <assert.h>
#include "../modem_poll.h"

int
main(void)
{
    assert(cellular_poll_delay_us(1, 1, 0) == CELLULAR_POLL_IDLE_US);
    assert(cellular_poll_delay_us(1, 1, 1) == CELLULAR_POLL_ACTIVE_US);
    assert(cellular_poll_delay_us(1, 0, 0) == CELLULAR_POLL_ACTIVE_US);
    assert(cellular_poll_delay_us(0, 1, 0) == CELLULAR_POLL_ACTIVE_US);
    return 0;
}
