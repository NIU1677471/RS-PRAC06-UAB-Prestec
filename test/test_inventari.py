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
    resultat = runner.invoke(args=["inicialitza-bd"])
    assert resultat.exit_code == 0
    with app.app_context():
        c = obte_connexio()
        c.executemany(
            """INSERT INTO compte (niu, correu, resum_contrasenya, rol, actiu)
               VALUES (?, ?, ?, ?, ?)""",
            [
                ("9000001", "estudiant@example.test", generate_password_hash("prestec-demo"), "estudiant", 1),
                ("9000002", "docent@example.test", generate_password_hash("prestec-demo"), "docent", 1),
                ("9000003", "personal@example.test", generate_password_hash("prestec-demo"), "personal", 1),
            ],
        )
        # Models
        c.executemany(
            "INSERT INTO model_material (id, nom, categoria) VALUES (?, ?, ?)",
            [
                (1, "Portàtil", "Portàtils"),
            ],
        )
        # Units U1-U5
        c.executemany(
            """INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (1, 1, "U1", 1, 0),  # publicada i lliure
                (2, 1, "U2", 1, 0),  # publicada, reservada només el 20
                (3, 1, "U3", 1, 0),  # préstec obert (17-18) i reserva el 20
                (4, 1, "U4", 1, 1),  # com U3 però en reparació
                (5, 1, "U5", 0, 0),  # sense publicar, sense reserves ni préstecs
            ],
        )
        # Compte per reserves/prestecs
        c.execute(
            """INSERT INTO compte (id, niu, correu, resum_contrasenya, rol, actiu)
               VALUES (10, '9100001', 'usuari@example.test', ?, 'estudiant', 1)""",
            (generate_password_hash("prestec-demo"),),
        )
        # U2 reservada només el 20
        c.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (100, 10, 2, '2026-12-20', '2026-12-20', 'pendent')"""
        )
        # U3: préstec obert des del 17 amb termini 18 (reserva recollida) + reserva el 20
        c.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (101, 10, 3, '2026-12-17', '2026-12-18', 'recollida')"""
        )
        c.execute(
            """INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
               VALUES (201, 101, '2026-12-17', '2026-12-18', NULL)"""
        )
        c.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (102, 10, 3, '2026-12-20', '2026-12-20', 'pendent')"""
        )
        # U4: igual que U3 però en reparació
        c.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (103, 10, 4, '2026-12-17', '2026-12-18', 'recollida')"""
        )
        c.execute(
            """INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
               VALUES (202, 103, '2026-12-17', '2026-12-18', NULL)"""
        )
        c.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (104, 10, 4, '2026-12-20', '2026-12-20', 'pendent')"""
        )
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
    return client.post(
        "/",
        data={"correu": correu, "contrasenya": contrasenya, "_csrf": token},
        follow_redirects=False,
    )


def _codis_visibles(cos):
    # retorna codis U1-U5 presents com a cel·la
    codis = []
    for codi in ["U1", "U2", "U3", "U4", "U5"]:
        if f"<td>{codi}</td>" in cos:
            codis.append(codi)
    return codis


