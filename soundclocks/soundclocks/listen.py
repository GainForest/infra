"""What a computer names in a recording: BirdNET 3.0 (Apache 2.0), at the cut-off, for the place the recorder stands."""
import json
import pathlib

MODEL = "BirdNET 3.0"
CUTOFF = 0.5
HUMAN = "Homo sapiens_Human"
#: Any trace of a voice keeps a recording from being played from the species view.
VOICE = 0.01
#: How likely a species has to be at a place, in any week of the year, to be named there.
LIKELY = 0.03
SHOWN = frozenset(json.loads(pathlib.Path(__file__).with_name("may-show.json").read_text(encoding="utf-8"))["names"])


def may_show(label: str) -> bool:
    return label.partition("_")[0] in SHOWN


def gathered(rows, count: int) -> list[tuple[bool, tuple[tuple[str, float, float], ...]]]:
    """The model's rows, one for each three seconds and species, as each recording's: whether a voice may be in it, and each
    species that may be shown, once, at the second it was surest of. A species that may not leaves no trace here or after."""
    voices, best = [False] * count, [{} for _ in range(count)]
    for at, second, label, score in rows:
        if label == HUMAN:
            voices[at] = voices[at] or score >= VOICE
        elif score >= CUTOFF and may_show(label) and score > best[at].get(label, (0, 0))[0]:
            best[at][label] = (score, second)
    return [(voice, tuple(sorted((label, round(score, 3), round(second, 1)) for label, (score, second) in one.items()))) for voice, one in zip(voices, best)]


class Ear:
    """The model, kept open for a run."""

    def __init__(self, workers: int):
        import birdnet

        self.places = birdnet.load("geo", "3.0", "onnx")
        self.near: dict[tuple[float, float], tuple[frozenset[str], frozenset[str]]] = {}
        model = birdnet.load("acoustic", "3.0", "onnx")
        # Every name over its cut-off: with the ten surest alone, a trace of a voice could be lost behind ten birds.
        self.session = model.predict_session(top_k=None, n_workers=workers, n_producers=1, default_confidence_threshold=CUTOFF, custom_confidence_thresholds={HUMAN: VOICE})

    def __enter__(self):
        self.session.__enter__()
        return self

    def __exit__(self, *error):
        return self.session.__exit__(*error)

    def hear(self, sounds: list) -> list[tuple[bool, tuple[tuple[str, float, float], ...]]]:
        """What is in each of some (samples, rate)."""
        table = self.session.run_arrays(sounds).to_structured_array()
        return gathered(((int(row["input"]), float(row["start_time"]), str(row["species_name"]), float(row["confidence"])) for row in table), len(sounds))

    def lives_near(self, spot: tuple[float, float], label: str) -> bool:
        """Whether a species is likely at a place. The two models name some species differently, so either name will do."""
        spot = (round(spot[0], 2), round(spot[1], 2))
        if spot not in self.near:
            names = [str(name) for name in self.places.predict(*spot, min_confidence=LIKELY).to_structured_array()["species_name"]]
            self.near[spot] = (frozenset(name.partition("_")[0] for name in names), frozenset(name.partition("_")[2].lower() for name in names))
        latin, english = self.near[spot]
        scientific, _, name = label.partition("_")
        return scientific in latin or name.lower() in english
