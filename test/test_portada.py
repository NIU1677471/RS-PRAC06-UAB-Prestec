from uabprestec import crea_app


def test_gs_01_obre_la_portada():
    client = crea_app().test_client()

    resposta = client.get("/")

    assert resposta.status_code == 200
    assert resposta.mimetype == "text/html"
    assert "<h1>UABPréstec</h1>" in resposta.get_data(as_text=True)
