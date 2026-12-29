"""Package the two applications, protecting the MBR, settings and bootloader."""

import os
import struct
import sys
from pathlib import Path

from intelhex import IntelHex


def validate(image, start, end):
    if image.minaddr() != start or image.maxaddr() >= end:
        raise ValueError(f"Image outside {start:#x}..{end - 1:#x}")
    sp, pc = struct.unpack("<II", image.tobinstr(start=start, size=8))
    if sp % 8 or not 0x20000008 <= sp <= 0x20040000:
        raise ValueError("Invalid initial stack")
    if not pc & 1 or not any(a <= pc - 1 < b for a, b in image.segments()):
        raise ValueError("Invalid reset vector")


def package(stage, matter):
    validate(stage, 0x1000, 0x8000)
    validate(matter, 0x8000, 0xE0000)
    image = IntelHex()
    for part in (stage, matter):
        part.start_addr = None
        image.merge(part, overlap="error")
    count = (image.maxaddr() - 0x1000) // 256 + 1
    blocks = []
    for index in range(count):
        address = 0x1000 + index * 256
        data = image.tobinstr(start=address, size=256)
        blocks.append(
            struct.pack(
                "<8I256s220xI",
                0x0A324655,
                0x9E5D5157,
                0x2000,
                address,
                256,
                index,
                count,
                0xADA52840,
                data,
                0x0AB16F30,
            )
        )
    return b"".join(blocks)


def build(directory, private):
    settings = set((directory / "zephyr/.config").read_text().splitlines())
    overrides = set(private.read_text().splitlines())
    if not overrides or not overrides <= settings:
        raise ValueError("Private commissioning configuration missing or stale")
    if not any(
        line.startswith("CONFIG_CHIP_DEVICE_SPAKE2_PASSCODE=")
        and line.split("=")[1] != "20202021"
        for line in overrides
    ):
        raise ValueError("Refusing default commissioning data")
    stage = IntelHex(str(directory / "stage.hex"))
    matter = IntelHex(str(directory / "zephyr/zephyr.hex"))
    data = package(stage, matter)
    os.umask(0o077)
    (directory / "probe.uf2").write_bytes(data)
    print(f"{len(data) // 512} UF2 blocks, end exclusive {0x1000 + len(data) // 2:#x}")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
