"""Read-only loopback HTTP, git:// and SSH services. No host configuration."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import pwd
import shutil
import socket
import ssl
from socketserver import BaseRequestHandler, TCPServer
import subprocess as sp
from threading import Thread
import unittest

from compare import wait_until
from sync import PoolCase


class Files(SimpleHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            if not isinstance(self.connection, ssl.SSLSocket):
                raise  # An untrusted TLS handshake can close before the GET.

    def translate_path(self, path):
        # Expose only the bare repository, never TLS keys or the pool.
        local = Path(super().translate_path(path))
        bare = self.server.bare
        return str(local if local.is_relative_to(bare) else bare / "missing")

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        self.server.requests.append(self.path)
        if self.headers.get("X-Private"):
            self.server.leaked = True
        if self.server.redirect and not self.path.startswith("/redirect/"):
            self.send_response(302)
            self.send_header("Location", "/redirect/" + self.path)
            self.end_headers()
        elif self.server.offline:
            self.send_error(503, "SECRET")
        else:
            super().do_GET()


class Upload(BaseRequestHandler):
    def handle(self):
        server = self.server
        server.requests.append(self.client_address)
        self.request.settimeout(10)
        if server.offline:
            return
        env = server.env.copy()
        if server.ssh:
            cmd = ["/usr/sbin/sshd", "-i", "-e", "-f", server.config]
        else:
            # Consume only git-daemon's initial service selection packet.
            size = int(self.request.recv(4, socket.MSG_WAITALL), 16)
            packet = self.request.recv(size - 4, socket.MSG_WAITALL)
            if not packet.startswith(b"git-upload-pack /server.git\0"):
                return
            if b"\0version=2\0" in packet:
                env["GIT_PROTOCOL"] = "version=2"
            cmd = ["git", "upload-pack", "--strict", server.bare]
        self.request.settimeout(None)
        sp.run(cmd, env=env, cwd=server.bare, timeout=15, stdin=self.request,
               stdout=self.request, stderr=sp.PIPE)


class Transport(PoolCase):
    def start(self, scheme):
        if scheme in ("http", "https"):
            self.git("update-server-info", cwd=self.server)
            server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Files, directory=self.root))
        else:
            server = TCPServer(("127.0.0.1", 0), Upload)
        if scheme == "https":
            self.cert = self.root / "cert.pem"
            key = self.root / "key.pem"
            sp.run(["openssl", "req", "-newkey", "rsa:2048", "-nodes", "-x509", "-days", "1",
                    "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
                    "-keyout", key, "-out", self.cert], env=self.env, cwd=self.root,
                   capture_output=True, check=True, timeout=15)
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(self.cert, key)
            server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.env = self.env.copy()
        server.ssh = scheme == "ssh"
        server.bare = self.server
        server.requests = []
        server.offline = server.redirect = server.leaked = False
        self.addCleanup(server.server_close)
        worker = Thread(target=server.serve_forever, args=(.03,))
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        self.service = server
        host = f"127.0.0.1:{server.server_address[1]}"
        self.address = f"{scheme}://{host}/server.git"
        self.env["GIT_ALLOW_PROTOCOL"] = f"file:{scheme}"

    def roundtrip(self):
        self.create(source=self.address)
        self.assertTrue(self.service.requests)
        self.service.requests.clear()
        real = self.git("remote", "get-url", "origin")
        self.git("remote", "set-url", "origin", real + "wrong")
        self.call("book", "work", code=3)
        self.assertFalse(self.service.requests)
        if real.startswith(("http://", "https://")):
            self.git("remote", "set-url", "origin", real.replace("://", "://user:SECRET@"))
            self.blocked("book", "private")
            self.assertFalse(self.service.requests)
            self.git("remote", "set-url", "origin", real)
            self.assertEqual(self.call("retry")["state"], "claimed")
            self.call("leave")
            self.service.requests.clear()
        self.git("remote", "set-url", "origin", real)
        self.env["GIT_ALLOW_PROTOCOL"] = "file"
        rid = self.blocked("book", "work")
        self.assertFalse(self.service.requests)
        self.env["GIT_ALLOW_PROTOCOL"] = "file:" + self.address.split(":")[0]
        self.service.offline = True
        self.assertEqual(self.blocked("retry"), rid)
        self.assertTrue(self.service.requests)
        self.service.offline = False
        tip = self.advance()
        self.git("update-server-info", cwd=self.server)
        self.assertEqual(self.call("retry")["reservation_id"], rid)
        self.assertEqual(self.git("rev-parse", "HEAD"), tip)
        self.service.offline = True
        self.assertEqual(self.blocked("leave"), rid)
        self.service.offline = False
        self.assertEqual(self.call("retry")["status"], "free")

    def test_git(self):
        self.start("git")
        self.roundtrip()

    @unittest.skipUnless(shutil.which("openssl"), "requires openssl")
    def test_https(self):
        self.start("https")
        self.env["GIT_SSL_CAINFO"] = str(self.cert)
        self.roundtrip()
        self.git("config", f"http.{self.address}.sslVerify", "false")
        del self.env["GIT_SSL_CAINFO"]
        self.env["GIT_SSL_NO_VERIFY"] = "1"
        self.service.requests.clear()
        self.blocked("book", "untrusted")
        self.assertFalse(self.service.requests)

    def test_http(self):
        self.start("http")
        self.roundtrip()
        self.git("config", f"http.{self.address}.extraHeader", "X-Private: SECRET")
        self.git("config", f"http.{self.address}.followRedirects", "true")
        self.service.requests.clear()
        self.service.redirect = True
        self.blocked("book", "redirect")
        self.assertFalse(self.service.leaked)
        self.assertTrue(self.service.requests)
        self.assertFalse(any(path.startswith("/redirect/") for path in self.service.requests))

    @unittest.skipUnless(os.getuid() and Path("/usr/sbin/sshd").exists() and shutil.which("ssh-agent"),
                         "requires non-root and OpenSSH server and agent")
    def test_ssh(self):
        self.start("ssh")
        account = pwd.getpwuid(os.getuid()).pw_name
        keys = self.root / ".ssh"
        keys.mkdir(mode=0o700)
        for key in ["server", "client"]:
            sp.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", keys / key],
                   cwd=self.root, env=self.env, check=True)
        self.service.config = keys / "sshd_config"
        self.service.config.write_text(f"""HostKey {keys}/server
AuthorizedKeysFile {keys}/client.pub
StrictModes no
PermitUserRC no
AllowUsers {account}
PasswordAuthentication no
AuthenticationMethods publickey
KbdInteractiveAuthentication no
DisableForwarding yes
PermitTTY no
UsePAM no
ForceCommand /usr/bin/git-upload-pack {self.server}
""")
        sock = keys / "agent"
        agent = sp.Popen(["ssh-agent", "-D", "-a", sock], cwd=self.root, env=self.env,
                         stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        self.addCleanup(agent.wait, timeout=5)
        self.addCleanup(agent.terminate)
        wait_until(sock.exists)
        self.env.update(SSH_AUTH_SOCK=str(sock), GIT_SSH_COMMAND="/bin/false")
        sp.run(["ssh-add", "-q", keys / "client"], env=self.env, cwd=self.root, check=True)
        port = self.service.server_address[1]
        hosts = keys / "known_hosts"
        hosts.write_text(f"[127.0.0.1]:{port} " + (keys / "server.pub").read_text())
        self.roundtrip()
        hosts.unlink()
        self.blocked("book", "unknown host")
        self.assertFalse(hosts.exists())


if __name__ == "__main__":
    unittest.main()
