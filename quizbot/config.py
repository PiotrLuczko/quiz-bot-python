import logging
import os

log = logging.getLogger("quizbot.config")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOT_CONF = os.path.join(ROOT, "bot.conf")
CHANNELS_CONF = os.path.join(ROOT, "channels.conf")


def load_bot_conf(path=BOT_CONF):
    conf = {
        "server": "irc.pirc.pl",
        "port": 6697,
        "ssl": True,
        "nick": "QuizowaGraBot",
        "realname": "QuizowaGraBot",
        "username": "QuizowaGraBot",
        "server_password": "",
        "nickserv_password": "",
    }
    if not os.path.exists(path):
        log.warning("No bot.conf at %s — using defaults", path)
        return conf
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k == "port":
                conf[k] = int(v)
            elif k == "ssl":
                conf[k] = v.lower() in ("1", "true", "yes", "on")
            else:
                conf[k] = v
    return conf


def load_channels(path=CHANNELS_CONF):
    channels = []
    if not os.path.exists(path):
        log.warning("No channels.conf at %s", path)
        return channels
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith(";") or line.startswith("//"):
                continue
            channels.append(line)
    return channels
