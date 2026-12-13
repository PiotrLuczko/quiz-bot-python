import logging
import threading
import time

from . import colors, db, helpers
from .config import load_bot_conf, load_channels
from .irc_client import IRCClient
from .ranking_command import RankingCommand
from .topic_updater import TopicUpdater

log = logging.getLogger("quizbot")

# Behavior tuning
CRON_INTERVAL = 20.0           # seconds between hints
NEXT_QUESTION_DELAY = 10.0     # seconds between correct/no_answer and next question
MAX_QUESTIONS = 10             # auto-stop after this many questions
MAX_SUGGESTIONS = 4            # hints before giving up
POINTS_PER_CORRECT_ANSWER = 1
AWAY_MESSAGE = "Ten bot został stworzony przez Merovingian"  # shown in /whois and to anyone messaging the bot
TOPIC_FIRST_REFRESH_DELAY = 10.0  # seconds after joining: ChanServ gives op, the server sends the topic
TOPIC_REFRESH_INTERVAL = 15 * 60  # seconds between topic refreshes; each change is shown to everyone
RANKING_COMMAND = "!ranking"
RANKING_PLACES = 10               # places shown by !ranking
RANKING_COOLDOWN = 60.0           # seconds before !ranking answers again in the same channel


class Bot:
    def __init__(self, channels=None, bot_conf=None,
                 get_questions=None, save_user_score=None, get_top_players=None,
                 get_place_with_player_above=None):
        self.channels = channels if channels is not None else load_channels()
        self.bot_conf = bot_conf if bot_conf is not None else load_bot_conf()
        self.get_questions = get_questions or db.get_questions
        self.save_user_score = save_user_score or db.save_user_score
        get_top_players = get_top_players or db.get_top_players

        # Quiz state
        self.lock = threading.RLock()
        self.running_quiz = False
        self.restarting = False
        self.suggestion_number = 0
        self.questions = []
        self.answer = ""
        self.question_number = 0

        # Timers
        self._cron_timer = None
        self._after_timer = None

        self.irc = IRCClient(
            server=self.bot_conf["server"],
            port=self.bot_conf["port"],
            nick=self.bot_conf["nick"],
            realname=self.bot_conf["realname"],
            username=self.bot_conf["username"],
            use_ssl=self.bot_conf["ssl"],
            server_password=self.bot_conf.get("server_password", ""),
            nickserv_password=self.bot_conf.get("nickserv_password", ""),
        )
        self.irc.on_message = self.on_message
        self.irc.on_ready = self.on_ready
        self.irc.on_join = self.on_join
        self.irc.on_disconnect = self.on_disconnect

        self.topic_updater = TopicUpdater(
            self.irc, get_top_players,
            first_delay=TOPIC_FIRST_REFRESH_DELAY, interval=TOPIC_REFRESH_INTERVAL)
        self.ranking_command = RankingCommand(
            say=self._say, get_top_players=get_top_players,
            get_place_with_player_above=(
                get_place_with_player_above or db.get_place_with_player_above),
            places=RANKING_PLACES, cooldown=RANKING_COOLDOWN)

    # ---------- event handlers ----------

    def on_ready(self):
        self.irc.send_raw(f"MODE {self.irc.nick} +B")
        self.irc.send_raw(f"AWAY :{AWAY_MESSAGE}")
        for chan in self.channels:
            self.irc.join(chan)
            log.info("Joined %s", chan)

    def on_join(self, nick, chan):
        if nick.lower() == self.irc.nick.lower():
            self._start_cron(chan)
            self.topic_updater.start(chan)

    def on_disconnect(self):
        self._cancel_cron()
        self._cancel_after()
        self.topic_updater.stop()

    def on_message(self, nick, target, text):
        if not target.startswith(("#", "&")):
            return
        if nick.lower() == self.irc.nick.lower():
            return

        chan = target
        message = helpers.cast_pl_to_ascii(text.lower()).strip()

        with self.lock:
            is_start = (message == "start" and not self.running_quiz and not self.restarting)
            check_answer = helpers.cast_pl_to_ascii(self.answer.lower())
            is_correct = (message == check_answer and self.running_quiz and not self.restarting and check_answer != "")

        if is_start:
            self.new_question(chan)
        elif is_correct:
            self.correct_answer(chan, nick)
        elif message == RANKING_COMMAND:
            self.ranking_command.respond(chan, nick)

    # ---------- quiz flow ----------

    def new_question(self, chan):
        with self.lock:
            self.restarting = True

            if self.question_number > MAX_QUESTIONS:
                self._quiz_stop_locked(chan)
                return

            if not self.questions:
                try:
                    self.questions = self.get_questions()
                except Exception as e:
                    log.error("get questions failed: %s", e)
                    self._say(chan, f"{colors.BOLD}{colors.RED}Nie udało się pobrać pytania")
                    self._quiz_stop_locked(chan)
                    return

            current = None
            for _ in range(100):
                if not self.questions:
                    log.error("no valid questions remaining")
                    self._say(chan, f"{colors.BOLD}{colors.RED}Brak prawidłowych pytań")
                    self._quiz_stop_locked(chan)
                    return
                candidate = self.questions.pop()
                size = helpers.max_word_size(candidate["answer"])
                if 2 <= size <= 99:
                    current = candidate
                    break

            if current is None:
                log.error("exceeded max attempts finding valid question")
                self._say(chan, f"{colors.BOLD}{colors.RED}Nie udało się znaleźć prawidłowego pytania")
                self._quiz_stop_locked(chan)
                return

            self.running_quiz = True
            self.restarting = False
            self.question_number += 1
            self.suggestion_number = 0
            self.answer = current["answer"]

            qid = current["id"]
            question = current["question"]
            dotted = helpers.answer_dotted(self.answer)

        self._say(chan, f"{colors.BOLD}{colors.BLUE_NAVY}Pytanie nr {qid}")
        self._say(chan, f"{colors.BOLD}{question}")
        self._say(chan, f"{colors.BOLD}{colors.BLUE_NAVY}Podpowiedź: {dotted}")

        self._restart_cron(chan)

    def correct_answer(self, chan, nick):
        with self.lock:
            last_answer = self.answer
            self.running_quiz = False
            self.restarting = True
            self.suggestion_number = 0
            self.answer = ""

        self._say(chan,
            f"{colors.BOLD}{colors.GREEN}Brawo {colors.RED}{nick}{colors.GREEN}! "
            f"Prawidłowa odpowiedź to {colors.ORANGE}{last_answer}{colors.GREEN}.")

        self._cancel_after()

        # Every point is persisted immediately: any in-memory batching is lost
        # on quiz stop or restart, which players saw as points being taken away.
        try:
            resp = self.save_user_score(nick, POINTS_PER_CORRECT_ANSWER)
        except Exception as e:
            log.error("save user score failed: %s", e)
            self._say(chan,
                f"{colors.BOLD}{colors.RED}Nie udało się zapisać punktów użytkownika {nick}")
            self.quiz_stop(chan)
            return

        self._say(chan,
            f"{colors.BOLD}{colors.RED}{nick}{colors.GREEN} ma teraz "
            f"{colors.RED}{resp['score']}{colors.GREEN} punktów.")

        self._schedule_after(NEXT_QUESTION_DELAY, lambda: self.new_question(chan))

    def no_answer(self, chan):
        with self.lock:
            last_answer = self.answer
            self.running_quiz = False
            self.restarting = True
            self.suggestion_number = 0
            self.answer = ""

        self._say(chan,
            f"{colors.BOLD}{colors.RED}Koniec czasu!"
            f"{colors.GREEN} Prawidłowa odpowiedź to: {colors.ORANGE}{last_answer}")

        self._schedule_after(NEXT_QUESTION_DELAY, lambda: self.new_question(chan))

    def prompt(self, chan):
        with self.lock:
            self.suggestion_number += 1
            n = self.suggestion_number
            answer = self.answer

        if n > MAX_SUGGESTIONS:
            self.no_answer(chan)
            return

        suggestion = helpers.answer_dotted_number(answer, n)
        self._say(chan, f"{colors.BOLD}{colors.BLUE_NAVY}Podpowiedź: {suggestion}")

    def quiz_cron(self, chan):
        with self.lock:
            self._cron_timer = None
            running = self.running_quiz
            restarting = self.restarting
            n = self.suggestion_number

        if running and not restarting:
            if n == MAX_SUGGESTIONS:
                self.no_answer(chan)
            else:
                self.prompt(chan)

        self._schedule_cron(chan)

    def quiz_stop(self, chan):
        with self.lock:
            self._quiz_stop_locked(chan)

    def _quiz_stop_locked(self, chan):
        self._cancel_after()
        self.running_quiz = False
        self.restarting = False
        self.suggestion_number = 0
        self.question_number = 1
        self.answer = ""
        self._say(chan,
            f"{colors.BOLD}{colors.BROWN}Automatycznie zatrzymano quiz{colors.BLACK}. "
            f"{colors.GREEN}Aby rozpocząć napisz {colors.RED}start")

    # ---------- timers ----------

    def _schedule_cron(self, chan):
        with self.lock:
            if self._cron_timer is not None:
                return
            t = threading.Timer(CRON_INTERVAL, self.quiz_cron, args=(chan,))
            t.daemon = True
            self._cron_timer = t
        t.start()

    def _start_cron(self, chan):
        self._cancel_cron()
        self._schedule_cron(chan)

    def _restart_cron(self, chan):
        self._cancel_cron()
        self._schedule_cron(chan)

    def _cancel_cron(self):
        with self.lock:
            t = self._cron_timer
            self._cron_timer = None
        if t is not None:
            try:
                t.cancel()
            except Exception:
                pass

    def _schedule_after(self, delay, callback):
        self._cancel_after()
        t = threading.Timer(delay, callback)
        t.daemon = True
        with self.lock:
            self._after_timer = t
        t.start()

    def _cancel_after(self):
        with self.lock:
            t = self._after_timer
            self._after_timer = None
        if t is not None:
            try:
                t.cancel()
            except Exception:
                pass

    # ---------- IRC helpers ----------

    def _say(self, chan, text):
        self.irc.privmsg(chan, text)

    # ---------- run ----------

    def run(self):
        while True:
            try:
                self.irc.connect()
                self.irc.run_forever()
            except (OSError, ConnectionError) as e:
                log.error("connection error: %s", e)
            self._cancel_cron()
            self._cancel_after()
            log.info("reconnecting in 140s")
            time.sleep(140)
