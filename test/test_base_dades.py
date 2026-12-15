import sqlite3

import pytest
from werkzeug.security import check_password_hash

from uabprestec import crea_app
from uabprestec.base_dades import obte_connexio


@pytest.fixture
def aplicacio(tmp_path):
    return crea_app({"BASE_DADES": tmp_path / "proves.sqlite3"})


def test_inicialitza_esquema_sense_dades_de_demostracio(aplicacio):
    resultat = aplicacio.test_cli_runner().invoke(args=["inicialitza-bd"])

    assert resultat.exit_code == 0, resultat.output
    with aplicacio.app_context():
        connexio = obte_connexio()
        taules = connexio.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        assert {taula["name"] for taula in taules} == {
            "compte", "model_material", "unitat", "reserva", "prestec",
        }
        assert connexio.execute("SELECT 1 FROM compte").fetchone() is None
        assert connexio.execute("SELECT 1 FROM unitat").fetchone() is None
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connexio.execute(
                "INSERT INTO unitat (model_id, codi_inventari) VALUES (99, ?)",
                ("FICT-03",),
            )


def test_gs_02_carrega_dades_sense_duplicar_ni_sobreescriure(aplicacio):
    executor = aplicacio.test_cli_runner()
    arguments = ["inicialitza-bd", "--demo"]
    primer = executor.invoke(args=arguments)
    assert primer.exit_code == 0, primer.output

    with aplicacio.app_context():
        connexio = obte_connexio()
        consulta = "SELECT resum_contrasenya FROM compte WHERE niu = ?"
        compte = connexio.execute(consulta, ("9000001",)).fetchone()
        resum = compte["resum_contrasenya"]
        assert check_password_hash(resum, "prestec-demo")
        connexio.execute("UPDATE unitat SET publicada = 0 WHERE id = 1")
        connexio.commit()

    segon = executor.invoke(args=arguments)
    assert segon.exit_code == 0, segon.output

    with aplicacio.app_context():
        connexio = obte_connexio()
        comptes = connexio.execute("SELECT rol FROM compte").fetchall()
        models = connexio.execute("SELECT nom FROM model_material").fetchall()
        unitats = connexio.execute("SELECT publicada FROM unitat").fetchall()
        assert sorted(compte["rol"] for compte in comptes) == [
            "docent", "estudiant", "personal",
        ]
        assert len(models) == 5
        assert len(unitats) == 6
        assert sum(unitat["publicada"] for unitat in unitats) == 5
        assert connexio.execute(consulta, ("9000001",)).fetchone()[0] == resum


