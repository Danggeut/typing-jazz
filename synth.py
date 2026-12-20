"""소리 합성과 12가지 음악 스타일 (numpy만 사용, 음원 파일 없음).

장르마다 음색, 코드 진행, 쓸 수 있는 음, 드럼 소리가 다릅니다.
어떤 키를 눌러도 지금 코드에 어울리는 음만 나오도록 되어 있습니다.
"""
import random
import threading

import numpy as np

import keymap

SR = 44100
NOTES_PER_CHORD = 12  # 글자 키 12번마다 다음 코드로
rng = np.random.default_rng(7)


# ── 기본 도구 ──────────────────────────────────────────────────────────
def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def timeline(sec):
    return np.arange(int(SR * sec)) / SR


def lowpass(x, n):
    return np.convolve(x, np.ones(n) / n, mode="same")


def highpass(x, n):
    return x - lowpass(x, n)


def finish(x, peak):
    x = np.array(x, dtype=np.float64)
    atk, fade = int(SR * 0.004), int(SR * 0.03)
    x[:atk] *= np.linspace(0, 1, atk)
    x[-fade:] *= np.linspace(1, 0, fade)
    top = np.max(np.abs(x))
    return (x / top * peak if top > 0 else x).astype(np.float32)


# ── 악기 음색 ──────────────────────────────────────────────────────────
def epiano(midi, sec=1.6, peak=0.22, bright=1.2, decay=2.8, smooth=6, wobble=0.0015, detune=0.0):
    """FM 일렉트릭 피아노"""
    t = timeline(sec)

    def tone(f):
        phase = 2 * np.pi * f * t + wobble * f * np.sin(2 * np.pi * 4.5 * t) / 4.5
        mod = bright * np.exp(-t * 6) * np.sin(phase)
        return np.sin(phase + mod) + 0.25 * np.sin(2 * phase) * np.exp(-t * 4)

    x = tone(hz(midi))
    if detune:
        x = (x + tone(hz(midi) * (1 + detune))) / 2
    return finish(lowpass(x * np.exp(-t * decay), smooth), peak)


def lofi_piano(midi):
    return epiano(midi, bright=0.6, decay=3.2, smooth=14, wobble=0.012, detune=0.003, peak=0.24)


def citypop_piano(midi):
    return epiano(midi, bright=2.6, decay=2.2, smooth=4, detune=0.004, peak=0.2)


def grand(midi, sec=2.2, peak=0.24):
    """클래식 그랜드 피아노 (배음 합성)"""
    t = timeline(sec)
    f = hz(midi)
    base = 1.6 + max(0, midi - 60) * 0.03
    x = np.zeros_like(t)
    for k in range(1, 9):
        x += np.sin(2 * np.pi * f * k * np.sqrt(1 + 0.0005 * k * k) * t) / k ** 1.2 \
            * np.exp(-t * base * (1 + 0.45 * k))
    hammer = lowpass(rng.standard_normal(t.size), 12) * np.exp(-t * 90) * 0.15
    return finish(x + hammer, peak)


def musicbox(midi, sec=1.6, peak=0.2):
    """오르골: 맑은 종소리 배음"""
    t = timeline(sec)
    f = hz(midi)
    x = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t * d)
            for r, a, d in ((1, 1.0, 2.6), (2.756, 0.25, 6.0), (5.404, 0.1, 10.0)))
    return finish(x, peak)


def _pluck_raw(midi, sec, decay, soft, bend):
    """Karplus-Strong 현 뜯는 소리 (음정이 정확하도록 보정)"""
    f = hz(midi)
    n = max(2, int(round(SR / f)))
    need = int(SR * sec * 1.1) + 2 * n
    buf = rng.uniform(-1, 1, n)
    for _ in range(soft):
        buf = 0.5 * (buf + np.roll(buf, 1))
    buf -= buf.mean()
    raw = np.empty(need + n)
    prev = buf
    for i in range(0, need, n):
        raw[i:i + n] = prev
        prev = decay * 0.5 * (prev + np.roll(prev, 1))
    t = timeline(sec)
    speed = (f * (n + 0.5) / SR) * (1 + bend * np.exp(-t * 10))  # 평균 필터가 주기를 반 샘플 늘리므로 보정
    return np.interp(np.cumsum(speed), np.arange(raw.size), raw)


def nylon(midi):
    return finish(lowpass(_pluck_raw(midi, 1.8, 0.997, 2, 0), 3), 0.24)


def blues_guitar(midi):
    return finish(np.tanh(2.5 * _pluck_raw(midi, 1.8, 0.9985, 1, 0)), 0.24)


