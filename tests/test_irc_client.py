import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from quizbot.irc_client import IRCClient
from fake_irc_server import FakeIRCServer


class FakeSocket:
    def __init__(self):
        self.data = b""
        self.closed = False

    def setsockopt(self, *args):
        pass

    def settimeout(self, *args):
        pass

    def sendall(self, data):
        self.data += data

    def close(self):
        self.closed = True


def make_client(nick="QuizBot"):
    client = IRCClient(server="irc.example", port=6667, nick=nick, use_ssl=False)
    client.sock = FakeSocket()
    return client


class NickChangeTest(unittest.TestCase):
    def test_own_nick_change_to_other_nick_requests_reconnect(self):
        client = make_client()
        client._handle_line(":QuizBot!u@h NICK :QuizBot_")
        self.assertEqual(client.nick, "QuizBot_")
        self.assertTrue(client.reconnect_requested)

    def test_own_nick_change_back_to_config_nick_is_ok(self):
        client = make_client()
        client.nick = "QuizBot_"
        client._handle_line(":QuizBot_!u@h NICK :QuizBot")
        self.assertEqual(client.nick, "QuizBot")
        self.assertFalse(client.reconnect_requested)

    def test_own_nick_with_niezident_requests_reconnect(self):
        client = make_client()
        client._handle_line(":QuizBot!u@h NICK :Niezidentyfikowany")
        self.assertEqual(client.nick, "Niezidentyfikowany")
        self.assertTrue(client.reconnect_requested)

    def test_niezident_match_is_case_insensitive(self):
        client = make_client()
        client._handle_line(":QuizBot!u@h NICK :NIEZIDENT_1234")
        self.assertTrue(client.reconnect_requested)

    def test_other_nick_change_ignored(self):
        client = make_client()
        client._handle_line(":alice!u@h NICK :Niezidentyfikowany")
        self.assertEqual(client.nick, "QuizBot")
        self.assertFalse(client.reconnect_requested)

    def test_connect_resets_reconnect_flag(self):
        client = make_client()
        client.reconnect_requested = True
        with mock.patch("quizbot.irc_client.socket.create_connection",
                        return_value=FakeSocket()):
            client.connect()
        self.assertFalse(client.reconnect_requested)

    def test_connect_restores_config_nick(self):
        client = make_client()
        client.nick = "QuizBot_"
        with mock.patch("quizbot.irc_client.socket.create_connection",
                        return_value=FakeSocket()):
            client.connect()
        self.assertEqual(client.nick, "QuizBot")
        self.assertIn(b"NICK QuizBot\r\n", client.sock.data)


class WelcomeNickTest(unittest.TestCase):
    def test_welcome_with_fallback_nick_requests_reconnect(self):
        client = make_client()
        ready = []
        client.on_ready = lambda: ready.append(True)
        client._handle_line(":srv 433 * QuizBot :Nickname is already in use")
        client._handle_line(":srv 001 QuizBot_ :Welcome")
        self.assertEqual(client.nick, "QuizBot_")
        self.assertTrue(client.reconnect_requested)
        self.assertEqual(ready, [])

    def test_welcome_with_config_nick_is_ok(self):
        client = make_client()
        ready = []
        client.on_ready = lambda: ready.append(True)
        client._handle_line(":srv 001 QuizBot :Welcome")
        self.assertFalse(client.reconnect_requested)
        self.assertEqual(ready, [True])


class NickChangeFormatTest(unittest.TestCase):
    """NICK handling must be identical for plain IRC and IRCv3 (tagged) lines."""

    def _handle(self, line):
        client = make_client()
        client._handle_line(line)
        return client

    # ---- plain IRC (no message tags) ----

    def test_normal_irc_nick_change_to_other_nick_reconnects(self):
        client = self._handle(":QuizBot!u@h NICK :QuizBot_")
        self.assertEqual(client.nick, "QuizBot_")
        self.assertTrue(client.reconnect_requested)

    def test_normal_irc_nick_change_to_niezident_reconnects(self):
        client = self._handle(":QuizBot!u@h NICK :Niezidentyfikowany")
        self.assertEqual(client.nick, "Niezidentyfikowany")
        self.assertTrue(client.reconnect_requested)

    # ---- IRCv3 (leading message tags) ----

    def test_ircv3_nick_change_to_other_nick_reconnects(self):
        client = self._handle(
            "@time=2024-01-01T00:00:00.000Z;account=NickServ "
            ":QuizBot!u@h NICK :QuizBot_")
        self.assertEqual(client.nick, "QuizBot_")
        self.assertTrue(client.reconnect_requested)

    def test_ircv3_nick_change_to_niezident_reconnects(self):
        client = self._handle(
            "@time=2024-01-01T00:00:00.000Z;account=NickServ "
            ":QuizBot!u@h NICK :Niezidentyfikowany")
        self.assertEqual(client.nick, "Niezidentyfikowany")
        self.assertTrue(client.reconnect_requested)


