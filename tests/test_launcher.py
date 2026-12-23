from pathlib import Path

import pytest

from launcher import (
    LaunchTile,
    add_play_time,
    clear_recently_played,
    load_background,
    load_favorites,
    load_layout,
    load_music,
    load_music_selection,
    load_play_times,
    load_recently_played,
    load_sections,
    load_show_recently_played,
    record_recently_played,
    save_favorites,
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


def test_layout_defaults_to_horizontal_and_validates_values(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("general: {}\n", encoding="utf-8")
    assert load_layout(config) == "horizontal"

    config.write_text("general:\n  layout: vertical\n", encoding="utf-8")
    assert load_layout(config) == "vertical"

    config.write_text("general:\n  layout: diagonal\n", encoding="utf-8")
    with pytest.raises(ValueError, match="general.layout"):
        load_layout(config)


def test_show_recently_played_defaults_to_off_and_validates_values(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("general: {}\n", encoding="utf-8")
    assert load_show_recently_played(config) == "off"

    for value, expected in [("latest", "latest"), ("timed", "timed"), ("off", "off"), ("'off'", "off")]:
        config.write_text(f"general:\n  show_recently_played: {value}\n", encoding="utf-8")
        assert load_show_recently_played(config) == expected

    for value in ("true", "false", "sometimes"):
        config.write_text(f"general:\n  show_recently_played: {value}\n", encoding="utf-8")
        with pytest.raises(ValueError, match="general.show_recently_played"):
            load_show_recently_played(config)


def test_rows_may_override_show_recently_played(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    row = "  title: Row\n  type: list\n  entries: []\n"
    config.write_text(
        f"first:\n{row}  show_recently_played: timed\n"
        f"second:\n{row}  show_recently_played: off\n"
        f"third:\n{row}",
        encoding="utf-8",
    )
    assert [section.show_recently_played for section in load_sections(config)] == [
        "timed", "off", None,
    ]

    config.write_text(f"first:\n{row}  show_recently_played: true\n", encoding="utf-8")
    with pytest.raises(ValueError, match="first.show_recently_played"):
        load_sections(config)

    config.write_text(
        f"general:\n  show_recently_played: true\nfirst:\n{row}", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="general.show_recently_played"):
        load_sections(config)


def test_play_time_accumulates_per_game_until_reset(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    game = LaunchTile("Game", "play", tmp_path / "game.rom")
    service = LaunchTile("Service", "service")
    record_recently_played(state_path, "console", game)
    save_favorites(state_path, [game])
    add_play_time(state_path, game, 60)
    add_play_time(state_path, service, 5)
    updated_game = LaunchTile("Game", "play --fullscreen", game.game)
    add_play_time(state_path, updated_game, 30.5)

    assert load_play_times(state_path) == [(updated_game, 90.5), (service, 5)]
    assert load_recently_played(state_path) == {"console": [game]}

    clear_recently_played(state_path)
    assert load_play_times(state_path) == []
    assert load_recently_played(state_path) == {}
    assert load_favorites(state_path) == [game]


def test_recording_recently_played_keeps_other_state(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    favorite = LaunchTile("Favorite", "favorite")
    missing = LaunchTile("Missing", "play", tmp_path / "missing.rom")
    game = LaunchTile("Game", "play", tmp_path / "game.rom")
    save_favorites(state_path, [favorite])
    record_recently_played(state_path, "removed_column", missing)
    record_recently_played(state_path, "console", game)
    record_recently_played(state_path, "console", missing)
    updated_game = LaunchTile("Game", "play --fullscreen", game.game)
    record_recently_played(state_path, "console", updated_game)

    assert load_recently_played(state_path) == {
        "removed_column": [missing],
        "console": [updated_game, missing],
    }
    assert load_favorites(state_path) == [favorite]

    clear_recently_played(state_path)
    assert load_recently_played(state_path) == {}
    assert load_favorites(state_path) == [favorite]


def test_unexpected_recently_played_data_is_only_removed_by_reset(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    contents = '{"recently_played": []}'
    state_path.write_text(contents, encoding="utf-8")

    with pytest.raises(ValueError, match="recently_played"):
        record_recently_played(state_path, "console", LaunchTile("Game", "game"))
    assert state_path.read_text(encoding="utf-8") == contents

    clear_recently_played(state_path)
    assert load_recently_played(state_path) == {}


def test_favorites_persist_in_state_file(tmp_path: Path) -> None:
    state_path = tmp_path / "state.json"
    assert load_favorites(state_path) == []
    favorite = LaunchTile("Favorite", "favorite", tmp_path / "game.rom")
    save_favorites(state_path, [favorite])
    assert load_favorites(state_path) == [favorite]
    save_favorites(state_path, [])
    assert load_favorites(state_path) == []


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