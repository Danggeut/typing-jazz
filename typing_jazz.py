"""타자 재즈 피아노: 어느 창에서 타자를 쳐도 재즈 화음에 맞는 소리가 납니다.

입력한 글자는 저장하지도, 전송하지도 않습니다. 어떤 종류의 키인지만 보고 소리를 냅니다.
"""
import argparse
import random
import threading

import numpy as np

SR = 44100
rng = np.random.default_rng(7)

# ii - V - I - vi 진행 (MIDI 번호): 베이스, 왼손 화음, 오른손 멜로디 음
CHORDS = [
    ("Dm9", 38, [53, 57, 60, 64], [62, 65, 69, 72, 74, 76, 77, 81]),
    ("G13", 43, [53, 57, 59, 64], [62, 64, 67, 71, 74, 76, 79, 83]),
    ("Cmaj9", 36, [52, 55, 59, 62], [64, 67, 71, 72, 74, 76, 79, 84]),
    ("Am9", 45, [55, 59, 60, 64], [64, 67, 69, 71, 72, 76, 79, 81]),
]
NOTES_PER_CHORD = 12


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def lowpass(x, n):
    return np.convolve(x, np.ones(n) / n, mode="same")


def timeline(sec):
    return np.arange(int(SR * sec)) / SR


def finish(x, peak):
    fade = int(SR * 0.03)
    x[:int(SR * 0.004)] *= np.linspace(0, 1, int(SR * 0.004))
    x[-fade:] *= np.linspace(1, 0, fade)
    return (x / np.max(np.abs(x)) * peak).astype(np.float32)


def piano(midi, sec=1.6, peak=0.22):
    """부드러운 일렉트릭 피아노 (Lo-Fi 톤)"""
    t = timeline(sec)
    f = hz(midi)
    wobble = 0.0015 * np.sin(2 * np.pi * 4.5 * t)
    phase = 2 * np.pi * f * (t + wobble / (2 * np.pi * 4.5))
    mod = 1.2 * np.exp(-t * 6) * np.sin(phase)
    x = np.sin(phase + mod) + 0.25 * np.sin(2 * phase) * np.exp(-t * 4)
    return finish(lowpass(x * np.exp(-t * 2.8), 6), peak)


def strings(midi, sec=1.4, peak=0.2):
    """오케스트라 현악기 느낌"""
    t = timeline(sec)
    x = np.zeros_like(t)
    for detune in (0.996, 1.0, 1.004):
        for k in range(1, 8):
            x += np.sin(2 * np.pi * hz(midi) * detune * k * t) / k
    env = np.minimum(t / 0.08, 1) * np.exp(-t * 2)
    return finish(lowpass(x * env, 8), peak)


def cymbal():
    t = timeline(1.8)
    noise = rng.standard_normal(t.size)
    noise = noise - lowpass(noise, 8)
    return finish(noise * np.exp(-t * 2.6), 0.35)


def cannon():
    t = timeline(1.5)
    boom = np.sin(2 * np.pi * (38 * t + 9 * (1 - np.exp(-t * 14)))) * np.exp(-t * 3.5)
    blast = lowpass(rng.standard_normal(t.size), 40) * np.exp(-t * 7) * 3
    return finish(boom + blast, 0.7)


def brush():
    t = timeline(0.14)
    noise = lowpass(rng.standard_normal(t.size), 4)
    return finish(noise * np.exp(-t * 30), 0.12)


class Band:
    """미리 만든 소리를 겹쳐 재생하고, 화음 진행을 관리합니다."""

    def __init__(self, instrument="piano", enter="cymbal"):
        make = piano if instrument == "piano" else strings
        midis = {m for _, bass, left, right in CHORDS for m in [bass, *left, *right]}
        self.notes = {m: make(m) for m in midis}
        self.enter_sound = cymbal() if enter == "cymbal" else cannon()
        self.brush = brush()
        self.voices = []
        self.lock = threading.Lock()
        self.count = 0
        self.position = 3
        self.muted = False

    def add(self, sound, gain=1.0):
        with self.lock:
            self.voices.append([sound * gain, 0])
            del self.voices[:-24]  # 빨리 쳐도 소리가 뭉개지지 않게 제한

    def chord(self):
        return CHORDS[(self.count // NOTES_PER_CHORD) % len(CHORDS)]

    def key(self, kind):
        if self.muted:
            return
        _, bass, left, right = self.chord()
        if kind == "enter":
            self.add(self.enter_sound)
            self.add(self.notes[bass], 1.4)
        elif kind == "space":
            for midi in left:
                self.add(self.notes[midi], 0.45)
            self.add(self.notes[bass], 0.8)
        elif kind == "back":
            self.add(self.brush)
        else:
            if self.count % NOTES_PER_CHORD == 0:
                self.add(self.notes[bass], 0.9)
            # 옆 음으로 걸어가듯 움직여야 멜로디처럼 들림
            self.position += random.choice([-2, -1, -1, 1, 1, 2])
            if not 0 <= self.position < len(right):
                self.position = random.randrange(2, 6)
            self.add(self.notes[right[self.position]], random.uniform(0.7, 1.0))
            self.count += 1

    def render(self, out, frames, *_):
        mix = np.zeros(frames, dtype=np.float32)
        with self.lock:
            for voice in self.voices:
                sound, pos = voice
                chunk = sound[pos:pos + frames]
                mix[:chunk.size] += chunk
                voice[1] = pos + frames
            self.voices = [v for v in self.voices if v[1] < v[0].size]
        out[:, 0] = np.tanh(mix)


def main():
    parser = argparse.ArgumentParser(description="타자 재즈 피아노")
    parser.add_argument("--instrument", choices=["piano", "strings"], default="piano")
    parser.add_argument("--enter", choices=["cymbal", "cannon"], default="cymbal")
    args = parser.parse_args()

    import sounddevice as sd
    from pynput import keyboard

    print("소리 준비 중…")
    band = Band(args.instrument, args.enter)
    held = set()
    silent = {
        keyboard.Key.shift, keyboard.Key.shift_r, keyboard.Key.ctrl, keyboard.Key.ctrl_l,
        keyboard.Key.ctrl_r, keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r,
        keyboard.Key.cmd, keyboard.Key.cmd_r, keyboard.Key.caps_lock,
    }

    def key_id(key):
        # Shift를 먼저 떼면 문자가 달라지므로 물리 키 번호로 구분
        vk = getattr(getattr(key, "value", key), "vk", None)
        return key if vk is None else vk

    def on_press(key):
        if key_id(key) in held:  # 꾹 누를 때 반복 재생 방지
            return
        held.add(key_id(key))
        if key in silent:
            return
        kinds = {keyboard.Key.enter: "enter", keyboard.Key.space: "space",
                 keyboard.Key.backspace: "back"}
        band.key(kinds.get(key, "note"))

    def on_release(key):
        held.discard(key_id(key))

    def toggle():
        band.muted = not band.muted
        print("음소거" if band.muted else "연주 중")

    hotkey = keyboard.GlobalHotKeys({"<ctrl>+<alt>+m": toggle})
    hotkey.start()
    with sd.OutputStream(samplerate=SR, channels=1, dtype="float32",
                         latency="low", callback=band.render):
        with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
            print("연주 중. 아무 창에서나 타자를 쳐 보세요. 음소거 Ctrl+Alt+M, 종료 Ctrl+C")
            try:
                while listener.is_alive():
                    listener.join(0.5)
            except KeyboardInterrupt:
                print("\n종료")


if __name__ == "__main__":
    main()
