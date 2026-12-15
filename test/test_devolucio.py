import pytest
from werkzeug.security import generate_password_hash

from uabprestec import crea_app
from uabprestec.base_dades import obte_connexio


@pytest.fixture
def aplicacio(tmp_path):
    app = crea_app({"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True, "DATA_REFERENCIA": "2026-12-19"})
    runner = app.test_cli_runner()
    assert runner.invoke(args=["inicialitza-bd"]).exit_code == 0
    with app.app_context():
        c = obte_connexio()
        c.executemany(
            """INSERT INTO compte (id, niu, correu, resum_contrasenya, rol, actiu, bloqueig_fins)
               VALUES (?, ?, ?, ?, ?, 1, ?)""",
            [
                (1, "9000001", "estudiant@example.test", generate_password_hash("prestec-demo"), "estudiant", None),
                (2, "9000002", "docent@example.test", generate_password_hash("prestec-demo"), "docent", None),
                (3, "9000003", "personal@example.test", generate_password_hash("prestec-demo"), "personal", None),
                (10, "9100001", "usuari@example.test", generate_password_hash("prestec-demo"), "estudiant", None),
            ],
        )
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portatil', 'Portatils')")
        c.execute("INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (1, 1, 'U1', 1, 0)")
        c.execute("""INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
                     VALUES (100, 10, 1, '2026-12-16', '2026-12-18', 'recollida')""")
        c.execute("""INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
                     VALUES (200, 100, '2026-12-16', '2026-12-18', NULL)""")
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
    return client.post("/", data={"correu": correu, "contrasenya": contrasenya, "_csrf": token}, follow_redirects=False)


def _post_devolucio(client, prestec_id, token=None, vista="en_curs"):
    if token is None:
        token = _token_csrf(client.get(f"/reserves-i-prestecs?vista={vista}"))
    return client.post(
        "/reserves-i-prestecs",
        data={"prestec_id": str(prestec_id), "accio": "devolucio", "vista": vista, "_csrf": token},
        follow_redirects=False,
    )


def _estat_post_devolucio(aplicacio, prestec_id=200, reserva_id=100, compte_id=10):
    with aplicacio.app_context():
        c = obte_connexio()
        prestec = c.execute("SELECT devolucio, termini FROM prestec WHERE id=?", (prestec_id,)).fetchone()
        reserva = c.execute("SELECT estat FROM reserva WHERE id=?", (reserva_id,)).fetchone()
        compte = c.execute("SELECT bloqueig_fins FROM compte WHERE id=?", (compte_id,)).fetchone()
        return dict(prestec), reserva["estat"], compte["bloqueig_fins"]


def _confirma_reserva_unitat_lliure(aplicacio, client, correu, dia_sollicitud, inici, fi):
    aplicacio.config["DATA_REFERENCIA"] = dia_sollicitud
    c2 = aplicacio.test_client()
    # login
    r = c2.get('/')
    html = r.get_data(as_text=True)
    m = 'name="_csrf" value="'
    i = html.index(m)+len(m); j = html.index('"', i); token = html[i:j]
    c2.post('/', data={'correu': correu, 'contrasenya': 'prestec-demo', '_csrf': token})
    # get cataleg to get model and csrf
    r = c2.get(f'/cataleg?categoria=Portatils&inici={inici}&fi={fi}')
    html = r.get_data(as_text=True)
    i = html.index(m)+len(m); j = html.index('"', i); token = html[i:j]
    # find model_id
    import re
    mm = re.search(r'name="model_id" value="(\d+)"', html)
    assert mm, html[:500]
    model_id = mm.group(1)
    resp = c2.post('/cataleg', data={
        'categoria':'Portatils','inici':inici,'fi':fi,'model_id':model_id,'_csrf':token
    }, follow_redirects=True)
    return resp


@pytest.mark.parametrize(
    "bloqueig_previ,dia_devolucio,bloqueig_resultant,dia_sollicitud,ha_confirmar",
    [
        (None, "2026-12-17", None, "2026-12-17", True),
        (None, "2026-12-18", None, "2026-12-18", True),
        ("2026-12-26", "2026-12-18", "2026-12-26", "2026-12-18", False),
        (None, "2026-12-19", "2026-12-26", "2026-12-19", False),
        (None, "2026-12-19", "2026-12-26", "2026-12-25", False),
        (None, "2026-12-19", "2026-12-26", "2026-12-26", True),
        ("2026-12-28", "2026-12-19", "2026-12-28", "2026-12-26", False),
    ],
)
def test_gs13_devolucio_i_bloqueig(aplicacio, client, bloqueig_previ, dia_devolucio, bloqueig_resultant, dia_sollicitud, ha_confirmar):
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute("UPDATE compte SET bloqueig_fins=? WHERE id=10", (bloqueig_previ,))
        c.commit()

    aplicacio.config["DATA_REFERENCIA"] = dia_devolucio
    _inicia_sessio(client, "personal@example.test")
    resp = _post_devolucio(client, 200)
    assert resp.status_code == 302

    prestec, estat_reserva, bloqueig = _estat_post_devolucio(aplicacio)
    assert prestec["devolucio"] == dia_devolucio
    assert estat_reserva == "retornada"
    assert bloqueig == bloqueig_resultant

    # provar reserva de la unitat retornada per al 30 de desembre
    r = _confirma_reserva_unitat_lliure(aplicacio, client, "usuari@example.test", dia_sollicitud, "2026-12-30", "2026-12-30")
    cos = r.get_data(as_text=True)
    if ha_confirmar:
        assert "Reserva confirmada correctament." in cos
    else:
        assert "El compte està bloquejat per reserves fins al" in cos
        assert "Reserva confirmada correctament." not in cos


def test_gs13_segona_devolucio_rebutjada_i_no_canvia(aplicacio, client):
    aplicacio.config["DATA_REFERENCIA"] = "2026-12-18"
    _inicia_sessio(client, "personal@example.test")
    resp1 = _post_devolucio(client, 200)
    assert resp1.status_code == 302
    prestec1, estat1, bloqueig1 = _estat_post_devolucio(aplicacio)

    # segon intent (ja retornat)
    aplicacio.config["DATA_REFERENCIA"] = "2026-12-19"
    client.get("/reserves-i-prestecs?vista=en_curs")
    with client.session_transaction() as s:
        token = s["_csrf"]
    resp2 = client.post("/reserves-i-prestecs", data={"prestec_id":"200","accio":"devolucio","vista":"en_curs","_csrf":token}, follow_redirects=False)
    assert resp2.status_code == 302
    prestec2, estat2, bloqueig2 = _estat_post_devolucio(aplicacio)
    assert prestec2 == prestec1
    assert estat2 == estat1
    assert bloqueig2 == bloqueig1


def test_permisos_devolucio_estudiant_denegat(aplicacio, client):
    aplicacio.config["DATA_REFERENCIA"] = "2026-12-18"
    _inicia_sessio(client, "estudiant@example.test")
    token = _token_csrf(client.get("/"))
    resp = client.post("/reserves-i-prestecs", data={"prestec_id":"200","accio":"devolucio","vista":"en_curs","_csrf":token})
    assert resp.status_code == 403
    prestec, estat, _ = _estat_post_devolucio(aplicacio)
    assert prestec["devolucio"] is None
    assert estat == "recollida"


def test_permisos_devolucio_docent_denegat(aplicacio, client):
    aplicacio.config["DATA_REFERENCIA"] = "2026-12-18"
    _inicia_sessio(client, "docent@example.test")
    token = _token_csrf(client.get("/"))
    resp = client.post("/reserves-i-prestecs", data={"prestec_id":"200","accio":"devolucio","vista":"en_curs","_csrf":token})
    assert resp.status_code == 403
    prestec, estat, _ = _estat_post_devolucio(aplicacio)
    assert prestec["devolucio"] is None
    assert estat == "recollida"


def test_permisos_devolucio_sense_sessio_redirigeix(aplicacio, client):
    aplicacio.config["DATA_REFERENCIA"] = "2026-12-18"
    resp = client.post("/reserves-i-prestecs", data={"prestec_id":"200","accio":"devolucio","vista":"en_curs","_csrf":"x"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    prestec, estat, _ = _estat_post_devolucio(aplicacio)
    assert prestec["devolucio"] is None
    assert estat == "recollida"
