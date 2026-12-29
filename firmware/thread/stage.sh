#!/bin/sh
set -eu
sdk=${NRF5_SDK_ROOT:?Set NRF5_SDK_ROOT to the SDK 17.1.0 directory}
mdk="$sdk/modules/nrfx/mdk"
gzll="$sdk/components/proprietary_rf/gzll"
src=${TEUFEL_PUCK_ROOT:?Set TEUFEL_PUCK_ROOT to the pinned TeufelPuck checkout}
test "$(git -C "$src" rev-parse HEAD)" = 83e1917c2669793989a0fb9a542b245f66aad812
usb=${UF2_BOOTLOADER_ROOT:?Set UF2_BOOTLOADER_ROOT as for the USB bridge}/lib/tinyusb/src
bridge="$src/nrf_bridge"
cd "$(dirname "$0")"
arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16 \
    -Os -ffunction-sections -fdata-sections -fshort-enums -DNRF52840_XXAA \
    -DGAZELL_ALTERNATIVE_RESOURCES -DUSE_SD_HW_RESOURCES -DFLOAT_ABI_HARD \
    -D__HEAP_SIZE=0 -D__STACK_SIZE=8192 -I"$mdk" -I"$gzll" \
    -I"$sdk/components/toolchain/cmsis/include" \
    -DGZP_NV_STORAGE_DISABLE -DGAZELL_PRESENT -DNRF_LOG_ENABLED=0 -DNRF_CLI_ENABLED=0 \
    -I"$bridge/src" -I"$bridge/config" -I"$usb" -I"$usb/common" -I"$usb/device" \
    -I"$sdk/examples/peripheral/usbd_cdc_acm/pca10056/blank/config" \
    -I"$sdk/components" -I"$sdk/modules/nrfx" -I"$sdk/modules/nrfx/hal" \
    -I"$sdk/modules/nrfx/drivers/include" -I"$sdk/integration/nrfx" \
    -I"$sdk/components/libraries/util" -I"$sdk/components/libraries/delay" \
    -I"$sdk/components/libraries/atomic" -I"$sdk/components/libraries/log" \
    -I"$sdk/components/libraries/log/src" -I"$sdk/components/drivers_nrf/nrf_soc_nosd" \
    radio.c "$bridge/src/nrf_gzp_device_wrapper.c" "$gzll/nrf_gzp.c" \
    "$sdk/modules/nrfx/hal/nrf_ecb.c" \
    "$mdk/gcc_startup_nrf52840.S" "$mdk/system_nrf52840.c" stage.c \
    "$gzll/gcc/gzll_nrf52840_sd_resources_gcc.a" \
    -L"$mdk" -Tstage.ld -Wl,--gc-sections --specs=nano.specs --specs=nosys.specs \
    -o "$1/stage.elf"
arm-none-eabi-size "$1/stage.elf"
arm-none-eabi-objcopy -O ihex "$1/stage.elf" "$1/stage.hex"
