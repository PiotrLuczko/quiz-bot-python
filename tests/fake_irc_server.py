"""Minimal in-process IRC server for e2e tests."""
import socket
import threading
import time


class FakeIRCServer:
    def __init__(self, host="127.0.0.1", port=0):
        self.host = host
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, port))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.client = None
        self.client_buf = b""
        self.received = []
        self.lock = threading.Lock()
        self.running = False
        self.welcomed = threading.Event()
        self.joined = {}
        self.topics = {}
        self._thread = None
        self.bot_nick = None

    def start(self):
        self.running = True
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self.running = False
        try:
            self.sock.close()
        except Exception:
            pass
        try:
            if self.client:
                self.client.close()
        except Exception:
            pass

    def _accept_loop(self):
        try:
            self.sock.settimeout(5.0)
            conn, _ = self.sock.accept()
            self.client = conn
            self.client.settimeout(None)
            while self.running:
                try:
                    data = self.client.recv(4096)
                except OSError:
                    break
                if not data:
                    break
                self.client_buf += data
                while b"\r\n" in self.client_buf:
                    line, self.client_buf = self.client_buf.split(b"\r\n", 1)
                    self._handle(line.decode("utf-8", errors="replace"))
        except Exception:
            pass

    def _send(self, line):
        if not self.client:
            return
        try:
            self.client.sendall((line + "\r\n").encode("utf-8"))
        except OSError:
            pass

    def _handle(self, line):
        with self.lock:
            self.received.append(line)
        parts = line.split(" ")
        cmd = parts[0].upper()
        if cmd == "NICK":
            self.bot_nick = parts[1]
        elif cmd == "USER":
            self._send(f":fake 001 {self.bot_nick} :Welcome")
            self.welcomed.set()
        elif cmd == "JOIN":
            chan = parts[1]
            self._send(f":{self.bot_nick}!u@h JOIN {chan}")
            self.joined.setdefault(chan, threading.Event()).set()
        elif cmd == "PING":
            self._send("PONG " + " ".join(parts[1:]))
        elif cmd == "TOPIC":
            chan = parts[1]
            topic = line.partition(" :")[2]
            with self.lock:
                self.topics[chan] = topic
            self._send(f":{self.bot_nick}!u@h TOPIC {chan} :{topic}")

    # --- test helpers ---

    def send_privmsg(self, from_nick, target, text):
        self._send(f":{from_nick}!u@h PRIVMSG {target} :{text}")

    def privmsgs_sent(self):
        with self.lock:
            out = []
            for line in self.received:
                if line.startswith("PRIVMSG "):
                    rest = line[len("PRIVMSG "):]
                    target, _, text = rest.partition(" ")
                    if text.startswith(":"):
                        text = text[1:]
                    out.append((target, text))
            return out

    def wait_for_topic(self, chan, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self.lock:
                topic = self.topics.get(chan)
            if topic is not None:
                return topic
            time.sleep(0.05)
        return None

    def wait_for_privmsg(self, predicate, timeout=5.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            for t, m in self.privmsgs_sent():
                if predicate(t, m):
                    return (t, m)
            time.sleep(0.05)
        return None
