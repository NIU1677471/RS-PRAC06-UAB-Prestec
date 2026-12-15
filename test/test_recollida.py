import html

import pytest
from werkzeug.security import generate_password_hash

from uabprestec import crea_app
from uabprestec.base_dades import obte_connexio


@pytest.fixture
def aplicacio(tmp_path):
    app = crea_app({"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True})
    runner = app.test_cli_runner()
    assert runner.invoke(args=["inicialitza-bd"]).exit_code == 0
    with app.app_context():
        c = obte_connexio()
        c.executemany(
            """INSERT INTO compte (id, niu, correu, resum_contrasenya, rol, actiu)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (1, "9000001", "estudiant@example.test", generate_password_hash("prestec-demo"), "estudiant", 1),
                (2, "9000002", "docent@example.test", generate_password_hash("prestec-demo"), "docent", 1),
                (3, "9000003", "personal@example.test", generate_password_hash("prestec-demo"), "personal", 1),
                (10, "9100001", "usuari@example.test", generate_password_hash("prestec-demo"), "estudiant", 1),
            ],
        )
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portatil', 'Portatils')")
        c.commit()
    return app


@pytest.fixture
def client(aplicacio):
    return aplicacio.test_client()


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


def _crea_reserva(aplicacio, reserva_id, unitat_id, inici, fi, estat="pendent", en_reparacio=0, codi=None, publicada=1):
    codi = codi or f"U{unitat_id}"
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute(
            """INSERT OR IGNORE INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio)
               VALUES (?, 1, ?, ?, ?)""",
            (unitat_id, codi, publicada, en_reparacio),
        )
        c.execute("UPDATE unitat SET publicada=?, en_reparacio=? WHERE id=?", (publicada, en_reparacio, unitat_id))
        c.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (?, 10, ?, ?, ?, ?)""",
            (reserva_id, unitat_id, inici, fi, estat),
        )
        c.commit()


def _crea_prestec_obert(aplicacio, prestec_id, reserva_id, recollida, termini):
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute(
            """INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
               VALUES (?, ?, ?, ?, NULL)""",
            (prestec_id, reserva_id, recollida, termini),
        )
        c.commit()


def _post_recollida(client, reserva_id, token=None):
    if token is None:
        token = _token_csrf(client.get("/reserves-i-prestecs"))
    return client.post(
        "/reserves-i-prestecs",
        data={"reserva_id": str(reserva_id), "_csrf": token},
        follow_redirects=False,
    )


def _estat_reserva_i_prestecs(aplicacio, reserva_id):
    with aplicacio.app_context():
        c = obte_connexio()
        reserva = c.execute("SELECT estat, inici, fi FROM reserva WHERE id=?", (reserva_id,)).fetchone()
        prestecs = c.execute(
            "SELECT reserva_id, recollida, termini, devolucio FROM prestec WHERE reserva_id=? ORDER BY id",
            (reserva_id,),
        ).fetchall()
        return dict(reserva), [dict(p) for p in prestecs]


def _configura_data(aplicacio, data_ref):
    aplicacio.config["DATA_REFERENCIA"] = data_ref


def test_gs11_abans_interval_rebutja_i_no_crea_prestec(aplicacio, client):
    _configura_data(aplicacio, "2026-12-16")
    _crea_reserva(aplicacio, 1, 1, "2026-12-17", "2026-12-18", estat="pendent")
    _inicia_sessio(client, "personal@example.test")

    resp = _post_recollida(client, 1)
    assert resp.status_code == 302

    pagina = client.get("/reserves-i-prestecs")
    cos = html.unescape(pagina.get_data(as_text=True))
    assert "La recollida només es pot registrar dins de l'interval de la reserva." in cos
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 1)
    assert reserva["estat"] == "pendent"
    assert prestecs == []


def test_gs11_primer_dia_obre_prestec_i_marca_recollida(aplicacio, client):
    _configura_data(aplicacio, "2026-12-17")
    _crea_reserva(aplicacio, 2, 2, "2026-12-17", "2026-12-18", estat="pendent")
    _inicia_sessio(client, "personal@example.test")

    resp = _post_recollida(client, 2)
    assert resp.status_code == 302

    pagina = client.get("/reserves-i-prestecs")
    cos = pagina.get_data(as_text=True)
    assert "Recollida registrada correctament." in cos
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 2)
    assert reserva["estat"] == "recollida"
    assert prestecs == [{"reserva_id": 2, "recollida": "2026-12-17", "termini": "2026-12-18", "devolucio": None}]


def test_gs11_ultim_dia_obre_prestec_i_marca_recollida(aplicacio, client):
    _configura_data(aplicacio, "2026-12-18")
    _crea_reserva(aplicacio, 3, 3, "2026-12-17", "2026-12-18", estat="pendent")
    _inicia_sessio(client, "personal@example.test")

    resp = _post_recollida(client, 3)
    assert resp.status_code == 302

    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 3)
    assert reserva["estat"] == "recollida"
    assert prestecs == [{"reserva_id": 3, "recollida": "2026-12-18", "termini": "2026-12-18", "devolucio": None}]


