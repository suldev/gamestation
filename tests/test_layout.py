from types import SimpleNamespace

import pytest
from PySide6.QtCore import QProcess, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QFrame

from launcher import (
    LaunchTile,
    TileSection,
    load_favorites,
    load_play_times,
    load_recently_played,
    record_recently_played,
    save_favorites,
)
from main import GameStation


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_notification_displays_as_toast(app, monkeypatch):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    window = GameStation([])
    message = "Something needs attention."
    window.notify(message, "warning")
    window._show_next_notification()
    labels = window.notification_overlay.findChildren(QLabel, "notificationText")
    assert [label.text() for label in labels] == [message]
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
def test_favorites_toggle_and_confirmation(app, monkeypatch, tmp_path, layout):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    tile = LaunchTile("Game", "game")
    section = TileSection("Games", [tile])
    window = GameStation([section], state_path=state_path, layout=layout)
    window.resize(1000, 700)
    window.show()
    app.processEvents()
    source = window.tile_rows[0][0]
    source.setFocus()
    QTest.keyClick(source, Qt.Key.Key_F)
    app.processEvents()
    assert load_favorites(state_path) == [tile]
    assert window.tile_row_headings[0] is window.favorites_heading
    assert window.favorites_heading.isVisible()
    assert window.favorites_row_scroll.isVisible()
    favorite_position = window.favorites_heading.mapTo(window.scroll_area.widget(), window.favorites_heading.rect().topLeft())
    games_heading = window.tile_row_headings[1]
    games_position = games_heading.mapTo(window.scroll_area.widget(), games_heading.rect().topLeft())
    assert (favorite_position.x() < games_position.x()) if layout == "vertical" else (favorite_position.y() < games_position.y())
    assert window.focusWidget() is source
    favorite_button = window.tile_rows[0][0]
    favorite_button.setFocus()
    QTest.keyClick(favorite_button, Qt.Key.Key_F)
    app.processEvents()
    assert load_favorites(state_path) == []
    assert window.focusWidget() in window.tile_buttons

    source.setFocus()
    QTest.keyClick(source, Qt.Key.Key_F)
    clear_button = window.clear_favorites_button
    window._confirm_system_action("clear_favorites", clear_button)
    assert load_favorites(state_path) == [tile]
    assert clear_button.findChild(QLabel, "tileTitle").text() == "Confirm"
    window._confirm_system_action("clear_favorites", clear_button)
    assert load_favorites(state_path) == []
    assert clear_button.findChild(QLabel, "tileTitle").text() == "Clear Favorites"
    clear_button.setFocus()
    QTest.keyClick(clear_button, Qt.Key.Key_F)
    assert load_favorites(state_path) == []
    window.close()


def test_removing_last_favorite_restores_enabled_focus(app, monkeypatch, tmp_path):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    tile = LaunchTile("Game", "game")
    save_favorites(state_path, [tile])
    window = GameStation([], state_path=state_path)
    window.show()
    app.processEvents()
    button = window.tile_rows[0][0]
    button.setFocus()
    QTest.keyClick(button, Qt.Key.Key_F)
    app.processEvents()
    assert window.focusWidget() is window.clear_favorites_button
    assert load_favorites(state_path) == []
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
def test_clicked_tile_moves_first_until_reset(app, monkeypatch, tmp_path, layout):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    monkeypatch.setattr("main.shutil.which", lambda name: None)
    state_path = tmp_path / "state.json"
    tiles = [LaunchTile(name, name) for name in ("one", "two", "three")]
    missing = LaunchTile("gone", "gone")
    record_recently_played(state_path, "games", missing)
    section = TileSection("Games", tiles, key="games")

    def open_window():
        window = GameStation(
            [section], state_path=state_path, layout=layout, show_recently_played="latest"
        )
        window.resize(1000, 700)
        window.show()
        app.processEvents()
        return window

    def titles(window):
        buttons = sorted(
            window.tile_rows[0],
            key=lambda button: button.y() if layout == "vertical" else button.x(),
        )
        assert buttons == window.tile_rows[0] == window.tile_buttons[:3]
        return [window.button_tiles[button].title for button in buttons]

    window = open_window()
    assert titles(window) == ["one", "two", "three"]
    assert window.findChildren(QFrame, "recentlyPlayedSeparator") == []
    clicked = window.tile_rows[0][2]
    clicked.setFocus()
    clicked.click()
    app.processEvents()
    assert titles(window) == ["three", "one", "two"]
    assert len(window.findChildren(QFrame, "recentlyPlayedSeparator")) == 1
    assert window.focusWidget() is clicked
    assert window.last_selected_indexes[0] == 0
    window.close()

    saved = state_path.read_text(encoding="utf-8")
    window = open_window()
    assert titles(window) == ["three", "one", "two"]
    assert len(window.findChildren(QFrame, "recentlyPlayedSeparator")) == 1
    assert window.last_selected_indexes[0] == 0
    assert state_path.read_text(encoding="utf-8") == saved
    reset = window.reset_recently_played_button
    reset.click()
    assert load_recently_played(state_path) == {"games": [tiles[2], missing]}
    reset.click()
    app.processEvents()
    assert titles(window) == ["one", "two", "three"]
    assert window.findChildren(QFrame, "recentlyPlayedSeparator") == []
    assert load_recently_played(state_path) == {}
    assert reset.findChild(QLabel, "tileTitle").text() == "Reset Recently Played"
    window.close()


