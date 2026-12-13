"""Keeps each channel's topic showing the current top of the ranking."""
import logging
import threading

from .ranking import build_topic

log = logging.getLogger("quizbot.topic")

TOPIC_CANDIDATES = 50  # more players than any topic can hold


class TopicUpdater:
    def __init__(self, irc, get_top_players, first_delay, interval,
                 timer_factory=threading.Timer):
        self.irc = irc
        self.get_top_players = get_top_players
        self.first_delay = first_delay
        self.interval = interval
        self._timer_factory = timer_factory
        self._lock = threading.Lock()
        self._timers = {}  # channel -> pending refresh

    def start(self, chan):
        """Refresh chan's topic after first_delay, then every interval,
        replacing any refresh already pending for chan."""
        self._schedule(chan, self.first_delay)

    def stop(self):
        with self._lock:
            timers = list(self._timers.values())
            self._timers.clear()
        for timer in timers:
            timer.cancel()

    def refresh(self, chan):
        """Set chan's topic from the ranking unless it already shows it:
        every topic change is announced to everyone in the channel."""
        players = self.get_top_players(TOPIC_CANDIDATES)
        topic = build_topic(players, self.irc.topic_length)
        if topic == self.irc.current_topic(chan):
            return
        self.irc.set_topic(chan, topic)

    def _schedule(self, chan, delay):
        timer = self._timer_factory(delay, self._refresh_on_schedule, args=[chan])
        timer.daemon = True
        with self._lock:
            previous = self._timers.get(chan)
            self._timers[chan] = timer
        if previous is not None:
            previous.cancel()
        timer.start()

    def _refresh_on_schedule(self, chan):
        try:
            self.refresh(chan)
        except Exception:
            log.exception("refreshing the topic of %s failed", chan)
        with self._lock:
            is_stopped = chan not in self._timers
        if not is_stopped:
            self._schedule(chan, self.interval)
