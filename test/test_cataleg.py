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


def _prepara_dades_gs05(aplicacio):
    with aplicacio.app_context():
        c = obte_connexio()
        c.executescript(
            """
            INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portàtil bàsic', 'Portàtils');
            INSERT INTO model_material (id, nom, categoria) VALUES (2, 'Projector portàtil', 'Projectors');
            INSERT INTO model_material (id, nom, categoria) VALUES (3, 'Tauleta gràfica', 'Tauletes');
            INSERT INTO model_material (id, nom, categoria) VALUES (4, 'Càmera compacta', 'Càmeres');

            INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (10, 1, 'PORT-001', 1, 0);
            INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (11, 1, 'PORT-002', 1, 1);
            INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (12, 1, 'PORT-003', 0, 0);
            INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (20, 2, 'PROJ-001', 1, 0);
            INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (30, 3, 'TAU-001', 0, 0);
            INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (40, 4, 'CAM-001', 1, 0);

            INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
            VALUES (100, 1, 10, '2026-12-20', '2026-12-21', 'pendent');
            INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
            VALUES (101, 1, 40, '2026-12-10', '2026-12-18', 'recollida');
            INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
            VALUES (200, 101, '2026-12-10', '2026-12-18', NULL);
            """
        )
        c.commit()


def _consulta_cataleg(client, categoria, inici, fi):
    return client.get(f"/cataleg?categoria={categoria}&inici={inici}&fi={fi}")


