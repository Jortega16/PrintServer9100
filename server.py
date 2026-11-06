import argparse
import logging
import socketserver
import win32print

LOG = logging.getLogger('printserver')

class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        # RAW 9100 commonly treats TCP connection closure as end-of-job.
        peer = self.client_address[0]
        server = self.server
        if server.allowed_ips and peer not in server.allowed_ips:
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
                    LOG.warning('Rejected oversized job from %s', peer)
                    return
                chunks.append(block)
        except TimeoutError:
            LOG.error('Client %s timed out before closing connection', peer)
            return
        if not chunks:
            return
        printer = None
        started = False
        try:
            printer = win32print.OpenPrinter(server.printer_name)
            job_id = win32print.StartDocPrinter(printer, 1, ('TCP9100 from ' + peer, None, 'RAW'))
            started = True
            sent = win32print.WritePrinter(printer, b''.join(chunks))
            LOG.info('Job %s from %s: %s/%s bytes queued', job_id, peer, sent, size)
        except Exception:
            LOG.exception('Printing failed')
        finally:
            if started:
                try:
                    win32print.EndDocPrinter(printer)
                except Exception:
                    LOG.exception('Failed ending print job')
            if printer:
                win32print.ClosePrinter(printer)

class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

def main():
    parser = argparse.ArgumentParser(description='USB Windows print queue exposed as TCP RAW 9100')
    parser.add_argument('--printer', required=True, help='Exact installed Windows printer name')
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--port', type=int, default=9100)
    parser.add_argument('--allow', action='append', default=[], help='Client IP allowed (repeatable); empty allows all network clients')
    parser.add_argument('--max-mb', type=int, default=20)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    with Server((args.host, args.port), Handler) as srv:
        srv.printer_name = args.printer
        srv.allowed_ips = set(args.allow)
        srv.max_bytes = args.max_mb * 1024 * 1024
        LOG.info('Listening on %s:%d -> %s', args.host, args.port, args.printer)
        srv.serve_forever()

if __name__ == '__main__':
    main()
