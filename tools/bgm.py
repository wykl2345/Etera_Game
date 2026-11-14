#!/usr/bin/env python3
"""BGM（及音效）素材检查与预处理 —— 保证放进游戏能听、能循环。

用法：
    python tools/bgm.py analyze <file> [file...]        # 只体检，给结论
    python tools/bgm.py prepare <in> <out.wav>          # 归一化 + 无缝循环，写出新文件

analyze 检查：
  - 格式/时长/声道
  - 峰值与 RMS 响度（BGM 目标：峰值 -3 dBFS 左右、RMS -16~-20 dBFS）
  - 首尾淡入淡出（有淡出 → 循环点会掉进静音）
  - 循环接缝（首尾样本差、首尾 100ms 电平差）
  - 近单声道（左右几乎相同 → 没有声场宽度）
  - 削波与直流偏移

prepare 做三件事：
  1. 削掉首尾静音/淡入淡出，找出真正的内容区间
  2. 峰值归一化到 -3 dBFS
  3. 把尾部 0.5s 用交叉淡化叠到头部，做出真正无缝的循环点

注意：输出是 wav。转 mp3 需要 ffmpeg（`ffmpeg -i in.wav -b:a 192k out.mp3`），
本机没有的话前端 audio.ts 会回退到 .wav（见该文件注释）。
"""
from __future__ import annotations

import sys
import wave
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    print("需要 numpy：.venv/bin/pip install numpy", file=sys.stderr)
    raise SystemExit(2)

TARGET_PEAK = 0.708  # -3 dBFS
FADE_WIN = 0.5       # 循环交叉淡化窗口（秒）
SILENCE_RMS = 1e-4   # 判定静音的 RMS


def load_wav(path: str) -> tuple[np.ndarray, int, int]:
    """读 wav → (n_samples × channels 浮点 -1~1, sample_rate, channels)。"""
    with wave.open(path, "rb") as w:
        ch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sw == 4:
        data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    elif sw == 1:
        data = (np.frombuffer(raw, dtype="<u1").astype(np.float32) - 128.0) / 128.0
    else:
        raise SystemExit(f"不支持的位深：{sw*8} bit")
    return data.reshape(-1, ch), sr, ch


def save_wav(path: str, data: np.ndarray, sr: int) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(data, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(data.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def db(x: float) -> float:
    return 20.0 * np.log10(max(float(x), 1e-12))


def _rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x)))) if x.size else 0.0


