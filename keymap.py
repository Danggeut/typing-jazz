"""풀배열(104키) 키 이름 통일, 음높이 배치, 화면용 키보드 레이아웃.

pynput(전역 감지)과 tkinter(창 안 감지)가 주는 키 정보를 같은 이름으로 바꿉니다.
한글 입력 상태에서도 글자 대신 물리 키 번호(vk)를 먼저 보므로 똑같이 동작합니다.
"""
import sys

# ── 기호 키: Shift를 눌러도 같은 키로 취급 ─────────────────────────────
SHIFTED = dict(zip('~!@#$%^&*()_+{}|:"<>?', "`1234567890-=[]\\;',./"))

# ── 소리 종류별 키 ─────────────────────────────────────────────────────
MODIFIERS = {"shift", "shift_r", "ctrl", "ctrl_r", "alt", "alt_r", "cmd", "cmd_r"}
SHORTCUT_MODS = {"ctrl", "ctrl_r", "alt", "cmd", "cmd_r"}  # 눌린 동안은 단축키로 보고 소리 안 냄 (우측 Alt=한/영 키는 제외)

# 글자 영역: 키보드 위치가 곧 음높이. 왼쪽→오른쪽, 아래줄→윗줄로 올라갑니다.
_ROWS = [("`1234567890-=", 0.0), ("qwertyuiop[]\\", 1.5), ("asdfghjkl;'", 1.75), ("zxcvbnm,./", 2.25)]
MELODY = {}
for _r, (_chars, _start) in enumerate(_ROWS):
    for _c, _ch in enumerate(_chars):
        MELODY[_ch] = max(0, int(_start + _c) + 3 * (3 - _r) - 1)

