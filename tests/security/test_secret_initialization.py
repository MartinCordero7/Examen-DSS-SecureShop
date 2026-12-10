import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
INIT = ROOT / "infra/secrets/init.py"


def test_demo_secrets_are_generated_without_an_environment_file(tmp_path, monkeypatch):
    module = runpy.run_path(str(INIT))
    monkeypatch.delenv("ORDER_READ_TOKEN", raising=False)
    monkeypatch.delenv("ORDER_CONFIRM_TOKEN", raising=False)
    first = module["value_for"]("ORDER_READ_TOKEN", tmp_path / "read", True)
    second = module["value_for"]("ORDER_CONFIRM_TOKEN", tmp_path / "confirm", True)
    assert len(first) == len(second) == 64
    assert first != second


def test_existing_credentials_are_preserved_and_mismatch_is_rejected(tmp_path, monkeypatch):
    module = runpy.run_path(str(INIT))
    target = tmp_path / "runtime"
    target.write_text("retained-value-for-test-only\n", encoding="utf-8")
    monkeypatch.delenv("AUDIT_DB_PASSWORD", raising=False)
    assert module["value_for"]("AUDIT_DB_PASSWORD", target, True) == "retained-value-for-test-only"
    monkeypatch.setenv("AUDIT_DB_PASSWORD", "replacement-value-for-test-only")
    with pytest.raises(ValueError, match="difiere del secreto persistido"):
        module["value_for"]("AUDIT_DB_PASSWORD", target, True)


def test_production_requires_provisioned_secrets_on_first_start(tmp_path, monkeypatch):
    module = runpy.run_path(str(INIT))
    monkeypatch.delenv("AUDIT_DB_PASSWORD", raising=False)
    with pytest.raises(ValueError, match="inicializar producción"):
        module["value_for"]("AUDIT_DB_PASSWORD", tmp_path / "runtime", False)
