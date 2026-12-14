import re

import pytest
from werkzeug.security import generate_password_hash

from uabprestec import crea_app
from uabprestec.base_dades import obte_connexio


@pytest.fixture
def aplicacio(tmp_path):
    aplicacio = crea_app({"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True})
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
                ("9000099", "inactiu@example.test", generate_password_hash("prestec-demo"), "estudiant", 0),
                ("9000100", "persona@uab.example.test", generate_password_hash("prestec-demo"), "personal", 1),
            ],
        )
        connexio.commit()
    return aplicacio


@pytest.fixture
def client(aplicacio):
    return aplicacio.test_client()


def _token_csrf(resposta) -> str:
    html = resposta.get_data(as_text=True)
    coincidencia = re.search(r'name="_csrf" value="([^"]+)"', html)
    assert coincidencia, html
    return coincidencia.group(1)


def _inicia_sessio(client, correu, contrasenya, token=None):
    if token is None:
        token = _token_csrf(client.get("/"))
    return client.post(
        "/",
        data={"correu": correu, "contrasenya": contrasenya, "_csrf": token},
        follow_redirects=False,
    )


def test_gs_03_compte_actiu_amb_contrasenya_correcta_obre_sessio(client):
    resposta = _inicia_sessio(client, "estudiant@example.test", "prestec-demo", token=_token_csrf(client.get("/")))

    assert resposta.status_code == 302
    with client.session_transaction() as sessio:
        assert sessio.get("compte_id") == 1
        assert set(sessio.keys()) == {"compte_id", "_csrf"}


def test_gs_03_compte_demo_fictici_amb_contrasenya_correcta_obre_sessio(client):
    resposta = _inicia_sessio(client, "persona@uab.example.test", "prestec-demo")

    assert resposta.status_code == 302
    with client.session_transaction() as sessio:
        assert sessio.get("compte_id") is not None


MISSATGE_ERROR = "No s&#39;ha pogut iniciar la sessió"


def _conte_missatge_error(cos: str) -> bool:
    return "No s'ha pogut iniciar la sessió" in cos or MISSATGE_ERROR in cos


def test_gs_03_contrasenya_erronia_mostra_error_i_no_obre_sessio(client):
    resposta = _inicia_sessio(client, "estudiant@example.test", "contrasenya-erronia")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _conte_missatge_error(cos)
    with client.session_transaction() as sessio:
        assert "compte_id" not in sessio


def test_gs_03_compte_inactiu_mostra_error_i_no_obre_sessio(client):
    resposta = _inicia_sessio(client, "inactiu@example.test", "prestec-demo")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _conte_missatge_error(cos)
    with client.session_transaction() as sessio:
        assert "compte_id" not in sessio


def test_gs_03_correu_fora_de_la_llista_mostra_error_i_no_obre_sessio(client):
    resposta = _inicia_sessio(client, "ningú@example.test", "prestec-demo")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _conte_missatge_error(cos)
    with client.session_transaction() as sessio:
        assert "compte_id" not in sessio


def test_credencials_incompletes_mostren_mateix_error_i_no_obren_sessio(client):
    token = _token_csrf(client.get("/"))
    resposta = client.post("/", data={"correu": "", "contrasenya": "", "_csrf": token})

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _conte_missatge_error(cos)
    with client.session_transaction() as sessio:
        assert "compte_id" not in sessio


def test_intent_d_acces_neteja_una_sessio_anterior(client):
    with client.session_transaction() as sessio:
        sessio["compte_id"] = 999
        sessio["dada_antiga"] = "sensible"

    resposta = _inicia_sessio(client, "estudiant@example.test", "contrasenya-erronia")

    assert resposta.status_code == 200
    with client.session_transaction() as sessio:
        assert "compte_id" not in sessio
        assert "dada_antiga" not in sessio


def test_token_csrf_invalid_rebutja_el_post_i_no_obre_sessio(client):
    client.get("/")
    resposta = client.post(
        "/",
        data={"correu": "estudiant@example.test", "contrasenya": "prestec-demo", "_csrf": "token-invalid"},
    )

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _conte_missatge_error(cos)
    with client.session_transaction() as sessio:
        assert "compte_id" not in sessio


def test_token_csrf_no_ascii_es_rebutja_i_no_muta_sessio(aplicacio, client):
    client.get("/")
    with aplicacio.app_context():
        connexio = obte_connexio()
        compte_id = connexio.execute(
            "SELECT id FROM compte WHERE correu = ?",
            ("estudiant@example.test",),
        ).fetchone()["id"]
    with client.session_transaction() as sessio:
        sessio["compte_id"] = compte_id
        token_abans = sessio["_csrf"]

    resposta = client.post(
        "/",
        data={"correu": "docent@example.test", "contrasenya": "prestec-demo", "_csrf": "invàlid"},
    )

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _conte_missatge_error(cos)
    with client.session_transaction() as sessio:
        assert sessio.get("compte_id") == compte_id
        assert sessio.get("_csrf") == token_abans


def test_sortida_tanca_la_sessio_amb_post(client):
    resposta_login = _inicia_sessio(client, "estudiant@example.test", "prestec-demo")
    assert resposta_login.status_code == 302
    token = _token_csrf(client.get("/"))

    resposta = client.post("/sortir", data={"_csrf": token}, follow_redirects=False)

    assert resposta.status_code == 302
    with client.session_transaction() as sessio:
        assert "compte_id" not in sessio


def test_sortida_amb_token_invalid_retorna_400_i_no_tanca_sessio(client):
    resposta_login = _inicia_sessio(client, "estudiant@example.test", "prestec-demo")
    assert resposta_login.status_code == 302
    client.get("/")

    resposta = client.post("/sortir", data={"_csrf": "invàlid"})

    assert resposta.status_code == 400
    with client.session_transaction() as sessio:
        assert sessio.get("compte_id") is not None
