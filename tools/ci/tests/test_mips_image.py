"""Exercise the MIPS image checker using synthetic headers and sparse files."""

from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "check-mips-image.py"


class SizeCheck(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dump = self.root / "mtd"
        self.dump.write_text('mtd0: 00040000 00010000 "pmon"\nmtd3: 007b0000 00010000 "linux"\n')

    def image(self, length, magic=b"", flags=0, name="fw"):
        """Make a TRX fixture with an optional outer header."""
        with (self.root / name).open("wb") as stream:
            if magic:
                stream.write(magic + bytes(10) + b"U2ND" + bytes(14))
            stream.write(struct.pack("<4s6I", b"HDR0", length, 0, flags, 28, 0, 0))
            stream.truncate(stream.tell() - 28 + length)

    def cli(self, code, *extra, model="E3000", estimate=False):
        """Check status and return the combined CLI output."""
        source = ["--estimate"] if estimate else ["--mtd", "mtd"]
        result = subprocess.run([sys.executable, TOOL, "--model", model, *source, *extra, "fw"],
                                cwd=self.root, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode, code, result.stdout)
        return result.stdout

    def test_limit(self):
        self.image(0x7b0000)
        self.assertIn("LAST BLOCK", self.cli(0))
        self.image(0x7b0001)
        self.assertIn("blocks_free=-1", self.cli(1))

    def test_old_builds(self):
        self.image(8053760)
        self.assertIn("headroom=+7168", self.cli(0, "--min-free", "7168"))
        self.assertIn("LOW SPACE", self.cli(1, "--min-free", "7169"))
        self.image(8082432)
        self.assertIn("headroom=-21504", self.cli(1))

    def test_wrapper(self):
        self.image(0x7b0000, b"4200")
        self.assertIn("wrapper=32", self.cli(0, model="E4200v1"))
        self.cli(2)

    def test_small(self):
        for model in ("E1000v2", "E1000v2.1", "M10v2"):
            self.image(3806208, b"M010" if model == "M10v2" else b"E100")
            self.assertIn("ESTIMATE ONLY", self.cli(0, model=model, estimate=True))
            self.image(3884032)
            self.cli(1, model=model, estimate=True)

    def test_actual_geometry(self):
        self.dump.write_text('mtd7: 007a0000 00020000 "linux"\n')
        self.image(8053760)
        self.assertIn("OVER", self.cli(1))

    def test_invalid_dump(self):
        self.image(65536)
        for text in ("", self.dump.read_text() * 2, 'mtd0: 00000123 00010000 "linux"'):
            self.dump.write_text(text)
            self.cli(2)

    def test_invalid_image(self):
        self.image(65536, flags=1)
        self.cli(2)
        self.image(65536, b"61XN")
        with (self.root / "fw").open("r+b") as stream:
            stream.truncate(100)
        self.cli(2)

    def test_multiple(self):
        self.image(0x7b0001)
        self.image(0x790000, name="other")
        self.assertIn("WITHIN", self.cli(1, "other"))
        self.cli(2, "missing")


if __name__ == "__main__":
    unittest.main()
