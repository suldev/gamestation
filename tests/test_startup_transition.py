import pytest
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QVideoFrame
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from main import (
    MOTDS, BootScreen, GameStation, LaunchTile, TileSection, VideoBackground,
    _StartupHandoff,
)


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def make_transition(app, monkeypatch, tmp_path, video=False):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    boot_screen = BootScreen()
    boot_screen.show()
    window = GameStation([], state_path=tmp_path / "state.json", boot_screen=boot_screen)
    assert boot_screen.message.text() == "Loading"
    if video:
        window.video_background = VideoBackground()
    handoff = _StartupHandoff(window, boot_screen)
    handoff.start()
    return window, boot_screen, handoff


def finish_transition(handoff):
    handoff.message_fade.setCurrentTime(500)
    handoff.motd_timer.start(1)
    QTest.qWait(500)


def test_loading_is_shown_while_laying_out_tiles(app, monkeypatch, tmp_path):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    boot_screen = BootScreen()
    boot_screen.show()
    layout_messages = []
    layout_tiles = GameStation._layout_tiles

    def check_layout(window):
        layout_messages.append(boot_screen.message.text())
        layout_tiles(window)

    monkeypatch.setattr(GameStation, "_layout_tiles", check_layout)
    section = TileSection("Games", [LaunchTile(f"Game {i}", "") for i in range(30)])
    window = GameStation([section], state_path=tmp_path / "state.json", boot_screen=boot_screen)
    assert layout_messages == ["Loading"]
    window.close()
    boot_screen.close()


def test_boot_stays_visible_until_main_window_paints(app, monkeypatch, tmp_path):
    window, boot_screen, handoff = make_transition(app, monkeypatch, tmp_path)
    assert boot_screen.isVisible()
    QTest.qWait(50)
    assert handoff.painted
    assert handoff.motd_started
    assert boot_screen.message.text() in MOTDS
    assert not handoff.transition_started
    handoff.message_fade.setCurrentTime(500)
    motd_image = boot_screen.grab().toImage()
    QTest.qWait(1900)
    assert boot_screen.isVisible()
    assert not handoff.transition_started
    QTest.qWait(200)
    assert handoff.transition_started
    assert not handoff.finished
    assert handoff.overlay.isVisible()
    assert handoff.overlay.pixmap().toImage() == motd_image
    animation = handoff.fade_animation
    handoff._finish()
    assert handoff.fade_animation is animation
    handoff.fade_animation.setCurrentTime(200)
    assert 0.0 < handoff.overlay.graphicsEffect().opacity() < 1.0
    QTest.qWait(450)
    assert handoff.finished
    assert handoff.overlay is None
    assert window.isVisible()
    assert not boot_screen.isVisible()
    assert window.focusWidget() is window.clear_favorites_button
    window.close()


def test_main_window_is_covered_before_show_and_during_alignment(app, monkeypatch, tmp_path):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    boot_screen = BootScreen()
    boot_screen.showFullScreen()
    app.processEvents()
    window = GameStation([], state_path=tmp_path / "state.json", boot_screen=boot_screen)
    window.video_background = VideoBackground()
    handoff = _StartupHandoff(window, boot_screen)
    show_full_screen = window.showFullScreen
    show_checks = []

    def show_with_cover():
        show_checks.append(
            not handoff.overlay.isHidden()
            and handoff.overlay.parentWidget() is window
            and handoff.effect.opacity() == 1.0
            and not handoff.overlay.pixmap().isNull()
        )
        show_full_screen()

    monkeypatch.setattr(window, "showFullScreen", show_with_cover)
    handoff.start()
    QTest.qWait(100)
    assert show_checks == [True]
    assert not handoff.transition_started
    assert handoff.overlay.isVisible()
    assert handoff.overlay.geometry() == window.rect()
    assert handoff.effect.opacity() == 1.0
    assert window.focusWidget() is window.clear_favorites_button
    heading = window.tile_row_headings[0]
    assert heading.mapTo(window.scroll_area.viewport(), heading.rect().topLeft()).y() == 42

    window.notification_overlay.raise_()
    screenshot = window.grab().toImage()
    cover = handoff.overlay.grab().toImage()
    for point in [(0, 0), (screenshot.width() // 2, screenshot.height() // 2),
                  (screenshot.width() - 1, screenshot.height() - 1)]:
        assert screenshot.pixel(*point) == cover.pixel(*point)
    handoff.timer.start(1)
    QTest.qWait(50)
    finish_transition(handoff)
    window.close()


def test_video_handoff_waits_for_valid_frame(app, monkeypatch, tmp_path):
    window, boot_screen, handoff = make_transition(app, monkeypatch, tmp_path, video=True)
    QTest.qWait(50)
    assert handoff.painted
    assert boot_screen.isVisible()
    assert boot_screen.message.text() == "Loading"
    assert not handoff.motd_started
    assert not handoff.finished

    image = QImage(16, 16, QImage.Format.Format_RGB32)
    image.fill(0xFF112233)
    window.video_background.sink.setVideoFrame(QVideoFrame(image))
    QTest.qWait(50)
    assert handoff.motd_started
    finish_transition(handoff)
    assert handoff.finished
    assert not boot_screen.isVisible()
    window.close()


def test_video_handoff_times_out_without_a_frame(app, monkeypatch, tmp_path):
    window, boot_screen, handoff = make_transition(app, monkeypatch, tmp_path, video=True)
    QTest.qWait(30)
    assert boot_screen.isVisible()
    handoff.timer.start(10)
    QTest.qWait(50)
    assert handoff.motd_started
    finish_transition(handoff)
    assert handoff.finished
    assert window.isVisible()
    assert not boot_screen.isVisible()
    window.close()


def test_video_timeout_does_not_skip_waiting_for_paint(app, monkeypatch, tmp_path):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    boot_screen = BootScreen()
    boot_screen.show()
    window = GameStation([], state_path=tmp_path / "state.json", boot_screen=boot_screen)
    window.video_background = VideoBackground()
    handoff = _StartupHandoff(window, boot_screen)
    handoff._video_timeout()
    QTest.qWait(50)
    assert not handoff.motd_started
    assert boot_screen.message.text() == "Loading"
    handoff.start()
    QTest.qWait(50)
    assert handoff.painted
    assert handoff.motd_started
    finish_transition(handoff)
    window.close()


def test_video_handoff_accepts_frame_received_before_showing_window(app, monkeypatch, tmp_path):
    monkeypatch.setattr(GameStation, "_start_controller_input", lambda self: None)
    boot_screen = BootScreen()
    boot_screen.show()
    window = GameStation([], state_path=tmp_path / "state.json", boot_screen=boot_screen)
    window.video_background = VideoBackground()
    image = QImage(16, 16, QImage.Format.Format_RGB32)
    image.fill(0xFF112233)
    window.video_background.sink.setVideoFrame(QVideoFrame(image))
    handoff = _StartupHandoff(window, boot_screen)
    handoff.start()
    QTest.qWait(50)
    assert handoff.motd_started
    finish_transition(handoff)
    assert handoff.finished
    assert not boot_screen.isVisible()
    window.close()