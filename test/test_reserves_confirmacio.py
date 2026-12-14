import threading

import pytest
from werkzeug.security import generate_password_hash

from uabprestec import crea_app
from uabprestec.base_dades import obte_connexio


DATA_REFERENCIA = "2026-12-19"


@pytest.fixture
def aplicacio(tmp_path):
    aplicacio = crea_app(
        {"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True, "DATA_REFERENCIA": DATA_REFERENCIA}
    )
    runner = aplicacio.test_cli_runner()
    resultat = runner.invoke(args=["inicialitza-bd"])
    assert resultat.exit_code == 0
    with aplicacio.app_context():
        connexio = obte_connexio()
        connexio.executemany(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol, actiu, bloqueig_fins)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                ("9000001", "estudiant@example.test", generate_password_hash("prestec-demo"), "estudiant", 1, None),
                ("9000002", "docent@example.test", generate_password_hash("prestec-demo"), "docent", 1, None),
                ("9000003", "personal@example.test", generate_password_hash("prestec-demo"), "personal", 1, None),
                ("9000004", "bloquejat@example.test", generate_password_hash("prestec-demo"), "estudiant", 1, "2026-12-26"),
            ],
        )
        connexio.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portàtil bàsic', 'Portàtils')")
        connexio.execute(
            "INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (10, 1, 'PORT-001', 1, 0)"
        )
        connexio.commit()
    return aplicacio


def _token_csrf(resposta) -> str:
    html = resposta.get_data(as_text=True)
    marcador = 'name="_csrf" value="'
    inici = html.index(marcador) + len(marcador)
    fi = html.index('"', inici)
    return html[inici:fi]


def _inicia_sessio(client, correu, contrasenya="prestec-demo"):
    token = _token_csrf(client.get("/"))
    return client.post(
        "/",
        data={"correu": correu, "contrasenya": contrasenya, "_csrf": token},
        follow_redirects=False,
    )


def _confirma(client, model_id, inici, fi, categoria="Portàtils", token=None):
    if token is None:
        token = _token_csrf(client.get(f"/cataleg?categoria={categoria}&inici={inici}&fi={fi}"))
    return client.post(
        "/cataleg",
        data={
            "model_id": str(model_id),
            "categoria": categoria,
            "inici": inici,
            "fi": fi,
            "_csrf": token,
        },
        follow_redirects=False,
    )


def _compta_reserves(aplicacio):
    with aplicacio.app_context():
        c = obte_connexio()
        return c.execute("SELECT COUNT(*) FROM reserva WHERE estat = 'pendent'").fetchone()[0]


def _reserves(aplicacio):
    with aplicacio.app_context():
        c = obte_connexio()
        return c.execute(
            "SELECT compte_id, unitat_id, inici, fi, estat FROM reserva ORDER BY id"
        ).fetchall()


def _confirma_concurrent(aplicacio, correu_a, correu_b, dades_a, dades_b):
    resultats = {}
    errors = []
    barrera = threading.Barrier(2, timeout=5)

    def worker(nom, correu, dades):
        try:
            client = aplicacio.test_client()
            _inicia_sessio(client, correu)
            token = _token_csrf(client.get("/"))
            barrera.wait(timeout=5)
            resposta = _confirma(client, 1, dades["inici"], dades["fi"], token=token)
            resultats[nom] = resposta
        except Exception as exc:  # pragma: no cover - diagnòstic de test
            errors.append(exc)

    fils = [
        threading.Thread(target=worker, args=("a", correu_a, dades_a)),
        threading.Thread(target=worker, args=("b", correu_b, dades_b)),
    ]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join(timeout=5)
        assert not fil.is_alive()
    assert not errors, errors
    return resultats["a"], resultats["b"]


def test_gs06_intervals_identics_només_una_reserva(aplicacio):
    r1, r2 = _confirma_concurrent(
        aplicacio,
        "estudiant@example.test",
        "docent@example.test",
        {"inici": "2026-12-20", "fi": "2026-12-21"},
        {"inici": "2026-12-20", "fi": "2026-12-21"},
    )

    codis = sorted([r1.status_code, r2.status_code])
    assert codis == [200, 302]
    cos_error = (r1 if r1.status_code == 200 else r2).get_data(as_text=True)
    assert "No hi ha unitats disponibles" in cos_error
    assert _compta_reserves(aplicacio) == 1


def test_gs06_intervals_solapats_només_una_reserva(aplicacio):
    r1, r2 = _confirma_concurrent(
        aplicacio,
        "estudiant@example.test",
        "docent@example.test",
        {"inici": "2026-12-20", "fi": "2026-12-21"},
        {"inici": "2026-12-21", "fi": "2026-12-22"},
    )

    codis = sorted([r1.status_code, r2.status_code])
    assert codis == [200, 302]
    cos_error = (r1 if r1.status_code == 200 else r2).get_data(as_text=True)
    assert "No hi ha unitats disponibles" in cos_error
    assert _compta_reserves(aplicacio) == 1


def test_gs06_intervals_no_solapats_confirma_les_dues(aplicacio):
    r1, r2 = _confirma_concurrent(
        aplicacio,
        "estudiant@example.test",
        "docent@example.test",
        {"inici": "2026-12-20", "fi": "2026-12-21"},
        {"inici": "2026-12-22", "fi": "2026-12-23"},
    )

    assert r1.status_code == 302
    assert r2.status_code == 302
    reserves = _reserves(aplicacio)
    assert len(reserves) == 2
    assert {r["inici"] for r in reserves} == {"2026-12-20", "2026-12-22"}
    assert {r["unitat_id"] for r in reserves} == {10}


