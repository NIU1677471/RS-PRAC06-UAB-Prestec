
# TASKS.md — UABPréstec
Cal acabar la tasca en curs abans de passar a la següent i completar l'increment 1 abans de l'increment 2. Els codis `RF` i `GS` apunten als requisits i escenaris de [SPECIFICATIONS.md](SPECIFICATIONS.md).

## Preparació
- [x] **0.1** Preparar la documentació inicial i verificar la traçabilitat amb la proposta i la rúbrica.

## Increment 1 — Catàleg i reserves
- [x] **1.1** Fer arrencar Flask i mostrar la portada. `RF-01` · `GS-01`.
  - Portada generada amb OpenCode i Qwen3 0.6B en local. Verificada amb pytest i una petició HTTP al servidor Flask.
- [x] **1.2** Inicialitzar SQLite amb una càrrega opcional de demostració repetible que preservi les dades existents. `RF-02` · `GS-02`.
  - Implementada amb OpenCode 1.19.6, agent `build` i model `opencode/big-pickle`. Codex ha verificat al contenidor oficial les 8 proves de `python -m pytest`, els casos d'acceptació de `GS-02` i dues càrregues simultànies amb dades fictícies.
- [x] **1.3** Autenticar els comptes autoritzats. `RF-03` · `GS-03`.
  - Implementada amb OpenCode 1.19.6, agent `build` i model `opencode/big-pickle`. Suite completa al contenidor oficial: 19 proves aprovades amb `python -m pytest`.
- [x] **1.3B** Aplicar els permisos de sessió i de rol a les vistes i operacions protegides de l'increment. `RF-04` · `GS-04`.
  - Implementada amb OpenCode 1.19.6, agent `build` i model `opencode/big-pickle`. Suite completa al contenidor oficial: 27 proves aprovades amb `python -m pytest`.
- [x] **1.4** Mostrar disponibilitat del catàleg per categoria i dates. `RF-05` · `GS-05`.
  - Implementada amb OpenCode 1.19.6, agent `build` i model `opencode/big-pickle`. Suite completa al contenidor oficial: 40 proves aprovades amb `python -m pytest`.
  - Preparar els casos de préstec obert i de reparació amb dades de prova. Les operacions del personal s'incorporen a l'increment 2.
- [x] **1.5** Confirmar reserves amb una comprovació transaccional del bloqueig i la disponibilitat. `RF-06` · `GS-06`, `GS-06B`.
  - Implementada amb OpenCode 1.19.6, agent `build` i model `opencode/big-pickle`. Suite completa al contenidor oficial: 50 proves aprovades amb `python -m pytest`.
  - Per provar el bloqueig, preparar comptes amb `bloqueig_fins` a les dades de prova. La devolució tardana que activa el bloqueig s'implementa a la tasca 2.5.
- [x] **1.6** Mostrar les reserves pròpies i el motiu de cancel·lació quan consti. `RF-07` · `GS-07`.
  - Implementada amb OpenCode 1.19.6, agent `build` i model `opencode/big-pickle`. Suite completa al contenidor oficial: 53 proves aprovades amb `python -m pytest`.
  - Fer servir una reserva cancel·lada amb motiu a les dades de prova. La cancel·lació per part del personal s'implementa a la tasca 2.7.
- [x] **1.7** Cancel·lar una reserva pròpia pendent de recollida. `RF-08` · `GS-08`, `GS-08B`.
  - Implementada amb OpenCode 1.19.6, agent `build` i model `opencode/big-pickle`. Suite completa al contenidor oficial: 60 proves aprovades amb `python -m pytest`.

## Increment 2 — Inventari i préstecs
- [x] **2.1** Publicar unitats de material. `RF-09` · `GS-09`.
  - Revisada amb OpenCode 2.5.1 i Big Pickle des de VS Code. Suite completa al contenidor oficial: 69 proves aprovades amb `python -m pytest`.
- [x] **2.2** Consultar l'inventari per data i estat amb accés del personal. `RF-04`, `RF-10` · `GS-10`, `GS-10B`.
  - Revisada amb OpenCode 2.5.1 i Big Pickle des de VS Code. Suite completa al contenidor oficial: 81 proves aprovades amb `python -m pytest`.
- [x] **2.3** Registrar una recollida. `RF-11` · `GS-11`.
  - Implementada amb OpenCode 2.5.1 i Big Pickle des de VS Code. Suite completa al contenidor oficial: 92 proves aprovades amb `python -m pytest`.
- [x] **2.4** Consultar «Reserves i préstecs» amb els filtres d'operacions, inclosos els endarreriments. `RF-04`, `RF-12` · `GS-04`, `GS-12`.
  - Implementada amb OpenCode 2.5.1 i Big Pickle des de VS Code. Suite completa al contenidor oficial: 100 proves aprovades amb `python -m pytest`.
