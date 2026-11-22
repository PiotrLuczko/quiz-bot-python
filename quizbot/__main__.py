import logging
import os
import sys

from . import onoff
from .bot import Bot

log = logging.getLogger(__name__)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )
    onoff.wait_until_enabled()
    bot = Bot()
    onoff.watch_for_disable(lambda: restart_switched_off(bot))
    bot.run()


def restart_switched_off(bot):
    """Leave IRC and replace this process with a fresh one, which waits for
    onoff.conf to say on again; the PID stays, so systemd sees no change."""
    log.info("leaving IRC and waiting for the bot to be switched on again")
    bot.irc.close()
    sys.stdout.flush()
    os.execv(sys.executable, _command_line())


def _command_line():
    # sys.orig_argv (Python 3.10+) repeats exactly how we were started
    return getattr(sys, "orig_argv", [sys.executable, "-m", __package__])


if __name__ == "__main__":
    main()
