import pytest
from werkzeug.security import generate_password_hash

from uabprestec import crea_app, requereix_rol
from uabprestec.base_dades import obte_connexio


@pytest.fixture
def aplicacio(tmp_path):
    aplicacio = crea_app({"BASE_DADES": tmp_path / "proves.sqlite3", "TESTING": True})

    @aplicacio.post("/prova-protegida")
    @requereix_rol("personal")
    def prova_protegida():
        return "ok"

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
                ("9000099", "inactiu@example.test", generate_password_hash("prestec-demo"), "estudiant", 0),
            ],
        )
        connexio.commit()
    return aplicacio


@pytest.fixture
def client(aplicacio):
    return aplicacio.test_client()


def _inicia_sessio(client, correu, contrasenya="prestec-demo"):
    token = _token_csrf(client.get("/"))
    return client.post(
        "/",
        data={"correu": correu, "contrasenya": contrasenya, "_csrf": token},
        follow_redirects=False,
    )


def _token_csrf(resposta) -> str:
    html = resposta.get_data(as_text=True)
    marcador = 'name="_csrf" value="'
    inici = html.index(marcador) + len(marcador)
    fi = html.index('"', inici)
    return html[inici:fi]


def _desactiva_compte(aplicacio, correu):
    with aplicacio.app_context():
        connexio = obte_connexio()
        connexio.execute("UPDATE compte SET actiu = 0 WHERE correu = ?", (correu,))
        connexio.commit()


def test_gs_04_sense_sessio_obrir_cataleg_demana_inici_sessio(client):
    resposta = client.get("/cataleg", follow_redirects=False)

    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/")


def test_gs_04_sessio_oberta_i_compte_desactivat_demana_inici_sessio(aplicacio, client):
    resposta_login = _inicia_sessio(client, "estudiant@example.test")
    assert resposta_login.status_code == 302
    _desactiva_compte(aplicacio, "estudiant@example.test")

    resposta = client.get("/les-meves-reserves", follow_redirects=False)

    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/")
    with client.session_transaction() as sessio:
        assert "compte_id" not in sessio


def test_gs_04_estudiant_pot_obrir_cataleg(client):
    _inicia_sessio(client, "estudiant@example.test")

    resposta = client.get("/cataleg")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "<h1>Catàleg</h1>" in cos
    assert "estudiant@example.test" in cos


def test_gs_04_docent_pot_obrir_les_meves_reserves(client):
    _inicia_sessio(client, "docent@example.test")

    resposta = client.get("/les-meves-reserves")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "<h1>Les meves reserves</h1>" in cos
    assert "docent@example.test" in cos


def test_gs_04_estudiant_no_pot_obrir_reserves_i_prestecs(client):
    _inicia_sessio(client, "estudiant@example.test")

    resposta = client.get("/reserves-i-prestecs")

    assert resposta.status_code == 403


def test_gs_04_docent_no_pot_fer_post_protegit_de_personal(client):
    _inicia_sessio(client, "docent@example.test")

    resposta = client.post("/prova-protegida")

    assert resposta.status_code == 403
    assert resposta.get_data(as_text=True) != "ok"


def test_gs_04_personal_pot_obrir_reserves_i_prestecs(client):
    _inicia_sessio(client, "personal@example.test")

    resposta = client.get("/reserves-i-prestecs")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "<h1>Reserves i préstecs</h1>" in cos
    assert "personal@example.test" in cos


def test_gs_04_personal_no_pot_obrir_cataleg(client):
    _inicia_sessio(client, "personal@example.test")

    resposta = client.get("/cataleg")

    assert resposta.status_code == 403
