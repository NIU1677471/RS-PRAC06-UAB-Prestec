import sqlite3
from pathlib import Path

import click
from flask import current_app, g
from flask.cli import with_appcontext
from werkzeug.security import check_password_hash, generate_password_hash


COMPTES_DEMO = (
    ("9000001", "estudiant@example.test", "estudiant"),
    ("9000002", "docent@example.test", "docent"),
    ("9000003", "personal@example.test", "personal"),
)


def obte_connexio() -> sqlite3.Connection:
    if "connexio_bd" not in g:
        connexio = sqlite3.connect(current_app.config["BASE_DADES"])
        connexio.row_factory = sqlite3.Row
        connexio.execute("PRAGMA foreign_keys = ON")
        g.connexio_bd = connexio
    return g.connexio_bd


def tanca_connexio(_error=None) -> None:
    connexio = g.pop("connexio_bd", None)
    if connexio is not None:
        connexio.close()


def comprova_credencials(correu: str, contrasenya: str) -> sqlite3.Row | None:
    correu_net = (correu or "").strip().casefold()
    contrasenya = contrasenya or ""
    if not correu_net or not contrasenya:
        return None
    connexio = obte_connexio()
    compte = connexio.execute(
        """SELECT id, correu, resum_contrasenya, rol, actiu
           FROM compte
           WHERE correu = ?""",
        (correu_net,),
    ).fetchone()
    if compte is None or compte["actiu"] != 1:
        return None
    if not check_password_hash(compte["resum_contrasenya"], contrasenya):
        return None
    return compte


def obte_compte_actiu(compte_id: int | None) -> sqlite3.Row | None:
    if compte_id is None:
        return None
    connexio = obte_connexio()
    return connexio.execute(
        """SELECT id, rol, correu
           FROM compte
           WHERE id = ? AND actiu = 1""",
        (compte_id,),
    ).fetchone()


@click.command("inicialitza-bd", help="Crea l'esquema SQLite.")
@click.option("--demo", is_flag=True, help="Afegeix comptes i material ficticis.")
@with_appcontext
def inicialitza_bd(demo: bool) -> None:
    cami = Path(current_app.config["BASE_DADES"])
    try:
        with current_app.open_resource("esquema.sql") as fitxer:
            sql = fitxer.read().decode("utf-8")
        if demo:
            with current_app.open_resource("demostracio.sql") as fitxer:
                sql += "\n" + fitxer.read().decode("utf-8")

        cami.parent.mkdir(parents=True, exist_ok=True)
        with obte_connexio() as connexio:
            connexio.executescript("BEGIN IMMEDIATE;\n" + sql)
            if demo:
                for niu, correu, _rol in COMPTES_DEMO:
                    conflicte_correu = connexio.execute(
                        "SELECT niu FROM compte WHERE correu = ? AND niu != ?",
                        (correu, niu),
                    ).fetchone()
                    if conflicte_correu:
                        raise sqlite3.IntegrityError(
                            "UNIQUE constraint failed: compte.correu"
                        )
                connexio.executemany(
                    """INSERT INTO compte (niu, correu, resum_contrasenya, rol)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT (niu) DO NOTHING""",
                    (
                        (niu, correu, generate_password_hash("prestec-demo"), rol)
                        for niu, correu, rol in COMPTES_DEMO
                    ),
                )
    except (OSError, sqlite3.Error) as error:
        missatge = f"Error d'inicialització de SQLite: {error}"
        raise click.ClickException(missatge) from error

    click.echo("Base de dades inicialitzada.")
