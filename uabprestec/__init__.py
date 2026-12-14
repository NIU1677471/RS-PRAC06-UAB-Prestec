from pathlib import Path

from flask import Flask, render_template

from .base_dades import inicialitza_bd, tanca_connexio


def crea_app(configuracio: dict[str, object] | None = None) -> Flask:
    aplicacio = Flask(__name__)
    aplicacio.config["BASE_DADES"] = (
        Path(aplicacio.instance_path) / "uabprestec.sqlite3"
    )
    if configuracio is not None:
        aplicacio.config.update(configuracio)
    aplicacio.teardown_appcontext(tanca_connexio)
    aplicacio.cli.add_command(inicialitza_bd)

    @aplicacio.get("/")
    def portada() -> str:
        return render_template("portada.html")

    return aplicacio
