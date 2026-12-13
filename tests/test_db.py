import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quizbot import db


class DBTest(unittest.TestCase):
    def setUp(self):
        fd, self.q_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        fd, self.r_path = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)

        c = sqlite3.connect(self.q_path)
        c.execute("""CREATE TABLE quiz_questions (
            id INTEGER, author TEXT, question TEXT, answer TEXT,
            active INTEGER, used INTEGER, created_at TEXT, updated_at TEXT, deleted_at TEXT) STRICT""")
        c.executemany(
            "INSERT INTO quiz_questions (id, question, answer, active, used) VALUES (?, ?, ?, ?, ?)",
            [(1, "Q1?", "a1", 1, 0), (2, "Q2?", "a2", 1, 0), (3, "Used?", "a3", 1, 1)],
        )
        c.commit()
        c.close()

        c = sqlite3.connect(self.r_path)
        c.execute("""CREATE TABLE quiz_ranking (
            name TEXT NOT NULL, score INTEGER NOT NULL DEFAULT 1,
            created_at TEXT, updated_at TEXT, deleted_at TEXT) STRICT""")
        c.commit()
        c.close()

    def tearDown(self):
        os.unlink(self.q_path)
        os.unlink(self.r_path)

    def test_get_questions_filters_used(self):
        qs = db.get_questions(self.q_path)
        self.assertEqual(len(qs), 2)
        ids = {q["id"] for q in qs}
        self.assertEqual(ids, {1, 2})

    def test_get_questions_raises_when_empty(self):
        c = sqlite3.connect(self.q_path)
        c.execute("UPDATE quiz_questions SET used = 1")
        c.commit()
        c.close()
        with self.assertRaises(RuntimeError):
            db.get_questions(self.q_path)

    def test_save_user_score_insert(self):
        resp = db.save_user_score("alice", 5, self.r_path)
        self.assertEqual(resp, {"user": "alice", "score": 5})
        c = sqlite3.connect(self.r_path)
        row = c.execute("SELECT score FROM quiz_ranking WHERE name = ?", ("alice",)).fetchone()
        c.close()
        self.assertEqual(row[0], 5)

    def test_save_user_score_update(self):
        db.save_user_score("bob", 3, self.r_path)
        resp = db.save_user_score("bob", 7, self.r_path)
        self.assertEqual(resp["score"], 10)

    def test_get_top_players_orders_by_score_descending(self):
        self.insert_player("alice", 5)
        self.insert_player("bob", 9)
        self.insert_player("carol", 7)
        top = db.get_top_players(2, self.r_path)
        self.assertEqual(top, [db.RankedPlayer(1, "bob", 9), db.RankedPlayer(2, "carol", 7)])

    def test_get_top_players_skips_deleted(self):
        self.insert_player("bob", 9, deleted_at="2026-01-01T00:00:00Z")
        self.insert_player("alice", 5)
        top = db.get_top_players(10, self.r_path)
        self.assertEqual(top, [db.RankedPlayer(1, "alice", 5)])

    def test_get_top_players_breaks_ties_by_name(self):
        self.insert_player("zoe", 3)
        self.insert_player("adam", 3)
        top = db.get_top_players(10, self.r_path)
        self.assertEqual([player.name for player in top], ["adam", "zoe"])

    def test_get_top_players_empty_ranking(self):
        self.assertEqual(db.get_top_players(10, self.r_path), [])

    def test_place_with_player_above_in_the_middle(self):
        self.insert_player("alice", 9)
        self.insert_player("bob", 7)
        self.insert_player("carol", 5)
        places = db.get_place_with_player_above("carol", self.r_path)
        self.assertEqual(places, [db.RankedPlayer(2, "bob", 7), db.RankedPlayer(3, "carol", 5)])

    def test_place_of_the_leader_has_nobody_above(self):
        self.insert_player("alice", 9)
        self.insert_player("bob", 7)
        places = db.get_place_with_player_above("alice", self.r_path)
        self.assertEqual(places, [db.RankedPlayer(1, "alice", 9)])

    def test_place_of_unknown_nick_is_empty(self):
        self.insert_player("alice", 9)
        self.assertEqual(db.get_place_with_player_above("nobody", self.r_path), [])

    def test_place_follows_tie_order(self):
        self.insert_player("zoe", 3)
        self.insert_player("adam", 3)
        places = db.get_place_with_player_above("zoe", self.r_path)
        self.assertEqual(places, [db.RankedPlayer(1, "adam", 3), db.RankedPlayer(2, "zoe", 3)])

    def test_place_skips_deleted_players(self):
        self.insert_player("ghost", 99, deleted_at="2026-01-01T00:00:00Z")
        self.insert_player("alice", 9)
        places = db.get_place_with_player_above("alice", self.r_path)
        self.assertEqual(places, [db.RankedPlayer(1, "alice", 9)])

    def insert_player(self, name, score, deleted_at=None):
        c = sqlite3.connect(self.r_path)
        c.execute(
            "INSERT INTO quiz_ranking (name, score, deleted_at) VALUES (?, ?, ?)",
            (name, score, deleted_at),
        )
        c.commit()
        c.close()


if __name__ == "__main__":
    unittest.main()