- [x] **2.5** Registrar una devolució i aplicar el bloqueig si hi ha retard. `RF-04`, `RF-13` · `GS-04`, `GS-13`.
  - Implementada amb OpenCode 2.5.1 i Big Pickle des de VS Code. Suite completa al contenidor oficial: 111 proves aprovades amb `python -m pytest`.
- [x] **2.6** Marcar una unitat en reparació i tornar-la a activar. `RF-14` · `GS-14`.
  - Implementada amb OpenCode i Big Pickle des de VS Code. Suite completa al contenidor oficial: 115 proves aprovades amb `python -m pytest`.
- [x] **2.7** Resoldre una incidència de recollida amb substitució o cancel·lació motivada. `RF-15` · `GS-15`.
  - Implementada amb OpenCode i Big Pickle des de VS Code. Suite completa al contenidor oficial: 130 proves aprovades amb `python -m pytest`.
  - Verificar a «Les meves reserves» el motiu desat en una cancel·lació real del personal. `RF-07` · `GS-07`.
- [x] **2.8** Validar el ZIP des d'una còpia neta amb l'URL de GitHub i les instruccions d'arrencada.
  - Verificada amb OpenCode i Big Pickle des de VS Code. ZIP de 38 fitxers versionats extret en una carpeta temporal buida; 130 proves aprovades amb `python -m pytest` i Python 3.11 al contenidor oficial.
  - Segons `instruccions.txt`, la base s'ha inicialitzat i Flask ha respost HTTP 200 a http://127.0.0.1:5050/; `repositori.txt` coincideix amb l'origen de GitHub. ZIP final regenerat amb aquest `TASKS.md`.

## Millora d'interfície

- [x] **2.9** Separar la consulta i la publicació d'unitats a «Inventari» i destacar la secció activa al menú superior. `RF-04`, `RF-09`, `RF-10` · `GS-04`, `GS-09`, `GS-10`.
  - Implementada amb OpenCode i Big Pickle des de VS Code. «Consulta l'inventari» és la vista per defecte amb filtres, llistat i accions de reparació; «Publica una unitat» obre el formulari i conserva dades i filtres si hi ha errors.
  - Comprovades les dues vistes amb el compte de personal i el menú superior alineat amb `aria-current` a la secció activa. Suite completa al contenidor oficial: 136 proves aprovades amb `python -m pytest`.

- [x] **2.10** Mostrar els estats de l'inventari amb etiquetes de text i color. `RF-10` · `GS-10`.
  - Implementada amb OpenCode 1.19.6, agent `build` i model `opencode/big-pickle`. Al contenidor oficial, 32 proves d'inventari i reparació aprovades i 137 a la suite completa amb `python -m pytest`.
  - Comprovats a Chrome d'escriptori els cinc estats, el filtre de reserves i un contrast mínim de 6,07:1 entre el text i el fons de les etiquetes.

- [x] **2.11** Afegir la visió general de reserves i préstecs amb accions i retorn a la mateixa vista. `RF-04`, `RF-11`, `RF-12`, `RF-13`, `RF-15` · `GS-04`, `GS-11`, `GS-12`, `GS-13`, `GS-15`.
  - Implementada amb OpenCode 1.19.6, agent `build` i model `opencode/big-pickle`. Al contenidor oficial, 17 proves de reserves i préstecs aprovades i 146 a la suite completa amb `python -m pytest`.
  - Comprovats a Chrome els quatre blocs en dues columnes a 1440 px, els estats buits, la consulta individual i el retorn després d'una recollida. A 390 px, els blocs s'apilen.

Les comprovacions de permisos de `GS-04` amb vistes i operacions del personal es fan a mesura que s'incorporen a l'increment 2, incloses les peticions directes a la devolució de la tasca 2.5.

## Revisió de lliurament

- [x] **2.12** Revisar l'arrencada des d'una còpia neta, l'accés de demostració i la compatibilitat del CSS. `RF-01`, `RF-02`, `RF-03`, `RF-13`, `RF-14` · `GS-01`, `GS-02`, `GS-03`, `GS-13`, `GS-14`.
  - Integrat el pedaç de revisió preparat amb ChatGPT. Documenta l'arrencada amb `--demo`, fixa el tipus MIME del CSS, afegeix un kit Arduino i una segona unitat de portàtil, i valida els identificadors de devolucions i reparacions abans de consultar SQLite.
  - Revisades les proves amb OpenCode i el model `opencode/big-pickle`. Des d'un ZIP extret en una carpeta buida, s'ha executat dues vegades `inicialitza-bd --demo` i s'han superat les 153 proves amb `python -m pytest -q` al contenidor oficial amb Python 3.11.
  - A Chrome de Windows, verificats l'accés amb els tres comptes, el catàleg amb el kit Arduino i l'aplicació del full d'estils servit com a `text/css`.
