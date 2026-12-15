from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt

from main import CONTROLLER_BUTTON_X, GameStation


class FakeController:
    def __init__(self, buttons=None, axes=None) -> None:
        self.buttons = buttons or set()
        self.axes = axes or {}

    def get_button(self, button: int) -> bool:
        return button in self.buttons

    def get_axis(self, axis: int) -> int:
        return self.axes.get(axis, 0)


@pytest.fixture
def controller_api():
    return SimpleNamespace(
        CONTROLLER_BUTTON_DPAD_LEFT=0,
        CONTROLLER_BUTTON_DPAD_RIGHT=1,
        CONTROLLER_BUTTON_DPAD_UP=2,
        CONTROLLER_BUTTON_DPAD_DOWN=3,
        CONTROLLER_AXIS_LEFTX=0,
        CONTROLLER_AXIS_LEFTY=1,
    )


def test_dpad_direction_takes_priority(controller_api) -> None:
    gamepad = FakeController(buttons={controller_api.CONTROLLER_BUTTON_DPAD_UP})

    assert GameStation._controller_direction_for(gamepad, controller_api) == Qt.Key.Key_Up


def test_left_stick_ignores_deadzone(controller_api) -> None:
    gamepad = FakeController(axes={controller_api.CONTROLLER_AXIS_LEFTX: 12000})

    assert GameStation._controller_direction_for(gamepad, controller_api) is None


def test_left_stick_uses_dominant_axis(controller_api) -> None:
    gamepad = FakeController(
        axes={
            controller_api.CONTROLLER_AXIS_LEFTX: 24000,
            controller_api.CONTROLLER_AXIS_LEFTY: -12000,
        }
    )

    assert GameStation._controller_direction_for(gamepad, controller_api) == Qt.Key.Key_Right


def test_x_toggles_once_per_button_press() -> None:
    gamepad = FakeController()
    gamepad.attached = lambda: True
    actions = []
    controller = SimpleNamespace(get_count=lambda: 1, is_controller=lambda index: True)
    pygame = SimpleNamespace(
        event=SimpleNamespace(pump=lambda: None, get=lambda: []),
        CONTROLLERDEVICEADDED=1,
        CONTROLLERDEVICEREMOVED=2,
    )
    window = SimpleNamespace(
        _pygame=pygame, _controller_api=controller, _controllers=[gamepad],
        _controller_direction_for=lambda gamepad, controller: None,
        _controller_direction=None, _controller_left_bumper=False,
        _controller_right_bumper=False, _controller_left_trigger=False,
        _controller_right_trigger=False, _controller_activate=False,
        _controller_favorite=False, _toggle_focused_favorite=lambda: actions.append("toggle"),
    )
    gamepad.buttons.add(CONTROLLER_BUTTON_X)
    GameStation._poll_controller(window)
    GameStation._poll_controller(window)
    assert actions == ["toggle"]
    gamepad.buttons.clear()
    GameStation._poll_controller(window)
    gamepad.buttons.add(CONTROLLER_BUTTON_X)
    GameStation._poll_controller(window)
    assert actions == ["toggle", "toggle"]