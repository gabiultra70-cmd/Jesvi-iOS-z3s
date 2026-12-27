# S20 Ultra SM-G988B · Darwin 27

This branch builds a diagnostic kernel and UEFI loader for the **Exynos 990, 12 GB / 128 GB** variant. The project targets the iPhone 11 iOS 27.2 user environment. The diagnostic archive contains no Apple firmware or iOS user interface and cannot be installed in recovery.

The [reference port](https://github.com/blable3121/Jesvi-iOS/tree/608fd0daaf3855e9e697c7bdd812d6f577ebfa3c) reports a Note20 Ultra boot. We use its XNU 12377.121.6 tree with its GICv2 CPU signalling changes, Exynos clock control and Mali-G77 driver. The kernel release number and the target iOS version are separate. See the [upstream notices](https://github.com/blable3121/Jesvi-iOS/blob/608fd0daaf3855e9e697c7bdd812d6f577ebfa3c/NOTICE.md) for the applicable licences.

## Board differences

The S20 Ultra and Note20 Ultra share a framebuffer address. The build contains only one matching phone entry. The loader also checks for 1440 × 3200 with the expected stride. The S20+ can share that mode, so a future installer still needs an independent SM-G988B model and partition check.

The Samsung Mu firmware reads its loader from the small slot in the firmware image. Once started, the EFI application obtains a separate 64 MiB staging allocation for USB downloads. It avoids the modem, firmware and display ranges and both EL2 reservations. The loader has no disk write path. Boot arguments disable UFS, charging and unverified peripherals. Logs remain in RAM.

The diagnostic profiles request one core, seven cores, then seven with Mali and Metal enabled. They keep firmware scanout at 60 Hz with a 1080 × 2400 render request. The test root has no Apple apps, compositor or Metal plug-in. It can exercise the kernel side only.

## Build and verification

[GitHub Actions](../../.github/workflows/z3s-darwin27.yml) checks the source revision, creates disposable source trees, tests the driver models, builds a phone kernel and validates the payloads. Its QEMU check uses the same kernel and a separate emulator EFI application. The emulator does not model Samsung's UEFI, Exynos pin wiring, Mali or the physical screen.

To prepare a tree on Linux with Git and Python 3.12 or newer, from the top of this repository, use the following commands with empty destination directories.

```sh
git clone --no-checkout --depth 1 -b ios27-c2s https://github.com/blable3121/Jesvi-iOS.git ../reference
python3 ports/darwin27/prepare.py ../reference ../phone
```

The build pins the reference commit in `prepare.py` and refuses a different revision. Follow the workflow for the exact toolchain, kernel, loader and emulator commands.

## Before a ROM can be installed

Confirm the z3s Mu handoff, first kernel log and hardware display path. Measure the actual partition table and validate the space needed by the system and data volumes. Only then add a recovery installer with a matching restore path. The original iOS 16.5 partition offsets and the Note20's offsets cannot be assumed to work for this system. Keep phone-specific files and Apple firmware private.
