import re
import sqlite3
from datetime import date


_FORMAT_DATA = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def data_referencia(config) -> date:
    valor = config.get("DATA_REFERENCIA")
    if valor is None:
        return date.today()
    if isinstance(valor, date):
        return valor
    return date.fromisoformat(valor)


def _parseja_data_iso(valor: str | None) -> tuple[date | None, str | None]:
    if valor is None or valor == "":
        return None, "absent"
    if not isinstance(valor, str):
        return None, "impossible"
    coincidencia = _FORMAT_DATA.match(valor)
    if not coincidencia:
        return None, "impossible"
    try:
        data = date(
            int(coincidencia.group(1)),
            int(coincidencia.group(2)),
            int(coincidencia.group(3)),
        )
    except ValueError:
        return None, "impossible"
    if data.isoformat() != valor:
        return None, "impossible"
    return data, None


def valida_interval_reserva(
    inici_raw: str | None, fi_raw: str | None, avui: date
) -> tuple[date | None, date | None, str | None]:
    inici, err_inici = _parseja_data_iso(inici_raw)
    fi, err_fi = _parseja_data_iso(fi_raw)
    if err_inici == "absent" or err_fi == "absent":
        return None, None, "Cal indicar la data d'inici i la data de fi."
    if err_inici == "impossible" or err_fi == "impossible":
        return None, None, "Les dates han de tenir un format vàlid (AAAA-MM-DD)."
    assert inici is not None and fi is not None
    if inici < avui:
        return None, None, "La data d'inici no pot ser anterior a la data de referència."
    if fi < inici:
        return None, None, "La data de fi no pot ser anterior a la data d'inici."
    return inici, fi, None


def _condicio_unitat_disponible() -> str:
    return """
        u.publicada = 1
        AND u.en_reparacio = 0
        AND NOT EXISTS (
            SELECT 1
            FROM reserva r
            WHERE r.unitat_id = u.id
              AND r.estat IN ('pendent', 'recollida')
              AND NOT (r.fi < :inici OR r.inici > :fi)
        )
        AND NOT EXISTS (
            SELECT 1
            FROM prestec p
            JOIN reserva rp ON rp.id = p.reserva_id
            WHERE rp.unitat_id = u.id
              AND p.devolucio IS NULL
              AND (
                  p.termini < :avui
                  OR NOT (p.termini < :inici OR p.recollida > :fi)
              )
        )
    """


def categories_publicades(connexio: sqlite3.Connection) -> list[str]:
    files = connexio.execute(
        """
        SELECT DISTINCT m.categoria
        FROM model_material m
        JOIN unitat u ON u.model_id = m.id
        WHERE u.publicada = 1
        ORDER BY m.categoria COLLATE NOCASE
        """
    ).fetchall()
    return [fila["categoria"] for fila in files]


def resum_disponibilitat_cataleg(
    connexio: sqlite3.Connection,
    categoria: str | None,
    inici: date,
    fi: date,
    avui: date,
) -> list[sqlite3.Row]:
    categoria_filtre = (categoria or "").strip()
    consulta = f"""
        SELECT
            m.id,
            m.nom,
            m.categoria,
            SUM(CASE WHEN {_condicio_unitat_disponible()} THEN 1 ELSE 0 END) AS disponibles
        FROM model_material m
        JOIN unitat u ON u.model_id = m.id
        WHERE (:categoria = '' OR m.categoria = :categoria)
        GROUP BY m.id, m.nom, m.categoria
        HAVING SUM(CASE WHEN u.publicada = 1 THEN 1 ELSE 0 END) > 0
        ORDER BY m.categoria COLLATE NOCASE, m.nom COLLATE NOCASE, m.id
    """
    return connexio.execute(
        consulta,
        {
            "categoria": categoria_filtre,
            "inici": inici.isoformat(),
            "fi": fi.isoformat(),
            "avui": avui.isoformat(),
        },
    ).fetchall()


def unitats_disponibles_model(
    connexio: sqlite3.Connection,
    model_id: int,
    inici: date,
    fi: date,
    avui: date,
) -> list[sqlite3.Row]:
    consulta = f"""
        SELECT u.id, u.codi_inventari
        FROM unitat u
        WHERE u.model_id = :model_id
          AND {_condicio_unitat_disponible()}
        ORDER BY u.codi_inventari COLLATE NOCASE, u.id
    """
    return connexio.execute(
        consulta,
        {
            "model_id": model_id,
            "inici": inici.isoformat(),
            "fi": fi.isoformat(),
            "avui": avui.isoformat(),
        },
    ).fetchall()


