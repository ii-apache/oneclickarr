"""A web server that answers with and without a lock on the same port, so nobody has to know which one to type."""
import contextlib
import http.server
import ipaddress
import logging
import os
import socket
import ssl
import sys

log = logging.getLogger("oneclickarr")


def stranger(address, headers):
    """Does this come from the internet? At home and through Tailscale everybody has an address that only counts there. A page in between, such as Nginx Proxy Manager, tells who asked it."""
    told = [x.strip().strip('"') for name in ("X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP") for line in headers.get_all(name) or [] for x in line.split(",")]
    for one in [address, *told]:
        with contextlib.suppress(ValueError):
            at = ipaddress.ip_address(one.split("%")[0].strip("[]"))
            at = getattr(at, "ipv4_mapped", None) or at
            if at.is_global:
                return True
    return False


class Keys:
    """The certificate of this server. When the file changes, the next visitor gets the new one."""

    def __init__(self, cert, key=None):
        self.cert, self.key, self.mark, self.ready = cert, key, None, None

    def now(self):
        """None while there is none."""
        try:
            at = os.stat(self.cert)
        except OSError:
            self.mark = self.ready = None
            return None
        mark = (at.st_mtime_ns, at.st_ino)
        if mark != self.mark:
            fresh = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            fresh.minimum_version = ssl.TLSVersion.TLSv1_2
            fresh.set_alpn_protocols(["http/1.1"])
            try:
                fresh.load_cert_chain(self.cert, self.key)
            except (OSError, ssl.SSLError) as e:  # half written just now: the one from before is good for a moment longer
                log.info("The certificate can't be read: %s", e)
                return self.ready
            self.mark, self.ready = mark, fresh
        return self.ready


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128
    keys = None

    def finish_request(self, request, client_address):
        request.settimeout(30)
        try:
            first = request.recv(1, socket.MSG_PEEK)
        except OSError:
            return
        if first != b"\x16":
            return super().finish_request(request, client_address)
        ready = self.keys and self.keys.now()
        if not ready:
            return
        try:
            line = ready.wrap_socket(request, server_side=True)
        except (OSError, ValueError):  # a device that does not know the certificate goes away here
            return
        with contextlib.suppress(OSError), line:
            super().finish_request(line, client_address)

    def handle_error(self, request, client_address):
        kind = sys.exc_info()[0]
        if kind and issubclass(kind, (ConnectionError, TimeoutError, ssl.SSLError)):
            return  # somebody closed the page
        log.exception("A question of the page went wrong")
