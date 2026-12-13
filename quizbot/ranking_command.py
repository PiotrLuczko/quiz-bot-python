"""The !ranking channel command, rate limited so the bot never floods."""
import logging
import time

from . import colors
from .ranking import format_ranking_message

log = logging.getLogger("quizbot.ranking")


class RankingCommand:
    def __init__(self, say, get_top_players, get_place_with_player_above,
                 places, cooldown, clock=time.monotonic):
        self.say = say
        self.get_top_players = get_top_players
        self.get_place_with_player_above = get_place_with_player_above
        self.places = places
        self.cooldown = cooldown
        self.clock = clock
        # Channel names are case-insensitive, and PRIVMSG carries them as the
        # sender typed them: keying by the raw name would let "#QUIZ" and
        # "#quiz" each get an answer within one cooldown.
        self._last_answered = {}  # lowercase channel -> clock() of the last answer

    def respond(self, chan, nick):
        """Show the top of the ranking in chan, with nick's own place when it
        is lower, unless the ranking was shown there less than cooldown
        seconds ago: such requests get no reply at all, as a "please wait"
        would be just as much noise."""
        if self._is_cooling_down(chan):
            return
        self._last_answered[chan.lower()] = self.clock()
        try:
            top_players = self.get_top_players(self.places)
            requester_places = self.get_place_with_player_above(nick)
        except Exception:
            log.exception("reading the ranking failed")
            self.say(chan, f"{colors.BOLD}{colors.RED}Nie udało się pobrać rankingu")
            return
        self.say(chan, format_ranking_message(top_players, requester_places))

    def _is_cooling_down(self, chan):
        last_answered = self._last_answered.get(chan.lower())
        return last_answered is not None and self.clock() - last_answered < self.cooldown
