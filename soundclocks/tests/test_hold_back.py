import pathlib
import tempfile
import unittest

from soundclocks import hold_back

DID, OTHER = "did:plc:madeupforest", "did:plc:madeupother"
COMMON, SOUGHT, TOO = "Pycnonotus barbatus", "Psittacus erithacus", "Copsychus malabaricus"


class HoldBack(unittest.TestCase):
    def held(self, text, account=DID):
        return [latin for latin in (COMMON, SOUGHT, TOO) if hold_back.HoldBack(text).of(account)(latin)]

    def test_is_off_until_somebody_writes_a_line(self):
        with tempfile.TemporaryDirectory() as made:
            folder = pathlib.Path(made)
            self.assertEqual(hold_back.read(folder).wishes, set())
            (folder / hold_back.FILE).write_text("# nothing yet\n\n")
            self.assertEqual(hold_back.read(folder).wishes, set())
            (folder / hold_back.FILE).write_text("trade-lists  # since the community asked\n")
            self.assertGreater(len(hold_back.read(folder).wishes), 1000)

    def test_holds_back_the_trade_lists_or_one_species_everywhere_or_at_one_community(self):
        for text, here, there in (("trade-lists", [SOUGHT, TOO], [SOUGHT, TOO]), (f"{DID} trade-lists", [SOUGHT, TOO], []), (COMMON, [COMMON], [COMMON]), (f"{DID} {COMMON}\n{OTHER} {SOUGHT}", [COMMON], [SOUGHT])):
            self.assertEqual((self.held(text), self.held(text, OTHER)), (here, there), text)

    def test_stops_at_a_line_it_cannot_read_and_does_not_repeat_it(self):
        for line in (DID, "Psitacus erithacus", "trade lists", f"{DID} Grey Parrot", f"{SOUGHT} {DID}"):
            with self.assertRaises(hold_back.Unclear) as stopped:
                hold_back.HoldBack(f"{COMMON}\n{line}")
            self.assertEqual(str(stopped.exception), "hold-back.txt, line 2: neither a species of the model nor trade-lists")


if __name__ == "__main__":
    unittest.main()
