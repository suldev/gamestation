from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import random
import shlex
import shutil
import subprocess
from typing import Any, Callable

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


def load_layout(config_path: str | Path) -> str:
    general = _load_config(config_path).get("general", {})
    if not isinstance(general, dict):
        raise ValueError("'general' must be a mapping")
    layout = general.get("layout", "horizontal")
    if not isinstance(layout, str) or layout not in {"horizontal", "vertical"}:
        raise ValueError("'general.layout' must be 'horizontal' or 'vertical'")
    return layout


def load_recently_played_limit(
    config_path: str | Path, warn: Callable[[str], None] | None = None
) -> int:
    general = _load_config(config_path).get("general", {})
    if not isinstance(general, dict):
        raise ValueError("'general' must be a mapping")
    recently_played = general.get("recently_played", 0)
    if isinstance(recently_played, bool) or not isinstance(recently_played, int):
        raise ValueError("'general.recently_played' must be an integer")
    if recently_played > 100 and warn is not None:
        warn("Recently Played limit exceeds 100; using 100 instead.")
    return max(0, min(recently_played, 100))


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
    if isinstance(data, list):
        return {"recently_played": data}
    if not isinstance(data, dict):
        raise ValueError("State file must contain a JSON object or a recently played list")
    return data


def _load_state_tiles(path: str | Path, key: str, limit: int | None = None) -> list[LaunchTile]:
    data = _load_state(Path(path)).get(key, [])
    if not isinstance(data, list):
        raise ValueError(f"State {key} must contain a JSON list")

    tiles: list[LaunchTile] = []
    for index, item in enumerate(data if limit is None else data[:max(0, min(limit, 100))]):
        if not isinstance(item, dict):
            raise ValueError(f"Recently played entry {index + 1} must be a JSON object")
        title = item.get("title")
        command = item.get("command")
        game_value = item.get("game")
        if not isinstance(title, str) or not isinstance(command, str):
            raise ValueError(f"Recently played entry {index + 1} requires title and command strings")
        if game_value is not None and not isinstance(game_value, str):
            raise ValueError(f"Recently played entry {index + 1} game must be a string or null")
        tiles.append(
            LaunchTile(title, command, Path(game_value) if game_value is not None else None)
        )
    return tiles


def load_recently_played(recently_played_path: str | Path, limit: int = 20) -> list[LaunchTile]:
    return _load_state_tiles(recently_played_path, "recently_played", limit)


def load_favorites(state_path: str | Path) -> list[LaunchTile]:
    return _load_state_tiles(state_path, "favorites")


def _save_state_tiles(path: str | Path, key: str, tiles: list[LaunchTile]) -> None:
    path = Path(path)
    state = _load_state(path)
    state[key] = [
        {
            "title": tile.title,
            "command": tile.command,
            "game": str(tile.game) if tile.game is not None else None,
        }
        for tile in tiles
    ]
    path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def save_recently_played(recently_played_path: str | Path, tiles: list[LaunchTile], limit: int = 20) -> None:
    _save_state_tiles(recently_played_path, "recently_played", tiles[:max(0, min(limit, 100))])


def save_favorites(state_path: str | Path, tiles: list[LaunchTile]) -> None:
    _save_state_tiles(state_path, "favorites", tiles)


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
            TileSection(title, tiles, warnings if section_type == "directory" else ())
        )

    return sections


def _load_config(config_path: str | Path) -> dict[str, Any]:
    with Path(config_path).open("r", encoding="utf-8") as config_file:
        config: Any = yaml.safe_load(config_file)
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
        sections.append(TileSection("Applications", app_tiles))

    return sections


@dataclass(frozen=True)
class MusicSelection:
    tracks: tuple[Path, ...]
    loop: bool = True
    warning: str | None = None