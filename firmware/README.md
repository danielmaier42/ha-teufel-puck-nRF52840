# Makerdiary USB bridge firmware

The stock Bluetooth connectivity firmware cannot speak the bridge protocol. This directory contains a build recipe and a TinyUSB compatibility patch. It does not redistribute the upstream firmware or SDK. [TeufelPuck has no project license](https://github.com/nalilord/TeufelPuck#scope-and-provenance). Review upstream terms before redistributing any image. The patch adapts four clock calls in the Nordic USB driver to the single-argument HAL in nRF5 SDK 17.1.0. See [TinyUSB license](TinyUSB-LICENSE).

## Build

Tested on macOS arm64 with Git, CMake, Ninja, Python 3, Arm GNU Toolchain 13.3.Rel1 (`arm-none-eabi-gcc` on PATH) and [Nordic nRF5 SDK 17.1.0](https://developer.nordicsemi.com/nRF5_SDK/nRF5_SDK_v17.x.x/nRF5_SDK_17.1.0_ddde560.zip). Extract the SDK first. From the repository root run

```sh
export NRF5_SDK_ROOT="/absolute/path/to/nRF5_SDK_17.1.0_ddde560"
./firmware/build.sh
```

The script fetches pinned source revisions into a new local build directory, applies the patch, builds the bridge and prints the UF2 path. It does not flash anything. The tested build produced 138 blocks at addresses 0x1000 through 0x99ff with UF2 family 0xada52840. The first 4 KiB and bootloader are outside this image. Reference SHA-256 for the tested toolchain is `85a9c7d9063bbb6c59e2a31ef164cd2e0636a2b170adeed9e8962cff870d4441`.

## Install and recover

1. Use only a [Makerdiary nRF52840 MDK USB Dongle](https://wiki.makerdiary.com/nrf52840-mdk-usb-dongle/getting-started/). Hold the button while connecting, then release it. Check UF2BOOT/INFO_UF2.TXT for board ID `nRF52840-MDK-USB-DONGLE`. Tested bootloader version is 0.7.1.
2. Back up CURRENT.UF2 to private storage, compare it byte for byte with the original and retain the board information. This is the application area, not a full chip backup. Do not proceed without a recovery plan.
3. Copy the generated bridge.uf2 to UF2BOOT once. After automatic reboot look for **Teufel PUK USB Bridge** with USB ID `CAFE:4011`. Reconfigure USB passthrough if necessary.
4. To check the connection, open the correct serial port at 115200 8N1 with DTR asserted and send `status` followed by a newline. Expect `usb=ready radio=idle` before the first radio command. Close the port before Home Assistant connects.

For recovery, enter UF2BOOT again using the button. Use a matching original image for this board. Restoring CURRENT.UF2 has not been tested. Keep backups private and do not install images intended for other boards.
