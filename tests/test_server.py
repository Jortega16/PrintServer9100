import argparse
import ipaddress
import socket
import socketserver
import sys
import threading
import unittest
from unittest import mock

import server


class ConfigurationTests(unittest.TestCase):
    def test_parses_ip_addresses_and_networks(self):
        networks = server.parse_allowed_networks(['192.168.1.12', '10.0.0.0/8'])

        self.assertEqual(networks[0], ipaddress.ip_network('192.168.1.12/32'))
        self.assertTrue(server.client_is_allowed('10.5.6.7', networks))
        self.assertFalse(server.client_is_allowed('192.168.2.12', networks))

    def test_rejects_invalid_allow_network(self):
        with self.assertRaises(argparse.ArgumentTypeError):
            server.parse_allowed_networks(['not-an-ip'])

    def test_rejects_invalid_numeric_options(self):
        for option in (['--max-mb', '0'], ['--max-workers', '-1'], ['--port', '65536']):
            with self.subTest(option=option), self.assertRaises(SystemExit):
                server.parse_args(['--printer', 'Test printer', *option])

    def test_parses_server_limits(self):
        args = server.parse_args([
            '--printer', 'Test printer',
            '--allow', '192.168.1.0/24',
            '--max-workers', '8',
        ])

        self.assertEqual(args.max_workers, 8)
        self.assertEqual(args.allowed_networks, (ipaddress.ip_network('192.168.1.0/24'),))


class PrintJobTests(unittest.TestCase):
    def setUp(self):
        self.win32print = mock.MagicMock()
        self.win32print.OpenPrinter.return_value = 'printer-handle'
        self.win32print.StartDocPrinter.return_value = 42
        self.win32print.WritePrinter.side_effect = lambda _printer, payload: len(payload)

    def test_submits_raw_job_and_closes_resources(self):
        with mock.patch.dict(sys.modules, {'win32print': self.win32print}):
            result = server.submit_print_job('Test printer', '192.168.1.5', b'raw data')

        self.assertTrue(result)
        self.win32print.StartDocPrinter.assert_called_once_with(
            'printer-handle', 1, ('TCP9100 from 192.168.1.5', None, 'RAW')
        )
        self.win32print.WritePrinter.assert_called_once_with('printer-handle', b'raw data')
        self.win32print.EndDocPrinter.assert_called_once_with('printer-handle')
        self.win32print.ClosePrinter.assert_called_once_with('printer-handle')
        self.win32print.AbortPrinter.assert_not_called()

    def test_aborts_job_when_printer_writes_fewer_bytes(self):
        self.win32print.WritePrinter.side_effect = None
        self.win32print.WritePrinter.return_value = 2
        with self.assertLogs('printserver', level='ERROR') as captured:
            with mock.patch.dict(sys.modules, {'win32print': self.win32print}):
                result = server.submit_print_job(
                    'Test printer', '192.168.1.5', b'raw data'
                )

        self.assertFalse(result)
        self.assertIn('Print job from 192.168.1.5 failed', captured.output[0])
        self.assertIn(
            'printer accepted 2 of 8 bytes',
            str(captured.records[0].exc_info[1]),
        )
        self.win32print.AbortPrinter.assert_called_once_with('printer-handle')
        self.win32print.EndDocPrinter.assert_not_called()
        self.win32print.ClosePrinter.assert_called_once_with('printer-handle')

    def test_reports_printer_errors_and_aborts_started_job(self):
        self.win32print.WritePrinter.side_effect = OSError('spooler unavailable')
        with self.assertLogs('printserver', level='ERROR') as captured:
            with mock.patch.dict(sys.modules, {'win32print': self.win32print}):
                result = server.submit_print_job(
                    'Test printer', '192.168.1.5', b'raw data'
                )

        self.assertFalse(result)
        self.assertIn('spooler unavailable', str(captured.records[0].exc_info[1]))
        self.win32print.AbortPrinter.assert_called_once_with('printer-handle')
        self.win32print.ClosePrinter.assert_called_once_with('printer-handle')


class ServerTests(unittest.TestCase):
    def start_server(self, request_handler, max_workers=1):
        print_server = server.Server(
            ('127.0.0.1', 0), request_handler, max_workers=max_workers
        )
        thread = threading.Thread(target=print_server.serve_forever, daemon=True)
        thread.start()

        def stop_server():
            print_server.shutdown()
            thread.join(2)
            print_server.server_close()

        self.addCleanup(stop_server)
        return print_server

    def test_rejects_connections_when_worker_limit_is_reached(self):
        handler_started = threading.Event()

        class BlockingHandler(socketserver.BaseRequestHandler):
            def handle(self):
                handler_started.set()
                self.request.recv(1)

        print_server = self.start_server(BlockingHandler)
        first = socket.create_connection(print_server.server_address, timeout=2)
        self.addCleanup(first.close)
        self.assertTrue(handler_started.wait(2))

        with socket.create_connection(print_server.server_address, timeout=2) as second:
            second.settimeout(2)
            self.assertEqual(second.recv(1), b'')

    def test_accepts_allowed_job_and_rejects_oversized_job(self):
        print_server = self.start_server(server.Handler)
        print_server.printer_name = 'Test printer'
        print_server.allowed_networks = (ipaddress.ip_network('127.0.0.1/32'),)
        print_server.max_bytes = 3
        win32print = mock.MagicMock()
        win32print.OpenPrinter.return_value = 'printer-handle'
        win32print.StartDocPrinter.return_value = 7
        win32print.WritePrinter.side_effect = lambda _printer, payload: len(payload)

        with mock.patch.dict(sys.modules, {'win32print': win32print}):
            with socket.create_connection(print_server.server_address, timeout=2) as client:
                client.sendall(b'abc')
                client.shutdown(socket.SHUT_WR)
                self.assertEqual(client.recv(1), b'')
            win32print.EndDocPrinter.assert_called_once()

            with self.assertLogs('printserver', level='WARNING') as captured:
                with socket.create_connection(print_server.server_address, timeout=2) as client:
                    client.sendall(b'abcd')
                    client.shutdown(socket.SHUT_WR)
                    self.assertEqual(client.recv(1), b'')
            self.assertIn('Rejected oversized job', captured.output[0])
            self.assertEqual(win32print.StartDocPrinter.call_count, 1)

    def test_rejects_client_outside_allowlist(self):
        print_server = self.start_server(server.Handler)
        print_server.printer_name = 'Test printer'
        print_server.allowed_networks = (ipaddress.ip_network('192.0.2.0/24'),)
        print_server.max_bytes = 3
        win32print = mock.MagicMock()

        with mock.patch.dict(sys.modules, {'win32print': win32print}):
                with self.assertLogs('printserver', level='WARNING') as captured:
                    with socket.create_connection(print_server.server_address, timeout=2) as client:
                        client.sendall(b'abc')
                        client.shutdown(socket.SHUT_WR)
                        self.assertEqual(client.recv(1), b'')

        self.assertIn('Rejected connection', captured.output[0])
        win32print.OpenPrinter.assert_not_called()


if __name__ == '__main__':
    unittest.main()
