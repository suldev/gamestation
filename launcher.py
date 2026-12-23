from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import random
import re
import shlex
import shutil
import subprocess
from typing import Any

import yaml

from processor import generate_title

VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".webm"}
MUSIC_SUFFIXES = {".mp3", ".ogg", ".wav", ".flac", ".m4a", ".aac", ".opus"}


@dataclass(frozen=True)
class LaunchTile:
    title: str
    command: str
    game: Path | None = None

    def command_parts(self) -> tuple[str, list[str]]:
        parts = shlex.split(self.command)
        if not parts:
            raise ValueError(f"No executable configured for {self.title}")

        game_path = str(self.game) if self.game is not None else None
        arguments = [
            part.replace("$game", game_path).replace("$file", game_path)
            if game_path is not None
            else part
            for part in parts[1:]
        ]
        if game_path is not None and not any(
            placeholder in part
            for part in parts[1:]
            for placeholder in ("$game", "$file")
        ):
            arguments.append(game_path)
        return parts[0], arguments

@dataclass(frozen=True)
class TileSection:
    title: str
    tiles: list[LaunchTile]
    warnings: tuple[str, ...] = ()
    key: str = ""
    show_recently_played: str | None = None


def _parse_recently_played_mode(value: Any, node_name: str) -> str:
    if value not in ("latest", "timed", "off"):
        raise ValueError(
            f"'{node_name}.show_recently_played' must be 'latest', 'timed', or 'off'"
        )
    return value


def load_show_recently_played(config_path: str | Path) -> str:
    general = _load_config(config_path).get("general", {})
    if not isinstance(general, dict):
        raise ValueError("'general' must be a mapping")
    return _parse_recently_played_mode(general.get("show_recently_played", "off"), "general")


def _section_recently_played_mode(settings: dict[str, Any], node_name: str) -> str | None:
    """The node's own mode, or None to use the general setting."""
    if "show_recently_played" not in settings:
        return None
    return _parse_recently_played_mode(settings["show_recently_played"], node_name)


def load_layout(config_path: str | Path) -> str:
    general = _load_config(config_path).get("general", {})
    if not isinstance(general, dict):
        raise ValueError("'general' must be a mapping")
    layout = general.get("layout", "horizontal")
    if not isinstance(layout, str) or layout not in {"horizontal", "vertical"}:
        raise ValueError("'general.layout' must be 'horizontal' or 'vertical'")
    return layout


def load_music_selection(config_path: str | Path) -> MusicSelection:
    general = _load_config(config_path).get("general", {})
    if not isinstance(general, dict):
        raise ValueError("'general' must be a mapping")
    music_value = general.get("music", "")
    if music_value is None or music_value == "":
        return MusicSelection(())
    if not isinstance(music_value, str) or not Path(music_value).is_absolute():
        raise ValueError("'general.music' must be empty or an absolute directory path")

    music_directory = Path(music_value)
    if not music_directory.is_dir():
        return MusicSelection(())

    tracks = sorted(
        (
            file_path for file_path in music_directory.iterdir()
            if file_path.is_file() and file_path.suffix.lower() in MUSIC_SUFFIXES
        ),
        key=lambda file_path: file_path.name.casefold(),
    )

    play_value = general.get("play", "single")
    if not isinstance(play_value, str):
        raise ValueError("'general.play' must be single, shuffle, or a music file name")

    play_value = play_value.strip()
    play_mode = play_value.casefold()
    if play_mode == "shuffle":
        shuffled = list(tracks)
        random.shuffle(shuffled)
        return MusicSelection(tuple(shuffled), loop=False)
    if play_mode == "single":
        return MusicSelection((random.choice(tracks),), loop=True) if tracks else MusicSelection(())

    requested = music_directory / play_value
    if requested.is_file() and requested.suffix.lower() in MUSIC_SUFFIXES:
        return MusicSelection((requested.resolve(),), loop=True)

    fallback = random.choice(tracks) if tracks else None
    warning = f"Specified music file '{play_value}' could not be found or opened"
    return MusicSelection((fallback,), loop=True, warning=warning) if fallback else MusicSelection((), loop=True, warning=warning)


def load_music(config_path: str | Path) -> Path | None:
    selection = load_music_selection(config_path)
    return selection.tracks[0] if selection.tracks else None


def _load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid state file: {error}") from error
    if not isinstance(data, dict):
        raise ValueError("State file must contain a JSON object")
    return data


