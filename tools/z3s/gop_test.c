/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "gop.c"

static efi_gop_mode_info info = {
    .width = 1440, .height = 3200, .pixel_format = 1, .pixels_per_scanline = 1440,
};
static efi_gop_mode mode = {
    .max_mode = 1, .info_size = sizeof(info), .info = &info,
    .fb_base = 0xf1000000, .fb_size = 18432000,
};
static efi_gop gop = { .mode = &mode };
static efi_status locate_status;
static efi_status EFIAPI lookup(const efi_guid *guid, void *registration, void **found)
{
    static const efi_guid expected = EFI_GOP_GUID;
    assert(!registration && memcmp(guid, &expected, sizeof(*guid)) == 0);
    *found = &gop;
    return locate_status;
}

int main(void)
{
    const struct platform *p = &platform_z3s;
    assert(sizeof(platforms) / sizeof(*platforms) == 1 && platforms[0] == p);
    assert(strcmp(p->name, "z3s") == 0 && p->fb_base == 0xf1000000);
    assert(p->cores == 8 && p->small_cores == 0xf && !p->psci_hvc);
    for (int i = 0; i < p->cores; ++i) {
        uint64_t id = i < 6 ? i : 0x100 + i - 6;
        assert(core_mpidr(p, i) == id && core_number(p, id) == i);
    }
    assert(core_number(p, 6) == -1 && core_number(p, 0x102) == -1);
    assert(p->gic_version == 2 && p->gic_dist == 0x10101000 && p->gic_redist == 0x10102000);
    assert(p->counter_hz == 26000000 && p->ufs == 0x13100000 && p->ufs_exynos);
    assert(!p->own.partition && !p->own.first_lba && !p->own.last_lba && !p->own.write_first);
    assert(!p->log && !p->log_tail);
    efi_boot_services bs = { .locate_protocol = lookup };
    efi_system_table st = { .bs = &bs };
    assert(efi_main(NULL, NULL) == BAD_PARAMETER);
    assert(efi_main(NULL, &st) == 0);
    locate_status = EFI_ERROR_BIT | 14;
    assert(efi_main(NULL, &st) == locate_status);
    assert(check_gop(NULL) == BAD_PARAMETER);
    gop.mode = NULL;
    assert(check_gop(&gop) == BAD_PARAMETER);
    gop.mode = &mode;
    mode.info = NULL;
    assert(check_gop(&gop) == BAD_PARAMETER);
    mode.info = &info;
    mode.info_size--;
    assert(check_gop(&gop) == BAD_PARAMETER);
    mode.info_size++;
    mode.mode = 1;
    assert(check_gop(&gop) == BAD_PARAMETER);
    mode.mode = 0;
    mode.fb_size--;
    assert(check_gop(&gop) == UNSUPPORTED);
    mode.fb_size++;
    mode.fb_base += 4096;
    assert(check_gop(&gop) == UNSUPPORTED);
    mode.fb_base -= 4096;
    info.height = 3088;
    assert(check_gop(&gop) == UNSUPPORTED);
    info.height = 3200;
    info.width = 1080;
    assert(check_gop(&gop) == UNSUPPORTED);
    info.width = 1440;
    info.pixels_per_scanline++;
    assert(check_gop(&gop) == UNSUPPORTED);
    info.pixels_per_scanline--;
    for (unsigned i = 0; i < 4; ++i) {
        info.pixel_format = i;
        assert(check_gop(&gop) == (i < 2 ? 0 : UNSUPPORTED));
    }
    puts("PASS z3s GOP, GICv2, UFS, 8 core IDs and no declared writable partition");
    return 0;
}
