
# AGENTS.md — UABPréstec
## Projecte
- Web de préstec de material universitari amb Python 3.11+, Flask, SQLite i HTML/CSS. Afegeix JavaScript quan calgui.
- Interfície, codi i documentació en català. Verifica els fluxos amb pytest i dates fixes quan hi intervingui el calendari.
- Fes servir OpenCode amb Qwen3 en local per implementar el codi. Anota a `TASKS.md` el model i les proves de cada tasca d'implementació completada.

## Una tasca per torn
1. Llegeix `SPECIFICATIONS.md` i agafa la primera tasca pendent de `TASKS.md`.
2. Marca-la amb `[/]` abans de començar. Implementa el comportament que descriuen els requisits enllaçats.
3. Executa les proves amb `python -m pytest` un cop existeixi l'aplicació. Les proves han de treballar amb una base temporal i dades fictícies.
4. Quan hagis verificat la tasca, marca-la amb `[x]` i espera la confirmació abans de passar a la següent.

## Git i lliurament
- Abans de cada commit, avisa i mostra els fitxers i el diff complet, amb un resum fàcil de revisar. Fes el commit només quan aprovi els canvis i indiqui el missatge exacte. Si el contingut canvia, torna-li a mostrar el diff.
- Afegeix l'URL real a `repositori.txt` i la comanda d'arrencada i l'URL local a `instruccions.txt`.
