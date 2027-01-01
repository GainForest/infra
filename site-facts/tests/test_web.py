import base64
import hashlib
import http.server
import threading
import unittest
from unittest import mock

from sitefacts import look, web

WHOLE = b"0123456789" * 10


class Server(http.server.BaseHTTPRequestHandler):
    """Answers in the ways a line that breaks does. Each address counts how often it was asked."""

    asked: dict[str, int] = {}

    def log_message(self, *_: object) -> None:
        pass

    def do_HEAD(self) -> None:
        self.send_response(200)
        self.send_header("content-length", "100")
        self.end_headers()

    def do_GET(self) -> None:
        turn = self.asked[self.path] = self.asked.get(self.path, 0) + 1
        self.send_response(200)
        if self.path.startswith("/pieces"):
            self.send_header("transfer-encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"64\r\n" + (WHOLE + b"\r\n0\r\n\r\n" if turn > 1 and "always" not in self.path else WHOLE[:30]))
            return
        if not self.path.startswith("/unsaid"):
            self.send_header("content-length", "100")
        self.end_headers()
        self.wfile.write(WHOLE if self.path == "/whole" or self.path == "/unsaid" or (turn > 1 and "always" not in self.path) else WHOLE[:30])


class Asked(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.at = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def ask(self, path: str, **more) -> bytes:
        return web.ask(self.at + path, wait=0, **more)

    def test_a_whole_answer_is_given_at_once(self):
        self.assertEqual([self.ask("/whole"), self.ask("/unsaid")], [WHOLE, WHOLE])
        self.assertEqual((Server.asked["/whole"], Server.asked["/unsaid"]), (1, 1))

    def test_an_answer_that_was_cut_is_asked_for_again(self):
        for path in ("/cut", "/pieces"):
            self.assertEqual(self.ask(path), WHOLE)
            self.assertEqual(Server.asked[path], 2)

    def test_one_that_is_always_cut_is_no_answer(self):
        for path in ("/cut-always", "/pieces-always"):
            with self.assertRaises(web.Failed):
                self.ask(path, tries=2)
            self.assertEqual(Server.asked[path], 2)

    def test_asking_whether_a_file_is_there_has_no_body_and_is_whole(self):
        self.assertEqual(self.ask("/whole", method="HEAD", tries=1), b"")

    def test_what_is_longer_than_is_taken_is_told_apart_and_not_asked_for_again(self):
        with self.assertRaises(web.TooLarge):
            self.ask("/whole-but-long", most=20)
        self.assertEqual(Server.asked["/whole-but-long"], 1)


class Files(unittest.TestCase):
    def test_a_file_is_only_taken_when_it_is_the_one_its_address_names(self):
        address = "b" + base64.b32encode(look.PLAIN + hashlib.sha256(WHOLE).digest()).decode().lower().rstrip("=")
        site = look.Site("did:plc:madeupforest", "ridge", address)
        with mock.patch.object(look, "server_of", lambda account: "https://certified.one"):
            with mock.patch.object(web, "ask", lambda *rest, **more: WHOLE):
                self.assertEqual(look.boundary_of(site), WHOLE.decode())
            for body in (b"<html>Try again later</html>", WHOLE[:-1], b""):
                with mock.patch.object(web, "ask", lambda *rest, **more: body), self.assertRaises(web.Failed):
                    look.boundary_of(site)

    def test_a_real_address(self):
        # printf '' | sha256sum, as every server of the network names an empty file.
        self.assertTrue(look.is_of("bafkreihdwdcefgh4dqkjv67uzcmw7ojee6xedzdetojuzjevtenxquvyku", b""))
        self.assertFalse(look.is_of("bafkreihdwdcefgh4dqkjv67uzcmw7ojee6xedzdetojuzjevtenxquvyku", b"x"))
