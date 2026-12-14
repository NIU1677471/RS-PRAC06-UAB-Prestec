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
            """INSERT INTO compte (id, niu, correu, resum_contrasenya, rol, actiu)
               VALUES (?, ?, ?, ?, ?, 1)""",
            [
                (1, "9000001", "estudiant@example.test", generate_password_hash("prestec-demo"), "estudiant"),
                (2, "9000002", "docent@example.test", generate_password_hash("prestec-demo"), "docent"),
                (3, "9000003", "personal@example.test", generate_password_hash("prestec-demo"), "personal"),
            ],
        )
        connexio.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portàtil bàsic', 'Portàtils')")
        connexio.execute("INSERT INTO model_material (id, nom, categoria) VALUES (2, 'Càmera compacta', 'Càmeres')")
        connexio.execute(
            "INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (10, 1, 'PORT-001', 1, 0)"
        )
        connexio.execute(
            "INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (11, 2, 'CAM-001', 1, 0)"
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


def test_gs07_consulta_reserves_propies_i_motiu_cancelacio(aplicacio):
    with aplicacio.app_context():
        connexio = obte_connexio()
        connexio.executemany(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat, motiu_cancel_lacio)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                (1, 1, 10, "2026-12-20", "2026-12-21", "pendent", None),
                (2, 1, 11, "2026-12-22", "2026-12-23", "cancellada", "Material en reparació"),
                (3, 2, 10, "2026-12-24", "2026-12-25", "pendent", None),
            ],
        )
        connexio.commit()

    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")
    resposta = client.get("/les-meves-reserves")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "Portàtil bàsic" in cos
    assert "Càmera compacta" in cos
    assert "2026-12-20" in cos
    assert "2026-12-21" in cos
    assert "2026-12-22" in cos
    assert "2026-12-23" in cos
    assert "Pendent" in cos
    assert "Cancel·lada" in cos
    assert "Material en reparació" in cos
    assert "docent@example.test" not in cos
    # reserva aliena no visible
    assert cos.count("<tr>") == 3  # capçalera + 2 reserves
    assert "2026-12-24" not in cos


def test_les_meves_reserves_buit_mostra_missatge_util(aplicacio):
    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")

    resposta = client.get("/les-meves-reserves")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "No tens cap reserva." in cos


def test_les_meves_reserves_mostra_quatre_estats_i_escapa_motiu(aplicacio):
    with aplicacio.app_context():
        connexio = obte_connexio()
        connexio.executemany(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat, motiu_cancel_lacio)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                (1, 1, 10, "2026-12-10", "2026-12-10", "pendent", None),
                (2, 1, 10, "2026-12-11", "2026-12-11", "recollida", None),
                (3, 1, 10, "2026-12-12", "2026-12-12", "retornada", None),
                (4, 1, 11, "2026-12-13", "2026-12-13", "cancellada", "<script>x</script>"),
            ],
        )
        connexio.commit()

    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")
    resposta = client.get("/les-meves-reserves")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "Pendent" in cos
    assert "Recollida" in cos
    assert "Retornada" in cos
    assert "Cancel·lada" in cos
    assert "<script>x</script>" not in cos
    assert "&lt;script&gt;x&lt;/script&gt;" in cos
