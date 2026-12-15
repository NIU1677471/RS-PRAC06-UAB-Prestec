import os
import sqlite3
from datetime import date, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, abort, g, redirect, render_template, request, session, url_for

from .base_dades import (
    comprova_credencials,
    inicialitza_bd,
    obte_compte_actiu,
    obte_connexio,
    tanca_connexio,
)
from .disponibilitat import (
    ESTATS_INVENTARI,
    categories_publicades,
    data_referencia,
    llista_inventari,
    resum_disponibilitat_cataleg,
    selecciona_unitat_disponible_model,
    unitat_disponible_model,
    unitats_disponibles_model,
    valida_data_inventari,
    valida_interval_reserva,
)
from .seguretat import obte_o_crea_token_csrf, valida_token_csrf


MISSATGE_ERROR_ACCES = "No s'ha pogut iniciar la sessió"


def _configura_clau_secreta(aplicacio: Flask) -> None:
    clau = aplicacio.config.get("SECRET_KEY") or os.environ.get("UABPRESTEC_SECRET_KEY")
    if not clau:
        clau = os.urandom(32).hex()
    aplicacio.config["SECRET_KEY"] = clau


def _esborra_sessio() -> None:
    session.clear()
    g.compte = None


def requereix_rol(*rols_permesos: str):
    def decorador(funcio):
        @wraps(funcio)
        def vista_protegida(*args, **kwargs):
            compte = g.get("compte")
            if compte is None:
                return redirect(url_for("portada"))
            if compte["rol"] not in rols_permesos:
                abort(403)
            return funcio(*args, **kwargs)

        return vista_protegida

    return decorador


