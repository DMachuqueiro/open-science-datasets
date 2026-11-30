"""Cliente DevTools local para os testes de navegador, usando a biblioteca padrão."""
import base64
import json
import os
import socket
import struct
from urllib.parse import urlsplit


class CDP:
    def __init__(self, url):
        parsed = urlsplit(url)
        self.socket = socket.create_connection((parsed.hostname, parsed.port), timeout=15)
        key = base64.b64encode(os.urandom(16)).decode()
        self.socket.sendall((f'GET {parsed.path} HTTP/1.1\r\nHost: {parsed.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: http://localhost\r\n\r\n').encode())
        response = b''
        while not response.endswith(b'\r\n\r\n'):
            response += self.socket.recv(1)
        assert b'101' in response.split(b'\r\n')[0], response
        self.next_id = 0

    def send_frame(self, payload, opcode=1):
        mask = os.urandom(4)
        size = len(payload)
        if size < 126:
            header = bytes([128 | opcode, 128 | size])
        elif size < 65536:
            header = bytes([128 | opcode, 128 | 126]) + struct.pack('!H', size)
        else:
            header = bytes([128 | opcode, 128 | 127]) + struct.pack('!Q', size)
        data = bytes(value ^ mask[i % 4] for i, value in enumerate(payload))
        self.socket.sendall(header + mask + data)

    def exact(self, size):
        data = b''
        while len(data) < size:
            chunk = self.socket.recv(size - len(data))
            if not chunk:
                raise ConnectionError('DevTools closed')
            data += chunk
        return data

    def receive(self):
        parts = []
        while True:
            first, second = self.exact(2)
            size = second & 127
            if size == 126:
                size = struct.unpack('!H', self.exact(2))[0]
            elif size == 127:
                size = struct.unpack('!Q', self.exact(8))[0]
            mask = self.exact(4) if second & 128 else None
            payload = self.exact(size)
            if mask:
                payload = bytes(value ^ mask[i % 4] for i, value in enumerate(payload))
            opcode = first & 15
            if opcode == 9:
                self.send_frame(payload, 10)
                continue
            if opcode == 8:
                raise ConnectionError('DevTools closed')
            parts.append(payload)
            if first & 128:
                return json.loads(b''.join(parts))

    def call(self, method, **params):
        self.next_id += 1
        request_id = self.next_id
        self.send_frame(json.dumps({'id': request_id, 'method': method, 'params': params}).encode())
        while True:
            result = self.receive()
            if result.get('id') == request_id:
                if 'error' in result:
                    raise RuntimeError(result['error'])
                return result.get('result', {})

    def close(self):
        self.socket.close()
