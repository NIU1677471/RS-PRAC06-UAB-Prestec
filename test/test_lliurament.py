import mimetypes
import re

import pytest

from uabprestec import crea_app
from uabprestec.base_dades import obte_connexio


@pytest.fixture
def aplicacio(tmp_path):
    app = crea_app(
        {"BASE_DADES": tmp_path / "lliurament.sqlite3", "TESTING": True}
    )
    resultat = app.test_cli_runner().invoke(args=["inicialitza-bd", "--demo"])
    assert resultat.exit_code == 0, resultat.output
    return app


def _token(resposta):
    return re.search(
        r'name="_csrf" value="([^"]+)"', resposta.get_data(as_text=True)
    )[1]


def _acces(client, correu):
    return client.post(
        "/",
        data={
            "_csrf": _token(client.get("/")),
            "correu": correu,
            "contrasenya": "prestec-demo",
        },
        follow_redirects=True,
    )


def test_css_amb_tipus_mime_incorrecte(tmp_path, monkeypatch):
    original = mimetypes.guess_type

    def tipus_incorrecte(nom, *args, **kwargs):
        if str(nom).endswith(".css"):
            return "text/plain", None
        return original(nom, *args, **kwargs)

    monkeypatch.setattr(mimetypes, "guess_type", tipus_incorrecte)
    app = crea_app({"BASE_DADES": tmp_path / "css.sqlite3", "TESTING": True})
    client = app.test_client()

    resposta = client.get("/static/estils.css")
    assert resposta.status_code == 200
    assert resposta.mimetype == "text/css"
    assert b".capcalera" in resposta.data

    portada = client.get("/")
    assert 'href="/static/estils.css"' in portada.get_data(as_text=True)
    assert client.get("/static/no-existeix.css").status_code == 404


@pytest.mark.parametrize("correu, ruta", [
    ("estudiant@example.test", "/cataleg"),
    ("docent@example.test", "/les-meves-reserves"),
    ("personal@example.test", "/inventari"),
])
def test_comptes_demostracio_i_acces(aplicacio, correu, ruta):
    client = aplicacio.test_client()
    assert "Sessió iniciada." in _acces(client, correu).get_data(as_text=True)
    assert client.get(ruta).status_code == 200


def test_material_demostracio(aplicacio):
    with aplicacio.app_context():
        c = obte_connexio()
        kit = c.execute(
            "SELECT 1 FROM model_material WHERE nom = 'Kit Arduino'"
        ).fetchone()
        assert kit

        portatils = c.execute(
            """
            SELECT COUNT(*) AS total
            FROM unitat
            WHERE model_id = (
                SELECT id FROM model_material WHERE nom = 'Portàtil bàsic'
            )
            """
        ).fetchone()
        assert portatils["total"] == 2

        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize(
    "ruta, dades, error",
    [
        (
            "/inventari",
            {"accio": "marcar_reparacio", "unitat_id": str(2**63)},
            "La sol·licitud no és vàlida.",
        ),
        (
            "/reserves-i-prestecs",
            {"accio": "devolucio", "prestec_id": str(2**63)},
            "La sol·licitud de devolució no és vàlida.",
        ),
    ],
)
def test_identificadors_fora_de_rang(aplicacio, ruta, dades, error):
    client = aplicacio.test_client()
    token = _token(_acces(client, "personal@example.test"))

    resposta = client.post(
        ruta, data={**dades, "_csrf": token}, follow_redirects=True
    )
    assert resposta.status_code == 200
    assert error in resposta.get_data(as_text=True)