def test_gs06_dates_invalides_no_crea_reserva_i_mostra_motiu(aplicacio):
    r1, r2 = _confirma_concurrent(
        aplicacio,
        "estudiant@example.test",
        "docent@example.test",
        {"inici": "2026-12-20", "fi": "2026-12-21"},
        {"inici": "2026-12-23", "fi": "2026-12-22"},
    )

    codis = sorted([r1.status_code, r2.status_code])
    assert codis == [200, 302]
    cos_error = (r1 if r1.status_code == 200 else r2).get_data(as_text=True)
    assert "La data de fi no pot ser anterior a la data d&#39;inici." in cos_error or "La data de fi no pot ser anterior a la data d'inici." in cos_error
    reserves = _reserves(aplicacio)
    assert len(reserves) == 1
    assert reserves[0]["inici"] == "2026-12-20"
    assert reserves[0]["fi"] == "2026-12-21"


def test_gs06b_bloquejat_el_dia_sollicitud_rebutja_interval_actual(tmp_path):
    aplicacio = crea_app(
        {"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True, "DATA_REFERENCIA": "2026-12-25"}
    )
    runner = aplicacio.test_cli_runner()
    assert runner.invoke(args=["inicialitza-bd"]).exit_code == 0
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol, actiu, bloqueig_fins)
               VALUES ('9000004', 'bloquejat@example.test', ?, 'estudiant', 1, '2026-12-26')""",
            (generate_password_hash("prestec-demo"),),
        )
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portàtil bàsic', 'Portàtils')")
        c.execute("INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (10, 1, 'PORT-001', 1, 0)")
        c.commit()
    client = aplicacio.test_client()
    _inicia_sessio(client, "bloquejat@example.test")

    resposta = _confirma(client, 1, "2026-12-25", "2026-12-25")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "bloquejat" in cos.lower()
    assert "2026-12-26" in cos
    assert _compta_reserves(aplicacio) == 0


def test_gs06b_bloquejat_el_dia_sollicitud_rebutja_interval_posterior(tmp_path):
    aplicacio = crea_app(
        {"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True, "DATA_REFERENCIA": "2026-12-25"}
    )
    runner = aplicacio.test_cli_runner()
    assert runner.invoke(args=["inicialitza-bd"]).exit_code == 0
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol, actiu, bloqueig_fins)
               VALUES ('9000004', 'bloquejat@example.test', ?, 'estudiant', 1, '2026-12-26')""",
            (generate_password_hash("prestec-demo"),),
        )
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portàtil bàsic', 'Portàtils')")
        c.execute("INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (10, 1, 'PORT-001', 1, 0)")
        c.commit()
    client = aplicacio.test_client()
    _inicia_sessio(client, "bloquejat@example.test")

    resposta = _confirma(client, 1, "2026-12-27", "2026-12-28")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "bloquejat" in cos.lower()
    assert "2026-12-26" in cos
    assert _compta_reserves(aplicacio) == 0


def test_gs06b_dia_igual_al_bloqueig_fins_permet_reservar(tmp_path):
    aplicacio = crea_app(
        {"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True, "DATA_REFERENCIA": "2026-12-26"}
    )
    runner = aplicacio.test_cli_runner()
    assert runner.invoke(args=["inicialitza-bd"]).exit_code == 0
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol, actiu, bloqueig_fins)
               VALUES ('9000004', 'bloquejat@example.test', ?, 'estudiant', 1, '2026-12-26')""",
            (generate_password_hash("prestec-demo"),),
        )
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portàtil bàsic', 'Portàtils')")
        c.execute("INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (10, 1, 'PORT-001', 1, 0)")
        c.commit()
    client = aplicacio.test_client()
    _inicia_sessio(client, "bloquejat@example.test")

    resposta = _confirma(client, 1, "2026-12-27", "2026-12-28")

    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/les-meves-reserves")
    reserves = _reserves(aplicacio)
    assert len(reserves) == 1
    assert reserves[0]["inici"] == "2026-12-27"
    assert reserves[0]["fi"] == "2026-12-28"


def test_post_directe_personal_denegat_i_no_crea_reserva(aplicacio):
    client = aplicacio.test_client()
    _inicia_sessio(client, "personal@example.test")
    token = _token_csrf(client.get("/"))

    resposta = client.post(
        "/cataleg",
        data={
            "model_id": "1",
            "categoria": "Portàtils",
            "inici": "2026-12-20",
            "fi": "2026-12-20",
            "_csrf": token,
        },
        follow_redirects=False,
    )

    assert resposta.status_code == 403
    assert _compta_reserves(aplicacio) == 0


def test_confirmacio_sense_csrf_no_crea_reserva(aplicacio):
    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")

    resposta = client.post(
        "/cataleg",
        data={
            "model_id": "1",
            "categoria": "Portàtils",
            "inici": "2026-12-20",
            "fi": "2026-12-20",
            "_csrf": "invalid",
        },
        follow_redirects=False,
    )

    assert resposta.status_code == 200
    assert "no és vàlida" in resposta.get_data(as_text=True).lower() or "no es vàlida" in resposta.get_data(as_text=True).lower()
    assert _compta_reserves(aplicacio) == 0


def test_model_id_fora_de_rang_no_crea_reserva_i_mostra_error(aplicacio):
    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")

    resposta = _confirma(client, "9223372036854775808", "2026-12-20", "2026-12-20")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "La sol·licitud de reserva no és vàlida." in cos
    assert _compta_reserves(aplicacio) == 0
