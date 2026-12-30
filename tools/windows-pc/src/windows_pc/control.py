"""The mouse and the keyboard of this computer, moved by the session: only where windows-pc was started with --control.

A place is given in the picture `photo` answers, and turned here into the display's own pixels. The person at the
computer goes first: once they move the mouse, what is under way ends, and nothing more is done until it rests."""
import collections
import ctypes
import threading
import time

from windows_pc.devices import Failed, area, shown_size
from windows_pc.recorder import say as tell

LONGEST_TYPED, CHUNK = 2000, 10
MOVED = 5            # Pixels the pointer may be off by itself, as a mouse trembles.
RESTS = 10.0         # Seconds the mouse must rest once the person moved it.
FORGETS = 300.0      # After this long without a call, where the pointer was left says nothing.
ECHOES = 24          # A Remote Desktop client sends the pointer back to where it was some steps ago: not the person.
WHEEL = 120
BUTTONS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
KEYS = {"enter": 0x0D, "tab": 0x09, "esc": 0x1B, "space": 0x20, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D,
        "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27,
        "down": 0x28, "menu": 0x5D, "printscreen": 0x2C, "plus": 0xBB, "minus": 0xBD,
        **{f"f{n}": 0x6F + n for n in range(1, 25)}}
MODIFIERS = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B}
SAME = {"escape": "esc", "return": "enter", "del": "delete", "control": "ctrl", "windows": "win", "pgup": "pageup",
        "pgdn": "pagedown"}
EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5D, 0x5B, 0x2C}


def keys_of(combination):
    """The key codes of a combination such as ctrl+shift+s, in the order they are pressed."""
    names = [n.strip().lower() for n in combination.split("+")]
    names = [SAME.get(n, n) for n in names]
    *held, last = names
    codes = []
    for name in held:
        if name not in MODIFIERS or MODIFIERS[name] in codes:
            raise Failed("underspecified", f"press: only {', '.join(MODIFIERS)}, each once, go before the last key")
        codes.append(MODIFIERS[name])
    if last in KEYS or last in MODIFIERS:
        code = KEYS.get(last) or MODIFIERS[last]
    elif len(last) == 1 and last.isascii() and last.isalnum():
        code = ord(last.upper())
    else:
        raise Failed("underspecified", f"press: there is no key {last[:20]!r}: give a letter, a digit or one of "
                     f"{', '.join([*KEYS, *MODIFIERS])}; write other characters with type")
    if code in codes:
        raise Failed("underspecified", "press: a key is given twice")
    return [*codes, code]


class Simulated:
    """Where the screen is made up, so is what is done on it: nothing real is touched."""

    def __init__(self):
        self.at, self.done = (0, 0), []

    def ready(self):
        pass

    def pointer(self):
        return self.at

    def move(self, x, y):
        self.at = (x, y)
        self.done.append(("move", x, y))

    def button(self, name, down, at):
        self.at = at
        self.done.append((name, "down" if down else "up"))

    def wheel(self, down, right):
        self.done.append(("wheel", down, right))

    def key(self, code, down):
        self.done.append(("key", code, down))

    def character(self, c):
        self.done.append(("character", c))


