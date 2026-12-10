import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_compose_publishes_only_gateway_and_separates_database_networks():
    docker = shutil.which("docker")
    if docker is None:
        pytest.skip("Docker CLI no disponible")
    result = subprocess.run(
        [docker, "compose", "--env-file", ".env.example", "config", "--format", "json"],
        cwd=ROOT, env=os.environ, capture_output=True, text=True, timeout=25,
    )
    assert result.returncode == 0, "No se pudo resolver la configuración de Compose"
    config = json.loads(result.stdout)
    services, networks = config["services"], config["networks"]
    assert {name for name, service in services.items() if service.get("ports")} == {"gateway"}
    assert set(services["gateway"]["networks"]) == {"edge", "gateway-users", "gateway-products", "gateway-orders"}
    owners = {"users": "users_db", "products": "product_db", "orders": "orders_db"}
    for owner, database in owners.items():
        network = f"{owner}-db"
        migrator = f"{owner}-migrate"
        assert networks[network]["internal"]
        assert set(services[database]["networks"]) == {network}
        assert set(services[migrator]["networks"]) == {network}
        members = {name for name, spec in services.items() if network in spec.get("networks", {})}
        lifecycle = {f"{owner}-demo"} if owner in {"users", "products"} else set()
        assert members == {owner, database, migrator} | lifecycle
        assert services[owner]["depends_on"][migrator]["condition"] == "service_completed_successfully"
        for actor, scope in ((owner, "app"), (migrator, "migration")):
            sources = {entry["source"] for entry in services[actor]["volumes"] if entry["type"] == "volume"}
            assert f"{owner}-{scope}-credentials" in sources
            assert f"{owner}-admin-credentials" not in sources
            assert "DB_PASSWORD" not in services[actor]["environment"]
        assert services[database]["depends_on"]["credentials-init"]["condition"] == "service_completed_successfully"
        assert services[database]["healthcheck"] and services[database]["volumes"]
    for actor in ("products", "orders"):
        assert "jwt-credentials" not in {entry["source"] for entry in services[actor]["volumes"]}
    assert services["credentials-init"]["network_mode"] == "none"
