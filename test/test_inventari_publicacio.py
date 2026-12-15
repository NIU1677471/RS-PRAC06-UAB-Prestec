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
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol, actiu)
               VALUES (?, ?, ?, ?, ?)""",
            [
                ("9000001", "estudiant@example.test", generate_password_hash("prestec-demo"), "estudiant", 1),
                ("9000002", "docent@example.test", generate_password_hash("prestec-demo"), "docent", 1),
                ("9000003", "personal@example.test", generate_password_hash("prestec-demo"), "personal", 1),
            ],
        )
        connexio.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Compacta', 'Càmeres')")
        connexio.execute(
            "INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (1, 1, 'CAM-01', 1, 0)"
        )
        connexio.commit()
    return aplicacio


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


def _publica(client, codi, model, categoria, token=None, origen="/inventari"):
    if token is None:
        token = _token_csrf(client.get(origen))
    return client.post(
        "/inventari",
        data={
            "codi_inventari": codi,
            "nom_model": model,
            "categoria": categoria,
            "_csrf": token,
        },
        follow_redirects=False,
    )


def _estat_inventari(aplicacio):
    with aplicacio.app_context():
        c = obte_connexio()
        unitats = c.execute(
            """SELECT u.codi_inventari, m.nom, m.categoria, u.publicada, u.en_reparacio
               FROM unitat u JOIN model_material m ON m.id = u.model_id
               ORDER BY u.codi_inventari, u.id"""
        ).fetchall()
        models = c.execute("SELECT nom, categoria FROM model_material ORDER BY id").fetchall()
        return [tuple(r) for r in unitats], [tuple(r) for r in models]


def test_gs09_publica_unitat_nova_i_es_veu_al_cataleg_en_categoria_nova(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")

    resposta = _publica(client, "MIC-01", "Micròfon USB", "Àudio")
    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/inventari")

    pagina = client.get("/inventari")
    cos = pagina.get_data(as_text=True)
    assert "Unitat publicada correctament." in cos
    assert "MIC-01" in cos

    unitats, models = _estat_inventari(aplicacio)
    assert ("MIC-01", "Micròfon USB", "Àudio", 1, 0) in unitats
    assert ("Compacta", "Càmeres") in models
    assert ("Micròfon USB", "Àudio") in models

    client_cataleg = aplicacio.test_client()
    _inicia_sessio(client_cataleg, "estudiant@example.test")
    resposta_cataleg = client_cataleg.get("/cataleg?categoria=%C3%80udio&inici=2026-12-19&fi=2026-12-19")
    cos_cataleg = resposta_cataleg.get_data(as_text=True)
    assert resposta_cataleg.status_code == 200
    assert "Micròfon USB" in cos_cataleg
    assert "1 unitat disponible" in cos_cataleg


def test_gs09_codi_duplicat_mostra_error_i_no_canvia_inventari(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    abans = _estat_inventari(aplicacio)

    resposta = _publica(client, "CAM-01", "Compacta", "Càmeres")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert ("El codi d'inventari ja existeix." in cos) or ("El codi d&#39;inventari ja existeix." in cos)
    assert _estat_inventari(aplicacio) == abans


def test_gs09_codi_duplicat_amb_model_diferent_no_crea_model_sobrer_ni_modifica_existents(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    abans = _estat_inventari(aplicacio)

    resposta = _publica(client, "CAM-01", "Reflex", "Fotografia")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert ("El codi d'inventari ja existeix." in cos) or ("El codi d&#39;inventari ja existeix." in cos)
    assert _estat_inventari(aplicacio) == abans


def test_gs09_falta_codi_mostra_error_i_no_canvia_inventari(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    abans = _estat_inventari(aplicacio)

    resposta = _publica(client, "", "Compacta", "Càmeres")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert ("Cal indicar el codi d'inventari." in cos) or ("Cal indicar el codi d&#39;inventari." in cos)
    assert _estat_inventari(aplicacio) == abans


def test_gs09_falta_model_mostra_error_i_no_canvia_inventari(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    abans = _estat_inventari(aplicacio)

    resposta = _publica(client, "CAM-02", "", "Càmeres")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "Cal indicar el nom del model." in cos
    assert _estat_inventari(aplicacio) == abans


def test_gs09_falta_categoria_mostra_error_i_no_canvia_inventari(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    abans = _estat_inventari(aplicacio)

    resposta = _publica(client, "CAM-02", "Compacta", "")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "Cal indicar la categoria." in cos
    assert _estat_inventari(aplicacio) == abans


def test_gs09_retalla_espais_i_rebutja_camps_buits_amb_espais(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    abans = _estat_inventari(aplicacio)

    resposta = _publica(client, "   ", "Compacta", "Càmeres")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert ("Cal indicar el codi d'inventari." in cos) or ("Cal indicar el codi d&#39;inventari." in cos)
    assert _estat_inventari(aplicacio) == abans

    # publicació vàlida amb espais retallats reutilitza model
    resposta = _publica(client, "  CAM-02  ", "  Compacta  ", "  Càmeres  ")
    assert resposta.status_code == 302
    unitats, models = _estat_inventari(aplicacio)
    assert ("CAM-02", "Compacta", "Càmeres", 1, 0) in unitats
    assert models == [("Compacta", "Càmeres")]


def test_gs09_post_directe_rol_no_autoritzat_denegat_i_no_modifica_inventari(aplicacio, client):
    _inicia_sessio(client, "estudiant@example.test")
    abans = _estat_inventari(aplicacio)
    token = _token_csrf(client.get("/"))  # token real de sessió/portada autenticada

    resposta = client.post(
        "/inventari",
        data={
            "codi_inventari": "CAM-02",
            "nom_model": "Compacta",
            "categoria": "Càmeres",
            "_csrf": token,
        },
        follow_redirects=False,
    )

    assert resposta.status_code == 403
    assert _estat_inventari(aplicacio) == abans


def test_gs09_csrf_invalid_rebutja_i_no_modifica_inventari(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    abans = _estat_inventari(aplicacio)

    resposta = _publica(client, "CAM-02", "Compacta", "Càmeres", token="invalid")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "La petició no és vàlida." in cos
    assert _estat_inventari(aplicacio) == abans
