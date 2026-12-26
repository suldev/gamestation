from __future__ import annotations

VERSION = "0.2"

import argparse
import os
import random
from pathlib import Path
import shlex
import shutil
import sys
import time

from PySide6.QtCore import QEvent, QEventLoop, QObject, QPropertyAnimation, QRect, QSize, Qt, QProcess, QTimer, QUrl, QEasingCurve
from PySide6.QtGui import QFont, QFontMetrics, QImage, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink

from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedLayout,
    QVBoxLayout,
    QWidget,
)

from launcher import (
    VIDEO_SUFFIXES,
    LaunchTile,
    TileSection,
    add_play_time,
    cached_background_path,
    clear_recently_played,
    even_size,
    is_same_tile,
    load_background,
    load_favorites,
    load_layout,
    load_music,
    load_music_selection,
    load_play_times,
    load_recently_played,
    load_sections,
    load_show_recently_played,
    order_by_play_time,
    order_by_recently_played,
    parse_progress_seconds,
    probe_video_duration,
    probe_video_size,
    record_recently_played,
    rescale_video_arguments,
    save_favorites,
)

# Definitions
CONTROLLER_BINDTYPE_NONE = 0
CONTROLLER_BINDTYPE_BUTTON = 1
CONTROLLER_BINDTYPE_AXIS = 2
CONTROLLER_BINDTYPE_HAT = 3
CONTROLLER_AXIS_INVALID = -1
CONTROLLER_AXIS_LEFTX = 0
CONTROLLER_AXIS_LEFTY = 1
CONTROLLER_AXIS_RIGHTX = 2
CONTROLLER_AXIS_RIGHTY = 3
CONTROLLER_AXIS_TRIGGERLEFT = 4
CONTROLLER_AXIS_TRIGGERRIGHT = 5
CONTROLLER_AXIS_MAX = 6
CONTROLLER_BUTTON_INVALID = -1
CONTROLLER_BUTTON_A = 0
CONTROLLER_BUTTON_B = 1
CONTROLLER_BUTTON_X = 2
CONTROLLER_BUTTON_Y = 3
CONTROLLER_BUTTON_BACK = 4
CONTROLLER_BUTTON_GUIDE = 5
CONTROLLER_BUTTON_START = 6
CONTROLLER_BUTTON_LEFTSTICK = 7
CONTROLLER_BUTTON_RIGHTSTICK = 8
CONTROLLER_BUTTON_LEFTSHOULDER = 9
CONTROLLER_BUTTON_RIGHTSHOULDER = 10
CONTROLLER_BUTTON_DPAD_UP = 11
CONTROLLER_BUTTON_DPAD_DOWN = 12
CONTROLLER_BUTTON_DPAD_LEFT = 13
CONTROLLER_BUTTON_DPAD_RIGHT = 14
CONTROLLER_BUTTON_MAX = 15

MOTDS = [
    "Welcome.",
    "Welcome back.",
    "Check out the latest games in the library.",
    "Pick up where you left off.",
    "It's dangerous to go alone! Take a controller.",
    "Despite everything, it's still you.",
    "Ah shit, here we go again.",
    "Game on.",
    "Level up.",
    "Press start to begin your adventure.",
    "Don't die.",
    "Don't die of dysentery.",
    "The cake is a lie.",
    "All your base are belong to us.",
    "Hadouken!",
    "Press F to pay respects.",
    "Its-a me!",
    "Now do a barrel roll.",
    "Hey! Listen!",
    "You must construct additional pylons.",
    "Diggy diggy hole.",
    "Create your world; don't let others shape it for you.",
    "The toughest enemies teach you the most.",
    "Success comes from combining effort and creativity.",
    "Adventure awaits.",
    "Embrace the challenge.",
    "You're stronger when you work with others.",
    "May contain nuts.",
    "Put that cookie down!",
    "Under construction since 1868.",
    "Ride the pig!"
    
]

def cover_source_rect(image_size: QSize, target_size: QSize) -> QRect:
    """Centered crop of the image that fills the target while keeping aspect ratio."""
    scale = max(
        target_size.width() / image_size.width(),
        target_size.height() / image_size.height(),
    )
    width = min(image_size.width(), round(target_size.width() / scale))
    height = min(image_size.height(), round(target_size.height() / scale))
    return QRect(
        (image_size.width() - width) // 2,
        (image_size.height() - height) // 2,
        width,
        height,
    )


class VideoBackground(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.frame = QImage()
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self._frame_changed)

    def _frame_changed(self, frame: QVideoFrame) -> None:
        image = frame.toImage()
        if image.isNull():
            return
        self.frame = image
        self.update()

    def paintEvent(self, event) -> None:
        if self.frame.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(
            self.rect(), self.frame, cover_source_rect(self.frame.size(), self.size())
        )


class ImageBackground(QWidget):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self.pixmap = QPixmap(str(path))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event) -> None:
        if self.pixmap.isNull():
            return
        painter = QPainter(self)
        scaled = self.pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        x_offset = (scaled.width() - self.width()) // 2
        y_offset = (scaled.height() - self.height()) // 2
        painter.drawPixmap(-x_offset, -y_offset, scaled)


