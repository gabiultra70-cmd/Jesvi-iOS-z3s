#!/usr/bin/env python3
"""Materialize a fresh z3s kernel and loader tree from the pinned blable iOS 27.2 source."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

PORT = Path(__file__).resolve().parent
REPO = PORT.parents[1]
PIN = "c0aec6618e5e8790579de2aedb8cde507a19c64a"
SOURCE = "https://github.com/blable3121/iOS-c2s.git"
GIT = os.environ.get("GIT_EXE", "git")
# The kit contains only open boot components and a minimal test root.
INPUTS = [
    "arch", "drivers", "kernel", "crypto", "fs", "security", "include", "init", "lib",
    "Kconfig", "build.config.*", "LICENSES", "NOTICE.md",
    "tools/boards.py", "tools/boardfile.py", "tools/devicetree.py", "tools/kconfig.py",
    "tools/gen_headers.py", "tools/apfs/mkapfs.py", "tools/qemu-init", "tools/qemu-root.sh",
    "tools/qemu-kernel.sh", "tools/kernel-view.sh", "tools/ci-say.sh", "workbench",
    ":(exclude)arch/arm64/boot/uefi", ":(exclude)arch/arm64/boot/dts/c2s",
]
BASE_ARGS = ("debug=0x14e fuel=0 charge=0 ufs=0 ufs_write=0 fb_hz=60 panel_hz=60 fbwidth=1080 fbheight=2400 "
             "bootcpu=4 loader_return_after=120 domains=0 links=0 modem_low=0 rd=md0")
PROFILES = {
    "first": BASE_ARGS + " cpus=1 clocks=0 rests=0",
    "smp": BASE_ARGS + " cpus=7 clocks_max=85",
    "metal": BASE_ARGS + " cpus=7 clocks_max=85 mali=1 metal=1",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    require(text.count(old) == 1, f"source mismatch in {path.name}: {old[:55]}")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def export(source, dest):
    git = [GIT, "-C", str(source)]
    actual = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
    require(actual == PIN, "Unexpected source revision. Use the reviewed commit listed in prepare.py.")
    dest.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryFile() as output:
        subprocess.run(git + ["archive", "--format=tar", PIN, "--", *INPUTS], stdout=output, check=True)
        output.seek(0)
        with tarfile.open(fileobj=output) as archive:
            require(all(m.isfile() or m.isdir() for m in archive), "Unexpected link in the source archive")
            archive.extractall(dest, filter="data")
    dts = dest / "arch/arm64/boot/dts/z3s"
    dts.mkdir()
    shutil.copyfile(PORT / "z3s/board.dts", dts / "board.dts")
    soc = subprocess.check_output(git + ["show", PIN + ":arch/arm64/boot/dts/c2s/soc.dtsi"])
    (dts / "soc.dtsi").write_bytes(soc)
    shutil.copyfile(PORT / "z3s/z3s.config", dest / "arch/arm64/configs/kconfig/z3s.config")


def phone_loader(boot):
    # The boot firmware has already loaded loader.efi from its small FD slot.
    # USB downloads go to a new allocation. No payload at the legacy address is read.
    shutil.copyfile(PORT / "z3s/stage.h", boot / "src/z3s_stage.h")
    edit(boot / "loader.c", '#include "efi.h"', '#include "efi.h"\n#include "src/z3s_stage.h"')
    edit(boot / "loader.c", "\tIMAGE = image;", """\tIMAGE = image;

	if (EFI_ERROR(BS->locate_protocol(&gop_guid, NULL, (void **)&GOP)) ||
	    !GOP || !z3s_display(GOP->mode)) return EFI_ERROR_BIT | 3;
	if (!z3s_reserve(BS)) return EFI_ERROR_BIT | 9;
	memset((void *)PAYLOAD_BASE, 0, PAYLOAD_MAX_SIZE);""")
    # Use the same validated firmware mode, without doing a second lookup.
    edit(boot / "loader.c", """if (EFI_ERROR(BS->locate_protocol(&gop_guid, NULL, (void **)&GOP)) || GOP->mode == NULL ||
	    GOP->mode->info == NULL || GOP->mode->fb_base == 0)""", "if (!z3s_display(GOP->mode))")
    edit(boot / "loader.c", 'print("platform %s\\n", PLAT->name);',
         'if (PLAT != &platform_z3s) return EFI_ERROR_BIT | 3;\n\tprint("platform %s\\n", PLAT->name);')
    # A diagnostic run must not select recovery as the next boot target.
    edit(boot / "loader.c", "\tif (PLAT->exynos_pmu != 0) {\n\t\texynos_start_into(INFORM3_RECOVERY);\n\t}", "")
    # No log partition, DSU changes or raw storage writes on an unqualified phone.
    log = boot / "src/logstore.c"
    raw = log.read_text(encoding="utf-8")
    edit(log, raw[raw.index("find_log_partition(void)"):raw.index('/*\n * The "staged" buffer')],
         "find_log_partition(void)\n{\n\treturn NULL; /* USB logs only */\n}\n\n")
    edit(log, """s = write ? bio->write_blocks(bio, bio->media->media_id, lba, n, at) :
		    bio->read_blocks(bio, bio->media->media_id, lba, n, at);""",
         """if (write) return EFI_ERROR_BIT | 8;
		s = bio->read_blocks(bio, bio->media->media_id, lba, n, at);""")
    (boot / "src/dsu_write.c").write_text("""/* z3s has no DSU write target. */
