"""타자 음악 연주기: 풀배열(104키) 키보드를 누르면 고른 장르의 음악이 나옵니다.

입력한 글자는 저장하지도, 전송하지도 않습니다. 어떤 키인지만 보고 소리를 냅니다.
"""
import argparse
import queue
import sys
import tkinter as tk
from tkinter import messagebox, ttk

import keymap
import synth

try:
    from pynput import keyboard as pynput_keyboard
except Exception:  # pynput가 없거나 입력 감지 권한이 없는 환경
    pynput_keyboard = None

FONT = {"win32": "Malgun Gothic", "darwin": "Apple SD Gothic Neo"}.get(sys.platform, "Noto Sans CJK KR")
BG, CARD, CARD_HI = "#14161c", "#1d2029", "#272b38"
TEXT, DIM = "#e8eaf0", "#8a92a6"
KEY_BG, KEY_SILENT, KEY_EDGE = "#262a36", "#1b1e27", "#323746"


class KeyboardView(tk.Canvas):
    """풀배열 키보드 그림. 누른 키가 장르 색으로 켜집니다."""

    UNIT = 36

    def __init__(self, parent):
        u = self.UNIT
        super().__init__(parent, width=int(keymap.LAYOUT_WIDTH * u) + 4,
                         height=int(keymap.LAYOUT_HEIGHT * u) + 4, bg=BG, highlightthickness=0)
        self.items = {}
        for kid, text, x, y, w, h in keymap.layout():
            silent = kid in keymap.MODIFIERS
            rect = self.create_rectangle(x * u + 3, y * u + 3, (x + w) * u - 1, (y + h) * u - 1,
                                         fill=KEY_SILENT if silent else KEY_BG, outline=KEY_EDGE)
            txt = self.create_text((x + w / 2) * u + 1, (y + h / 2) * u + 1, text=text,
                                   fill=DIM, font=(FONT, 8))
            self.items[kid] = (rect, txt, KEY_SILENT if silent else KEY_BG)

    def light(self, kid, color):
        if kid in self.items:
            rect, txt, _ = self.items[kid]
            self.itemconfig(rect, fill=color)
            self.itemconfig(txt, fill=BG)

    def unlight(self, kid):
        if kid in self.items:
            rect, txt, base = self.items[kid]
            self.itemconfig(rect, fill=base)
            self.itemconfig(txt, fill=DIM)


