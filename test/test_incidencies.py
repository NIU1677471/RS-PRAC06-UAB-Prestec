from html import unescape

import pytest
from werkzeug.security import generate_password_hash

from uabprestec import crea_app
from uabprestec.base_dades import obte_connexio


DATA_REFERENCIA = "2026-12-20"


@pytest.fixture
def aplicacio(tmp_path):
    app = crea_app(
        {
            "BASE_DADES": tmp_path / "proves.sqlite3",
            "TESTING": True,
            "DATA_REFERENCIA": DATA_REFERENCIA,
        }
    )
    runner = app.test_cli_runner()
    assert runner.invoke(args=["inicialitza-bd"]).exit_code == 0
    with app.app_context():
        c = obte_connexio()
        c.executemany(
            """INSERT INTO compte (id, niu, correu, resum_contrasenya, rol, actiu)
               VALUES (?, ?, ?, ?, ?, 1)""",
            [
                (1, "9000001", "estudiant@example.test", generate_password_hash("prestec-demo"), "estudiant"),
                (2, "9000002", "docent@example.test", generate_password_hash("prestec-demo"), "docent"),
                (3, "9000003", "personal@example.test", generate_password_hash("prestec-demo"), "personal"),
            ],
        )
        c.executemany(
            "INSERT INTO model_material (id, nom, categoria) VALUES (?, ?, ?)",
            [(1, "Portatil", "Portatils"), (2, "Camera", "Cameres")],
        )
        c.executemany(
            """INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (10, 1, "U-ORIGINAL", 1, 1),
                (11, 1, "U-LLIURE", 1, 0),
                (12, 1, "U-RESERVADA", 1, 0),
                (13, 2, "U-ALTRA", 1, 0),
                (14, 1, "U-SENSE-PUBLICAR", 0, 0),
            ],
        )
        c.executemany(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat, motiu_cancel_lacio)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                (100, 1, 10, "2026-12-20", "2026-12-21", "pendent", None),
                (101, 2, 12, "2026-12-21", "2026-12-21", "pendent", None),
            ],
        )
        c.commit()
    return app


@pytest.fixture
def client(aplicacio):
    return aplicacio.test_client()


def _token_csrf(resposta):
    html = resposta.get_data(as_text=True)
    marcador = 'name="_csrf" value="'
    inici = html.index(marcador) + len(marcador)
    return html[inici : html.index('"', inici)]


def _inicia_sessio(client, correu):
    token = _token_csrf(client.get("/"))
    return client.post(
        "/",
        data={"correu": correu, "contrasenya": "prestec-demo", "_csrf": token},
        follow_redirects=False,
    )


def _post_accio(client, accio, token=None, reserva_id=100, **extra):
    if token is None:
        token = _token_csrf(client.get("/reserves-i-prestecs?vista=incidencies"))
    dades = {
        "accio": accio,
        "reserva_id": str(reserva_id),
        "vista": "incidencies",
        "_csrf": token,
    }
    dades.update({clau: str(valor) for clau, valor in extra.items()})
    return client.post("/reserves-i-prestecs", data=dades, follow_redirects=False)


def _reserva(aplicacio, reserva_id=100):
    with aplicacio.app_context():
        fila = obte_connexio().execute(
            "SELECT * FROM reserva WHERE id = ?", (reserva_id,)
        ).fetchone()
        return dict(fila) if fila is not None else None


def _prestecs(aplicacio, reserva_id=100):
    with aplicacio.app_context():
        return [
            dict(fila)
            for fila in obte_connexio().execute(
                "SELECT * FROM prestec WHERE reserva_id = ?", (reserva_id,)
            )
        ]


def _original_en_prestec(aplicacio):
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute("UPDATE unitat SET en_reparacio = 0 WHERE id = 10")
        c.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (102, 2, 10, '2026-12-01', '2026-12-10', 'recollida')"""
        )
        c.execute(
            """INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
               VALUES (200, 102, '2026-12-01', '2026-12-18', NULL)"""
        )
        c.commit()


