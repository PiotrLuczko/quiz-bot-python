"""Text of the ranking: the channel topic and the !ranking reply."""
from . import colors

TOPIC_PREFIX = "https://quizowagra.com - Aby rozpocząć napisz start"
TOPIC_RANKING_SEPARATOR = " | Ranking: "
PLACE_SEPARATOR = ", "


def build_topic(players, max_length):
    """The topic prefix followed by as many places as fit in max_length
    bytes: servers count TOPICLEN in bytes, and Polish nicks are multibyte."""
    topic = TOPIC_PREFIX
    separator = TOPIC_RANKING_SEPARATOR
    for position, player in enumerate(players, start=1):
        longer_topic = topic + separator + format_place(position, player)
        if _byte_length(longer_topic) > max_length:
            break
        topic = longer_topic
        separator = PLACE_SEPARATOR
    return topic


def format_ranking_message(players):
    if not players:
        return f"{colors.BOLD}{colors.RED}Ranking jest pusty"
    places = f"{colors.BLUE_NAVY}{PLACE_SEPARATOR}".join(
        f"{colors.RED}{position}. {player.name} {colors.GREEN}({player.score})"
        for position, player in enumerate(players, start=1)
    )
    return f"{colors.BOLD}{colors.BLUE_NAVY}Ranking: {places}"


def format_place(position, player):
    return f"{position}. {player.name} ({player.score})"


def _byte_length(text):
    return len(text.encode("utf-8"))
