"""On/off switch in onoff.conf: enable or disable the bot on a server
without touching systemd - the process keeps running and follows the file."""
import logging
import os
import re
import threading
import time

log = logging.getLogger(__name__)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONOFF_CONF = os.path.join(ROOT, "onoff.conf")
CHECK_INTERVAL = 30  # seconds between reads of onoff.conf

_SETTING_RE = re.compile(r"^\s*enabled\s*=\s*(\S+)\s*$", re.IGNORECASE)
_ON_VALUES = {"on", "1", "true", "yes", "tak"}
_OFF_VALUES = {"off", "0", "false", "no", "nie"}


def is_enabled(path=ONOFF_CONF):
    """No file or no valid "enabled" line means on: the switch is opt-in."""
    if not os.path.exists(path):
        return True
    with open(path, encoding="utf-8") as f:
        for line in f:
            match = _SETTING_RE.match(line)
            if not match:
                continue
            value = match.group(1).strip("\"'").lower()
            if value in _OFF_VALUES:
                return False
            if value not in _ON_VALUES:
                log.warning("%s: unknown value %r for enabled, treating it as on", path, value)
            return True
    return True


def wait_until_enabled(path=ONOFF_CONF, interval=CHECK_INTERVAL, sleep=time.sleep):
    if is_enabled(path):
        return
    log.info("bot is switched off in %s - waiting until it says enabled = on", path)
    while not is_enabled(path):
        sleep(interval)
    log.info("bot switched on in %s - starting", path)


def watch_for_disable(on_disable, path=ONOFF_CONF, interval=CHECK_INTERVAL):
    """Call on_disable (once) from a background thread when the switch goes off."""
    def watch():
        while is_enabled(path):
            time.sleep(interval)
        log.info("bot switched off in %s", path)
        on_disable()

    threading.Thread(target=watch, name="onoff-watch", daemon=True).start()
