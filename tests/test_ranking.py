import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from quizbot.db import RankedPlayer
from quizbot.ranking import TOPIC_PREFIX, build_topic, format_ranking_message
from irc_formatting import strip_codes
from ranking_fixtures import PLAYERS

ROOMY_TOPIC_LENGTH = 360
IRC_FORMATTING_CODES = "\x02\x03\x0f\x1d\x1f"


def byte_length(text):
    return len(text.encode("utf-8"))


class BuildTopicTest(unittest.TestCase):
    def test_topic_lists_players_after_prefix(self):
        topic = build_topic(PLAYERS, ROOMY_TOPIC_LENGTH)
        self.assertEqual(
            topic,
            TOPIC_PREFIX + " | Ranking: 1. Basia (445275), 2. pomarancza7 (160000), 3. lolek (105318)")

    def test_topic_keeps_only_places_that_fit(self):
        two_places = TOPIC_PREFIX + " | Ranking: 1. Basia (445275), 2. pomarancza7 (160000)"
        topic = build_topic(PLAYERS, byte_length(two_places))
        self.assertEqual(topic, two_places)

    def test_topic_length_counts_utf8_bytes(self):
        players = [RankedPlayer(1, "żółw", 1)]
        full_topic = TOPIC_PREFIX + " | Ranking: 1. żółw (1)"
        topic = build_topic(players, byte_length(full_topic) - 1)
        self.assertEqual(topic, TOPIC_PREFIX)

    def test_topic_without_players_is_prefix(self):
        self.assertEqual(build_topic([], ROOMY_TOPIC_LENGTH), TOPIC_PREFIX)

    def test_topic_is_prefix_when_limit_is_below_prefix(self):
        self.assertEqual(build_topic(PLAYERS, 10), TOPIC_PREFIX)

    def test_topic_has_no_color_codes(self):
        topic = build_topic(PLAYERS, ROOMY_TOPIC_LENGTH)
        self.assertFalse(any(code in topic for code in IRC_FORMATTING_CODES))


class FormatRankingMessageTest(unittest.TestCase):
    def test_message_lists_places(self):
        self.assertEqual(
            strip_codes(format_ranking_message(PLAYERS)),
            "Ranking: 1. Basia (445275), 2. pomarancza7 (160000), 3. lolek (105318)")

    def test_message_adds_requester_after_a_gap(self):
        requester_places = [RankedPlayer(4, "Kuba", 66755), RankedPlayer(5, "Kasia", 4369)]
        self.assertEqual(
            strip_codes(format_ranking_message(PLAYERS[:2], requester_places)),
            "Ranking: 1. Basia (445275), 2. pomarancza7 (160000) … 4. Kuba (66755), 5. Kasia (4369)")

    def test_message_joins_requester_right_below_top(self):
        self.assertEqual(
            strip_codes(format_ranking_message(PLAYERS[:2], PLAYERS[1:3])),
            "Ranking: 1. Basia (445275), 2. pomarancza7 (160000), 3. lolek (105318)")

    def test_message_ignores_requester_inside_top(self):
        self.assertEqual(
            format_ranking_message(PLAYERS, PLAYERS[:2]),
            format_ranking_message(PLAYERS))

    def test_message_for_empty_ranking(self):
        self.assertEqual(strip_codes(format_ranking_message([])), "Ranking jest pusty")


if __name__ == "__main__":
    unittest.main()
