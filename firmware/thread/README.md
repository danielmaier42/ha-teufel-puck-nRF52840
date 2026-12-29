# Matter over Thread radio probe

This is a bench experiment for the Makerdiary nRF52840 MDK USB Dongle with UF2 bootloader 0.7.1. It replaces the serial bridge. It cannot control an amplifier and does not send any Teufel payload. The USB media player integration will not detect this firmware.

## Experiment

The dongle has one radio. This prototype deliberately interrupts Thread to give Gazell exclusive access, then starts Matter again. Reboots add latency and drop existing connections. A successful test demonstrates sequential access only.

- The first stage at 0x1000 checks the one-shot handoff in GPREGRET2. On normal startup it transfers control to Zephyr at 0x8000.
- The second stage runs a Matter Thread minimal end device with BLE commissioning and the Nordic sample light endpoint. After Thread attachment, change the light to off, then on. If already off, first turn it on. The off transition arms the test. The on transition schedules a warm reset after 800 ms.
- The first stage consumes the request, starts the HF crystal, enables Nordic Gazell in host mode with all receive pipes disabled, checks four timer ticks and waits for the disabled callback. The transmit queue stays empty. An unsynchronized Gazell device with an empty transmit queue has no heartbeat. Only the host timer can test these time slots without sending a packet. It saves the result and resets back into Matter.
- The LED shows blue on a normal boot, green after Gazell shutdown or red on failure. Verify that the device actually returns to Thread by controlling it again. A green LED alone does not establish network connectivity.

The optional USB diagnostic port uses DTR, 115200 baud and individual ASCII bytes. Send `?` for Matter, Thread, BLE and last Gazell result. Send `!` once for the same radio test without commissioning. Expect the USB device to disappear and reappear. Send `D` to request UF2 mode on compatible loaders. A power supply is sufficient for the network test.

## Local build

Use a private working directory outside the tracked source tree. Set `PROBE` to the absolute path of this directory in the checkout, `NRF5_SDK_ROOT` to the extracted nRF5 SDK 17.1.0 and `ZEPHYR_BASE` to the Zephyr directory in an initialized nRF Connect SDK v2.6.2 west workspace. Install the NCS Python dependencies and use Arm GNU 13.3.Rel1 with `ZEPHYR_TOOLCHAIN_VARIANT=gnuarmemb`, `GNUARMEMB_TOOLCHAIN_PATH` and the Arm tools on PATH. Use CMake 3.31, Ninja and GN revision `5d8727f3fbf420538ff753ebc3ce96da28e12c22` from the pinned Pigweed manifest. Recent GN versions can reject the dependency graph in this SDK.

Run from the NCS workspace root. Choose a new private output directory per device. Keep the existing pairing directory for a rebuild of the same device.

```sh
umask 077
python -m pip install intelhex bitarray python-stdnum ecdsa qrcode pillow
out="$PWD/private-probe"
mkdir "$out"
python "$PROBE/pairing.py" modules/lib/matter "$out/pairing"
west build -b nrf52840_mdk_usb_dongle -d "$out/build" "$PROBE" -- \
    -DEXTRA_CONF_FILE="$out/pairing/private.conf"
"$PROBE/stage.sh" "$out/build"
python "$PROBE/pack.py" "$out/build" "$out/pairing/private.conf"
```

The packer checks both vector tables and reserves the first 4 KiB, settings at 0xe0000 through 0xe7fff and the remainder of flash. Only copy the combined `probe.uf2` to UF2BOOT after verifying the board ID and keeping the [USB bridge](../README.md) image for recovery. Never flash the individual images. The build, QR code and configuration contain private pairing data. Never publish them. The firmware uses development attestation credentials and is unsuitable for production.

Use the Home Assistant companion app to add a new Matter device with the private `pair.png` and a Thread border router. The phone needs access to the intended Thread network. A development device may prompt an uncertified accessory warning. Remove the test device from its Matter fabric before restoring the USB bridge. Replacing the application does not guarantee erasure of persistent settings.
