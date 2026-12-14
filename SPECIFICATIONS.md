
# SPECIFICATIONS.md — UABPréstec
## Abast i increments
UABPréstec és la web de préstec de material. L'estudiantat i el professorat consulten i reserven material universitari. 
El personal responsable manté l'inventari i gestiona les recollides, les devolucions i les incidències. Les dades es desen en SQLite.

| Increment | Interfície i resultat |
| --- | --- |
| 1 | Inici de sessió, «Catàleg» i «Les meves reserves». Una persona autoritzada pot cercar material, reservar una unitat i cancel·lar una reserva pendent. |
| 2 | «Inventari» i «Reserves i préstecs». El personal pot publicar material, registrar recollides i devolucions i resoldre incidències. |

En tots dos increments, els dies d'inici i fi compten com a dies de reserva. Els intervals que comparteixen un dia se solapen. Les proves fixen la data de referència. Una unitat equivalent és del mateix model.

## Històries d'usuari
- **HU-01.** Com a estudiant o docent autoritzat, vull accedir amb el meu compte per poder reservar material.
- **HU-02.** Com a estudiant o docent, vull consultar què hi ha disponible per categoria i dates per reservar el material que necessito.
- **HU-03.** Com a estudiant o docent, vull veure i cancel·lar les meves reserves pendents per gestionar-les.
- **HU-04.** Com a personal responsable, vull publicar unitats i filtrar l'inventari per saber quin material puc prestar.
- **HU-05.** Com a personal responsable, vull registrar recollides i devolucions i detectar retards per saber qui té cada unitat.
- **HU-06.** Com a personal responsable, vull gestionar reparacions i incidències per oferir una alternativa quan la unitat reservada no es pot lliurar.

## Models Mermaid
### Model de dades
```mermaid
classDiagram
    class Compte {
        int id
        string niu
        string correu
        string resum_contrasenya
        string rol
        bool actiu
        date bloqueig_fins
    }
    class ModelMaterial {
        int id
        string nom
        string categoria
    }
    class Unitat {
        int id
        int model_id
        string codi_inventari
        bool publicada
        bool en_reparacio
    }
    class Reserva {
        int id
        int compte_id
        int unitat_id
        date inici
        date fi
        string estat
        string motiu_cancel_lacio
    }
    class Prestec {
        int id
        int reserva_id
        date recollida
        date termini
        date devolucio
    }
    Compte "1" --> "0..*" Reserva : fa
    ModelMaterial "1" --> "0..*" Unitat : agrupa
    Unitat "1" --> "0..*" Reserva : rep
    Reserva "1" --> "0..1" Prestec : genera
```

El NIU, el correu i el codi d'inventari són únics. Les claus foranes són obligatòries. `bloqueig_fins` pot quedar buit i indica el primer dia en què el compte pot tornar a reservar. Una reserva pot estar pendent, recollida, retornada o cancel·lada. La data de devolució queda buida mentre el préstec és obert. El motiu de cancel·lació és obligatori quan el personal cancel·la una reserva per una incidència de recollida.

### Confirmació d'una reserva
```mermaid
sequenceDiagram
    actor Usuari
    participant Web as Flask
    participant BD as SQLite
    Usuari->>Web: Confirma model i interval
    Web->>BD: Inicia la transacció i comprova el compte i la disponibilitat
    BD-->>Web: Estat del compte i unitats disponibles
    alt Compte habilitat i unitat disponible
        Web->>BD: Desa la reserva i confirma la transacció
        BD-->>Web: Identificador de la reserva
        Web-->>Usuari: Mostra la reserva a Les meves reserves
    else Compte bloquejat o cap unitat disponible
        Web->>BD: Tanca la transacció sense desar la reserva
        Web-->>Usuari: Mostra el motiu del rebuig
    end
```

