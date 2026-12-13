import os
import sqlite3
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from quizbot.ranking import build_topic
from quizbot.topic_updater import TopicUpdater
from ranking_fixtures import PLAYERS, top_players_from

TOPIC_LENGTH = 360
FIRST_DELAY = 10
INTERVAL = 900


class FakeTimer:
    def __init__(self, delay, function, args=None):
        self.delay = delay
        self.function = function
        self.args = args or []
        self.daemon = False
        self.is_started = False
        self.is_cancelled = False

    def start(self):
        self.is_started = True

    def cancel(self):
        self.is_cancelled = True

    def fire(self):
        self.function(*self.args)


class FakeIRC:
    def __init__(self):
        self.topic_length = TOPIC_LENGTH
        self.topics = {}
        self.sent = []

    def current_topic(self, chan):
        return self.topics.get(chan, "")

    def set_topic(self, chan, text):
        self.sent.append((chan, text))


class TopicUpdaterTest(unittest.TestCase):
    def setUp(self):
        self.irc = FakeIRC()
        self.timers = []

    def make_updater(self, get_top_players=None):
        def timer_factory(delay, function, args=None):
            timer = FakeTimer(delay, function, args)
            self.timers.append(timer)
            return timer

        return TopicUpdater(
            self.irc, get_top_players or top_players_from(PLAYERS),
            first_delay=FIRST_DELAY, interval=INTERVAL, timer_factory=timer_factory)

    def test_refresh_sets_topic_built_from_ranking(self):
        self.make_updater().refresh("#quiz")
        self.assertEqual(self.irc.sent, [("#quiz", build_topic(PLAYERS, TOPIC_LENGTH))])

    def test_refresh_skips_unchanged_topic(self):
        self.irc.topics["#quiz"] = build_topic(PLAYERS, TOPIC_LENGTH)
        self.make_updater().refresh("#quiz")
        self.assertEqual(self.irc.sent, [])

    def test_start_schedules_first_refresh_after_first_delay(self):
        self.make_updater().start("#quiz")
        self.assertEqual([(t.delay, t.is_started) for t in self.timers], [(FIRST_DELAY, True)])

    def test_scheduled_refresh_sets_topic_and_schedules_next(self):
        self.make_updater().start("#quiz")
        self.timers[0].fire()
        self.assertEqual(len(self.irc.sent), 1)
        self.assertEqual([(t.delay, t.is_started) for t in self.timers[1:]], [(INTERVAL, True)])

    def test_start_twice_keeps_one_pending_refresh(self):
        updater = self.make_updater()
        updater.start("#quiz")
        updater.start("#quiz")
        self.assertEqual([t.is_cancelled for t in self.timers], [True, False])

    def test_stop_cancels_pending_refreshes(self):
        updater = self.make_updater()
        updater.start("#a")
        updater.start("#b")
        updater.stop()
        self.assertEqual([t.is_cancelled for t in self.timers], [True, True])

    def test_failed_ranking_read_keeps_schedule(self):
        def broken_ranking(limit):
            raise sqlite3.OperationalError("database is locked")

        self.make_updater(broken_ranking).start("#quiz")
        with self.assertLogs("quizbot.topic", "ERROR"):
            self.timers[0].fire()
        self.assertEqual(self.irc.sent, [])
        self.assertEqual([(t.delay, t.is_started) for t in self.timers[1:]], [(INTERVAL, True)])


    def test_stop_during_refresh_schedules_nothing_more(self):
        def ranking_read_while_disconnecting(limit):
            updater.stop()
            return PLAYERS

        updater = self.make_updater(ranking_read_while_disconnecting)
        updater.start("#quiz")
        self.timers[0].fire()
        self.assertEqual(len(self.timers), 1)

if __name__ == "__main__":
    unittest.main()
