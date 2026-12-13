"""End-to-end tests: real Bot driving a real IRCClient against a fake IRC server."""
import os
import sys
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from quizbot.bot import Bot
import quizbot.bot as bot_mod
from fake_irc_server import FakeIRCServer
from irc_formatting import strip_codes
from quizbot.ranking import TOPIC_PREFIX
from ranking_fixtures import PLAYERS, place_with_player_above_from, top_players_from


def make_questions(qs=None):
    qs = qs or [{"id": 1, "question": "Stolica Polski?", "answer": "warszawa"}]

    def get_questions():
        return list(qs)

    return get_questions


def make_save_recorder():
    saved = []

    def save_user_score(nick, score):
        saved.append((nick, score))
        return {"user": nick, "score": score}

    return save_user_score, saved


class E2EBase(unittest.TestCase):
    def setUp(self):
        self._old = (bot_mod.CRON_INTERVAL, bot_mod.NEXT_QUESTION_DELAY,
                     bot_mod.TOPIC_FIRST_REFRESH_DELAY)

    def tearDown(self):
        (bot_mod.CRON_INTERVAL, bot_mod.NEXT_QUESTION_DELAY,
         bot_mod.TOPIC_FIRST_REFRESH_DELAY) = self._old
        try:
            self.bot.irc.close()
        except Exception:
            pass
        try:
            self.bot._cancel_cron()
            self.bot._cancel_after()
        except Exception:
            pass
        try:
            self.server.stop()
        except Exception:
            pass

    def _boot(self, questions=None, save=None, channels=None):
        self.server = FakeIRCServer()
        self.server.start()
        save_fn, saved = (save or make_save_recorder())
        self.saved = saved
        self.bot = Bot(
            channels=channels or ["#quiz"],
            bot_conf={
                "server": "127.0.0.1", "port": self.server.port, "ssl": False,
                "nick": "QuizBot", "realname": "QuizBot", "username": "quizbot",
                "server_password": "", "nickserv_password": "",
            },
            get_questions=make_questions(questions),
            save_user_score=save_fn,
            get_top_players=top_players_from(PLAYERS),
            get_place_with_player_above=place_with_player_above_from(PLAYERS),
        )
        self.bot.irc.connect()
        self.reader = threading.Thread(target=self.bot.irc.run_forever, daemon=True)
        self.reader.start()
        if not self.server.welcomed.wait(3.0):
            self.fail("bot never registered with server")
        for chan in self.bot.channels:
            ev = self.server.joined.setdefault(chan, threading.Event())
            if not ev.wait(3.0):
                self.fail(f"bot never joined {chan}")


class StartFlowE2E(E2EBase):
    def test_start_triggers_question(self):
        bot_mod.CRON_INTERVAL = 3600
        self._boot(questions=[{"id": 42, "question": "Stolica Polski?", "answer": "warszawa"}])
        self.server.send_privmsg("alice", "#quiz", "start")
        res = self.server.wait_for_privmsg(
            lambda t, m: t == "#quiz" and "Pytanie nr 42" in strip_codes(m), timeout=5.0
        )
        self.assertIsNotNone(res)
        res2 = self.server.wait_for_privmsg(
            lambda t, m: t == "#quiz" and "Stolica Polski?" in strip_codes(m), timeout=5.0
        )
        self.assertIsNotNone(res2)

    def test_correct_answer_awards_point(self):
        bot_mod.CRON_INTERVAL = 3600
        bot_mod.NEXT_QUESTION_DELAY = 3600
        self._boot(questions=[{"id": 1, "question": "Stolica Polski?", "answer": "warszawa"}])
        self.server.send_privmsg("alice", "#quiz", "start")
        self.server.wait_for_privmsg(
            lambda t, m: "Pytanie nr" in strip_codes(m), timeout=5.0
        )
        self.server.send_privmsg("bob", "#quiz", "warszawa")
        res = self.server.wait_for_privmsg(
            lambda t, m: "Brawo" in strip_codes(m) and "bob" in strip_codes(m), timeout=5.0
        )
        self.assertIsNotNone(res)
        self.assertEqual(self.saved, [("bob", 1)])

    def test_correct_answer_polish_normalization(self):
        bot_mod.CRON_INTERVAL = 3600
        bot_mod.NEXT_QUESTION_DELAY = 3600
        self._boot(questions=[{"id": 7, "question": "Miasto?", "answer": "łódź"}])
        self.server.send_privmsg("alice", "#quiz", "start")
        self.server.wait_for_privmsg(lambda t, m: "Pytanie nr" in strip_codes(m), timeout=5.0)
        self.server.send_privmsg("carol", "#quiz", "LODZ")
        res = self.server.wait_for_privmsg(
            lambda t, m: "Brawo" in strip_codes(m) and "carol" in strip_codes(m), timeout=5.0
        )
        self.assertIsNotNone(res)

    def test_random_text_ignored(self):
        bot_mod.CRON_INTERVAL = 3600
        self._boot()
        self.server.send_privmsg("alice", "#quiz", "just chatting")
        # No "Pytanie" should appear
        import time
        time.sleep(0.6)
        for t, m in self.server.privmsgs_sent():
            self.assertNotIn("Pytanie nr", strip_codes(m))


class CronHintE2E(E2EBase):
    def test_hint_fires_after_interval(self):
        bot_mod.CRON_INTERVAL = 0.3
        bot_mod.NEXT_QUESTION_DELAY = 3600
        self._boot(questions=[{"id": 9, "question": "?", "answer": "warszawa"}])
        self.server.send_privmsg("alice", "#quiz", "start")
        res = self.server.wait_for_privmsg(
            lambda t, m: "Podpowiedź" in strip_codes(m), timeout=5.0
        )
        self.assertIsNotNone(res)

    def test_no_answer_after_four_hints(self):
        bot_mod.CRON_INTERVAL = 0.15
        bot_mod.NEXT_QUESTION_DELAY = 3600
        self._boot(questions=[{"id": 1, "question": "?", "answer": "warszawa"}])
        self.server.send_privmsg("alice", "#quiz", "start")
        res = self.server.wait_for_privmsg(
            lambda t, m: "Koniec czasu" in strip_codes(m), timeout=6.0
        )
        self.assertIsNotNone(res)


class RankingE2E(E2EBase):
    def test_topic_is_set_after_join(self):
        bot_mod.TOPIC_FIRST_REFRESH_DELAY = 0.05
        self._boot()
        topic = self.server.wait_for_topic("#quiz")
        self.assertIsNotNone(topic, "bot never set the topic")
        self.assertTrue(topic.startswith(TOPIC_PREFIX))
        self.assertIn("1. Basia (445275)", topic)

    def test_ranking_command_replies(self):
        self._boot()
        self.server.send_privmsg("alice", "#quiz", "!ranking")
        res = self.server.wait_for_privmsg(
            lambda t, m: t == "#quiz" and strip_codes(m).startswith("Ranking: 1. Basia"),
            timeout=5.0)
        self.assertIsNotNone(res)


if __name__ == "__main__":
    unittest.main()
