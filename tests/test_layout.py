import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

import main as main_module
from launcher import LaunchTile, TileSection, load_favorites, load_recently_played, save_recently_played
from main import GameStation


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.mark.parametrize("limit", [100, 101])
def test_startup_warns_only_when_recently_played_exceeds_cap(monkeypatch, tmp_path, limit):
    config = tmp_path / "config.yaml"
    config.write_text(f"general:\n  recently_played: {limit}\n", encoding="utf-8")
    notifications = []

    class FakeApplication:
        def __init__(self, arguments):
            pass

        @staticmethod
        def processEvents():
            pass

        def exec(self):
            return 0

    class FakeBootScreen:
        def showFullScreen(self):
            pass

        def close(self):
            pass

    class FakeWindow:
        def __init__(self, sections, background, recently_played_limit, *args):
            assert recently_played_limit == 100
            self.tile_buttons = []

        def showFullScreen(self):
            pass

        def start_music(self):
            pass

        def notify(self, message, level):
            notifications.append((message, level))

        def notify_warning(self, message):
            notifications.append((message, "warning"))

        def notify_error(self, message):
            notifications.append((message, "error"))

    monkeypatch.setattr(main_module.sys, "argv", ["main.py", "--config", str(config)])
    monkeypatch.setattr(main_module, "QApplication", FakeApplication)
    monkeypatch.setattr(main_module, "BootScreen", FakeBootScreen)
    monkeypatch.setattr(main_module, "GameStation", FakeWindow)
    monkeypatch.setattr(main_module, "_StartupHandoff", lambda window, boot_screen: window)
    FakeWindow.start = FakeWindow.showFullScreen

    assert main_module.main() == 0
    expected = [("Recently Played limit exceeds 100; using 100 instead.", "warning")]
    assert notifications == (expected if limit > 100 else [])


def test_recently_played_limit_warning_displays_as_toast(app, monkeypatch):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    window = GameStation([])
    message = "Recently Played limit exceeds 100; using 100 instead."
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
    save_recently_played(state_path, [tile])
    window = GameStation([section], recently_played_limit=20, recently_played_path=state_path, layout=layout)
    window.resize(1000, 700)
    window.show()
    app.processEvents()
    source = window.tile_rows[1][0]
    source.setFocus()
    QTest.keyClick(source, Qt.Key.Key_F)
    app.processEvents()
    assert load_favorites(state_path) == [tile]
    assert load_recently_played(state_path) == [tile]
    assert window.tile_row_headings[:2] == [window.favorites_heading, window.recently_played_heading]
    assert window.favorites_heading.isVisible()
    assert window.favorites_row_scroll.isVisible()
    favorite_position = window.favorites_heading.mapTo(window.scroll_area.widget(), window.favorites_heading.rect().topLeft())
    recent_position = window.recently_played_heading.mapTo(window.scroll_area.widget(), window.recently_played_heading.rect().topLeft())
    assert (favorite_position.x() < recent_position.x()) if layout == "vertical" else (favorite_position.y() < recent_position.y())
    assert window.focusWidget() is source
    favorite_button = window.tile_rows[0][0]
    favorite_button.setFocus()
    QTest.keyClick(favorite_button, Qt.Key.Key_F)
    app.processEvents()
    assert load_favorites(state_path) == []
    assert window.recently_played == [tile]
    assert window.focusWidget() in window.tile_buttons

    source.setFocus()
    QTest.keyClick(source, Qt.Key.Key_F)
    clear_button = window.clear_favorites_button
    assert window.tile_rows[-1].index(clear_button) + 1 == window.tile_rows[-1].index(window.clear_recently_played_button)
    window._confirm_system_action("clear_favorites", clear_button)
    assert load_favorites(state_path) == [tile]
    assert clear_button.findChild(QLabel, "tileTitle").text() == "Confirm"
    window._confirm_system_action("clear_favorites", clear_button)
    assert load_favorites(state_path) == []
    assert load_recently_played(state_path) == [tile]
    assert clear_button.findChild(QLabel, "tileTitle").text() == "Clear Favorites"
    clear_button.setFocus()
    QTest.keyClick(clear_button, Qt.Key.Key_F)
    assert load_favorites(state_path) == []
    window.close()


