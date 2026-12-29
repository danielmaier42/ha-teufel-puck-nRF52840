"""Test the production radio dispatcher with a simulated bridge."""

import subprocess
from pathlib import Path


def test_radio_dispatch(tmp_path):
    fixtures = Path(__file__).parent / "radio"
    exe = tmp_path / "test_radio"
    subprocess.run(
        ["cc", "-I", fixtures, fixtures / "test.c", "-o", exe],
        check=True,
    )
    subprocess.run([exe], check=True)