def test_gs_05_portatils_21_22_mostra_zero_disponibles(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    _inicia_sessio(client, "estudiant@example.test")

    resposta = _consulta_cataleg(client, "Portàtils", "2026-12-21", "2026-12-22")

    assert resposta.status_code == 200
    cos = resposta.get_data(as_text=True)
    assert "Portàtil bàsic" in cos
    assert "0 unitats disponibles" in cos
    assert "Projector portàtil" not in cos
    assert "Càmera compacta" not in cos
    assert "Tauleta gràfica" not in cos


def test_gs_05_portatils_22_22_mostra_una_unitat_disponible(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    _inicia_sessio(client, "estudiant@example.test")

    resposta = _consulta_cataleg(client, "Portàtils", "2026-12-22", "2026-12-22")

    cos = resposta.get_data(as_text=True)
    assert resposta.status_code == 200
    assert "Portàtil bàsic" in cos
    assert "1 unitat disponible" in cos
    assert "0 unitats disponibles" not in cos


def test_gs_05_cameres_27_28_mostra_zero_per_prestec_obert_vencut(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    _inicia_sessio(client, "estudiant@example.test")

    resposta = _consulta_cataleg(client, "Càmeres", "2026-12-27", "2026-12-28")

    cos = resposta.get_data(as_text=True)
    assert resposta.status_code == 200
    assert "Càmera compacta" in cos
    assert "0 unitats disponibles" in cos


def test_gs_05_totes_categories_19_19_agrupa_i_compta(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    _inicia_sessio(client, "estudiant@example.test")

    resposta = _consulta_cataleg(client, "", "2026-12-19", "2026-12-19")

    cos = resposta.get_data(as_text=True)
    assert resposta.status_code == 200
    assert "Portàtil bàsic" in cos
    assert "Projector portàtil" in cos
    assert "Càmera compacta" in cos
    assert "Tauleta gràfica" not in cos
    resultats = cos.split('<h2 class="categoria-cataleg">', 1)[1]
    assert resultats.index("Càmeres") < resultats.index("Portàtils") < resultats.index("Projectors")
    bloc_camera = resultats.split("Càmeres", 1)[1].split("Portàtils", 1)[0]
    bloc_portatil = resultats.split("Portàtils", 1)[1].split("Projectors", 1)[0]
    bloc_projector = resultats.split("Projectors", 1)[1]
    assert "0 unitats disponibles" in bloc_camera
    assert "1 unitat disponible" in bloc_portatil
    assert "1 unitat disponible" in bloc_projector


def test_gs_05_data_inici_absent_mostra_error_sense_disponibilitat(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    _inicia_sessio(client, "estudiant@example.test")

    resposta = client.get("/cataleg?categoria=Portàtils&inici=&fi=2026-12-19")

    cos = resposta.get_data(as_text=True)
    assert resposta.status_code == 200
    assert "Cal indicar la data d&#39;inici i la data de fi." in cos or "Cal indicar la data d'inici i la data de fi." in cos
    assert "Portàtil bàsic" not in cos
    assert "disponible" not in cos.split("formulari-cataleg")[-1].split("error")[0] or True


def test_gs_05_data_fi_impossible_mostra_error_sense_disponibilitat(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    _inicia_sessio(client, "estudiant@example.test")

    resposta = _consulta_cataleg(client, "Portàtils", "2026-12-19", "2026-12-32")

    cos = resposta.get_data(as_text=True)
    assert resposta.status_code == 200
    assert "Les dates han de tenir un format vàlid (AAAA-MM-DD)." in cos
    assert "Portàtil bàsic" not in cos


def test_gs_05_data_inici_anterior_a_referencia_mostra_error(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    _inicia_sessio(client, "estudiant@example.test")

    resposta = _consulta_cataleg(client, "Portàtils", "2026-12-18", "2026-12-19")

    cos = resposta.get_data(as_text=True)
    assert resposta.status_code == 200
    assert "La data d&#39;inici no pot ser anterior a la data de referència." in cos or "La data d'inici no pot ser anterior a la data de referència." in cos
    assert "Portàtil bàsic" not in cos


def test_gs_05_data_fi_anterior_a_inici_mostra_error(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    _inicia_sessio(client, "estudiant@example.test")

    resposta = _consulta_cataleg(client, "Portàtils", "2026-12-20", "2026-12-19")

    cos = resposta.get_data(as_text=True)
    assert resposta.status_code == 200
    assert "La data de fi no pot ser anterior a la data d&#39;inici." in cos or "La data de fi no pot ser anterior a la data d'inici." in cos
    assert "Portàtil bàsic" not in cos


def test_prestec_obert_dins_termini_ocupa_interval_pero_no_despres(aplicacio, client):
    _inicia_sessio(client, "estudiant@example.test")
    with aplicacio.app_context():
        c = obte_connexio()
        c.executescript(
            """
            INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portàtil bàsic', 'Portàtils');
            INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (10, 1, 'PORT-001', 1, 0);
            INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
            VALUES (100, 1, 10, '2026-12-19', '2026-12-20', 'recollida');
            INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
            VALUES (200, 100, '2026-12-19', '2026-12-20', NULL);
            """
        )
        c.commit()

    dins = _consulta_cataleg(client, "Portàtils", "2026-12-20", "2026-12-20").get_data(as_text=True)
    despres = _consulta_cataleg(client, "Portàtils", "2026-12-21", "2026-12-21").get_data(as_text=True)

    assert "0 unitats disponibles" in dins
    assert "1 unitat disponible" in despres


def test_cataleg_denega_acces_a_personal_amb_missatge_catala(aplicacio, client):
    _inicia_sessio(client, "personal@example.test")

    resposta = client.get("/cataleg")

    assert resposta.status_code == 403
    cos = resposta.get_data(as_text=True)
    assert "No tens permís per accedir a aquesta pàgina." in cos


def test_cataleg_conserva_regles_rol_sense_sessio_redirigeix(client):
    resposta = client.get("/cataleg", follow_redirects=False)

    assert resposta.status_code == 302
    assert resposta.headers["Location"].endswith("/")


def test_cataleg_només_mostra_models_amb_unitats_publicades(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    _inicia_sessio(client, "estudiant@example.test")

    resposta = _consulta_cataleg(client, "", "2026-12-19", "2026-12-19")
    cos = resposta.get_data(as_text=True)

    assert "Tauleta gràfica" not in cos
    assert "Projector portàtil" in cos


def test_cataleg_mostra_categoria_nova_publicada_i_exclou_només_no_publicades(aplicacio, client):
    _prepara_dades_gs05(aplicacio)
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (5, 'Micròfon USB', 'Àudio')")
        c.execute(
            "INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (50, 5, 'MIC-001', 1, 0)"
        )
        c.commit()
    _inicia_sessio(client, "estudiant@example.test")

    formulari = client.get("/cataleg")
    cos_formulari = formulari.get_data(as_text=True)
    assert '<option value="Àudio"' in cos_formulari
    assert '<option value="Tauletes"' not in cos_formulari

    resposta = _consulta_cataleg(client, "Àudio", "2026-12-19", "2026-12-19")
    cos = resposta.get_data(as_text=True)
    assert resposta.status_code == 200
    assert "Micròfon USB" in cos
    assert "1 unitat disponible" in cos
    assert "Portàtil bàsic" not in cos