## Requisits funcionals SOPHIST
| ID | Increment | Història | Requisit |
| --- | --- | --- | --- |
| RF-01 | 1 | — | Quan una persona obri l'URL principal, el sistema ha de mostrar la portada d'UABPréstec. |
| RF-02 | 1 | — | Quan s'executi la inicialització, el sistema ha de crear l'esquema SQLite i, si s'activen les dades de demostració, les ha de carregar sense duplicar-les. |
| RF-03 | 1 | HU-01 | Quan el correu i la contrasenya coincideixin amb un compte actiu de la llista autoritzada associat a un NIU, el sistema ha d'iniciar la sessió del compte. |
| RF-04 | 1 | HU-01 | Quan una persona demani accés a una vista protegida, el sistema només l'ha d'obrir si la sessió és activa i el rol té permís per accedir-hi. |
| RF-05 | 1 | HU-02 | Quan una persona seleccioni una categoria i un interval vàlid, el sistema ha de mostrar quantes unitats publicades de cada model estan disponibles durant tot l'interval. |
| RF-06 | 1 | HU-02 | Quan un compte habilitat confirmi una reserva, el sistema ha d'assignar una unitat disponible per a tot l'interval. Si el compte està bloquejat o cap unitat està lliure, el sistema ha de rebutjar la petició. La comprovació i l'assignació han de compartir transacció. |
| RF-07 | 1 | HU-03 | Quan una persona obri «Les meves reserves», el sistema ha de mostrar només les seves reserves, amb el material, les dates, l'estat i el motiu de cancel·lació quan consti. |
| RF-08 | 1 | HU-03 | Quan una persona cancel·li una reserva pròpia pendent de recollida, el sistema l'ha de marcar com a cancel·lada i alliberar-ne l'interval. |
| RF-09 | 2 | HU-04 | Quan el personal publiqui una unitat amb un codi d'inventari nou i un model i categoria vàlids, el sistema l'ha d'afegir a l'inventari i fer-la visible al catàleg. |
| RF-10 | 2 | HU-04 | Quan el personal filtri l'inventari per data i estat, el sistema només ha de mostrar les unitats que hi coincideixin. Els estats són disponible, reservada, en préstec i en reparació. |
| RF-11 | 2 | HU-05 | Quan el personal registri la recollida d'una reserva pendent dins de l'interval reservat i la unitat es pugui lliurar, el sistema ha d'obrir un préstec amb la data de fi de la reserva com a termini i marcar-la com a recollida. Si la data queda fora de l'interval, ha de rebutjar la recollida. |
| RF-12 | 2 | HU-05 | Quan el personal consulti els endarreriments, el sistema ha de mostrar els préstecs oberts amb un termini anterior a la data de referència. |
| RF-13 | 2 | HU-05 | Quan el personal registri una devolució, el sistema ha de tancar el préstec i marcar la reserva com a retornada. Si es registra després del termini, el sistema ha de bloquejar les noves reserves del compte des del dia de la devolució. El compte pot tornar a reservar quan hagin passat set dies naturals. |
| RF-14 | 2 | HU-06 | Mentre una unitat estigui en reparació, el sistema l'ha d'excloure de les noves reserves fins que el personal la torni a activar. |
| RF-15 | 2 | HU-06 | Si una unitat reservada continua en préstec o en reparació en el moment de la recollida, el sistema ha de permetre assignar una unitat equivalent lliure per a l'interval o, si no n'hi ha cap, cancel·lar la reserva amb un motiu visible a «Les meves reserves». |

Les dates de sol·licitud són vàlides si l'inici és avui o posterior i la fi és igual o posterior a l'inici. Una unitat en reparació i una unitat assignada a una reserva activa que se solapa amb l'interval queden excloses de la disponibilitat. Quan coincideixen estats d'inventari, l'ordre de prioritat és reparació, préstec, reserva i disponibilitat.

## Escenaris Gherkin
```gherkin
# language: ca
Característica: Accés, catàleg i reserves

  Escenari: GS-01 Obrir l'aplicació
    Donat que el servidor està en marxa
    Quan una persona obre l'URL principal
    Aleshores veu la portada d'UABPréstec

  Escenari: GS-02 Repetir la inicialització amb dades fictícies
    Donada una base de dades buida
    Quan s'executa dues vegades la inicialització amb dades de demostració
    Aleshores existeix l'esquema i cada registre de demostració apareix un cop

  Esquema de l'escenari: GS-03 Validar un inici de sessió
    Donat un intent d'accés amb <credencials>
    Quan la persona envia el formulari d'accés
    Aleshores <resultat>

    Exemples:
      | credencials | resultat |
      | un compte actiu i contrasenya correcta | s'obre la sessió del compte |
      | un compte actiu i contrasenya errònia  | es rebutja l'accés |
      | un compte inactiu                      | es rebutja l'accés |
      | un correu fora de la llista            | es rebutja l'accés |

  Esquema de l'escenari: GS-04 Aplicar els permisos del rol
    Donada una persona en la situació <sessio>
    Quan demana veure <vista>
    Aleshores <resultat>

    Exemples:
      | sessio | vista | resultat |
      | sense sessió activa | una vista protegida de prova | se li demana que entri |
      | amb sessió d'estudiant o docent | una vista de prova per al seu rol | es mostra la vista |
      | amb sessió d'estudiant o docent | una vista de prova del personal | se li denega l'accés |
      | amb sessió del personal | una vista de prova del personal | es mostra la vista |

  Escenari: GS-05 Calcular disponibilitat per categoria i dates
    Donat que hi ha dos portàtils publicats del mateix model, un d'ells reservat del 17 al 18 de desembre
    I que la data de referència és el 16 de desembre de 2026
    Quan es consulta la categoria de portàtils del 18 al 19 de desembre de 2026
    Aleshores es mostra una unitat disponible d'aquest model

  Escenari: GS-06 Impedir reserves simultànies que se solapen
    Donat que hi ha dos comptes habilitats i una única unitat disponible
    Quan tots dos confirmen una reserva d'aquesta unitat per a intervals solapats
    Aleshores es crea una sola reserva i es rebutja l'altra petició

  Escenari: GS-06B Rebutjar una reserva d'un compte bloquejat
    Donat que el compte té un bloqueig vigent fins al 26 de desembre de 2026
    Quan sol·licita una unitat disponible el 25 de desembre de 2026
    Aleshores es rebutja la petició i no es crea la reserva

  Escenari: GS-07 Consultar les reserves pròpies
    Donat que hi ha una reserva d'una estudiant i una del seu company
    Quan l'estudiant obre «Les meves reserves»
    Aleshores només veu la seva reserva amb el material, les dates i l'estat

  Escenari: GS-08 Cancel·lar una reserva pròpia pendent
    Donada una reserva pròpia pendent de recollida
    Quan la persona titular la cancel·la
    Aleshores la reserva figura com a cancel·lada i s'allibera l'interval

  Escenari: GS-08B Impedir la cancel·lació d'una reserva aliena
    Donada una reserva pendent d'un altre compte
    Quan una persona intenta cancel·lar-la
    Aleshores es rebutja la petició i la reserva continua pendent
```

