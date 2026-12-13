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


def place_with_player_above_from(players):
    """A get_place_with_player_above stand-in serving the given ranking."""
    def get_place_with_player_above(nick):
        for index, player in enumerate(players):
            if player.name == nick:
                return players[max(index - 1, 0):index + 1]
        return []
    return get_place_with_player_above


def ranking_of(size):
    """A ranking of size players, player1 leading with the most points."""
    return [RankedPlayer(position, f"player{position}", 1000 - position)
            for position in range(1, size + 1)]