def crea_app(configuracio: dict[str, object] | None = None) -> Flask:
    aplicacio = Flask(__name__)
    aplicacio.config["BASE_DADES"] = (
        Path(aplicacio.instance_path) / "uabprestec.sqlite3"
    )
    aplicacio.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    if configuracio is not None:
        aplicacio.config.update(configuracio)
    _configura_clau_secreta(aplicacio)
    aplicacio.teardown_appcontext(tanca_connexio)
    aplicacio.cli.add_command(inicialitza_bd)

    def _missatge_bloqueig(bloqueig_fins: str) -> str:
        return f"El compte està bloquejat per reserves fins al {bloqueig_fins}."

    def _confirma_reserva_model(
        connexio: sqlite3.Connection, model_id: int, inici: date, fi: date, avui: date
    ) -> str | None:
        connexio.execute("BEGIN IMMEDIATE")
        try:
            compte = connexio.execute(
                """SELECT actiu, rol, bloqueig_fins
                   FROM compte
                   WHERE id = ?""",
                (g.compte["id"],),
            ).fetchone()
            if compte is None or compte["actiu"] != 1 or compte["rol"] not in ("estudiant", "docent"):
                connexio.rollback()
                return "permis"
            bloqueig_fins = compte["bloqueig_fins"]
            if bloqueig_fins is not None and avui.isoformat() < bloqueig_fins:
                connexio.rollback()
                return f"bloqueig:{bloqueig_fins}"

            unitat = selecciona_unitat_disponible_model(connexio, model_id, inici, fi, avui)
            if unitat is None:
                connexio.rollback()
                return "no_disponible"

            connexio.execute(
                """INSERT INTO reserva (compte_id, unitat_id, inici, fi, estat)
                   VALUES (?, ?, ?, ?, 'pendent')""",
                (g.compte["id"], unitat["id"], inici.isoformat(), fi.isoformat()),
            )
            connexio.commit()
            return None
        except Exception:
            connexio.rollback()
            raise

    @aplicacio.before_request
    def carrega_compte() -> None:
        g.compte = None
        compte_id = session.get("compte_id")
        if compte_id is None:
            return
        compte = obte_compte_actiu(compte_id)
        if compte is None:
            _esborra_sessio()
            return
        g.compte = compte

    @aplicacio.after_request
    def tipus_css(resposta):
        # El tipus MIME del CSS no ha de dependre de la configuració del sistema.
        if (request.endpoint == "static"
                and request.view_args.get("filename") == "estils.css"
                and resposta.status_code in (200, 206)):
            resposta.mimetype = "text/css"
        return resposta

    @aplicacio.context_processor
    def injecta_navegacio():
        return {"compte": g.get("compte")}

    @aplicacio.route("/", methods=["GET", "POST"])
    def portada() -> str:
        error = None
        correu = ""
        if request.method == "POST":
            correu = request.form.get("correu", "").strip()
            contrasenya = request.form.get("contrasenya", "")
            token_valid = valida_token_csrf()
            if not token_valid:
                error = MISSATGE_ERROR_ACCES
                obte_o_crea_token_csrf()
                return render_template(
                    "portada.html",
                    error=error,
                    correu=correu,
                    token_csrf=session.get("_csrf"),
                    sessio_oberta=g.get("compte") is not None,
                )
            _esborra_sessio()
            compte = comprova_credencials(correu, contrasenya)
            if compte is None:
                error = MISSATGE_ERROR_ACCES
                obte_o_crea_token_csrf()
            else:
                session["compte_id"] = compte["id"]
                obte_o_crea_token_csrf()
                return redirect(url_for("portada"))
        else:
            obte_o_crea_token_csrf()
        return render_template(
            "portada.html",
            error=error,
            correu=correu,
            token_csrf=session.get("_csrf"),
            sessio_oberta=g.get("compte") is not None,
        )

    @aplicacio.route("/cataleg", methods=["GET", "POST"])
    @requereix_rol("estudiant", "docent")
    def cataleg() -> str:
        connexio = obte_connexio()
        categories = categories_publicades(connexio)
        missatge_confirmacio = session.pop("missatge_confirmacio", None)

        if request.method == "POST":
            categoria = request.form.get("categoria", "").strip()
            inici_raw = request.form.get("inici")
            fi_raw = request.form.get("fi")
            model_id_raw = request.form.get("model_id", "").strip()
            error = None
            resultats = None
            cerca_feta = True
            inici = None
            fi = None
            avui = data_referencia(aplicacio.config)

            if not valida_token_csrf():
                error = "La petició no és vàlida."
            else:
                inici, fi, error = valida_interval_reserva(inici_raw, fi_raw, avui)
                if error is None:
                    try:
                        model_id = int(model_id_raw)
                    except (TypeError, ValueError):
                        model_id = -1
                    if model_id < 1 or model_id > 2**63 - 1:
                        error = "La sol·licitud de reserva no és vàlida."
                    else:
                        try:
                            motiu = _confirma_reserva_model(connexio, model_id, inici, fi, avui)
                        except sqlite3.Error:
                            error = "No s'ha pogut confirmar la reserva."
                        else:
                            if motiu is None:
                                session["missatge_confirmacio"] = "Reserva confirmada correctament."
                                obte_o_crea_token_csrf()
                                return redirect(url_for("les_meves_reserves"))
                            if motiu == "permis":
                                _esborra_sessio()
                                return redirect(url_for("portada"))
                            if motiu.startswith("bloqueig:"):
                                error = _missatge_bloqueig(motiu.split(":", 1)[1])
                            elif motiu == "no_disponible":
                                error = "No hi ha unitats disponibles per a aquest interval."
                            else:
                                error = "No s'ha pogut confirmar la reserva."

            if inici is not None and fi is not None:
                resultats = resum_disponibilitat_cataleg(connexio, categoria, inici, fi, avui)
            obte_o_crea_token_csrf()
            return render_template(
                "cataleg.html",
                titol="Catàleg",
                categories=categories,
                categoria=categoria,
                inici=inici_raw or "",
                fi=fi_raw or "",
                error=error,
                resultats=resultats,
                cerca_feta=cerca_feta,
                token_csrf=session.get("_csrf"),
                missatge_confirmacio=None,
            )

        categoria = request.args.get("categoria", "").strip()
        inici_raw = request.args.get("inici")
        fi_raw = request.args.get("fi")
        error = None
        resultats = None
        cerca_feta = "categoria" in request.args or "inici" in request.args or "fi" in request.args
        if cerca_feta:
            avui = data_referencia(aplicacio.config)
            inici, fi, error = valida_interval_reserva(inici_raw, fi_raw, avui)
            if error is None:
                resultats = resum_disponibilitat_cataleg(
                    connexio, categoria, inici, fi, avui
                )
        obte_o_crea_token_csrf()
        return render_template(
            "cataleg.html",
            titol="Catàleg",
            categories=categories,
            categoria=categoria,
            inici=inici_raw or "",
            fi=fi_raw or "",
            error=error,
            resultats=resultats,
            cerca_feta=cerca_feta,
            token_csrf=session.get("_csrf"),
            missatge_confirmacio=missatge_confirmacio,
        )

    @aplicacio.get("/les-meves-reserves")
    @requereix_rol("estudiant", "docent")
    def les_meves_reserves() -> str:
        missatge_confirmacio = session.pop("missatge_confirmacio", None)
        missatge_error = session.pop("missatge_error_reserves", None)
        connexio = obte_connexio()
        reserves = connexio.execute(
            """SELECT r.id, r.inici, r.fi, r.estat, r.motiu_cancel_lacio,
                      m.nom AS model_nom, m.categoria AS model_categoria,
                      u.codi_inventari
               FROM reserva r
               JOIN unitat u ON u.id = r.unitat_id
               JOIN model_material m ON m.id = u.model_id
               WHERE r.compte_id = ?
               ORDER BY r.inici ASC, r.fi ASC, r.id ASC""",
            (g.compte["id"],),
        ).fetchall()
        etiquetes_estat = {
            "pendent": "Pendent",
            "recollida": "Recollida",
            "retornada": "Retornada",
            "cancellada": "Cancel·lada",
        }
        obte_o_crea_token_csrf()
        return render_template(
            "les_meves_reserves.html",
            titol="Les meves reserves",
            missatge_confirmacio=missatge_confirmacio,
            missatge_error=missatge_error,
            reserves=reserves,
            etiquetes_estat=etiquetes_estat,
            token_csrf=session.get("_csrf"),
        )

    @aplicacio.post("/les-meves-reserves/<int:reserva_id>/cancella")
    @requereix_rol("estudiant", "docent")
    def cancella_reserva(reserva_id: int):
        if not valida_token_csrf():
            session["missatge_error_reserves"] = "No s'ha pogut cancel·lar la reserva."
            return redirect(url_for("les_meves_reserves"))
        if reserva_id < 1 or reserva_id > 2**63 - 1:
            session["missatge_error_reserves"] = "No s'ha pogut cancel·lar la reserva."
            return redirect(url_for("les_meves_reserves"))

        connexio = obte_connexio()
        try:
            with connexio:
                resultat = connexio.execute(
                    """UPDATE reserva
                       SET estat = 'cancellada'
                       WHERE id = ?
                         AND compte_id = ?
                         AND estat = 'pendent'""",
                    (reserva_id, g.compte["id"]),
                )
        except sqlite3.Error:
            session["missatge_error_reserves"] = "No s'ha pogut cancel·lar la reserva."
            return redirect(url_for("les_meves_reserves"))

        if resultat.rowcount != 1:
            session["missatge_error_reserves"] = "No s'ha pogut cancel·lar la reserva."
            return redirect(url_for("les_meves_reserves"))

        session["missatge_confirmacio"] = "Reserva cancel·lada correctament."
        return redirect(url_for("les_meves_reserves"))

    def _llista_unitats_inventari(connexio: sqlite3.Connection, dia: date, avui: date, filtre: str):
        return llista_inventari(connexio, dia, avui, filtre)

    def _publica_unitat_inventari(
        connexio: sqlite3.Connection, codi: str, nom_model: str, categoria: str
    ) -> tuple[bool, str | None]:
        connexio.execute("BEGIN IMMEDIATE")
        try:
            existent = connexio.execute(
                "SELECT id FROM unitat WHERE codi_inventari = ?",
                (codi,),
            ).fetchone()
            if existent is not None:
                connexio.rollback()
                return False, "El codi d'inventari ja existeix."

            model = connexio.execute(
                "SELECT id FROM model_material WHERE nom = ? AND categoria = ?",
                (nom_model, categoria),
            ).fetchone()
            if model is None:
                cursor = connexio.execute(
                    "INSERT INTO model_material (nom, categoria) VALUES (?, ?)",
                    (nom_model, categoria),
                )
                model_id = cursor.lastrowid
            else:
                model_id = model["id"]

            connexio.execute(
                """INSERT INTO unitat (model_id, codi_inventari, publicada, en_reparacio)
                   VALUES (?, ?, 1, 0)""",
                (model_id, codi),
            )
            connexio.commit()
            return True, None
        except Exception:
            connexio.rollback()
            raise

    @aplicacio.route("/inventari", methods=["GET", "POST"])
    @requereix_rol("personal")
    def inventari() -> str:
        connexio = obte_connexio()
        missatge_confirmacio = session.pop("missatge_confirmacio_inventari", None)
        error = session.pop("error_inventari", None)
        error_filtre = None
        codi_inventari = ""
        nom_model = ""
        categoria = ""
        avui = data_referencia(aplicacio.config)
        data_filtre = avui
        data_filtre_raw = avui.isoformat()
        filtre_estat = "Totes"
        vista_actual = "consulta"

        if request.method == "POST":
            accio = request.form.get("accio", "publicar").strip() or "publicar"
            vista_actual = "publicacio" if accio == "publicar" else "consulta"
            data_filtre_raw = request.form.get("data_filtre", avui.isoformat()).strip()
            filtre_estat = request.form.get("filtre_estat", "Totes").strip() or "Totes"
            data_validada, err_data = valida_data_inventari(data_filtre_raw)
            if err_data is None:
                data_filtre = data_validada
            if filtre_estat not in ["Totes"] + ESTATS_INVENTARI:
                filtre_estat = "Totes"

            desti_args = {}
            if data_filtre != avui or filtre_estat != "Totes":
                desti_args = {"data": data_filtre.isoformat(), "estat": filtre_estat}

            if not valida_token_csrf():
                if accio in ("marcar_reparacio", "activar"):
                    session["error_inventari"] = "La petició no és vàlida."
                    return redirect(url_for("inventari", **desti_args))
                error = "La petició no és vàlida."
                codi_inventari = request.form.get("codi_inventari", "").strip()
                nom_model = request.form.get("nom_model", "").strip()
                categoria = request.form.get("categoria", "").strip()
            elif accio in ("marcar_reparacio", "activar"):
                unitat_id_raw = request.form.get("unitat_id", "").strip()
                try:
                    unitat_id = int(unitat_id_raw)
                except (TypeError, ValueError):
                    session["error_inventari"] = "La sol·licitud no és vàlida."
                    return redirect(url_for("inventari", **desti_args))
                if unitat_id < 1 or unitat_id > 2**63 - 1:
                    session["error_inventari"] = "La sol·licitud no és vàlida."
                    return redirect(url_for("inventari", **desti_args))
                nou_valor = 1 if accio == "marcar_reparacio" else 0
                try:
                    resultat = connexio.execute(
                        "UPDATE unitat SET en_reparacio = ? WHERE id = ?",
                        (nou_valor, unitat_id),
                    )
                    connexio.commit()
                except sqlite3.Error:
                    session["error_inventari"] = "No s'ha pogut actualitzar la unitat."
                    return redirect(url_for("inventari", **desti_args))
                if resultat.rowcount != 1:
                    session["error_inventari"] = "No s'ha trobat la unitat."
                    return redirect(url_for("inventari", **desti_args))
                session["missatge_confirmacio_inventari"] = (
                    "Unitat marcada en reparació." if nou_valor else "Unitat activada."
                )
                return redirect(url_for("inventari", **desti_args))
            else:
                codi_inventari = request.form.get("codi_inventari", "").strip()
                nom_model = request.form.get("nom_model", "").strip()
                categoria = request.form.get("categoria", "").strip()

                if not codi_inventari:
                    error = "Cal indicar el codi d'inventari."
                elif not nom_model:
                    error = "Cal indicar el nom del model."
                elif not categoria:
                    error = "Cal indicar la categoria."
                else:
                    try:
                        creada, error = _publica_unitat_inventari(
                            connexio, codi_inventari, nom_model, categoria
                        )
                    except sqlite3.Error:
                        error = "No s'ha pogut publicar la unitat."
                    else:
                        if creada:
                            session["missatge_confirmacio_inventari"] = "Unitat publicada correctament."
                            obte_o_crea_token_csrf()
                            return redirect(url_for("inventari", **desti_args))
        else:
            vista_actual = request.args.get("vista", "consulta").strip()
            if vista_actual not in ("consulta", "publicacio"):
                vista_actual = "consulta"
            data_filtre_raw = request.args.get("data", avui.isoformat()).strip()
            filtre_estat = request.args.get("estat", "Totes").strip() or "Totes"
            data_validada, err_data = valida_data_inventari(data_filtre_raw)
            if err_data is not None:
                error_filtre = err_data
                data_filtre = avui
                data_filtre_raw = request.args.get("data", "").strip()
            else:
                data_filtre = data_validada
            if filtre_estat not in ["Totes"] + ESTATS_INVENTARI:
                error_filtre = "El filtre d'estat no és vàlid."
                filtre_estat = "Totes"

        obte_o_crea_token_csrf()
        unitats = _llista_unitats_inventari(connexio, data_filtre, avui, filtre_estat)
        filtres_vista = {"data": data_filtre_raw, "estat": filtre_estat}
        return render_template(
            "inventari.html",
            titol="Inventari",
            unitats=unitats,
            error=error,
            error_filtre=error_filtre,
            missatge_confirmacio=missatge_confirmacio,
            codi_inventari=codi_inventari,
            nom_model=nom_model,
            categoria=categoria,
            data_filtre=data_filtre_raw,
            filtre_estat=filtre_estat,
            estats_inventari=["Totes"] + ESTATS_INVENTARI,
            vista_actual=vista_actual,
            url_consulta=url_for("inventari", vista="consulta", **filtres_vista),
            url_publicacio=url_for("inventari", vista="publicacio", **filtres_vista),
            token_csrf=session.get("_csrf"),
        )

    def _llista_reserves_pendents(connexio: sqlite3.Connection):
        return connexio.execute(
            """
            SELECT r.id, r.inici, r.fi, r.estat,
                   c.correu AS correu_usuari,
                   m.nom AS nom_model, m.categoria,
                   u.codi_inventari
            FROM reserva r
            JOIN compte c ON c.id = r.compte_id
            JOIN unitat u ON u.id = r.unitat_id
            JOIN model_material m ON m.id = u.model_id
            WHERE r.estat = 'pendent'
            ORDER BY r.inici ASC, r.fi ASC, r.id ASC
            """
        ).fetchall()

    def _llista_prestecs_en_curs(connexio: sqlite3.Connection):
        return connexio.execute(
            """
            SELECT p.id AS prestec_id, p.recollida, p.termini,
                   r.id AS reserva_id, r.inici, r.fi,
                   c.correu AS correu_usuari,
                   m.nom AS nom_model, m.categoria,
                   u.codi_inventari
            FROM prestec p
            JOIN reserva r ON r.id = p.reserva_id
            JOIN compte c ON c.id = r.compte_id
            JOIN unitat u ON u.id = r.unitat_id
            JOIN model_material m ON m.id = u.model_id
            WHERE p.devolucio IS NULL
            ORDER BY p.termini ASC, p.recollida ASC, p.id ASC
            """
        ).fetchall()

    def _llista_endarreriments(connexio: sqlite3.Connection, avui: date):
        return connexio.execute(
            """
            SELECT p.id AS prestec_id, p.recollida, p.termini,
                   r.id AS reserva_id, r.inici, r.fi,
                   c.correu AS correu_usuari,
                   m.nom AS nom_model, m.categoria,
                   u.codi_inventari
            FROM prestec p
            JOIN reserva r ON r.id = p.reserva_id
            JOIN compte c ON c.id = r.compte_id
            JOIN unitat u ON u.id = r.unitat_id
            JOIN model_material m ON m.id = u.model_id
            WHERE p.devolucio IS NULL
              AND p.termini < ?
            ORDER BY p.termini ASC, p.recollida ASC, p.id ASC
            """,
            (avui.isoformat(),),
        ).fetchall()

    def _llista_incidencies_recollida(connexio: sqlite3.Connection, avui: date):
        return connexio.execute(
            """
            SELECT r.id, r.inici, r.fi, r.estat,
                   c.correu AS correu_usuari,
                   m.nom AS nom_model, m.categoria,
                   u.codi_inventari,
                   u.model_id,
                   CASE WHEN u.en_reparacio = 1 THEN 1 ELSE 0 END AS en_reparacio,
                   EXISTS (
                       SELECT 1
                       FROM prestec p2
                       JOIN reserva r2 ON r2.id = p2.reserva_id
                       WHERE r2.unitat_id = u.id
                         AND p2.devolucio IS NULL
                   ) AS te_prestec_obert
            FROM reserva r
            JOIN compte c ON c.id = r.compte_id
            JOIN unitat u ON u.id = r.unitat_id
            JOIN model_material m ON m.id = u.model_id
            WHERE r.estat = 'pendent'
              AND r.inici <= :avui
              AND r.fi >= :avui
              AND (
                  u.en_reparacio = 1
                  OR EXISTS (
                      SELECT 1
                      FROM prestec p2
                      JOIN reserva r2 ON r2.id = p2.reserva_id
                      WHERE r2.unitat_id = u.id
                        AND p2.devolucio IS NULL
                  )
              )
            ORDER BY r.inici ASC, r.fi ASC, r.id ASC
            """,
            {"avui": avui.isoformat()},
        ).fetchall()

    def _incidencies_amb_substituts(
        connexio: sqlite3.Connection, incidencies: list[sqlite3.Row], avui: date
    ) -> list[dict]:
        resultat = []
        for fila in incidencies:
            incidencia = dict(fila)
            inici = date.fromisoformat(incidencia["inici"])
            fi = date.fromisoformat(incidencia["fi"])
            substituts = unitats_disponibles_model(
                connexio, incidencia["model_id"], inici, fi, avui
            )
            incidencia["substituts"] = [
                {"id": unitat["id"], "codi_inventari": unitat["codi_inventari"]}
                for unitat in substituts
            ]
            resultat.append(incidencia)
        return resultat

    def _incidencia_reserva(connexio: sqlite3.Connection, reserva_id: int) -> sqlite3.Row | None:
        return connexio.execute(
            """
            SELECT r.id, r.compte_id, r.unitat_id, r.inici, r.fi, r.estat,
                   u.model_id, u.en_reparacio,
                   EXISTS (
                       SELECT 1
                       FROM prestec p
                       JOIN reserva rp ON rp.id = p.reserva_id
                       WHERE rp.unitat_id = u.id
                         AND p.devolucio IS NULL
                   ) AS te_prestec_obert
            FROM reserva r
            JOIN unitat u ON u.id = r.unitat_id
            WHERE r.id = ?
            """,
            (reserva_id,),
        ).fetchone()

    def _error_incidencia(reserva: sqlite3.Row | None, avui: date) -> str | None:
        if reserva is None:
            return "No s'ha trobat la incidència."
        if reserva["estat"] != "pendent":
            return "La reserva ja no està pendent."
        avui_iso = avui.isoformat()
        if avui_iso < reserva["inici"] or avui_iso > reserva["fi"]:
            return "La incidència només es pot resoldre dins de l'interval de la reserva."
        if not reserva["en_reparacio"] and not reserva["te_prestec_obert"]:
            return "La unitat original ja no té cap incidència."
        return None

    def _reassigna_incidencia(
        connexio: sqlite3.Connection, reserva_id: int, unitat_id: int, avui: date
    ) -> tuple[bool, str]:
        connexio.execute("BEGIN IMMEDIATE")
        try:
            reserva = _incidencia_reserva(connexio, reserva_id)
            error = _error_incidencia(reserva, avui)
            if error is not None:
                connexio.rollback()
                return False, error
            if unitat_id == reserva["unitat_id"]:
                connexio.rollback()
                return False, "La unitat substituta ha de ser diferent de l'original."
            inici = date.fromisoformat(reserva["inici"])
            fi = date.fromisoformat(reserva["fi"])
            if not unitat_disponible_model(
                connexio, unitat_id, reserva["model_id"], inici, fi, avui
            ):
                connexio.rollback()
                return False, "La unitat substituta no està disponible per a tot l'interval."
            resultat = connexio.execute(
                """UPDATE reserva
                   SET unitat_id = ?
                   WHERE id = ? AND estat = 'pendent'""",
                (unitat_id, reserva_id),
            )
            if resultat.rowcount != 1:
                connexio.rollback()
                return False, "La reserva ja no està pendent."
            connexio.commit()
            return True, "Reserva reassignada correctament."
        except Exception:
            connexio.rollback()
            raise

    def _cancella_incidencia(
        connexio: sqlite3.Connection, reserva_id: int, motiu: str, avui: date
    ) -> tuple[bool, str]:
        motiu = motiu.strip()
        if not motiu:
            return False, "Cal indicar el motiu de la cancel·lació."
        connexio.execute("BEGIN IMMEDIATE")
        try:
            reserva = _incidencia_reserva(connexio, reserva_id)
            error = _error_incidencia(reserva, avui)
            if error is not None:
                connexio.rollback()
                return False, error
            inici = date.fromisoformat(reserva["inici"])
            fi = date.fromisoformat(reserva["fi"])
            if unitats_disponibles_model(
                connexio, reserva["model_id"], inici, fi, avui
            ):
                connexio.rollback()
                return False, "No es pot cancel·lar la reserva perquè hi ha una unitat equivalent disponible."
            resultat = connexio.execute(
                """UPDATE reserva
                   SET estat = 'cancellada', motiu_cancel_lacio = ?
                   WHERE id = ? AND estat = 'pendent'""",
                (motiu, reserva_id),
            )
            if resultat.rowcount != 1:
                connexio.rollback()
                return False, "La reserva ja no està pendent."
            connexio.commit()
            return True, "Reserva cancel·lada correctament."
        except Exception:
            connexio.rollback()
            raise

    def _registra_recollida(connexio: sqlite3.Connection, reserva_id: int, avui: date) -> tuple[bool, str]:
        connexio.execute("BEGIN IMMEDIATE")
        try:
            reserva = connexio.execute(
                """
                SELECT r.id, r.unitat_id, r.inici, r.fi, r.estat, u.en_reparacio
                FROM reserva r
                JOIN unitat u ON u.id = r.unitat_id
                WHERE r.id = ?
                """,
                (reserva_id,),
            ).fetchone()
            if reserva is None:
                connexio.rollback()
                return False, "No s'ha trobat la reserva."
            if reserva["estat"] != "pendent":
                connexio.rollback()
                return False, "La reserva ja no està pendent."

            avui_iso = avui.isoformat()
            if avui_iso < reserva["inici"] or avui_iso > reserva["fi"]:
                connexio.rollback()
                return False, "La recollida només es pot registrar dins de l'interval de la reserva."

            prestec_obert = connexio.execute(
                """
                SELECT 1
                FROM prestec p
                JOIN reserva r ON r.id = p.reserva_id
                WHERE r.unitat_id = ?
                  AND p.devolucio IS NULL
                  AND r.id != ?
                LIMIT 1
                """,
                (reserva["unitat_id"], reserva_id),
            ).fetchone()
            if prestec_obert is not None or reserva["en_reparacio"]:
                connexio.rollback()
                return False, "Cal resoldre la incidència abans de registrar la recollida."

            resultat = connexio.execute(
                """
                UPDATE reserva
                SET estat = 'recollida'
                WHERE id = ? AND estat = 'pendent'
                """,
                (reserva_id,),
            )
            if resultat.rowcount != 1:
                connexio.rollback()
                return False, "La reserva ja no està pendent."

            connexio.execute(
                """
                INSERT INTO prestec (reserva_id, recollida, termini, devolucio)
                VALUES (?, ?, ?, NULL)
                """,
                (reserva_id, avui_iso, reserva["fi"]),
            )
            connexio.commit()
            return True, "Recollida registrada correctament."
        except Exception:
            connexio.rollback()
            raise

    def _registra_devolucio(connexio: sqlite3.Connection, prestec_id: int, avui: date) -> tuple[bool, str]:
        connexio.execute("BEGIN IMMEDIATE")
        try:
            prestec = connexio.execute(
                """
                SELECT p.id, p.reserva_id, p.termini, p.devolucio,
                       r.compte_id, r.estat
                FROM prestec p
                JOIN reserva r ON r.id = p.reserva_id
                WHERE p.id = ?
                """,
                (prestec_id,),
            ).fetchone()
            if prestec is None:
                connexio.rollback()
                return False, "No s'ha trobat el préstec."
            if prestec["devolucio"] is not None:
                connexio.rollback()
                return False, "Aquest préstec ja s'ha retornat."

            avui_iso = avui.isoformat()
            resultat_prestec = connexio.execute(
                """
                UPDATE prestec
                SET devolucio = ?
                WHERE id = ? AND devolucio IS NULL
                """,
                (avui_iso, prestec_id),
            )
            if resultat_prestec.rowcount != 1:
                connexio.rollback()
                return False, "Aquest préstec ja s'ha retornat."

            resultat_reserva = connexio.execute(
                """
                UPDATE reserva
                SET estat = 'retornada'
                WHERE id = ? AND estat = 'recollida'
                """,
                (prestec["reserva_id"],),
            )
            if resultat_reserva.rowcount != 1:
                connexio.rollback()
                return False, "No s'ha pogut registrar la devolució."

            if avui_iso > prestec["termini"]:
                nou_bloqueig = (avui + timedelta(days=7)).isoformat()
                compte = connexio.execute(
                    "SELECT bloqueig_fins FROM compte WHERE id = ?",
                    (prestec["compte_id"],),
                ).fetchone()
                bloqueig_actual = compte["bloqueig_fins"] if compte is not None else None
                if bloqueig_actual is None or bloqueig_actual < nou_bloqueig:
                    connexio.execute(
                        "UPDATE compte SET bloqueig_fins = ? WHERE id = ?",
                        (nou_bloqueig, prestec["compte_id"]),
                    )

            connexio.commit()
            return True, "Devolució registrada correctament."
        except Exception:
            connexio.rollback()
            raise

    @aplicacio.route("/reserves-i-prestecs", methods=["GET", "POST"])
    @requereix_rol("personal")
    def reserves_i_prestecs() -> str:
        connexio = obte_connexio()
        missatge = session.pop("missatge_reserves_prestecs", None)
        error = session.pop("error_reserves_prestecs", None)
        avui = data_referencia(aplicacio.config)
        filtres = {
            "general": "Visió general",
            "pendents": "Reserves pendents de recollida",
            "en_curs": "Préstecs en curs",
            "endarreriments": "Endarreriments",
            "incidencies": "Incidències de recollida",
        }

        if request.method == "POST":
            vista = request.form.get("vista", "pendents").strip() or "pendents"
            if vista not in filtres:
                vista = "pendents"
            accio = request.form.get("accio", "recollida").strip() or "recollida"
            if not valida_token_csrf():
                session["error_reserves_prestecs"] = "La petició no és vàlida."
                return redirect(url_for("reserves_i_prestecs", vista=vista))

            if accio == "devolucio":
                prestec_id_raw = request.form.get("prestec_id", "").strip()
                try:
                    prestec_id = int(prestec_id_raw)
                except (TypeError, ValueError):
                    session["error_reserves_prestecs"] = "La sol·licitud de devolució no és vàlida."
                    return redirect(url_for("reserves_i_prestecs", vista=vista))
                if prestec_id < 1 or prestec_id > 2**63 - 1:
                    session["error_reserves_prestecs"] = "La sol·licitud de devolució no és vàlida."
                    return redirect(url_for("reserves_i_prestecs", vista=vista))
                try:
                    ok, missatge_op = _registra_devolucio(connexio, prestec_id, avui)
                except sqlite3.Error:
                    session["error_reserves_prestecs"] = "No s'ha pogut registrar la devolució."
                else:
                    if ok:
                        session["missatge_reserves_prestecs"] = missatge_op
                    else:
                        session["error_reserves_prestecs"] = missatge_op
                return redirect(url_for("reserves_i_prestecs", vista=vista))

            reserva_id_raw = request.form.get("reserva_id", "").strip()
            try:
                reserva_id = int(reserva_id_raw)
            except (TypeError, ValueError):
                reserva_id = 0
            if reserva_id < 1 or reserva_id > 2**63 - 1:
                if accio in ("reassignar", "cancellar_incidencia"):
                    session["error_reserves_prestecs"] = "La sol·licitud no és vàlida."
                else:
                    session["error_reserves_prestecs"] = "La sol·licitud de recollida no és vàlida."
                return redirect(url_for("reserves_i_prestecs", vista=vista))

            if accio == "reassignar":
                unitat_id_raw = request.form.get("unitat_id", "").strip()
                try:
                    unitat_id = int(unitat_id_raw)
                except (TypeError, ValueError):
                    unitat_id = 0
                if unitat_id < 1 or unitat_id > 2**63 - 1:
                    session["error_reserves_prestecs"] = "La sol·licitud de reassignació no és vàlida."
                    return redirect(url_for("reserves_i_prestecs", vista=vista))
                try:
                    ok, missatge_op = _reassigna_incidencia(
                        connexio, reserva_id, unitat_id, avui
                    )
                except sqlite3.Error:
                    session["error_reserves_prestecs"] = "No s'ha pogut reassignar la reserva."
                else:
                    if ok:
                        session["missatge_reserves_prestecs"] = missatge_op
                    else:
                        session["error_reserves_prestecs"] = missatge_op
                return redirect(url_for("reserves_i_prestecs", vista=vista))

            if accio == "cancellar_incidencia":
                motiu = request.form.get("motiu", "").strip()
                try:
                    ok, missatge_op = _cancella_incidencia(
                        connexio, reserva_id, motiu, avui
                    )
                except sqlite3.Error:
                    session["error_reserves_prestecs"] = "No s'ha pogut cancel·lar la reserva."
                else:
                    if ok:
                        session["missatge_reserves_prestecs"] = missatge_op
                    else:
                        session["error_reserves_prestecs"] = missatge_op
                return redirect(url_for("reserves_i_prestecs", vista=vista))

            try:
                ok, missatge_op = _registra_recollida(connexio, reserva_id, avui)
            except sqlite3.Error:
                session["error_reserves_prestecs"] = "No s'ha pogut registrar la recollida."
            else:
                if ok:
                    session["missatge_reserves_prestecs"] = missatge_op
                else:
                    session["error_reserves_prestecs"] = missatge_op
            return redirect(url_for("reserves_i_prestecs", vista=vista))

        vista = request.args.get("vista", "pendents").strip() or "pendents"
        if vista not in filtres:
            vista = "pendents"

        reserves_pendents = _llista_reserves_pendents(connexio)
        prestecs_en_curs = _llista_prestecs_en_curs(connexio)
        endarreriments = _llista_endarreriments(connexio, avui)
        incidencies = _incidencies_amb_substituts(
            connexio, _llista_incidencies_recollida(connexio, avui), avui
        )

        obte_o_crea_token_csrf()
        return render_template(
            "reserves_i_prestecs.html",
            titol="Reserves i préstecs",
            reserves_pendents=reserves_pendents,
            prestecs_en_curs=prestecs_en_curs,
            endarreriments=endarreriments,
            incidencies=incidencies,
            vista=vista,
            filtres=filtres,
            missatge=missatge,
            error=error,
            data_referencia=avui.isoformat(),
            token_csrf=session.get("_csrf"),
        )

    @aplicacio.post("/sortir")
    def sortir():
        if not valida_token_csrf():
            return "Petició no vàlida", 400
        session.clear()
        return redirect(url_for("portada"))

    @aplicacio.errorhandler(403)
    def acces_denegat(_error):
        return (
            render_template(
                "acces_denegat.html",
                titol="Accés denegat",
                missatge="No tens permís per accedir a aquesta pàgina.",
            ),
            403,
        )

    return aplicacio
