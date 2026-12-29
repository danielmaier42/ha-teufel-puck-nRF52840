#!/bin/sh
# Build locally from pinned upstream sources. Never write to a USB volume.
set -eu
: "${NRF5_SDK_ROOT:?Set NRF5_SDK_ROOT to the extracted Nordic nRF5 SDK 17.1.0 directory}"
test -f "$NRF5_SDK_ROOT/components/proprietary_rf/gzll/gcc/gzll_nrf52840_sd_resources_gcc.a"
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$here/../build"
work=$(mktemp -d "$here/../build/bridge.XXXXXX")
cd "$work"
checkout() {
    git init -q "$1"
    git -C "$1" fetch -q --depth=1 "https://github.com/$2.git" "$3"
    git -C "$1" checkout -q --detach FETCH_HEAD
    test "$(git -C "$1" rev-parse HEAD)" = "$3"
}
checkout source nalilord/TeufelPuck 83e1917c2669793989a0fb9a542b245f66aad812
checkout loader makerdiary/uf2-bootloader 4d08cbb6150a833f146531fa787c3c28fa3ffabb
checkout loader/lib/tinyusb hathach/tinyusb 23df777b301af128d3543e286cd865212214b44d
checkout uf2 microsoft/uf2 70fdee51cf15a487526e88ada2d52346596f80af
git -C loader/lib/tinyusb apply "$here/sdk-clock.patch"
export UF2_BOOTLOADER_ROOT="$work/loader"
cmake -S source/nrf_bridge -B out -G Ninja -DBRIDGE_MDK_LEDS=ON
cmake --build out
python3 uf2/utils/uf2conv.py out/teufel_bridge.hex -f 0xada52840 -c -o bridge.uf2
echo "$work/bridge.uf2"