def content_bounds(mono: np.ndarray, sr: int) -> tuple[int, int]:
    """找出首个/末个超过静音阈值的位置（按 50ms 窗口平滑，避免单个噪声点）。"""
    win = max(1, sr // 20)
    n = len(mono) // win
    if n == 0:
        return 0, len(mono)
    frames = mono[: n * win].reshape(n, win)
    level = np.sqrt(np.mean(frames ** 2, axis=1))
    loud = np.where(level > SILENCE_RMS * 3)[0]
    if loud.size == 0:
        return 0, len(mono)
    return int(loud[0] * win), int(min(len(mono), (loud[-1] + 1) * win))


def analyze(path: str) -> list[str]:
    data, sr, ch = load_wav(path)
    mono = data.mean(axis=1)
    dur = len(mono) / sr
    peak = float(np.max(np.abs(data)))
    rms = _rms(mono)
    notes: list[str] = []

    notes.append(f"格式 {sr} Hz / {ch} ch / 16 bit / {dur:.2f}s")
    notes.append(f"峰值 {db(peak):.1f} dBFS，RMS {db(rms):.1f} dBFS")

    if peak > 0.999:
        notes.append("⚠ 有削波（峰值触满幅）")
    if db(rms) < -26:
        gain = db(TARGET_PEAK) - db(peak)
        notes.append(f"⚠ 太小声：比 BGM 常规低约 {-db(rms)-18:.0f} dB，建议提升 {gain:+.1f} dB（peak → -3 dBFS）")
    elif db(rms) > -12:
        notes.append("⚠ 太大声/压缩过度：BGM 不该压到这么响")

    # 首尾电平对比：淡出会让循环点掉进静音
    head_tail = min(sr, len(mono) // 4)
    head_rms, tail_rms = _rms(mono[:head_tail]), _rms(mono[-head_tail:])
    win = sr // 2
    first_half, last_half = _rms(mono[:win]), _rms(mono[-win:])
    if tail_rms < head_rms * 0.5 or last_half < first_half * 0.5:
        notes.append(
            f"⚠ 尾部明显衰减（末 0.5s RMS {_rms(mono[-win:])*32768:.0f} vs 首 0.5s {_rms(mono[:win])*32768:.0f}），"
            "循环点会有一次「渐弱—静音—渐强」的空档")
    else:
        notes.append(f"✓ 首尾电平接近（首 0.5s {_rms(mono[:win])*32768:.0f} / 末 0.5s {_rms(mono[-win:])*32768:.0f}）")

    # 接缝：末→首的样本跳变
    jump = abs(float(data[0].mean()) - float(data[-1].mean()))
    seam_ratio = jump / max(peak, 1e-9)
    if seam_ratio > 0.1:
        notes.append(f"⚠ 接缝跳变 {seam_ratio:.0%} 峰值，循环时可能听到咔哒")
    else:
        notes.append(f"✓ 接缝跳变 {seam_ratio:.1%} 峰值，不会咔哒")

    # 近单声道
    if ch >= 2:
        diff = float(np.mean(np.abs(data[:, 0] - data[:, 1])))
        notes.append(
            f"{'⚠' if diff < 0.01 else '✓'} L/R 平均差 {diff:.4f}"
            f"{'（几乎单声道，没有声场宽度）' if diff < 0.01 else ''}")

    dc = float(np.mean(mono))
    if abs(dc) > 0.001:
        notes.append(f"⚠ 直流偏移 {dc:+.4f}")

    start, end = content_bounds(mono, sr)
    if start > sr // 20 or end < len(mono) - sr // 20:
        notes.append(
            f"⚠ 内容区间 {start/sr:.2f}s ~ {end/sr:.2f}s，"
            f"首尾各有 {(start/sr):.2f}s / {((len(mono)-end)/sr):.2f}s 静音或淡入淡出")

    return notes


def prepare(src: str, dst: str, fade: float = FADE_WIN) -> None:
    data, sr, _ = load_wav(src)
    mono = data.mean(axis=1)
    start, end = content_bounds(mono, sr)
    # 留 50ms 余量，避免切掉起音
    pad = sr // 20
    start = max(0, start - pad)
    end = min(len(mono), end + pad)
    data = data[start:end]

    # 归一化到目标峰值
    peak = float(np.max(np.abs(data)))
    if peak > 0:
        data = data * (TARGET_PEAK / peak)

    # 尾部叠到头部：把最后 fade 秒用上升斜坡混进开头，循环点即连续
    w = min(int(fade * sr), len(data) // 4)
    if w > 8:
        head = data[:w].copy()
        tail = data[-w:]
        ramp = np.linspace(0.0, 1.0, w, dtype=np.float32)[:, None]
        data[:w] = tail * (1.0 - ramp) + head * ramp
        data = data[:-w]

    save_wav(dst, data, sr)
    peak_db = db(float(np.max(np.abs(data))))
    print(f"✓ 写出 {dst}（{len(data)/sr:.2f}s，峰值 {peak_db:.1f} dBFS，已做 {w/sr:.2f}s 循环交叉淡化）")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == "analyze":
        bad = 0
        for p in argv[2:]:
            print(f"── {p}")
            for note in analyze(p):
                print("  " + note)
                if note.startswith("⚠"):
                    bad += 1
            print()
        return 0 if bad == 0 else 1
    if cmd == "prepare" and len(argv) >= 4:
        prepare(argv[2], argv[3])
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
