import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quizbot import db

EXAMPLE_QUESTIONS = os.path.join(db.ROOT, "quiz_questions.example.sqlite")
EXAMPLE_RANKING = os.path.join(db.ROOT, "quiz_ranking.example.sqlite")
MINIMUM_EXAMPLE_QUESTIONS = 20


class ExampleDatabasesTest(unittest.TestCase):
    """The repository ships example databases instead of the real ones, whose
    questions and nicks belong to the players: a fresh clone must run with them."""

    def test_example_questions_can_be_asked(self):
        self.assertTrue(os.path.exists(EXAMPLE_QUESTIONS), "no example question database")
        questions = db.get_questions(EXAMPLE_QUESTIONS)
        self.assertGreaterEqual(len(questions), MINIMUM_EXAMPLE_QUESTIONS)
        for question in questions:
            self.assertTrue(question["question"] and question["answer"], question)

    def test_example_ranking_starts_empty_and_keeps_scores(self):
        self.assertTrue(os.path.exists(EXAMPLE_RANKING), "no example ranking database")
        with tempfile.TemporaryDirectory() as directory:
            ranking = shutil.copy(EXAMPLE_RANKING, directory)
            self.assertEqual(db.get_top_players(10, ranking), [])
            db.save_user_score("alice", 1, ranking)
            self.assertEqual(db.get_top_players(10, ranking), [db.RankedPlayer(1, "alice", 1)])


if __name__ == "__main__":
    unittest.main()
