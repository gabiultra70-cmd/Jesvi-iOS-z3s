/* SM-G988B RAM-only loader. Included after efi.h, before conventions.h. */
#ifndef Z3S_STAGE_H
#define Z3S_STAGE_H

#define PAYLOAD_MAX_SIZE 0x04000000ULL
#define PAYLOAD_BASE z3s_payload
static uint64_t z3s_payload;

/* The Note's GOP has the same base but a different mode. These values
 * qualify the firmware handoff only. The S20+ can share that mode too. */
static int
z3s_display(const efi_gop_mode *mode)
{
	return mode && mode->info && mode->fb_base == 0xF1000000ULL &&
	    mode->info->width == 1440 && mode->info->height == 3200 &&
	    mode->info->pixels_per_scanline == 1440 &&
	    mode->fb_size >= 1440ULL * 3200 * 4;
}

/* Mu has already loaded this application. The embedded XNUP slot in
 * the FD is small, and a 64 MiB staging area there would overwrite DXE.
 * Ask UEFI for owned pages inside a DRAM bank, below the EL2 carveouts.
 * Avoid both modem ranges, ABOX, the FD, the GOP and the 8 GB EL2 hole. */
static int
z3s_reserve(efi_boot_services *bs)
{
	static const struct { uint64_t lo, end; } banks[] = {
		{ 0xA00000000ULL, 0xAFE800000ULL },
		{ 0x880000000ULL, 0x9FEC00000ULL },
		{ 0x84000000ULL, 0xBAB00000ULL },
	};
	const uint64_t pages = PAYLOAD_MAX_SIZE >> 12;

	for (unsigned i = 0; i < sizeof(banks) / sizeof(banks[0]); i++) {
		uint64_t addr = banks[i].end - 1;
		if (EFI_ERROR(bs->allocate_pages(AllocateMaxAddress, EfiLoaderData, pages, &addr))) continue;
		if (addr >= banks[i].lo && addr <= banks[i].end - PAYLOAD_MAX_SIZE && !(addr & 4095)) {
			z3s_payload = addr;
			return 1;
		}
		bs->free_pages(addr, pages);
	}
	return 0;
}
#endif
