# quiz-bot-python

An IRC trivia bot in Polish: it picks questions from a SQLite DB, posts hints with progressively-revealed letters, and tracks scores.

## Requirements

- Python 3.9+ (stdlib only — no external dependencies)
- SQLite databases: `quiz_questions.sqlite`, `quiz_ranking.sqlite`

The live databases are not in the repository: the questions were added by the players of the
channel over the years, and the ranking holds their nicks. Start from the examples, 24 sample
questions and an empty ranking:

```bash
cp quiz_questions.example.sqlite quiz_questions.sqlite
cp quiz_ranking.example.sqlite quiz_ranking.sqlite
```

### Schemas

```
CREATE TABLE quiz_questions (id INTEGER, author TEXT, question TEXT, answer TEXT,
    active INT, used INT, created_at TEXT, updated_at TEXT, deleted_at TEXT);

CREATE TABLE quiz_ranking (name varchar(191) NOT NULL, score int NOT NULL DEFAULT 1,
    created_at timestamp, updated_at timestamp, deleted_at timestamp);
```

## Configuration

### `bot.conf` — IRC server settings

```
server = irc.pirc.pl
port = 6697
ssl = true
nick = QuizowaGraBot
username = QuizowaGraBot
realname = QuizowaGraBot
# nickserv_password = ...
```

### `channels.conf` — one channel per line

```
#quizowagra
```

## Usage

Users type `start` in the channel to begin a round. The bot posts 10 questions. For each one:

- Displays question + answer skeleton (letters shown as dots).
- Every 20 s reveals one more starting letter (up to 4 hints).
- First user to type the correct answer scores a point.
- If nobody answers, the correct answer is revealed.
- Next question fires 10 s later.

Polish diacritics are normalized, so `lodz` matches `łódź`.

### Ranking

- `!ranking` in the channel shows the top 10 in one line. When the player who asked is lower, the line goes on with the player directly above them and their own place:
  `Ranking: 1. Basia (445275), … 10. kamila__ (10165) … 13. Blue_Skies (5131), 14. Kasia (4369)`
  To avoid flooding, the bot answers at most once a minute per channel and silently ignores requests in between.
- The channel topic shows the top of the ranking after a fixed prefix:
  `https://quizowagra.com - Aby rozpocząć napisz start | Ranking: 1. Basia (445275), 2. …`
  with as many places as fit in the server's topic length (`TOPICLEN`). The bot sets it 10 s after joining, then checks every 15 minutes and changes it only when the ranking shown would differ.
- Setting the topic needs channel operator status on a `+t` channel; without it the bot logs a warning and carries on.

## Running

```bash
./run.sh
# or
python3 -m quizbot
```

## On/off switch (`onoff.conf`)

```
enabled = on    # on: the bot runs | off: the bot stays off IRC
```

Enables or disables the bot on a server without touching systemd: the process keeps running and reads the file every 30 s.
- `off` at startup: the bot does not connect and waits until the file says `on`.
- switched to `off` while running: the bot leaves IRC (QUIT) and waits; the process (PID) stays the same, so systemd sees no change.
- switched to `on`: the bot connects within ~30 s.
- no file means `on`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Includes unit tests for helpers, colors, config, db, ranking text, the topic updater, the `!ranking` command, the quiz state machine (`test_bot.py`), and end-to-end tests (`test_e2e.py`) that boot a real `Bot` against an in-process IRC server (`fake_irc_server.py`).

## Behavior tuning

At the top of `quizbot/bot.py`:

| Variable | Default | Description |
|----------|---------|-------------|
| `CRON_INTERVAL` | 20 | Seconds between hints |
| `NEXT_QUESTION_DELAY` | 10 | Seconds between rounds |
| `MAX_QUESTIONS` | 10 | Auto-stop after this many questions |
| `MAX_SUGGESTIONS` | 4 | Hints before no-answer |
| `POINTS_PER_CORRECT_ANSWER` | 1 | Points saved for each correct answer |
| `TOPIC_FIRST_REFRESH_DELAY` | 10 | Seconds after joining before the first topic refresh |
| `TOPIC_REFRESH_INTERVAL` | 900 | Seconds between topic refreshes |
| `RANKING_COMMAND` | `!ranking` | Channel command that shows the ranking |
| `RANKING_PLACES` | 10 | Places shown by `!ranking` |
| `RANKING_COOLDOWN` | 60 | Seconds before `!ranking` answers again in a channel |