def rock_guitar(midi):
    return finish(lowpass(np.tanh(8 * _pluck_raw(midi, 1.6, 0.999, 0, 0)), 3), 0.24)


def gayageum(midi):
    """가야금: 길게 울리고 뜯은 뒤 음이 살짝 내려오는 농현"""
    return finish(_pluck_raw(midi, 2.4, 0.9992, 1, 0.03), 0.26)


def synth_saw(midi, sec=1.8, peak=0.2):
    """신스웨이브 톱니파 3겹"""
    t = timeline(sec)
    x = sum(2 * ((hz(midi) * d * t) % 1) - 1 for d in (0.994, 1.0, 1.006))
    env = np.minimum(t / 0.02, 1) * np.exp(-t * 1.6)
    return finish(lowpass(x * env, 10), peak)


def pad(midi, sec=3.2, peak=0.2):
    """앰비언트 패드: 천천히 차오르고 길게 사라짐"""
    t = timeline(sec)
    f = hz(midi)
    x = sum(a * np.sin(2 * np.pi * f * h * d * t)
            for h, a in ((1, 1.0), (2, 0.35), (3, 0.12)) for d in (0.999, 1.001))
    env = (1 - np.exp(-t / 0.25)) * np.exp(-t * 0.9)
    return finish(lowpass(x * env, 12), peak)


def chip(midi, sec=0.55, peak=0.2):
    """칩튠: 25% 펄스파"""
    t = timeline(sec)
    x = np.where((hz(midi) * t) % 1 < 0.25, 1.0, -1.0)
    return finish(lowpass(x * np.exp(-t * 5), 2), peak)


def soft_bass(midi, sec=1.8, peak=0.3):
    t = timeline(sec)
    f = hz(midi)
    x = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t) * np.exp(-t * 3)
    return finish(x * np.exp(-t * 2.2), peak)


def tri_bass(midi, sec=1.0, peak=0.3):
    t = timeline(sec)
    ph = (hz(midi) * t) % 1
    return finish((2 * np.abs(2 * ph - 1) - 1) * np.exp(-t * 3), peak)


# ── 드럼/효과음 ────────────────────────────────────────────────────────
def kick():
    t = timeline(0.35)
    f = 45 + 120 * np.exp(-t * 18)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)
    return finish(x, 0.6)


def snare():
    t = timeline(0.25)
    x = highpass(rng.standard_normal(t.size), 6) * np.exp(-t * 22) + 0.5 * np.sin(2 * np.pi * 180 * t) * np.exp(-t * 25)
    return finish(x, 0.35)


def hat():
    t = timeline(0.08)
    return finish(highpass(rng.standard_normal(t.size), 4) * np.exp(-t * 55), 0.16)


def cymbal():
    t = timeline(1.8)
    return finish(highpass(rng.standard_normal(t.size), 8) * np.exp(-t * 2.6), 0.35)


def brush():
    t = timeline(0.14)
    return finish(lowpass(rng.standard_normal(t.size), 4) * np.exp(-t * 30), 0.12)


def rim():
    t = timeline(0.1)
    x = np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 80) + 0.4 * highpass(rng.standard_normal(t.size), 6) * np.exp(-t * 60)
    return finish(x, 0.25)


def wood():
    t = timeline(0.15)
    x = (np.sin(2 * np.pi * 1100 * t) + 0.5 * np.sin(2 * np.pi * 1650 * t)) * np.exp(-t * 40)
    return finish(x, 0.3)


def gong():
    t = timeline(2.5)
    x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d)
            for f, a, d in ((110, 1, 1.2), (165, 0.6, 1.6), (247, 0.5, 2.2), (402, 0.3, 3.0)))
    return finish(x, 0.4)


def chime():
    t = timeline(1.4)
    x = sum(a * np.sin(2 * np.pi * 1318 * r * t) * np.exp(-t * d)
            for r, a, d in ((1, 1, 3.0), (2.4, 0.4, 6.0), (4.1, 0.2, 9.0)))
    return finish(x, 0.25)


def timpani():
    t = timeline(1.4)
    f = 98 + 30 * np.exp(-t * 12)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.5)
    return finish(x, 0.5)


def blip():
    t = timeline(0.12)
    f = 220 + 660 * np.exp(-t * 20)
    x = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * np.exp(-t * 14)
    return finish(x, 0.22)


def zap():
    t = timeline(0.1)
    return finish(np.sign(rng.standard_normal(t.size)) * np.exp(-t * 30), 0.18)