def _sense_equivalent(aplicacio):
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (103, 2, 11, '2026-12-21', '2026-12-21', 'pendent')"""
        )
        c.commit()


@pytest.mark.parametrize("estat_original", ["reparacio", "prestec"])
def test_gs15_reassigna_unitat_equivalent_i_consulta_recollida(aplicacio, client, estat_original):
    if estat_original == "prestec":
        _original_en_prestec(aplicacio)
    _inicia_sessio(client, "personal@example.test")

    pagina = client.get("/reserves-i-prestecs?vista=incidencies")
    cos = pagina.get_data(as_text=True)
    assert pagina.status_code == 200
    assert "Reassigna a U-LLIURE" in cos
    assert 'name="accio" value="cancellar_incidencia"' not in cos

    resposta = _post_accio(
        client, "reassignar", token=_token_csrf(pagina), unitat_id=11
    )
    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/reserves-i-prestecs?vista=incidencies")

    reserva = _reserva(aplicacio)
    assert reserva["unitat_id"] == 11
    assert reserva["estat"] == "pendent"
    assert reserva["compte_id"] == 1
    assert reserva["inici"] == "2026-12-20"
    assert reserva["fi"] == "2026-12-21"
    assert reserva["motiu_cancel_lacio"] is None
    assert _prestecs(aplicacio) == []

    pagina_despres = client.get("/reserves-i-prestecs?vista=incidencies")
    assert "Reserva reassignada correctament." in pagina_despres.get_data(as_text=True)

    token_recollida = _token_csrf(client.get("/reserves-i-prestecs?vista=pendents"))
    recollida = client.post(
        "/reserves-i-prestecs",
        data={
            "reserva_id": "100",
            "vista": "pendents",
            "_csrf": token_recollida,
        },
        follow_redirects=False,
    )
    assert recollida.status_code == 302
    assert _reserva(aplicacio)["estat"] == "recollida"
    prestecs = _prestecs(aplicacio)
    assert len(prestecs) == 1
    assert prestecs[0]["termini"] == "2026-12-21"


@pytest.mark.parametrize(
    "estat_original,motiu",
    [
        ("prestec", "Material encara en préstec"),
        ("reparacio", "Material en reparació"),
    ],
)
def test_gs15_i_gs07_cancelacio_motivada_sense_equivalent(
    aplicacio, client, estat_original, motiu
):
    if estat_original == "prestec":
        _original_en_prestec(aplicacio)
    _sense_equivalent(aplicacio)
    _inicia_sessio(client, "personal@example.test")

    pagina = client.get("/reserves-i-prestecs?vista=incidencies")
    cos = pagina.get_data(as_text=True)
    assert "Cap unitat equivalent disponible." in cos
    assert 'name="motiu" type="text" required' in cos

    resposta = _post_accio(
        client,
        "cancellar_incidencia",
        token=_token_csrf(pagina),
        motiu=motiu,
    )
    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/reserves-i-prestecs?vista=incidencies")

    reserva = _reserva(aplicacio)
    assert reserva["estat"] == "cancellada"
    assert reserva["motiu_cancel_lacio"] == motiu
    assert reserva["unitat_id"] == 10
    assert _prestecs(aplicacio) == []

    client_usuari = aplicacio.test_client()
    _inicia_sessio(client_usuari, "estudiant@example.test")
    reserves_usuari = client_usuari.get("/les-meves-reserves")
    cos_usuari = reserves_usuari.get_data(as_text=True)
    assert reserves_usuari.status_code == 200
    assert "Cancel·lada" in cos_usuari
    assert motiu in cos_usuari


def test_gs15_cancelacio_amb_substituta_liure_es_rebutja(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")

    pagina = client.get("/reserves-i-prestecs?vista=incidencies")
    cos = pagina.get_data(as_text=True)
    assert "Reassigna a U-LLIURE" in cos
    assert 'name="accio" value="cancellar_incidencia"' not in cos

    resposta = _post_accio(
        client,
        "cancellar_incidencia",
        token=_token_csrf(pagina),
        motiu="Material en reparació",
    )
    assert resposta.status_code == 302

    reserva = _reserva(aplicacio)
    assert reserva["estat"] == "pendent"
    assert reserva["motiu_cancel_lacio"] is None
    assert reserva["unitat_id"] == 10

    pagina_despres = client.get("/reserves-i-prestecs?vista=incidencies")
    assert (
        "No es pot cancel·lar la reserva perquè hi ha una unitat equivalent disponible."
        in unescape(pagina_despres.get_data(as_text=True))
    )


def test_gs15_cancelacio_amb_motiu_buit_es_rebutja(aplicacio, client):
    _sense_equivalent(aplicacio)
    _inicia_sessio(client, "personal@example.test")

    resposta = _post_accio(client, "cancellar_incidencia", motiu="   ")
    assert resposta.status_code == 302

    reserva = _reserva(aplicacio)
    assert reserva["estat"] == "pendent"
    assert reserva["motiu_cancel_lacio"] is None
    pagina = client.get("/reserves-i-prestecs?vista=incidencies")
    assert "Cal indicar el motiu de la cancel·lació." in pagina.get_data(as_text=True)


@pytest.mark.parametrize(
    "unitat_id,error",
    [
        (10, "La unitat substituta ha de ser diferent de l'original."),
        (12, "La unitat substituta no està disponible per a tot l'interval."),
        (13, "La unitat substituta no està disponible per a tot l'interval."),
        (14, "La unitat substituta no està disponible per a tot l'interval."),
    ],
)
def test_gs15_substituta_invalida_no_reassigna(aplicacio, client, unitat_id, error):
    _inicia_sessio(client, "personal@example.test")

    resposta = _post_accio(client, "reassignar", unitat_id=unitat_id)
    assert resposta.status_code == 302

    reserva = _reserva(aplicacio)
    assert reserva["unitat_id"] == 10
    assert reserva["estat"] == "pendent"
    pagina = client.get("/reserves-i-prestecs?vista=incidencies")
    cos = unescape(pagina.get_data(as_text=True))
    assert error in cos
    assert "Reserva reassignada correctament." not in cos


@pytest.mark.parametrize(
    "accio,extra",
    [
        ("reassignar", {"unitat_id": 11}),
        ("cancellar_incidencia", {"motiu": "Material en reparació"}),
    ],
)
def test_gs15_csrf_invalid_no_modifica(aplicacio, client, accio, extra):
    _inicia_sessio(client, "personal@example.test")

    resposta = _post_accio(client, accio, token="invalid", **extra)
    assert resposta.status_code == 302

    reserva = _reserva(aplicacio)
    assert reserva["unitat_id"] == 10
    assert reserva["estat"] == "pendent"
    pagina = client.get("/reserves-i-prestecs?vista=incidencies")
    assert "La petició no és vàlida." in pagina.get_data(as_text=True)


@pytest.mark.parametrize("correu", ["estudiant@example.test", "docent@example.test"])
def test_gs15_permisos_denegats(aplicacio, client, correu):
    _inicia_sessio(client, correu)
    token = _token_csrf(client.get("/"))

    resposta = client.post(
        "/reserves-i-prestecs",
        data={
            "accio": "reassignar",
            "reserva_id": "100",
            "unitat_id": "11",
            "vista": "incidencies",
            "_csrf": token,
        },
        follow_redirects=False,
    )
    assert resposta.status_code == 403
    assert _reserva(aplicacio)["unitat_id"] == 10


def test_gs15_get_no_executa_accions(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")

    resposta = client.get(
        "/reserves-i-prestecs?vista=incidencies&accio=reassignar&reserva_id=100&unitat_id=11"
    )
    assert resposta.status_code == 200
    assert _reserva(aplicacio)["unitat_id"] == 10
