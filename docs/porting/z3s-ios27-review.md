# S20 Ultra hardware and recovery review

This branch implements checks around the existing SM-G988B 12 GB / 128 GB profile and its Restore packager. It does not contain a complete iOS 27 migration or an iOS 27 installer. The XNU kernel and runtime drivers remain those of the iOS 16.5 base. No new firmware image has been flashed.

The full iOS 27 build path includes removal of cryptographic protections. Those transformations have been excluded from this work. There is no supported command on this branch that produces a working iOS 27 system ZIP.

The reviewed sources are pinned.

| Source | Revision |
| --- | --- |
| User's Jesvi base | `bb51b2a9ad98a4eb540ec263d69b376ffc4d7236` |
| Updated Note20 source | `fb1b43d3243736c56a41fda43111aac834091daf` |
| Earlier diagnostic source | `608fd0daaf3855e9e697c7bdd812d6f577ebfa3c` |

[Updated README](https://github.com/blable3121/iOS-c2s/blob/fb1b43d3243736c56a41fda43111aac834091daf/README.md) and [Exynos guide](https://github.com/blable3121/iOS-c2s/blob/fb1b43d3243736c56a41fda43111aac834091daf/Documentation/exynos990.md) describe a Note20 Ultra port. The guide still describes the other Exynos 990 phones as untested. The Exynos guide itself is unchanged between the two upstream revisions above. The surrounding implementation changed, including S-Pen, touch, cameras, Wi-Fi and graphics.

## Mapping the guide to Jesvi

Every hardware area, boot stage and input listed by the guide is covered below. This is a component mapping. It does not claim that every line of the upstream repository has been audited.

| Guide area and upstream location | Jesvi base counterpart | Decision in this branch |
| --- | --- | --- |
| XNU 12377 tree and `kernel/patches/0001-build.patch` through `0007-vfs.patch` | XNU 8796 under `xnu/`, `xnu-deps/` | No transplant. The trees have different interfaces and the newer patch set includes protection changes outside this work. |
| Mali kernel driver, `drivers/board/mali.c`, `drivers/iokit/BoardMali.cpp` | `xnu/files/bsd/dev/redwood_mali.c` and the existing IOKit graphics code | Retained. New driver interface must be evaluated separately from the whole kernel patch set. Prior model tests do not establish phone compatibility. |
| Native Metal bundle and shader compiler, `graphics/mali/` | Existing Metal libraries built by `userland/` | Retained. New arm64e link output was tested on the earlier branch, but is not a drop-in replacement for this base. |
| Cores, clock control and heat, `exynos_cores.c`, `exynos_clock.c` | `psci_smp.c` and `redwood_exynos_acpm.c` in `xnu/files/` | Retained. Do not copy the Note20's peripheral power defaults or a 100-percent clock setting. No new temperature or battery result is claimed. |
| GICv2, timer and watchdog in `c2s/soc.dtsi` | `common/devices/z3s.conf`, GIC and PSCI files under `xnu/files/osfmk/arm64/` | Retained. Existing S20 Ultra memory and interrupt profile remains active. |
| UFS controller, `ufshc.c` | `redwood_ufs.c`, `redwood_ufshc.c` and `xnuloader/loader.c` | Physical sizes cross-checked against the S20 Ultra log. No new storage driver installed. |
| PCIe and pins, `exynos_pcie.c`, `exynos_pins.h` | `redwood_exynos_pcie.c` and the existing board drivers | Retained. A matching SoC does not establish matching peripheral wiring. |
| Display and brightness, `exynos_panel.h`, `exynos_dpp.c` | `MiniIOMobileFramebuffer.cpp` and its mode header | Preserve 1440 × 3200 native geometry, the current 1080 × 2400 rendering mode and 60 Hz default. Panel observation is `81 21 04`. Reject Note20 geometry and panel names in the effective target. |
| Touch, `sec_ts.c` | `redwood_sec_ts.c` | Retained. Current upstream changes have not been tested with the S20 Ultra touch firmware. |
| Battery and charging, `max77705.c` | `redwood_max77705.c`, `redwood_battery.c` | Retained. Keep the existing 4855 mAh design-capacity setting and existing charge protections. No Note20 charge limits imported. |
| Power rails and flashlight, `exynos_rails.c`, `s2mpb02.c` | Board-specific logic in existing Exynos drivers and target boot arguments | No additions. Flashlight profile remains empty. |
| Wi-Fi, `bcm4375.c` | `redwood_bcm4375.c` and `redwood_exynos_pcie.c` | Retained. The phone's own firmware and NVRAM remain external. |
| Bluetooth, `exynos_bt.c` | `redwood_exynos_bt.c` | Retained. New Note20 pin and power settings excluded. |
| Sound and microphone, `exynos_sound.c`, `exynos_mic.c` | `redwood_exynos_sound.c`, `redwood_sound.c` and userland audio code | Retained. No Note20 amplifier calibration imported. |
| Vibration, `exynos_haptic.c` | `redwood_haptic.c` | No addition. The S20 Ultra haptic profile remains empty. |
| Sensor hub, `bcm4775.c` | `redwood_sensors.c`, `redwood_bcm_shub.h` | No addition. Unverified hub profile remains empty. |
| Cameras and laser autofocus, `exynos_camera.c`, `components/camera/` | Existing `redwood_camera*` files and `TARGET_CAMERA` | No Note20 registers, sensors, calibration or autofocus configuration imported. The S20 Ultra camera and laser-AF profiles remain unqualified. |
| S-Pen, `exynos_pen.c` and related components | `TARGET_HAS_SPEN` | Explicitly false in the S20 Ultra target. No pen driver imported. |
| UEFI platform, `arch/arm64/boot/uefi/c2s/` | `devices/exynos990/y2s/legacy/uefi-y2s/` and `UEFI_TARGET=y2s` | Preserve the existing S20 family adapter. Renaming c2sPkg would not establish a working S20 Ultra platform. |
| Loader, USB log transport and independent boot | `xnuloader/loader.c` and the legacy Mu handoff | No transplant. The previous diagnostic loader fit the slot in a dry run, but its hardware handoff is untested. |
| Runtime libraries, tweaks and services under `components/`, `darwin/userland/` | `userland/` and `sysimage/` | No new iOS 27 libraries or system files installed. Protection-removal steps excluded. |
| iOS image, shared cache and Apple device tree | Existing private `sysimage/` inputs | External inputs. The downloaded iPhone 11 IPSW was verified previously. Verification does not constitute a built Samsung system image. |
| Optional shader cache | Existing graphics cache inputs | No Apple shaders copied or published. |
| Device firmware, calibration and identity | Private input paths and locks | No phone identities, radio secrets or vendor firmware committed. |
| Note20 board name and storage block ranges | `devices/exynos990/z3s/` and `common/devices/z3s.conf` | Preserve `z3s` / `SM-G988B` and measured S20 Ultra ranges. Reject Note20 values in effective configuration. |
| Installer and rollback | `tools/recovery/` and `tools/release/twrp_package.py` | The upstream guide supplies no TWRP installer. Keep the Jesvi installer and validate its S20 Ultra output. |

## Hardware observations and limits

The physical ranges below came from the user's existing Jesvi v2 USB log on 2026-12-27. The sectors are 4096 bytes. No GPT identifiers or raw logs are included.

| Partition | First sector | Last sector, inclusive | Bytes |
| --- | ---: | ---: | ---: |
| boot | 31120 | 46223 | 61865984 |
| recovery | 46224 | 63071 | 69009408 |
| super | 103424 | 2407423 | 9437184000 |
| userdata | 2850304 | 31232511 | 116253523968 |

The native driver matched userdata to LUN 0. The packager continues to address named partitions and validate sizes. It does not use this table to write raw offsets.

The measured physical sizes already matched `device.json`, so they were not changed. The Android logical-partition map in `android.json` remains inherited from S20+ evidence. The log showed an iOS file system in super, so it cannot prove the Android logical-partition layout. A successful host test or Restore ZIP audit cannot resolve that hardware evidence gap.

A display-density override is not established by the current observations. None was invented. The target's supported refresh-rate list remains 60,120, while the selected boot mode remains 60 Hz.

## Recovery controls

The installer retains its 10-second cancel window. A fresh Volume Up press starts it early. Volume Down or Power cancels. Cancellation already queued at the deadline takes priority, and losing the key input cancels. A package-specific approval already supplied by the existing computer helper follows the existing approval path.

Restore keeps its separate Volume Up confirmation and 45-second timeout. Its timeout cancels. The generated review package has writes disabled and only checks the device. It cannot restore Android or install iOS.

The stash offset, system-image limit and recovery slots retain their existing values. The physical geometry tests verify install and Restore configurations for both writes settings. No phone was flashed.

## Checks and commands

Windows on this PC has no Bash, Make or WSL installation. The existing packaging code imports `fcntl` and requires a Unix host. The targeted package tests could not run directly on Windows for that reason. Profile loading was checked with Python on Windows. The workflow runs the requested Make commands and recovery tests on Ubuntu.

The existing `make doctor` checks the iOS 16.5 image adapter. It requires macOS and private image/toolchain inputs. It cannot confirm iOS 27 readiness. Its output and nonzero exit code are recorded separately from passing host checks. Native Apple framework tests require macOS and are not part of this Linux run.

On a Linux host with Python 3.12+, Make, a C compiler and Git, use the following commands from the branch root. They build only a firmware-free Restore preflight package.

```sh
git switch codex/z3s-ios27-hardware-review
make doctor DEVICE=z3s
make check
bash ci/check-recovery.sh
./build.sh release --set TARGETS=z3s --set OUTPUTS=restore --set WRITES=false \
  --set VERSION=2.0.0-hardware-review --set OUT=dist/z3s-review
python3 tools/release/restore_audit.py dist/z3s-review
```

Run these as individual commands. The doctor is expected to return nonzero on Linux without private inputs. The Go toolchain is downloaded by checksum-pinned project tooling. An output directory already containing the same ZIP is refused to avoid overwriting it.

The same job can be run on GitHub without installing those tools on Windows.

```powershell
gh workflow run z3s-hardware-review.yml --repo gabiultra70-cmd/Jesvi-iOS-z3s --ref codex/z3s-ios27-hardware-review
gh run list --repo gabiultra70-cmd/Jesvi-iOS-z3s --branch codex/z3s-ios27-hardware-review
```

The workflow was added on this branch. Before GitHub exposes a newly added workflow through manual dispatch, pushing this branch starts it automatically. The existing CI's full iOS 16.5 kernel job is excluded for this review branch. Its usual behavior is retained for other branches. The review workflow does not assemble a kernel or any protected system image.

An iOS 27 ZIP build command is not provided. This branch has no qualified image adapter or system image for that purpose, and the excluded protection changes remain a blocker.

## Modified files

| File | Change |
| --- | --- |
| `devices/exynos990/z3s/hardware.json` | Records measured physical geometry and display/GPU observations, with explicit qualification limits. |
| `devices/exynos990/z3s/target.conf` | Explicit S20 Ultra cutout and S-Pen settings instead of inheriting them. |
| `common/devices/z3s.conf` | Corrects evidence and installer comments. Numeric settings are unchanged. |
| `tools/release/z3s_profile.py` | Checks the final inherited S20 Ultra identity, display, peripheral profile and partition sizes. |
| `tools/release/manage.py` | Applies those checks whenever the z3s profile is loaded. |
| `tools/release/tests/test_z3s_profile.py` | Tests generated install/Restore geometry and rejection of Note20 configuration contamination. |
| `tools/recovery/confirmation_test.go` | Locks the existing 10-second install cancel window in the regression suite. |
| `release.conf` | Corrects the two stale 45-second install-window comments. Defaults are unchanged. |
| `.github/workflows/z3s-hardware-review.yml` | Runs doctor, checks, recovery tests and S20 Ultra Restore preflight packaging. |
| `.github/workflows/ci.yml` | Routes this review branch away from the unrelated legacy image-kernel build. |
| `docs/porting/z3s-ios27-review.md` | Maps the guide, records limitations and provides reproducible host commands. |
| `docs/porting/z3s-config.diff` | Exact diff of the S20 Ultra configuration changes against the base. |

The generated workflow artifact contains the actual test logs, doctor exit status, publication audit, installer configuration, Restore ZIP and its checksum. Results must be read with the limitations above.
