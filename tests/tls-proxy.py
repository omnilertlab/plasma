#!/usr/bin/env python3
"""mTLS front-end for tests: TLS (client cert required) -> fake daemon.

Env: TLS_DIR (server-cert.pem/server-key.pem/ca.pem), SOCK3 (unix
socket of the fake daemon), TLS_PORT. Used by test-transport.sh to
prove Plasma's DOCKER_TLS_VERIFY path against a real TLS handshake.
"""
import os
import socket
import ssl
import threading

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(os.environ["TLS_DIR"] + "/server-cert.pem",
                    os.environ["TLS_DIR"] + "/server-key.pem")
ctx.load_verify_locations(os.environ["TLS_DIR"] + "/ca.pem")
ctx.verify_mode = ssl.CERT_REQUIRED

srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", int(os.environ["TLS_PORT"])))
srv.listen(64)


def pump(a, b):
    try:
        while True:
            d = a.recv(65536)
            if not d:
                break
            b.sendall(d)
    except OSError:
        pass
    try:
        b.shutdown(socket.SHUT_WR)
    except OSError:
        pass


def handle(c):
    try:
        w = ctx.wrap_socket(c, server_side=True)
        u = socket.socket(socket.AF_UNIX)
        u.connect(os.environ["SOCK3"])
        threading.Thread(target=pump, args=(w, u), daemon=True).start()
        threading.Thread(target=pump, args=(u, w), daemon=True).start()
    except Exception:
        pass


while True:
    c, _ = srv.accept()
    threading.Thread(target=handle, args=(c,), daemon=True).start()
