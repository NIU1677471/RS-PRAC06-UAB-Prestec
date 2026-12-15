import re

import pytest
from werkzeug.security import generate_password_hash

from uabprestec import crea_app
from uabprestec.base_dades import obte_connexio

DATA_REFERENCIA = "2026-12-19"


@pytest.fixture
def aplicacio(tmp_path):
    app = crea_app({"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True, "DATA_REFERENCIA": DATA_REFERENCIA})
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
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portatil', 'Portatils')")
        c.execute("INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (1, 1, 'U1', 1, 0)")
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


def _post_accio_unitat(client, unitat_id, accio, token=None, data_filtre="2026-12-19", filtre_estat="Totes"):
    if token is None:
        token = _token_csrf(client.get(f"/inventari?data={data_filtre}&estat={filtre_estat}"))
    return client.post(
        "/inventari",
        data={
            "accio": accio,
            "unitat_id": str(unitat_id),
            "data_filtre": data_filtre,
            "filtre_estat": filtre_estat,
            "_csrf": token,
        },
        follow_redirects=False,
    )


def _confirma_reserva(client, categoria, inici, fi):
    r = client.get(f"/cataleg?categoria={categoria}&inici={inici}&fi={fi}")
    html = r.get_data(as_text=True)
    token = _token_csrf(r)
    m = re.search(r'name="model_id" value="(\d+)"', html)
    assert m
    return client.post(
        "/cataleg",
        data={"categoria": categoria, "inici": inici, "fi": fi, "model_id": m.group(1), "_csrf": token},
        follow_redirects=True,
    )


def test_gs14_marcar_reparacio_i_tornar_a_activar(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")

    # marca en reparació
    resp = _post_accio_unitat(client, 1, "marcar_reparacio")
    assert resp.status_code == 302

    pagina = client.get("/inventari?data=2026-12-20&estat=Totes")
    cos = pagina.get_data(as_text=True)
    assert "En reparació" in cos
    assert "U1" in cos

    # catàleg mostra zero disponibles
    client_est = aplicacio.test_client()
    _inicia_sessio(client_est, "estudiant@example.test")
    r_cat = client_est.get("/cataleg?categoria=Portatils&inici=2026-12-20&fi=2026-12-20")
    cos_cat = r_cat.get_data(as_text=True)
    assert "0 unitats disponibles" in cos_cat
    # no es pot reservar
    r_conf = _confirma_reserva(client_est, "Portatils", "2026-12-20", "2026-12-20")
    assert "No hi ha unitats disponibles per a aquest interval." in r_conf.get_data(as_text=True)

    # torna a activar
    resp2 = _post_accio_unitat(client, 1, "activar")
    assert resp2.status_code == 302
    pagina2 = client.get("/inventari?data=2026-12-20&estat=Totes")
    cos2 = pagina2.get_data(as_text=True)
    assert "Publicada i disponible" in cos2

    # es pot reservar
    client_est2 = aplicacio.test_client()
    _inicia_sessio(client_est2, "estudiant@example.test")
    r_cat2 = client_est2.get("/cataleg?categoria=Portatils&inici=2026-12-20&fi=2026-12-20")
    assert "1 unitat disponible" in r_cat2.get_data(as_text=True)
    r_conf2 = _confirma_reserva(client_est2, "Portatils", "2026-12-20", "2026-12-20")
    assert "Reserva confirmada correctament." in r_conf2.get_data(as_text=True)

    # estat de publicació conservat i reserva existent
    with aplicacio.app_context():
        c = obte_connexio()
        u = c.execute("SELECT publicada, en_reparacio FROM unitat WHERE id=1").fetchone()
        assert u["publicada"] == 1
        assert u["en_reparacio"] == 0
        reserves = c.execute("SELECT COUNT(*) AS n FROM reserva WHERE unitat_id=1").fetchone()["n"]
        assert reserves == 1


def test_permisos_reparacio_estudiant_denegat(aplicacio, client):
    _inicia_sessio(client, "estudiant@example.test")
    token = _token_csrf(client.get("/"))
    resp = client.post("/inventari", data={"accio":"marcar_reparacio","unitat_id":"1","data_filtre":"2026-12-19","filtre_estat":"Totes","_csrf":token})
    assert resp.status_code == 403
    with aplicacio.app_context():
        c = obte_connexio()
        assert c.execute("SELECT en_reparacio FROM unitat WHERE id=1").fetchone()["en_reparacio"] == 0


def test_permisos_reparacio_docent_denegat(aplicacio, client):
    _inicia_sessio(client, "docent@example.test")
    token = _token_csrf(client.get("/"))
    resp = client.post("/inventari", data={"accio":"activar","unitat_id":"1","data_filtre":"2026-12-19","filtre_estat":"Totes","_csrf":token})
    assert resp.status_code == 403


def test_reparacio_csrf_invalid_no_canvia(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    resp = _post_accio_unitat(client, 1, "marcar_reparacio", token="invalid")
    assert resp.status_code == 302
    with aplicacio.app_context():
        c = obte_connexio()
        assert c.execute("SELECT en_reparacio FROM unitat WHERE id=1").fetchone()["en_reparacio"] == 0
