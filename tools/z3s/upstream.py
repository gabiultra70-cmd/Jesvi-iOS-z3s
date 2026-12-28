#!/usr/bin/env python3
"""Build a standalone view of the pinned board drivers for host tests."""
import argparse
import io
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DEVICE = ROOT / "devices/exynos990/z3s"
REVISION = "fb1b43d3243736c56a41fda43111aac834091daf"
TESTS = ("exynos_dpp_test", "exynos_clock_test", "exynos_cores_test",
         "exynos_keys_test", "sec_ts_driver_test", "mali_driver_test", "backlight_driver_test")
# Keep the PC tests independent of Apple's images, the kernel build, and any
# private files in the reference checkout. Never amend the checkout in place.
FILES = (
    "tools/boards.py", "tools/boardfile.py", "tools/devicetree.py",
    "tools/kconfig.py", "tools/gen_headers.py", "Kconfig", "arch/arm64/Kconfig",
    "drivers/Kconfig", "drivers/board/Kconfig", "drivers/iokit/Kconfig",
    "security/Kconfig", "fs/Kconfig", "arch/arm64/boot/efi.h",
    "arch/arm64/boot/src/platform.h", "arch/arm64/boot/dts/qemu-virt",
    "drivers/board/*.h", "drivers/board/drivers.c", "drivers/board/exynos_dpp.c",
    "drivers/board/exynos_cores.c", "drivers/board/exynos_clock.c",
    "drivers/board/mali.c", "drivers/board/sec_ts.c", "include/board/*.h",
    "drivers/board/exynos_keys.c", "drivers/board/backlight.c", "drivers/board/board.c",
    "workbench/devices", "workbench/fakekernel", *("workbench/" + t + ".c" for t in TESTS),
)


def stage(reference, dest):
    """Export the named Git objects only. Never read untracked files."""
    data = subprocess.check_output(["git", "-C", str(reference), "archive", "--format=tar",
                                    REVISION, "--", *FILES])
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        if any(not (m.isfile() or m.isdir()) for m in archive):
            raise ValueError("unexpected link or device in board sources")
        archive.extractall(dest, filter="data")
    board = dest / "arch/arm64/boot/dts/z3s"
    board.mkdir(parents=True)
    for name in ("board.dts", "soc.dtsi", "z3s.config"):
        shutil.copyfile(DEVICE / name, board / name)
    # The upstream include root is named sys/board in the kernel.
    shutil.copytree(dest / "include/board", dest / "include/sys/board")
    # Do this outside any working tree. A mismatch must fail before compiling.
    for opts in (["--check"], []):
        subprocess.run(["git", "apply", "--whitespace=error", *opts, str(HERE / "drivers.patch")],
                       cwd=dest, check=True)


def generate(dest):
    env = dict(os.environ, HAKIOS_DEVICES="", KCONFIG_FRAGMENTS="", PYTHONUTF8="1")
    profile = "arch/arm64/boot/dts/z3s/z3s.config"
    for args in (["tools/boards.py", "check"], ["tools/boards.py", "doctor", "z3s"],
                 ["tools/gen_headers.py", "--out", "generated", profile],
                 # Keep workbench's fictional phone fixtures out of the platform tables above.
                 ["tools/gen_headers.py", "--devices", "workbench/devices", "--out", "fixtures", profile]):
        subprocess.run([sys.executable, "-B", *args], cwd=dest, env=env, check=True)
    generated = dest / "generated"
    for name in ("board_table.h", "platforms.h", "user_boards.h"):
        text = (generated / name).read_text()
        if '"z3s"' not in text or re.search(r'c[12]s|phone-|n98[0-9]|3088|2316', text, re.I):
            raise ValueError(f"{name}: unexpected device in generated tables")
    flags = dict(re.findall(r"^#define CONFIG_(\w+) ([01])$",
                            (generated / "kconfig.h").read_text(), re.M))
    for key in ("EXYNOS_Z3S", "EXYNOS_KEYS", "EXYNOS_CLOCK", "EXYNOS_CORES", "MALI_G77",
                "IOKIT_MALI", "IOKIT_FRAMEBUFFER", "TOUCH_SEC_TS", "BACKLIGHT"):
        if flags.get(key) != "1":
            raise ValueError(f"missing driver {key}")
    for key in ("EXYNOS_PEN", "EXYNOS_CAMERA", "ADRENO_A6XX", "IOKIT_GPU", "MAX77705",
                "S2MPB02", "WIFI_BCM4375", "USB_DWC3", *(k for k in flags if k.startswith("QCOM_"))):
        if flags.get(key) != "0":
            raise ValueError(f"unexpected driver {key}")
    print("PASS z3s board and driver selection", flush=True)


