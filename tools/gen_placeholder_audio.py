#!/usr/bin/env python3
"""占位 BGM 与音效合成工具（TASK-008 / TASK-009）。

用途：
  在正式编曲/AI 曲目到位前，用 numpy + scipy 生成风格可区分、立体声、无缝循环的
  [占位/Python合成] BGM（6 首）与基础 SFX（4 类），并自动经 tools/bgm.py prepare
  归一化到 -3 dBFS + 0.5s 首尾交叉淡化，最后跑 bgm.py analyze 确保无告警。

后续替换单首曲目时，直接用正式 wav/mp3 覆盖 resources/audio/... 对应文件并更新
docs/音频规范.md §七库存表即可。
"""
from __future__ import annotations

import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, lfilter

REPO_ROOT = Path(__file__).resolve().parent.parent
MUSIC_DIR = REPO_ROOT / "resources" / "audio" / "music"
SFX_DIR = REPO_ROOT / "resources" / "audio" / "sfx"
TMP_DIR = REPO_ROOT / ".tmp-audio-gen"
SR = 44100


def midi_to_hz(m: float) -> float:
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def _save_stereo_wav(path: Path, stereo: np.ndarray, sr: int = SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(stereo, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def _lowpass(sig: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    b, a = butter(order, min(cutoff / (SR * 0.5), 0.95), btype="low")
    return lfilter(b, a, sig).astype(np.float32)


def _bandpass(sig: np.ndarray, lo: float, hi: float, order: int = 2) -> np.ndarray:
    b, a = butter(order, [max(lo / (SR * 0.5), 1e-4), min(hi / (SR * 0.5), 0.95)], btype="band")
    return lfilter(b, a, sig).astype(np.float32)


def _stereo_reverb(stereo: np.ndarray, wet: float = 0.28) -> np.ndarray:
    """轻量多抽头立体声混响（确保左右声场自然分离，避免假立体声）。"""
    out = stereo.copy()
    taps_l = [(int(0.037 * SR), 0.34), (int(0.079 * SR), 0.25), (int(0.143 * SR), 0.18), (int(0.231 * SR), 0.12)]
    taps_r = [(int(0.043 * SR), 0.33), (int(0.089 * SR), 0.24), (int(0.161 * SR), 0.17), (int(0.257 * SR), 0.11)]
    wet_l = np.zeros(len(stereo), dtype=np.float32)
    wet_r = np.zeros(len(stereo), dtype=np.float32)
    # 用 circular roll 使混响尾自然卷回曲首，循环接缝更顺滑
    for delay, gain in taps_l:
        wet_l += gain * np.roll(stereo[:, 0] * 0.75 + stereo[:, 1] * 0.25, delay)
    for delay, gain in taps_r:
        wet_r += gain * np.roll(stereo[:, 1] * 0.75 + stereo[:, 0] * 0.25, delay)
    wet_l = _lowpass(wet_l, 4200.0)
    wet_r = _lowpass(wet_r, 3900.0)
    out[:, 0] = (1.0 - wet) * out[:, 0] + wet * wet_l
    out[:, 1] = (1.0 - wet) * out[:, 1] + wet * wet_r
    return out


def _add_note(
    buf: np.ndarray,
    start_sec: float,
    dur_sec: float,
    freq: float,
    amp: float,
    pan: float = 0.0,
    timbre: str = "pluck",
) -> None:
    """将单个音符混入环形立体声缓冲（超出末尾自动卷回开头，确保整曲天然循环）。"""
    n_total = len(buf)
    n = max(16, int(dur_sec * SR))
    t = np.arange(n, dtype=np.float32) / SR
    phase = 2.0 * np.pi * freq * t

    if timbre == "pluck":
        # 筝/竖琴拨弦音色：泛音快速衰减
        wave_s = (
            1.0 * np.sin(phase) * np.exp(-t * 2.8)
            + 0.45 * np.sin(2.0 * phase) * np.exp(-t * 5.2)
            + 0.22 * np.sin(3.0 * phase) * np.exp(-t * 8.5)
            + 0.08 * np.sin(4.0 * phase) * np.exp(-t * 12.0)
        )
        atk = np.minimum(1.0, t / 0.008)
        env = atk * np.exp(-t / max(dur_sec * 0.65, 0.08))
        sig = wave_s * env
    elif timbre == "bell":
        # 风铃/钢片琴音色
        wave_s = (
            1.0 * np.sin(phase)
            + 0.35 * np.sin(2.0 * phase) * np.exp(-t * 3.5)
            + 0.18 * np.sin(3.98 * phase) * np.exp(-t * 6.0)
        )
        atk = np.minimum(1.0, t / 0.006)
        env = atk * np.exp(-t / max(dur_sec * 0.55, 0.12))
        sig = wave_s * env
    elif timbre == "rhodes":
        # 温暖电钢
        trem = 1.0 + 0.06 * np.sin(2.0 * np.pi * 4.2 * t)
        wave_s = (
            1.0 * np.sin(phase)
            + 0.28 * np.sin(2.0 * phase) * np.exp(-t * 3.0)
            + 0.10 * np.sin(3.0 * phase) * np.exp(-t * 7.0)
        ) * trem
        atk = np.minimum(1.0, t / 0.015)
        rel = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / 0.08))
        sig = wave_s * atk * rel * np.exp(-t * 0.9)
    elif timbre == "flute":
        # 柔和竹笛/尺八旋律
        vib = 1.0 + 0.004 * np.sin(2.0 * np.pi * 5.2 * t) * np.minimum(1.0, t / 0.25)
        ph = 2.0 * np.pi * np.cumsum(freq * vib) / SR
        wave_s = 0.85 * np.sin(ph) + 0.18 * np.sin(2.0 * ph) + 0.05 * np.sin(3.0 * ph)
        atk = np.minimum(1.0, t / 0.06)
        rel = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / 0.09))
        sig = wave_s * atk * rel
    elif timbre == "pad":
        # 柔和双失谐弦乐铺底
        wave_s = (
            0.55 * np.sin(phase * 0.9985)
            + 0.55 * np.sin(phase * 1.0015)
            + 0.22 * np.sin(2.0 * phase)
        )
        atk = np.minimum(1.0, t / max(dur_sec * 0.22, 0.15))
        rel = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / max(dur_sec * 0.25, 0.15)))
        sig = wave_s * atk * rel
    elif timbre == "lead":
        # 明亮战斗主音（带软滤波方波味）
        wave_s = (
            0.85 * np.sin(phase)
            + 0.35 * np.sin(3.0 * phase)
            + 0.16 * np.sin(5.0 * phase)
            + 0.15 * np.sin(2.0 * phase)
        )
        atk = np.minimum(1.0, t / 0.01)
        rel = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / 0.04))
        sig = wave_s * atk * rel * np.exp(-t * 0.8)
    else:  # bass
        wave_s = 0.85 * np.sin(phase) + 0.25 * np.sin(2.0 * phase) * np.exp(-t * 4.0)
        atk = np.minimum(1.0, t / 0.012)
        rel = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / 0.05))
        sig = wave_s * atk * rel * np.exp(-t * 0.7)

    sig = (sig * amp).astype(np.float32)
    l_gain = np.float32(np.cos((pan + 1.0) * np.pi * 0.25))
    r_gain = np.float32(np.sin((pan + 1.0) * np.pi * 0.25))

    i0 = int(round(start_sec * SR)) % n_total
    end = i0 + n
    if end <= n_total:
        buf[i0:end, 0] += sig * l_gain
        buf[i0:end, 1] += sig * r_gain
    else:
        first = n_total - i0
        buf[i0:, 0] += sig[:first] * l_gain
        buf[i0:, 1] += sig[:first] * r_gain
        rem = n - first
        buf[:rem, 0] += sig[first:] * l_gain
        buf[:rem, 1] += sig[first:] * r_gain


