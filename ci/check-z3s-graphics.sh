#!/bin/bash
# Compile the S20 Ultra graphics changes without using phone images or keys.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$PWD/.cache/mesa-macos-test
output=$work/out
mkdir -p "$output"
cc -std=c11 -O2 -UNDEBUG -Wall -Wextra -Werror -iquote userland/src -DRW_EAGL_WRAP_PERIOD=2 \
    tools/tests/eagl_surface.c -o "$output/eagl-surface"
"$output/eagl-surface"
cc -std=c11 -O1 -UNDEBUG -Wall -Wextra -Werror -iquote userland/src \
    tools/tests/biplanar.c -o "$output/biplanar"
"$output/biplanar"
python3 tools/power/test_efficiency.py
python3 tools/power/test_charger.py
python3 tools/tests/test_z3s_standby.py
# Xcode 16.4 includes the Metal toolchain on macOS 15 images.
if [ -d /Applications/Xcode_16.4.app/Contents/Developer ]; then
    export DEVELOPER_DIR=/Applications/Xcode_16.4.app/Contents/Developer
fi
xcodebuild -version
sdk=$(xcrun --sdk iphoneos --show-sdk-path)
echo "Compiling arm64 iOS 16.5 test clients with $(basename "$sdk")"
xcrun --sdk iphoneos clang -target arm64-apple-ios16.5 -isysroot "$sdk" -std=c11 -O1 -Wall -Wextra -Werror \
    -iquote userland/src -c tools/tests/biplanar.c -o "$output/biplanar-neon.o"
xcrun --sdk iphoneos clang -target arm64-apple-ios16.5 -isysroot "$sdk" -O2 -Wall -Wextra -Werror -fobjc-arc -fblocks \
    -c userland/src/cellular_settings.m -o "$output/z3s-settings.o"
for name in int_surfaces plane_formats plane_frag rgb420_2p; do
    xcrun --sdk iphoneos clang -arch arm64 -isysroot "$sdk" -miphoneos-version-min=16.5 -fobjc-arc \
        -c "tools/metal-tests/$name.m" -o "$output/$name.o"
    if [ -f "tools/metal-tests/$name.metal" ]; then
        xcrun --sdk iphoneos metal -std=ios-metal3.0 -c "tools/metal-tests/$name.metal" -o "$output/$name.air"
        xcrun --sdk iphoneos metallib "$output/$name.air" -o "$output/$name.metallib"
    fi
done
# Compile the IOKit consumers against real Mac headers. The public iOS
# SDK does not expose the driver's full private IOKit interface.
mac=$(xcrun --sdk macosx --show-sdk-path)
flags=(-arch arm64 -isysroot "$mac" -O1 -DRW_METAL_PERF=0 -DRW_EAGL_WRAP_PERIOD=2)
for name in redwoodmetal.m redwooddrawable.m gl_osmesa.c mali_test.c; do
    xcrun --sdk macosx clang "${flags[@]}" -c "userland/src/$name" -o "$output/$name.o"
done
bash tools/mk-mesa.sh --macos-test || {
    for log in "$work"/meson-setup.log "$work"/ninja.log; do
        if [ -f "$log" ]; then tail -100 "$log"; fi
    done
    exit 1
}
python3 userland/mkeagl.py userland/src/eagl_slots.txt "$output/gl.xml" \
    "$output/exported-gl.txt" userland/src/eagl.c > "$output/eagl_gen.h"
xcrun --sdk macosx clang "${flags[@]}" -I"$output" -c userland/src/eagl.c -o "$output/eagl.o"
file "$output"/*.o
echo "PASS arm64 host graphics build and iOS Metal test compilation"