class Windows:
    """Windows' SendInput. It reaches no program that runs as administrator, and Windows does not tell."""

    def __init__(self):
        from ctypes import wintypes as w

        class Mouse(ctypes.Structure):
            _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD),
                        ("extra", ctypes.c_size_t)]

        class Key(ctypes.Structure):
            _fields_ = [("code", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD),
                        ("extra", ctypes.c_size_t)]

        class Either(ctypes.Union):
            _fields_ = [("mouse", Mouse), ("key", Key)]

        class Input(ctypes.Structure):
            _fields_ = [("kind", w.DWORD), ("of", Either)]

        self.Mouse, self.Key, self.Either, self.Input, self.Point = Mouse, Key, Either, Input, w.POINT
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.user32.SendInput.argtypes = [w.UINT, ctypes.POINTER(Input), ctypes.c_int]
        self.user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        self.user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p

    def ready(self):
        """Physical pixels, as the pictures are in: Windows keeps it by thread, and calls come on any."""
        self.user32.SetThreadDpiAwarenessContext(-4)

    def _refused(self):
        raise Failed("transient", "Windows took no input: is the session locked, disconnected, or asking for an "
                                  "administrator's consent?")

    def _send(self, *inputs):
        if self.user32.SendInput(len(inputs), (self.Input * len(inputs))(*inputs),
                                 ctypes.sizeof(self.Input)) != len(inputs):
            self._refused()

    def pointer(self):
        at = self.Point()
        if not self.user32.GetCursorPos(ctypes.byref(at)):
            self._refused()
        return at.x, at.y

    def move(self, x, y):
        if not self.user32.SetCursorPos(x, y):
            self._refused()

    def _mouse(self, flags, data=0, at=(0, 0)):
        return self.Input(0, self.Either(mouse=self.Mouse(*at, data & 0xFFFFFFFF, flags, 0, 0)))

    def button(self, name, down, at):
        """At that place, whatever moved the pointer meanwhile: Windows takes both as one."""
        if self.user32.GetSystemMetrics(23):  # Swapped, for a left hand: SendInput presses the button itself.
            name = {"left": "right", "right": "left"}.get(name, name)
        left, top, width, height = (self.user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))  # The whole desktop.
        to = ((at[0] - left) * 65536 + 32768) // width, ((at[1] - top) * 65536 + 32768) // height
        self._send(self._mouse(0xC001, at=to), self._mouse(BUTTONS[name][0 if down else 1]))

    def wheel(self, down, right):
        if down:
            self._send(self._mouse(0x0800, -down * WHEEL))
        if right:
            self._send(self._mouse(0x1000, right * WHEEL))

    def _key(self, code, scan, flags):
        return self.Input(1, self.Either(key=self.Key(code, scan, flags, 0, 0)))

    def key(self, code, down):
        self._send(self._key(code, self.user32.MapVirtualKeyW(code, 0),
                             (1 if code in EXTENDED else 0) | (0 if down else 2)))

    def character(self, c):
        pairs = c.encode("utf-16-le")
        units = [int.from_bytes(pairs[i:i + 2], "little") for i in range(0, len(pairs), 2)]
        self._send(*[self._key(0, u, 4 | up) for u in units for up in (0, 2)])