def test_gs11_despres_interval_rebutja_i_no_crea_prestec(aplicacio, client):
    _configura_data(aplicacio, "2026-12-19")
    _crea_reserva(aplicacio, 4, 4, "2026-12-17", "2026-12-18", estat="pendent")
    _inicia_sessio(client, "personal@example.test")

    resp = _post_recollida(client, 4)
    assert resp.status_code == 302

    pagina = client.get("/reserves-i-prestecs")
    cos = html.unescape(pagina.get_data(as_text=True))
    assert "La recollida només es pot registrar dins de l'interval de la reserva." in cos
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 4)
    assert reserva["estat"] == "pendent"
    assert prestecs == []


def test_gs11_ja_recollida_rebutja_i_no_duplica_prestec(aplicacio, client):
    _configura_data(aplicacio, "2026-12-18")
    _crea_reserva(aplicacio, 5, 5, "2026-12-17", "2026-12-18", estat="recollida")
    _crea_prestec_obert(aplicacio, 500, 5, "2026-12-17", "2026-12-18")
    _inicia_sessio(client, "personal@example.test")

    client.get("/reserves-i-prestecs")
    with client.session_transaction() as sessio:
        token = sessio["_csrf"]

    resp = client.post(
        "/reserves-i-prestecs",
        data={"reserva_id": "5", "_csrf": token},
        follow_redirects=False,
    )
    assert resp.status_code == 302

    pagina = client.get("/reserves-i-prestecs")
    cos = pagina.get_data(as_text=True)
    assert "La reserva ja no està pendent." in cos
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 5)
    assert reserva["estat"] == "recollida"
    assert len(prestecs) == 1


def test_gs11_unitat_en_prestec_daltra_reserva_indica_incidencia(aplicacio, client):
    _configura_data(aplicacio, "2026-12-17")
    # reserva anterior recollida i préstec obert sobre la mateixa unitat
    _crea_reserva(aplicacio, 60, 6, "2026-12-10", "2026-12-15", estat="recollida", codi="U6")
    _crea_prestec_obert(aplicacio, 600, 60, "2026-12-10", "2026-12-15")
    # reserva pendent actual sobre la mateixa unitat
    _crea_reserva(aplicacio, 6, 6, "2026-12-17", "2026-12-18", estat="pendent", codi="U6")
    _inicia_sessio(client, "personal@example.test")

    resp = _post_recollida(client, 6)
    assert resp.status_code == 302

    pagina = client.get("/reserves-i-prestecs")
    cos = pagina.get_data(as_text=True)
    assert "Cal resoldre la incidència abans de registrar la recollida." in cos
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 6)
    assert reserva["estat"] == "pendent"
    assert prestecs == []


def test_gs11_unitat_en_reparacio_indica_incidencia(aplicacio, client):
    _configura_data(aplicacio, "2026-12-17")
    _crea_reserva(aplicacio, 7, 7, "2026-12-17", "2026-12-18", estat="pendent", en_reparacio=1)
    _inicia_sessio(client, "personal@example.test")

    resp = _post_recollida(client, 7)
    assert resp.status_code == 302

    pagina = client.get("/reserves-i-prestecs")
    cos = pagina.get_data(as_text=True)
    assert "Cal resoldre la incidència abans de registrar la recollida." in cos
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 7)
    assert reserva["estat"] == "pendent"
    assert prestecs == []


def test_gs11_csrf_invalid_rebutja_i_no_canvia_estat(aplicacio, client):
    _configura_data(aplicacio, "2026-12-17")
    _crea_reserva(aplicacio, 8, 8, "2026-12-17", "2026-12-18", estat="pendent")
    _inicia_sessio(client, "personal@example.test")

    resp = _post_recollida(client, 8, token="invalid")
    assert resp.status_code == 302
    pagina = client.get("/reserves-i-prestecs")
    cos = pagina.get_data(as_text=True)
    assert "La petició no és vàlida." in cos
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 8)
    assert reserva["estat"] == "pendent"
    assert prestecs == []


def test_permisos_recollida_estudiant_denegat_i_no_modifica(aplicacio, client):
    _configura_data(aplicacio, "2026-12-17")
    _crea_reserva(aplicacio, 9, 9, "2026-12-17", "2026-12-18", estat="pendent")
    _inicia_sessio(client, "estudiant@example.test")
    token = _token_csrf(client.get("/"))

    resp = client.post("/reserves-i-prestecs", data={"reserva_id": "9", "_csrf": token})
    assert resp.status_code == 403
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 9)
    assert reserva["estat"] == "pendent"
    assert prestecs == []


def test_permisos_recollida_docent_denegat_i_no_modifica(aplicacio, client):
    _configura_data(aplicacio, "2026-12-17")
    _crea_reserva(aplicacio, 10, 10, "2026-12-17", "2026-12-18", estat="pendent")
    _inicia_sessio(client, "docent@example.test")
    token = _token_csrf(client.get("/"))

    resp = client.post("/reserves-i-prestecs", data={"reserva_id": "10", "_csrf": token})
    assert resp.status_code == 403
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 10)
    assert reserva["estat"] == "pendent"
    assert prestecs == []


def test_permisos_recollida_sense_sessio_redirigeix(aplicacio, client):
    _configura_data(aplicacio, "2026-12-17")
    _crea_reserva(aplicacio, 11, 11, "2026-12-17", "2026-12-18", estat="pendent")

    resp = client.post("/reserves-i-prestecs", data={"reserva_id": "11", "_csrf": "x"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    reserva, prestecs = _estat_reserva_i_prestecs(aplicacio, 11)
    assert reserva["estat"] == "pendent"
    assert prestecs == []
