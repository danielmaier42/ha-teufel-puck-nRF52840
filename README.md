# Teufel Puck

Control a Teufel amplifier with a Makerdiary nRF52840 MDK USB Dongle and Home Assistant. This experimental custom integration creates one local media player per bridge. It does not need a cloud account, TV integration or home-specific automation.

## What works

| Capability | Evidence |
| --- | --- |
| USB detection, setup, reload and removal | Tested with a physical dongle and Home Assistant Core 2026.12.4 on macOS |
| Volume up and down | One encoder step per call, tested with simulated replies. The [upstream project](https://github.com/nalilord/TeufelPuck) reports Concept E 450 Digital results. Concept E Digital (CE 2013 SW) testing is pending. |
| Power, mute state, absolute volume and named inputs | Unavailable. USB readiness cannot tell whether the amplifier is on or which source is active. |

**Check the amplifier's dial mode before each adjustment.** A rotation may change another setting in a different mode. Keep the original Puck intact. Coexistence with the original Puck and standby wake are unverified. Do not automate volume changes during evaluation.

## Install

1. Prepare the [bridge firmware](firmware/README.md). Plug the flashed dongle into the host running Home Assistant. Pass the USB serial device through to the Home Assistant process or container with read/write access. Close other serial tools.
2. In HACS, open **Custom repositories** from the menu, add `https://github.com/danielmaier42/ha-teufel-puck-nRF52840` as **Integration**, and download **Teufel Puck**. This is a custom repository, not a default catalog listing.
3. Restart Home Assistant. Under **Settings → Devices & services → Add integration**, select **Teufel Puck**, choose the USB port and confirm experimental control.

For a manual Git install, run the following from the Home Assistant configuration directory on a host with Git. Start with an absent destination directory.

```sh
git clone https://github.com/danielmaier42/ha-teufel-puck-nRF52840.git
mkdir -p custom_components
cp -R ha-teufel-puck-nRF52840/custom_components/teufel_puck custom_components/
```

Then follow step 3. Upgrade with HACS or run `git -C ha-teufel-puck-nRF52840 pull --ff-only` and replace the installed component directory with the updated copy. Restart after upgrading. Remove the integration entry before uninstalling its files.

## Operation

Use the Home Assistant actions `media_player.volume_up` and `media_player.volume_down` with the player selected as the target. An unknown player state is expected. An unavailable player means USB communication failed. The integration checks the bridge every 30 seconds and follows the same USB serial number across port changes. Setup and polling send only `status`.

A missing radio confirmation is ambiguous. Check the amplifier before trying another step. The integration never automatically repeats a step. After a bridge restart the receiver may have to be awake for the first command. Check USB passthrough again if the dongle is still in bootloader mode or exposes a different USB identity.

## Development

Use Python 3.14 in a virtual environment. Install `homeassistant==2026.12.4 pyserial==3.5 pytest intelhex` and run `python -m pytest -q`. Tests use simulated hardware and a temporary Home Assistant configuration. No radio is required.

This independent project is unaffiliated with Teufel or Makerdiary.

## License

The original integration and build tooling are available under the [MIT License](LICENSE). The TinyUSB patch retains the [upstream MIT notices](firmware/TinyUSB-LICENSE). Third-party firmware and SDK sources remain subject to their own terms.

The [Teufel site icon](https://teufel.de/) and [Teufel wordmark](https://commons.wikimedia.org/wiki/File:Lautsprecher_Teufel_Logo.svg) identify compatible equipment. These trademarks are excluded from the project license.

## Standalone radio experiment

The [Matter over Thread prototype](firmware/thread/README.md) tests sequential access to the radio without a USB host. It is separate from the USB integration and cannot yet send amplifier commands.
