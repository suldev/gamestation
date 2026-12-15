from pathlib import Path

import pytest

from launcher import (
    LaunchTile,
    load_background,
    load_recently_played,
    load_recently_played_limit,
    load_layout,
    load_music,
    load_music_selection,
    load_sections,
    save_recently_played,
)


def test_loads_sorted_recursive_game_tiles_and_app_tiles(tmp_path: Path) -> None:
    base = tmp_path / "roms"
    (base / "ps1" / "nested").mkdir(parents=True)
    (base / "ps1" / "zeta.CUE").touch()
    (base / "ps1" / "nested" / "Alpha.m3u").touch()
    (base / "ps1" / "ignore.txt").touch()
    config = tmp_path / "config.yaml"
    config.write_text(
        f"""background: {tmp_path / 'wallpaper.png'}
local:
  base: {base}
  ps1:
    title: PlayStation
    exec: /usr/bin/player --fullscreen $game
    extensions: [m3u, .cue]
apps:
  menu:
    title: Menu
    exec: /usr/bin/menu
""",
        encoding="utf-8",
    )

    sections = load_sections(config)

    assert load_background(config) == tmp_path / "wallpaper.png"
    assert [section.title for section in sections] == ["PlayStation", "Applications"]
    assert [tile.title for tile in sections[0].tiles] == ["Alpha", "zeta"]
    assert sections[0].tiles[0].game == (base / "ps1" / "nested" / "Alpha.m3u").resolve()
    assert sections[0].tiles[0].command_parts() == (
        "/usr/bin/player",
        ["--fullscreen", str((base / "ps1" / "nested" / "Alpha.m3u").resolve())],
    )
    assert sections[1].tiles[0].command_parts() == ("/usr/bin/menu", [])


def test_loads_root_directory_and_list_sections(tmp_path: Path) -> None:
    roms = tmp_path / "roms"
    (roms / "unfiltered" / "nested").mkdir(parents=True)
    (roms / "filtered").mkdir()
    (roms / "unfiltered" / "nested" / "Game.zip").touch()
    (roms / "unfiltered" / "notes.txt").touch()
    (roms / "filtered" / "Disc.CUE").touch()
    (roms / "filtered" / "readme.txt").touch()
    background = tmp_path / "wallpaper.png"
    config = tmp_path / "config.yaml"
    config.write_text(
                f"general:\n  background: {background}\n"
                f"unfiltered:\n  title: All Files\n  type: directory\n  directory: {roms / 'unfiltered'}\n"
                "  exec: /usr/bin/player $file\n"
                f"filtered:\n  title: Cue Files\n  type: directory\n  directory: {roms / 'filtered'}\n"
                "  exec: /usr/bin/player $file\n  extensions: [cue]\n"
                "services:\n  title: Services\n  type: list\n  entries:\n"
                "    - title: Steam\n      exec: /usr/bin/steam -tenfoot\n",
        encoding="utf-8",
    )

    sections = load_sections(config)

    assert load_background(config) == background
    assert [section.title for section in sections] == ["All Files", "Cue Files", "Services"]
    assert [tile.title for tile in sections[0].tiles] == ["Game", "notes"]
    assert sections[0].tiles[0].command_parts() == (
        "/usr/bin/player",
        [str((roms / "unfiltered" / "nested" / "Game.zip").resolve())],
    )
    assert [tile.title for tile in sections[1].tiles] == ["Disc"]
    assert sections[2].tiles[0].command_parts() == ("/usr/bin/steam", ["-tenfoot"])


@pytest.mark.parametrize(
    ("section", "error"),
    [
        ("type: directory\n  directory: /roms\n  exec: /usr/bin/player $file", "console.title"),
        ("title: Console\n  directory: /roms\n  exec: /usr/bin/player $file", "console.type"),
    ],
)
def test_root_sections_require_title_and_type(
    tmp_path: Path, section: str, error: str
) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(f"console:\n  {section}\n", encoding="utf-8")

    with pytest.raises(ValueError, match=error):
        load_sections(config)


