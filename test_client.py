import argparse
import socket
parser = argparse.ArgumentParser()
parser.add_argument('ip', help='IP of Windows USB printer host')
args = parser.parse_args()
# Requires ESC/POS-compatible thermal printer and RAW-capable Windows queue.
data = b'\x1b@TEST TCP 9100\nUSB NETWORK PRINT\n\n\n'
with socket.create_connection((args.ip, 9100), timeout=5) as sock:
    sock.sendall(data)
    sock.shutdown(socket.SHUT_WR)
print('ESC/POS job sent')
