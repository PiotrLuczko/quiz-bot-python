import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from quizbot.bot import Bot
from irc_formatting import strip_codes
from ranking_fixtures import PLAYERS, place_with_player_above_from, ranking_of, top_players_from


BOT_CONF = {
    "server": "127.0.0.1", "port": 6667, "ssl": False,
    "nick": "TestBot", "realname": "TestBot", "username": "testbot",
    "server_password": "", "nickserv_password": "",
}


class FakeIRC:
    def __init__(self):
        self.nick = "TestBot"
        self.sent = []

    def privmsg(self, target, text):
        self.sent.append((target, text))

    def send_raw(self, text):
        pass

    def join(self, chan):
        pass


def make_bot(questions=None, save_results=None, ranking=PLAYERS):
    q = list(questions or [{"id": 1, "question": "Q?", "answer": "hello"}])

    def get_questions():
        return list(q) if q else (_ for _ in ()).throw(RuntimeError("no result"))

    saved = save_results if save_results is not None else []

    def save_score(nick, score):
        saved.append((nick, score))
        return {"user": nick, "score": score}

    bot = Bot(
        channels=["#test"], bot_conf=BOT_CONF,
        get_questions=get_questions, save_user_score=save_score,
        get_top_players=top_players_from(ranking),
        get_place_with_player_above=place_with_player_above_from(ranking),
    )
    bot._saved = saved
    # Neutralize timers
    bot._schedule_cron = lambda chan: None
    bot._schedule_after = lambda delay, cb: None
    bot._cancel_cron = lambda: None
    bot._cancel_after = lambda: None
    bot._restart_cron = lambda chan: None
    bot._start_cron = lambda chan: None
    # Replace IRC client with simple recorder
    fake = FakeIRC()
    bot.irc = fake
    return bot, fake


class QuizStopTest(unittest.TestCase):
    def test_resets_state(self):
        bot, irc = make_bot()
        bot.running_quiz = True
        bot.restarting = True
        bot.suggestion_number = 3
        bot.answer = "abc"
        bot.quiz_stop("#test")
        self.assertFalse(bot.running_quiz)
        self.assertFalse(bot.restarting)
        self.assertEqual(bot.suggestion_number, 0)
        self.assertEqual(bot.answer, "")

    def test_sends_message(self):
        bot, irc = make_bot()
        bot.quiz_stop("#test")
        self.assertEqual(len(irc.sent), 1)
        self.assertEqual(irc.sent[0][0], "#test")


class NoAnswerTest(unittest.TestCase):
    def test_clears_state(self):
        bot, irc = make_bot()
        bot.running_quiz = True
        bot.answer = "answer"
        bot.suggestion_number = 3
        bot.no_answer("#test")
        self.assertFalse(bot.running_quiz)
        self.assertTrue(bot.restarting)
        self.assertEqual(bot.suggestion_number, 0)
        self.assertEqual(bot.answer, "")

    def test_reveals_answer(self):
        bot, irc = make_bot()
        bot.running_quiz = True
        bot.answer = "testanswer"
        bot.no_answer("#test")
        self.assertIn("testanswer", irc.sent[0][1])


class PromptTest(unittest.TestCase):
    def test_increments(self):
        bot, irc = make_bot()
        bot.running_quiz = True
        bot.answer = "hello"
        bot.suggestion_number = 0
        bot.prompt("#test")
        self.assertEqual(bot.suggestion_number, 1)

    def test_sends_hint(self):
        bot, irc = make_bot()
        bot.running_quiz = True
        bot.answer = "hello"
        bot.prompt("#test")
        self.assertEqual(len(irc.sent), 1)
        self.assertEqual(irc.sent[0][0], "#test")

    def test_calls_no_answer_after_4(self):
        bot, irc = make_bot()
        bot.running_quiz = True
        bot.answer = "hello"
        bot.suggestion_number = 4
        bot.prompt("#test")
        self.assertFalse(bot.running_quiz)


