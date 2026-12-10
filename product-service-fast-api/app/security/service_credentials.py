from hmac import compare_digest
from typing import Annotated

from fastapi import Header, HTTPException, Request

from app.core.config import settings


def require_scope(scope: str):
    def check_service(request: Request, x_service_credential: Annotated[list[str] | None, Header()] = None) -> None:
        credential = x_service_credential[0] if x_service_credential and len(x_service_credential) == 1 else ""
        if (
            not credential.isascii() or not credential.isalnum() or not 43 <= len(credential) <= 128
        ):
            raise HTTPException(401, "Credencial técnica inválida")
        matched = {
            permission for permission, secret in settings.service_credentials.items()
            if secret is not None and compare_digest(secret.get_secret_value(), credential)
        }
        if not matched:
            raise HTTPException(401, "Credencial técnica inválida")
        request.state.audit_actor = "order-service"
        request.state.audit_scope = scope
        if scope not in matched:
            raise HTTPException(403, "Permiso técnico insuficiente")

    return check_service
