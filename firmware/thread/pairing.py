"""Generate private commissioning data using the pinned Matter SDK tools."""

import base64
import os
import secrets
import sys
from pathlib import Path

import qrcode


def create(sdk: Path, destination: Path) -> None:
    sys.path[:0] = [
        str(sdk / "scripts/tools/spake2p"),
        str(sdk / "src/setup_payload/python"),
    ]
    from generate_setup_payload import SetupPayload
    from spake2p import generate_verifier

    os.umask(0o077)
    destination.mkdir(mode=0o700)
    while True:
        pin = secrets.randbelow(99999998) + 1
        if pin % 11111111 and pin not in (12345678, 87654321, 20202021):
            break
    discriminator = secrets.randbelow(4096)
    salt = secrets.token_bytes(32)
    verifier = generate_verifier(pin, salt, 1000)
    payload = SetupPayload(discriminator, pin, rendezvous=2, vid=0xFFF1, pid=0x8005)
    serial = secrets.token_hex(8)
    code = payload.generate_qrcode()
    (destination / "pairing.txt").write_text(f"{serial}:{code}\n")
    qrcode.make(code).save(destination / "pair.png")
    (destination / "private.conf").write_text(
        f"CONFIG_CHIP_DEVICE_DISCRIMINATOR=0x{discriminator:x}\n"
        f"CONFIG_CHIP_DEVICE_SPAKE2_PASSCODE={pin}\n"
        f'CONFIG_CHIP_DEVICE_SPAKE2_SALT="{base64.b64encode(salt).decode()}"\n'
        f'CONFIG_CHIP_DEVICE_SPAKE2_TEST_VERIFIER="{base64.b64encode(verifier).decode()}"\n'
        f'CONFIG_CHIP_DEVICE_SERIAL_NUMBER="{serial}"\n'
    )


if __name__ == "__main__":
    create(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
