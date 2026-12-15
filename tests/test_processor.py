from pathlib import Path

import pytest

from launcher import LaunchTile, load_sections
from processor import generate_title


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("3 Ninjas Kick Back (USA).zip", "3 Ninjas Kick Back"),
        ("Alien Soldier (USA) (Virtual Console).zip", "Alien Soldier"),
        ("Cosmic Spacehead (USA, Europe) (En,Fr,De,Es).zip", "Cosmic Spacehead"),
        ("Baby Boom (USA) (Proto) (1994-06-03).zip", "Baby Boom"),
        ("CDX Pro (World) (v1.70) (Program) (Unl) [b].zip", "CDX Pro"),
        ("  Plain Game.zip", "Plain Game"),
    ],
)
def test_generate_title_strips_rom_metadata(filename: str, expected: str) -> None:
    assert generate_title(filename) == expected


def test_emulator_title_processing_preserves_game_path_and_command(tmp_path: Path) -> None:
    rom_directory = tmp_path / "roms"
    rom_directory.mkdir()
    rom_file = rom_directory / "Alien Soldier (USA) (Virtual Console).zip"
    rom_file.touch()
    config = tmp_path / "config.yaml"
    config.write_text(
        f"console:\n  title: Genesis\n  type: directory\n  directory: {rom_directory}\n"
        "  exec: /usr/bin/player --fullscreen $file\n",
        encoding="utf-8",
    )

    tile = load_sections(config)[0].tiles[0]

    assert tile == LaunchTile("Alien Soldier", "/usr/bin/player --fullscreen $file", rom_file.resolve())
    assert tile.command_parts() == (
        "/usr/bin/player",
        ["--fullscreen", str(rom_file.resolve())],
    )
    assert rom_file.name == "Alien Soldier (USA) (Virtual Console).zip"