```gherkin
# language: ca
Característica: Inventari i operacions de préstec

  Escenari: GS-09 Publicar una unitat nova
    Donat un compte del personal i un codi d'inventari nou
    Quan el personal publica la unitat amb un model i una categoria vàlids
    Aleshores la unitat apareix a l'inventari i al catàleg

  Escenari: GS-10 Filtrar l'inventari
    Donat que hi ha una unitat disponible i una altra en reparació el 16 de desembre de 2026
    Quan el personal filtra per a aquella data i per l'estat «En reparació»
    Aleshores només es mostra la unitat en reparació

  Esquema de l'escenari: GS-10B Verificar l'accés a l'inventari
    Donada una persona amb una sessió activa i el rol <rol>
    Quan prova d'obrir l'inventari
    Aleshores <resultat>

    Exemples:
      | rol | resultat |
      | de personal | es mostra l'inventari |
      | d'estudiant | es denega l'accés |
      | de docent | es denega l'accés |

  Esquema de l'escenari: GS-11 Registrar una recollida dins de l'interval
    Donada una reserva pendent del 17 al 18 de desembre de 2026 amb una unitat disponible
    Quan el personal prova de registrar la recollida el dia <dia>
    Aleshores <resultat>

    Exemples:
      | dia | resultat |
      | 16 | es rebutja la recollida i no es crea cap préstec |
      | 17 | la reserva figura com a recollida i el préstec té termini el dia 18 |
      | 18 | la reserva figura com a recollida i el préstec té termini el dia 18 |
      | 19 | es rebutja la recollida i no es crea cap préstec |

  Escenari: GS-12 Consultar préstecs endarrerits
    Donat un préstec obert amb termini el 18 de desembre de 2026
    Quan el personal consulta els endarreriments el dia 19
    Aleshores hi apareix el préstec

  Escenari: GS-13 Registrar una devolució fora de termini
    Donat un préstec amb termini el 18 de desembre de 2026
    Quan el personal registra la devolució el dia 19
    Aleshores es tanca el préstec i la reserva figura com a retornada
    I el compte queda bloquejat per reservar fins al 26 de desembre de 2026
    Quan el compte sol·licita una unitat disponible el dia 26
    Aleshores es pot confirmar la nova reserva

  Escenari: GS-14 Retirar una unitat en reparació i tornar-la a oferir
    Donada una unitat publicada sense reserves solapades
    Quan el personal marca la unitat en reparació
    Aleshores la unitat queda fora de la disponibilitat
    Quan el personal torna a activar la unitat
    Aleshores es pot tornar a reservar

  Esquema de l'escenari: GS-15 Resoldre una incidència de recollida
    Donada una reserva pendent amb una unitat <estat>
    I que hi ha <equivalents> unitats equivalents disponibles per a tot l'interval
    Quan el personal resol la incidència de recollida
    Aleshores <resultat>

    Exemples:
      | estat        | equivalents | resultat |
      | en préstec   | 1 | es reassigna la reserva a la unitat equivalent |
      | en reparació | 1 | es reassigna la reserva a la unitat equivalent |
      | en reparació | 0 | es cancel·la i el motiu apareix a «Les meves reserves» |
```
