import os
import unittest
from unittest.mock import patch
from bot import emoji_debug as m


class Fake:
    def __init__(self):
        self.calls = []
    def call(self, method, **payload):
        self.calls.append((method, payload))


class ReproTests(unittest.TestCase):
    def setUp(self):
        self.log = patch.object(m, "event")
        self.log.start()
        self.addCleanup(self.log.stop)
    def test_inline_results(self):
        api = Fake()
        m.handle(api, {"inline_query": {"query": "test", "id": "q"}})
        self.assertEqual(len(api.calls[0][1]["results"]), 4)
    def test_modes(self):
        for mode, (fmt, skip) in m.MODES.items():
            with self.subTest(mode=mode):
                payload = m.rich(0, mode)
                self.assertIn(fmt, payload)
                self.assertEqual(payload.get("skip_entity_detection", False), skip)
                for target in ({"inline_message_id": "x"},
                               {"message": {"chat": {"id": 1}, "message_id": 2}}):
                    api = Fake()
                    m.handle(api, {"callback_query": {"id": "c", "data": f"{m.PREFIX}{mode}:0", **target}})
                    self.assertEqual([x[0] for x in api.calls], ["answerCallbackQuery", "editMessageText"])
                    self.assertEqual(api.calls[1][1]["rich_message"], m.rich(1, mode))
    def test_direct_reply(self):
        for command in ("/rich", "/richreply"):
            api = Fake()
            m.handle(api, {"message": {"text": command, "chat": {"id": 1, "type": "group"}, "message_id": 2}})
            self.assertEqual(api.calls[0][0], "sendRichMessage")
            self.assertEqual("reply_parameters" in api.calls[0][1], command == "/richreply")
    def test_no_raw_identifiers(self):
        cleaned = m.scrub({"chat_id": 123, "from": {"id": 234}, "reply_to_message": {"text": "secret"}})
        self.assertNotEqual(cleaned["chat_id"], 123)
        self.assertNotIn("from", cleaned)
        self.assertTrue(cleaned["reply_to_message_present"])


if __name__ == "__main__":
    unittest.main()