def test_gs10_filtre_totes_dia_20_mostra_totes_i_u5_sense_publicar(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari?data=2026-12-20&estat=Totes")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _codis_visibles(cos) == ["U1", "U2", "U3", "U4", "U5"]
    # U5 identificada com a unitat sense publicar
    assert "Sense publicar" in cos
    # comprova que la fila de U5 mostra l'etiqueta
    assert "unitat sense publicar" in cos.lower() or "Sense publicar" in cos


def test_2_10_etiquetes_estat_inventari_amb_text_i_classe(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute(
            """INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio)
               VALUES (6, 1, 'U6', 0, 1)"""
        )
        c.commit()

    cos = client.get("/inventari?data=2026-12-20&estat=Totes").get_data(as_text=True)

    def _fila(codi):
        return cos.split(f"<td>{codi}</td>", 1)[1].split("</tr>", 1)[0]

    assert 'class="etiqueta-estat etiqueta-disponible">Publicada i disponible</span>' in _fila("U1")
    assert 'class="etiqueta-estat etiqueta-reservada">Reservada</span>' in _fila("U2")
    assert 'class="etiqueta-estat etiqueta-prestec">En préstec</span>' in _fila("U3")
    assert 'class="etiqueta-estat etiqueta-reparacio">En reparació</span>' in _fila("U4")
    fila_u5 = _fila("U5")
    assert 'class="etiqueta-estat etiqueta-sense-publicar">Sense publicar</span>' in fila_u5
    assert "(unitat sense publicar)" not in fila_u5
    fila_u6 = _fila("U6")
    assert 'class="etiqueta-estat etiqueta-reparacio">En reparació</span>' in fila_u6
    assert "(unitat sense publicar)" in fila_u6
    assert "Torna a activar" in fila_u6


def test_gs10_filtre_publicada_i_disponible_dia_20_nomes_u1(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari?data=2026-12-20&estat=Publicada+i+disponible")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _codis_visibles(cos) == ["U1"]


def test_gs10_filtre_publicada_i_disponible_dia_19_u1_i_u2(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari?data=2026-12-19&estat=Publicada+i+disponible")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _codis_visibles(cos) == ["U1", "U2"]


def test_gs10_filtre_reservada_dia_20_nomes_u2(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari?data=2026-12-20&estat=Reservada")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _codis_visibles(cos) == ["U2"]


def test_gs10_filtre_en_prestec_dia_20_nomes_u3(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari?data=2026-12-20&estat=En+pr%C3%A9stec")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _codis_visibles(cos) == ["U3"]


def test_gs10_filtre_en_reparacio_dia_20_nomes_u4(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari?data=2026-12-20&estat=En+reparaci%C3%B3")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert _codis_visibles(cos) == ["U4"]


def test_gs10b_personal_pot_obrir_inventari(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "<h1>Inventari</h1>" in cos
    assert "personal@example.test" in cos


def test_gs10b_estudiant_no_pot_obrir_inventari(client):
    _inicia_sessio(client, "estudiant@example.test")
    resposta = client.get("/inventari")
    assert resposta.status_code == 403


def test_gs10b_docent_no_pot_obrir_inventari(client):
    _inicia_sessio(client, "docent@example.test")
    resposta = client.get("/inventari")
    assert resposta.status_code == 403


def test_inventari_filtre_data_invalida_mostra_error_i_usa_data_referencia(client):
    _inicia_sessio(client, "personal@example.test")
    resposta = client.get("/inventari?data=2026-12-32&estat=Totes")
    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "La data ha de tenir un format vàlid (AAAA-MM-DD)." in cos
    # amb data de referència 19, U2 no està reservada el 19
    assert _codis_visibles(cos) == ["U1", "U2", "U3", "U4", "U5"]


def test_inventari_sense_sessio_redirigeix_a_portada(client):
    resposta = client.get("/inventari", follow_redirects=False)
    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/")

def test_gs10_prestec_obert_dins_termini_no_figura_endarrerit_en_data_futura(aplicacio):
    # Préstec obert amb termini 2026-12-20 i data de referència 2026-12-19:
    # consultat en una data futura (21) no s'ha de mostrar com "En préstec"
    # perquè encara no està endarrerit a la data de referència.
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (2, 'Camera', 'Cameres')")
        c.execute(
            """INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio)
               VALUES (10, 2, 'U6', 1, 0)"""
        )
        c.execute(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (110, 10, 10, '2026-12-17', '2026-12-20', 'recollida')"""
        )
        c.execute(
            """INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
               VALUES (210, 110, '2026-12-17', '2026-12-20', NULL)"""
        )
        c.commit()

    client = aplicacio.test_client()
    _inicia_sessio(client, "personal@example.test")

    # Dia 20 (dins del termini) -> En préstec
    r_dins = client.get("/inventari?data=2026-12-20&estat=En+pr%C3%A9stec")
    assert r_dins.status_code == 200
    assert "<td>U6</td>" in r_dins.get_data(as_text=True)

    # Dia 21 (futur, termini 20 però avui=19 => no endarrerit a la data de referència) -> no En préstec
    r_futur = client.get("/inventari?data=2026-12-21&estat=En+pr%C3%A9stec")
    assert r_futur.status_code == 200
    assert "<td>U6</td>" not in r_futur.get_data(as_text=True)

    # I a "Totes" el 21 ha d'aparèixer com a Publicada i disponible (no ocupada per préstec endarrerit)
    r_totes = client.get("/inventari?data=2026-12-21&estat=Totes")
    cos = r_totes.get_data(as_text=True)
    assert "<td>U6</td>" in cos
    fila_u6 = cos.split("<td>U6</td>", 1)[1].split("</tr>", 1)[0]
    assert "En préstec" not in fila_u6
    assert "Publicada i disponible" in fila_u6
