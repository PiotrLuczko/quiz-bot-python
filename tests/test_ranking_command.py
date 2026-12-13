import os
import sqlite3
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from quizbot.ranking import format_ranking_message
from quizbot.ranking_command import RankingCommand
from irc_formatting import strip_codes
from ranking_fixtures import PLAYERS, place_with_player_above_from, top_players_from

PLACES = 2
COOLDOWN = 60


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class RankingCommandTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.said = []
        self.requested_limits = []

    def make_command(self, get_top_players=None):
        serve_ranking = get_top_players or top_players_from(PLAYERS)

        def recording_ranking(limit):
            self.requested_limits.append(limit)
            return serve_ranking(limit)

        return RankingCommand(
            say=lambda chan, text: self.said.append((chan, text)),
            get_top_players=recording_ranking,
            get_place_with_player_above=place_with_player_above_from(PLAYERS),
            places=PLACES, cooldown=COOLDOWN, clock=self.clock)

    def test_responds_with_ranking(self):
        self.make_command().respond("#quiz", "Basia")
        self.assertEqual(self.said, [("#quiz", format_ranking_message(PLAYERS[:PLACES]))])
        self.assertEqual(self.requested_limits, [PLACES])

    def test_reply_includes_requester_place(self):
        self.make_command().respond("#quiz", "lolek")
        self.assertEqual(
            self.said, [("#quiz", format_ranking_message(PLAYERS[:PLACES], PLAYERS[1:3]))])

    def test_ignores_request_inside_cooldown(self):
        command = self.make_command()
        command.respond("#quiz", "alice")
        self.clock.now += COOLDOWN - 1
        command.respond("#quiz", "alice")
        self.assertEqual(len(self.said), 1)

    def test_responds_again_after_cooldown(self):
        command = self.make_command()
        command.respond("#quiz", "alice")
        self.clock.now += COOLDOWN
        command.respond("#quiz", "alice")
        self.assertEqual(len(self.said), 2)

    def test_cooldown_is_per_channel(self):
        command = self.make_command()
        command.respond("#a", "alice")
        command.respond("#b", "alice")
        self.assertEqual([chan for chan, _ in self.said], ["#a", "#b"])

    def test_cooldown_ignores_channel_name_case(self):
        command = self.make_command()
        command.respond("#quiz", "alice")
        command.respond("#QUIZ", "alice")
        self.assertEqual(len(self.said), 1)

    def test_failed_ranking_read_is_reported(self):
        def broken_ranking(limit):
            raise sqlite3.OperationalError("database is locked")

        with self.assertLogs("quizbot.ranking", "ERROR"):
            self.make_command(broken_ranking).respond("#quiz", "alice")
        self.assertEqual([strip_codes(text) for _, text in self.said],
                         ["Nie udało się pobrać rankingu"])


if __name__ == "__main__":
    unittest.main()
