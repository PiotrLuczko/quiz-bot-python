import os
import tempfile
import threading
import unittest

from quizbot import onoff

WAIT = 5  # seconds; upper bound, the test continues as soon as the state is reached


class OnOffTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = os.path.join(directory.name, "onoff.conf")

    def write(self, content):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(content)

    def test_on_and_off_values(self):
        for content, expected in [
            ("enabled = on\n", True),
            ("enabled = off\n", False),
            ("# komentarz\nENABLED=Off\n", False),
            ('enabled = "no"\n', False),
            ("enabled = tak\n", True),
        ]:
            with self.subTest(content=content):
                self.write(content)
                self.assertEqual(onoff.is_enabled(self.path), expected)

    def test_missing_file_means_on(self):
        self.assertTrue(onoff.is_enabled(self.path))

    def test_unknown_value_means_on(self):
        self.write("enabled = moze\n")

        self.assertTrue(onoff.is_enabled(self.path))

    def test_waits_until_switched_on(self):
        self.write("enabled = off\n")
        checks = []

        def sleep(_seconds):
            checks.append(True)
            if len(checks) == 3:
                self.write("enabled = on\n")

        onoff.wait_until_enabled(self.path, interval=30, sleep=sleep)

        self.assertEqual(len(checks), 3)

    def test_does_not_wait_when_on(self):
        self.write("enabled = on\n")

        onoff.wait_until_enabled(self.path, sleep=self.fail)

    def test_watcher_reports_switch_off(self):
        self.write("enabled = on\n")
        switched_off = threading.Event()
        onoff.watch_for_disable(switched_off.set, self.path, interval=0.01)

        self.write("enabled = off\n")

        self.assertTrue(switched_off.wait(WAIT))


if __name__ == "__main__":
    unittest.main()
