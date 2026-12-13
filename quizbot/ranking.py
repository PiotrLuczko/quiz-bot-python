"""Text of the ranking: the channel topic and the !ranking reply."""
from . import colors

TOPIC_PREFIX = "https://quizowagra.com - Aby rozpocząć napisz start"
TOPIC_RANKING_SEPARATOR = " | Ranking: "
PLACE_SEPARATOR = ", "
GAP_SEPARATOR = " … "  # between places that do not follow each other


def build_topic(players, max_length):
    """The topic prefix followed by as many places as fit in max_length
    bytes: servers count TOPICLEN in bytes, and Polish nicks are multibyte."""
    topic = TOPIC_PREFIX
    separator = TOPIC_RANKING_SEPARATOR
    for player in players:
        longer_topic = topic + separator + format_place(player)
        if _byte_length(longer_topic) > max_length:
            break
        topic = longer_topic
        separator = PLACE_SEPARATOR
    return topic


def format_ranking_message(top_players, requester_places=()):
    """The top players, then those of requester_places (the requester and
    the player above them) that the top does not already show."""
    if not top_players:
        return f"{colors.BOLD}{colors.RED}Ranking jest pusty"
    last_top_position = top_players[-1].position
    shown = list(top_players) + [
        player for player in requester_places if player.position > last_top_position]
    places = [_colored_place(shown[0])]
    for previous, player in zip(shown, shown[1:]):
        places.append(f"{colors.BLUE_NAVY}{_separator(previous, player)}{_colored_place(player)}")
    return f"{colors.BOLD}{colors.BLUE_NAVY}Ranking: {''.join(places)}"


def format_place(player):
    return f"{player.position}. {player.name} ({player.score})"


def _colored_place(player):
    return f"{colors.RED}{player.position}. {player.name} {colors.GREEN}({player.score})"


def _separator(previous, player):
    return PLACE_SEPARATOR if player.position == previous.position + 1 else GAP_SEPARATOR


def _byte_length(text):
    return len(text.encode("utf-8"))
