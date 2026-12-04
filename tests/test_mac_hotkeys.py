"""Check Crash Flow hotkeys through the macOS Quartz event tap."""
import platform
import queue
import sys
import unittest
from threading import RLock
from types import SimpleNamespace
from unittest.mock import Mock, patch

if sys.platform == "darwin":
    import Quartz
    import platform_mac as mac
    from crash_flow import App


@unittest.skipUnless(sys.platform == "darwin", "requires macOS")
class MacHotkeyTest(unittest.TestCase):
    def test_paste_posts_command_v_to_the_session(self):
        key_down, key_up = object(), object()
        with (
            patch.object(Quartz, "CGPreflightPostEventAccess", return_value=True),
            patch.object(Quartz, "CGEventCreateKeyboardEvent", side_effect=[key_down, key_up]) as create,
            patch.object(Quartz, "CGEventSetFlags") as set_flags,
            patch.object(Quartz, "CGEventPost") as post,
        ):
            mac.send_paste()

        self.assertEqual([call.args for call in create.call_args_list], [(None, 0x09, True), (None, 0x09, False)])
        self.assertEqual([call.args for call in set_flags.call_args_list],
                         [(key_down, Quartz.kCGEventFlagMaskCommand), (key_up, Quartz.kCGEventFlagMaskCommand)])
        self.assertEqual([call.args for call in post.call_args_list],
                         [(Quartz.kCGSessionEventTap, key_down), (Quartz.kCGSessionEventTap, key_up)])

    def test_default_hotkeys_dispatch_press_and_release(self):
        events = []
        listener = mac.HotkeyListener(
            lambda mode: events.append(("press", mode)),
            lambda mode: events.append(("release", mode)),
            lambda: None,
        )
        with patch.object(mac, "MacKeyboardListener"):
            listener.bind([("dictate", "right option"), ("translate", "right command")])
        for key in (mac.pkb.Key.alt_r, mac.pkb.Key.cmd_r):
            listener._press(key)
            listener._release(key)
        self.assertEqual(events, [
            ("press", "dictate"), ("release", "dictate"),
            ("press", "translate"), ("release", "translate"),
        ])

    def test_capture_right_modifiers_without_triggering_dictation(self):
        dictation = queue.Queue()
        captured = []
        listener = mac.HotkeyListener(dictation.put, dictation.put, lambda: None)
        with patch.object(mac, "MacKeyboardListener"):
            listener.bind([("dictate", "right option"), ("translate", "right command")])
        listener.capture = captured.append
        for key in (mac.pkb.Key.alt_r, mac.pkb.Key.cmd_r, mac.pkb.Key.esc):
            listener._press(key)
            listener._release(key)
        self.assertEqual(captured, ["right option", "right command", None])
        self.assertTrue(dictation.empty())

    def test_keyboard_event_tap_recovers_from_timeout(self):
        listener = mac.MacKeyboardListener()
        listener._event_tap = object()
        with (
            patch.object(Quartz, "CGPreflightListenEventAccess", return_value=True),
            patch.object(Quartz, "CGEventTapEnable") as enable,
        ):
            listener._handler(None, Quartz.kCGEventTapDisabledByUserInput, None, None)
            enable.assert_not_called()
            listener._handler(None, Quartz.kCGEventTapDisabledByTimeout, None, None)

        enable.assert_called_once_with(listener._event_tap, True)

    def test_missing_right_option_release_finishes_recording_once(self):
        token = object()
        app = SimpleNamespace(
            lock=RLock(), mac_press_token=token, held=True, recording=True,
            ignore_release=False, locked=False, started_at=0,
            root=Mock(), finish_recording=Mock(),
        )
        app.on_release = lambda mode: App.on_release(app, mode)
        app.check_mac_hotkey_release = lambda *args: App.check_mac_hotkey_release(app, *args)
        with (
            patch.object(Quartz, "CGEventSourceKeyState", return_value=False) as key_state,
            patch.object(Quartz, "CGEventSourceFlagsState", side_effect=[0x40, 0x20]),
        ):
            app.check_mac_hotkey_release(token, "dictate", "right option")
            app.finish_recording.assert_not_called()
            callback, *args = app.root.after.call_args.args[1:]
            callback(*args)
            callback(*args)

        app.finish_recording.assert_called_once()
        self.assertFalse(app.held)
        self.assertIsNone(app.mac_press_token)
        self.assertEqual(key_state.call_count, 2)
        key_state.assert_called_with(Quartz.kCGEventSourceStateCombinedSessionState, 0x3D)

    def test_settings_captures_right_option_without_global_listener(self):
        captured = []
        monitor = Mock()
        event_api = SimpleNamespace(
            addLocalMonitorForEventsMatchingMask_handler_=Mock(return_value=monitor),
            removeMonitor_=Mock(),
        )
        appkit = SimpleNamespace(
            NSEvent=event_api, NSEventMaskKeyUp=1, NSEventMaskFlagsChanged=2,
            NSEventTypeFlagsChanged=2,
        )
        with patch.object(mac, "AppKit", appkit):
            stop = mac.monitor_focused_hotkey(captured.append)
            _, handler = event_api.addLocalMonitorForEventsMatchingMask_handler_.call_args.args
            right_option = SimpleNamespace(keyCode=lambda: 0x3D, type=lambda: 2)
            handler(right_option)
            self.assertEqual(captured, [])
            handler(right_option)
            self.assertEqual(captured, ["right option"])
            stop()
        event_api.removeMonitor_.assert_called_once_with(monitor)

    def test_default_hotkeys_through_quartz(self):
        print(f"Runner: macOS {platform.mac_ver()[0]} {platform.machine()}", flush=True)
        preflight = getattr(Quartz, "CGPreflightListenEventAccess", None)
        if not mac.has_accessibility() or (preflight is not None and not preflight()):
            self.skipTest("macOS denied keyboard event access; native hotkeys were not tested")

        events = queue.Queue()
        listener = mac.HotkeyListener(
            lambda mode: events.put(("press", mode)),
            lambda mode: events.put(("release", mode)),
            lambda: None,
        )
        self.addCleanup(listener.stop)
        modes = (("dictate", "right option", 0x3D, Quartz.kCGEventFlagMaskAlternate),
                 ("translate", "right command", 0x36, Quartz.kCGEventFlagMaskCommand))
        listener.bind([(mode, key) for mode, key, _, _ in modes])
        self.assertIsNotNone(listener.listener, "Crash Flow did not start its keyboard listener")
        listener.listener.wait()
        for mode, key, keycode, mask in modes:
            with self.subTest(key=key):
                for pressed in (True, False):
                    event = Quartz.CGEventCreateKeyboardEvent(None, keycode, pressed)
                    Quartz.CGEventSetType(event, Quartz.kCGEventFlagsChanged)
                    Quartz.CGEventSetFlags(event, mask if pressed else 0)
                    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
                try:
                    press = events.get(timeout=3)
                    release = events.get(timeout=3)
                except queue.Empty:
                    self.fail(f"Did not receive both press and release for {key}")
                self.assertEqual(press, ("press", mode))
                self.assertEqual(release, ("release", mode))


if __name__ == "__main__":
    unittest.main()
