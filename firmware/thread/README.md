# Standalone Matter over Thread bridge

Use a Makerdiary nRF52840 MDK USB Dongle with UF2 bootloader 0.7.1. USB power is sufficient during operation. The Thread application replaces the wired USB bridge. It exposes a development Speaker endpoint on endpoint 1. The Home Assistant integration sends Level Control Step with size 1 and zero transition time for rotation. Firmware 0.3.0 reserves transition time 0x5450 for a center press (up) or hold (down). This private extension is available to paired controllers. The integration checks software version 300 before using it. The side input button is unsupported. Restoring a level or changing OnOff never triggers a radio command.

The dongle has one radio. It accepts a step while attached to Thread and waits 800 ms for the Matter reply to leave. A reset transfers control from Zephyr at 0x8000 to the Gazell stage at 0x1000. This stage consumes a one-shot request before sending a single action through the upstream bridge library, records the result and resets back to Matter. The bridge cannot report amplifier state. Expect reconnect delays and possible loss of the radio session. Standby wake and receiver behavior remain unverified.

## Diagnostics

Open the optional USB diagnostic port with DTR asserted at 115200 baud. Send `?` for Matter, Thread, BLE and the previous Gazell result. Send `!` once for a host timer test with receive pipes disabled and no amplifier payload. Wait for USB to reappear and query again. Read the LED before removing power. Blue indicates normal startup. Green indicates a successful local test or a confirmed radio exchange. Neither Matter acceptance nor a radio acknowledgement verifies amplifier state.

The standalone radio stage starts the high-frequency crystal before both the timer test and real commands. On builds with the radio startup check, yellow indicates a clock or radio initialization failure. Magenta indicates no link acknowledgement on the last transmission. Red covers an unconfirmed response despite a link acknowledgement, an interrupted request or a failed timer test. Use USB status for the exact result. Older builds use red for all failures. Never repeat an uncertain toggle automatically. Check Thread attachment separately. Send `D` and leave DTR asserted until disconnect to request UF2 mode on compatible loaders.

Send `S` to read volatile diagnostic counters since startup. Compare attempts, established sessions, failures and the last SDK error with the Matter server log. The remaining fields report parent RSSI in dBm (127 means unavailable), successful and failed Thread IPv6 sends and receives, transmitted MAC frames, retries, channel access failures and receive checksum errors. The counters include all Thread traffic. They do not prove delivery of a particular packet.

For a limited delivery test, send `M` once and check for `metrics=on`. The `S` report then includes the number of datagrams received by OpenThread at local UDP port 5540 with 26, 96, 98 and other payload lengths in bytes. These buckets correspond to observed sizes during an interrupted setup. Length alone does not identify a message. The observer returns control to the normal UDP handler and never reads message contents. Send `M` again to disable it. Monitoring is off after boot. Enabling it resets the four counters.

## Recover an interrupted handoff

If the phone has already provisioned Thread but Home Assistant did not add the speaker, first check the Matter device list to avoid duplicates. Check the bridge with `?`. The response includes the Thread attachment, commissioning window and fabric count. An existing fabric may belong to a different controller.

With trusted physical USB access, send the single byte `C` only when attached and the previous window has closed. This requests a standard three-minute Basic Commissioning window on the local IP network using the private setup code. It leaves existing fabrics and Thread settings intact. A busy response means another window is open. An unavailable response means attachment or opening failed. No window is opened by a status read.

When the response is `window=opened`, use the original setup code with a Matter controller on the same network. Only share the code with the intended controller. Verify the resulting device and player in Home Assistant. The console never prints the code. A previous temporary sharing code belongs to its own commissioning window.

## Local build

Use a private working directory outside the tracked source tree. Set `PROBE` to the absolute path of this directory in the checkout, `NRF5_SDK_ROOT` to the extracted nRF5 SDK 17.1.0 and `ZEPHYR_BASE` to the Zephyr directory in an initialized nRF Connect SDK v2.6.2 west workspace. Install the NCS Python dependencies and use Arm GNU 13.3.Rel1 with `ZEPHYR_TOOLCHAIN_VARIANT=gnuarmemb`, `GNUARMEMB_TOOLCHAIN_PATH` and the Arm tools on PATH. Use CMake 3.31, Ninja and GN revision `5d8727f3fbf420538ff753ebc3ce96da28e12c22` from the pinned Pigweed manifest. Recent GN versions can reject the dependency graph in this SDK.

First follow the [USB build instructions](../README.md) to prepare pinned dependencies and a recovery image. Set `TEUFEL_PUCK_ROOT` to the absolute path of the resulting `build/bridge.*/source` directory and `UF2_BOOTLOADER_ROOT` to its sibling `loader` directory. The script checks the upstream revision. Third-party source and private images are excluded from this repository.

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

The packer checks both vector tables and reserves the first 4 KiB, settings at 0xe0000 through 0xe7fff and the remainder of flash. Only copy the combined `probe.uf2` to UF2BOOT after verifying the board ID and keeping the [USB bridge](../README.md) image for recovery. Never flash the individual images. The build, QR code, configuration and `pairing.txt` contain private pairing data. Import the complete line from `pairing.txt` in the Teufel Puck setup or configuration dialog to display the QR code inside Home Assistant. Never publish them. The firmware uses development attestation credentials and is unsuitable for production.

Use the Home Assistant companion app to add a new Matter device with the private `pair.png` and a Thread border router. The phone needs access to the intended Thread network. A development device may prompt an uncertified accessory warning. Remove the device from its Matter fabric before restoring the USB bridge. Replacing the application does not guarantee erasure of persistent settings.
