import struct
import unittest

import numpy as np

from soundclocks import sound


def made(rate: int, seconds: int, extra: int) -> np.ndarray:
    """A made-up recording: noise, a call of 2.2 kHz every few seconds and a hum of 9 kHz that comes and goes."""
    count, noise, x = rate * seconds + extra, [], 1
    for _ in range(count):
        x = x * 48271 % 2147483647
        noise.append(x / 2147483647)
    at = np.arange(count) / rate
    call = np.where(np.floor(at * 2) % 5 == 0, np.sin(2 * np.pi * 2200 * at), 0)
    hum = np.where(np.floor(at / 7) % 2 == 0, np.sin(2 * np.pi * 9000 * at) * 0.3, 0)
    return np.floor((np.array(noise) - 0.5) * 900 + call * 5000 + hum * 4000).astype("<i2")


def wav(samples: np.ndarray, rate: int, said: int | None = None, channels: int = 1, bits: int = 16) -> bytes:
    body = samples.astype("<i2").tobytes()
    head = b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, channels, rate, rate * 2 * channels, 2 * channels, bits)
    return b"RIFF" + struct.pack("<I", 0) + head + b"LIST" + struct.pack("<I", 3) + b"abc\0" + b"data" + struct.pack("<I", len(body) if said is None else said) + body


class Loudness(unittest.TestCase):
    def test_is_the_app_s_own(self):
        # What gainforest-app gives for these recordings (computeRecordingPmn, rounded). On 180 real ones, worked out in the
        # app by the people they belong to, the two gave the same number for every band.
        for (rate, seconds, extra), bands in APP.items():
            with self.subTest(rate=rate, seconds=seconds):
                self.assertEqual(sound.loudness(made(rate, seconds, extra), rate), bands)

    def test_passes_over_a_recording_of_under_half_a_minute(self):
        with self.assertRaises(sound.TooShort):
            sound.loudness(np.zeros(8000 * 29, "<i2"), 8000)

    def test_takes_silence(self):
        self.assertEqual(len(sound.loudness(np.zeros(8000 * 60, "<i2"), 8000)), 5)


class Reading(unittest.TestCase):
    def test_finds_the_sound_after_other_parts(self):
        samples, rate = sound.read_wav(wav(np.arange(100), 8000))
        self.assertEqual((samples.tolist(), rate), (list(range(100)), 8000))

    def test_takes_the_first_channel(self):
        self.assertEqual(sound.read_wav(wav(np.arange(6), 8000, channels=2))[0].tolist(), [0, 2, 4])

    def test_goes_to_the_end_where_the_recorder_wrote_that_there_is_no_sound_or_more_than_there_is(self):
        for said in (0, 10_000):
            self.assertEqual(len(sound.read_wav(wav(np.arange(100), 8000, said))[0]), 100)

    def test_refuses_what_it_cannot_read(self):
        for data in (b"", b"<html>" * 20, wav(np.arange(4), 8000)[:44], wav(np.arange(100), 8000, bits=24)):
            with self.assertRaises(sound.Unreadable):
                sound.read_wav(data)


APP = {
    (48_000, 60, 0): [450, 854, 1174, 876, 503],
    (32_000, 125, 77): [604, 890, 757, 779, 375],
    (48_000, 41, 13): [470, 1154, 1598, 640, 565],
    (16_000, 60, 0): [466, 396, 699, 364, 0],
}


if __name__ == "__main__":
    unittest.main()