@pytest.mark.parametrize("limit", [0, 20])
def test_favorites_restore_with_recent_history_enabled_or_disabled(app, monkeypatch, tmp_path, limit):
    from launcher import save_favorites

    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    tile = LaunchTile("Game", "game")
    save_recently_played(state_path, [tile])
    save_favorites(state_path, [tile])
    window = GameStation([], recently_played_limit=limit, recently_played_path=state_path)
    assert window.favorites == [tile]
    assert window.tile_row_headings[0] is window.favorites_heading
    if limit:
        assert window.tile_row_headings[1] is window.recently_played_heading
    else:
        assert window.recently_played_heading is None
    window._clear_recently_played()
    assert load_favorites(state_path) == [tile]
    window.close()


def test_removing_last_favorite_restores_enabled_focus(app, monkeypatch, tmp_path):
    from launcher import save_favorites

    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    tile = LaunchTile("Game", "game")
    save_favorites(state_path, [tile])
    window = GameStation([], recently_played_path=state_path)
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
def test_recently_played_rebuild_keeps_favorites_first(app, monkeypatch, tmp_path, layout):
    from launcher import save_favorites

    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    first = LaunchTile("First", "first")
    second = LaunchTile("Second", "second")
    save_favorites(state_path, [first])
    save_recently_played(state_path, [first])
    window = GameStation([], recently_played_limit=20, recently_played_path=state_path, layout=layout)
    window._record_recently_played(second)
    assert window.tile_row_headings[:2] == [window.favorites_heading, window.recently_played_heading]
    assert window.button_tiles[window.tile_rows[0][0]] == first
    assert window.button_tiles[window.tile_rows[1][0]] == second
    assert load_favorites(state_path) == [first]
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
def test_tile_layout_and_navigation(app, monkeypatch, tmp_path, layout):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    sections = [
        TileSection("First", [LaunchTile("One", "one"), LaunchTile("Two", "two")]),
        TileSection("Second", [LaunchTile("Three", "three")]),
    ]
    window = GameStation(sections, recently_played_path=tmp_path / "state.json", layout=layout)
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


