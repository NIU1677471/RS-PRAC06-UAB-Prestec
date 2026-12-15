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
               VALUES (?, ?, ?, ?, ?, ?)""",
            [
                (1, "9000001", "estudiant@example.test", generate_password_hash("prestec-demo"), "estudiant", 1),
                (2, "9000002", "docent@example.test", generate_password_hash("prestec-demo"), "docent", 1),
                (3, "9000003", "personal@example.test", generate_password_hash("prestec-demo"), "personal", 1),
                (10, "9100001", "usuari@example.test", generate_password_hash("prestec-demo"), "estudiant", 1),
            ],
        )
        c.execute("INSERT INTO model_material (id, nom, categoria) VALUES (1, 'Portatil', 'Portatils')")
        # Unitats
        c.executemany(
            """INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio)
               VALUES (?, 1, ?, 1, ?)""",
            [
                (1, "U-P1", 0),  # P1 endarrerit obert (termini 18)
                (2, "U-P2", 0),  # P2 obert termini 19
                (3, "U-P3", 0),  # P3 obert termini 20
                (4, "U-P4", 0),  # P4 retornat termini 17
                (5, "U-R1", 0),  # reserva pendent lliurable
                (6, "U-R2", 1),  # reserva pendent incidència reparació
            ],
        )
        # Reserves/prestecs P1..P4
        for rid, uid, inici, fi, estat in [
            (101, 1, "2026-12-10", "2026-12-18", "recollida"),
            (102, 2, "2026-12-10", "2026-12-19", "recollida"),
            (103, 3, "2026-12-10", "2026-12-20", "recollida"),
            (104, 4, "2026-12-10", "2026-12-17", "retornada"),
        ]:
            c.execute(
                """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
                   VALUES (?, 10, ?, ?, ?, ?)""",
                (rid, uid, inici, fi, estat),
            )
        c.executemany(
            """INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (201, 101, "2026-12-10", "2026-12-18", None),  # P1
                (202, 102, "2026-12-10", "2026-12-19", None),  # P2
                (203, 103, "2026-12-10", "2026-12-20", None),  # P3
                (204, 104, "2026-12-10", "2026-12-17", "2026-12-17"),  # P4 retornat
            ],
        )
        # R1 pendent lliurable dins interval, R2 pendent amb unitat en reparació
        c.executemany(
            """INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
               VALUES (?, 10, ?, ?, ?, 'pendent')""",
            [
                (301, 5, "2026-12-19", "2026-12-20"),  # R1
                (302, 6, "2026-12-19", "2026-12-20"),  # R2
            ],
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


def _ids_prestec_visibles(cos):
    # files de préstec: primera columna <td>PID</td>
    # a les taules de préstecs la primera col és prestec_id
    import re
    # agafem només ids de P1..P4 que usem (201-204)
    return [pid for pid in [201, 202, 203, 204] if f"<td>{pid}</td>" in cos]


def _ids_reserva_visibles(cos):
    return [rid for rid in [301, 302] if f"<td>{rid}</td>" in cos]


def test_gs12_endarreriments_mostra_nomes_p1(client):
    _inicia_sessio(client, "personal@example.test")
    r = client.get("/reserves-i-prestecs?vista=endarreriments")
    assert r.status_code == 200
    cos = r.get_data(as_text=True)
    assert _ids_prestec_visibles(cos) == [201]
    assert "U-P1" in cos
    assert "U-P2" not in cos and "U-P3" not in cos and "U-P4" not in cos


def test_gs12_prestecs_en_curs_mostra_p1_p2_p3_no_p4(client):
    _inicia_sessio(client, "personal@example.test")
    r = client.get("/reserves-i-prestecs?vista=en_curs")
    assert r.status_code == 200
    cos = r.get_data(as_text=True)
    assert _ids_prestec_visibles(cos) == [201, 202, 203]
    assert "U-P4" not in cos


def test_gs12_reserves_pendents_mostra_r1_i_r2(client):
    _inicia_sessio(client, "personal@example.test")
    r = client.get("/reserves-i-prestecs?vista=pendents")
    assert r.status_code == 200
    cos = r.get_data(as_text=True)
    assert _ids_reserva_visibles(cos) == [301, 302]


def test_gs12_incidencies_recollida_mostra_nomes_r2(client):
    _inicia_sessio(client, "personal@example.test")
    r = client.get("/reserves-i-prestecs?vista=incidencies")
    assert r.status_code == 200
    cos = r.get_data(as_text=True)
    assert _ids_reserva_visibles(cos) == [302]
    assert "U-R2" in cos
    assert "U-R1" not in cos


def test_gs12_incidencia_per_prestec_obert_dins_interval(aplicacio, client):
    # reserva pendent dins interval però unitat amb préstec obert d'una altra reserva
    with aplicacio.app_context():
        c = obte_connexio()
        c.execute("INSERT INTO unitat (id, model_id, codi_inventari, publicada, en_reparacio) VALUES (7, 1, 'U-R3', 1, 0)")
        c.execute("""INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
                     VALUES (401, 10, 7, '2026-12-10', '2026-12-15', 'recollida')""")
        c.execute("""INSERT INTO prestec (id, reserva_id, recollida, termini, devolucio)
                     VALUES (4010, 401, '2026-12-10', '2026-12-15', NULL)""")
        c.execute("""INSERT INTO reserva (id, compte_id, unitat_id, inici, fi, estat)
                     VALUES (303, 10, 7, '2026-12-19', '2026-12-20', 'pendent')""")
        c.commit()
    _inicia_sessio(client, "personal@example.test")
    r = client.get("/reserves-i-prestecs?vista=incidencies")
    cos = r.get_data(as_text=True)
    assert "<td>303</td>" in cos
    assert "U-R3" in cos


def test_permisos_reserves_prestecs_estudiant_denegat(client):
    _inicia_sessio(client, "estudiant@example.test")
    assert client.get("/reserves-i-prestecs").status_code == 403


def test_permisos_reserves_prestecs_docent_denegat(client):
    _inicia_sessio(client, "docent@example.test")
    assert client.get("/reserves-i-prestecs?vista=endarreriments").status_code == 403


def test_permisos_reserves_prestecs_sense_sessio_redirigeix(client):
    r = client.get("/reserves-i-prestecs", follow_redirects=False)
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/")
