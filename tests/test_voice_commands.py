"""Unit tests for Natural Language Voice Command Dispatcher & Computer Actions."""
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest
from app.voice.commands import VoiceCommandDispatcher, get_voice_command_dispatcher


@pytest.fixture
def dispatcher():
    return VoiceCommandDispatcher()


def test_is_computer_command_detection(dispatcher):
    # App launch commands
    assert dispatcher.is_computer_command("open chrome")
    assert dispatcher.is_computer_command("launch notepad")
    assert dispatcher.is_computer_command("start calculator")

    # Tab management
    assert dispatcher.is_computer_command("close this tab")
    assert dispatcher.is_computer_command("open a new tab")

    # YouTube navigation & search
    assert dispatcher.is_computer_command("search for lofi beats on youtube")
    assert dispatcher.is_computer_command("play the first video about thermodynamics")
    assert dispatcher.is_computer_command("open the second result")

    # Reference resolution commands
    assert dispatcher.is_computer_command("open it")
    assert dispatcher.is_computer_command("close it")

    # Non-computer conversation commands
    assert not dispatcher.is_computer_command("What is the meaning of life?")
    assert not dispatcher.is_computer_command("Who was Albert Einstein?")
    assert not dispatcher.is_computer_command("Tell me a funny joke.")
    assert not dispatcher.is_computer_command("Hello ROXI, how is your day?")


def test_execute_app_launch(dispatcher):
    with patch("app.voice.commands.launch_application", return_value={"status": "SUCCESS"}) as mock_launch:
        res = dispatcher.execute_voice_command("open notepad")
        assert res is not None
        assert res["action"] == "launch_app"
        assert res["app"] == "notepad"
        assert res["verified"] is True
        assert "notepad" in res["speech"].lower()
        mock_launch.assert_called_once_with("notepad")


def test_execute_tab_commands(dispatcher):
    with patch("app.computer.input.keyboard_hotkey") as mock_hotkey:
        res_close = dispatcher.execute_voice_command("close this tab")
        assert res_close is not None
        assert res_close["action"] == "close_tab"
        mock_hotkey.assert_called_with("ctrl", "w")

        res_new = dispatcher.execute_voice_command("open a new tab")
        assert res_new is not None
        assert res_new["action"] == "new_tab"
        mock_hotkey.assert_called_with("ctrl", "t")


def test_execute_youtube_search_and_play(dispatcher):
    with patch("app.voice.commands.navigate_to", return_value={"status": "SUCCESS"}) as mock_nav, \
         patch("app.voice.commands.click_element", return_value={"status": "SUCCESS"}):
        res = dispatcher.execute_voice_command("open youtube and play thermodynamics")
        assert res is not None
        assert res["action"] == "youtube_search_play"
        assert res["verified"] is True
        assert "thermodynamics" in res["speech"].lower()
        mock_nav.assert_called_once()


def test_execute_youtube_ordinal_selection(dispatcher):
    with patch("app.voice.commands.click_element", return_value={"status": "SUCCESS"}) as mock_click:
        res = dispatcher.execute_voice_command("open the second result")
        assert res is not None
        assert res["action"] == "open_ordinal_result"
        assert res["verified"] is True
        mock_click.assert_called_once()


def test_reference_resolution_open_it(dispatcher):
    dispatcher.last_found_file = Path(r"C:\workspace\summary.docx")
    with patch("app.voice.commands.launch_application", return_value={"status": "SUCCESS"}) as mock_launch:
        res = dispatcher.execute_voice_command("open it")
        assert res is not None
        assert res["action"] == "open_it"
        assert res["verified"] is True
        mock_launch.assert_called_once_with(str(dispatcher.last_found_file))