def _add_perc(buf: np.ndarray, start_sec: float, kind: str, amp: float, pan: float = 0.0, rng: np.random.Generator | None = None) -> None:
    rng = rng or np.random.default_rng(0)
    n_total = len(buf)
    if kind == "kick":
        n = int(0.14 * SR)
        t = np.arange(n, dtype=np.float32) / SR
        f = 135.0 * np.exp(-t * 28.0) + 46.0
        ph = 2.0 * np.pi * np.cumsum(f) / SR
        sig = np.sin(ph) * np.exp(-t * 16.0) * amp
    elif kind == "hat":
        n = int(0.05 * SR)
        t = np.arange(n, dtype=np.float32) / SR
        noise = rng.standard_normal(n).astype(np.float32)
        sig = _bandpass(noise, 5500.0, 12000.0) * np.exp(-t * 70.0) * amp
    else:  # wood
        n = int(0.07 * SR)
        t = np.arange(n, dtype=np.float32) / SR
        sig = (np.sin(2.0 * np.pi * 680.0 * t) + 0.4 * np.sin(2.0 * np.pi * 1120.0 * t)) * np.exp(-t * 55.0) * amp

    l_gain = np.float32(np.cos((pan + 1.0) * np.pi * 0.25))
    r_gain = np.float32(np.sin((pan + 1.0) * np.pi * 0.25))
    i0 = int(round(start_sec * SR)) % n_total
    end = i0 + len(sig)
    if end <= n_total:
        buf[i0:end, 0] += sig * l_gain
        buf[i0:end, 1] += sig * r_gain
    else:
        first = n_total - i0
        buf[i0:, 0] += sig[:first] * l_gain
        buf[i0:, 1] += sig[:first] * r_gain
        rem = len(sig) - first
        buf[:rem, 0] += sig[first:] * l_gain
        buf[:rem, 1] += sig[first:] * r_gain


