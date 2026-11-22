import logging
import threading
import time

from . import colors, db, helpers
from .config import load_bot_conf, load_channels
from .irc_client import IRCClient

log = logging.getLogger("quizbot")

# Behavior tuning
CRON_INTERVAL = 20.0           # seconds between hints
NEXT_QUESTION_DELAY = 10.0     # seconds between correct/no_answer and next question
MAX_QUESTIONS = 10             # auto-stop after this many questions
MAX_SUGGESTIONS = 4            # hints before giving up
MAX_CORRECT_PER_SAVE = 50      # batching threshold for save_user_score
AWAY_MESSAGE = "Ten bot został stworzony przez Merovingian"  # shown in /whois and to anyone messaging the bot


class Bot:
    def __init__(self, channels=None, bot_conf=None,
                 get_questions=None, save_user_score=None):
        self.channels = channels if channels is not None else load_channels()
        self.bot_conf = bot_conf if bot_conf is not None else load_bot_conf()
        self.get_questions = get_questions or db.get_questions
        self.save_user_score = save_user_score or db.save_user_score

        # Quiz state
        self.lock = threading.RLock()
        self.running_quiz = False
        self.restarting = False
        self.suggestion_number = 0
        self.questions = []
        self.answer = ""
        self.last_person = ""
        self.last_score = 0
        self.last_person_count = 0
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

    def on_disconnect(self):
        self._cancel_cron()
        self._cancel_after()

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

            save_prev = False
            prev_nick = ""
            prev_new_score = 0

            if self.last_person == "":
                self.last_person = nick
                log.info("New player: %s", nick)
            if self.last_person != nick:
                if self.last_person_count > 1:
                    save_prev = True
                    prev_nick = self.last_person
                    prev_new_score = (self.last_person_count - 1) % MAX_CORRECT_PER_SAVE
                self.last_person = nick
                self.last_person_count = 0
                log.info("Player changed to: %s", nick)
            self.last_person_count += 1
            self.last_score += 1

            save_score = False
            new_score = 0
            if self.last_person_count == 1:
                save_score = True
                new_score = 1
            elif self.last_person_count > 1 and ((self.last_person_count - 1) % MAX_CORRECT_PER_SAVE == 0):
                save_score = True
                new_score = MAX_CORRECT_PER_SAVE

        if save_prev and prev_new_score > 0:
            try:
                self.save_user_score(prev_nick, prev_new_score)
            except Exception as e:
                log.error("save user score failed: %s", e)
                self._say(chan,
                    f"{colors.BOLD}{colors.RED}Nie udało się zapisać punktów użytkownika {prev_nick}")
                self.quiz_stop(chan)
                return

        self._say(chan,
            f"{colors.BOLD}{colors.GREEN}Brawo {colors.RED}{nick}{colors.GREEN}! "
            f"Prawidłowa odpowiedź to {colors.ORANGE}{last_answer}{colors.GREEN}.")

        self._cancel_after()

        if save_score:
            try:
                resp = self.save_user_score(nick, new_score)
            except Exception as e:
                log.error("save user score failed: %s", e)
                self._say(chan,
                    f"{colors.BOLD}{colors.RED}Nie udało się zapisać punktów użytkownika {nick}")
                self.quiz_stop(chan)
                return
            with self.lock:
                self.last_score = resp["score"]

        with self.lock:
            score = self.last_score
        self._say(chan,
            f"{colors.BOLD}{colors.RED}{nick}{colors.GREEN} ma teraz "
            f"{colors.RED}{score}{colors.GREEN} punktów.")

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
        self.last_person = ""
        self.last_score = 0
        self.last_person_count = 0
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
