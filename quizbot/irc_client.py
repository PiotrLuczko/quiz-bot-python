import logging
import socket
import ssl
import threading
import time

log = logging.getLogger("quizbot.irc")

RECV_TIMEOUT = 60        # seconds; recv wakes up this often to check liveness
IDLE_PING_AFTER = 120    # no traffic for this long -> send keepalive PING
DEAD_AFTER = 240         # no traffic for this long -> declare connection dead


class IRCClient:
    def __init__(self, server, port, nick, realname="bot", username=None,
                 use_ssl=True, server_password="", nickserv_password=""):
        self.server = server
        self.port = port
        self.config_nick = nick  # nick from the config file; we must run as this
        self.nick = nick
        self.realname = realname
        self.username = username or nick
        self.use_ssl = use_ssl
        self.server_password = server_password
        self.nickserv_password = nickserv_password

        self.sock = None
        self.send_lock = threading.Lock()
        self.channels = set()
        self.on_message = None
        self.on_ready = None
        self.on_join = None  # (nick, chan)
        self.on_disconnect = None
        self.running = False
        self.reconnect_requested = False

    def connect(self):
        self.reconnect_requested = False
        self.nick = self.config_nick
        raw = socket.create_connection((self.server, self.port), timeout=30)
        raw.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        if hasattr(socket, "TCP_KEEPIDLE"):
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 60)
        if hasattr(socket, "TCP_KEEPINTVL"):
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 20)
        if hasattr(socket, "TCP_KEEPCNT"):
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 5)
        if self.use_ssl:
            ctx = ssl.create_default_context()
            self.sock = ctx.wrap_socket(raw, server_hostname=self.server)
        else:
            self.sock = raw
        self.sock.settimeout(RECV_TIMEOUT)

        if self.server_password:
            self._raw(f"PASS {self.server_password}")
        self._raw(f"NICK {self.nick}")
        self._raw(f"USER {self.username} 0 * :{self.realname}")
        log.info("Connected to %s:%s as %s", self.server, self.port, self.nick)

    def _raw(self, line):
        with self.send_lock:
            data = (line + "\r\n").encode("utf-8", errors="replace")
            try:
                self.sock.sendall(data)
            except OSError as e:
                log.error("send failed: %s", e)

    def send_raw(self, line):
        self._raw(line)

    def privmsg(self, target, text):
        for chunk in _chunk(text, 400):
            self._raw(f"PRIVMSG {target} :{chunk}")

    def join(self, channel):
        self._raw(f"JOIN {channel}")
        self.channels.add(channel)

    def run_forever(self):
        self.running = True
        buf = b""
        last_recv = time.time()
        ping_sent = False
        while self.running:
            try:
                data = self.sock.recv(4096)
            except socket.timeout:
                idle = time.time() - last_recv
                if idle >= DEAD_AFTER:
                    log.warning("no data for %ds, assuming dead connection", int(idle))
                    break
                if idle >= IDLE_PING_AFTER and not ping_sent:
                    log.info("idle %ds, sending keepalive PING", int(idle))
                    self._raw(f"PING :{self.server}")
                    ping_sent = True
                continue
            except OSError as e:
                log.error("recv failed: %s", e)
                break
            if not data:
                log.warning("server closed connection")
                break
            last_recv = time.time()
            ping_sent = False
            buf += data
            while b"\r\n" in buf:
                line, buf = buf.split(b"\r\n", 1)
                try:
                    text = line.decode("utf-8")
                except UnicodeDecodeError:
                    text = line.decode("latin-1", errors="replace")
                self._handle_line(text)
                if self.reconnect_requested:
                    break
            if self.reconnect_requested:
                break
        if self.reconnect_requested:
            try:
                self.sock.close()
            except Exception:
                pass
        if self.on_disconnect:
            try:
                self.on_disconnect()
            except Exception:
                log.exception("on_disconnect handler failed")

    def _handle_line(self, line):
        if not line:
            return
        # IRCv3 message tags: "@key=value;key2=value2 ..."
        line = _strip_tags(line)
        if not line:
            return
        if line.startswith("PING "):
            self._raw("PONG " + line[5:])
            return

        prefix = ""
        if line.startswith(":"):
            prefix, _, line = line[1:].partition(" ")
        parts = line.split(" ", 2)
        if not parts:
            return
        cmd = parts[0]

        if cmd == "001":
            if len(parts) >= 2:
                self.nick = parts[1]
            if self.nick.lower() != self.config_nick.lower():
                # e.g. 433 forced "Nick_" because the old session still holds it
                log.warning("registered as %s instead of %s; requesting reconnect",
                            self.nick, self.config_nick)
                self.reconnect_requested = True
                return
            if self.nickserv_password:
                self.privmsg("NickServ", f"IDENTIFY {self.nickserv_password}")
            if self.on_ready:
                try:
                    self.on_ready()
                except Exception:
                    log.exception("on_ready handler failed")
        elif cmd == "PRIVMSG":
            if len(parts) < 3:
                return
            target = parts[1]
            msg = parts[2]
            if msg.startswith(":"):
                msg = msg[1:]
            nick = prefix.split("!", 1)[0]
            if self.on_message:
                try:
                    self.on_message(nick, target, msg)
                except Exception:
                    log.exception("on_message handler failed")
        elif cmd == "JOIN":
            if len(parts) < 2:
                return
            chan = parts[1].lstrip(":")
            nick = prefix.split("!", 1)[0]
            if self.on_join:
                try:
                    self.on_join(nick, chan)
                except Exception:
                    log.exception("on_join handler failed")
        elif cmd == "NICK":
            if len(parts) < 2:
                return
            new_nick = parts[1].lstrip(":")
            old_nick = prefix.split("!", 1)[0]
            if old_nick.lower() == self.nick.lower():
                log.warning("own nick changed: %s -> %s", self.nick, new_nick)
                self.nick = new_nick
                if new_nick.lower() != self.config_nick.lower():
                    log.warning("nick differs from configured %s; requesting reconnect",
                                self.config_nick)
                    self.reconnect_requested = True
        elif cmd == "433":
            self.nick = self.nick + "_"
            self._raw(f"NICK {self.nick}")

    def close(self):
        self.running = False
        try:
            self._raw("QUIT :bye")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


def _strip_tags(line):
    """Drop IRCv3 message tags ("@key=value;...") from a raw line.

    Tagged and untagged (plain IRC / non-IRCv3) lines both parse the same
    way once tags are removed.
    """
    if line.startswith("@"):
        _, _, rest = line.partition(" ")
        return rest
    return line


def _chunk(text, maxlen):
    out = []
    text = text.replace("\r", "").replace("\n", " ")
    while len(text) > maxlen:
        pos = text.rfind(" ", 0, maxlen)
        if pos < maxlen // 2:
            pos = maxlen
        out.append(text[:pos].strip())
        text = text[pos:].strip()
    if text:
        out.append(text)
    return out
