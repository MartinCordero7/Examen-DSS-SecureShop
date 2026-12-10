import base64
import hashlib
import hmac
import json
import os
import time

import pytest

from conftest import token_payload

USERS = "/api/v1/users"
AUTH = "/api/v1/auth"
ASSIGNMENTS = "/api/v1/user-roles"


def test_login_and_password_rejection(api, people):
    response = api.request("GET", f"{AUTH}/me", people.admin.token, headers={"X-Request-Id": "users-contract"})
    identity = response.expect(200)
    assert response.headers["X-Request-Id"] == "users-contract"
    assert identity["roles"] == ["ADMIN"]
    assert identity["userId"] == people.admin.id
    assert set(identity) == {"roles", "userId", "email", "username"}
    api.login(identity["username"], "invalid-'literal").expect(401)


@pytest.mark.parametrize("invalid", ["expired", "issuer", "audience", "missing_exp", "type", "unknown_user", "algorithm"])
def test_signed_claim_validation(api, people, invalid):
    secret = os.environ.get("SECURESHOP_TEST_JWT_SECRET")
    if not secret:
        pytest.skip("SECURESHOP_TEST_JWT_SECRET habilita la verificación de claims firmados")
    current = token_payload(people.admin.token)
    if invalid == "missing_exp":
        current.pop("exp")
    elif invalid != "algorithm":
        claim, value = {
            "expired": ("exp", int(time.time()) - 1),
            "issuer": ("iss", "integration-other-issuer"),
            "audience": ("aud", "integration-other-audience"),
            "type": ("typ", "refresh"),
            "unknown_user": ("sub", "dfdc4df5-44de-408a-9feb-0f3692a0ec35"),
        }[invalid]
        current[claim] = value

    def encode(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    header = (encode(json.dumps({"alg": "HS512", "typ": "JWT"}).encode())
              if invalid == "algorithm" else people.admin.token.split(".")[0].encode())
    unsigned = header + b"." + encode(json.dumps(current).encode())
    digest = hashlib.sha512 if invalid == "algorithm" else hashlib.sha256
    signature = hmac.new(secret.encode(), unsigned, digest).digest()
    token = (unsigned + b"." + encode(signature)).decode()
    api.request("GET", f"{AUTH}/me", token).expect(401)


def test_signature_tampering_and_identity_headers(api, people):
    head, payload, signature = people.admin.token.split(".")
    replacement = "A" if signature[0] != "A" else "B"
    api.request("GET", f"{AUTH}/me", f"{head}.{payload}.{replacement}{signature[1:]}").expect(401)
    api.request("GET", f"{AUTH}/me", headers={"X-User-Id": people.admin.id, "X-Roles": "ADMIN"}).expect(401)
    identity = api.request("GET", f"{AUTH}/me", people.customer.token, headers={
        "X-User-Id": people.admin.id, "X-Roles": "ADMIN",
    }).expect(200)
    assert identity["userId"] == people.customer.id and identity["roles"] == ["CLIENTE"]


def test_user_permissions_and_profile_whitelist(api, people):
    admin, operator, client = people.admin, people.operator, people.customer
    assert api.request("GET", USERS, admin.token).expect(200)["data"]
    assert api.request("GET", USERS, operator.token).expect(200)["data"]
    api.request("POST", USERS, client.token, {}).expect(403)
    api.request("GET", f"{USERS}/{admin.id}", client.token).expect(403)
    api.request("PATCH", f"{USERS}/{admin.id}", operator.token, {"estado": False}).expect(403)
    api.request("POST", "/api/v1/roles", operator.token, {"rol": "TEST"}).expect(403)
    api.request("POST", ASSIGNMENTS, operator.token, {"userId": client.id, "roleId": people.roles["ADMIN"]}).expect(403)
    api.request("PATCH", f"{USERS}/me", client.token, {"estado": False}).expect(400)
    profile = api.request("PATCH", f"{USERS}/me", client.token, {"apellidos": "O'Connor"}).expect(200)
    assert profile["apellidos"] == "O'Connor"
    assert "password" not in profile and "passwordHash" not in profile
    api.request("GET", f"{USERS}/{client.id}", admin.token).expect(200)


def test_live_role_changes_logout_and_disabled_account(api, people):
    admin, subject = people.admin, people.other
    role = people.roles["OPERADOR"]
    grant = {"userId": subject.id, "roleId": role}
    api.request("POST", ASSIGNMENTS, admin.token, grant).expect(201)
    try:
        assert "OPERADOR" in api.request("GET", f"{AUTH}/me", subject.token).expect(200)["roles"]
    finally:
        api.request("DELETE", f"{ASSIGNMENTS}/{subject.id}/{role}", admin.token).expect(204)
    assert "OPERADOR" not in api.request("GET", f"{AUTH}/me", subject.token).expect(200)["roles"]
    api.request("PATCH", f"{USERS}/{subject.id}", admin.token, {"estado": False}).expect(200)
    try:
        api.request("GET", f"{AUTH}/me", subject.token).expect(401)
    finally:
        api.request("PATCH", f"{USERS}/{subject.id}", admin.token, {"estado": True}).expect(200)
    api.request("POST", f"{AUTH}/logout", subject.token).expect(204)
    api.request("GET", f"{AUTH}/me", subject.token).expect(401)
    api.request("PATCH", f"{USERS}/{subject.id}", admin.token, {"apellidos": "Versión actualizada"}).expect(200)
    api.request("GET", f"{AUTH}/me", subject.token).expect(401)


def test_existing_modules_menus_roles_and_assignments(api, people):
    admin = people.admin.token
    modules = api.request("GET", "/api/v1/modulos", admin).expect(200)["data"]
    assert modules
    api.request("GET", f"/api/v1/modulos/{modules[0]['id']}/menus", admin).expect(200)
    api.request("GET", "/api/v1/menus/mis-roles", admin).expect(200)
    api.request("GET", f"/api/v1/roles/{people.roles['ADMIN']}/modulos", admin).expect(200)
    api.request("GET", f"{ASSIGNMENTS}/user/{people.admin.id}", admin).expect(200)
    for path in ("/api/v1/modulos", "/api/v1/menus/mis-roles", "/api/v1/roles",
                 f"{ASSIGNMENTS}/user/{people.admin.id}"):
        api.request("GET", path, people.operator.token).expect(403)
        api.request("GET", path, people.customer.token).expect(403)


def test_registration_assigns_client_and_rejects_privileged_role_or_duplicate(api, people):
    from uuid import uuid4

    nonce = uuid4().int
    data = {
        "cedula": f"{nonce % 10**10:010d}", "telefono": f"{(nonce // 10**10) % 10**10:010d}",
        "nombres": "Cuenta prueba", "apellidos": "SecureShop", "fechaNacimiento": "1990-01-01",
        "email": f"new-{nonce:x}@example.test", "password": "TestOnlyPassword-not-shared",
    }
    api.request("POST", USERS, people.admin.token, data | {"roleId": people.roles["ADMIN"]}).expect(400)
    user = api.request("POST", USERS, people.admin.token, data).expect(201)
    assert [row["role"]["rol"] for row in user["userRoles"]] == ["CLIENTE"]
    api.request("POST", USERS, people.admin.token, data).expect(409)


def test_registration_has_a_bounded_quota_for_an_authenticated_actor(api, people):
    profile = api.request("GET", f"{USERS}/me", people.admin.token).expect(200)
    data = {
        "cedula": "8004999792", "telefono": "8004999793",
        "nombres": "Cuota de prueba", "apellidos": "SecureShop", "fechaNacimiento": "1990-01-01",
        "email": profile["email"],
    }
    for _ in range(11):
        result = api.request("POST", USERS, people.admin.token, data)
        if result.status == 429:
            break
        result.expect(409)
    else:
        assert False, "El límite de altas no devolvió HTTP 429"


def test_internal_identity_requires_service_secret_and_user_token(api, people):
    technical = os.environ.get("SECURESHOP_TEST_DIRECT_IDENTITY")
    if not technical:
        pytest.skip("Requiere acceso directo a Usuarios en el entorno temporal")
    path = f"{AUTH}/internal/me"
    api.request("GET", path, people.customer.token).expect(401)
    api.request("GET", path, people.customer.token, headers={"X-Service-Credential": "A" * 64}).expect(401)
    trusted = {"X-Service-Credential": technical, "X-Request-Id": "stride-local-user"}
    api.request("GET", path, headers=trusted).expect(401)
    identity = api.request("GET", path, people.customer.token, headers=trusted).expect(200)
    assert identity["userId"] == people.customer.id and identity["roles"] == ["CLIENTE"]
    api.request("GET", USERS, headers=trusted).expect(401)


def test_login_quota_returns_http_429(api, people):
    for _ in range(7):
        response = api.login("stride-quota-fixture", "contraseña-incorrecta")
        if response.status == 429:
            return
        response.expect(401)
    pytest.fail("No se aplicó la cuota de intentos de login")