def render_bgm(
    *,
    bpm: float,
    bars: int,
    chords: list[list[int]],
    melody_notes: list[tuple[float, float, int]],
    arp_pattern: list[int],
    lead_timbre: str,
    chord_timbre: str,
    arp_timbre: str,
    perc_mode: str = "none",
    reverb_wet: float = 0.30,
    seed: int = 42,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    beat_sec = 60.0 / bpm
    bar_sec = beat_sec * 4.0
    total_sec = bars * bar_sec
    buf = np.zeros((int(round(total_sec * SR)), 2), dtype=np.float32)

    # 1. 和弦铺底与低音（每小节变化，带轻微左右声像展开）
    for bar in range(bars):
        ch = chords[bar % len(chords)]
        t0 = bar * bar_sec
        _add_note(buf, t0, bar_sec * 0.96, midi_to_hz(ch[0] - 12), 0.24, pan=-0.10, timbre="bass")
        if perc_mode == "battle":
            for b in range(8):
                _add_note(buf, t0 + b * beat_sec * 0.5, beat_sec * 0.45, midi_to_hz(ch[0] - 12), 0.16, pan=-0.05, timbre="bass")
        for idx, note in enumerate(ch):
            pan = -0.35 + 0.70 * (idx / max(1, len(ch) - 1))
            _add_note(buf, t0, bar_sec * 1.02, midi_to_hz(note), 0.13, pan=pan, timbre=chord_timbre)

        # 2. 分解和弦（每半拍或每拍）
        step = 0.5 if len(arp_pattern) >= 8 else 1.0
        for s_idx, deg in enumerate(arp_pattern):
            note = ch[deg % len(ch)] + (12 if deg >= len(ch) else 0)
            pan = -0.45 if s_idx % 2 == 0 else 0.45
            _add_note(buf, t0 + s_idx * step * beat_sec, beat_sec * 0.95, midi_to_hz(note), 0.12, pan=pan, timbre=arp_timbre)

        # 3. 轻打击乐
        if perc_mode == "village":
            _add_perc(buf, t0, "wood", 0.14, pan=-0.2, rng=rng)
            _add_perc(buf, t0 + 2.0 * beat_sec, "wood", 0.11, pan=0.25, rng=rng)
            _add_perc(buf, t0 + 3.5 * beat_sec, "wood", 0.08, pan=-0.15, rng=rng)
        elif perc_mode == "cafe":
            for b in range(4):
                _add_perc(buf, t0 + (b + 0.5) * beat_sec, "hat", 0.07, pan=0.35, rng=rng)
        elif perc_mode == "battle":
            for b in range(4):
                _add_perc(buf, t0 + b * beat_sec, "kick", 0.34, pan=0.0, rng=rng)
                _add_perc(buf, t0 + (b + 0.5) * beat_sec, "hat", 0.13, pan=0.30 if b % 2 else -0.30, rng=rng)
                if b in (1, 3):
                    _add_perc(buf, t0 + b * beat_sec, "wood", 0.18, pan=-0.15, rng=rng)

    # 4. 主旋律（按 8 小节乐句循环并在第 2/3 遍做八度/声像变化）
    phrase_bars = 8
    for cycle in range(bars // phrase_bars):
        base_bar = cycle * phrase_bars
        oct_shift = 12 if (cycle % 3 == 2 and lead_timbre != "lead") else 0
        pan_shift = 0.22 if cycle % 2 == 0 else -0.22
        for beat_off, dur_beats, midi in melody_notes:
            t_start = base_bar * bar_sec + beat_off * beat_sec
            _add_note(
                buf,
                t_start,
                dur_beats * beat_sec,
                midi_to_hz(midi + oct_shift),
                0.22 if oct_shift == 0 else 0.16,
                pan=pan_shift,
                timbre=lead_timbre,
            )

    buf = _stereo_reverb(buf, wet=reverb_wet)
    # 轻微平滑压缩保证 RMS 落在 -16 ~ -20 dBFS
    peak = float(np.max(np.abs(buf))) or 1.0
    buf = np.tanh((buf / peak) * 1.45).astype(np.float32)
    return buf


def generate_all_bgms() -> list[Path]:
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    specs = {
        # 1. 神社夜晚：静谧、月光、D Hirajoshi（约 70.6s）
        "shrine_night": dict(
            bpm=68.0,
            bars=20,
            chords=[[50, 57, 62, 65], [46, 53, 58, 62], [48, 55, 60, 64], [45, 52, 57, 62]],
            melody_notes=[
                (0, 2.5, 74), (3, 1.0, 76), (4, 3.0, 77), (7, 1.0, 74),
                (8, 2.0, 69), (10, 2.0, 70), (12, 3.5, 69),
                (16, 2.0, 74), (18, 2.0, 77), (20, 2.5, 81), (23, 1.0, 77),
                (24, 2.0, 76), (26, 2.0, 74), (28, 3.5, 69),
            ],
            arp_pattern=[0, 2, 3, 2, 1, 3, 2, 1],
            lead_timbre="flute",
            chord_timbre="pad",
            arp_timbre="bell",
            perc_mode="none",
            reverb_wet=0.38,
            seed=101,
        ),
        # 2. 主菜单：怀旧温暖八音盒/竖琴（约 75.8s）
        "main_menu": dict(
            bpm=76.0,
            bars=24,
            chords=[[55, 59, 62, 67], [52, 55, 59, 64], [48, 55, 60, 64], [50, 57, 62, 66]],
            melody_notes=[
                (0, 1.5, 79), (1.5, 0.5, 81), (2, 2.0, 83), (4, 2.0, 79), (6, 2.0, 76),
                (8, 1.5, 74), (9.5, 0.5, 76), (10, 2.0, 79), (12, 3.5, 74),
                (16, 1.5, 76), (17.5, 0.5, 79), (18, 2.0, 81), (20, 2.0, 83), (22, 2.0, 79),
                (24, 2.0, 76), (26, 2.0, 74), (28, 3.5, 79),
            ],
            arp_pattern=[0, 1, 2, 3, 2, 1, 3, 2],
            lead_timbre="bell",
            chord_timbre="pad",
            arp_timbre="pluck",
            perc_mode="none",
            reverb_wet=0.34,
            seed=102,
        ),
        # 3. 魔法森林：神秘微光、轻灵风铃与拨弦（约 68.6s）
        "forest": dict(
            bpm=84.0,
            bars=24,
            chords=[[52, 59, 64, 67], [48, 55, 60, 67], [50, 57, 62, 66], [47, 54, 59, 66]],
            melody_notes=[
                (0, 1.0, 76), (1, 1.0, 79), (2, 1.5, 83), (3.5, 0.5, 81), (4, 2.0, 79), (6, 2.0, 74),
                (8, 1.5, 76), (9.5, 0.5, 74), (10, 2.0, 71), (12, 3.5, 76),
                (16, 1.0, 79), (17, 1.0, 81), (18, 2.0, 83), (20, 1.5, 86), (21.5, 0.5, 83), (22, 2.0, 79),
                (24, 2.0, 78), (26, 2.0, 74), (28, 3.5, 76),
            ],
            arp_pattern=[0, 3, 1, 2, 4, 2, 1, 3],
            lead_timbre="flute",
            chord_timbre="pad",
            arp_timbre="bell",
            perc_mode="none",
            reverb_wet=0.36,
            seed=103,
        ),
        # 4. 人间之里（自宅与市集）：日常明快和风五声（约 70.0s）
        "village": dict(
            bpm=96.0,
            bars=28,
            chords=[[48, 55, 60, 64], [53, 57, 60, 65], [55, 59, 62, 67], [57, 60, 64, 69]],
            melody_notes=[
                (0, 1.0, 72), (1, 1.0, 74), (2, 1.0, 76), (3, 1.0, 79), (4, 2.0, 81), (6, 2.0, 79),
                (8, 1.0, 76), (9, 1.0, 74), (10, 2.0, 72), (12, 3.0, 74),
                (16, 1.0, 79), (17, 1.0, 81), (18, 1.5, 84), (19.5, 0.5, 81), (20, 2.0, 79), (22, 2.0, 76),
                (24, 1.5, 74), (25.5, 0.5, 76), (26, 2.0, 74), (28, 3.5, 72),
            ],
            arp_pattern=[0, 2, 1, 3, 2, 3, 1, 2],
            lead_timbre="pluck",
            chord_timbre="rhodes",
            arp_timbre="pluck",
            perc_mode="village",
            reverb_wet=0.25,
            seed=104,
        ),
        # 5. 咖啡店：温暖七和弦电钢轻爵士（约 70.2s）
        "cafe": dict(
            bpm=82.0,
            bars=24,
            chords=[[53, 57, 60, 64], [50, 57, 60, 64], [55, 58, 62, 65], [48, 55, 58, 64]],
            melody_notes=[
                (0, 2.0, 76), (2, 1.5, 77), (3.5, 0.5, 76), (4, 2.5, 72), (7, 1.0, 74),
                (8, 2.0, 76), (10, 2.0, 74), (12, 3.5, 72),
                (16, 1.5, 77), (17.5, 0.5, 79), (18, 2.0, 81), (20, 2.0, 77), (22, 2.0, 76),
                (24, 2.0, 74), (26, 2.0, 72), (28, 2.0, 69), (30, 2.0, 72),
            ],
            arp_pattern=[0, 2, 3, 1, 2, 3, 1, 0],
            lead_timbre="rhodes",
            chord_timbre="pad",
            arp_timbre="rhodes",
            perc_mode="cafe",
            reverb_wet=0.28,
            seed=105,
        ),
        # 6. 战斗（史莱姆小游戏）：轻快律动复古 RPG 风格（约 65.5s）
        "battle": dict(
            bpm=132.0,
            bars=36,
            chords=[[57, 60, 64, 69], [53, 57, 60, 65], [55, 59, 62, 67], [52, 56, 59, 64]],
            melody_notes=[
                (0, 0.75, 81), (0.75, 0.75, 83), (1.5, 0.5, 84), (2, 1.0, 88), (3, 1.0, 84),
                (4, 1.0, 83), (5, 1.0, 81), (6, 2.0, 79),
                (8, 0.75, 77), (8.75, 0.75, 79), (9.5, 0.5, 81), (10, 1.0, 84), (11, 1.0, 81),
                (12, 2.0, 79), (14, 2.0, 76),
                (16, 1.0, 81), (17, 1.0, 84), (18, 1.0, 88), (19, 1.0, 91),
                (20, 1.5, 88), (21.5, 0.5, 86), (22, 2.0, 84),
                (24, 1.0, 83), (25, 1.0, 81), (26, 1.0, 79), (27, 1.0, 76), (28, 3.5, 81),
            ],
            arp_pattern=[0, 1, 2, 3, 2, 1, 3, 2],
            lead_timbre="lead",
            chord_timbre="pad",
            arp_timbre="pluck",
            perc_mode="battle",
            reverb_wet=0.22,
            seed=106,
        ),
    }

    written: list[Path] = []
    for name, cfg in specs.items():
        raw_path = TMP_DIR / f"{name}_raw.wav"
        out_path = MUSIC_DIR / f"{name}.wav"
        print(f"Synthesizing BGM [{name}] ...")
        stereo = render_bgm(**cfg)
        _save_stereo_wav(raw_path, stereo)
        subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools" / "bgm.py"), "prepare", str(raw_path), str(out_path)],
            check=True,
        )
        written.append(out_path)
    return written


def _norm_sfx(stereo: np.ndarray, peak_target: float = 0.708) -> np.ndarray:
    peak = float(np.max(np.abs(stereo))) or 1.0
    out = stereo * (peak_target / peak)
    fade = min(int(0.02 * SR), len(out) // 3)
    if fade > 1:
        out[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
    return out.astype(np.float32)


def generate_all_sfx() -> list[Path]:
    rng = np.random.default_rng(2026)
    out_paths: list[Path] = []

    # 1. click: 温润木质 UI 点击（0.09s）
    n = int(0.09 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    atk = np.minimum(1.0, t / 0.002)
    base = (np.sin(2.0 * np.pi * 880.0 * t) + 0.45 * np.sin(2.0 * np.pi * 1760.0 * t)) * np.exp(-t * 58.0) * atk
    click = np.stack([base, base * 0.96], axis=1)
    p = SFX_DIR / "click.wav"
    _save_stereo_wav(p, _norm_sfx(click))
    out_paths.append(p)

    # 2. page: 纸张轻翻（0.18s）
    n = int(0.18 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    noise_l = _bandpass(rng.standard_normal(n).astype(np.float32), 1400.0, 5200.0)
    noise_r = _bandpass(rng.standard_normal(n).astype(np.float32), 1600.0, 5600.0)
    env = np.minimum(1.0, t / 0.004) * np.exp(-t * 18.0) * (0.7 + 0.3 * np.sin(np.pi * t / 0.18))
    page = np.stack([noise_l * env, noise_r * env], axis=1)
    p = SFX_DIR / "page.wav"
    _save_stereo_wav(p, _norm_sfx(page))
    out_paths.append(p)

    # 3. door: 和式木拉门滑动 + 轻扣（0.45s）
    n = int(0.45 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    slide_l = _bandpass(rng.standard_normal(n).astype(np.float32), 260.0, 1200.0) * np.minimum(1.0, t / 0.005) * np.exp(-t * 6.5)
    slide_r = _bandpass(rng.standard_normal(n).astype(np.float32), 300.0, 1300.0) * np.minimum(1.0, t / 0.005) * np.exp(-t * 6.5)
    # 0.28s 处轻扣声
    clack_t = np.maximum(0.0, t - 0.26)
    clack_mask = (t >= 0.26).astype(np.float32)
    clack = (np.sin(2.0 * np.pi * 240.0 * clack_t) + 0.5 * np.sin(2.0 * np.pi * 520.0 * clack_t)) * np.exp(-clack_t * 42.0) * clack_mask * 1.4
    door = np.stack([slide_l + clack, slide_r + clack * 0.92], axis=1)
    p = SFX_DIR / "door.wav"
    _save_stereo_wav(p, _norm_sfx(door))
    out_paths.append(p)

    # 4. step: 两步碎石/石板脚步声（0.34s）
    n = int(0.34 * SR)
    t = np.arange(n, dtype=np.float32) / SR
    step_l = np.zeros(n, dtype=np.float32)
    step_r = np.zeros(n, dtype=np.float32)
    for offset, pan_l, pan_r in [(0.0, 0.95, 0.80), (0.17, 0.80, 0.95)]:
        dt_s = np.maximum(0.0, t - offset)
        mask = (t >= offset).astype(np.float32)
        thud = np.sin(2.0 * np.pi * 155.0 * dt_s) * np.exp(-dt_s * 34.0) * mask
        grit = _bandpass(rng.standard_normal(n).astype(np.float32), 1100.0, 3800.0) * np.exp(-dt_s * 40.0) * mask * 0.55
        s = (thud + grit) * np.minimum(1.0, dt_s / 0.003)
        step_l += s * pan_l
        step_r += s * pan_r
    p = SFX_DIR / "step.wav"
    _save_stereo_wav(p, _norm_sfx(np.stack([step_l, step_r], axis=1)))
    out_paths.append(p)

    return out_paths


def main() -> int:
    bgms = generate_all_bgms()
    sfx = generate_all_sfx()
    # 清理临时 raw 目录
    if TMP_DIR.exists():
        for f in TMP_DIR.glob("*"):
            f.unlink()
        TMP_DIR.rmdir()
    print("\n=== bgm.py analyze 全量 BGM 体检 ===")
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools" / "bgm.py"), "analyze", *[str(p) for p in sorted(MUSIC_DIR.glob("*.wav"))]],
        check=True,
    )
    print(f"\n生成完成：{len(bgms)} 首 BGM + {len(sfx)} 类 SFX（均为 [占位/Python合成]）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
