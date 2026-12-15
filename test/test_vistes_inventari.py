import html
import re

import pytest
from werkzeug.security import generate_password_hash

from uabprestec import crea_app
from uabprestec.base_dades import obte_connexio


DATA_REFERENCIA = "2026-12-19"


@pytest.fixture
def aplicacio(tmp_path):
    app = crea_app(
        {"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True, "DATA_REFERENCIA": DATA_REFERENCIA}
    )
    runner = app.test_cli_runner()
    assert runner.invoke(args=["inicialitza-bd"]).exit_code == 0
    with app.app_context():
        c = obte_connexio()
        c.executemany(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol, actiu)
               VALUES (?, ?, ?, ?, ?)""",
            [
                ("9000001", "estudiant@example.test", generate_password_hash("prestec-demo"), "estudiant", 1),
                ("9000002", "personal@example.test", generate_password_hash("prestec-demo"), "personal", 1),
            ],
        )
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Compacta', 'Càmeres')")
        c.execute(
            "INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (1, 1, 'CAM-01', 1, 0)"
        )
        c.commit()
    return app


@pytest.fixture
def client(aplicacio):
    return aplicacio.test_client()


def _token_csrf(resposta) -> str:
    cos = html.unescape(resposta.get_data(as_text=True))
    marcador = 'name="_csrf" value="'
    inici = cos.index(marcador) + len(marcador)
    fi = cos.index('"', inici)
    return cos[inici:fi]


def _inicia_sessio(client, correu):
    token = _token_csrf(client.get("/"))
    return client.post(
        "/",
        data={"correu": correu, "contrasenya": "prestec-demo", "_csrf": token},
        follow_redirects=False,
    )


def _nav_vistes(cos) -> str:
    inici = cos.index('<nav class="vistes-inventari"')
    fi = cos.index("</nav>", inici)
    return html.unescape(cos[inici:fi])


def _menu_principal(cos) -> str:
    inici = cos.index('<nav aria-label="Navegació principal">')
    fi = cos.index("</nav>", inici)
    return html.unescape(cos[inici:fi])


def test_2_9_consulta_per_defecte_amb_filtres_llistat_i_reparacio(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    vistes = _nav_vistes(cos)

    assert re.search(r'<a[^>]*aria-current="page"[^>]*>Consulta l\'inventari</a>', vistes)
    assert not re.search(r'<a[^>]*aria-current="page"[^>]*>Publica una unitat</a>', vistes)
    assert 'id="filtre-inventari"' in cos
    assert 'id="publicar-unitat"' not in cos
    assert 'id="codi_inventari"' not in cos
    assert "<td>CAM-01</td>" in cos
    assert ">Marca en reparació</button>" in cos


def test_2_9_vista_publicacio_amaga_filtres_i_llistat_i_conserva_filtres(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari?vista=publicacio&data=2026-12-20&estat=Totes")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    vistes = _nav_vistes(cos)

    assert re.search(r'<a[^>]*aria-current="page"[^>]*>Publica una unitat</a>', vistes)
    assert not re.search(r'<a[^>]*aria-current="page"[^>]*>Consulta l\'inventari</a>', vistes)
    assert re.search(r'href="[^"]*vista=consulta[^"]*data=2026-12-20[^"]*estat=Totes"', vistes)
    assert 'id="publicar-unitat"' in cos
    assert 'id="filtre-inventari"' not in cos
    assert "<td>CAM-01</td>" not in cos
    assert 'name="data_filtre" value="2026-12-20"' in cos


def test_2_9_error_en_publicar_mantel_formulari_obert_amb_dades(client):
    _inicia_sessio(client, "personal@example.test")
    token = _token_csrf(client.get("/inventari?vista=publicacio"))
    resposta = client.post(
        "/inventari",
        data={
            "vista": "publicacio",
            "codi_inventari": "CAM-02",
            "nom_model": "",
            "categoria": "Càmeres",
            "data_filtre": "2026-12-20",
            "filtre_estat": "Totes",
            "_csrf": token,
        },
        follow_redirects=False,
    )
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)

    assert "Cal indicar el nom del model." in cos
    assert 'id="publicar-unitat"' in cos
    assert 'id="filtre-inventari"' not in cos
    assert 'id="codi_inventari" name="codi_inventari" type="text" value="CAM-02"' in cos
    assert 'id="categoria" name="categoria" type="text" value="Càmeres"' in cos
    assert re.search(r'<a[^>]*aria-current="page"[^>]*>Publica una unitat</a>', _nav_vistes(cos))


def test_2_9_accio_reparacio_continua_disponible_a_la_consulta(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    token = _token_csrf(client.get("/inventari?data=2026-12-19&estat=Totes"))
    resposta = client.post(
        "/inventari",
        data={
            "accio": "marcar_reparacio",
            "unitat_id": "1",
            "data_filtre": "2026-12-19",
            "filtre_estat": "Totes",
            "_csrf": token,
        },
        follow_redirects=False,
    )
    assert resposta.status_code == 302
    with aplicacio.app_context():
        c = obte_connexio()
        assert c.execute("SELECT en_reparacio FROM unitat WHERE id = 1").fetchone()[0] == 1


def test_2_9_permisos_destudiant_denen_les_dues_vistes(client):
    _inicia_sessio(client, "estudiant@example.test")
    for vista in ("consulta", "publicacio"):
        resposta = client.get(f"/inventari?vista={vista}")
        assert resposta.status_code == 403


def test_2_9_menu_principal_destaca_la_seccio_activa(client):
    _inicia_sessio(client, "personal@example.test")
    menu_inventari = _menu_principal(client.get("/inventari").get_data(as_text=True))
    assert re.search(r'<a[^>]*aria-current="page"[^>]*>Inventari</a>', menu_inventari)
    assert not re.search(r'<a[^>]*aria-current="page"[^>]*>Reserves i préstecs</a>', menu_inventari)

    menu_reserves = _menu_principal(client.get("/reserves-i-prestecs").get_data(as_text=True))
    assert re.search(r'<a[^>]*aria-current="page"[^>]*>Reserves i préstecs</a>', menu_reserves)
    assert not re.search(r'<a[^>]*aria-current="page"[^>]*>Inventari</a>', menu_reserves)