def firmware_check(dest, output):
    """Build the read-only GOP diagnostic. No firmware or loader image is needed."""
    opts = ["-std=gnu11", "-Wall", "-Wextra", "-Werror", "-fshort-wchar",
            "-Iarch/arm64/boot", "-Igenerated"]
    subprocess.run(["cc", *opts, str(HERE / "gop_test.c"), "-o", "gop_test"], cwd=dest, check=True)
    subprocess.run(["./gop_test"], cwd=dest, check=True, timeout=15)
    subprocess.run(["clang", "--target=aarch64-pc-windows-msvc", "-ffreestanding",
                    "-fno-builtin", "-fno-stack-protector", "-mgeneral-regs-only", "-O2",
                    *opts, "-Wno-unused-function", "-c", str(HERE / "gop.c"), "-o", "gop.obj"],
                   cwd=dest, check=True)
    subprocess.run(["lld-link", "/machine:arm64", "/subsystem:efi_application", "/entry:efi_main",
                    "/nodefaultlib", "/out:gop.efi", "gop.obj"], cwd=dest, check=True)
    image = (dest / "gop.efi").read_bytes()
    pe, = struct.unpack_from("<I", image, 0x3c)
    if (image[:2] != b"MZ" or image[pe:pe+6] != b"PE\x00\x00\x64\xaa" or
            struct.unpack_from("<H", image, pe+24)[0] != 0x20b or
            struct.unpack_from("<H", image, pe+24+68)[0] != 10):
        raise ValueError("expected ARM64 PE32+ EFI application")
    print(f"PASS standalone ARM64 EFI display check ({len(image)} bytes)", flush=True)
    if output:
        output.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dest / "gop.efi", output / "z3s-gop.efi")


def drivers(dest, arm=False):
    """Run real driver code against upstream's host-side MMIO models."""
    cc = (["aarch64-linux-gnu-gcc", "-static", "-O2"] if arm else
          ["cc", "-O1", "-fno-omit-frame-pointer", "-fsanitize=address,undefined",
           "-fno-sanitize-recover=undefined", "-no-pie"])
    env = dict(os.environ, ASAN_OPTIONS="detect_leaks=0")
    total = 0
    names = set()
    failed = []
    for name in TESTS:
        binary = dest / name
        tables = "fixtures" if name == "backlight_driver_test" else "generated"
        compile_test = [*cc, "-std=gnu11", "-Wall", "-Wextra", "-Wno-unknown-pragmas",
                        "-Wno-unused-parameter", "-pthread", "-Iworkbench", "-Iworkbench/fakekernel",
                        "-Idrivers", "-Iinclude", "-I" + tables, "-Iarch/arm64/boot",
                        "workbench/fakekernel/fakekernel.c", f"workbench/{name}.c", "-o", binary]
        if subprocess.run(compile_test, cwd=dest).returncode:
            failed.append(f"{name} did not compile")
            continue
        execute = (["qemu-aarch64"] if arm else []) + [str(binary)]
        scenarios = subprocess.check_output(execute, cwd=dest, text=True, env=env, timeout=30).split()
        if not scenarios or len(scenarios) != len(set(scenarios)):
            raise ValueError(f"{name}: empty or duplicate scenarios")
        for scenario in scenarios:
            print(f"{name} {scenario}", flush=True)
            try:
                subprocess.run([*execute, scenario], cwd=dest, env=env, timeout=120, check=True)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                failed.append(f"{name}/{scenario}: {exc}")
        total += len(scenarios)
        names.update(scenarios)
    required = {"z3s_domains", "z3s_thermal", "z3s_scanout", "z3s_power", "z3s_touch_rest",
                "z3s_idle_deadline", "the_keys", "power_goes_and_comes"}
    if not required <= names:
        failed.append(f"missing driver scenarios: {sorted(required - names)}")
    if failed:
        raise RuntimeError("Driver scenarios failed:\n" + "\n".join(failed))
    print(f"PASS {total} driver scenarios on {'ARM64 QEMU' if arm else 'host ASan/UBSan'}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Git checkout containing the pinned revision")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--tables-only", action="store_true", help="no C compiler required")
    modes.add_argument("--arm64", action="store_true", help="run the driver suite under qemu-aarch64")
    parser.add_argument("--output", type=Path, help="save the standalone read-only GOP diagnostic")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="z3s-host-") as tmp:
        dest = Path(tmp)
        stage(args.reference.resolve(), dest)
        generate(dest)
        if not args.tables_only:
            if not args.arm64:
                firmware_check(dest, args.output)
            drivers(dest, args.arm64)


if __name__ == "__main__":
    main()
