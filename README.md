# Teufel Puck

Control a Teufel amplifier with a Makerdiary nRF52840 MDK USB Dongle and Home Assistant. This experimental custom integration creates one local media player per bridge. It does not need a cloud account, TV integration or home-specific automation.

**Standalone operation** uses Matter over Thread. The dongle only needs USB power near the amplifier. A Thread border router, Home Assistant Matter integration and a phone for initial commissioning are required. No serial forwarding service is needed.

## What works

| Capability | Evidence |
| --- | --- |
| Thread | Firmware boot and local Gazell timer handoff on hardware. Player setup, identity checks and single-step commands tested with a simulated Matter client. Commissioning and a live firmware version read succeeded. Physical amplifier tests are pending. |
| USB detection, setup, reload and removal | Tested with a physical dongle and Home Assistant Core 2026.12.4 on macOS |
| Volume up and down | One encoder step per call, tested with simulated replies. The [upstream project](https://github.com/nalilord/TeufelPuck) reports Concept E 450 Digital results. Concept E Digital (CE 2013 SW) testing is pending. |
| Wake and standby | Experimental center press and hold on Thread firmware 0.3.0. Receiver behavior is unverified. |
| Named inputs | Requires an external next-input button. The stick has no verified side-button command. |
| Mute state and absolute volume | Unavailable. |

**Check the amplifier's dial mode before each adjustment.** A rotation may change another setting in a different mode. Keep the original Puck intact. Coexistence with the original Puck and standby wake are unverified. Do not automate volume changes during evaluation.

## Install

1. For standalone use, prepare the [Thread firmware](firmware/thread/README.md). Pair it through Matter in the Home Assistant companion app using your private QR code. For wired use only, install the [USB firmware](firmware/README.md) instead and give Home Assistant read/write access to the serial device.
2. In HACS, open **Custom repositories** from the menu, add `https://github.com/danielmaier42/ha-teufel-puck-nRF52840` as **Integration**, and download **Teufel Puck**. This is a custom repository, not a default catalog listing.
3. Restart Home Assistant. Under **Settings → Devices & services → Add integration**, select **Teufel Puck**, choose the Matter serial number or USB port and confirm experimental control. To prepare the player before commissioning, choose manual Matter setup and paste the private value from `pairing.txt` to display the QR code. You can also enter just the serial number and import the pairing value later. The player becomes available after pairing.

For a manual Git install, run the following from the Home Assistant configuration directory on a host with Git. Start with an absent destination directory.

```sh
git clone https://github.com/danielmaier42/ha-teufel-puck-nRF52840.git
mkdir -p custom_components
cp -R ha-teufel-puck-nRF52840/custom_components/teufel_puck custom_components/
```

Then follow step 3. Upgrade with HACS or run `git -C ha-teufel-puck-nRF52840 pull --ff-only` and replace the installed component directory with the updated copy. Restart after upgrading. Remove the integration entry before uninstalling its files.

## Matter QR code

Open **Settings → Devices & services → Teufel Puck → Configure** on the Thread entry. Import the private `pairing.txt` value once if needed. Scan the displayed QR code from the Home Assistant companion app on a second device using **Add Matter device**. A serial number alone cannot recover the code. Earlier builds provide `pair.png` directly.

The pairing value is stored in the Home Assistant configuration entry and can be included in backups. Protect both. Select the removal checkbox and submit to forget the saved code without removing the player or changing the firmware. Keep the original private build for recovery.

## Recover a stalled setup

Check **Configure** on the existing player first. Refreshing the connection status reads the Matter cache without sending a command or starting a pairing attempt. Keep a connected player, even if the phone previously reported an error. For an offline player, check power, the Thread border router and the Matter integration. Duplicate serial numbers block control.

If the phone provisioned Thread but setup did not finish, compare the device list with the [local recovery instructions](firmware/thread/README.md#recover-an-interrupted-handoff). A server can keep trying after the phone dialog has closed. Avoid concurrent attempts. Open a basic network window only for the intended bridge. Keep the original private pairing data for rebuilds. The integration uses the product name and serial number independently of the editable node label.

## Operation

Use the Home Assistant actions `media_player.volume_up` and `media_player.volume_down` with the player selected as the target. An unknown player state is expected. An unavailable player means the bridge is missing or offline. The integration checks every 30 seconds. On USB it follows the serial number across port changes and polls with `status`. On Thread it checks the Matter cache and verifies the serial number on the device before sending a step. Each step temporarily disconnects the dongle from Thread. Wait at least eight seconds and allow it to rejoin. A successful Matter response means the bridge accepted the request. It cannot confirm what the receiver did.

A missing radio confirmation is ambiguous. Check the amplifier before trying another step. The integration never automatically repeats a step. After a bridge restart the receiver may have to be awake for the first command. Check USB passthrough again if the dongle is still in bootloader mode or exposes a different USB identity.

## Receiver calibration on Thread

Open **Configure**, select **Configure receiver state and controls**, then enter the actual power and input. Saving sends no command. Wait up to 30 seconds for the player to refresh.

* Power control is optional. A short press may mute an awake receiver. A hold requests standby. Confirm the result before another action. A Matter acknowledgement only confirms the request reached the stick.
* For automatic standby tracking, select any binary sensor that is on while the amplifier is awake. Keep any power thresholds or delays in your own Home Assistant configuration. Missing sensor data blocks power actions. Without a sensor, the player remembers standby and expires its awake estimate after ten minutes. This precaution does not measure silence. Reconfirm power in Configure after expiry, an uncertain result or manual changes.
* For input selection, configure a button that advances the receiver by exactly one input. Enter all six names in the actual forward order. The initial list is provisional. The player remembers the last assumed input across restarts and sends only the forward distance, wrapping as needed. Check the actual input after a failed step, then recalibrate. With no button the player stores the input for reference only.

## Development

Use Python 3.14 in a virtual environment. Install `homeassistant==2026.12.4 pyserial==3.5 pytest intelhex matter-python-client==1.6.1` and run `python -m pytest -q`. Tests use simulated hardware and a temporary Home Assistant configuration. No radio is required.

This independent project is unaffiliated with Teufel or Makerdiary.

## License

The original integration and build tooling are available under the [MIT License](LICENSE). The TinyUSB patch retains the [upstream MIT notices](firmware/TinyUSB-LICENSE). Third-party firmware and SDK sources remain subject to their own terms.

The [Teufel site icon](https://teufel.de/) and [Teufel wordmark](https://commons.wikimedia.org/wiki/File:Lautsprecher_Teufel_Logo.svg) identify compatible equipment. These trademarks are excluded from the project license.
