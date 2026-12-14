import hmac
import secrets

from flask import current_app, request, session


CLAU_CSRF = "_csrf"


def obte_o_crea_token_csrf() -> str:
    token = session.get(CLAU_CSRF)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CLAU_CSRF] = token
    return token


def valida_token_csrf() -> bool:
    token_sessio = session.get(CLAU_CSRF)
    token_formulari = request.form.get("_csrf", "")
    if not token_sessio or not token_formulari:
        return False
    if not token_sessio.isascii() or not token_formulari.isascii():
        return False
    return hmac.compare_digest(token_sessio, token_formulari)
