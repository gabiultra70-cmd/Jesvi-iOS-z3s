/* Test the actual loader allocation and display gates with a mock EFI. */
#include <assert.h>
#include <stdio.h>
#include "efi.h"
#include "z3s/stage.h"

static uint64_t offers[3];
static unsigned attempts, releases;

static efi_status allocate(int type, int kind, uint64_t pages, uint64_t *address)
{
    assert(type == AllocateMaxAddress && kind == EfiLoaderData && pages == 16384);
    assert(attempts < 3);
    uint64_t result = offers[attempts++];
    if (!result) return EFI_ERROR_BIT | 9;
    assert(result + PAYLOAD_MAX_SIZE - 1 <= *address);
    *address = result;
    return 0;
}

static efi_status release(uint64_t addr, uint64_t pages)
{
    assert(addr == offers[attempts - 1] && pages == 16384);
    releases++;
    return 0;
}

int main(void)
{
    efi_boot_services bs = { .allocate_pages = allocate, .free_pages = release };
    efi_gop_mode_info info = { .width = 1440, .height = 3200, .pixels_per_scanline = 1440 };
    efi_gop_mode mode = { .info = &info, .fb_base = 0xf1000000, .fb_size = 1440 * 3200 * 4 };
    assert(!z3s_display(NULL) && z3s_display(&mode));
    info.height = 3088;
    assert(!z3s_display(&mode));
    info.height = 3200;
    mode.fb_size--;
    assert(!z3s_display(&mode));
    mode.fb_size++;
    info.pixels_per_scanline = 1080;
    assert(!z3s_display(&mode));
    info.pixels_per_scanline = 1440;
    mode.fb_base = 0xf0000000;
    assert(!z3s_display(&mode));
    assert(!z3s_reserve(&bs) && !PAYLOAD_BASE && attempts == 3 && !releases);
    attempts = 0;
    offers[0] = 0xafe800000ULL - PAYLOAD_MAX_SIZE;
    assert(z3s_reserve(&bs) && PAYLOAD_BASE == offers[0] && attempts == 1);
    attempts = 0;
    offers[0] = 0x9fec00000ULL; /* 8 GB EL2 reservation */
    offers[1] = 0xf0000000ULL;  /* modem */
    offers[2] = 0x84000000ULL;
    assert(z3s_reserve(&bs) && PAYLOAD_BASE == offers[2] && attempts == 3 && releases == 2);
    puts("PASS: GOP dimensions, staging allocation, reserved memory and allocation failure");
}
