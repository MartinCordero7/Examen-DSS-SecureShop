import hashlib
import http.server
import os
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOSTS = ("gateway", "users", "products", "orders", "users_db", "product_db", "orders_db")


@pytest.fixture(scope="module")
def certificates(tmp_path_factory):
    command = os.environ.get("SECURESHOP_OPENSSL") or shutil.which("openssl")
    windows_git = Path("C:/Program Files/Git/usr/bin/openssl.exe")
    if not command and windows_git.is_file():
        command = str(windows_git)
    if not command:
        pytest.skip("OpenSSL no está disponible en el host")
    path = tmp_path_factory.mktemp("pki")
    for label in ("ca", "issuer", *HOSTS):
        (path / label).mkdir()
    env = os.environ | {"SECURESHOP_PKI_ROOT": str(path), "SECURESHOP_OPENSSL": command, "SECURESHOP_DEMO": "1"}
    cmd = [sys.executable, str(ROOT / "infra/tls/init.py")]
    subprocess.run(cmd, check=True, env=env, capture_output=True, timeout=60)
    return path, cmd, env


def test_pki_preserves_separate_leaf_certificates_after_restart(certificates):
    root, cmd, env = certificates
    before = {host: hashlib.sha256((root / host / "server.crt").read_bytes()).digest() for host in HOSTS}
    assert len(set(before.values())) == len(HOSTS)
    subprocess.run(cmd, check=True, env=env, capture_output=True, timeout=30)
    after = {host: hashlib.sha256((root / host / "server.crt").read_bytes()).digest() for host in HOSTS}
    assert before == after
    assert sorted(item.name for item in (root / "ca").iterdir()) == ["ca.crt"]


def test_https_client_accepts_trust_and_rejects_unknown_ca_hostname_and_plaintext(certificates):
    root, _, _ = certificates

    class HealthHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), HealthHandler)
    listener = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    listener.load_cert_chain(root / "gateway/server.crt", root / "gateway/server.key")
    server.socket = listener.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    context = ssl.create_default_context(cafile=str(root / "ca/ca.crt"))
    port = server.server_port
    try:
        with urllib.request.urlopen(f"https://127.0.0.1:{port}/health", context=context, timeout=3) as response:
            assert response.status == 200
        with pytest.raises(urllib.error.URLError) as untrusted:
            urllib.request.urlopen(f"https://127.0.0.1:{port}/health", timeout=3)
        assert isinstance(untrusted.value.reason, ssl.SSLCertVerificationError)
        with socket.create_connection(("127.0.0.1", port), timeout=3) as client:
            with pytest.raises(ssl.SSLCertVerificationError):
                context.wrap_socket(client, server_hostname="different.example.test")
        with pytest.raises(OSError):
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=3)
    finally:
        server.shutdown()
        thread.join(timeout=3)
        server.server_close()
