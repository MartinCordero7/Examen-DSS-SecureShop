"""Initialize one project's credentials before PostgreSQL or API containers start."""
import os
import secrets
import tempfile
from pathlib import Path

ROOT = Path("/state")
SERVICE_GROUP = 20000
DATABASES = ("users", "products", "orders")
STOCK = ("READ", "RESERVE", "CONFIRM", "RELEASE")


def expected_files(demo: bool) -> dict[str, Path]:
    files = {"JWT_SECRET": ROOT / "jwt/JWT_SECRET"}
    for service in DATABASES:
        files[f"{service.upper()}_ADMIN_PASSWORD"] = ROOT / service / "admin/POSTGRES_PASSWORD"
        files[f"{service.upper()}_MIGRATION_PASSWORD"] = ROOT / service / "migration/DB_PASSWORD"
        files[f"{service.upper()}_APP_PASSWORD"] = ROOT / service / "app/DB_PASSWORD"
    for action in STOCK:
        name = f"ORDER_{action}_TOKEN"
        files[name] = ROOT / "stock" / name
    for caller in ("product", "order"):
        name = f"IDENTITY_{caller.upper()}_TOKEN"
        files[name] = ROOT / f"identity-{caller}" / name
    if demo:
        for role in ("ADMIN", "OPERATOR"):
            name = f"DEMO_{role}_PASSWORD"
            files[name] = ROOT / "demo" / name
    return files


def value_for(name: str, path: Path, demo: bool) -> str:
    override = os.environ.get(name)
    if path.exists():
        value = path.read_text(encoding="utf-8").rstrip("\n")
        if override and override != value:
            raise ValueError(f"{name} difiere del secreto persistido")
    elif override:
        value = override
    elif demo:
        value = secrets.token_hex(32)
    else:
        raise ValueError(f"Falta {name} para inicializar producción")
    technical = name.startswith(("ORDER_", "IDENTITY_"))
    minimum = 43 if technical else 32 if name == "JWT_SECRET" else 16 if name.startswith("DEMO_") else 12
    if len(value) < minimum or any(char in value for char in "\r\n\0"):
        raise ValueError(f"Formato inválido para {name}")
    if technical and (len(value) > 128 or not value.isascii() or not value.isalnum()):
        raise ValueError(f"Formato inválido para {name}")
    return value


def publish(path: Path, value: str) -> None:
    descriptor, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(value + "\n")
            file.flush()
            os.fsync(file.fileno())
            os.fchown(file.fileno(), 0, SERVICE_GROUP)
            os.fchmod(file.fileno(), 0o440)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def initialize() -> None:
    import fcntl

    mode = os.environ.get("SECURESHOP_DEMO", "1")
    if mode not in {"0", "1"}:
        raise ValueError("SECURESHOP_DEMO requiere 0 o 1")
    if mode == "1" and os.environ.get("GATEWAY_BIND", "127.0.0.1") != "127.0.0.1":
        raise ValueError("El Gateway de demostración debe publicarse en 127.0.0.1")
    mode_file = ROOT / "demo/mode"
    with (ROOT / "demo/.lock").open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if mode_file.exists() and mode_file.read_text(encoding="utf-8").strip() != mode:
            raise ValueError("El modo persistido de este proyecto difiere de SECURESHOP_DEMO")
        files = expected_files(demo=mode == "1")
        values = {path: value_for(name, path, mode == "1") for name, path in files.items()}
        if len(set(values.values())) != len(values):
            raise ValueError("Cada credencial debe utilizar un valor independiente")
        if not mode_file.exists():
            publish(mode_file, mode)
        for path, value in values.items():
            if not path.exists():
                publish(path, value)


if __name__ == "__main__":
    try:
        initialize()
    except (OSError, ValueError) as error:
        raise SystemExit(f"Inicialización de credenciales fallida: {error}") from None