def test_missing_directory_adds_warning(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    missing_directory = tmp_path / "missing-roms"
    config.write_text(
        f"console:\n  title: Console\n  type: directory\n  directory: {missing_directory}\n"
        "  exec: /usr/bin/player $file\n",
        encoding="utf-8",
    )

    sections = load_sections(config)

    assert sections[0].tiles == []
    assert len(sections[0].warnings) == 1
    assert "Directory not found" in sections[0].warnings[0]


def test_directory_section_resolves_relative_paths(tmp_path: Path) -> None:
    games = tmp_path / "games" / "nested"
    games.mkdir(parents=True)
    (games / "Example.rom").touch()
    config = tmp_path / "config.yaml"
    config.write_text(
        "console:\n  title: Console\n  type: directory\n  directory: games\n"
        "  exec: /usr/bin/player $file\n",
        encoding="utf-8",
    )
    section = load_sections(config)[0]
    assert section.tiles[0].game == (games / "Example.rom").resolve()


def test_directory_section_requires_directory_key(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(
        "console:\n  title: Console\n  type: directory\n  exec: /usr/bin/player\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="console.directory"):
        load_sections(config)


def test_recently_played_setting_defaults_to_disabled(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("general:\n  background: /wallpaper.png\n", encoding="utf-8")
    assert load_recently_played_limit(config) == 0


@pytest.mark.parametrize(("value", "expected"), [(20, 20), (1, 1), (100, 100), (101, 100), (0, 0), (-5, 0)])
def test_recently_played_setting_is_clamped(tmp_path: Path, value: int, expected: int) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(f"general:\n  recently_played: {value}\n", encoding="utf-8")
    warnings = []
    assert load_recently_played_limit(config, warnings.append) == expected
    if value > 100:
        assert warnings == ["Recently Played limit exceeds 100; using 100 instead."]
    else:
        assert warnings == []


@pytest.mark.parametrize("value", ["invalid", "true", "1.5"])
def test_recently_played_setting_requires_an_integer(tmp_path: Path, value: str) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(f"general:\n  recently_played: {value}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="general.recently_played"):
        load_recently_played_limit(config)


def test_layout_defaults_to_horizontal_and_validates_values(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("general: {}\n", encoding="utf-8")
    assert load_layout(config) == "horizontal"

    config.write_text("general:\n  layout: vertical\n", encoding="utf-8")
    assert load_layout(config) == "vertical"

    config.write_text("general:\n  layout: diagonal\n", encoding="utf-8")
    with pytest.raises(ValueError, match="general.layout"):
        load_layout(config)


def test_recently_played_persist_with_twenty_tile_limit(tmp_path: Path) -> None:
    recently_played_path = tmp_path / "state.json"
    selected_tiles = [
        LaunchTile(f"Game {index}", "/usr/bin/player $file", tmp_path / f"{index}.rom")
        for index in range(25)
    ]

    save_recently_played(recently_played_path, selected_tiles)
    recently_played = load_recently_played(recently_played_path)

    assert len(recently_played) == 20
    assert recently_played[0] == selected_tiles[0]
    assert recently_played[-1] == selected_tiles[19]


@pytest.mark.parametrize("limit", [1, 5, 25, 100])
def test_recently_played_persist_with_configured_limit(tmp_path: Path, limit: int) -> None:
    state_path = tmp_path / "state.json"
    selected_tiles = [LaunchTile(f"Game {index}", f"game-{index}") for index in range(105)]
    save_recently_played(state_path, selected_tiles, limit)
    assert load_recently_played(state_path, limit) == selected_tiles[:limit]


def test_favorites_and_recent_history_share_state(tmp_path: Path) -> None:
    import json
    from launcher import load_favorites, save_favorites

    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps([{"title": "Old", "command": "old", "game": None}]))
    favorite = LaunchTile("Favorite", "favorite")
    recent = LaunchTile("Recent", "recent")
    save_favorites(state_path, [favorite])
    assert load_recently_played(state_path) == [LaunchTile("Old", "old")]
    save_recently_played(state_path, [recent])
    assert load_favorites(state_path) == [favorite]
    assert load_recently_played(state_path) == [recent]
    save_favorites(state_path, [])
    assert load_recently_played(state_path) == [recent]


def test_missing_state_does_not_migrate_legacy_history(tmp_path: Path) -> None:
    legacy_path = tmp_path / "favorites.json"
    state_path = tmp_path / "state.json"
    legacy_tile = LaunchTile("Old game", "game")
    save_recently_played(legacy_path, [legacy_tile])

    assert load_recently_played(state_path) == []
    assert not state_path.exists()
    assert load_recently_played(legacy_path) == [legacy_tile]
    assert legacy_path.exists()


def test_music_is_optional_and_randomly_selects_an_mp3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("general:\n  music: ''\n", encoding="utf-8")
    assert load_music(config) is None

    music_directory = tmp_path / "music"
    music_directory.mkdir()
    (music_directory / "readme.txt").touch()
    config.write_text(f"general:\n  music: {music_directory}\n", encoding="utf-8")
    assert load_music(config) is None

    first_track = music_directory / "a.mp3"
    selected_track = music_directory / "b.MP3"
    first_track.touch()
    selected_track.touch()
    monkeypatch.setattr("launcher.random.choice", lambda tracks: tracks[-1])

    assert load_music(config) == selected_track


def test_music_play_modes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    music_directory = tmp_path / "music"
    music_directory.mkdir()
    first_track = music_directory / "a.mp3"
    second_track = music_directory / "b.flac"
    first_track.touch()
    second_track.touch()

    config = tmp_path / "config.yaml"

    config.write_text(f"general:\n  music: {music_directory}\n  play: single\n", encoding="utf-8")
    monkeypatch.setattr("launcher.random.choice", lambda tracks: tracks[0])
    single = load_music_selection(config)
    assert single.tracks == (first_track.resolve(),)
    assert single.loop is True

    config.write_text(f"general:\n  music: {music_directory}\n  play: shuffle\n", encoding="utf-8")
    shuffled = load_music_selection(config)
    assert set(shuffled.tracks) == {first_track.resolve(), second_track.resolve()}
    assert shuffled.loop is False

    config.write_text(f"general:\n  music: {music_directory}\n  play: b.flac\n", encoding="utf-8")
    named = load_music_selection(config)
    assert named.tracks == (second_track.resolve(),)
    assert named.warning is None

    config.write_text(f"general:\n  music: {music_directory}\n  play: missing.mp3\n", encoding="utf-8")
    monkeypatch.setattr("launcher.random.choice", lambda tracks: tracks[0])
    fallback = load_music_selection(config)
    assert fallback.tracks == (first_track.resolve(),)
    assert fallback.loop is True
    assert fallback.warning is not None
    assert "missing.mp3" in fallback.warning