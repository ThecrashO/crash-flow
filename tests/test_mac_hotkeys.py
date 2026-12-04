"""Check Crash Flow hotkeys through the macOS Quartz event tap."""
import platform
import queue
import sys
import unittest
from unittest.mock import patch

if sys.platform == "darwin":
    import Quartz
    import platform_mac as mac


@unittest.skipUnless(sys.platform == "darwin", "requires macOS")
class MacHotkeyTest(unittest.TestCase):
    def test_default_hotkeys_dispatch_press_and_release(self):
        events = []
        listener = mac.HotkeyListener(
            lambda mode: events.append(("press", mode)),
            lambda mode: events.append(("release", mode)),
            lambda: None,
        )
        with patch.object(mac.pkb, "Listener"):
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
        with patch.object(mac.pkb, "Listener"):
            listener.bind([("dictate", "right option"), ("translate", "right command")])
        listener.capture = captured.append
        for key in (mac.pkb.Key.alt_r, mac.pkb.Key.cmd_r, mac.pkb.Key.esc):
            listener._press(key)
            listener._release(key)
        self.assertEqual(captured, ["right option", "right command", None])
        self.assertTrue(dictation.empty())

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
