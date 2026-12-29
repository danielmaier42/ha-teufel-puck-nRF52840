#!/bin/sh
set -eu
sdk=${NRF5_SDK_ROOT:?Set NRF5_SDK_ROOT to the SDK 17.1.0 directory}
mdk="$sdk/modules/nrfx/mdk"
gzll="$sdk/components/proprietary_rf/gzll"
cd "$(dirname "$0")"
arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16 \
    -Os -ffunction-sections -fdata-sections -fshort-enums -DNRF52840_XXAA \
    -DGAZELL_ALTERNATIVE_RESOURCES -DUSE_SD_HW_RESOURCES -DFLOAT_ABI_HARD \
    -D__HEAP_SIZE=0 -D__STACK_SIZE=8192 -I"$mdk" -I"$gzll" \
    -I"$sdk/components/toolchain/cmsis/include" \
    "$mdk/gcc_startup_nrf52840.S" "$mdk/system_nrf52840.c" stage.c \
    "$gzll/gcc/gzll_nrf52840_sd_resources_gcc.a" \
    -L"$mdk" -Tstage.ld -Wl,--gc-sections --specs=nano.specs --specs=nosys.specs \
    -o "$1/stage.elf"
arm-none-eabi-size "$1/stage.elf"
arm-none-eabi-objcopy -O ihex "$1/stage.elf" "$1/stage.hex"
