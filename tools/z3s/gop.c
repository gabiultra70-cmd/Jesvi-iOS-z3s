/* SPDX-License-Identifier: MIT
 * Standalone read-only GOP diagnostic, built against the pinned platform table.
 * It returns to its caller without setting a mode or leaving boot services.
 * Matching this mode alone does not establish a phone's identity.
 */
#include "efi.h"
#include "src/platform.h"

#define UNSUPPORTED (EFI_ERROR_BIT | 3)
#define BAD_PARAMETER (EFI_ERROR_BIT | 2)
#define PIXEL_BYTES 4u
#define WIDTH 1440u
#define HEIGHT 3200u

static efi_status check_gop(const efi_gop *gop)
{
    const efi_gop_mode *mode = gop ? gop->mode : NULL;
    if (!mode || !mode->info || mode->info_size < sizeof(*mode->info) ||
        mode->mode >= mode->max_mode)
        return BAD_PARAMETER;
    const efi_gop_mode_info *info = mode->info;
    if (mode->fb_base != platform_z3s.fb_base ||
        mode->fb_size < WIDTH * HEIGHT * PIXEL_BYTES ||
        info->width != WIDTH || info->height != HEIGHT ||
        info->pixels_per_scanline != WIDTH || info->pixel_format > 1)
        return UNSUPPORTED;
    return 0;
}

efi_status EFIAPI efi_main(efi_handle image, efi_system_table *table)
{
    static const efi_guid guid = EFI_GOP_GUID;
    void *interface = NULL;
    (void)image;
    if (!table || !table->bs || !table->bs->locate_protocol)
        return BAD_PARAMETER;
    efi_status status = table->bs->locate_protocol(&guid, NULL, &interface);
    if (!EFI_ERROR(status))
        status = check_gop(interface);
    if (table->con_out && table->con_out->output_string) {
        const char16 *line = EFI_ERROR(status)
            ? (const char16 *)L"z3s GOP mismatch or unavailable\r\n"
            : (const char16 *)L"z3s GOP 1440x3200, 5760 bytes per row\r\n";
        table->con_out->output_string(table->con_out, line);
    }
    return status;
}
