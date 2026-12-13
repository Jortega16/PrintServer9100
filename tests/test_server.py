import importlib.util
import socket
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.modules['win32print'] = types.ModuleType('win32print')
spec = importlib.util.spec_from_file_location('printserver_test', Path(__file__).resolve().parents[1] / 'server.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class RawForwardingTests(unittest.TestCase):
    def setUp(self):
        p = sys.modules['win32print']
        p.OpenPrinter = MagicMock(return_value=1)
        p.StartDocPrinter = MagicMock(return_value=123)
        p.WritePrinter = MagicMock(side_effect=lambda handle, payload: len(payload))
        p.EndDocPrinter = MagicMock()
        p.ClosePrinter = MagicMock()
        self.p = p
        self.server = module.Server(('127.0.0.1', 0), module.Handler)
        self.server.printer_name = 'TEST'
        self.server.allowed_ips = set()
        self.server.max_bytes = 1024
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def send(self, payload):
        with socket.create_connection(self.server.server_address, timeout=2) as client:
            client.sendall(payload)
            client.shutdown(socket.SHUT_WR)
            while client.recv(1024):
                pass

    def test_forwards_raw_bytes(self):
        self.send(b'ESC/POS bytes')
        self.p.WritePrinter.assert_called_once_with(1, b'ESC/POS bytes')

    def test_rejects_job_over_limit(self):
        self.server.max_bytes = 4
        self.send(b'12345')
        self.p.OpenPrinter.assert_not_called()

    def test_rejects_unlisted_ip(self):
        self.server.allowed_ips = {'192.0.2.1'}
        self.send(b'data')
        self.p.OpenPrinter.assert_not_called()

if __name__ == '__main__':
    unittest.main()