def test_vertical_list_scrolls_and_recently_played_are_sized(app, monkeypatch, tmp_path):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    tiles = [LaunchTile(f"Game {index}", "game") for index in range(20)]
    window = GameStation(
        [TileSection("Games", tiles)], recently_played_limit=20,
        recently_played_path=tmp_path / "state.json", layout="vertical",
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

    window._record_recently_played(tiles[0])
    app.processEvents()
    assert window.tile_rows[0][0].size() == first.size()
    recently_played_position = window.tile_rows[0][0].mapTo(
        window.scroll_area.viewport(), window.tile_rows[0][0].rect().topLeft()
    )
    assert recently_played_position.x() < first.mapTo(
        window.scroll_area.viewport(), first.rect().topLeft()
    ).x()
    window._clear_recently_played()
    window._record_recently_played(tiles[1])
    app.processEvents()
    assert window.tile_rows[0][0].mapTo(
        window.scroll_area.viewport(), window.tile_rows[0][0].rect().topLeft()
    ).x() == recently_played_position.x()
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
def test_recently_played_order_limit_and_clear(app, monkeypatch, tmp_path, layout):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    tiles = [LaunchTile(f"Game {index}", f"game-{index}") for index in range(22)]
    window = GameStation([], recently_played_limit=20, recently_played_path=state_path, layout=layout)

    assert window.recently_played_heading.findChild(QLabel, "sectionHeading").text() == "Recently Played"
    assert window.clear_recently_played_button.findChild(QLabel, "tileTitle").text() == "Clear Recently Played"
    for tile in tiles:
        window._record_recently_played(tile)
    window._record_recently_played(tiles[5])

    expected = [tiles[5], *[tile for tile in reversed(tiles[2:]) if tile != tiles[5]]]
    assert window.recently_played == expected
    assert load_recently_played(state_path) == expected
    assert len(window.recently_played) == 20

    window._clear_recently_played()
    assert load_recently_played(state_path) == []
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
@pytest.mark.parametrize("with_favorites", [False, True])
@pytest.mark.parametrize("with_empty_list", [False, True])
def test_empty_recently_played_section_visibility(app, monkeypatch, tmp_path, layout, with_favorites, with_empty_list):
    from launcher import save_favorites

    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    tile = LaunchTile("Game", "game")
    if with_favorites:
        save_favorites(state_path, [tile])
    if with_empty_list:
        save_recently_played(state_path, [])
    window = GameStation([], recently_played_limit=20, recently_played_path=state_path, layout=layout)
    window.show()
    app.processEvents()
    assert not window.recently_played_heading.isVisible()
    assert window.recently_played_row_scroll is None
    assert window.favorites_heading.isVisible() == with_favorites

    window._record_recently_played(tile)
    app.processEvents()
    assert window.recently_played_heading.isVisible()
    assert window.recently_played_row_scroll.isVisible()
    if with_favorites:
        assert window.tile_row_headings[:2] == [window.favorites_heading, window.recently_played_heading]

    row_scroll = window.recently_played_row_scroll
    window._clear_recently_played()
    assert not window.recently_played_heading.isVisible()
    assert not row_scroll.isVisible()
    assert window.recently_played_row_scroll is None
    assert window.favorites_heading.isVisible() == with_favorites

    window._record_recently_played(tile)
    app.processEvents()
    assert window.recently_played_heading.isVisible()
    assert window.recently_played_row_scroll.isVisible()
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
@pytest.mark.parametrize("limit", [None, 0, -1])
def test_disabled_recently_played_stays_hidden_with_saved_history(app, monkeypatch, tmp_path, layout, limit):
    from launcher import save_favorites

    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    tile = LaunchTile("Game", "game")
    save_favorites(state_path, [tile])
    save_recently_played(state_path, [tile])
    options = {} if limit is None else {"recently_played_limit": limit}
    window = GameStation([], recently_played_path=state_path, layout=layout, **options)
    window.show()
    app.processEvents()
    assert window.favorites_heading.isVisible()
    assert window.recently_played_heading is None
    assert window.recently_played_row_scroll is None
    window._record_recently_played(tile)
    assert window.recently_played_heading is None
    assert load_recently_played(state_path) == [tile]
    window.close()


@pytest.mark.parametrize("limit", [1, 5, 25, 100])
def test_recently_played_limit_applies_to_loaded_and_new_history(app, monkeypatch, tmp_path, limit):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    tiles = [LaunchTile(f"Game {index}", f"game-{index}") for index in range(100)]
    save_recently_played(state_path, tiles, 100)
    window = GameStation([], recently_played_limit=limit, recently_played_path=state_path)
    assert window.recently_played == tiles[:limit]

    new_tile = LaunchTile("New game", "new-game")
    window._record_recently_played(new_tile)
    expected = [new_tile, *tiles[:limit - 1]]
    assert window.recently_played == expected
    assert load_recently_played(state_path, 100) == expected
    window.close()


@pytest.mark.parametrize("layout", ["horizontal", "vertical"])
@pytest.mark.parametrize("limit", [0, -1])
def test_disabled_recently_played_does_not_show_or_change_history(app, monkeypatch, tmp_path, layout, limit):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    state_path = tmp_path / "state.json"
    existing = LaunchTile("Existing", "game")
    save_recently_played(state_path, [existing])
    window = GameStation([], recently_played_limit=limit, recently_played_path=state_path, layout=layout)
    assert window.recently_played_heading is None
    window._record_recently_played(LaunchTile("New", "new-game"))
    assert load_recently_played(state_path) == [existing]
    window.close()


@pytest.mark.parametrize("width", [600, 1000, 1920])
def test_vertical_sections_are_visible_side_by_side(app, monkeypatch, tmp_path, width):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    sections = [
        TileSection(f"Section {section} with a very long heading that should wrap within its column", [LaunchTile(f"Game {index}", "game") for index in range(20)])
        for section in range(4)
    ]
    window = GameStation(sections, recently_played_path=tmp_path / "state.json", layout="vertical")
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
    window = GameStation(sections, recently_played_path=tmp_path / "state.json", layout=layout)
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
def test_focused_section_stays_positioned_when_history_changes(app, monkeypatch, tmp_path, layout):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    tile = LaunchTile("Game", "game")
    window = GameStation(
        [TileSection("Games", [tile])], recently_played_limit=20,
        recently_played_path=tmp_path / "state.json", layout=layout,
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
    window._record_recently_played(tile)
    assert_centered()
    window._clear_recently_played()
    assert_centered()
    QTest.keyClick(source, Qt.Key.Key_F)
    assert_centered()
    window.close()