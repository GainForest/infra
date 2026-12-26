"""A recorder's WAV file, and how loud each band of pitch was in it.

The loudness is the GainForest app's own "PMN" (gainforest-app, src/lib/soundscape/pmn.ts and pmn-run.ts), step for
step, so a soundclock made here has the numbers one made in the app has. test_sound.py holds the two together.
"""
import struct

import numpy as np

WINDOW = 384
HALF = WINDOW // 2
SEGMENT_SECONDS = 60
SHORTEST_SECONDS = 30
#: The app's five bands of pitch, by their upper edge in Hz: rumble, low calls, bird song, high calls, insects.
EDGES = (250, 1000, 3000, 8000, float("inf"))

_N = np.arange(WINDOW)
HAMMING = 0.54 - 0.46 * np.cos(2 * np.pi * _N / WINDOW)
HAMMING = HAMMING / HAMMING.sum()


class Unreadable(Exception):
    """Not a recording this can read. Trying again gives the same."""


class TooShort(Unreadable):
    """Under half a minute, which the app passes over too."""


def read_wav(data: bytes) -> tuple[np.ndarray, int]:
    """The first channel as 16-bit samples, and the rate. A recorder that met a card error writes that the file holds no
    sound, over a file that holds all of it: there the sound runs to the file's end."""
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise Unreadable("not a WAV file")
    at, form = 12, None
    while at + 8 <= len(data):
        name, size = data[at : at + 4], struct.unpack_from("<I", data, at + 4)[0]
        at += 8
        if name == b"fmt " and at + 16 <= len(data):
            form = struct.unpack_from("<HHIIHH", data, at)
        elif name == b"data":
            break
        at += size + (size & 1)
    else:
        raise Unreadable("no sound in the file")
    if form is None or form[1] < 1 or form[2] <= 0 or form[5] != 16 or form[0] not in (1, 0xFFFE):
        raise Unreadable("not 16-bit sound")
    channels, rate = form[1], form[2]
    left = len(data) - at
    size = left if size == 0 or size > left else size
    count = size // (2 * channels)
    samples = np.frombuffer(data, dtype="<i2", count=count * channels, offset=at)
    return samples[::channels], rate


def _mean_db(windows: np.ndarray, count: np.ndarray | int) -> np.ndarray:
    return 10 * np.log10(windows / count)


def _roll(values: np.ndarray, width: int) -> np.ndarray:
    """The mean in decibels of a window that is cut at the ends, along the first axis."""
    # A count of thousands is past what a float holds as a power: infinite there as in the app, and the first one wins.
    linear, reach, n = 10 ** (values / 10), width // 2, len(values)
    total = np.zeros_like(linear)
    count = np.zeros((n,) + (1,) * (values.ndim - 1))
    for step in range(-reach, reach + 1):
        to = slice(max(0, -step), min(n, n - step))
        of = slice(max(0, step), min(n, n + step))
        total[to] += linear[of]
        count[to] += 1
    return _mean_db(total, count)


def _mode(rolled: np.ndarray) -> np.ndarray:
    """The commonest level of each row, from a histogram of 99 bins."""
    low, high = rolled.min(axis=1), rolled.max(axis=1)
    modes = low.copy()
    for row in np.flatnonzero(low != high):
        width = (high[row] - low[row]) / 99
        bins = np.clip(np.floor((rolled[row] - low[row]) / width), 0, 98).astype(np.intp)
        counts = np.bincount(bins, minlength=99).astype(float)
        modes[row] = low[row] + (int(np.argmax(_roll(counts, 5))) + 0.5) * width
    return modes


def _threshold(less: np.ndarray) -> np.ndarray:
    """A cell stands where its 9 by 3 neighbourhood is over 3 dB, and is the least of that neighbourhood elsewhere."""
    padded = np.pad(less, ((4, 4), (1, 1)))
    summed = np.zeros((padded.shape[0] + 1, padded.shape[1] + 1))
    summed[1:, 1:] = np.cumsum(np.cumsum(10 ** (padded / 10), axis=1), axis=0)
    box = summed[9:, 3:] - summed[:-9, 3:] - summed[9:, :-3] + summed[:-9, :-3]
    rows, cols = less.shape
    least = padded[:rows].copy()
    for step in range(1, 9):
        np.minimum(least, padded[step : step + rows], out=least)
    least = np.minimum(np.minimum(least[:, :cols], least[:, 1 : cols + 1]), least[:, 2 : cols + 2])
    return np.where(10 * np.log10(box / 27) > 3, less, least)


def _segment(samples: np.ndarray, rate: int) -> np.ndarray:
    loudest = np.abs(samples).max(initial=0)
    steps = (len(samples) - WINDOW) // WINDOW + 1
    if steps <= 0:
        raise TooShort("no whole window of sound")
    frames = samples[: steps * WINDOW].reshape(steps, WINDOW) * (1 / loudest if loudest > 0 else 0) * HAMMING
    level = np.abs(np.fft.rfft(frames, axis=1)[:, :HALF]).T
    top = level.max()
    level = 20 * np.log10(level * (1 / top if top > 0 else 0) + 1e-10)
    noise = _roll(_mode(np.maximum(_roll(level, 3), -90)), 5)
    kept = _threshold(np.maximum(0, level - noise[:, None]))
    whole = (rate * SEGMENT_SECONDS - WINDOW) // WINDOW + 1
    return kept.sum(axis=1) * (whole / steps if whole > steps else 1)


def loudness(samples: np.ndarray, rate: int) -> list[int]:
    """How loud each of the five bands was above its own noise, in whole numbers, as the app keeps them."""
    whole, minutes = rate * SEGMENT_SECONDS, len(samples) // (rate * SEGMENT_SECONDS)
    if minutes < 1 and len(samples) < rate * SHORTEST_SECONDS:
        raise TooShort("under half a minute")
    size = whole if minutes >= 1 else len(samples) // WINDOW * WINDOW
    most = np.zeros(HALF)
    with np.errstate(over="ignore"):
        for n in range(max(1, minutes)):
            most = np.maximum(most, _segment(samples[n * size : (n + 1) * size].astype(np.float64) / 32768, rate))
    pitch = np.arange(1, HALF + 1) * rate / WINDOW
    bands, low = [], 0.0
    for high in EDGES:
        inside = most[(pitch > low) & (pitch <= high)]
        bands.append(int(np.floor(inside.max() + 0.5)) if len(inside) else 0)
        low = high
    return bands
