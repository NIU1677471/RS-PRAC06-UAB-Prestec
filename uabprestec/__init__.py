import os
from functools import wraps
from pathlib import Path

from flask import Flask, abort, g, redirect, render_template, request, session, url_for

from .base_dades import (
    comprova_credencials,
    inicialitza_bd,
    obte_compte_actiu,
    tanca_connexio,
)
from .seguretat import obte_o_crea_token_csrf, valida_token_csrf


MISSATGE_ERROR_ACCES = "No s'ha pogut iniciar la sessió"


def _configura_clau_secreta(aplicacio: Flask) -> None:
    clau = aplicacio.config.get("SECRET_KEY") or os.environ.get("UABPRESTEC_SECRET_KEY")
    if not clau:
        clau = os.urandom(32).hex()
    aplicacio.config["SECRET_KEY"] = clau


def _esborra_sessio() -> None:
    session.clear()
    g.compte = None


def requereix_rol(*rols_permesos: str):
    def decorador(funcio):
        @wraps(funcio)
        def vista_protegida(*args, **kwargs):
            compte = g.get("compte")
            if compte is None:
                return redirect(url_for("portada"))
            if compte["rol"] not in rols_permesos:
                abort(403)
            return funcio(*args, **kwargs)

        return vista_protegida

    return decorador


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

    @aplicacio.before_request
    def carrega_compte() -> None:
        g.compte = None
        compte_id = session.get("compte_id")
        if compte_id is None:
            return
        compte = obte_compte_actiu(compte_id)
        if compte is None:
            _esborra_sessio()
            return
        g.compte = compte

    @aplicacio.context_processor
    def injecta_navegacio():
        return {"compte": g.get("compte")}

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
                    sessio_oberta=g.get("compte") is not None,
                )
            _esborra_sessio()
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
            sessio_oberta=g.get("compte") is not None,
        )

    @aplicacio.get("/cataleg")
    @requereix_rol("estudiant", "docent")
    def cataleg() -> str:
        return render_template("cataleg.html", titol="Catàleg")

    @aplicacio.get("/les-meves-reserves")
    @requereix_rol("estudiant", "docent")
    def les_meves_reserves() -> str:
        return render_template("les_meves_reserves.html", titol="Les meves reserves")

    @aplicacio.get("/inventari")
    @requereix_rol("personal")
    def inventari() -> str:
        return render_template("inventari.html", titol="Inventari")

    @aplicacio.get("/reserves-i-prestecs")
    @requereix_rol("personal")
    def reserves_i_prestecs() -> str:
        return render_template(
            "reserves_i_prestecs.html", titol="Reserves i préstecs"
        )

    @aplicacio.post("/sortir")
    def sortir():
        if not valida_token_csrf():
            return "Petició no vàlida", 400
        session.clear()
        return redirect(url_for("portada"))

    return aplicacio
