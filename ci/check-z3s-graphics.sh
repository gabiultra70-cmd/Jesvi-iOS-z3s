#!/bin/bash
# Compile the S20 Ultra graphics changes without using phone images or keys.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$PWD/.cache/mesa-macos-test
output=$work/out
clients=$PWD/out/z3s/components
mkdir -p "$output" "$clients"
cc -std=c11 -O2 -UNDEBUG -Wall -Wextra -Werror -iquote userland/src -DRW_EAGL_WRAP_PERIOD=2 \
    tools/tests/eagl_surface.c -o "$output/eagl-surface"
"$output/eagl-surface"
cc -std=c11 -O1 -UNDEBUG -Wall -Wextra -Werror -iquote userland/src \
    tools/tests/biplanar.c -o "$output/biplanar"
"$output/biplanar"
python3 tools/power/test_efficiency.py
python3 tools/tests/test_z3s_standby.py
# Xcode 16.4 includes the Metal toolchain on macOS 15 images.
if [ -d /Applications/Xcode_16.4.app/Contents/Developer ]; then
    export DEVELOPER_DIR=/Applications/Xcode_16.4.app/Contents/Developer
fi
xcodebuild -version
sdk=$(xcrun --sdk iphoneos --show-sdk-path)
echo "Compiling arm64 iOS 16.5 test clients with $(basename "$sdk")"
python3 tools/power/test_charger.py --ios-test "$clients/charger-bus-test"
xcrun --sdk iphoneos clang -target arm64-apple-ios16.5 -isysroot "$sdk" -std=c11 -O1 -Wall -Wextra -Werror \
    -iquote userland/src tools/tests/biplanar.c -o "$clients/biplanar-neon-test"
xcrun --sdk iphoneos clang -target arm64-apple-ios16.5 -isysroot "$sdk" -O2 -Wall -Wextra -Werror -fobjc-arc -fblocks \
    -c userland/src/cellular_settings.m -o "$output/z3s-settings.o"
for name in int_surfaces plane_formats plane_frag rgb420_2p; do
    xcrun --sdk iphoneos clang -target arm64-apple-ios16.5 -isysroot "$sdk" -fobjc-arc \
        "tools/metal-tests/$name.m" -framework Foundation -framework Metal -framework IOSurface \
        -framework CoreVideo -framework CoreFoundation -o "$clients/$name"
    if [ -f "tools/metal-tests/$name.metal" ]; then
        case "$name" in
            int_surfaces) library=intrw ;;
            plane_formats) library=planes ;;
            rgb420_2p) library=yuv ;;
            *) library=$name ;;
        esac
        xcrun --sdk iphoneos metal -target air64-apple-ios16.5 -std=metal3.0 \
            -c "tools/metal-tests/$name.metal" -o "$output/$name.air"
        xcrun --sdk iphoneos metallib "$output/$name.air" -o "$clients/$library.metallib"
    fi
done
(
    cd "$clients"
    programs=(charger-bus-test biplanar-neon-test int_surfaces plane_formats plane_frag rgb420_2p)
    libraries=(intrw.metallib planes.metallib plane_frag.metallib yuv.metallib)
    for program in "${programs[@]}"; do
        xcrun lipo "$program" -verify_arch arm64
        info=$(xcrun vtool -show-build "$program")
        printf '%s\n' "$info"
        grep -Eq 'platform +IOS *$' <<<"$info"
        grep -Eq 'minos +16\.5(\.0)? *$' <<<"$info"
    done
    for lib in "${libraries[@]}"; do test -s "$lib"; done
    file "${programs[@]}" "${libraries[@]}"
    shasum -a 256 "${programs[@]}" "${libraries[@]}" > SHA256SUMS.txt
    printf '%s\n' 'ARM64 iOS 16.5 component tests. No firmware or installer. Do not flash.' \
        'The charger bus test simulates I/O in memory. It never writes to a charger.' \
        "Source commit $(git rev-parse HEAD)" > README.txt
)
echo "PASS arm64 iOS 16.5 Settings, NEON and Metal test clients"
# Compile the IOKit consumers against real Mac headers. The public iOS
# SDK does not expose the driver's full private IOKit interface.
mac=$(xcrun --sdk macosx --show-sdk-path)
flags=(-arch arm64 -isysroot "$mac" -O1 -DRW_METAL_PERF=0 -DRW_EAGL_WRAP_PERIOD=2)
for name in redwoodmetal.m redwooddrawable.m gl_osmesa.c mali_test.c; do
    echo "Compiling $name for macOS arm64"
    xcrun --sdk macosx clang "${flags[@]}" -c "userland/src/$name" -o "$output/$name.o"
done
echo "Checking Mesa, Panfrost and the AIR compiler"
if [ "${Z3S_MESA_READY:-}" = true ]; then
    python3 ci/z3s-mesa-cache.py check "$Z3S_MESA_KEY"
elif ! bash tools/mk-mesa.sh --macos-test; then
    for log in "$work"/meson-setup.log "$work"/build-*/meson-logs/meson-log.txt "$work"/ninja.log; do
        if [ -f "$log" ]; then tail -100 "$log"; fi
    done
    exit 1
fi
drivers="$work/build-softpipe-panfrost/src/gallium"
for binary in "$drivers/targets/osmesa/libOSMesa.8.dylib" "$drivers/drivers/panfrost/"{air_run,libredwoodair.dylib}; do
    xcrun lipo "$binary" -verify_arch arm64
done
python3 userland/mkeagl.py userland/src/eagl_slots.txt "$output/gl.xml" \
    "$output/exported-gl.txt" userland/src/eagl.c > "$output/eagl_gen.h"
xcrun --sdk macosx clang "${flags[@]}" -I"$output" -c userland/src/eagl.c -o "$output/eagl.o"
file "$output"/*.o
if [ -n "${Z3S_MESA_KEY:-}" ] && [ "${Z3S_MESA_READY:-}" != true ]; then
    python3 ci/z3s-mesa-cache.py store "$Z3S_MESA_KEY"
fi
echo "PASS arm64 host graphics build and iOS Metal test compilation"
