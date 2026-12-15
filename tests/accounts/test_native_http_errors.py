"""A failed read names the upstream's own reason; a failed write never quotes the reply."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from unittest import TestCase

from subsystems.accounts.portal.integrations.native_http import JSONClient, NativeError


class Reply(BaseHTTPRequestHandler):
    def _send(self):
        body = b'{"message": "The Accept header   must be JSON", "echo": "secret-value"}'
        self.send_response(400)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _send

    def log_message(self, *args):
        pass


class ErrorDetailTests(TestCase):
    def setUp(self):
        self.server = HTTPServer(('127.0.0.1', 0), Reply)
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = JSONClient('Photos', 'http://127.0.0.1:%d' % self.server.server_port)

    def test_a_read_says_why(self):
        with self.assertRaises(NativeError) as caught:
            self.client.request('GET', '/x')
        self.assertEqual(caught.exception.status, 400)
        self.assertIn('(HTTP 400): The Accept header must be JSON', str(caught.exception))
        self.assertNotIn('secret-value', str(caught.exception))

    def test_a_write_never_quotes_the_reply(self):
        with self.assertRaises(NativeError) as caught:
            self.client.request('POST', '/x', {'password': 'secret-value'})
        self.assertEqual(caught.exception.detail, '')
        self.assertNotIn('Accept header', str(caught.exception))
