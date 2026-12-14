
# TASKS.md — UABPréstec
La primera tasca pendent de cada bloc és el pas següent. Els codis `RF` i `GS` apunten als requisits i escenaris de [SPECIFICATIONS.md](SPECIFICATIONS.md).

## Preparació
- [x] **0.1** Preparar la documentació inicial i verificar la traçabilitat amb la proposta i la rúbrica.

## Increment 1 — Catàleg i reserves
- [x] **1.1** Fer arrencar Flask i mostrar la portada. `RF-01` · `GS-01`.
  - Portada generada amb OpenCode i Qwen3 0.6B en local. Verificada amb pytest i una petició HTTP al servidor Flask.
- [/] **1.2** Crear l'esquema SQLite i carregar dades fictícies de forma repetible. `RF-02` · `GS-02`.
- [ ] **1.3** Autenticar els comptes autoritzats i aplicar els permisos dels rols. `RF-03`, `RF-04` · `GS-03`, `GS-04`.
- [ ] **1.4** Mostrar disponibilitat del catàleg per categoria i dates. `RF-05` · `GS-05`.
- [ ] **1.5** Confirmar una reserva sense solapaments per unitat. `RF-06` · `GS-06`, `GS-06B`.
- [ ] **1.6** Mostrar les reserves pròpies. `RF-07` · `GS-07`.
- [ ] **1.7** Cancel·lar una reserva pròpia pendent de recollida. `RF-08` · `GS-08`, `GS-08B`.

## Increment 2 — Inventari i préstecs
- [ ] **2.1** Publicar unitats de material. `RF-09` · `GS-09`.
- [ ] **2.2** Filtrar l'inventari per estat i verificar-ne l'accés. `RF-04`, `RF-10` · `GS-10`, `GS-10B`.
- [ ] **2.3** Registrar una recollida. `RF-11` · `GS-11`.
- [ ] **2.4** Mostrar els préstecs endarrerits. `RF-12` · `GS-12`.
- [ ] **2.5** Registrar una devolució i aplicar el bloqueig si hi ha retard. `RF-13` · `GS-13`.
- [ ] **2.6** Marcar una unitat en reparació i tornar-la a activar. `RF-14` · `GS-14`.
- [ ] **2.7** Resoldre una incidència de recollida amb substitució o cancel·lació motivada. `RF-15` · `GS-15`.
- [ ] **2.8** Validar el ZIP des d'una còpia neta amb l'URL de GitHub i les instruccions d'arrencada.
