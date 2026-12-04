"""Screenshot portrait regressions without creating windows or using the desktop."""
import unittest
import ctypes
from pathlib import Path
from unittest.mock import Mock, patch, call
from PIL import Image

from core.rendering import StaticPortraitRenderer, _WindowsAlphaOverlay
from ui.app import DesktopPetApp


class ScreenshotPortraitRestoreTests(unittest.TestCase):
    def test_layered_error_87_resets_style_and_retries_same_frame_once(self):
        overlay = _WindowsAlphaOverlay.__new__(_WindowsAlphaOverlay)
        overlay.hwnd = 123
        overlay._user32 = Mock()
        overlay._gdi32 = Mock()
        overlay._user32.GetDC.return_value = 1
        overlay._user32.GetWindowLongPtrW.return_value = 0x80080
        overlay._gdi32.CreateCompatibleDC.return_value = 2
        overlay._gdi32.SelectObject.return_value = 4
        pixels = ctypes.create_string_buffer(16)
        def bitmap(_dc, _info, _usage, bits, *_args):
            ctypes.cast(bits, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.addressof(pixels)
            return 3
        overlay._gdi32.CreateDIBSection.side_effect = bitmap
        overlay._user32.UpdateLayeredWindow.side_effect = [0, 1]
        with patch('core.rendering.ctypes.get_last_error', side_effect=[87, 0]), patch('core.rendering._portrait_log'):
            overlay._present(Image.new('RGBA', (2, 2), 'red'), 10, 20)
        self.assertEqual(overlay._user32.UpdateLayeredWindow.call_count, 2)
        self.assertEqual(overlay._user32.SetWindowLongPtrW.call_args_list,
                         [call(123, -20, 0x80), call(123, -20, 0x80080)])
        overlay._gdi32.DeleteObject.assert_called_once_with(3)
        overlay._gdi32.DeleteDC.assert_called_once_with(2)

    def test_static_nested_transactions_release_only_at_outer_end(self):
        renderer = StaticPortraitRenderer(Path('.'))
        overlay = Mock()
        renderer._alpha_overlay = overlay
        renderer.begin_geometry_transaction()
        renderer.begin_geometry_transaction()
        renderer.end_geometry_transaction(flush=True)
        overlay.resume_geometry_sync.assert_not_called()
        self.assertTrue(renderer._geometry_sync_suspended)
        renderer.end_geometry_transaction(flush=True)
        overlay.suspend_geometry_sync.assert_called_once_with()
        overlay.resume_geometry_sync.assert_called_once_with(flush=True)
        self.assertFalse(renderer._geometry_sync_suspended)
        renderer.end_geometry_transaction(flush=True)
        overlay.resume_geometry_sync.assert_called_once()

    def test_screenshot_restore_presents_portrait_after_root_is_mapped(self):
        app = DesktopPetApp.__new__(DesktopPetApp)
        app.root = Mock()
        app.root.winfo_exists.return_value = True
        app.inline_reply_background_frame = Mock()
        app.inline_reply_frame = Mock()
        app.portrait_canvas = Mock()
        app.renderer = Mock()
        app.screenshot_in_progress = False
        app._screenshot_restore_alpha = 1.0
        app._runtime_errors = []
        events = []
        mapped = [False]
        app.root.withdraw.side_effect = lambda: mapped.__setitem__(0, False)
        app.root.deiconify.side_effect = lambda: mapped.__setitem__(0, True)
        app._render_state = Mock(side_effect=lambda: events.append(mapped[0]))
        for name in ('_resize_pet_window', '_apply_character_chat_theme',
                     '_sync_inline_reply_window', '_restore_screenshot_reply_background',
                     '_sync_pet_topmost', '_force_screenshot_window_redraw'):
            setattr(app, name, Mock())
        app._screenshot_request_state = Mock(return_value=None)
        app._complete_screenshot_surface_restore({'root': 'normal'})
        self.assertEqual(app._runtime_errors, [])
        self.assertTrue(events[-1], 'last portrait render must run after remapping')


if __name__ == '__main__':
    unittest.main()