class App:
    def __init__(self, root, stream_factory, genre=0, use_global=True):
        self.root = root
        self.band = synth.Band()
        self.events = queue.Queue()  # 다른 스레드(키 감지) → 화면 갱신
        self.held = set()
        self.listener = None
        self.accent = synth.GENRES[genre]["color"]
        self.selected = genre
        self.cards = []

        root.title("타자 음악 연주기")
        root.configure(bg=BG)
        root.resizable(False, False)
        self.build_ui(use_global and pynput_keyboard is not None)

        self.stream = stream_factory(self.band.render)
        self.stream.start()
        self.select(genre)
        if self.global_var.get():
            self.start_global()

        root.bind("<KeyPress>", self.on_tk_press)
        root.bind("<KeyRelease>", self.on_tk_release)
        root.bind("<FocusOut>", lambda e: self.held.clear())
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(15, self.pump)

    # ── 화면 ───────────────────────────────────────────────────────────
    def build_ui(self, global_default):
        head = tk.Frame(self.root, bg=BG)
        head.pack(fill="x", padx=18, pady=(16, 6))
        tk.Label(head, text="타자 음악 연주기", bg=BG, fg=TEXT, font=(FONT, 18, "bold")).pack(side="left")
        self.status = tk.Label(head, text="", bg=BG, fg=DIM, font=(FONT, 10))
        self.status.pack(side="right")
        self.chord_label = tk.Label(head, text="", bg=BG, fg=self.accent, font=(FONT, 16, "bold"), width=8)
        self.chord_label.pack(side="right", padx=(0, 14))

        grid = tk.Frame(self.root, bg=BG)
        grid.pack(fill="x", padx=14, pady=4)
        for c in range(4):
            grid.columnconfigure(c, weight=1, uniform="genre")
        for i, g in enumerate(synth.GENRES):
            card = tk.Frame(grid, bg=CARD, highlightthickness=2, highlightbackground=CARD, cursor="hand2")
            card.grid(row=i // 4, column=i % 4, padx=4, pady=4, sticky="nsew")
            bar = tk.Frame(card, bg=g["color"], width=6)
            bar.pack(side="left", fill="y")
            body = tk.Frame(card, bg=CARD)
            body.pack(side="left", padx=10, pady=8, fill="x", expand=True)
            title = tk.Label(body, text=g["name"], bg=CARD, fg=TEXT, font=(FONT, 13, "bold"), anchor="w")
            sub = tk.Label(body, text=g["en"], bg=CARD, fg=g["color"], font=(FONT, 9), anchor="w")
            desc = tk.Label(body, text=g["desc"], bg=CARD, fg=DIM, font=(FONT, 9), anchor="w")
            for w in (title, sub, desc):
                w.pack(anchor="w")
            for w in (card, bar, body, title, sub, desc):
                w.bind("<Button-1>", lambda e, i=i: self.select(i))
            self.cards.append((card, [body, title, sub, desc]))

        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=18, pady=(8, 2))
        tk.Label(bar, text="음량", bg=BG, fg=DIM, font=(FONT, 10)).pack(side="left")
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Vol.Horizontal.TScale", background=TEXT, troughcolor=CARD, bordercolor=BG,
                        lightcolor=TEXT, darkcolor=TEXT, focuscolor=BG)
        self.vol = ttk.Scale(bar, from_=0, to=100, orient="horizontal", length=180,
                             style="Vol.Horizontal.TScale", takefocus=0, command=self.on_volume)
        self.vol.set(70)
        self.on_volume(70)
        self.vol.pack(side="left", padx=8)
        self.mute_var = tk.BooleanVar(value=False)
        self.global_var = tk.BooleanVar(value=global_default)
        for text, var, cmd in (("음소거 (Ctrl+Alt+M)", self.mute_var, self.on_mute),
                               ("다른 창에서도 연주", self.global_var, self.on_global)):
            cb = tk.Checkbutton(bar, text=text, variable=var, command=cmd, bg=BG, fg=TEXT,
                                selectcolor=CARD, activebackground=BG, activeforeground=TEXT,
                                font=(FONT, 10), takefocus=0, highlightthickness=0)
            cb.pack(side="left", padx=10)
            if var is self.global_var and pynput_keyboard is None:
                cb.configure(state="disabled", text="다른 창에서도 연주 (pynput 필요)")
        self.keyboard = KeyboardView(self.root)
        self.keyboard.pack(padx=14, pady=(8, 4))
        tk.Label(self.root, bg=BG, fg=DIM, font=(FONT, 9), justify="center",
                 text="글자·숫자·숫자패드 = 음 (위치가 높을수록 높은 음)   Space = 화음   Enter/Tab/Esc/Backspace = 드럼\n"
                      "방향키 = 아르페지오   F1~F12 = 반짝이는 높은 음   입력한 글자는 저장하거나 전송하지 않습니다."
                 ).pack(pady=(2, 14))

    def select(self, i):
        self.selected = i
        g = synth.GENRES[i]
        self.accent = g["color"]
        for n, (card, kids) in enumerate(self.cards):
            on = n == i
            card.configure(highlightbackground=g["color"] if on else CARD, bg=CARD_HI if on else CARD)
            for w in kids:
                w.configure(bg=CARD_HI if on else CARD)
        self.chord_label.configure(fg=self.accent)
        self.status.configure(text="소리 준비 중…", fg=self.accent)
        self.band.load(i, lambda idx: self.events.put(("ready", idx)))
        self.root.focus_set()

    def on_volume(self, value):
        self.band.volume = float(value) / 100 * 1.4

    def on_mute(self):
        self.band.muted = self.mute_var.get()
        self.status.configure(text="음소거" if self.band.muted else "연주 중", fg=DIM)

    def on_global(self):
        if self.global_var.get():
            self.start_global()
        else:
            self.stop_global()
        self.root.focus_set()

    # ── 키 입력 ────────────────────────────────────────────────────────
    def start_global(self):
        if self.listener is None and pynput_keyboard is not None:
            self.listener = pynput_keyboard.Listener(
                on_press=lambda k: self.key_down(keymap.from_pynput(k)),
                on_release=lambda k: self.key_up(keymap.from_pynput(k)))
            self.listener.start()

    def stop_global(self):
        if self.listener is not None:
            self.listener.stop()
            self.listener = None
        self.held.clear()

    def on_tk_press(self, event):
        if self.listener is None:  # 전역 감지 중에는 같은 키가 두 번 울리지 않게 무시
            self.key_down(keymap.from_tk(event))

    def on_tk_release(self, event):
        if self.listener is None:
            self.key_up(keymap.from_tk(event))

    def key_down(self, name):
        if name is None or name in self.held:  # 꾹 누를 때 반복 재생 방지
            return
        self.held.add(name)
        self.events.put(("down", name))
        if name == "m" and {"ctrl", "alt"} <= self.held:
            self.events.put(("toggle_mute", None))
        elif not (self.held & keymap.SHORTCUT_MODS) or name in keymap.MODIFIERS:
            self.band.key(name)  # Ctrl+C 같은 단축키는 조용히

    def key_up(self, name):
        self.held.discard(name)
        self.events.put(("up", name))

    # ── 화면 갱신 (메인 스레드) ────────────────────────────────────────
    def pump(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "down":
                    self.keyboard.light(value, self.accent)
                elif kind == "up":
                    self.keyboard.unlight(value)
                elif kind == "toggle_mute":
                    self.mute_var.set(not self.mute_var.get())
                    self.on_mute()
                elif kind == "ready" and value == self.selected:
                    self.status.configure(text="연주 중", fg=DIM)
        except queue.Empty:
            pass
        self.chord_label.configure(text=self.band.chord_name())
        self.root.after(15, self.pump)

    def close(self):
        self.stop_global()
        try:
            self.stream.stop()
            self.stream.close()
        finally:
            self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description="타자 음악 연주기")
    parser.add_argument("--genre", choices=[g["id"] for g in synth.GENRES], default="jazz")
    parser.add_argument("--local", action="store_true", help="이 창이 선택됐을 때만 연주 (전역 감지 끄기)")
    args = parser.parse_args()

    try:
        import sounddevice as sd
    except Exception as exc:  # PortAudio 없음 등
        messagebox.showerror("오디오 오류", f"sounddevice를 불러오지 못했습니다.\n{exc}")
        return

    def make_stream(callback):
        return sd.OutputStream(samplerate=synth.SR, channels=1, dtype="float32",
                               latency="low", callback=callback)

    root = tk.Tk()
    genre = [g["id"] for g in synth.GENRES].index(args.genre)
    App(root, make_stream, genre, use_global=not args.local)
    root.mainloop()


if __name__ == "__main__":
    main()
