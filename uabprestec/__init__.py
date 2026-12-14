import os
from pathlib import Path

from flask import Flask, redirect, render_template, request, session, url_for

from .base_dades import comprova_credencials, inicialitza_bd, tanca_connexio
from .seguretat import obte_o_crea_token_csrf, valida_token_csrf


MISSATGE_ERROR_ACCES = "No s'ha pogut iniciar la sessió"


def _configura_clau_secreta(aplicacio: Flask) -> None:
    clau = aplicacio.config.get("SECRET_KEY") or os.environ.get("UABPRESTEC_SECRET_KEY")
    if not clau:
        clau = os.urandom(32).hex()
    aplicacio.config["SECRET_KEY"] = clau


def crea_app(configuracio: dict[str, object] | None = None) -> Flask:
    aplicacio = Flask(__name__)
    aplicacio.config["BASE_DADES"] = (
        Path(aplicacio.instance_path) / "uabprestec.sqlite3"
    )
    aplicacio.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    if configuracio is not None:
        aplicacio.config.update(configuracio)
    _configura_clau_secreta(aplicacio)
    aplicacio.teardown_appcontext(tanca_connexio)
    aplicacio.cli.add_command(inicialitza_bd)

    @aplicacio.route("/", methods=["GET", "POST"])
    def portada() -> str:
        error = None
        correu = ""
        if request.method == "POST":
            correu = request.form.get("correu", "").strip()
            contrasenya = request.form.get("contrasenya", "")
            token_valid = valida_token_csrf()
            if not token_valid:
                error = MISSATGE_ERROR_ACCES
                obte_o_crea_token_csrf()
                return render_template(
                    "portada.html",
                    error=error,
                    correu=correu,
                    token_csrf=session.get("_csrf"),
                    sessio_oberta=session.get("compte_id") is not None,
                )
            session.clear()
            compte = comprova_credencials(correu, contrasenya)
            if compte is None:
                error = MISSATGE_ERROR_ACCES
                obte_o_crea_token_csrf()
            else:
                session["compte_id"] = compte["id"]
                obte_o_crea_token_csrf()
                return redirect(url_for("portada"))
        else:
            obte_o_crea_token_csrf()
        return render_template(
            "portada.html",
            error=error,
            correu=correu,
            token_csrf=session.get("_csrf"),
            sessio_oberta=session.get("compte_id") is not None,
        )

    @aplicacio.post("/sortir")
    def sortir():
        if not valida_token_csrf():
            return "Petició no vàlida", 400
        session.clear()
        return redirect(url_for("portada"))

    return aplicacio