class BootScreen(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("bootScreen")
        self.setStyleSheet("QWidget#bootScreen { background: #101714; }")
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        center = QWidget(self)
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(4)
        center_layout.addStretch(1)
        self.title = QLabel("Gamestation")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setStyleSheet("color: Gainsboro; font-size: 48px;")
        center_layout.addWidget(self.title)
        self.message = QLabel("Building tiles ... 0%")
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setStyleSheet("color: Gainsboro; font-size: 32px;")
        center_layout.addWidget(self.message)
        center_layout.addStretch(1)
        layout.addWidget(center, 0, 0)
        self.version = QLabel("Version " + VERSION, self)
        self.version.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        self.version.setStyleSheet("color: Gray; font-size: 22px;")
        layout.addWidget(
            self.version,
            0,
            0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
        )
        self.total_tiles = 0
        self.created_tiles = 0

    def start_build(self, total_tiles: int) -> None:
        self.total_tiles = total_tiles
        self.created_tiles = 0
        self._show_progress()

    def tile_created(self) -> None:
        self.created_tiles += 1
        self._show_progress()

    def _show_progress(self) -> None:
        progress = (
            100 if self.total_tiles == 0
            else min(100, self.created_tiles * 100 // self.total_tiles)
        )
        self.message.setText(f"Building tiles ... {progress}%")
        QApplication.processEvents()

    def show_message(self, text: str) -> None:
        self.message.setText(text)
        QApplication.processEvents()
    
    def finalize(self) -> QPropertyAnimation:
        self.message.setText(random.choice(MOTDS))
        effect = QGraphicsOpacityEffect(self.message)
        self.message.setGraphicsEffect(effect)

        fade = QPropertyAnimation(effect, b"opacity", self.message)
        fade.setDuration(500)  # milliseconds
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.InOutQuad)
        fade.start()
        return fade

class _NotificationToast(QFrame):
    def __init__(self, message: str, level: str, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("notificationToast")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setMinimumWidth(800)
        self.setMaximumWidth(1920)
        self.setStyleSheet(
            "QFrame#notificationToast { background: #17211d; "
            "border: 1px solid #53645a; border-radius: 4px; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 11, 16, 11)
        label = QLabel(message)
        label.setObjectName("notificationText")
        label.setWordWrap(True)
        color = "#ffd84d" if level == "warning" else "#ff5b52"
        label.setStyleSheet(f"color: {color}; font-size: 16px;")
        layout.addWidget(label)

        opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(opacity)
        self.fade_animation = QPropertyAnimation(opacity, b"opacity", self)
        self.fade_animation.setDuration(1000)
        self.fade_animation.setStartValue(1.0)
        self.fade_animation.setEndValue(0.0)
        self.fade_animation.finished.connect(self.deleteLater)

        self.dismiss_timer = QTimer(self)
        self.dismiss_timer.setSingleShot(True)
        self.dismiss_timer.setInterval(3000)
        self.dismiss_timer.timeout.connect(self.fade_animation.start)
        self.dismiss_timer.start()


class GameStation(QMainWindow):
    def __init__(
        self,
        sections: list[TileSection],
        background: Path | None = None,
        state_path: Path | None = None,
        music: Path | None = None,
        boot_screen: BootScreen | None = None,
        music_tracks: list[Path] | None = None,
        music_loop: bool = True,
        layout: str = "horizontal",
        show_recently_played: str = "off",
    ) -> None:
        super().__init__()
        self.tile_layout = layout
        self.show_recently_played = show_recently_played
        self.setWindowTitle("GameStation")
        self.setObjectName("gameStation")
        self.game_process = QProcess(self)
        self.game_process.started.connect(self.showMaximized)
        self.game_process.finished.connect(self._restore_after_game)
        self.game_process.errorOccurred.connect(self._handle_process_error)
        self.return_focus_tile: QPushButton | None = None
        self.play_session: tuple[LaunchTile, float] | None = None

        background_layer: QWidget | None = None
        self.background_path = background
        if background is not None and background.suffix.lower() not in VIDEO_SUFFIXES:
            image_layer = ImageBackground(background)
            if image_layer.pixmap.isNull():
                raise ValueError(f"Unable to load background image: {background}")
            background_layer = image_layer

        self.music_player: QMediaPlayer | None = None
        self.music_audio_output: QAudioOutput | None = None
        self.music_path = music
        self.music_tracks = music_tracks or ([music] if music is not None else [])
        self.music_loop = music_loop
        self.music_track_index = 0
        self.music_paused_for_process = False
        if music is not None:
            self.music_audio_output = QAudioOutput(self)
            self.music_player = QMediaPlayer(self)
            self.music_player.setAudioOutput(self.music_audio_output)
            self.music_player.setLoops(QMediaPlayer.Loops.Infinite)
            self.music_player.mediaStatusChanged.connect(self._music_status_changed)
            self.music_player.errorOccurred.connect(
                lambda error, text: self._handle_media_error(error, text, "Music")
            )

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        if self.tile_layout == "vertical":
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("background: transparent; border: none;")
        scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.scroll_area = scroll
        content = QWidget()
        content.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        content_layout = QGridLayout(content) if self.tile_layout == "vertical" else QVBoxLayout(content)
        content_layout.setContentsMargins(56, 42, 56, 42)
        content_layout.setSpacing(38)
        if self.tile_layout == "vertical":
            content_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.content_layout = content_layout
        self.section_columns: dict[QWidget, int] = {}

        self.state_path = state_path or Path(__file__).with_name("state.json")
        self.favorites: list[LaunchTile] = []
        self.favorites_row_scroll: QScrollArea | None = None
        self.favorites_load_error: str | None = None
        try:
            self.favorites = load_favorites(self.state_path)
        except (OSError, ValueError) as error:
            self.favorites_load_error = f"Could not load favorites: {error}"
        recently_played: dict[str, list[LaunchTile]] = {}
        play_times: list[tuple[LaunchTile, float]] = []
        self.recently_played_load_errors: list[str] = []
        modes = {
            section.show_recently_played or self.show_recently_played
            for section in sections
            if section.tiles
        }
        if "latest" in modes:
            try:
                recently_played = load_recently_played(self.state_path)
            except (OSError, ValueError) as error:
                self.recently_played_load_errors.append(f"Could not load recently played: {error}")
        if "timed" in modes:
            try:
                play_times = load_play_times(self.state_path)
            except (OSError, ValueError) as error:
                self.recently_played_load_errors.append(f"Could not load play times: {error}")
        self.column_keys: dict[QPushButton, str] = {}
        self.column_modes: dict[QPushButton, str] = {}
        self.default_column_orders: list[list[QPushButton]] = []

        self.boot_screen = boot_screen
        if self.boot_screen is not None:
            total_tiles = sum(len(section.tiles) for section in sections)
            total_tiles += len(self.favorites) + 7
            self.boot_screen.start_build(total_tiles)

        self.tile_buttons: list[QPushButton] = []
        self.button_tiles: dict[QPushButton, LaunchTile] = {}
        self.tile_row_scrolls: list[QScrollArea] = []
        self.tile_rows: list[list[QPushButton]] = []
        self.tile_row_headings: list[QWidget] = []
        self.tile_row_separators: list[QFrame | None] = []
        self.last_selected_indexes: list[int] = []
        self.system_actions: dict[LaunchTile, str] = {}
        self.system_action_confirm_timer = QTimer(self)
        self.system_action_confirm_timer.setSingleShot(True)
        self.system_action_confirm_timer.timeout.connect(
            self._reset_system_action_confirmation
        )
        self.pending_system_action: str | None = None
        self.pending_system_button: QPushButton | None = None
        self.favorites_heading = self._section_heading("Favorites", len(self.favorites))
        self._add_section_heading(self.favorites_heading)
        if self.favorites:
            self._add_tile_row(self.favorites, insert_at=0, heading=self.favorites_heading)
        else:
            self.favorites_heading.hide()
        for section in sections:
            if not section.tiles:
                continue
            heading = self._section_heading(section.title, len(section.tiles))
            self._add_section_heading(heading)
            key = section.key or section.title
            buttons = self._add_tile_row(section.tiles, heading=heading)
            self.default_column_orders.append(list(buttons))
            self.column_keys.update((button, key) for button in buttons)
            mode = section.show_recently_played or self.show_recently_played
            self.column_modes.update((button, mode) for button in buttons)
            if mode == "timed":
                ordered = order_by_play_time(section.tiles, play_times)
                separator_count = sum(
                    1
                    for tile in ordered
                    if any(
                        is_same_tile(tile, played) and seconds > 0
                        for played, seconds in play_times
                    )
                )
                self._order_column(buttons, ordered, separator_count)
            elif mode == "latest":
                recent = recently_played.get(key, [])
                ordered = order_by_recently_played(section.tiles, recent)
                separator_count = sum(
                    1
                    for tile in ordered
                    if any(is_same_tile(tile, played) for played in recent)
                )
                self._order_column(buttons, ordered, separator_count)
            # Entering the row starts at its first tile, not the configured first one.
            self.last_selected_indexes[-1] = 0

        self.system_tiles = [
            LaunchTile("Music Off", ""),
            LaunchTile("Next tune", ""),
            LaunchTile("Clear Favorites", ""),
            LaunchTile("Reset Recently Played", ""),
            LaunchTile("Reload", ""),
            LaunchTile("Restart", "systemctl reboot"),
            LaunchTile("Poweroff", "systemctl poweroff"),
        ]
        self.system_actions = {
            self.system_tiles[0]: "musictoggle",
            self.system_tiles[1]: "nexttune",
            self.system_tiles[2]: "clear_favorites",
            self.system_tiles[3]: "reset_recently_played",
            self.system_tiles[4]: "reload",
            self.system_tiles[5]: "reboot",
            self.system_tiles[6]: "poweroff",
        }
        system_heading = self._section_heading("System", len(self.system_tiles))
        self._add_section_heading(system_heading)
        system_buttons = self._add_tile_row(self.system_tiles, heading=system_heading)
        if self.music_player is None:
            system_buttons[0].setEnabled(False)
            system_buttons[1].setEnabled(False)
        self.music_toggle_button = system_buttons[0]
        self.next_tune_button = system_buttons[1]
        self.clear_favorites_button = system_buttons[2]
        self.reset_recently_played_button = system_buttons[3]

        pending_warnings: list[str] = []
        if background is not None and background.suffix.lower() in VIDEO_SUFFIXES:
            background_layer = self._create_video_background(background, pending_warnings)
        self.video_background = background_layer if isinstance(background_layer, VideoBackground) else None
        if self.boot_screen is not None:
            self.boot_screen.show_message("Loading")

        if self.tile_layout == "horizontal":
            content_layout.addStretch(1)
        scroll.setWidget(content)
        content.installEventFilter(self)
        central_widget = QWidget()
        stacked_layout = QStackedLayout(central_widget)
        stacked_layout.setStackingMode(QStackedLayout.StackingMode.StackAll)
        if background_layer is not None:
            stacked_layout.addWidget(background_layer)
        stacked_layout.addWidget(scroll)
        stacked_layout.setCurrentWidget(scroll)
        self.setCentralWidget(central_widget)
        self.notification_overlay = QWidget(central_widget)
        self.notification_overlay.setObjectName("notificationOverlay")
        self.notification_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.notification_overlay.setStyleSheet("background: transparent;")
        self.notification_layout = QVBoxLayout(self.notification_overlay)
        self.notification_layout.setContentsMargins(24, 24, 30, 30)
        self.notification_layout.setSpacing(10)
        self.notification_layout.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight
        )
        self.notification_queue: list[tuple[str, str]] = []
        self.notification_timer = QTimer(self)
        self.notification_timer.setSingleShot(True)
        self.notification_timer.setInterval(1500)
        self.notification_timer.timeout.connect(self._show_next_notification)
        self.setStyleSheet("""
            QMainWindow, QWidget#gameStation { background: #101714; }
            QLabel#sectionHeading { color: Gainsboro; font-size: 24px; font-weight: 700; }
            QLabel#sectionCount { color: #9aaca1; font-size: 14px; }
            QPushButton#gameTile {
                background: black; border: 2px solid Gainsboro;
                border-radius: 6px; padding: 0;
            }
            QPushButton#gameTile:hover,
            QPushButton#gameTile:focus { border: 2px solid #739bd0; }
            QFrame#recentlyPlayedSeparator { background: #9aaca1; }
            QWidget#tileArtwork { background: black; }
            QLabel#tileTitle {
                background: black; color: Gainsboro;
                font-weight: 600;
            }
        """)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.close)
        self._layout_tiles()
        self._start_controller_input()
        for section in sections:
            for warning in section.warnings:
                self.notify_warning(warning)
        if self.favorites_load_error is not None:
            self.notify_warning(self.favorites_load_error)
        for message in self.recently_played_load_errors:
            self.notify_warning(message)
        for warning in pending_warnings:
            self.notify_warning(warning)

    def _create_video_background(self, source: Path, warnings: list[str]) -> VideoBackground:
        if self.boot_screen is not None:
            self.boot_screen.show_message("Reticulating splines...")
        self.background_path = self._rescale_background_video(source, warnings)

        video_layer = VideoBackground()
        audio_output = QAudioOutput(self)
        audio_output.setMuted(True)
        self.video_player = QMediaPlayer(self)
        self.video_player.setAudioOutput(audio_output)
        self.video_player.setVideoSink(video_layer.sink)
        self.video_player.setLoops(QMediaPlayer.Loops.Infinite)
        self.video_player.errorOccurred.connect(
            lambda error, text: self._handle_media_error(error, text, "Background video")
        )
        self.video_player.setSource(QUrl.fromLocalFile(str(self.background_path)))
        self.video_player.play()
        self.background_audio = audio_output
        return video_layer

    def _rescale_background_video(self, source: Path, warnings: list[str]) -> Path:
        """Return a screen-sized copy of the video in the cache, or the source on any failure."""
        screen = QApplication.primaryScreen()
        ratio = screen.devicePixelRatio()
        target = even_size(
            round(screen.size().width() * ratio), round(screen.size().height() * ratio)
        )
        if probe_video_size(source) == target:
            return source

        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            warnings.append("ffmpeg not found; using the background video at its original size")
            return source
        destination = cached_background_path()
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            warnings.append(f"Could not create video cache: {error}")
            return source

        process = QProcess(self)
        duration = probe_video_duration(source)

        def reticulate_splines() -> None:
            while process.canReadLine():
                seconds = parse_progress_seconds(bytes(process.readLine()).decode(errors="replace"))
                if seconds is not None and duration is not None and self.boot_screen is not None:
                    percent = min(100, int(seconds * 100 / duration))
                    self.boot_screen.show_message(f"Reticulating splines... {percent}%")

        process.readyReadStandardOutput.connect(reticulate_splines)
        loop = QEventLoop()
        process.finished.connect(loop.quit)
        process.errorOccurred.connect(loop.quit)
        process.start(ffmpeg, rescale_video_arguments(source, destination, target))
        # A start failure emits errorOccurred before the loop runs, so only wait while running.
        if process.state() != QProcess.ProcessState.NotRunning:
            if duration is not None and self.boot_screen is not None:
                self.boot_screen.show_message("Reticulating splines... 0%")
            loop.exec()
        succeeded = (
            process.exitStatus() == QProcess.ExitStatus.NormalExit
            and process.exitCode() == 0
            and destination.is_file()
        )
        if not succeeded:
            output = bytes(process.readAllStandardError()).decode(errors="replace").strip()
            destination.unlink(missing_ok=True)
            warnings.append(f"Could not rescale background video: {output or process.errorString()}")
            return source
        return destination

    def _start_controller_input(self) -> None:
        try:
            import pygame
            from pygame._sdl2 import controller
        except ImportError as error:
            self.notify_warning(f"Game controller input unavailable: {error}")
            return

        try:
            pygame.display.init()
            controller.init()
        except pygame.error as error:
            self.notify_warning(f"Game controller input unavailable: {error}")
            return

        self._pygame = pygame
        self._controller_api = controller
        self._controllers = []
        self._controller_direction = None
        self._controller_repeat_at = 0.0
        self._controller_left_bumper = False
        self._controller_right_bumper = False
        self._controller_left_trigger = False
        self._controller_right_trigger = False
        self._controller_activate = False
        self._controller_favorite = False
        self._refresh_controllers()
        self.controller_timer = QTimer(self)
        self.controller_timer.setInterval(20)
        self.controller_timer.timeout.connect(self._poll_controller)
        self.controller_timer.start()

    def _refresh_controllers(self) -> None:
        for gamepad in self._controllers:
            gamepad.quit()
        self._controllers = [
            self._controller_api.Controller(index)
            for index in range(self._controller_api.get_count())
            if self._controller_api.is_controller(index)
        ]

    def _poll_controller(self) -> None:
        pygame = self._pygame
        controller = self._controller_api
        pygame.event.pump()
        events = pygame.event.get()
        if any(
            event.type in (
                pygame.CONTROLLERDEVICEADDED,
                pygame.CONTROLLERDEVICEREMOVED,
            )
            for event in events
        ) or len(self._controllers) != sum(
            controller.is_controller(index)
            for index in range(controller.get_count())
        ) or any(not gamepad.attached() for gamepad in self._controllers):
            self._refresh_controllers()

        if not self._controllers:
            return
        gamepad = self._controllers[0]
        direction = self._controller_direction_for(gamepad, controller)
        now = time.monotonic()
        if direction is None:
            self._controller_direction = None
        elif direction != self._controller_direction:
            self._move_focused_tile(direction)
            self._controller_direction = direction
            self._controller_repeat_at = now + 0.35
        elif now >= self._controller_repeat_at:
            self._move_focused_tile(direction)
            self._controller_repeat_at = now + 0.14

        left_bumper = gamepad.get_button(CONTROLLER_BUTTON_LEFTSHOULDER)
        right_bumper = gamepad.get_button(CONTROLLER_BUTTON_RIGHTSHOULDER)
        if left_bumper and not self._controller_left_bumper:
            self._page_focused_tile(Qt.Key.Key_PageUp)
        if right_bumper and not self._controller_right_bumper:
            self._page_focused_tile(Qt.Key.Key_PageDown)
        self._controller_left_bumper = left_bumper
        self._controller_right_bumper = right_bumper

        left_trigger_axis = getattr(controller, "CONTROLLER_AXIS_TRIGGERLEFT", CONTROLLER_AXIS_TRIGGERLEFT)
        right_trigger_axis = getattr(controller, "CONTROLLER_AXIS_TRIGGERRIGHT", CONTROLLER_AXIS_TRIGGERRIGHT)
        left_trigger = gamepad.get_axis(left_trigger_axis) / 32768 > 0.55
        right_trigger = gamepad.get_axis(right_trigger_axis) / 32768 > 0.55
        if left_trigger and not self._controller_left_trigger:
            self._confirm_system_action("musictoggle", self.music_toggle_button)
        if right_trigger and not self._controller_right_trigger:
            self.next_music_track()
        self._controller_left_trigger = left_trigger
        self._controller_right_trigger = right_trigger

        activate = gamepad.get_button(CONTROLLER_BUTTON_A)
        if activate and not self._controller_activate:
            focused = self._focused_tile()
            if focused is not None:
                focused.click()
        self._controller_activate = activate
        favorite = gamepad.get_button(CONTROLLER_BUTTON_X)
        if favorite and not self._controller_favorite:
            self._toggle_focused_favorite()
        self._controller_favorite = favorite

    @staticmethod
    def _controller_direction_for(gamepad, controller) -> Qt.Key | None:
        dpad_directions = (
            (getattr(controller, "CONTROLLER_BUTTON_DPAD_LEFT", CONTROLLER_BUTTON_DPAD_LEFT), Qt.Key.Key_Left),
            (getattr(controller, "CONTROLLER_BUTTON_DPAD_RIGHT", CONTROLLER_BUTTON_DPAD_RIGHT), Qt.Key.Key_Right),
            (getattr(controller, "CONTROLLER_BUTTON_DPAD_UP", CONTROLLER_BUTTON_DPAD_UP), Qt.Key.Key_Up),
            (getattr(controller, "CONTROLLER_BUTTON_DPAD_DOWN", CONTROLLER_BUTTON_DPAD_DOWN), Qt.Key.Key_Down),
        )
        for button, direction in dpad_directions:
            if gamepad.get_button(button):
                return direction

        horizontal = gamepad.get_axis(
            getattr(controller, "CONTROLLER_AXIS_LEFTX", CONTROLLER_AXIS_LEFTX)
        ) / 32768
        vertical = gamepad.get_axis(
            getattr(controller, "CONTROLLER_AXIS_LEFTY", CONTROLLER_AXIS_LEFTY)
        ) / 32768
        if max(abs(horizontal), abs(vertical)) < 0.55:
            return None
        if abs(horizontal) > abs(vertical):
            return Qt.Key.Key_Right if horizontal > 0 else Qt.Key.Key_Left
        return Qt.Key.Key_Down if vertical > 0 else Qt.Key.Key_Up

    def _focused_tile(self) -> QPushButton | None:
        focused = self.focusWidget()
        if isinstance(focused, QPushButton) and focused in self.tile_buttons:
            return focused
        return next((button for button in self.tile_buttons if button.isEnabled()), None)

    def _move_focused_tile(self, direction: Qt.Key) -> None:
        focused = self._focused_tile()
        if focused is not None:
            self._navigate_tile(focused, direction)

    def _page_focused_tile(self, direction: Qt.Key) -> None:
        focused = self._focused_tile()
        if focused is not None:
            self._page_tile(focused, direction)

    def closeEvent(self, event) -> None:
        if hasattr(self, "controller_timer"):
            self.controller_timer.stop()
            for gamepad in self._controllers:
                gamepad.quit()
            self._controller_api.quit()
            self._pygame.quit()
        super().closeEvent(event)

    def _add_section_heading(self, heading: QWidget) -> None:
        if self.tile_layout == "vertical":
            column = len(self.section_columns)
            self.section_columns[heading] = column
            self.content_layout.addWidget(heading, 0, column)
        else:
            self.content_layout.addWidget(heading)

    def _add_tile_row(
        self,
        tiles: list[LaunchTile],
        heading: QWidget,
        insert_at: int | None = None,
    ) -> list[QPushButton]:
        row_scroll = QScrollArea()
        row_scroll.setWidgetResizable(False)
        row_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        row_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        row_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        row_scroll.setStyleSheet("background: transparent; border: none;")
        row_scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        row_host = QWidget()
        row_layout = QVBoxLayout(row_host) if self.tile_layout == "vertical" else QHBoxLayout(row_host)
        row_layout.setContentsMargins(0, 0, 0, 0)
        buttons: list[QPushButton] = []
        for tile in tiles:
            button = self._tile_button(tile)
            button.installEventFilter(self)
            row_layout.addWidget(button)
            buttons.append(button)
            if self.boot_screen is not None:
                self.boot_screen.tile_created()
        row_scroll.setWidget(row_host)

        if self.tile_layout == "vertical":
            self.content_layout.addWidget(row_scroll, 1, self.section_columns[heading])
        elif insert_at is None:
            self.content_layout.addWidget(row_scroll)
        else:
            self.content_layout.insertWidget(self.content_layout.indexOf(heading) + 1, row_scroll)

        if insert_at is None:
            self.tile_row_scrolls.append(row_scroll)
            self.tile_rows.append(buttons)
            self.tile_row_headings.append(heading)
            self.tile_row_separators.append(None)
            self.last_selected_indexes.append(0)
        else:
            row_index = 0
            self.tile_row_scrolls.insert(row_index, row_scroll)
            self.tile_rows.insert(row_index, buttons)
            self.tile_row_headings.insert(row_index, heading)
            self.tile_row_separators.insert(row_index, None)
            self.last_selected_indexes.insert(row_index, 0)
            self.favorites_row_scroll = row_scroll
        if insert_at is None:
            self.tile_buttons.extend(buttons)
        else:
            button_index = sum(len(row) for row in self.tile_rows[:row_index])
            self.tile_buttons[button_index:button_index] = buttons
        return buttons

    def _reorder_row(self, ordered: list[QPushButton]) -> None:
        row_index = next(index for index, row in enumerate(self.tile_rows) if ordered[0] in row)
        row = self.tile_rows[row_index]
        separator = self.tile_row_separators[row_index]
        if separator is not None:
            separator.parentWidget().layout().removeWidget(separator)
            separator.setParent(None)
            separator.deleteLater()
            self.tile_row_separators[row_index] = None
        if row == ordered:
            return
        selected = row[self.last_selected_indexes[row_index]]
        start = self.tile_buttons.index(row[0])
        row_layout = row[0].parentWidget().layout()
        for index, button in enumerate(ordered):
            row_layout.removeWidget(button)
            row_layout.insertWidget(index, button)
        row[:] = ordered
        self.tile_buttons[start:start + len(row)] = ordered
        self.last_selected_indexes[row_index] = row.index(selected)
        row_layout.activate()

    def _set_row_separator(self, row_index: int, prefix_count: int) -> None:
        if prefix_count <= 0 or prefix_count >= len(self.tile_rows[row_index]):
            return

        row_layout = self.tile_rows[row_index][0].parentWidget().layout()
        separator = QFrame()
        separator.setObjectName("recentlyPlayedSeparator")
        separator.setFrameShape(
            QFrame.Shape.VLine
            if self.tile_layout == "horizontal"
            else QFrame.Shape.HLine
        )
        separator.setFrameShadow(QFrame.Shadow.Plain)
        separator.setLineWidth(2)
        separator.setMidLineWidth(0)
        row_layout.insertWidget(prefix_count, separator)
        self.tile_row_separators[row_index] = separator
        self._layout_row_separator(row_index)

    def _layout_row_separator(self, row_index: int) -> None:
        separator = self.tile_row_separators[row_index]
        if separator is None:
            return
        if self.tile_layout == "horizontal":
            separator.setFixedSize(2, max(1, round(self.width() * 0.10) * 2))
        else:
            panel_width = max(1, min(480, round((self.width() - 112) * 0.44)))
            separator.setFixedSize(panel_width, 2)

    def _order_column(
        self,
        buttons: list[QPushButton],
        ordered: list[LaunchTile],
        separator_count: int = 0,
    ) -> None:
        # Match by identity: duplicate config entries compare equal.
        buttons_by_tile = {id(self.button_tiles[button]): button for button in buttons}
        self._reorder_row([buttons_by_tile[id(tile)] for tile in ordered])
        if separator_count > 0:
            row_index = next(
                index for index, row in enumerate(self.tile_rows) if buttons[0] in row
            )
            self._set_row_separator(row_index, separator_count)

    def _finish_play_session(self) -> None:
        if self.play_session is None:
            return
        tile, started_at = self.play_session
        self.play_session = None
        try:
            add_play_time(self.state_path, tile, time.monotonic() - started_at)
            play_times = load_play_times(self.state_path)
        except (OSError, ValueError) as error:
            self.notify_warning(f"Could not save play time: {error}")
            return
        for buttons in self.default_column_orders:
            if self.column_modes[buttons[0]] != "timed":
                continue
            tiles = [self.button_tiles[button] for button in buttons]
            ordered = order_by_play_time(tiles, play_times)
            separator_count = sum(
                1
                for tile in ordered
                if any(
                    is_same_tile(tile, played) and seconds > 0
                    for played, seconds in play_times
                )
            )
            self._order_column(buttons, ordered, separator_count)

    def _is_timed(self, tile: LaunchTile) -> bool:
        # A game in any timed column counts, wherever it was launched from.
        modes = {
            mode
            for button, mode in self.column_modes.items()
            if is_same_tile(self.button_tiles[button], tile)
        }
        # A favorite that is no longer in any column follows the general setting.
        return "timed" in modes if modes else self.show_recently_played == "timed"

    def _move_to_first_in_column(self, tile: LaunchTile, button: QPushButton) -> None:
        try:
            record_recently_played(self.state_path, self.column_keys[button], tile)
        except (OSError, ValueError) as error:
            self.notify_warning(f"Could not save recently played: {error}")
            return
        row_index = next(index for index, row in enumerate(self.tile_rows) if button in row)
        row = self.tile_rows[row_index]
        self._reorder_row([button, *(other for other in row if other is not button)])
        self.last_selected_indexes[row_index] = 0
        if self.column_modes[button] == "latest":
            self._set_row_separator(row_index, 1)
        row_scroll = self.tile_row_scrolls[row_index]
        row_scroll.horizontalScrollBar().setValue(0)
        row_scroll.verticalScrollBar().setValue(0)

    def _toggle_focused_favorite(self) -> None:
        focused = self.focusWidget()
        tile = self.button_tiles.get(focused)
        if tile is None or tile in self.system_actions:
            return
        updated = [favorite for favorite in self.favorites if favorite != tile]
        if len(updated) == len(self.favorites):
            updated.append(tile)
        try:
            save_favorites(self.state_path, updated)
        except (OSError, ValueError) as error:
            self.notify_warning(f"Could not save favorites: {error}")
            return
        was_in_favorites = self.favorites_row_scroll is not None and focused in self.tile_rows[
            self.tile_row_scrolls.index(self.favorites_row_scroll)
        ]
        self.favorites = updated
        self._refresh_favorites()
        if was_in_favorites:
            replacement = next(
                (button for button in self.tile_buttons if button.isEnabled() and self.button_tiles.get(button) == tile),
                next((button for button in self.tile_buttons if button.isEnabled()), None),
            )
            if replacement is not None:
                replacement.setFocus(Qt.FocusReason.OtherFocusReason)

    def _refresh_favorites(self) -> None:
        if self.favorites_row_scroll is not None:
            row_index = self.tile_row_scrolls.index(self.favorites_row_scroll)
            row_scroll = self.tile_row_scrolls.pop(row_index)
            buttons = self.tile_rows.pop(row_index)
            self.tile_row_headings.pop(row_index)
            self.tile_row_separators.pop(row_index)
            self.last_selected_indexes.pop(row_index)
            self.content_layout.removeWidget(row_scroll)
            for button in buttons:
                self.tile_buttons.remove(button)
                self.button_tiles.pop(button, None)
            row_scroll.deleteLater()
            self.favorites_row_scroll = None
        count_label = self.favorites_heading.findChild(QLabel, "sectionCount")
        count = len(self.favorites)
        count_label.setText(f"{count} {('title' if count == 1 else 'titles')}")
        self.favorites_heading.setVisible(bool(self.favorites))
        if self.favorites:
            self._add_tile_row(self.favorites, insert_at=0, heading=self.favorites_heading)
        self._layout_tiles()

    def notify(self, message: str, level: str = "warning") -> None:
        print(f"[{level}] {message}")
        self.notification_queue.append((message, level))
        if not self.notification_timer.isActive():
            self.notification_timer.start()

    def _show_next_notification(self) -> None:
        if not self.notification_queue:
            return
        message, level = self.notification_queue.pop(0)
        toast = _NotificationToast(message, level, self.notification_overlay)
        self.notification_layout.addWidget(toast, 0, Qt.AlignmentFlag.AlignRight)
        self.notification_overlay.setGeometry(self.centralWidget().rect())
        self.notification_overlay.raise_()
        toast.show()
        if self.notification_queue:
            self.notification_timer.start()

    def notify_warning(self, message: str) -> None:
        self.notify(message, "warning")

    def notify_error(self, message: str) -> None:
        self.notify(message, "error")

    def _set_tile_title(self, button: QPushButton, text: str) -> None:
        title = button.findChild(QLabel, "tileTitle")
        if title is None:
            return
        title.setText(text)
        self._layout_tiles()

    def _reset_system_action_confirmation(self) -> None:
        if self.pending_system_action is None:
            return
        original_title = {
            "clear_favorites": "Clear Favorites",
            "reset_recently_played": "Reset Recently Played",
            "reload": "Reload",
            "reboot": "Restart",
            "poweroff": "Power Off",
        }.get(self.pending_system_action)
        if original_title is not None and self.pending_system_button is not None:
            self._set_tile_title(self.pending_system_button, original_title)
        self.pending_system_action = None
        self.pending_system_button = None

    def start_music(self) -> None:
        if self.music_player is None or not self.music_tracks:
            return
        self.music_track_index = 0
        self.music_path = self.music_tracks[0]
        self.music_player.setSource(QUrl.fromLocalFile(str(self.music_path)))
        self.music_player.play()

    def next_music_track(self) -> None:
        if self.music_player is None or not self.music_tracks:
            return

        if not self.music_loop:
            self.music_track_index = (self.music_track_index + 1) % len(self.music_tracks)
            self.music_path = self.music_tracks[self.music_track_index]
            self.music_player.setSource(QUrl.fromLocalFile(str(self.music_path)))

        if self.music_loop:
            self.music_player.setPosition(0)
            self.music_player.play()
        else:
            self.music_player.play()

    def _music_status_changed(self, status: QMediaPlayer.MediaStatus) -> None:
        if status != QMediaPlayer.MediaStatus.EndOfMedia or self.music_loop:
            return
        if not self.music_tracks:
            return
        self.music_track_index = (self.music_track_index + 1) % len(self.music_tracks)
        self.music_path = self.music_tracks[self.music_track_index]
        self.music_player.setSource(QUrl.fromLocalFile(str(self.music_path)))
        self.music_player.play()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_tiles()
        QTimer.singleShot(0, self._center_focused_section)
        if hasattr(self, "notification_overlay"):
            self.notification_overlay.setGeometry(self.centralWidget().rect())

    def _layout_tiles(self) -> None:
        if self.tile_layout == "vertical":
            panel_width = max(1, min(480, round((self.width() - 112) * 0.44)))
            panel_height = 64
            gap = 8
            side_margin = max(56, self.width() // 2)
            self.content_layout.setContentsMargins(side_margin, 42, side_margin, 42)
            for heading in self.section_columns:
                heading.setFixedWidth(panel_width)
                title = heading.findChild(QLabel, "sectionHeading")
                if title is not None:
                    title.setWordWrap(True)
            heading_height = max(
                (max(heading.layout().heightForWidth(panel_width), heading.sizeHint().height())
                 for heading in self.section_columns),
                default=0,
            )
            margins = self.content_layout.contentsMargins()
            list_height = max(
                panel_height,
                self.height() - margins.top() - margins.bottom()
                - self.content_layout.spacing() - heading_height,
            )
            for row_scroll, buttons in zip(self.tile_row_scrolls, self.tile_rows):
                row_layout = buttons[0].parentWidget().layout()
                row_layout.setSpacing(gap)
                for button in buttons:
                    button.setFixedSize(panel_width, panel_height)
                    title = button.findChild(QLabel, "tileTitle")
                    if title is not None:
                        self._fit_tile_title(title, panel_width - 20, panel_height - 20)
                row_scroll.widget().setFixedSize(
                    panel_width, len(buttons) * panel_height + (len(buttons) - 1) * gap
                )
                row_scroll.setFixedWidth(panel_width)
                row_scroll.setFixedHeight(list_height)
            for row_index in range(len(self.tile_row_separators)):
                self._layout_row_separator(row_index)
            QTimer.singleShot(0, self._center_focused_section)
            return

        self.content_layout.setContentsMargins(56, 42, 56, max(42, self.height()))
        panel_width = max(1, round(self.width() * 0.10))
        panel_height = panel_width * 2
        gap = max(1, round(self.width() * 0.02))

        for row_scroll, buttons in zip(self.tile_row_scrolls, self.tile_rows):
            row_layout = buttons[0].parentWidget().layout()
            row_layout.setSpacing(gap)
            for button in buttons:
                button.setFixedSize(panel_width, panel_height)
                title = button.findChild(QLabel, "tileTitle")
                if title is not None:
                    self._fit_tile_title(title, panel_width - 12, panel_height // 5 - 8)
            row_host = row_scroll.widget()
            row_host.setFixedSize(
                len(buttons) * panel_width + (len(buttons) - 1) * gap,
                panel_height,
            )
            scrollbar_height = row_scroll.horizontalScrollBar().sizeHint().height()
            row_scroll.setFixedHeight(panel_height + scrollbar_height + 2)
        for row_index in range(len(self.tile_row_separators)):
            self._layout_row_separator(row_index)
        QTimer.singleShot(0, self._center_focused_section)

    @staticmethod
    def _fit_tile_title(title: QLabel, width: int, height: int) -> None:
        font = title.font()
        font.setWeight(QFont.Weight.DemiBold)
        for pixel_size in range(17, 6, -1):
            font.setPixelSize(pixel_size)
            metrics = QFontMetrics(font)
            bounds = metrics.boundingRect(
                QRect(0, 0, max(1, width), max(1, height)),
                Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignCenter,
                title.text(),
            )
            longest_word_width = max(
                (metrics.horizontalAdvance(word) for word in title.text().split()),
                default=0,
            )
            if bounds.height() <= height and longest_word_width <= width:
                title.setFont(font)
                return
        title.setFont(font)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.scroll_area.widget() and event.type() == QEvent.Type.LayoutRequest:
            QTimer.singleShot(0, self._center_focused_section)
        if event.type() == QEvent.Type.FocusIn and isinstance(watched, QPushButton):
            for row_index, row in enumerate(self.tile_rows):
                if watched in row:
                    self.last_selected_indexes[row_index] = row.index(watched)
                    QTimer.singleShot(0, self._center_focused_section)
                    break
        if event.type() == QEvent.Type.KeyPress and isinstance(watched, QPushButton):
            key = event.key()
            if key == Qt.Key.Key_F and not event.isAutoRepeat():
                self._toggle_focused_favorite()
                return True
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
                self._navigate_tile(watched, key)
                return True
            if key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown):
                self._page_tile(watched, key)
                return True
        return super().eventFilter(watched, event)

    def _page_tile(self, current: QPushButton, key: Qt.Key) -> None:
        for row_index, row in enumerate(self.tile_rows):
            if current not in row:
                continue

            row_scroll = self.tile_row_scrolls[row_index]
            enabled_buttons = [button for button in row if button.isEnabled()]
            if not enabled_buttons:
                return
            direction = -1 if key == Qt.Key.Key_PageUp else 1
            if self.tile_layout == "vertical":
                page_height = row_scroll.viewport().height()
                destination_y = current.geometry().center().y() + direction * page_height
                target = min(
                    enabled_buttons,
                    key=lambda button: abs(button.geometry().center().y() - destination_y),
                )
                target.setFocus(Qt.FocusReason.OtherFocusReason)
                self.last_selected_indexes[row_index] = row.index(target)
                row_scroll.ensureWidgetVisible(target)
                return
            page_width = row_scroll.viewport().width()
            scrollbar = row_scroll.horizontalScrollBar()
            scrollbar.setValue(scrollbar.value() + direction * page_width)

            destination_x = current.geometry().center().x() + direction * page_width
            target = min(
                enabled_buttons,
                key=lambda button: abs(button.geometry().center().x() - destination_x),
            )
            target.setFocus(Qt.FocusReason.OtherFocusReason)
            self.last_selected_indexes[row_index] = row.index(target)
            row_scroll.ensureWidgetVisible(target)
            self.scroll_area.ensureWidgetVisible(target)
            return

    def _navigate_tile(self, current: QPushButton, key: Qt.Key) -> None:
        for row_index, row in enumerate(self.tile_rows):
            if current not in row:
                continue

            column_index = row.index(current)
            if self.tile_layout == "vertical":
                if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                    offset = -1 if key == Qt.Key.Key_Up else 1
                    target_row_index = row_index
                    target = next(
                        row[(column_index + offset * step) % len(row)]
                        for step in range(1, len(row) + 1)
                        if row[(column_index + offset * step) % len(row)].isEnabled()
                    )
                else:
                    offset = -1 if key == Qt.Key.Key_Left else 1
                    target_row_index = (row_index + offset) % len(self.tile_rows)
                    target_row = self.tile_rows[target_row_index]
                    target = target_row[self.last_selected_indexes[target_row_index]]
            elif key == Qt.Key.Key_Left:
                target_row_index = row_index
                target = next(
                    row[(column_index - step) % len(row)]
                    for step in range(1, len(row) + 1)
                    if row[(column_index - step) % len(row)].isEnabled()
                )
            elif key == Qt.Key.Key_Right:
                target_row_index = row_index
                target = next(
                    row[(column_index + step) % len(row)]
                    for step in range(1, len(row) + 1)
                    if row[(column_index + step) % len(row)].isEnabled()
                )
            else:
                row_offset = -1 if key == Qt.Key.Key_Up else 1
                target_row_index = (row_index + row_offset) % len(self.tile_rows)
                target_row = self.tile_rows[target_row_index]
                target = target_row[self.last_selected_indexes[target_row_index]]

            if not target.isEnabled():
                target = next((button for button in self.tile_rows[target_row_index] if button.isEnabled()), current)
                if target is current:
                    return
            target.setFocus(Qt.FocusReason.OtherFocusReason)
            self.tile_row_scrolls[target_row_index].ensureWidgetVisible(target)
            return

    def _center_focused_section(self) -> None:
        focused = self.focusWidget()
        row_index = next((index for index, row in enumerate(self.tile_rows) if focused in row), None)
        if row_index is None:
            return
        content = self.scroll_area.widget()
        content.setMinimumSize(self.content_layout.minimumSize())
        self.content_layout.activate()
        heading = self.tile_row_headings[row_index]
        if heading is None:
            return
        row_scroll = self.tile_row_scrolls[row_index]
        viewport = self.scroll_area.viewport()
        if self.tile_layout == "vertical":
            center = row_scroll.x() + row_scroll.width() // 2
            self.scroll_area.horizontalScrollBar().setValue(center - viewport.width() // 2)
            return
        top_margin = self.content_layout.contentsMargins().top()
        self.scroll_area.verticalScrollBar().setValue(heading.y() - top_margin)

    @staticmethod
    def _section_heading(title: str, count: int) -> QWidget:
        row = QWidget()
        layout = QVBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        heading = QLabel(title)
        heading.setObjectName("sectionHeading")
        count_label = QLabel(f"{count} {('title' if count == 1 else 'titles')}")
        count_label.setObjectName("sectionCount")
        layout.addWidget(heading)
        layout.addWidget(count_label)
        return row

    def _tile_button(self, tile: LaunchTile) -> QPushButton:
        button = QPushButton()
        self.button_tiles[button] = tile
        button.setObjectName("gameTile")
        button.setStyleSheet("""
            QPushButton#gameTile {
                background: black; border: 2px solid Gainsboro;
                border-radius: 6px; padding: 0;
            }
            QPushButton#gameTile:hover,
            QPushButton#gameTile:focus { border: 2px solid #739bd0; }
            QPushButton#gameTile[systemTile="true"]:focus { border: 2px solid red; }
        """)
        if tile in self.system_actions:
            button.setProperty("systemTile", "true")
        button.setToolTip(str(tile.game) if tile.game else tile.command)
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(button)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(0)
        artwork = QWidget()
        artwork.setObjectName("tileArtwork")
        artwork.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        if self.tile_layout == "vertical":
            artwork.hide()
        title = QLabel(tile.title)
        title.setObjectName("tileTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(artwork, 4)
        layout.addWidget(title, 1)
        button.clicked.connect(
            lambda checked=False, selected_tile=tile, source_button=button:
            self._launch(selected_tile, source_button)
        )
        return button

    def _launch(self, tile: LaunchTile, source_button: QPushButton | None = None) -> None:
        if self.game_process.state() != QProcess.ProcessState.NotRunning:
            return
        system_action = self.system_actions.get(tile)
        if system_action is not None:
            self._confirm_system_action(system_action, source_button)
            return
        if self.column_modes.get(source_button) == "latest":
            self._move_to_first_in_column(tile, source_button)
        try:
            executable, arguments = tile.command_parts()
        except ValueError as error:
            self.notify_error(str(error))
            return
        if tile.game is not None and not tile.game.is_file():
            self.notify_error(f"Game file not found: {tile.game}")
            return
        if shutil.which(executable) is None:
            self.notify_error(f"Program not found: {executable}")
            return
        self.return_focus_tile = source_button
        self._pause_music_for_process()
        self.game_process.setProgram(executable)
        self.game_process.setArguments(arguments)
        self.game_process.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedChannels)
        self._set_child_process_input_blocked(True)
        if self._is_timed(tile):
            self.play_session = (tile, time.monotonic())
        self.game_process.start()
        print(f"running {shlex.join([executable, *arguments])}", flush=True)

    def _confirm_system_action(
        self, action: str, source_button: QPushButton | None
    ) -> None:
        if action == "musictoggle":
            if self.music_player is not None:
                if self.music_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                    self.music_player.pause()
                    if source_button is not None:
                        self._set_tile_title(source_button, "Music On")
                else:
                    self.music_player.play()
                    if source_button is not None:
                        self._set_tile_title(source_button, "Music Off")
            return

        if action == "nexttune":
            self.next_music_track()
            return

        if action in ("clear_favorites", "reset_recently_played", "reload", "reboot", "poweroff"):
            if source_button is None:
                return

            if (
                self.system_action_confirm_timer.isActive()
                and self.pending_system_action == action
            ):
                self.system_action_confirm_timer.stop()
                self.pending_system_action = None
                self.pending_system_button = None
                if action == "clear_favorites":
                    try:
                        save_favorites(self.state_path, [])
                    except (OSError, ValueError) as error:
                        self.notify_error(f"Could not clear favorites: {error}")
                    else:
                        self.favorites = []
                        self._refresh_favorites()
                    self._set_tile_title(self.clear_favorites_button, "Clear Favorites")
                elif action == "reset_recently_played":
                    try:
                        clear_recently_played(self.state_path)
                    except (OSError, ValueError) as error:
                        self.notify_error(f"Could not reset recently played: {error}")
                    else:
                        for buttons in self.default_column_orders:
                            self._reorder_row(buttons)
                    self._set_tile_title(
                        self.reset_recently_played_button, "Reset Recently Played"
                    )
                elif action == "reload":
                    os.execv(sys.executable, [sys.executable, *sys.argv])
                else:
                    self._execute_system_action(action, source_button)
                return

            self._reset_system_action_confirmation()
            self._set_tile_title(source_button, "Confirm")
            self.pending_system_action = action
            self.pending_system_button = source_button
            self.system_action_confirm_timer.start(5000)
            return

    def _execute_system_action(
        self, action: str, source_button: QPushButton | None
    ) -> None:
        systemctl = shutil.which("systemctl")
        if systemctl is None:
            self.notify_error("Your console does not support systemctl")
            return

        self.return_focus_tile = source_button
        self._pause_music_for_process()
        self.game_process.setProgram(systemctl)
        self.game_process.setArguments([action])
        self._set_child_process_input_blocked(True)
        self.game_process.start()
        print(f"running {shlex.join([systemctl, action])}", flush=True)

    def _restore_after_game(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        self._set_child_process_input_blocked(False)
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self._resume_music_after_process()
        if exit_status == QProcess.ExitStatus.CrashExit:
            self.notify_error(f"{self.game_process.program()} exited unexpectedly")
        elif exit_code != 0:
            self.notify_error(
                f"{self.game_process.program()} exited with status {exit_code}"
            )
        self._finish_play_session()
        if self.return_focus_tile is not None:
            self.return_focus_tile.setFocus(Qt.FocusReason.OtherFocusReason)
            # Re-sorting by play time may have moved the tile out of view.
            for row_scroll, row in zip(self.tile_row_scrolls, self.tile_rows):
                if self.return_focus_tile in row:
                    row_scroll.ensureWidgetVisible(self.return_focus_tile)

    def _handle_process_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self.play_session = None
            self._set_child_process_input_blocked(False)
            self.showFullScreen()
            self.raise_()
            self.activateWindow()
            if self.return_focus_tile is not None:
                self.return_focus_tile.setFocus(Qt.FocusReason.OtherFocusReason)
            self.notify_error(
                f"Failed to start {self.game_process.program()}: "
                f"{self.game_process.errorString()}"
            )
            self._resume_music_after_process()

    def _set_child_process_input_blocked(self, blocked: bool) -> None:
        self.setEnabled(not blocked)
        if hasattr(self, "controller_timer"):
            if blocked:
                self.controller_timer.stop()
            else:
                self.controller_timer.start()

    def _pause_music_for_process(self) -> None:
        if (
            self.music_player is not None
            and self.music_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        ):
            self.music_player.pause()
            self.music_paused_for_process = True

    def _resume_music_after_process(self) -> None:
        if self.music_paused_for_process and self.music_player is not None:
            self.music_player.play()
            self.music_paused_for_process = False

    def _handle_media_error(
        self,
        error: QMediaPlayer.Error,
        error_string: str,
        media_kind: str = "Background video",
    ) -> None:
        if error != QMediaPlayer.Error.NoError:
            self.notify_error(f"{media_kind} playback error: {error_string}")


class _StartupHandoff(QObject):
    def __init__(self, window: GameStation, boot_screen: BootScreen) -> None:
        super().__init__(window)
        self.window = window
        self.boot_screen = boot_screen
        self.painted = False
        self.video_timed_out = False
        self.motd_started = False
        self.transition_started = False
        self.finished = False
        self.overlay: QLabel | None = QLabel(window)
        self.overlay.setGeometry(window.rect())
        self.overlay.setScaledContents(True)
        self.overlay.setPixmap(boot_screen.grab())
        self.overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.effect = QGraphicsOpacityEffect(self.overlay)
        self.effect.setOpacity(1.0)
        self.overlay.setGraphicsEffect(self.effect)
        self.overlay.show()
        self.overlay.raise_()
        self.video = window.video_background
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._video_timeout)
        self.motd_timer = QTimer(self)
        self.motd_timer.setSingleShot(True)
        self.motd_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.motd_timer.setInterval(2000)
        self.motd_timer.timeout.connect(self._finish)
        window.centralWidget().installEventFilter(self)
        window.installEventFilter(self)
        if self.video is not None:
            self.video.sink.videoFrameChanged.connect(self._frame_changed)

    def start(self) -> None:
        self.window.showFullScreen()
        self.boot_screen.raise_()
        focused = next((button for button in self.window.tile_buttons if button.isEnabled()), None)
        if focused is not None:
            focused.setFocus(Qt.FocusReason.OtherFocusReason)
        self.timer.start(3000)
        self._try_finish()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.window.centralWidget() and event.type() == QEvent.Type.Paint:
            self.painted = True
            self._try_finish()
        elif watched is self.window and event.type() == QEvent.Type.Resize and self.overlay is not None:
            self.overlay.setGeometry(self.window.rect())
        return super().eventFilter(watched, event)

    def _frame_changed(self, frame: QVideoFrame) -> None:
        self._try_finish()

    def _video_timeout(self) -> None:
        self.video_timed_out = True
        self._try_finish()

    def _try_finish(self) -> None:
        if (
            not self.motd_started
            and self.painted
            and (self.video is None or self.video_timed_out or not self.video.frame.isNull())
        ):
            QTimer.singleShot(0, self._show_motd)

    def _show_motd(self) -> None:
        if self.motd_started:
            return
        self.motd_started = True
        self.timer.stop()
        if self.video is not None:
            self.video.sink.videoFrameChanged.disconnect(self._frame_changed)
        self.window._center_focused_section()
        self.message_fade = self.boot_screen.finalize()
        self.message_fade.finished.connect(self.motd_timer.start)

    def _finish(self) -> None:
        if self.transition_started:
            return
        self.transition_started = True
        self.overlay.setPixmap(self.boot_screen.grab())
        self.overlay.raise_()
        self.overlay.repaint()
        self.boot_screen.close()
        self.window.raise_()
        self.window.activateWindow()
        self.fade_animation = QPropertyAnimation(self.effect, b"opacity", self)
        self.fade_animation.setDuration(400)
        self.fade_animation.setStartValue(1.0)
        self.fade_animation.setEndValue(0.0)
        self.fade_animation.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.fade_animation.finished.connect(self._complete)
        self.fade_animation.start()

    def _complete(self) -> None:
        self.finished = True
        self.window.centralWidget().removeEventFilter(self)
        self.window.removeEventFilter(self)
        self.overlay.deleteLater()
        self.overlay = None


def main() -> int:
    parser = argparse.ArgumentParser(description="Fullscreen YAML-driven game launcher")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).with_name("config.yaml"),
        help="Path to the launcher YAML config",
    )
    arguments = parser.parse_args()

    app = QApplication(sys.argv)
    boot_screen = BootScreen()
    boot_screen.showFullScreen()
    QApplication.processEvents()
    startup_errors: list[str] = []
    try:
        sections = load_sections(arguments.config)
    except (OSError, ValueError) as error:
        sections = []
        startup_errors.append(f"Configuration error: {error}")
    try:
        background = load_background(arguments.config)
    except (OSError, ValueError) as error:
        background = None
        startup_errors.append(f"Background configuration error: {error}")
    try:
        layout = load_layout(arguments.config)
    except (OSError, ValueError) as error:
        layout = "horizontal"
        startup_errors.append(f"Layout configuration error: {error}")
    try:
        show_recently_played = load_show_recently_played(arguments.config)
    except (OSError, ValueError):
        # load_sections fails on the same problem and reports it.
        show_recently_played = "off"
    try:
        music_selection = load_music_selection(arguments.config)
        music_tracks = list(music_selection.tracks)
        music = music_tracks[0] if music_tracks else None
        music_loop = music_selection.loop
        if music_selection.warning is not None:
            startup_errors.append(f"Music configuration error: {music_selection.warning}")
    except (OSError, ValueError) as error:
        music_tracks = []
        music = None
        music_loop = True
        startup_errors.append(f"Music configuration error: {error}")
    try:
        window = GameStation(
            sections,
            background,
            Path(__file__).with_name("state.json"),
            music,
            boot_screen,
            music_tracks,
            music_loop,
            layout,
            show_recently_played,
        )
    except ValueError as error:
        startup_errors.append(f"Background error: {error}")
        window = GameStation(
            sections,
            music=music,
            boot_screen=boot_screen,
            layout=layout,
            show_recently_played=show_recently_played,
        )
    handoff = _StartupHandoff(window, boot_screen)
    handoff.start()
    window.start_music()
    for error in startup_errors:
        window.notify_error(error)
    return app.exec()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        cached_background_path().unlink(missing_ok=True)