def wash():
    t = timeline(1.8)
    x = lowpass(rng.standard_normal(t.size), 20) * (1 - np.exp(-t / 0.2)) * np.exp(-t * 2.2)
    return finish(x, 0.3)


DRUMS = {f.__name__: f for f in (kick, snare, hat, cymbal, brush, rim, wood, gong, chime,
                                  timpani, blip, zap, wash)}


# ── 코드 진행 ──────────────────────────────────────────────────────────
def chord(name, root, tones, scale):
    """root: 0=C … 11=B / tones: 왼손 화음(근음 기준 반음) / scale: 멜로디로 허용할 음"""
    return {"name": name, "bass": 36 + root,
            "left": [48 + root + s for s in tones],
            "pcs": sorted({(root + s) % 12 for s in scale})}


MAJ = [0, 2, 4, 5, 7, 9, 11]
MIN = [0, 2, 3, 5, 7, 8, 10]
DOR = [0, 2, 3, 5, 7, 9, 10]
MIX = [0, 2, 4, 5, 7, 9, 10]
PENT = [0, 2, 4, 7, 9]
MPENT = [0, 3, 5, 7, 10]
BLUES = [0, 3, 5, 6, 7, 10]

GENRES = [
    dict(id="jazz", name="재즈", en="Jazz", desc="부드러운 일렉트릭 피아노", color="#e0a458",
         voice=epiano, bass=epiano, lo=55, step=1.7,
         chords=[chord("Dm9", 2, [3, 7, 10, 14], DOR),
                 chord("G13", 7, [10, 14, 16, 21], MIX),
                 chord("Cmaj9", 0, [4, 7, 11, 14], [0, 2, 4, 7, 9, 11]),
                 chord("Am9", 9, [3, 7, 10, 14], [0, 2, 3, 5, 7, 10])],
         drums=dict(enter="cymbal", back="brush", tab="hat", esc="kick")),
    dict(id="lofi", name="로파이", en="Lo-Fi", desc="몽글몽글 흐릿한 건반", color="#b79ced",
         voice=lofi_piano, bass=soft_bass, lo=55, step=1.7,
         chords=[chord("Fmaj9", 5, [4, 7, 11, 14], MAJ),
                 chord("Em9", 4, [3, 7, 10, 14], MIN),
                 chord("Dm9", 2, [3, 7, 10, 14], DOR),
                 chord("Cmaj9", 0, [4, 7, 11, 14], MAJ)],
         drums=dict(enter="snare", back="brush", tab="hat", esc="kick")),
    dict(id="classical", name="클래식", en="Classical", desc="그랜드 피아노 · 캐논 진행", color="#e8d8b0",
         voice=grand, bass=grand, lo=55, step=1.7,
         chords=[chord("C", 0, [4, 7, 12], MAJ), chord("G", 7, [4, 7, 12], MAJ),
                 chord("Am", 9, [3, 7, 12], MIN), chord("Em", 4, [3, 7, 12], MIN),
                 chord("F", 5, [4, 7, 12], MAJ), chord("C", 0, [4, 7, 12], MAJ),
                 chord("F", 5, [4, 7, 12], MAJ), chord("G", 7, [4, 7, 12], MAJ)],
         drums=dict(enter="cymbal", back="brush", tab="chime", esc="timpani")),
    dict(id="musicbox", name="오르골", en="Music Box", desc="맑고 작은 종소리", color="#f4a6c0",
         voice=musicbox, bass=soft_bass, lo=67, step=1.2,
         chords=[chord("C", 0, [4, 7, 12], PENT), chord("Am", 9, [3, 7, 12], MPENT),
                 chord("F", 5, [4, 7, 12], PENT), chord("G", 7, [4, 7, 12], PENT)],
         drums=dict(enter="chime", back="brush", tab="hat", esc="rim")),
    dict(id="blues", name="블루스", en="Blues", desc="블루스 스케일 기타", color="#4f8fe0",
         voice=blues_guitar, bass=blues_guitar, lo=52, step=1.7,
         chords=[chord("A7", 9, [4, 7, 10, 12], BLUES), chord("D7", 2, [4, 7, 10, 12], BLUES),
                 chord("A7", 9, [4, 7, 10, 12], BLUES), chord("E7", 4, [4, 7, 10, 12], BLUES)],
         drums=dict(enter="snare", back="brush", tab="hat", esc="kick")),
    dict(id="rock", name="록", en="Rock", desc="디스토션 기타 · 파워코드", color="#e5534b",
         voice=rock_guitar, bass=rock_guitar, lo=45, step=1.7,
         chords=[chord("A5", 9, [7, 12, 19], MPENT), chord("F5", 5, [7, 12, 19], PENT),
                 chord("C5", 0, [7, 12, 19], PENT), chord("G5", 7, [7, 12, 19], PENT)],
         drums=dict(enter="cymbal", back="snare", tab="hat", esc="kick")),
    dict(id="synthwave", name="신스웨이브", en="Synthwave", desc="80년대 네온 신스", color="#ff4fd8",
         voice=synth_saw, bass=soft_bass, lo=55, step=1.7,
         chords=[chord("Am7", 9, [3, 7, 10], MIN), chord("Fmaj7", 5, [4, 7, 11], MAJ),
                 chord("Cmaj7", 0, [4, 7, 11], MAJ), chord("G", 7, [4, 7, 11], MAJ)],
         drums=dict(enter="snare", back="rim", tab="hat", esc="kick")),
    dict(id="ambient", name="앰비언트", en="Ambient", desc="천천히 번지는 패드", color="#5fd3c0",
         voice=pad, bass=soft_bass, lo=52, step=1.7,
         chords=[chord("Cadd9", 0, [7, 14, 16], [0, 2, 4, 7, 9, 11]),
                 chord("Fmaj7", 5, [4, 7, 11, 14], [0, 2, 4, 6, 7, 9, 11]),
                 chord("Am9", 9, [3, 7, 10, 14], MPENT),
                 chord("Gsus4", 7, [5, 7, 14, 17], [0, 2, 5, 7, 9, 10])],
         drums=dict(enter="wash", back="brush", tab="chime", esc="timpani")),
    dict(id="bossa", name="보사노바", en="Bossa Nova", desc="나일론 기타 · 브라질풍", color="#8bc34a",
         voice=nylon, bass=nylon, lo=55, step=1.7,
         chords=[chord("Dm7", 2, [3, 7, 10, 14], DOR), chord("G7", 7, [4, 10, 14, 16], MIX),
                 chord("Cmaj7", 0, [4, 7, 11, 14], MAJ),
                 chord("A7b9", 9, [4, 7, 10, 13], [0, 1, 4, 5, 7, 8, 10])],
         drums=dict(enter="cymbal", back="brush", tab="hat", esc="kick")),
    dict(id="chiptune", name="칩튠", en="Chiptune", desc="8비트 게임 음악", color="#f7e03c",
         voice=chip, bass=tri_bass, lo=60, step=1.4,
         chords=[chord("Em", 4, [3, 7, 12], MIN), chord("C", 0, [4, 7, 12], MAJ),
                 chord("G", 7, [4, 7, 12], MAJ), chord("D", 2, [4, 7, 12], MAJ)],
         drums=dict(enter="blip", back="zap", tab="zap", esc="blip")),
    dict(id="citypop", name="시티팝", en="City Pop", desc="반짝이는 80s 도시 밤", color="#ff8a5c",
         voice=citypop_piano, bass=soft_bass, lo=55, step=1.7,
         chords=[chord("Fmaj7", 5, [4, 7, 11, 14], [0, 2, 4, 6, 7, 9, 11]),
                 chord("G7", 7, [4, 10, 14, 17], MIX),
                 chord("Em7", 4, [3, 7, 10, 14], DOR),
                 chord("Am7", 9, [3, 7, 10, 14], [0, 2, 3, 5, 7, 10])],
         drums=dict(enter="snare", back="rim", tab="hat", esc="kick")),
    dict(id="gugak", name="가야금", en="Gayageum", desc="국악풍 5음 음계", color="#cf6a4c",
         voice=gayageum, bass=gayageum, lo=50, step=1.7,
         chords=[chord("D", 2, [7, 12, 14], [0, 2, 5, 7, 9]),
                 chord("G", 7, [7, 12, 14], [0, 2, 4, 7, 9]),
                 chord("A", 9, [7, 12, 17], [0, 2, 5, 7, 10]),
                 chord("D", 2, [7, 12, 14], [0, 2, 5, 7, 9])],
         drums=dict(enter="gong", back="rim", tab="wood", esc="timpani")),
]