# 숫자패드: 1~3 가 낮고 7~9 가 높은 계단식
for _n in range(1, 10):
    MELODY[f"kp{_n}"] = 12 + (_n - 1) % 3 + 3 * ((_n - 1) // 3)
MELODY.update({"kp0": 11, "kp_dot": 10, "kp_add": 21, "kp_sub": 22, "kp_mul": 23, "kp_div": 24})
# 편집 키 묶음의 끝 음들
MELODY.update({"home": 22, "page_up": 24, "end": 2, "page_down": 0})

# ── 플랫폼별 키 번호 → 이름 ────────────────────────────────────────────
WIN_VK = {
    8: "backspace", 9: "tab", 13: "enter", 16: "shift", 17: "ctrl", 18: "alt", 19: "pause",
    20: "caps_lock", 27: "esc", 32: "space", 33: "page_up", 34: "page_down", 35: "end",
    36: "home", 37: "left", 38: "up", 39: "right", 40: "down", 44: "print_screen",
    45: "insert", 46: "delete", 91: "cmd", 92: "cmd_r", 93: "menu", 144: "num_lock",
    145: "scroll_lock", 160: "shift", 161: "shift_r", 162: "ctrl", 163: "ctrl_r",
    164: "alt", 165: "alt_r", 106: "kp_mul", 107: "kp_add", 109: "kp_sub", 110: "kp_dot",
    111: "kp_div", 186: ";", 187: "=", 188: ",", 189: "-", 190: ".", 191: "/", 192: "`",
    219: "[", 220: "\\", 221: "]", 222: "'",
}
for _i in range(26):
    WIN_VK[65 + _i] = chr(97 + _i)
for _i in range(10):
    WIN_VK[48 + _i] = str(_i)
    WIN_VK[96 + _i] = f"kp{_i}"
for _i in range(12):
    WIN_VK[112 + _i] = f"f{_i + 1}"

MAC_VK = {
    0: "a", 1: "s", 2: "d", 3: "f", 4: "h", 5: "g", 6: "z", 7: "x", 8: "c", 9: "v", 11: "b",
    12: "q", 13: "w", 14: "e", 15: "r", 16: "y", 17: "t", 18: "1", 19: "2", 20: "3", 21: "4",
    22: "6", 23: "5", 24: "=", 25: "9", 26: "7", 27: "-", 28: "8", 29: "0", 30: "]", 31: "o",
    32: "u", 33: "[", 34: "i", 35: "p", 37: "l", 38: "j", 39: "'", 40: "k", 41: ";", 42: "\\",
    43: ",", 44: "/", 45: "n", 46: "m", 47: ".", 50: "`",
    65: "kp_dot", 67: "kp_mul", 69: "kp_add", 71: "num_lock", 75: "kp_div", 76: "kp_enter",
    78: "kp_sub", 82: "kp0", 83: "kp1", 84: "kp2", 85: "kp3", 86: "kp4", 87: "kp5",
    88: "kp6", 89: "kp7", 91: "kp8", 92: "kp9",
}

X11_KP = {0xFFAA: "kp_mul", 0xFFAB: "kp_add", 0xFFAD: "kp_sub", 0xFFAE: "kp_dot",
          0xFFAF: "kp_div", 0xFF8D: "kp_enter"}
for _i in range(10):
    X11_KP[0xFFB0 + _i] = f"kp{_i}"

ALIAS = {"shift_l": "shift", "ctrl_l": "ctrl", "alt_l": "alt", "cmd_l": "cmd", "alt_gr": "alt_r"}


def _char_name(ch):
    ch = SHIFTED.get(ch.lower(), ch.lower())
    return ch if ch in MELODY else None


def from_pynput(key):
    """pynput 키 → 통일된 이름. 무시할 키(미디어 키)는 None."""
    name = getattr(key, "name", None)
    if name:
        name = ALIAS.get(name, name)
        return None if name.startswith("media") else name
    vk = getattr(key, "vk", None)
    if sys.platform == "win32":
        found = WIN_VK.get(vk)
    elif sys.platform == "darwin":
        found = MAC_VK.get(vk)
    else:  # X11 keysym
        found = X11_KP.get(vk)
        if found is None and vk is not None and 0x20 <= vk <= 0x7E:
            found = "space" if vk == 0x20 else _char_name(chr(vk))
    if found:
        return found
    ch = getattr(key, "char", None)
    if ch and (n := _char_name(ch)):
        return n
    return f"vk{vk}" if vk is not None else None  # 알 수 없는 키도 작은 소리는 남


_TK_SYMBOLS = {
    "grave": "`", "asciitilde": "`", "minus": "-", "underscore": "-", "equal": "=", "plus": "=",
    "bracketleft": "[", "braceleft": "[", "bracketright": "]", "braceright": "]",
    "backslash": "\\", "bar": "\\", "semicolon": ";", "colon": ";", "apostrophe": "'",
    "quotedbl": "'", "comma": ",", "less": ",", "period": ".", "greater": ".",
    "slash": "/", "question": "/", "exclam": "1", "at": "2", "numbersign": "3", "dollar": "4",
    "percent": "5", "asciicircum": "6", "ampersand": "7", "asterisk": "8", "parenleft": "9",
    "parenright": "0",
}
_TK_NAMES = {
    "Escape": "esc", "Tab": "tab", "ISO_Left_Tab": "tab", "Caps_Lock": "caps_lock",
    "space": "space", "Return": "enter", "BackSpace": "backspace", "Up": "up", "Down": "down",
    "Left": "left", "Right": "right", "Insert": "insert", "Delete": "delete", "Home": "home",
    "End": "end", "Prior": "page_up", "Next": "page_down", "Print": "print_screen",
    "Scroll_Lock": "scroll_lock", "Pause": "pause", "Num_Lock": "num_lock", "Menu": "menu",
    "KP_Enter": "kp_enter", "KP_Divide": "kp_div", "KP_Multiply": "kp_mul",
    "KP_Subtract": "kp_sub", "KP_Add": "kp_add", "KP_Decimal": "kp_dot",
    "KP_Insert": "kp0", "KP_End": "kp1", "KP_Down": "kp2", "KP_Next": "kp3", "KP_Left": "kp4",
    "KP_Begin": "kp5", "KP_Right": "kp6", "KP_Home": "kp7", "KP_Up": "kp8", "KP_Prior": "kp9",
    "KP_Delete": "kp_dot",
}
_TK_MODS = {"Shift_L": "shift", "Shift_R": "shift_r", "Control_L": "ctrl", "Control_R": "ctrl_r",
            "Alt_L": "alt", "Alt_R": "alt_r", "Super_L": "cmd", "Super_R": "cmd_r",
            "Meta_L": "alt", "Meta_R": "alt_r", "Command": "cmd"}


def from_tk(event):
    """tkinter 키 이벤트 → 통일된 이름 (창이 선택돼 있을 때만 쓰는 대비책)."""
    sym = event.keysym
    if sym in _TK_MODS:
        return _TK_MODS[sym]
    if sys.platform == "win32" and (n := WIN_VK.get(event.keycode)):
        return n  # 한글 입력 중에도 물리 키로 구분
    if sym in _TK_NAMES:
        return _TK_NAMES[sym]
    if sym in _TK_SYMBOLS:
        return _TK_SYMBOLS[sym]
    if sym.startswith("KP_") and sym[3:].isdigit():
        return f"kp{sym[3:]}"
    if sym[:1] == "F" and sym[1:].isdigit():
        return sym.lower()
    if len(sym) == 1:
        return _char_name(sym) or f"sym{ord(sym)}"
    return f"sym{sym}"


# ── 화면에 그릴 풀배열 키보드 (단위: 키 한 칸 = 1) ─────────────────────
_MAC = sys.platform == "darwin"
_LABELS = {
    "esc": "Esc", "backspace": "Bksp", "tab": "Tab", "caps_lock": "Caps", "enter": "Enter",
    "shift": "Shift", "shift_r": "Shift", "ctrl": "Ctrl", "ctrl_r": "Ctrl",
    "alt": "Opt" if _MAC else "Alt", "alt_r": "Opt" if _MAC else "Alt",
    "cmd": "Cmd" if _MAC else "Win", "cmd_r": "Cmd" if _MAC else "Win", "menu": "Menu",
    "print_screen": "PrtSc", "scroll_lock": "ScrLk", "pause": "Pause", "insert": "Ins",
    "delete": "Del", "home": "Home", "end": "End", "page_up": "PgUp", "page_down": "PgDn",
    "up": "↑", "down": "↓", "left": "←", "right": "→", "num_lock": "Num", "kp_div": "/",
    "kp_mul": "*", "kp_sub": "-", "kp_add": "+", "kp_enter": "Ent", "kp_dot": ".", "space": "",
}


def label(kid):
    if kid in _LABELS:
        return _LABELS[kid]
    if kid.startswith("kp"):
        return kid[2:]
    return kid.upper() if len(kid) == 1 else kid.upper()


def layout():
    """(키 이름, 표시 글자, x, y, 너비, 높이) 목록"""
    keys = []

    def add(kid, x, y, w=1.0, h=1.0):
        keys.append((kid, label(kid), x, y, w, h))

    add("esc", 0, 0)
    for i in range(12):
        add(f"f{i + 1}", 2 + i + (i // 4) * 0.5, 0)
    for i, k in enumerate(("print_screen", "scroll_lock", "pause")):
        add(k, 15.5 + i, 0)

    y = 1.5
    for i, ch in enumerate("`1234567890-="):
        add(ch, i, y)
    add("backspace", 13, y, 2)
    add("tab", 0, y + 1, 1.5)
    for i, ch in enumerate("qwertyuiop[]"):
        add(ch, 1.5 + i, y + 1)
    add("\\", 13.5, y + 1, 1.5)
    add("caps_lock", 0, y + 2, 1.75)
    for i, ch in enumerate("asdfghjkl;'"):
        add(ch, 1.75 + i, y + 2)
    add("enter", 12.75, y + 2, 2.25)
    add("shift", 0, y + 3, 2.25)
    for i, ch in enumerate("zxcvbnm,./"):
        add(ch, 2.25 + i, y + 3)
    add("shift_r", 12.25, y + 3, 2.75)
    x = 0
    for kid, w in (("ctrl", 1.25), ("cmd", 1.25), ("alt", 1.25), ("space", 6.25),
                   ("alt_r", 1.25), ("cmd_r", 1.25), ("menu", 1.25), ("ctrl_r", 1.25)):
        add(kid, x, y + 4, w)
        x += w

    for i, k in enumerate(("insert", "home", "page_up")):
        add(k, 15.5 + i, y)
    for i, k in enumerate(("delete", "end", "page_down")):
        add(k, 15.5 + i, y + 1)
    add("up", 16.5, y + 3)
    for i, k in enumerate(("left", "down", "right")):
        add(k, 15.5 + i, y + 4)

    for i, k in enumerate(("num_lock", "kp_div", "kp_mul", "kp_sub")):
        add(k, 19 + i, y)
    for r, row in enumerate((("kp7", "kp8", "kp9"), ("kp4", "kp5", "kp6"), ("kp1", "kp2", "kp3"))):
        for c, k in enumerate(row):
            add(k, 19 + c, y + 1 + r)
    add("kp_add", 22, y + 1, 1, 2)
    add("kp_enter", 22, y + 3, 1, 2)
    add("kp0", 19, y + 4, 2)
    add("kp_dot", 21, y + 4)
    return keys


LAYOUT_WIDTH = 23.0
LAYOUT_HEIGHT = 6.5