def test_disabled_recently_played_ignores_history_and_favorite_clicks(app, monkeypatch, tmp_path):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    monkeypatch.setattr("main.shutil.which", lambda name: None)
    state_path = tmp_path / "state.json"
    tiles = [LaunchTile("one", "one"), LaunchTile("two", "two")]
    record_recently_played(state_path, "games", tiles[1])
    save_favorites(state_path, tiles)
    saved = state_path.read_text(encoding="utf-8")
    section = TileSection("Games", tiles, key="games")
    window = GameStation([section], state_path=state_path)

    assert [window.button_tiles[button] for button in window.tile_rows[1]] == tiles
    window.tile_rows[1][1].click()
    assert state_path.read_text(encoding="utf-8") == saved
    window.close()

    window = GameStation([section], state_path=state_path, show_recently_played="latest")
    window.tile_rows[0][1].click()
    assert [window.button_tiles[button] for button in window.tile_rows[0]] == tiles
    assert state_path.read_text(encoding="utf-8") == saved
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
def test_timed_mode_sorts_by_total_play_time(app, monkeypatch, tmp_path, layout):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    monkeypatch.setattr("main.shutil.which", lambda name: name)
    clock = [0.0]
    monkeypatch.setattr("main.time", SimpleNamespace(monotonic=lambda: clock[0]))
    state_path = tmp_path / "state.json"
    tiles = [LaunchTile(name, name) for name in ("one", "two", "three")]
    section = TileSection("Games", tiles, key="games")

    def open_window():
        window = GameStation(
            [section], state_path=state_path, layout=layout, show_recently_played="timed"
        )
        monkeypatch.setattr(window.game_process, "start", lambda: None)
        window.show()
        app.processEvents()
        return window

    def titles(window, row_index):
        return [window.button_tiles[button].title for button in window.tile_rows[row_index]]

    def play(window, button, seconds):
        button.click()
        clock[0] += seconds
        window._restore_after_game(0, QProcess.ExitStatus.NormalExit)
        app.processEvents()
        assert window.focusWidget() is button

    window = open_window()
    last = window.tile_rows[0][2]
    last.click()
    assert titles(window, 0) == ["one", "two", "three"]
    clock[0] += 100
    window._restore_after_game(0, QProcess.ExitStatus.NormalExit)
    assert titles(window, 0) == ["three", "one", "two"]
    play(window, window.tile_rows[0][2], 40)
    assert titles(window, 0) == ["three", "two", "one"]

    two = window.tile_rows[0][1]
    two.setFocus()
    QTest.keyClick(two, Qt.Key.Key_F)
    play(window, window.tile_rows[0][0], 70)
    assert titles(window, 1) == ["two", "three", "one"]

    window.tile_rows[1][2].click()
    clock[0] += 500
    window._handle_process_error(QProcess.ProcessError.FailedToStart)
    window.close()

    window = open_window()
    assert titles(window, 1) == ["two", "three", "one"]
    window.close()


