# GameStation

GameStation is a fullscreen Qt launcher driven by `config.yaml`.

## Configuration

By default, GameStation reads `config.yaml` beside the application. Use
`python main.py --config /path/to/config.yaml` to select another file. The file
is a YAML mapping: an optional `general` mapping holds application settings,
and each other root mapping defines a row, in the order listed. Row keys such
as `directory` and `services` are identifiers; their `title` values are displayed.
Use spaces, not tabs, for YAML indentation.

```yaml
general: 
  background: /path/to/background.png
  recently_played: 20
  music: /path/to/music
  play: shuffle
  layout: vertical
directory:
  title: "Directory 1"
  type: directory
  directory: /path/to/directory
  exec: /usr/bin/command --parameters $file
  extensions: [txt]
services:
  title: Services
  type: list
  entries:
    - title: Steam
      exec: /usr/bin/steam -tenfoot
```

### General settings

All `general` settings are optional; the entire mapping may be omitted.

| Option | Default | Description |
| --- | --- | --- |
| `background` | No background | Absolute path to a PNG, JPG, JPEG, MP4, MOV, AVI, or WEBM file. Videos play silently and loop. Video support depends on the available Qt multimedia codecs. |
| `recently_played` | Omitted (disabled) | Maximum number of distinct titles to show in Recently Played, ordered most recently played first. Set to `20` for the last 20 titles. Values above 100 are capped at 100 with a warning; zero or a negative number disables the section. The section is hidden when history is empty. History is stored in `state.json` beside the application. |
| `layout` | `horizontal` | Set to `vertical` to show shorter tiles in vertical lists, with section titles above side-by-side lists. Use Up/Down to move between tiles and Left/Right to switch sections; horizontal layout uses the opposite directions. The active section is centered horizontally in vertical layout and aligned at the top in horizontal layout. |
| `music` | Empty (disabled) | Absolute path to a directory of music files. Supported extensions are MP3, OGG, WAV, FLAC, M4A, AAC, and OPUS. Files are found in the directory itself, not recursively; a missing directory or one without supported files is ignored. |
| `play` | `single` | With a valid music directory, `single` chooses one random track and loops it; `shuffle` plays the tracks in a random order and repeats the playlist; a music filename selects that file and loops it. A missing named file produces a warning and falls back to a random track, if available. |

### Rows

Every row requires a non-empty `title` and a `type` of `directory` or `list`.
Neither has a default.

A `directory` row accepts:

| Option | Default | Description |
| --- | --- | --- |
| `directory` | Required | Directory to scan recursively for game files. Relative paths are resolved relative to the configuration file. A missing directory produces an empty row and a warning. |
| `exec` | Required | Non-empty command used to launch each game. `$file` and `$game` in arguments are replaced with the game's absolute path; if neither appears, the path is appended as an argument. |
| `extensions` | All files | List of filename extensions to include, with or without a leading dot; matching is case-insensitive. An empty list includes no files. |

Game titles are generated from filenames, without their extensions and common
parenthesized or bracketed metadata.

A `list` row allows:
| Option | Default | Description |
| --- | --- | --- |
| `entries` | Optional | a list of mappings, which may be empty. |
| `title` | Required | as part of an entry, the title of the buttons on screen. |
| `exec` | Required | as part of an entry, the command to be run. |

## Run

Run the following commands from the project root in a Bash/Zsh-compatible shell:

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Press Escape to exit fullscreen.

Press `F` or the controller's X button on a selected game or application tile
to add or remove it from Favorites. The Favorites section appears before
Recently Played when it contains tiles. Both lists are stored independently in
`state.json`; the System section can clear either list after confirmation.
Existing Recently Played history in the earlier list format is retained.

## Test

```sh
QT_QPA_PLATFORM=offscreen & #optional
python -m pytest -q
```

## FAQ
Q: Tiles are missing.
A: Check if all configurations are correct:
  1. The correct configuration file is being loaded
  2. No syntactical errors issue from the program
  3. The file extension is part of the list