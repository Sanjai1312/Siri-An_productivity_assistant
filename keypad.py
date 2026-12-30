"""Windows Shift+keypad 2 shortcut. No keystrokes are stored."""

import ctypes as c
from ctypes import wintypes as w

user = c.WinDLL("user32", use_last_error=True)
proc = c.WINFUNCTYPE(c.c_ssize_t, c.c_int, w.WPARAM, w.LPARAM)
install = user.SetWindowsHookExW
install.argtypes = [c.c_int, proc, w.HINSTANCE, w.DWORD]
install.restype = w.HANDLE
remove = user.UnhookWindowsHookEx
remove.argtypes = [w.HANDLE]
forward = user.CallNextHookEx
forward.argtypes = [w.HANDLE, c.c_int, w.WPARAM, w.LPARAM]
forward.restype = c.c_ssize_t
post = user.PostMessageW
post.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]


class KeypadWake:
    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.handle = None
        self.callback = proc(self._event)
        self.held = False
        self.shift_up = None

    def enable(self):
        if not self.handle:
            self.handle = install(13, self.callback, None, 0)
        return bool(self.handle)

    def disable(self):
        if self.handle and not remove(self.handle):
            return False
        self.handle = None
        self.held = False
        self.shift_up = None
        return True

    def _event(self, code, message, ptr):
        if code == 0:
            key = c.cast(ptr, c.POINTER(w.DWORD))
            vk, scan, flags = key[0], key[1], key[2]
            released = bool(flags & 128)
            # Windows can insert a same-timestamp Shift release when Num Lock
            # changes keypad 2 to Down. Dedicated Down has the extended flag.
            if vk in (0x10, 0xA0, 0xA1):
                self.shift_up = key[3] if released else None
            elif scan == 0x50 and vk in (0x62, 0x28) and not flags & 1:
                if self.held:
                    if released:
                        self.held = False
                    return 1
                shifted = (
                    user.GetAsyncKeyState(0x10) & 0x8000 or self.shift_up == key[3]
                )
                if (
                    not released
                    and shifted
                    and not any(
                        user.GetAsyncKeyState(k) & 0x8000 for k in (17, 18, 91, 92)
                    )
                ):
                    self.held = True
                    post(self.hwnd, 0x312, 3, 0)
                    return 1
        return forward(None, code, message, ptr)