@pytest.mark.parametrize("general", ["off", "latest", "timed"])
def test_row_setting_overrides_general(app, monkeypatch, tmp_path, general):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    monkeypatch.setattr("main.shutil.which", lambda name: name)
    clock = [0.0]
    monkeypatch.setattr("main.time", SimpleNamespace(monotonic=lambda: clock[0]))
    state_path = tmp_path / "state.json"
    modes = ["latest", "timed", "off", None]
    sections = [
        TileSection(
            str(mode),
            [LaunchTile(f"{mode} {index}", f"{mode}-{index}") for index in range(2)],
            key=str(mode),
            show_recently_played=mode,
        )
        for mode in modes
    ]

    def open_window():
        window = GameStation(sections, state_path=state_path, show_recently_played=general)
        monkeypatch.setattr(window.game_process, "start", lambda: None)
        return window

    def moved(window):
        return [window.button_tiles[row[0]] == section.tiles[1]
                for row, section in zip(window.tile_rows, sections)]

    window = open_window()
    for row in list(window.tile_rows[:4]):
        row[1].click()
        clock[0] += 10
        window._restore_after_game(0, QProcess.ExitStatus.NormalExit)

    inherited = general != "off"
    assert moved(window) == [True, True, False, inherited]
    assert list(load_recently_played(state_path)) == (
        ["latest", "None"] if general == "latest" else ["latest"]
    )
    assert [tile for tile, _ in load_play_times(state_path)] == (
        [sections[1].tiles[1], sections[3].tiles[1]] if general == "timed" else [sections[1].tiles[1]]
    )
    window.close()

    window = open_window()
    assert moved(window) == [True, True, False, inherited]
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
def test_tile_layout_and_navigation(app, monkeypatch, tmp_path, layout):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    sections = [
        TileSection("First", [LaunchTile("One", "one"), LaunchTile("Two", "two")]),
        TileSection("Second", [LaunchTile("Three", "three")]),
    ]
    window = GameStation(sections, state_path=tmp_path / "state.json", layout=layout)
    window.resize(1000, 700)
    window.show()
    app.processEvents()
    first, second = window.tile_rows[0]
    first.setFocus()
    app.processEvents()

    if layout == "vertical":
        assert first.height() < first.width()
        assert second.y() > first.y()
        window._navigate_tile(first, Qt.Key.Key_Down)
        assert window.focusWidget() is second
        window._navigate_tile(second, Qt.Key.Key_Right)
        app.processEvents()
        heading = window.tile_row_headings[1]
        assert heading.mapTo(window.scroll_area.viewport(), heading.rect().topLeft()).y() == 42
    else:
        assert first.height() > first.width()
        assert second.x() > first.x()
        window._navigate_tile(first, Qt.Key.Key_Right)
        assert window.focusWidget() is second
        window._navigate_tile(second, Qt.Key.Key_Down)
    assert window.focusWidget() is window.tile_rows[1][0]
    window._navigate_tile(window.tile_rows[1][0], Qt.Key.Key_Right if layout == "vertical" else Qt.Key.Key_Down)
    assert window.focusWidget() is window.tile_rows[2][2]
    window.close()


def test_vertical_list_scrolls(app, monkeypatch, tmp_path):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    tiles = [LaunchTile(f"Game {index}", "game") for index in range(20)]
    window = GameStation(
        [TileSection("Games", tiles)],
        state_path=tmp_path / "state.json", layout="vertical",
    )
    window.resize(1000, 700)
    window.show()
    app.processEvents()
    first = window.tile_rows[0][0]
    first.setFocus()
    window._page_tile(first, Qt.Key.Key_PageDown)
    app.processEvents()
    assert window.focusWidget() is not first
    assert window.tile_row_scrolls[0].verticalScrollBar().value() > 0
    heading = window.tile_row_headings[0]
    heading_position = heading.mapTo(window.scroll_area.viewport(), heading.rect().topLeft()).y()
    for _ in range(12):
        window._move_focused_tile(Qt.Key.Key_Down)
        app.processEvents()
    assert heading.mapTo(window.scroll_area.viewport(), heading.rect().topLeft()).y() == heading_position
    window.close()


