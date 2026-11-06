import argparse
import ipaddress
import logging
import socket
import socketserver
import threading

LOG = logging.getLogger('printserver')


def positive_int(value):
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('must be an integer') from exc
    if result < 1:
        raise argparse.ArgumentTypeError('must be greater than zero')
    return result


def port_number(value):
    result = positive_int(value)
    if result > 65535:
        raise argparse.ArgumentTypeError('must be between 1 and 65535')
    return result


def parse_allowed_networks(values):
    try:
        return tuple(ipaddress.ip_network(value, strict=False) for value in values)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f'invalid IP address or network: {exc}') from exc


def client_is_allowed(peer, networks):
    address = ipaddress.ip_address(peer)
    return any(
        address.version == network.version and address in network
        for network in networks
    )


def submit_print_job(printer_name, peer, payload):
    printer = None
    started = False
    try:
        import win32print

        printer = win32print.OpenPrinter(printer_name)
        job_id = win32print.StartDocPrinter(
            printer, 1, ('TCP9100 from ' + peer, None, 'RAW')
        )
        started = True
        sent = win32print.WritePrinter(printer, payload)
        if sent != len(payload):
            raise OSError(f'printer accepted {sent} of {len(payload)} bytes')
        win32print.EndDocPrinter(printer)
        started = False
        LOG.info('Job %s from %s: %s bytes queued', job_id, peer, sent)
        return True
    except Exception:
        LOG.exception('Print job from %s failed', peer)
        if started:
            try:
                win32print.AbortPrinter(printer)
            except Exception:
                LOG.exception('Failed aborting print job from %s', peer)
        return False
    finally:
        if printer:
            try:
                win32print.ClosePrinter(printer)
            except Exception:
                LOG.exception('Failed closing printer handle for %s', peer)


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        # RAW 9100 commonly treats TCP connection closure as end-of-job.
        peer = self.client_address[0]
        server = self.server
        if server.allowed_networks and not client_is_allowed(
            peer, server.allowed_networks
        ):
            LOG.warning('Rejected connection from %s', peer)
            return
        self.request.settimeout(30)
        chunks = []
        size = 0
        try:
            while True:
                block = self.request.recv(16384)
                if not block:
                    break
                size += len(block)
                if size > server.max_bytes:
                    LOG.warning(
                        'Rejected oversized job from %s: limit is %s bytes',
                        peer,
                        server.max_bytes,
                    )
                    return
                chunks.append(block)
        except socket.timeout:
            LOG.error('Client %s timed out before closing connection', peer)
            return
        if not chunks:
            return
        submit_print_job(server.printer_name, peer, b''.join(chunks))


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address, request_handler, max_workers=8):
        self._worker_slots = threading.BoundedSemaphore(max_workers)
        super().__init__(server_address, request_handler)

    def process_request(self, request, client_address):
        if not self._worker_slots.acquire(blocking=False):
            LOG.warning(
                'Rejected connection from %s: server is at capacity',
                client_address[0],
            )
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._worker_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._worker_slots.release()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description='USB Windows print queue exposed as TCP RAW 9100'
    )
    parser.add_argument('--printer', required=True, help='Exact installed Windows printer name')
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--port', type=port_number, default=9100)
    parser.add_argument(
        '--allow',
        action='append',
        default=[],
        metavar='IP_OR_CIDR',
        help='Allowed client IP or network (repeatable; empty allows all clients)',
    )
    parser.add_argument('--max-mb', type=positive_int, default=20)
    parser.add_argument('--max-workers', type=positive_int, default=8)
    args = parser.parse_args(argv)
    if not args.printer.strip():
        parser.error('--printer must not be empty')
    try:
        args.allowed_networks = parse_allowed_networks(args.allow)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
    return args


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    if not args.allowed_networks:
        LOG.warning('No --allow entries configured; all reachable clients may submit print jobs')
    with Server((args.host, args.port), Handler, args.max_workers) as srv:
        srv.printer_name = args.printer
        srv.allowed_networks = args.allowed_networks
        srv.max_bytes = args.max_mb * 1024 * 1024
        LOG.info('Listening on %s:%d -> %s', args.host, args.port, args.printer)
        srv.serve_forever()


if __name__ == '__main__':
    main()
