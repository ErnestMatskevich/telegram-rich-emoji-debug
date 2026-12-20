"""Protect the diagnostic TL probe against accidental ID/constructor drift."""
import re
import struct
import unittest
from pathlib import Path

from bot.emoji_debug import EMOJI

ROOT = Path(__file__).resolve().parents[1]


class TraceTests(unittest.TestCase):
    def test_wire_probe_matches_tl_schema_and_bot(self):
        patch = (ROOT / "patches/tdlib-trace.patch").read_text()
        match = re.search(r'probe_tl\("((?:\\x[0-9a-f]{2})+)", (\d+)\)', patch)
        self.assertIsNotNone(match)
        pattern = bytes.fromhex(match.group(1).replace(r"\x", ""))
        self.assertEqual(len(pattern), int(match.group(2)))
        self.assertEqual(pattern, struct.pack("<IQ", 0xA26156C0, int(EMOJI)))
        self.assertIn(EMOJI, patch)

    def test_build_checks_and_applies_both_patches(self):
        script = (ROOT / "scripts/build.sh").read_text()
        dockerfile = (ROOT / "Dockerfile").read_text()
        for name in ("bot-api-trace.patch", "tdlib-trace.patch"):
            self.assertIn("patches/" + name, dockerfile)
            self.assertLess(script.index("apply --check /build-input/" + name),
                            script.index("apply /build-input/" + name))