# ── 소리 묶음(한 장르를 미리 만들어 둠) ────────────────────────────────
class Kit:
    SIZE = 25  # 글자 영역이 쓰는 음 높이 칸 수

    def __init__(self, genre):
        self.genre = genre
        self.chords = genre["chords"]
        lo, step = genre["lo"], genre["step"]
        self.maps = []
        for c in self.chords:
            pcs = set(c["pcs"])
            cands = [m for m in range(lo - 8, lo + int(step * self.SIZE) + 12) if m % 12 in pcs]
            self.maps.append([min(cands, key=lambda m: abs(m - (lo + i * step)))
                              for i in range(self.SIZE)])
        need = set()
        for c, mp in zip(self.chords, self.maps):
            need.update(mp)
            need.update(m + d for m in c["left"] for d in (-12, 0, 12))
        voice = genre["voice"]
        self.notes = {m: voice(m) for m in need}
        self.basses = {}
        for c in self.chords:
            for b in (c["bass"], c["bass"] + 12):
                if b not in self.basses:
                    self.basses[b] = genre["bass"](b)
        self.drums = {n: DRUMS[n]() for n in set(genre["drums"].values())}


# ── 연주 ───────────────────────────────────────────────────────────────
class Band:
    """소리를 겹쳐 재생하고, 키 종류에 따라 연주를 정합니다."""

    def __init__(self):
        self.kit = None
        self.voices = []
        self.lock = threading.Lock()
        self.count = 0
        self.muted = False
        self.volume = 1.0
        self._gen = 0

    def load(self, index, done=None):
        """장르 소리를 백그라운드에서 만들고 끝나면 바꿔 끼움"""
        self._gen += 1
        gen = self._gen

        def work():
            kit = Kit(GENRES[index])
            if gen == self._gen:
                self.count = 0
                self.kit = kit
                if done:
                    done(index)

        threading.Thread(target=work, daemon=True).start()

    def chord_index(self):
        return (self.count // NOTES_PER_CHORD) % len(self.kit.chords)

    def chord_name(self):
        kit = self.kit
        return "" if kit is None else kit.chords[self.chord_index()]["name"]

    def add(self, sound, gain=1.0, delay=0.0):
        if delay > 0:
            sound = np.concatenate([np.zeros(int(SR * delay), dtype=np.float32), sound])
        with self.lock:
            self.voices.append([sound * gain, 0])
            del self.voices[:-48]  # 빨리 쳐도 소리가 뭉개지지 않게 제한

    def melody(self, kit, idx):
        ci = self.chord_index()
        if self.count % NOTES_PER_CHORD == 0:
            self.add(kit.basses[kit.chords[ci]["bass"]], 0.9)
        note = kit.maps[ci][min(idx, kit.SIZE - 1)]
        self.add(kit.notes[note], random.uniform(0.7, 1.0))
        self.count += 1

    def strum(self, kit, shift=0, up=True, gain=0.5):
        tones = sorted(m + shift for m in kit.chords[self.chord_index()]["left"])
        for i, m in enumerate(tones if up else reversed(tones)):
            self.add(kit.notes[m], gain, delay=0.03 * i)

    def key(self, name):
        kit = self.kit
        if self.muted or kit is None or name is None or name in keymap.MODIFIERS:
            return
        chord_ = kit.chords[self.chord_index()]
        drum = lambda k, g=1.0: self.add(kit.drums[kit.genre["drums"][k]], g)  # noqa: E731
        if name in keymap.MELODY:
            self.melody(kit, keymap.MELODY[name])
        elif name == "space":  # 왼손 화음
            self.strum(kit, 0, True, 0.45)
            self.add(kit.basses[chord_["bass"]], 0.8)
        elif name in ("enter", "kp_enter"):
            drum("enter")
            self.add(kit.basses[chord_["bass"]], 1.4)
        elif name == "backspace":
            drum("back")
        elif name == "tab":
            drum("tab")
        elif name == "esc":
            drum("esc")
        elif name == "up":
            self.strum(kit, 0, True)
        elif name == "down":
            self.strum(kit, 0, False)
        elif name == "left":
            self.strum(kit, -12, True)
        elif name == "right":
            self.strum(kit, 12, False)
        elif name == "insert":
            self.add(kit.basses[chord_["bass"] + 12], 0.9)
        elif name == "delete":
            drum("back", 0.8)
        elif len(name) > 1 and name[0] == "f" and name[1:].isdigit():  # F1~F12: 반짝이는 높은 음
            self.add(kit.notes[kit.maps[self.chord_index()][min(12 + int(name[1:]), kit.SIZE - 1)]], 0.6)
        else:  # Caps/Num/Menu/한영키 등 나머지 키: 작은 틱
            drum("tab", 0.7)

    def render(self, out, frames, *_):
        mix = np.zeros(frames, dtype=np.float32)
        with self.lock:
            for voice in self.voices:
                sound, pos = voice
                chunk = sound[pos:pos + frames]
                mix[:chunk.size] += chunk
                voice[1] = pos + frames
            self.voices = [v for v in self.voices if v[1] < v[0].size]
        out[:, 0] = np.tanh(mix * self.volume)