class OnMessageTest(unittest.TestCase):
    def test_ignores_random(self):
        bot, irc = make_bot()
        bot.on_message("nick", "#test", "random text")
        self.assertEqual(irc.sent, [])
        self.assertFalse(bot.running_quiz)

    def test_start_starts_quiz(self):
        bot, irc = make_bot()
        bot.on_message("nick", "#test", "start")
        self.assertTrue(bot.running_quiz)
        self.assertEqual(bot.answer, "hello")

    def test_correct_answer_matches_case_insensitive(self):
        bot, irc = make_bot()
        bot.on_message("nick", "#test", "start")
        bot.on_message("alice", "#test", "HELLO")
        self.assertFalse(bot.running_quiz)  # reset after correct

    def test_correct_answer_polish_casting(self):
        bot, irc = make_bot(questions=[{"id": 2, "question": "q?", "answer": "łódź"}])
        bot.on_message("nick", "#test", "start")
        bot.on_message("alice", "#test", "lodz")
        self.assertFalse(bot.running_quiz)

    def test_ignores_dm(self):
        bot, irc = make_bot()
        bot.on_message("nick", "TestBot", "start")
        self.assertFalse(bot.running_quiz)

    def test_ranking_command_replies_with_ranking(self):
        bot, irc = make_bot()
        bot.on_message("nick", "#test", "!ranking")
        self.assertEqual(len(irc.sent), 1)
        self.assertTrue(strip_codes(irc.sent[0][1]).startswith("Ranking: 1. Basia"))

    def test_ranking_command_shows_requesters_place(self):
        bot, irc = make_bot(ranking=ranking_of(14))
        bot.on_message("player14", "#test", "!ranking")
        self.assertTrue(strip_codes(irc.sent[0][1]).endswith(
            "10. player10 (990) … 13. player13 (987), 14. player14 (986)"))

    def test_ranking_command_ignores_case_and_spaces(self):
        bot, irc = make_bot()
        bot.on_message("nick", "#test", "!RANKING ")
        self.assertEqual(len(irc.sent), 1)

    def test_ranking_command_does_not_touch_quiz(self):
        bot, irc = make_bot()
        bot.on_message("nick", "#test", "start")
        bot.on_message("alice", "#test", "!ranking")
        self.assertTrue(bot.running_quiz)
        self.assertEqual(bot.answer, "hello")


class CronTest(unittest.TestCase):
    def test_no_action_when_not_running(self):
        bot, irc = make_bot()
        bot.quiz_cron("#test")
        self.assertEqual(irc.sent, [])

    def test_prompts_when_running(self):
        bot, irc = make_bot()
        bot.running_quiz = True
        bot.restarting = False
        bot.answer = "hello"
        bot.suggestion_number = 1
        bot.quiz_cron("#test")
        self.assertEqual(bot.suggestion_number, 2)

    def test_no_answer_at_4(self):
        bot, irc = make_bot()
        bot.running_quiz = True
        bot.restarting = False
        bot.answer = "hello"
        bot.suggestion_number = 4
        bot.quiz_cron("#test")
        self.assertFalse(bot.running_quiz)


class CorrectAnswerScoringTest(unittest.TestCase):
    def test_saves_score_for_first_correct(self):
        bot, irc = make_bot()
        bot.running_quiz = True
        bot.answer = "hello"
        bot.correct_answer("#test", "alice")
        self.assertEqual(bot._saved, [("alice", 1)])

    def test_saves_every_streak_answer_before_quiz_stop(self):
        bot, irc = make_bot()
        for _ in range(3):
            answer_correctly(bot, "alice")
        bot.quiz_stop("#test")
        self.assertEqual(bot._saved, [("alice", 1)] * 3)

    def test_announces_score_returned_by_storage(self):
        bot, irc = make_bot(save_results=[])
        bot.save_user_score = lambda nick, score: {"user": nick, "score": 25096}
        answer_correctly(bot, "alice")
        self.assertIn("25096", irc.sent[-1][1])


def answer_correctly(bot, nick):
    bot.running_quiz = True
    bot.restarting = False
    bot.answer = "hello"
    bot.correct_answer("#test", nick)


if __name__ == "__main__":
    unittest.main()
