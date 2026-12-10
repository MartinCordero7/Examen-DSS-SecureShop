"""Genera los secretos independientes para el despliegue local."""
import os
import secrets
from argparse import ArgumentParser
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = ArgumentParser()
parser.add_argument("--output", default=".env", choices=[".env", ".env.test"])
parser.add_argument("--port", default=8080, type=int, metavar="PUERTO")
args = parser.parse_args()
if not 1 <= args.port <= 65535:
    parser.error("El puerto debe estar entre 1 y 65535")
destination = root / args.output
lines = (root / ".env.example").read_text(encoding="utf-8").splitlines()
try:
    descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
except FileExistsError:
    raise SystemExit(f"Ya existe {args.output}. Se conservaron los secretos actuales.") from None
with os.fdopen(descriptor, "w", encoding="utf-8") as config:
    for line in lines:
        if line.startswith("GATEWAY_PORT="):
            line = f"GATEWAY_PORT={args.port}"
        if line.endswith("="):
            line += secrets.token_hex(32)
        config.write(line + "\n")
print(f"Se creó {args.output} con credenciales independientes.")
