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
  music: /path/to/music
  play: shuffle
  layout: vertical
  show_recently_played: off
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
| `layout` | `horizontal` | Set to `vertical` to show shorter tiles in vertical lists, with section titles above side-by-side lists. Use Up/Down to move between tiles and Left/Right to switch sections; horizontal layout uses the opposite directions. The active section is centered horizontally in vertical layout and aligned at the top in horizontal layout. |
| `show_recently_played` | `off` | `latest`, `timed`, or `off`. `latest` moves a clicked tile to the first position of its column (row in horizontal layout). `timed` sorts each column by total play time, most played first. Favorites and System are not reordered. A row can override this; see [Rows](#rows) and [Recently played](#recently-played). |
| `music` | Empty (disabled) | Absolute path to a directory of music files. Supported extensions are MP3, OGG, WAV, FLAC, M4A, AAC, and OPUS. Files are found in the directory itself, not recursively; a missing directory or one without supported files is ignored. |
| `play` | `single` | With a valid music directory, `single` chooses one random track and loops it; `shuffle` plays the tracks in a random order and repeats the playlist; a music filename selects that file and loops it. A missing named file produces a warning and falls back to a random track, if available. |

### Rows

Every row requires a non-empty `title` and a `type` of `directory` or `list`.
Neither has a default.

Any row may also set `show_recently_played` to `latest`, `timed`, or `off`,
which overrides `general.show_recently_played` for that row. Without it, the row
uses the general setting. An invalid value, here or in `general`, is a
configuration error and no rows are loaded.

```yaml
general:
  show_recently_played: latest
services:
  title: Services
  type: list
  show_recently_played: off
  entries:
    - title: Steam
      exec: /usr/bin/steam -tenfoot
```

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

During startup, the boot screen shows loading progress, then displays a message
for two seconds once the layout is ready before fading into the launcher.

Press `F` or the controller's X button on a selected game or application tile
to add or remove it from Favorites. Favorites are stored in `state.json`, and
the System section can clear them after confirmation.

### Recently played

History is stored in `state.json`. Games are matched by file path, and `list`
entries by their `title` and `exec`. History for missing games or rows is kept,
and applies again if they return. The two modes keep separate histories.

With `latest`, the order is stored per row, under the row's configuration key
(such as `directory` or `services`). Renaming a key starts a new history;
changing its `title` does not.

With `timed`, a total is stored for each game, measured while its launch command
is running. It is counted if the game is in any `timed` row, including when
launched from Favorites or another row. A favorite that is no longer in any row
follows the general setting. Rows are re-sorted when the game exits. A command
that hands off to another program and exits immediately only counts the time
until it exits. A session is not saved if GameStation is closed or the system
shuts down while the game is running. Tiles with no play time follow the played
ones in their original order.

**Reset Recently Played**, in the System section, clears the history of both
modes after confirmation, whatever the settings are. Directory rows return to
ascending filename order and `list` rows to the order in the configuration.

## Test

Install the production and test dependencies before running the tests:

```sh
pip install -r requirements-test.txt
QT_QPA_PLATFORM=offscreen & #optional
python -m pytest -q
```

## FAQ
Q: Tiles are missing.
A: Check if all configurations are correct:
  1. The correct configuration file is being loaded
  2. No syntactical errors issue from the program
  3. The file extension is part of the list