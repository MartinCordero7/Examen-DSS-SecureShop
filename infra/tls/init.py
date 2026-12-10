"""Provision demo TLS certificates in separate, persistent volumes."""
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, mkstemp

ROOT = Path(os.environ.get("SECURESHOP_PKI_ROOT", "/state"))
OPENSSL = os.environ.get("SECURESHOP_OPENSSL", "openssl")
HOSTS = ("gateway", "users", "products", "orders", "users_db", "product_db", "orders_db")
SERVICE_GROUP = 20000


def openssl(*args):
    subprocess.run(
        [OPENSSL, *map(str, args)], check=True,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )


def publish(source, destination, *, public=True):
    descriptor, name = mkstemp(dir=destination.parent)
    pending = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(source.read_bytes())
        if os.name == "posix":
            os.chown(pending, 0, SERVICE_GROUP)
        pending.chmod(0o444 if public else 0o440)
        os.replace(pending, destination)
    finally:
        pending.unlink(missing_ok=True)


def verify(host, cert, key, ca):
    openssl("verify", "-purpose", "sslserver", "-verify_hostname", host, "-CAfile", ca, cert)
    cert_public = subprocess.check_output([OPENSSL, "x509", "-in", str(cert), "-pubkey", "-noout"])
    key_public = subprocess.check_output([OPENSSL, "pkey", "-in", str(key), "-pubout"])
    if cert_public != key_public:
        raise ValueError("El certificado no corresponde a su clave")


def initialize():
    ca = ROOT / "ca/ca.crt"
    ca_key = ROOT / "issuer/ca.key"
    with (ROOT / "issuer/.lock").open("a") as lock, TemporaryDirectory(dir=ROOT / "issuer") as directory:
        if os.name == "posix":
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        demo = os.environ.get("SECURESHOP_DEMO", "1") == "1"
        work = Path(directory)
        if demo and not ca.exists() and not ca_key.exists():
            key, cert = work / "ca.key", work / "ca.crt"
            openssl("req", "-x509", "-newkey", "rsa:3072", "-nodes", "-sha256", "-days", 1825,
                    "-subj", "/CN=SecureShop Demo CA", "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
                    "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-keyout", key, "-out", cert)
            publish(key, ca_key, public=False)
            publish(cert, ca)
        if not ca.is_file() or (demo and not ca_key.is_file()):
            raise ValueError("Falta la CA correspondiente al modo de despliegue")

        for host in HOSTS:
            cert, key = ROOT / host / "server.crt", ROOT / host / "server.key"
            if demo and not cert.exists() and not key.exists():
                request, extensions = work / "host.csr", work / "extensions.conf"
                tmp_key, tmp_cert = work / "host.key", work / "host.crt"
                extensions.write_text(
                    "basicConstraints=critical,CA:FALSE\n"
                    "keyUsage=critical,digitalSignature,keyEncipherment\n"
                    "extendedKeyUsage=serverAuth\n"
                    f"subjectAltName=DNS:{host},DNS:localhost,IP:127.0.0.1\n",
                    encoding="ascii",
                )
                openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={host}",
                        "-keyout", tmp_key, "-out", request)
                openssl("x509", "-req", "-in", request, "-CA", ca, "-CAkey", ca_key,
                        "-set_serial", "0x" + os.urandom(18).hex(), "-days", 365, "-sha256",
                        "-extfile", extensions, "-out", tmp_cert)
                verify(host, tmp_cert, tmp_key, ca)
                publish(tmp_key, key, public=False)
                publish(tmp_cert, cert)
            verify(host, cert, key, ca)


if __name__ == "__main__":
    try:
        initialize()
    except (OSError, ValueError, subprocess.CalledProcessError):
        raise SystemExit("PKI no disponible: comprueba certificados, claves, nombres y vigencia") from None
