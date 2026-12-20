# Galaxy S20 Ultra (SM-G988B, z3s)

Status: **development, first-boot profile, untested on a phone by this project.**

## What the build is

The S20 Ultra is built on the S20+ (y2s) image path. It boots the same Exynos 990 kernel, the
Mu-y2s UEFI loader and the shared stock boot device tree, with its own board config
(`common/devices/z3s.conf`), boot line (`devices/exynos990/z3s/z3s.cmdline`) and TWRP ZIP
(`Jesvi-iOS_<version>_<date>_fresh_z3s.zip`).

Why this is expected to boot:

| | S20 Ultra | Source |
|---|---|---|
| Boot DTB | byte-identical to S20/S20+ (`ffcad4d6…`) | N1709/z3sios, our backups |
| super / boot / recovery | 9437184000 / 61865984 / 69009408, same as S20+ | ExtremeROM `target/z3s`, installer checks on the phone |
| RAM / memory map | 12 GB, same as S20+ | Samsung specs |
| Panel | s6e3hab family, 1440x3200, like the S20+ | ExtremeROM, z3sios |
| Touch, Wi-Fi, gauge | sec_ts, BCM4375, MAX77705 | z3sios (display, touch, Wi-Fi, GPU worked there) |

## First-boot profile

On: display, touch, GPU/Metal, storage, battery/charging, USB, Wi-Fi, Bluetooth, audio path, CPU/thermal.
Off until confirmed on a z3s: **camera** (108 MP HM1 + periscope need their own profile), **flash**,
**sensor hub** (auto-brightness, rotation), **haptics**.

16 GB RAM models (512 GB storage) use a different memory map and are not covered yet.

## Graphics profile

- `fb_mode=1` uses 1080x2400 at the panel's fixed 120 Hz mode. FHD renders about 44% fewer
  pixels than 1440x3200, which reduces per-frame GPU work while keeping the higher refresh.
- Dynamic DVFS (`dvfs=2`) and the kernel's **balanced** performance profile (`perf_profile=1`, its
  default) are enabled. That profile keeps the 96 C big-core cutoff, caps the M5 cores at 1586 MHz
  and the GPU at 572 MHz, and leaves the existing thermal limits active. These settings were
  selected on the S20; z3s temperature, battery and frame pacing still need their own measurements.
- `metal=1 camtl=1` keeps CoreAnimation on the Mali-backed Metal path used by the shared
  graphics setup. `mediamtl=0` keeps the unqualified media capture path from receiving the
  Metal device; z3s camera support remains off until its profile is confirmed.
- The Mali queue wait uses the driver's 2000 microsecond default. The earlier 250 microsecond
  setting has no z3s frame-pacing measurements behind it.

These are source defaults, not measured smoothness, battery or temperature results. z3s remains
an unqualified first-boot target.

## Heat and battery

The normal build now skips the `rc.jobs` diagnostic workload, which included a multi-core CPU stress
run lasting up to 240 seconds. Without a package prefix, it uses an empty `rc.jobs.daily` job. With
Sileo staged, it runs only `rc.jobs.jb-boot` to prepare the prefix and register its apps; it does not
refresh package lists or run the stress tests during startup.

The thermal notification bridge now checks the kernel every 500 ms while nominal and every 250 ms when hot or when a sample is unavailable. Kernel thermal caps remain on the existing schedule.

No always-on crypto daemon or miner was found in the repository. The crypto code found is ordinary
kernel support. Heat and battery life still need measurement on a booted SM-G988B; this source
change removes the identified startup stress load but does not establish a hardware battery result.

## App Store

On the base S20, sign-in and browsing were demonstrated with an Apple-account relay that runs on a
separate Mac and is not part of this fresh z3s image. App installation and the account/profile tab
still need device authorization and FairPlay provisioning. This z3s build has not been tested with
App Store sign-in. The newer official HackiOS store work is documented for its Darwin 27/iOS 27
tree; it is not a compatible drop-in update for this iOS 16.5 build. See the [Darwin 16.5 status](https://github.com/oosexgang/hakios-xnu-kernel/blob/af2c28996adea7dabcc63fe323a8170e1e8b9dd3/userland/README.md)
and the [newer sapd/store integration notes](https://github.com/oosexgang/hakios-xnu-kernel/blob/af2c28996adea7dabcc63fe323a8170e1e8b9dd3/tools/sapd/README.md).

## Testing

1. TWRP, unlocked bootloader, Android backed up (fresh install erases userdata).
2. Flash the `z3s` ZIP. It refuses any phone that is not an SM-G988B, or whose boot, recovery or
   super partition differs.
3. Report: does the loader menu appear, does iOS reach the lock screen, what works. Logs: [one command](../release/install.md#sending-logs-freezes-crashes).
   The loader's *Log access (USB)* gives the boot log.
4. Back to Android: flash the `z3s` Restore ZIP, then Format Data and an Android ROM.

To turn a feature on, add its boot argument to `devices/exynos990/z3s/z3s.cmdline` and
`TARGET_BOOTARGS` in `target.conf` (they must match; `ci/check.sh` tests that), then open a PR.