static int
dsu_write(efi_block_io *data, uint64_t offset, const uint8_t *src, uint64_t n)
{
	return 0;
}
""", encoding="utf-8")
    edit(boot / "src/commands.c", "\tint busy = running_live != NULL;", """\tint busy = running_live != NULL;

	if (!(starts_with(cmd, "getvar:") || str_eq(cmd, "oem log") || str_eq(cmd, "upload") ||
	    str_eq(cmd, "oem memmap") || str_eq(cmd, "oem run") || str_eq(cmd, "oem stop") ||
	    (!busy && starts_with(cmd, "download:")))) {
		fb_reply("FAIL", "z3s RAM diagnostic loader");
		return;
	}""")
    # Do not let an old payload select Note20 pins or a forced physical address.
    allowed = " ||\n\t      ".join(f'str_eq(pi.cmdline, "{args}")' for args in PROFILES.values())
    edit(boot / "src/run.c", 'const char *base_cmdline = (PLAT->uart != 0 && !own_serial) ? "debug=0x8 serial=3 " : "debug=0x8 ";',
         'const char *base_cmdline = (PLAT->uart != 0 && !own_serial) ? "serial=3 " : "";')
    edit(boot / "src/run.c", "\tif (!have_checkpoint) {", """\tif (pi.forced_base || pi.resident || pi.resident_rd || pi.identity || pi.own_start ||
	    pi.logo || pi.checkpoint || pi.usb_mode ||
	    !pi.ramdisk || !pi.ramdisk_size || !(""" + allowed + """)) {
		print("z3s: expected a RAM diagnostic payload\\n");
		return 0;
	}
	if (!have_checkpoint) {""")
    for path in (boot / "src").glob("*.c"):
        require("->write_blocks(" not in path.read_text(encoding="utf-8"),
                f"Unexpected EFI write in {path.name}")


def verify(dest):
    dts = dest / "arch/arm64/boot/dts"
    board = (dts / "z3s/board.dts").read_text(encoding="utf-8")
    args = re.search(r"bootargs\s*=\s*([^;]+);", board)
    require(args and " ".join(re.findall(r'"([^"]+)"', args[1])) == BASE_ARGS, "boot argument drift")
    require(not re.search(r"\bstorage\s*\{|\blog(-tail)?\s*=", board), "storage needs board evidence")
    require(not (dts / "c2s/board.dts").exists(), "Note20 and S20 Ultra framebuffer collision")
    profile = json.loads((REPO / "devices/exynos990/z3s/device.json").read_text(encoding="utf-8"))
    require(profile["models"] == ["SM-G988B"] and profile["platform"] == "exynos990", "unexpected phone")
    conf = (REPO / "common/devices/z3s.conf").read_text(encoding="utf-8")
    for key, value in (("FB_BASE", "0xF1000000"), ("FD_BASE", "0xE8000000"),
                       ("FD_SIZE", "0x200000"), ("PAYLOAD_BASE", "0xE8100000")):
        require(re.search(rf"^{key}={value}\b", conf, re.M), f"check the Jesvi {key} again")
    path = REPO / "devices/exynos990/y2s/legacy/uefi-y2s/Platforms/Samsung/y2sPkg/y2s.dsc"
    for field, value in (("Width", 1440), ("Height", 3200), ("ColorDepth", 32)):
        require(f"PcdFrameBuffer{field}|{value}" in path.read_text(encoding="utf-8"), "GOP mismatch")
    env = dict(os.environ, PYTHONUTF8="1", HAKIOS_DEVICES="", KCONFIG_FRAGMENTS="z3s")
    for cmd in (["tools/boards.py", "check"], ["tools/gen_headers.py"]):
        subprocess.run([sys.executable, *cmd], cwd=dest, env=env, check=True)
    generated = dest / "build/boards"
    loader = (generated / "platforms.h").read_text(encoding="utf-8")
    primary = loader.split("struct platform platform_z3s = {", 1)[1].split("\n};", 1)[0]
    for item in ('.name = "z3s"', ".gic_version = 2", ".gic_dist = 0x10101000",
                 ".gic_redist = 0x10102000", ".fb_base = 0xf1000000", ".cores = 8"):
        require(item in primary, "missing platform field " + item)
    require(".own =" not in primary and "platform_c2s" not in loader, "unsafe platform selection")
    boards = (generated / "board_table.h").read_text(encoding="utf-8")
    require('"z3s"' in boards and '"c2s"' not in boards, "kernel board mismatch")
    config = (generated / "kconfig.h").read_text(encoding="utf-8")
    for key, value in re.findall(r"^(CONFIG_\w+)=(y|n)$", (PORT / "z3s/z3s.config").read_text(), re.M):
        require(f"#define {key} {int(value == 'y')}\n" in config, "Kconfig mismatch " + key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Git checkout at the pinned revision")
    parser.add_argument("dest", type=Path, help="a new build directory")
    parser.add_argument("--qemu", action="store_true", help="use the independent GICv2 emulator loader")
    args = parser.parse_args()
    dest = args.dest.resolve()
    export(args.source.resolve(), dest)
    boot = dest / "arch/arm64/boot"
    edit(boot / "dts/qemu-virt/soc.dtsi", "gic-redist = <0x080A0000>;",
         "gic-version = <2>;\n\t\tgic-redist = <0x08010000>;")
    if not args.qemu:
        phone_loader(boot)
    verify(dest)
    print("Validated the z3s board and " + ("GICv2 QEMU" if args.qemu else "RAM-only phone") + " profile")


if __name__ == "__main__":
    main()