def unitat_disponible_model(
    connexio: sqlite3.Connection,
    unitat_id: int,
    model_id: int,
    inici: date,
    fi: date,
    avui: date,
) -> bool:
    consulta = f"""
        SELECT 1
        FROM unitat u
        WHERE u.id = :unitat_id
          AND u.model_id = :model_id
          AND {_condicio_unitat_disponible()}
    """
    return (
        connexio.execute(
            consulta,
            {
                "unitat_id": unitat_id,
                "model_id": model_id,
                "inici": inici.isoformat(),
                "fi": fi.isoformat(),
                "avui": avui.isoformat(),
            },
        ).fetchone()
        is not None
    )


def selecciona_unitat_disponible_model(
    connexio: sqlite3.Connection,
    model_id: int,
    inici: date,
    fi: date,
    avui: date,
) -> sqlite3.Row | None:
    consulta = f"""
        SELECT u.id
        FROM unitat u
        WHERE u.model_id = :model_id
          AND {_condicio_unitat_disponible()}
        ORDER BY u.codi_inventari COLLATE NOCASE, u.id
        LIMIT 1
    """
    return connexio.execute(
        consulta,
        {
            "model_id": model_id,
            "inici": inici.isoformat(),
            "fi": fi.isoformat(),
            "avui": avui.isoformat(),
        },
    ).fetchone()

ESTATS_INVENTARI = [
    "Publicada i disponible",
    "Reservada",
    "En préstec",
    "En reparació",
]


def valida_data_inventari(data_raw: str | None) -> tuple[date | None, str | None]:
    data, err = _parseja_data_iso(data_raw)
    if err == "absent":
        return None, "Cal indicar la data."
    if err == "impossible":
        return None, "La data ha de tenir un format vàlid (AAAA-MM-DD)."
    assert data is not None
    return data, None


def estat_unitat_en_data(
    connexio: sqlite3.Connection, unitat_id: int, dia: date, avui: date
) -> str:
    fila = connexio.execute(
        """
        SELECT
            u.publicada,
            u.en_reparacio,
            EXISTS (
                SELECT 1
                FROM prestec p
                JOIN reserva r ON r.id = p.reserva_id
                WHERE r.unitat_id = u.id
                  AND p.devolucio IS NULL
                  AND (
                      (:dia >= p.recollida AND :dia <= p.termini)
                      OR (:dia > p.termini AND p.termini < :avui)
                  )
            ) AS te_prestec_obert,
            EXISTS (
                SELECT 1
                FROM reserva r
                WHERE r.unitat_id = u.id
                  AND r.estat IN ('pendent', 'recollida')
                  AND :dia >= r.inici
                  AND :dia <= r.fi
            ) AS te_reserva_activa
        FROM unitat u
        WHERE u.id = :unitat_id
        """,
        {"unitat_id": unitat_id, "dia": dia.isoformat(), "avui": avui.isoformat()},
    ).fetchone()
    if fila is None:
        return "Desconegut"
    if fila["en_reparacio"]:
        return "En reparació"
    if fila["te_prestec_obert"]:
        return "En préstec"
    if fila["te_reserva_activa"]:
        return "Reservada"
    if fila["publicada"]:
        return "Publicada i disponible"
    return "Sense publicar"


def llista_inventari(
    connexio: sqlite3.Connection, dia: date, avui: date, filtre: str | None = None
) -> list[dict]:
    filtre = (filtre or "Totes").strip()
    files = connexio.execute(
        """
        SELECT u.id, u.codi_inventari, u.publicada, u.en_reparacio,
               m.nom AS nom_model, m.categoria
        FROM unitat u
        JOIN model_material m ON m.id = u.model_id
        ORDER BY u.codi_inventari COLLATE NOCASE, u.id
        """
    ).fetchall()
    resultat = []
    for fila in files:
        estat = estat_unitat_en_data(connexio, fila["id"], dia, avui)
        if filtre != "Totes" and estat != filtre:
            continue
        resultat.append(
            {
                "id": fila["id"],
                "codi_inventari": fila["codi_inventari"],
                "nom_model": fila["nom_model"],
                "categoria": fila["categoria"],
                "publicada": bool(fila["publicada"]),
                "en_reparacio": bool(fila["en_reparacio"]),
                "estat": estat,
            }
        )
    return resultat
