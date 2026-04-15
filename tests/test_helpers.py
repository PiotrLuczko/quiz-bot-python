import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quizbot import helpers


def strip_codes(s):
    s = re.sub(r"\x03\d{2}", "", s)
    return re.sub(r"[\x02\x0f\x1d\x1f]", "", s)


class CastPlTest(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(helpers.cast_pl_to_ascii("ąćęłńóśźż"), "acelnoszz")

    def test_mixed(self):
        self.assertEqual(helpers.cast_pl_to_ascii("Łódź jest ładna"), "Łodz jest ladna")

    def test_no_polish(self):
        self.assertEqual(helpers.cast_pl_to_ascii("hello world"), "hello world")

    def test_empty(self):
        self.assertEqual(helpers.cast_pl_to_ascii(""), "")


class IsCharTest(unittest.TestCase):
    def test_letter(self):
        self.assertTrue(helpers.is_char("a"))

    def test_upper(self):
        self.assertTrue(helpers.is_char("Z"))

    def test_polish(self):
        self.assertTrue(helpers.is_char("ą"))

    def test_polish_upper(self):
        self.assertTrue(helpers.is_char("Ł"))

    def test_digit(self):
        self.assertFalse(helpers.is_char("5"))

    def test_space(self):
        self.assertFalse(helpers.is_char(" "))

    def test_special(self):
        self.assertFalse(helpers.is_char("-"))


class MaxWordSizeTest(unittest.TestCase):
    def test_single(self):
        self.assertEqual(helpers.max_word_size("hello"), 5)

    def test_multi(self):
        self.assertEqual(helpers.max_word_size("hi there everyone"), 8)

    def test_with_symbols(self):
        self.assertEqual(helpers.max_word_size("abc-def ghi"), 6)

    def test_polish(self):
        self.assertEqual(helpers.max_word_size("łódź"), 4)

    def test_empty(self):
        self.assertEqual(helpers.max_word_size(""), 0)

    def test_numbers(self):
        self.assertEqual(helpers.max_word_size("123 456"), 0)


class AnswerDottedTest(unittest.TestCase):
    def test_all_letters_become_dots(self):
        out = strip_codes(helpers.answer_dotted("abc"))
        self.assertEqual(out, "...")

    def test_preserves_space(self):
        out = strip_codes(helpers.answer_dotted("a b"))
        self.assertIn(" ", out)

    def test_preserves_nonletter(self):
        out = strip_codes(helpers.answer_dotted("a-b"))
        self.assertIn("-", out)

    def test_exact_dot_count(self):
        out = strip_codes(helpers.answer_dotted("abc"))
        self.assertEqual(out.count("."), 3)


class AnswerDottedNumberTest(unittest.TestCase):
    def test_zero_reveals_only_last(self):
        out = strip_codes(helpers.answer_dotted_number("abcd", 0))
        self.assertIn("d", out)
        self.assertNotIn("a", out)

    def test_reveals_first_n(self):
        out = strip_codes(helpers.answer_dotted_number("abcde", 2))
        self.assertIn("a", out)
        self.assertIn("b", out)

    def test_has_dots(self):
        out = strip_codes(helpers.answer_dotted_number("abcde", 1))
        self.assertIn(".", out)


if __name__ == "__main__":
    unittest.main()
