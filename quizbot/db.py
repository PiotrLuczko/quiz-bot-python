import datetime as dt
import logging
import os
import sqlite3
from collections import namedtuple

log = logging.getLogger("quizbot.db")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_QUESTIONS = os.path.join(ROOT, "quiz_questions.sqlite")
DB_RANKING = os.path.join(ROOT, "quiz_ranking.sqlite")

RankedPlayer = namedtuple("RankedPlayer", "name score")


def get_questions(path=None):
    path = path or DB_QUESTIONS
    conn = sqlite3.connect(path)
    try:
        cur = conn.execute(
            "SELECT id, question, answer FROM quiz_questions "
            "WHERE used = 0 AND active = 1 ORDER BY RANDOM() LIMIT 500"
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    if not rows:
        raise RuntimeError("no result")

    return [{"id": r[0], "question": r[1], "answer": r[2]} for r in rows]


def save_user_score(nick, score, path=None):
    path = path or DB_RANKING
    conn = sqlite3.connect(path)
    try:
        cur = conn.execute("SELECT score FROM quiz_ranking WHERE name = ?", (nick,))
        row = cur.fetchone()
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if row is None:
            conn.execute(
                "INSERT INTO quiz_ranking (name, score, created_at) VALUES (?, ?, ?)",
                (nick, score, now),
            )
            conn.commit()
            return {"user": nick, "score": score}
        conn.execute(
            "UPDATE quiz_ranking SET score = score + ?, updated_at = ? WHERE name = ?",
            (score, now, nick),
        )
        conn.commit()
        return {"user": nick, "score": row[0] + score}
    finally:
        conn.close()


def get_top_players(limit, path=None):
    path = path or DB_RANKING
    conn = sqlite3.connect(path)
    try:
        cur = conn.execute(
            "SELECT name, score FROM quiz_ranking WHERE deleted_at IS NULL "
            "ORDER BY score DESC, name ASC LIMIT ?",
            (limit,),
        )
        return [RankedPlayer(name, score) for name, score in cur.fetchall()]
    finally:
        conn.close()
