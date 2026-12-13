import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quizbot.db import RankedPlayer

PLAYERS = [
    RankedPlayer(1, "Basia", 445275),
    RankedPlayer(2, "pomarancza7", 160000),
    RankedPlayer(3, "lolek", 105318),
]


def top_players_from(players):
    """A get_top_players stand-in serving the given ranking."""
    def get_top_players(limit):
        return players[:limit]
    return get_top_players
