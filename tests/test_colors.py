import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quizbot import colors


class ColorsTest(unittest.TestCase):
    def test_color_raw(self):
        self.assertEqual(colors.color("04"), "\x0304")

    def test_red(self):
        self.assertEqual(colors.RED, "\x0304")

    def test_black(self):
        self.assertEqual(colors.BLACK, "\x0301")

    def test_bold(self):
        self.assertEqual(colors.BOLD, "\x02")

    def test_reset(self):
        self.assertEqual(colors.RESET, "\x0F")


if __name__ == "__main__":
    unittest.main()