class TagStrippingTest(unittest.TestCase):
    def test_plain_ping_is_answered(self):
        client = make_client()
        client._handle_line("PING :irc.example")
        self.assertIn(b"PONG :irc.example\r\n", client.sock.data)

    def test_tagged_ping_is_answered(self):
        client = make_client()
        client._handle_line("@time=2024-01-01T00:00:00.000Z PING :irc.example")
        self.assertIn(b"PONG :irc.example\r\n", client.sock.data)

    def test_tagged_privmsg_is_dispatched(self):
        client = make_client()
        got = []
        client.on_message = lambda nick, target, msg: got.append((nick, target, msg))
        client._handle_line(
            "@time=2024-01-01T00:00:00.000Z :alice!u@h PRIVMSG #chan :hello")
        self.assertEqual(got, [("alice", "#chan", "hello")])


class TopicTest(unittest.TestCase):
    def test_topic_length_defaults_to_307(self):
        self.assertEqual(make_client().topic_length, 307)

    def test_isupport_sets_topic_length(self):
        client = make_client()
        client._handle_line(":srv 005 QuizBot NICKLEN=30 TOPICLEN=360 :are supported by this server")
        self.assertEqual(client.topic_length, 360)

    def test_isupport_without_topiclen_keeps_length(self):
        client = make_client()
        client._handle_line(":srv 005 QuizBot NICKLEN=30 :are supported by this server")
        self.assertEqual(client.topic_length, 307)

    def test_topic_reply_on_join_is_remembered(self):
        client = make_client()
        client._handle_line(":srv 332 QuizBot #Quiz :Hello there")
        self.assertEqual(client.current_topic("#quiz"), "Hello there")

    def test_topic_change_is_remembered(self):
        client = make_client()
        client._handle_line(":alice!u@h TOPIC #quiz :New topic")
        self.assertEqual(client.current_topic("#quiz"), "New topic")

    def test_unknown_topic_is_empty(self):
        self.assertEqual(make_client().current_topic("#quiz"), "")

    def test_set_topic_sends_topic_command(self):
        client = make_client()
        client.set_topic("#quiz", "Top: a")
        self.assertIn(b"TOPIC #quiz :Top: a\r\n", client.sock.data)

    def test_missing_op_is_logged(self):
        client = make_client()
        with self.assertLogs("quizbot.irc", "WARNING"):
            client._handle_line(":srv 482 QuizBot #quiz :You're not channel operator")

    def test_connect_forgets_topics(self):
        client = make_client()
        client._handle_line(":srv 332 QuizBot #quiz :Hello there")
        with mock.patch("quizbot.irc_client.socket.create_connection",
                        return_value=FakeSocket()):
            client.connect()
        self.assertEqual(client.current_topic("#quiz"), "")


class ReconnectLoopTest(unittest.TestCase):
    def test_run_forever_stops_on_niezident_nick(self):
        server = FakeIRCServer()
        server.start()
        self.addCleanup(server.stop)

        client = IRCClient(server="127.0.0.1", port=server.port,
                           nick="QuizBot", use_ssl=False)
        disconnected = threading.Event()
        client.on_disconnect = disconnected.set
        client.connect()
        self.addCleanup(client.close)

        reader = threading.Thread(target=client.run_forever, daemon=True)
        reader.start()
        self.assertTrue(server.welcomed.wait(3.0), "bot never registered")

        server._send("@time=2024-01-01T00:00:00.000Z :QuizBot!u@h NICK :Niezidentyfikowany")

        self.assertTrue(disconnected.wait(3.0), "on_disconnect not called")
        reader.join(3.0)
        self.assertFalse(reader.is_alive(), "run_forever did not stop")
        self.assertTrue(client.reconnect_requested)

    def test_run_forever_stops_on_niezident_nick_normal_irc(self):
        server = FakeIRCServer()
        server.start()
        self.addCleanup(server.stop)

        client = IRCClient(server="127.0.0.1", port=server.port,
                           nick="QuizBot", use_ssl=False)
        disconnected = threading.Event()
        client.on_disconnect = disconnected.set
        client.connect()
        self.addCleanup(client.close)

        reader = threading.Thread(target=client.run_forever, daemon=True)
        reader.start()
        self.assertTrue(server.welcomed.wait(3.0), "bot never registered")

        server._send(":QuizBot!u@h NICK :Niezidentyfikowany")

        self.assertTrue(disconnected.wait(3.0), "on_disconnect not called")
        reader.join(3.0)
        self.assertFalse(reader.is_alive(), "run_forever did not stop")
        self.assertTrue(client.reconnect_requested)

    def test_run_forever_continues_on_other_users_nick_change(self):
        server = FakeIRCServer()
        server.start()
        self.addCleanup(server.stop)

        client = IRCClient(server="127.0.0.1", port=server.port,
                           nick="QuizBot", use_ssl=False)
        client.connect()
        self.addCleanup(client.close)

        reader = threading.Thread(target=client.run_forever, daemon=True)
        reader.start()
        self.assertTrue(server.welcomed.wait(3.0), "bot never registered")

        server._send(":alice!u@h NICK :QuizBot_")

        time.sleep(0.5)
        self.assertTrue(reader.is_alive(), "run_forever should keep running")
        self.assertFalse(client.reconnect_requested)


if __name__ == "__main__":
    unittest.main()