def test_si_falla_la_carrega_es_reverteix_la_demostracio(aplicacio):
    executor = aplicacio.test_cli_runner()
    inicial = executor.invoke(args=["inicialitza-bd"])
    assert inicial.exit_code == 0, inicial.output

    with aplicacio.app_context():
        connexio = obte_connexio()
        connexio.execute(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol)
               VALUES (?, ?, ?, ?)""",
            ("9000099", "DOCENT@example.test", "resum", "docent"),
        )
        connexio.commit()

    resultat = executor.invoke(args=["inicialitza-bd", "--demo"])

    assert resultat.exit_code != 0
    assert "UNIQUE constraint failed" in resultat.output
    with aplicacio.app_context():
        connexio = obte_connexio()
        comptes = connexio.execute("SELECT niu FROM compte").fetchall()
        assert [compte["niu"] for compte in comptes] == ["9000099"]
        assert connexio.execute("SELECT 1 FROM unitat").fetchone() is None


def test_dues_inicialitzacions_sense_demostracio_no_duplica(aplicacio):
    executor = aplicacio.test_cli_runner()
    for _ in range(2):
        resultat = executor.invoke(args=["inicialitza-bd"])
        assert resultat.exit_code == 0, resultat.output

    with aplicacio.app_context():
        connexio = obte_connexio()
        assert connexio.execute("SELECT 1 FROM compte").fetchone() is None
        assert connexio.execute("SELECT 1 FROM model_material").fetchone() is None
        assert connexio.execute("SELECT 1 FROM unitat").fetchone() is None


def test_demo_preserva_material_propi_preexistent(aplicacio):
    executor = aplicacio.test_cli_runner()
    inicial = executor.invoke(args=["inicialitza-bd"])
    assert inicial.exit_code == 0, inicial.output

    with aplicacio.app_context():
        connexio = obte_connexio()
        connexio.execute(
            "INSERT INTO model_material (nom, categoria) VALUES (?, ?)",
            ("Teclat propi", "Perifèrics"),
        )
        model_id = connexio.execute(
            "SELECT id FROM model_material WHERE nom = 'Teclat propi'"
        ).fetchone()["id"]
        connexio.execute(
            "INSERT INTO unitat (model_id, codi_inventari, publicada, en_reparacio) VALUES (?, ?, 1, 0)",
            (model_id, "PROPI-001"),
        )
        connexio.commit()

    resultat = executor.invoke(args=["inicialitza-bd", "--demo"])
    assert resultat.exit_code == 0, resultat.output

    with aplicacio.app_context():
        connexio = obte_connexio()
        propi = connexio.execute(
            "SELECT codi_inventari FROM unitat WHERE codi_inventari = 'PROPI-001'"
        ).fetchone()
        assert propi is not None
        assert connexio.execute("SELECT COUNT(*) FROM model_material").fetchone()[0] == 6
        assert connexio.execute("SELECT COUNT(*) FROM unitat").fetchone()[0] == 7


def test_conflicte_correu_demo_amb_niu_diferent_reverteix(aplicacio):
    executor = aplicacio.test_cli_runner()
    inicial = executor.invoke(args=["inicialitza-bd"])
    assert inicial.exit_code == 0, inicial.output

    with aplicacio.app_context():
        connexio = obte_connexio()
        connexio.execute(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol)
               VALUES (?, ?, ?, ?)""",
            ("9000002", "propi@example.test", "resum-propi", "docent"),
        )
        connexio.execute(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol)
               VALUES (?, ?, ?, ?)""",
            ("9000099", "DOCENT@example.test", "resum-altre", "docent"),
        )
        connexio.commit()

    resultat = executor.invoke(args=["inicialitza-bd", "--demo"])

    assert resultat.exit_code != 0
    assert "UNIQUE constraint failed: compte.correu" in resultat.output
    with aplicacio.app_context():
        connexio = obte_connexio()
        comptes = connexio.execute(
            "SELECT niu, correu, resum_contrasenya FROM compte ORDER BY niu"
        ).fetchall()
        assert [(c["niu"], c["correu"], c["resum_contrasenya"]) for c in comptes] == [
            ("9000002", "propi@example.test", "resum-propi"),
            ("9000099", "DOCENT@example.test", "resum-altre"),
        ]
        assert connexio.execute("SELECT 1 FROM unitat").fetchone() is None
        assert connexio.execute("SELECT 1 FROM model_material").fetchone() is None


def test_demo_conserva_compte_existent_si_correu_demo_lliure(aplicacio):
    executor = aplicacio.test_cli_runner()
    inicial = executor.invoke(args=["inicialitza-bd"])
    assert inicial.exit_code == 0, inicial.output

    with aplicacio.app_context():
        connexio = obte_connexio()
        connexio.execute(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol, actiu)
               VALUES (?, ?, ?, ?, 0)""",
            ("9000002", "propi@example.test", "resum-propi", "docent"),
        )
        connexio.commit()

    resultat = executor.invoke(args=["inicialitza-bd", "--demo"])
    assert resultat.exit_code == 0, resultat.output

    with aplicacio.app_context():
        connexio = obte_connexio()
        compte = connexio.execute(
            "SELECT correu, resum_contrasenya, actiu FROM compte WHERE niu = ?",
            ("9000002",),
        ).fetchone()
        assert compte["correu"] == "propi@example.test"
        assert compte["resum_contrasenya"] == "resum-propi"
        assert compte["actiu"] == 0
        comptes = connexio.execute("SELECT niu FROM compte ORDER BY niu").fetchall()
        assert [c["niu"] for c in comptes] == ["9000001", "9000002", "9000003"]
        assert connexio.execute("SELECT COUNT(*) FROM model_material").fetchone()[0] == 5
        assert connexio.execute("SELECT COUNT(*) FROM unitat").fetchone()[0] == 6
