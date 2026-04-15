# qui-bot-python

Python port of the `quiz-bot-eggdrop` Tcl bot. An IRC trivia bot in Polish: it picks questions from a SQLite DB, posts hints with progressively-revealed letters, and tracks scores.

## Requirements

- Python 3.9+ (stdlib only — no external dependencies)
- SQLite databases: `quiz_questions.sqlite`, `quiz_ranking.sqlite`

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

## Running

```bash
./run.sh
# or
python3 -m quizbot
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Includes unit tests for helpers, colors, config, db, the quiz state machine (`test_bot.py`), and end-to-end tests (`test_e2e.py`) that boot a real `Bot` against an in-process IRC server (`fake_irc_server.py`).

## Project structure

```
quizbot/
  __main__.py        # entry point
  bot.py             # quiz state machine, timers, IRC event handlers
  irc_client.py      # minimal IRC client (stdlib socket + ssl)
  config.py          # bot.conf / channels.conf parsers
  helpers.py         # word/letter utilities (dotted hints, Polish casting)
  colors.py          # IRC color/format codes
  db.py              # sqlite question lookup + ranking save
tests/
  fake_irc_server.py
  test_bot.py
  test_colors.py
  test_config.py
  test_db.py
  test_e2e.py
  test_helpers.py
bot.conf
channels.conf
quiz_questions.sqlite
quiz_ranking.sqlite
run.sh
```

## Behavior tuning

At the top of `quizbot/bot.py`:

| Variable | Default | Description |
|----------|---------|-------------|
| `CRON_INTERVAL` | 20 | Seconds between hints |
| `NEXT_QUESTION_DELAY` | 10 | Seconds between rounds |
| `MAX_QUESTIONS` | 10 | Auto-stop after this many questions |
| `MAX_SUGGESTIONS` | 4 | Hints before no-answer |
| `MAX_CORRECT_PER_SAVE` | 50 | Batch threshold for rank save |
