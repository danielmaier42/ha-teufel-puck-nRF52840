"""Test the Matter/Gazell memory boundary without any real commissioning data."""

import struct

import pytest
from intelhex import IntelHex

from firmware.thread.pack import package


def image(start):
    hex_file = IntelHex()
    hex_file.puts(start, struct.pack("<II", 0x20040000, start + 9) + b"\x00\xbf")
    return hex_file


def test_output():
    stage = image(0x1000)
    matter = image(0x8000)
    result = package(stage, matter)
    assert len(result) == 113 * 512
    for index in range(113):
        start = index * 512
        block = result[start : start + 512]
        assert struct.unpack_from("<8I", block) == (
            0x0A324655,
            0x9E5D5157,
            0x2000,
            0x1000 + index * 256,
            256,
            index,
            113,
            0xADA52840,
        )
        assert struct.unpack_from("<I", block, 508)[0] == 0x0AB16F30
    assert result[32:42] == stage.tobinstr()
    assert result[-480:-470] == matter.tobinstr()


@pytest.mark.parametrize("address", [0, 0x7FFF, 0xE0000, 0xEA000, 0x10001000])
def test_matter_boundaries(address):
    matter = image(0x8000)
    matter[address] = 0
    with pytest.raises(ValueError):
        package(image(0x1000), matter)


def test_overlapping_stages():
    stage = image(0x1000)
    stage[0x8000] = 1
    with pytest.raises(ValueError):
        package(stage, image(0x8000))


@pytest.mark.parametrize(
    "word, value", [(0, 0), (0, 0x20040008), (4, 0x8008), (4, 0xF0001)]
)
def test_bad_vectors(word, value):
    matter = image(0x8000)
    matter.puts(0x8000 + word, struct.pack("<I", value))
    with pytest.raises(ValueError):
        package(image(0x1000), matter)
