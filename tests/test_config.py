import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quizbot.config import load_bot_conf, load_channels


class BotConfTest(unittest.TestCase):
    def test_parse(self):
        with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False) as f:
            f.write('server = irc.test\nport = 6667\nssl = false\nnick = "TB"\n')
            path = f.name
        try:
            c = load_bot_conf(path)
            self.assertEqual(c["server"], "irc.test")
            self.assertEqual(c["port"], 6667)
            self.assertFalse(c["ssl"])
            self.assertEqual(c["nick"], "TB")
        finally:
            os.unlink(path)

    def test_missing_uses_defaults(self):
        c = load_bot_conf("/nonexistent/path.conf")
        self.assertEqual(c["port"], 6697)
        self.assertTrue(c["ssl"])


class ChannelsTest(unittest.TestCase):
    def test_parse(self):
        with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False) as f:
            f.write("; comment\n#chan1\n#chan2\n\n")
            path = f.name
        try:
            chans = load_channels(path)
            self.assertEqual(chans, ["#chan1", "#chan2"])
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
