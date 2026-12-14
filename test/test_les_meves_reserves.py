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


def _insereix_reserva(aplicacio, reserva_id, compte_id, unitat_id, inici, fi, estat, motiu=None):
    with aplicacio.app_context():
        connexio = obte_connexio()
        connexio.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat, motiu_cancel_lacio)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (reserva_id, compte_id, unitat_id, inici, fi, estat, motiu),
        )
        connexio.commit()


def _estat_reserva(aplicacio, reserva_id):
    with aplicacio.app_context():
        connexio = obte_connexio()
        fila = connexio.execute("SELECT estat FROM reserva WHERE id = ?", (reserva_id,)).fetchone()
        return fila["estat"]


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


def test_gs08_cancel_la_reserva_propia_pendent_i_allibera_disponibilitat(aplicacio):
    _insereix_reserva(aplicacio, 20, 1, 10, "2026-12-20", "2026-12-21", "pendent")
    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")

    cataleg_abans = client.get("/cataleg?categoria=Portàtils&inici=2026-12-20&fi=2026-12-21")
    cos_abans = cataleg_abans.get_data(as_text=True)
    assert cataleg_abans.status_code == 200
    assert "Portàtil bàsic" in cos_abans
    assert "0 unitats disponibles" in cos_abans

    pagina = client.get("/les-meves-reserves")
    cos_pagina = pagina.get_data(as_text=True)
    token = _token_csrf(pagina)
    assert f'action="/les-meves-reserves/20/cancella"' in cos_pagina
    assert cos_pagina.count('type="submit">Cancel·la</button>') == 1

    resposta = client.post(
        "/les-meves-reserves/20/cancella",
        data={"_csrf": token},
        follow_redirects=False,
    )

    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/les-meves-reserves")

    pagina_despres = client.get("/les-meves-reserves")
    cos = pagina_despres.get_data(as_text=True)
    assert "Cancel·lada" in cos
    assert "Reserva cancel·lada correctament." in cos
    assert _estat_reserva(aplicacio, 20) == "cancellada"

    cataleg = client.get("/cataleg?categoria=Portàtils&inici=2026-12-20&fi=2026-12-21")
    cos_cataleg = cataleg.get_data(as_text=True)
    assert cataleg.status_code == 200
    assert "Portàtil bàsic" in cos_cataleg
    assert "1 unitat disponible" in cos_cataleg


def test_gs08b_cancelacio_aliena_no_modifica_ni_revela_existencia(aplicacio):
    _insereix_reserva(aplicacio, 21, 2, 10, "2026-12-20", "2026-12-21", "pendent")
    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")
    token = _token_csrf(client.get("/"))

    resposta = client.post(
        "/les-meves-reserves/21/cancella",
        data={"_csrf": token},
        follow_redirects=False,
    )

    assert resposta.status_code == 302
    pagina = client.get("/les-meves-reserves")
    cos = pagina.get_data(as_text=True)
    assert "No s&#39;ha pogut cancel·lar la reserva." in cos or "No s'ha pogut cancel·lar la reserva." in cos
    assert "21" not in cos
    assert "docent@example.test" not in cos
    assert _estat_reserva(aplicacio, 21) == "pendent"


@pytest.mark.parametrize("estat", ["recollida", "retornada", "cancellada"])
def test_gs08b_cancelacio_propia_en_estat_no_pendent_es_rebutja(aplicacio, estat):
    _insereix_reserva(aplicacio, 30, 1, 10, "2026-12-20", "2026-12-21", estat)
    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")
    token = _token_csrf(client.get("/"))

    resposta = client.post(
        "/les-meves-reserves/30/cancella",
        data={"_csrf": token},
        follow_redirects=False,
    )

    assert resposta.status_code == 302
    pagina = client.get("/les-meves-reserves")
    cos = pagina.get_data(as_text=True)
    assert "No s&#39;ha pogut cancel·lar la reserva." in cos or "No s'ha pogut cancel·lar la reserva." in cos
    assert _estat_reserva(aplicacio, 30) == estat


def test_cancelacio_amb_csrf_invalid_no_modifica_reserva(aplicacio):
    _insereix_reserva(aplicacio, 40, 1, 10, "2026-12-20", "2026-12-21", "pendent")
    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")

    resposta = client.post(
        "/les-meves-reserves/40/cancella",
        data={"_csrf": "invalid"},
        follow_redirects=False,
    )

    assert resposta.status_code == 302
    assert _estat_reserva(aplicacio, 40) == "pendent"
    pagina = client.get("/les-meves-reserves")
    cos = pagina.get_data(as_text=True)
    assert "No s&#39;ha pogut cancel·lar la reserva." in cos or "No s'ha pogut cancel·lar la reserva." in cos


def test_cancelacio_id_fora_de_rang_no_provoca_500_ni_modifica(aplicacio):
    _insereix_reserva(aplicacio, 50, 1, 10, "2026-12-20", "2026-12-21", "pendent")
    client = aplicacio.test_client()
    _inicia_sessio(client, "estudiant@example.test")
    token = _token_csrf(client.get("/les-meves-reserves"))

    resposta = client.post(
        "/les-meves-reserves/9223372036854775808/cancella",
        data={"_csrf": token},
        follow_redirects=False,
    )

    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/les-meves-reserves")
    assert _estat_reserva(aplicacio, 50) == "pendent"
    pagina = client.get("/les-meves-reserves")
    cos = pagina.get_data(as_text=True)
    assert "No s&#39;ha pogut cancel·lar la reserva." in cos or "No s'ha pogut cancel·lar la reserva." in cos