class Control:
    def __init__(self, devices, hand=None):
        self.devices, self.simulated = devices, "screen" in devices.simulated
        self.hand = hand or (Simulated() if self.simulated else Windows())
        self.lock = threading.Lock()
        self.left = None      # Where the pointer was left, and when.
        self.own = collections.deque(maxlen=ECHOES)  # The last places it was put.
        self.held = None      # Where the person had it, and since when, while they go first.

    # --- the person goes first

    def _theirs(self):
        self.held, self.left = (self.hand.pointer(), time.monotonic()), None
        self.own.clear()
        raise Failed("transient", "the person moved the mouse, so windows-pc stopped: ask them before you go on, and take "
                                  "a new photo. It does nothing until the mouse has rested for "
                                  f"{RESTS:.0f} seconds")

    def _yield(self):
        """Raises where the pointer is not where this left it, or had it just before."""
        if self.left:
            at = self.hand.pointer()
            if far(at, self.left[0]) and all(far(at, own) for own in self.own):
                self._theirs()

    def _begin(self):
        self.hand.ready()
        if self.held:
            at, since = self.held
            if far(self.hand.pointer(), at) or time.monotonic() - since < RESTS:
                if far(self.hand.pointer(), at):
                    self.held = self.hand.pointer(), time.monotonic()
                raise Failed("transient", "the person is using the mouse: ask them before you go on. windows-pc does "
                                          f"nothing until it has rested for {RESTS:.0f} seconds")
            self.held = None
        if self.left and time.monotonic() - self.left[1] > FORGETS:
            self.left = None
            self.own.clear()
        if not self.left:  # Are they moving it now?
            self._leave()
            time.sleep(0.3)
        self._yield()

    def _leave(self):
        self.left = self.hand.pointer(), time.monotonic()

    def _go(self, x, y):
        self._yield()
        self.own.append((x, y))
        self.hand.move(x, y)
        self.left = (x, y), time.monotonic()  # Not where it is by now: that may be the person's doing.

    def _point(self, x, y, display):
        """A place of the picture `photo` answers, in the pixels of the desktop."""
        there = self.devices.displays()
        if not there:
            raise Failed("transient", "this session has no display: is its Remote Desktop window closed?")
        if display > len(there):
            raise Failed("underspecified", f"there is no display {display}: give 1 to {len(there)}, or 0 for all")
        left, top, width, height = area(there, display)
        w, h = shown_size(width, height)
        if x >= w or y >= h:
            raise Failed("underspecified", f"{x}, {y} is outside the picture of display {display}, which is {w}x{h}: "
                         "give a place in the picture `photo` answers")
        return left + int((x + 0.5) * width / w), top + int((y + 0.5) * height / h)

    def _done(self, **more):
        self.left = self.left[0], time.monotonic()
        return dict(more, done=True, simulated=self.simulated)

    # --- the calls

    def click(self, x, y, button="left", times=1, display=1):
        with self.lock:
            self._begin()
            at = self._point(x, y, display)
            tell(f"CONTROL: {button} click at {at[0]}, {at[1]}" + (f", {times} times" if times > 1 else ""))
            self._go(*at)
            time.sleep(0.05)  # What is under the pointer sees it come.
            for _ in range(times):
                self._yield()
                self._press_button(button, at)
            return self._done()

    def _press_button(self, button, at):
        self.hand.button(button, True, at)
        try:
            time.sleep(0.02)
        finally:
            self.hand.button(button, False, at)

    def drag(self, x, y, to_x, to_y, button="left", display=1):
        with self.lock:
            self._begin()
            (ax, ay), (bx, by) = self._point(x, y, display), self._point(to_x, to_y, display)
            tell(f"CONTROL: {button} drag from {ax}, {ay} to {bx}, {by}")
            self._go(ax, ay)
            time.sleep(0.05)
            self.hand.button(button, True, (ax, ay))
            try:
                for i in range(1, 21):
                    time.sleep(0.02)
                    self._go(ax + (bx - ax) * i // 20, ay + (by - ay) * i // 20)
                time.sleep(0.05)
            finally:  # Where it got to, when the person ended it.
                self.hand.button(button, False, self.own[-1] if self.own else self.hand.pointer())
            return self._done()

    def scroll(self, x, y, down=0, right=0, display=1):
        if not down and not right:
            raise Failed("underspecified", "scroll: down and right are both 0: there is nothing to scroll")
        with self.lock:
            self._begin()
            at = self._point(x, y, display)
            tell(f"CONTROL: scroll at {at[0]}, {at[1]}")
            self._go(*at)
            time.sleep(0.05)
            self.hand.wheel(down, right)
            return self._done()

    def type(self, text):
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if not text or len(text) > LONGEST_TYPED:
            raise Failed("underspecified", f"type: the text has {len(text)} characters: give 1 to {LONGEST_TYPED}")
        if any((ord(c) < 32 and c not in "\n\t") or 0x7F <= ord(c) < 0xA0 or 0xD800 <= ord(c) < 0xE000 for c in text):
            raise Failed("underspecified", "type: the text has a control character: press keys with press")
        with self.lock:
            self._begin()
            tell(f"CONTROL: types {len(text)} characters")  # Not which: it may be private.
            typed = 0
            try:
                for typed, c in enumerate(text):
                    if typed % CHUNK == 0:
                        self._yield()
                    if c in "\n\t":
                        self._press_keys([KEYS["enter" if c == "\n" else "tab"]])
                    else:
                        self.hand.character(c)
                    time.sleep(0.005)
            except Failed as e:
                raise Failed(e.cls, f"{e}. {typed} of the {len(text)} characters were typed") from None
            return self._done(typed=len(text))

    def press(self, keys, times=1):
        codes = keys_of(keys)
        with self.lock:
            self._begin()
            plain = len(codes) == 1 and codes[0] not in {*KEYS.values(), *MODIFIERS.values()}
            tell("CONTROL: presses " + ("a character's key" if plain else keys[:60])
                 + (f", {times} times" if times > 1 else ""))
            for _ in range(times):
                self._yield()
                self._press_keys(codes)
                time.sleep(0.02)
            return self._done()

    def _press_keys(self, codes):
        down = []
        try:
            for code in codes:
                self.hand.key(code, True)
                down.append(code)
        finally:  # No key stays down.
            for code in reversed(down):
                self.hand.key(code, False)


def far(a, b):
    return abs(a[0] - b[0]) > MOVED or abs(a[1] - b[1]) > MOVED