def _parse_state_tiles(data: Any, key: str) -> list[LaunchTile]:
    if not isinstance(data, list):
        raise ValueError(f"State {key} must contain a JSON list")

    tiles: list[LaunchTile] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"State entry {index + 1} must be a JSON object")
        title = item.get("title")
        command = item.get("command")
        game_value = item.get("game")
        if not isinstance(title, str) or not isinstance(command, str):
            raise ValueError(f"State entry {index + 1} requires title and command strings")
        if game_value is not None and not isinstance(game_value, str):
            raise ValueError(f"State entry {index + 1} game must be a string or null")
        tiles.append(
            LaunchTile(title, command, Path(game_value) if game_value is not None else None)
        )
    return tiles


def load_favorites(state_path: str | Path) -> list[LaunchTile]:
    return _parse_state_tiles(_load_state(Path(state_path)).get("favorites", []), "favorites")


def _state_entry(tile: LaunchTile) -> dict[str, str | None]:
    return {
        "title": tile.title,
        "command": tile.command,
        "game": str(tile.game) if tile.game is not None else None,
    }


def _write_state(path: Path, state: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def save_favorites(state_path: str | Path, tiles: list[LaunchTile]) -> None:
    path = Path(state_path)
    state = _load_state(path)
    state["favorites"] = [_state_entry(tile) for tile in tiles]
    _write_state(path, state)


def _recently_played_columns(state: dict[str, Any]) -> dict[str, Any]:
    columns = state.get("recently_played", {})
    if not isinstance(columns, dict):
        raise ValueError("State recently_played must contain a JSON object")
    return columns


def _tile_identity(tile: LaunchTile) -> tuple[str, ...]:
    # A game keeps its place when its exec command or title changes.
    if tile.game is not None:
        return (str(tile.game),)
    return (tile.title, tile.command)


def is_same_tile(first: LaunchTile, second: LaunchTile) -> bool:
    return _tile_identity(first) == _tile_identity(second)


def load_recently_played(state_path: str | Path) -> dict[str, list[LaunchTile]]:
    """Recently played tiles for each column key, most recent first."""
    columns = _recently_played_columns(_load_state(Path(state_path)))
    return {
        column: _parse_state_tiles(entries, f"recently_played.{column}")
        for column, entries in columns.items()
    }


def record_recently_played(state_path: str | Path, column: str, tile: LaunchTile) -> None:
    path = Path(state_path)
    state = _load_state(path)
    columns = _recently_played_columns(state)
    entries = columns.get(column, [])
    parsed = _parse_state_tiles(entries, f"recently_played.{column}")
    columns[column] = [_state_entry(tile)] + [
        entry
        for entry, played in zip(entries, parsed)
        if _tile_identity(played) != _tile_identity(tile)
    ]
    state["recently_played"] = columns
    _write_state(path, state)


def _parse_play_times(entries: Any) -> list[tuple[LaunchTile, float]]:
    tiles = _parse_state_tiles(entries, "play_time")
    seconds = [entry.get("seconds") for entry in entries]
    if not all(type(value) in (int, float) for value in seconds):
        raise ValueError("State play_time entries require a seconds number")
    return list(zip(tiles, seconds))


def load_play_times(state_path: str | Path) -> list[tuple[LaunchTile, float]]:
    """Each played tile with its total play time in seconds."""
    return _parse_play_times(_load_state(Path(state_path)).get("play_time", []))


def add_play_time(state_path: str | Path, tile: LaunchTile, seconds: float) -> None:
    path = Path(state_path)
    state = _load_state(path)
    entries = state.get("play_time", [])
    for entry, (played, total) in zip(entries, _parse_play_times(entries)):
        if _tile_identity(played) == _tile_identity(tile):
            entry.update(_state_entry(tile), seconds=round(total + seconds, 3))
            break
    else:
        entries.append({**_state_entry(tile), "seconds": round(seconds, 3)})
    state["play_time"] = entries
    _write_state(path, state)


def clear_recently_played(state_path: str | Path) -> None:
    path = Path(state_path)
    state = _load_state(path)
    keys = [key for key in ("recently_played", "play_time") if key in state]
    if keys:
        for key in keys:
            del state[key]
        _write_state(path, state)


def order_by_recently_played(
    tiles: list[LaunchTile], recent: list[LaunchTile]
) -> list[LaunchTile]:
    """Recently played tiles first; all other tiles keep their original order."""
    ranks: dict[tuple[str, ...], int] = {}
    for rank, tile in enumerate(recent):
        ranks.setdefault(_tile_identity(tile), rank)
    return sorted(tiles, key=lambda tile: ranks.get(_tile_identity(tile), len(recent)))


def order_by_play_time(
    tiles: list[LaunchTile], played: list[tuple[LaunchTile, float]]
) -> list[LaunchTile]:
    """Most played tiles first; ties and unplayed tiles keep their original order."""
    totals = {_tile_identity(tile): seconds for tile, seconds in played}
    return sorted(tiles, key=lambda tile: -totals.get(_tile_identity(tile), 0))


def load_background(config_path: str | Path) -> Path | None:
    config = _load_config(config_path)
    general = config.get("general", {})
    if not isinstance(general, dict):
        raise ValueError("'general' must be a mapping")
    background_value = general.get("background", config.get("background"))
    if background_value is None:
        return None
    if not isinstance(background_value, str) or not Path(background_value).is_absolute():
        raise ValueError("'background' must be an absolute path")

    background = Path(background_value)
    if background.suffix.lower() not in {".png", ".jpg", ".jpeg", ".mp4", ".mov", ".avi", ".webm"}:
        raise ValueError("'background' must reference a PNG, JPG, MP4, MOV, AVI, or WEBM file")
    return background


def cached_background_path() -> Path:
    # The process id keeps concurrent instances from overwriting each other's file.
    return Path.home() / ".cache" / "gamestation" / f"background-{os.getpid()}.mp4"


def even_size(width: int, height: int) -> tuple[int, int]:
    # H.264 with yuv420p requires even dimensions.
    return width - width % 2, height - height % 2


def probe_video_size(path: str | Path) -> tuple[int, int] | None:
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        return None
    try:
        result = subprocess.run(
            [
                ffprobe, "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        width, height = (int(value) for value in result.stdout.strip().split(",")[:2])
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return width, height


def probe_video_duration(path: str | Path) -> float | None:
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        return None
    try:
        result = subprocess.run(
            [
                ffprobe, "-v", "error", "-show_entries", "format=duration",
                "-of", "csv=p=0", str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        duration = float(result.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return duration if duration > 0 else None


def parse_progress_seconds(line: str) -> float | None:
    """Encoded seconds from an ffmpeg `-progress` line, or None for any other line."""
    key, _, value = line.strip().partition("=")
    if key != "out_time_us":
        return None
    try:
        return max(0, int(value)) / 1_000_000
    except ValueError:
        return None


def rescale_video_arguments(
    source: str | Path, destination: str | Path, size: tuple[int, int]
) -> list[str]:
    width, height = size
    return [
        "-nostdin", "-y", "-loglevel", "error", "-nostats", "-progress", "pipe:1",
        "-i", str(source),
        "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
        "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        str(destination),
    ]


def load_sections(config_path: str | Path) -> list[TileSection]:
    path = Path(config_path)
    config = _load_config(path)
    general = config.get("general", {})
    # A non-mapping 'general' is reported by the loaders for its other settings.
    if isinstance(general, dict):
        _section_recently_played_mode(general, "general")
    if "local" in config or "apps" in config:
        return _load_legacy_sections(config)

    sections: list[TileSection] = []
    for node_name, settings in config.items():
        if node_name == "general":
            continue
        if not isinstance(settings, dict):
            raise ValueError(f"'{node_name}' must be a mapping")

        title = settings.get("title")
        section_type = settings.get("type")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"'{node_name}.title' must be a non-empty string")
        if not isinstance(section_type, str) or section_type not in {"directory", "list"}:
            raise ValueError(f"'{node_name}.type' must be 'directory' or 'list'")
        recently_played_mode = _section_recently_played_mode(settings, node_name)

        if section_type == "directory":
            directory_value = settings.get("directory")
            command = settings.get("exec")
            if not isinstance(directory_value, str) or not directory_value.strip():
                raise ValueError(f"'{node_name}.directory' must be a non-empty path")
            if not isinstance(command, str) or not command.strip():
                raise ValueError(f"'{node_name}.exec' must be a non-empty string")

            directory = Path(directory_value)
            if not directory.is_absolute():
                directory = path.parent / directory
            extensions = settings.get("extensions")
            if "extensions" in settings:
                if not isinstance(extensions, list) or not all(
                    isinstance(extension, str) and extension.strip()
                    for extension in extensions
                ):
                    raise ValueError(f"'{node_name}.extensions' must be a list of strings")
                normalized_extensions = {
                    extension.lower().lstrip(".") for extension in extensions
                }
            else:
                normalized_extensions = None

            directory_exists = directory.is_dir()
            games = sorted(
                (
                    file_path
                    for file_path in directory.rglob("*")
                    if file_path.is_file()
                    and (
                        normalized_extensions is None
                        or file_path.suffix.lower().lstrip(".") in normalized_extensions
                    )
                ),
                key=lambda file_path: (file_path.name.casefold(), str(file_path).casefold()),
            ) if directory_exists else []
            tiles = [
                LaunchTile(generate_title(file_path.name), command, file_path.resolve())
                for file_path in games
            ]
            warnings = (
                (f"Directory not found for {title}: {directory}",)
                if not directory_exists
                else ()
            )
        else:
            tile_settings = settings.get("entries")
            if not isinstance(tile_settings, list):
                raise ValueError(f"'{node_name}.entries' must be a list")
            tiles = []
            for index, tile in enumerate(tile_settings):
                tile_name = f"'{node_name}.entries[{index}]'"
                if not isinstance(tile, dict):
                    raise ValueError(f"{tile_name} must be a mapping")
                tile_title = tile.get("title")
                command = tile.get("exec")
                if not isinstance(tile_title, str) or not tile_title.strip():
                    raise ValueError(f"{tile_name}.title must be a non-empty string")
                if not isinstance(command, str) or not command.strip():
                    raise ValueError(f"{tile_name}.exec must be a non-empty string")
                tiles.append(LaunchTile(tile_title, command))

        sections.append(
            TileSection(
                title,
                tiles,
                warnings if section_type == "directory" else (),
                key=str(node_name),
                show_recently_played=recently_played_mode,
            )
        )

    return sections


class _ConfigLoader(yaml.SafeLoader):
    """SafeLoader that reads only true/false as booleans, so 'off' stays a string."""


_BOOL_TAG = "tag:yaml.org,2002:bool"
_ConfigLoader.yaml_implicit_resolvers = {
    first: [(tag, pattern) for tag, pattern in resolvers if tag != _BOOL_TAG]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_ConfigLoader.add_implicit_resolver(
    _BOOL_TAG, re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF")
)


def _load_config(config_path: str | Path) -> dict[str, Any]:
    with Path(config_path).open("r", encoding="utf-8") as config_file:
        config: Any = yaml.load(config_file, Loader=_ConfigLoader)
    if not isinstance(config, dict):
        raise ValueError("The config root must be a mapping")
    return config


def _load_legacy_sections(config: dict[str, Any]) -> list[TileSection]:
    local = config.get("local", {})
    if not isinstance(local, dict):
        raise ValueError("The 'local' node must be a mapping")
    base_value = local.get("base")
    if not isinstance(base_value, str) or not Path(base_value).is_absolute():
        raise ValueError("'local.base' must be an absolute path")
    base = Path(base_value)

    sections: list[TileSection] = []
    for folder, settings in local.items():
        if folder == "base":
            continue
        if not isinstance(settings, dict):
            raise ValueError(f"'local.{folder}' must be a mapping")
        title = str(settings.get("title", folder))
        command = settings.get("exec")
        extensions = settings.get("extensions", [])
        if not isinstance(command, str) or not command.strip():
            raise ValueError(f"'local.{folder}.exec' must be a non-empty string")
        if not isinstance(extensions, list):
            raise ValueError(f"'local.{folder}.extensions' must be a list")

        normalized_extensions = {
            str(extension).lower().lstrip(".") for extension in extensions
        }
        directory = base / folder
        games = sorted(
            (
                file_path
                for file_path in directory.rglob("*")
                if file_path.is_file()
                and file_path.suffix.lower().lstrip(".") in normalized_extensions
            ),
            key=lambda file_path: (file_path.name.casefold(), str(file_path).casefold()),
        ) if directory.is_dir() else []
        sections.append(
            TileSection(
                title=title,
                tiles=[
                    LaunchTile(generate_title(file_path.name), command, file_path.resolve())
                    for file_path in games
                ],
                key=f"local.{folder}",
                show_recently_played=_section_recently_played_mode(settings, f"local.{folder}"),
            )
        )

    apps = config.get("apps", {})
    if not isinstance(apps, dict):
        raise ValueError("The 'apps' node must be a mapping")
    app_tiles: list[LaunchTile] = []
    for name, settings in apps.items():
        if not isinstance(settings, dict):
            raise ValueError(f"'apps.{name}' must be a mapping")
        command = settings.get("exec")
        if not isinstance(command, str) or not command.strip():
            raise ValueError(f"'apps.{name}.exec' must be a non-empty string")
        app_tiles.append(LaunchTile(str(settings.get("title", name)), command))
    if app_tiles:
        sections.append(TileSection("Applications", app_tiles, key="apps"))

    return sections


@dataclass(frozen=True)
class MusicSelection:
    tracks: tuple[Path, ...]
    loop: bool = True
    warning: str | None = None