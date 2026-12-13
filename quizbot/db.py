import datetime as dt
import logging
import os
import sqlite3
from collections import namedtuple

log = logging.getLogger("quizbot.db")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_QUESTIONS = os.path.join(ROOT, "quiz_questions.sqlite")
DB_RANKING = os.path.join(ROOT, "quiz_ranking.sqlite")

RankedPlayer = namedtuple("RankedPlayer", "position name score")

# Every ranking query numbers places the same way, so a player's own place
# always agrees with the top list.
_RANKED_PLAYERS = """
    WITH ranked AS (
        SELECT ROW_NUMBER() OVER (ORDER BY score DESC, name ASC) AS position, name, score
        FROM quiz_ranking WHERE deleted_at IS NULL
    )
"""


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
    return _query_ranking(
        _RANKED_PLAYERS + "SELECT position, name, score FROM ranked ORDER BY position LIMIT :limit",
        {"limit": limit}, path)


def get_place_with_player_above(nick, path=None):
    """[player above nick, nick]; just [nick] for the leader; [] when nick
    has no points."""
    return _query_ranking(
        _RANKED_PLAYERS + """
        SELECT position, name, score FROM ranked
        WHERE position BETWEEN (SELECT position FROM ranked WHERE name = :nick) - 1
                           AND (SELECT position FROM ranked WHERE name = :nick)
        ORDER BY position""",
        {"nick": nick}, path)


def _query_ranking(sql, params, path):
    conn = sqlite3.connect(path or DB_RANKING)
    try:
        return [RankedPlayer(*row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()