@pytest.mark.parametrize("width", [600, 1000, 1920])
def test_vertical_sections_are_visible_side_by_side(app, monkeypatch, tmp_path, width):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    sections = [
        TileSection(f"Section {section} with a very long heading that should wrap within its column", [LaunchTile(f"Game {index}", "game") for index in range(20)])
        for section in range(4)
    ]
    window = GameStation(sections, state_path=tmp_path / "state.json", layout="vertical")
    window.resize(width, 700)
    window.show()
    app.processEvents()
    viewport = window.scroll_area.viewport()

    def tile_position(section):
        tile = window.tile_rows[section][0]
        return tile.mapTo(viewport, tile.rect().topLeft())

    first_position = tile_position(0)
    next_position = tile_position(1)
    assert first_position.y() == next_position.y()
    assert first_position.x() < next_position.x() < viewport.width()
    list_scroll = window.tile_row_scrolls[0]
    list_bottom = list_scroll.mapTo(viewport, list_scroll.rect().bottomLeft()).y()
    assert list_bottom < viewport.height()

    window.tile_rows[0][0].setFocus()
    window._page_tile(window.tile_rows[0][0], Qt.Key.Key_PageDown)
    app.processEvents()
    assert window.tile_row_scrolls[0].verticalScrollBar().value() > 0
    assert window.tile_row_scrolls[1].verticalScrollBar().value() == 0

    window._navigate_tile(window.focusWidget(), Qt.Key.Key_Right)
    app.processEvents()
    assert window.focusWidget() is window.tile_rows[1][0]
    assert 0 <= tile_position(1).x() < tile_position(2).x() < viewport.width()

    window._navigate_tile(window.focusWidget(), Qt.Key.Key_Right)
    window._navigate_tile(window.focusWidget(), Qt.Key.Key_Right)
    app.processEvents()
    assert window.scroll_area.horizontalScrollBar().value() > 0
    assert 0 <= tile_position(3).x() < viewport.width()
    window._navigate_tile(window.focusWidget(), Qt.Key.Key_Right)
    app.processEvents()
    assert window.focusWidget() is window.tile_rows[4][2]
    window._navigate_tile(window.focusWidget(), Qt.Key.Key_Right)
    app.processEvents()
    assert window.focusWidget() is not None
    assert window.focusWidget() in window.tile_rows[0]
    assert abs(tile_position(0).x() + window.tile_rows[0][0].width() // 2 - viewport.width() // 2) <= 2
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
@pytest.mark.parametrize("size", [(800, 600), (1280, 720)])
def test_focused_section_is_positioned(app, monkeypatch, tmp_path, layout, size):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    sections = [TileSection(f"Section {index}", [LaunchTile(f"Game {index}", "game")]) for index in range(3)]
    window = GameStation(sections, state_path=tmp_path / "state.json", layout=layout)
    window.resize(*size)
    window.show()
    app.processEvents()

    def assert_centered(index):
        heading = window.tile_row_headings[index]
        row_scroll = window.tile_row_scrolls[index]
        viewport = window.scroll_area.viewport()
        heading_position = heading.mapTo(viewport, heading.rect().topLeft())
        row_position = row_scroll.mapTo(viewport, row_scroll.rect().topLeft())
        if layout == "vertical":
            center = row_position.x() + row_scroll.width() // 2
            expected = viewport.width() // 2
        else:
            center = heading_position.y()
            expected = 42
        assert abs(center - expected) <= 2

    for index in [0, 1, 2, 3, 0]:
        button = next(button for button in window.tile_rows[index] if button.isEnabled())
        button.setFocus()
        app.processEvents()
        assert_centered(index)

    window.resize(size[0] + 120, size[1] + 80)
    app.processEvents()
    app.processEvents()
    assert_centered(0)
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
def test_focused_section_stays_positioned_when_favorites_change(app, monkeypatch, tmp_path, layout):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    tile = LaunchTile("Game", "game")
    window = GameStation(
        [TileSection("Games", [tile])],
        state_path=tmp_path / "state.json", layout=layout,
    )
    window.resize(1000, 700)
    window.show()
    app.processEvents()
    source = window.tile_rows[0][0]
    source.setFocus()
    app.processEvents()

    def assert_centered():
        app.processEvents()
        app.processEvents()
        row_index = next(index for index, row in enumerate(window.tile_rows) if source in row)
        heading = window.tile_row_headings[row_index]
        row_scroll = window.tile_row_scrolls[row_index]
        viewport = window.scroll_area.viewport()
        heading_position = heading.mapTo(viewport, heading.rect().topLeft())
        row_position = row_scroll.mapTo(viewport, row_scroll.rect().topLeft())
        center = (row_position.x() + row_scroll.width() // 2 if layout == "vertical"
                  else heading_position.y())
        viewport_center = viewport.width() // 2 if layout == "vertical" else 42
        assert abs(center - viewport_center) <= 2

    QTest.keyClick(source, Qt.Key.Key_F)
    assert_centered()
    QTest.keyClick(source, Qt.Key.Key_F)
    assert_centered()
    window.close()