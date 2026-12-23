import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from launcher import LaunchTile, TileSection, load_favorites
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
    from launcher import save_favorites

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