
# SPECIFICATIONS.md — UABPréstec
## Abast i increments
UABPréstec és la web de préstec de material. L'estudiantat i el professorat consulten i reserven material universitari.
El personal responsable manté l'inventari i gestiona les recollides, les devolucions i les incidències. Les dades es desen en SQLite.

| Increment | Interfície i resultat |
| --- | --- |
| 1 | Inici de sessió, «Catàleg» i «Les meves reserves». L'estudiantat i el professorat autoritzats poden cercar material, reservar una unitat i cancel·lar les reserves pròpies pendents. La confirmació comprova si el compte està bloquejat. |
| 2 | «Inventari» i «Reserves i préstecs». El personal pot publicar material, filtrar l'inventari, registrar recollides i devolucions, consultar endarreriments i gestionar reparacions i incidències. Les devolucions tardanes activen el bloqueig i les cancel·lacions del personal mostren el motiu a la persona titular. |

En tots dos increments, els dies d'inici i fi compten com a dies de reserva. Els intervals que comparteixen un dia se solapen. La data de referència és el dia actual en què es fa l'operació a l'aplicació i es fixa a les proves. Una unitat equivalent pertany al mateix model.

## Històries d'usuari
- **HU-01.** Com a persona autoritzada, vull accedir amb el meu compte vinculat al NIU i al correu institucional per utilitzar les funcions del meu rol.
- **HU-02.** Com a estudiant o docent, vull consultar què hi ha disponible per categoria i dates per reservar el material que necessito.
- **HU-03.** Com a estudiant o docent, vull consultar les meves reserves i el motiu si el personal me les cancel·la, i poder cancel·lar les que encara tinc pendents.
- **HU-04.** Com a personal responsable, vull publicar unitats i filtrar l'inventari des de l'àrea reservada al meu rol per saber quin material puc prestar.
- **HU-05.** Com a personal responsable, vull registrar recollides i devolucions i detectar retards perquè, si algú retorna material tard, el seu compte quedi temporalment bloquejat per fer noves reserves.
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
        date? bloqueig_fins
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
        string? motiu_cancel_lacio
    }
    class Prestec {
        int id
        int reserva_id
        date recollida
        date termini
        date? devolucio
    }
    Compte "1" --> "0..*" Reserva : fa
    ModelMaterial "1" --> "0..*" Unitat : agrupa
    Unitat "1" --> "0..*" Reserva : rep
    Reserva "1" --> "0..1" Prestec : genera
    note "Els tipus amb ? admeten un valor buit"
```

- Cada `id` és una clau primària. Totes les claus foranes són obligatòries i `Prestec.reserva_id` és únic. També són únics el NIU, el correu (sense distingir majúscules i minúscules), el codi d'inventari i la parella de nom i categoria del model.
- SQLite desa les dates com a text amb format `AAAA-MM-DD`, els booleans com a enters `0` o `1` i els valors buits marcats amb `?` com a `NULL`.
- `rol` admet `estudiant`, `docent` i `personal`. Si hi ha un `bloqueig_fins`, és el primer dia en què el compte pot tornar a reservar.
- `estat` admet `pendent`, `recollida`, `retornada` i `cancellada`. La fi de la reserva ha de ser igual o posterior a l'inici. L'aplicació exigeix un motiu quan el personal cancel·la per una incidència de recollida.
- El termini del préstec és igual o posterior a la recollida. `devolucio` queda buida mentre el préstec és obert i, quan s'omple, ha de ser igual o posterior a la recollida. L'estat d'inventari es calcula a partir de la unitat, les reserves i els préstecs.

### Confirmació d'una reserva
```mermaid
sequenceDiagram
    actor Usuari
    participant Web as Flask
    participant BD as SQLite
    Usuari->>Web: Confirma el model i les dates de reserva
    Web->>Web: Comprova la sessió, el rol i la validesa de l'interval
    alt Accés denegat o interval invàlid
        Web-->>Usuari: Mostra el motiu del rebuig
    else Accés permès i interval vàlid
        Web->>BD: Inicia una transacció d'escriptura
        Web->>BD: Consulta el bloqueig del compte
        BD-->>Web: Primer dia en què es pot tornar a reservar
        alt Bloqueig vigent el dia de la sol·licitud
            Web->>BD: Tanca la transacció sense desar cap reserva
            Web-->>Usuari: Indica el primer dia en què es pot tornar a reservar
        else Compte habilitat per reservar
            Web->>BD: Cerca una unitat disponible durant tot l'interval
            alt Hi ha una unitat disponible
                Web->>BD: Desa la reserva i confirma la transacció
                BD-->>Web: Identificador de la reserva confirmada
                Web-->>Usuari: Mostra la reserva a Les meves reserves
            else Cap unitat disponible
                Web->>BD: Tanca la transacció sense desar cap reserva
                Web-->>Usuari: Informa que no hi ha unitats disponibles
            end
        end
    end
```

## Requisits funcionals SOPHIST
| ID | Increment | Història | Requisit |
| --- | --- | --- | --- |
| RF-01 | 1 | — | Quan una persona obri l'URL principal, el sistema ha de mostrar la portada d'UABPréstec. |
| RF-02 | 1 | — | Quan s'executi la inicialització, el sistema ha de crear les taules que faltin i conservar les dades existents. Si s'activa la demostració, ha de carregar els comptes i el material ficticis de manera repetible, sense duplicar ni sobreescriure registres. Si hi ha un error durant la càrrega, ha d'indicar-lo i revertir la càrrega sencera. |
| RF-03 | 1 | HU-01 | Quan una persona enviï el formulari d'accés, el sistema ha d'obrir la sessió només si el correu i la contrasenya corresponen a un compte actiu de la llista prèvia de persones autoritzades, vinculat a un NIU i a un correu institucional. Si el compte és desconegut o inactiu, o la contrasenya és incorrecta, ha de rebutjar l'accés amb el mateix missatge i sense obrir cap sessió. |
| RF-04 | 1 i 2 | HU-01, HU-04, HU-05, HU-06 | Quan una persona demani una vista o una operació protegida, el sistema ha d'autoritzar la petició només si té una sessió vàlida, el compte és actiu i el rol hi té accés. «Catàleg» i «Les meves reserves» corresponen a estudiants i docents. «Inventari» i «Reserves i préstecs» corresponen al personal. Sense sessió, ha de demanar l'inici de sessió i, amb un rol sense permís, ha de denegar l'accés, també si es fa una petició directa. |
| RF-05 | 1 | HU-02 | Quan una persona consulti el catàleg amb una categoria i un interval vàlid, el sistema ha de mostrar els models amb unitats publicades de la categoria, agrupats per categoria quan es consultin totes, i el nombre d'unitats disponibles per a tot l'interval, inclòs zero. Si falta una data, és impossible, l'inici és anterior a avui o la fi és anterior a l'inici, ha d'indicar l'error sense donar disponibilitat per a l'interval invàlid. |
| RF-06 | 1 | HU-02, HU-05 | Quan una persona confirmi una reserva, el sistema ha de validar l'interval i assignar una sola unitat publicada i disponible per a tots els dies reservats. Dins de la mateixa transacció SQLite ha de comprovar el bloqueig i la disponibilitat, i desar la reserva. Si l'interval és invàlid, el compte està bloquejat el dia de la sol·licitud o cap unitat està lliure, ha de comunicar-ne el motiu i rebutjar la petició sense crear la reserva. |
| RF-07 | 1 i 2 | HU-03 | Quan una persona obri «Les meves reserves», el sistema ha de mostrar només les reserves del seu compte amb el material, les dates i l'estat. Si el personal n'ha cancel·lat una, també ha de mostrar el motiu. |
| RF-08 | 1 | HU-03 | Quan una persona demani cancel·lar una reserva, el sistema ha de marcar-la com a cancel·lada i alliberar-ne l'interval només si és seva i està pendent de recollida. Si pertany a un altre compte o ja no està pendent, ha de rebutjar la petició i mantenir l'estat. |
| RF-09 | 2 | HU-04 | Quan el personal demani publicar una unitat, el sistema ha d'afegir-la a l'inventari i al catàleg si el codi d'inventari és nou i el codi, el nom del model i la categoria no són buits. Si el codi ja existeix o falta una dada obligatòria, ha d'indicar l'error i conservar l'inventari sense canvis. |
| RF-10 | 2 | HU-04 | Quan el personal consulti l'inventari per a una data, el sistema ha de mostrar l'estat de cada unitat segons les regles d'inventari. Amb un filtre d'estat actiu, ha de mostrar només les unitats que hi coincideixin. L'opció «Totes» ha de mostrar totes les unitats. |
| RF-11 | 2 | HU-05 | Quan el personal registri una recollida, el sistema ha d'obrir el préstec amb la data de fi de la reserva com a termini i marcar-la com a recollida si està pendent, el dia és dins de l'interval i la unitat es pot lliurar. Si el dia és fora de l'interval o la reserva ja no està pendent, ha de rebutjar la recollida. Si la recollida es pot fer aquell dia però la unitat continua en préstec o en reparació, ha de permetre resoldre la incidència segons RF-15 abans de registrar cap préstec nou. |
| RF-12 | 2 | HU-05, HU-06 | Quan el personal consulti «Reserves i préstecs», el sistema ha de permetre consultar les reserves pendents de recollida, els préstecs en curs, els endarreriments i les incidències de recollida. En seleccionar «Endarrerits», ha de mostrar només els préstecs oberts amb un termini anterior a la data de referència. Les incidències de recollida són reserves pendents dins del seu interval amb una unitat que continua en préstec o en reparació. |
| RF-13 | 2 | HU-05 | Quan el personal registri la devolució d'un préstec obert, el sistema ha de desar el dia de devolució, tancar el préstec i marcar la reserva com a retornada. Si es retorna després del termini, ha de bloquejar les noves reserves del compte durant set dies naturals a partir del dia de devolució. Si es retorna dins del termini, el bloqueig vigent del compte ha de quedar tal com estava. |
| RF-14 | 2 | HU-06 | Quan el personal marqui una unitat en reparació, el sistema ha d'excloure-la de les noves reserves. Quan el personal la torni a activar, el sistema ha de tornar a tenir-la en compte en calcular la disponibilitat. |
| RF-15 | 2 | HU-03, HU-06 | Si la unitat d'una reserva pendent continua físicament en préstec o està en reparació el dia de la recollida, el sistema ha de permetre al personal reassignar la reserva a una unitat publicada del mateix model i disponible durant tot l'interval. La reserva ha de conservar el compte i les dates i continuar pendent fins que se'n registri la recollida. Si no hi ha cap unitat equivalent lliure, el sistema ha de permetre cancel·lar la reserva amb un motiu obligatori i visible a «Les meves reserves». |

- **Comptes.** L'accés es valida amb les credencials locals de la llista autoritzada. La contrasenya es comprova amb el resum desat. L'aplicació no es connecta al sistema d'autenticació de la UAB. A les bases de demostració i de prova es fan servir NIU i correus ficticis, com els del domini `example.test`.
- **Dates i bloqueig.** El dia de la sol·licitud és la data de referència del moment de confirmar. L'inici i la fi són les dates que es volen reservar. Si el dia de la sol·licitud és anterior a `bloqueig_fins`, es rebutja la reserva encara que les dates reservades siguin posteriors. En una devolució tardana, `bloqueig_fins` es fixa al dia de devolució més set dies naturals i es conserva qualsevol data de bloqueig posterior ja vigent. Per exemple, si es retorna el dia 19, els dies 19 a 25 queden bloquejats i es pot tornar a reservar el 26.
- **Disponibilitat.** Queden excloses les unitats sense publicar, en reparació o assignades a reserves actives (`pendent` o `recollida`) que se solapen amb l'interval. Un préstec obert ocupa la unitat de la recollida al termini, tots dos inclosos. Si el termini ja ha passat i encara no consta la devolució, la unitat continua ocupada i queda exclosa de totes les noves reserves fins que es retorni. En comprovar una substitució s'avalua l'interval original de la reserva.
- **Inventari.** Si coincideixen diversos estats per a la data consultada, la prioritat és «En reparació», «En préstec», «Reservada» i «Publicada i disponible». Es considera en préstec una unitat amb préstec obert si la data consultada és dins del préstec o posterior al termini d'un préstec que ja està endarrerit. Es considera reservada si la data pertany a una reserva activa. Si no s'aplica cap dels tres primers estats, la unitat només és disponible si està publicada. Les unitats sense publicar es poden identificar a «Totes».

## Escenaris Gherkin
```gherkin
# language: ca
Característica: Accés, catàleg i reserves

  @RF-01
  Escenari: GS-01 Obrir l'aplicació
    Donat que el servidor està en marxa
    Quan una persona obre l'URL principal
    Aleshores veu la portada d'UABPréstec

  @RF-02
  Esquema de l'escenari: GS-02 Inicialitzar la base preservant les dades existents
    Donada una base de dades temporal <estat_inicial>
    Quan s'executa la inicialització <mode>
    Aleshores <resultat>

    Exemples:
      | estat_inicial | mode | resultat |
      | buida | dues vegades sense demostració | existeixen les cinc taules i són buides |
      | buida | dues vegades amb demostració | hi ha comptes i material ficticis i cada registre de demostració apareix un sol cop |
      | amb dades pròpies i una unitat de demostració que s'ha deixat de publicar | amb demostració | les dades pròpies i l'estat de la unitat es conserven i la demostració no es duplica |
      | amb un correu de demostració assignat a un altre NIU | amb demostració | s'informa del conflicte i la base conserva només les dades que tenia abans |

  @RF-03
  Esquema de l'escenari: GS-03 Validar un inici de sessió
    Donada una llista local de prova amb comptes autoritzats vinculats al NIU i al correu, inclòs un compte de demostració
    I un intent d'accés amb <credencials>
    Quan la persona envia el formulari d'accés
    Aleshores <resultat>

    Exemples:
      | credencials | resultat |
      | el correu institucional d'un compte actiu i la contrasenya correcta | s'obre la sessió del compte |
      | el correu fictici d'un compte actiu de demostració i la contrasenya correcta | s'obre la sessió del compte de demostració |
      | el correu d'un compte actiu i una contrasenya errònia | es mostra «No s'ha pogut iniciar la sessió» i no s'obre cap sessió |
      | el correu d'un compte inactiu i la contrasenya correcta | es mostra «No s'ha pogut iniciar la sessió» i no s'obre cap sessió |
      | un correu institucional fora de la llista | es mostra «No s'ha pogut iniciar la sessió» i no s'obre cap sessió |

  @RF-04
  Esquema de l'escenari: GS-04 Aplicar els permisos del rol
    Donada una persona en la situació <sessio>
    Quan demana directament <accio>
    Aleshores <resultat>

    Exemples:
      | sessio | accio | resultat |
      | sense sessió | obrir «Catàleg» | se li demana que iniciï la sessió |
      | amb una sessió oberta i el compte desactivat | obrir «Les meves reserves» | se li demana que iniciï la sessió |
      | amb sessió d'estudiant | obrir «Catàleg» | es mostra el catàleg |
      | amb sessió de docent | obrir «Les meves reserves» | es mostren les reserves pròpies |
      | amb sessió d'estudiant | obrir «Reserves i préstecs» | se li denega l'accés |
      | amb sessió de docent | registrar una devolució | se li denega l'accés i el préstec continua obert |
      | amb sessió del personal | obrir «Reserves i préstecs» | es mostra la vista de gestió |
      | amb sessió del personal | confirmar una reserva d'usuari | se li denega l'accés i no es crea la reserva |

  @RF-05
  Esquema de l'escenari: GS-05 Calcular disponibilitat per categoria i dates
    Donada la data de referència del 19 de desembre de 2026
    I dos portàtils publicats del mateix model, un reservat del 20 al 21 de desembre i l'altre en reparació
    I un tercer portàtil del mateix model sense publicar i un projector publicat i lliure
    I un model de tauleta amb una única unitat sense publicar
    I una càmera publicada amb el préstec encara obert i amb termini el 18 de desembre
    Quan es consulta <categoria> amb inici <inici> i fi <fi>
    Aleshores <resultat>

    Exemples:
      | categoria | inici | fi | resultat |
      | portàtils | 2026-12-21 | 2026-12-22 | només es mostra el model de portàtil amb zero unitats disponibles |
      | portàtils | 2026-12-22 | 2026-12-22 | només es mostra el model de portàtil amb una unitat disponible |
      | càmeres | 2026-12-27 | 2026-12-28 | es mostra el model de càmera amb zero unitats disponibles |
      | totes les categories | 2026-12-19 | 2026-12-19 | es mostren portàtils, projectors i càmeres agrupats per categoria, amb una, una i zero unitats disponibles |
      | portàtils | sense data | 2026-12-19 | s'indica l'error i no es mostra disponibilitat |
      | portàtils | 2026-12-19 | 2026-12-32 | s'indica l'error i no es mostra disponibilitat |
      | portàtils | 2026-12-18 | 2026-12-19 | s'indica l'error i no es mostra disponibilitat |
      | portàtils | 2026-12-20 | 2026-12-19 | s'indica l'error i no es mostra disponibilitat |

  @RF-06
  Esquema de l'escenari: GS-06 Impedir reserves simultànies que se solapen
    Donat que el 19 de desembre de 2026 dos comptes habilitats consulten un model amb una única unitat lliure
    Quan tots dos envien alhora la confirmació del model per als intervals <primer> i <segon>
    Aleshores <resultat>

    Exemples:
      | primer | segon | resultat |
      | del 20 al 21 de desembre de 2026 | del 20 al 21 de desembre de 2026 | es confirma una sola reserva i l'altra petició es rebutja per manca d'unitats |
      | del 20 al 21 de desembre de 2026 | del 21 al 22 de desembre de 2026 | es confirma una sola reserva i l'altra petició es rebutja per manca d'unitats |
      | del 20 al 21 de desembre de 2026 | del 22 al 23 de desembre de 2026 | es confirmen dues reserves per a la mateixa unitat |
      | del 20 al 21 de desembre de 2026 | del 23 al 22 de desembre de 2026 | es confirma la primera reserva i l'altra petició es rebutja per dates invàlides |

  @RF-06
  Esquema de l'escenari: GS-06B Comprovar el bloqueig el dia de la sol·licitud
    Donat un compte actiu amb bloqueig_fins igual a 2026-12-26 i un model amb una unitat lliure
    Quan el compte envia una confirmació el <dia_sollicitud> per a l'interval <interval>
    Aleshores <resultat>

    Exemples:
      | dia_sollicitud | interval | resultat |
      | 2026-12-25 | del 25 al 25 de desembre de 2026 | s'indica que pot tornar a reservar el 26 i no es crea cap reserva |
      | 2026-12-25 | del 27 al 28 de desembre de 2026 | s'indica que pot tornar a reservar el 26 i no es crea cap reserva |
      | 2026-12-26 | del 27 al 28 de desembre de 2026 | es confirma la reserva |

  @RF-07
  Escenari: GS-07 Consultar les reserves pròpies
    Donat que una estudiant té una reserva pendent i una que el personal ha cancel·lat amb el motiu «Material en reparació»
    I que un altre compte també té una reserva
    Quan l'estudiant obre «Les meves reserves»
    Aleshores només veu les seves dues reserves amb el material, les dates i l'estat
    I veu «Material en reparació» al costat de la reserva cancel·lada

  @RF-08
  Escenari: GS-08 Cancel·lar una reserva pròpia pendent
    Donada una reserva pròpia pendent del 20 al 21 de desembre de 2026 que ocupa l'única unitat publicada i en servei del model
    I que la data de referència és el 19 de desembre de 2026
    Quan la persona titular la cancel·la
    Aleshores la reserva continua a «Les meves reserves» amb l'estat «Cancel·lada»
    I el catàleg torna a mostrar una unitat disponible d'aquest model del 20 al 21

  @RF-08
  Esquema de l'escenari: GS-08B Impedir cancel·lacions alienes o de reserves que ja no estan pendents
    Donada una reserva amb estat <estat> que pertany a <titular>
    Quan una persona intenta cancel·lar-la amb una petició directa
    Aleshores es rebutja la petició i l'estat de la reserva continua sent <estat>

    Exemples:
      | estat | titular |
      | pendent | un altre compte |
      | recollida | el seu compte |
      | retornada | el seu compte |
      | cancel·lada | el seu compte |
```

```gherkin
# language: ca
Característica: Inventari i operacions de préstec

  @RF-09
  Esquema de l'escenari: GS-09 Publicar una unitat nova
    Donat un compte del personal i una unitat amb codi CAM-01 a l'inventari
    Quan el personal intenta publicar una unitat amb codi <codi>, model <model> i categoria <categoria>
    Aleshores <resultat>

    Exemples:
      | codi | model | categoria | resultat |
      | CAM-02 | Compacta | Càmeres | la unitat s'afegeix a l'inventari i compta com a disponible al catàleg |
      | CAM-01 | Compacta | Càmeres | s'indica que el codi ja existeix i l'inventari queda igual |
      | buit | Compacta | Càmeres | s'indica que falta el codi i l'inventari queda igual |
      | CAM-02 | buit | Càmeres | s'indica que falta el model i l'inventari queda igual |
      | CAM-02 | Compacta | buida | s'indica que falta la categoria i l'inventari queda igual |

  @RF-10
  Esquema de l'escenari: GS-10 Filtrar l'inventari i aplicar la prioritat dels estats
    Donada la data de referència del 19 de desembre de 2026
    I una unitat U1 publicada i lliure, i una U2 publicada i reservada només el 20 de desembre
    I una unitat U3 en préstec des del 17 amb termini el 18 i amb una reserva per al dia 20
    I una unitat U4 també en préstec i reservada en les mateixes dates, però marcada en reparació
    I una unitat U5 sense publicar i sense reserves ni préstecs
    Quan el personal filtra l'inventari per al <dia> de desembre de 2026 i selecciona <filtre>
    Aleshores es mostren <unitats>

    Exemples:
      | dia | filtre | unitats |
      | 20 | «Totes» | U1, U2, U3, U4 i U5, amb U5 identificada com a unitat sense publicar |
      | 20 | «Publicada i disponible» | només U1 |
      | 19 | «Publicada i disponible» | només U1 i U2 |
      | 20 | «Reservada» | només U2 |
      | 20 | «En préstec» | només U3 |
      | 20 | «En reparació» | només U4 |

  @RF-04
  Esquema de l'escenari: GS-10B Verificar l'accés a l'inventari
    Donada una persona amb una sessió activa i el rol <rol>
    Quan prova d'obrir l'inventari
    Aleshores <resultat>

    Exemples:
      | rol | resultat |
      | de personal | es mostra l'inventari |
      | d'estudiant | es denega l'accés |
      | de docent | es denega l'accés |

  @RF-11
  Esquema de l'escenari: GS-11 Registrar una recollida dins de l'interval
    Donada una reserva <estat> del 17 al 18 de desembre de 2026 amb una unitat <unitat>
    Quan el personal prova de registrar la recollida el dia <dia>
    Aleshores <resultat>

    Exemples:
      | estat | unitat | dia | resultat |
      | pendent | que es pot lliurar | 16 | es rebutja la recollida, la reserva continua pendent i no es crea cap préstec |
      | pendent | que es pot lliurar | 17 | la reserva figura com a recollida i s'obre un préstec amb termini el dia 18 |
      | pendent | que es pot lliurar | 18 | la reserva figura com a recollida i s'obre un préstec amb termini el dia 18 |
      | pendent | que es pot lliurar | 19 | es rebutja la recollida, la reserva continua pendent i no es crea cap préstec |
      | recollida | amb el préstec obert per a la mateixa reserva | 18 | es rebutja la recollida i no es crea un segon préstec |
      | pendent | que continua en préstec per a una altra reserva | 17 | s'indica que cal resoldre la incidència i no s'obre cap préstec nou |
      | pendent | en reparació | 17 | s'indica que cal resoldre la incidència i no s'obre cap préstec nou |

  @RF-12
  Esquema de l'escenari: GS-12 Consultar préstecs endarrerits
    Donada la data de referència del 19 de desembre de 2026
    I tres préstecs oberts P1, P2 i P3, amb termini el 18, el 19 i el 20 de desembre, respectivament
    I un préstec P4 amb termini el 17 de desembre que ja s'ha retornat
    I dues reserves pendents del 19 al 20 de desembre, R1 amb una unitat que es pot lliurar i R2 amb una unitat en reparació
    Quan el personal consulta <vista> a «Reserves i préstecs»
    Aleshores <resultat>

    Exemples:
      | vista | resultat |
      | els préstecs endarrerits | només s'hi mostra P1 |
      | els préstecs en curs | s'hi mostren P1, P2 i P3, però no P4 |
      | les reserves pendents de recollida | s'hi mostren R1 i R2 |
      | les incidències de recollida | només s'hi mostra R2 |

  @RF-13
  Esquema de l'escenari: GS-13 Registrar devolucions i comprovar el límit del bloqueig
    Donat un préstec obert recollit el 16 de desembre de 2026, amb termini el 18 i un compte <bloqueig_previ>
    I que la unitat està publicada, fora de reparació i sense reserves posteriors
    Quan el personal registra la devolució el <dia_devolucio> de desembre de 2026
    Aleshores es desa aquesta data, es tanca el préstec i la reserva figura com a retornada
    I el bloqueig del compte queda <bloqueig_resultant>
    Quan el compte intenta reservar el <dia_sollicitud> de desembre de 2026 la unitat retornada per al 30 de desembre
    Aleshores <resultat>

    Exemples:
      | bloqueig_previ | dia_devolucio | bloqueig_resultant | dia_sollicitud | resultat |
      | sense bloqueig | 17 | buit | 17 | es confirma la reserva |
      | sense bloqueig | 18 | buit | 18 | es confirma la reserva |
      | amb bloqueig fins al 26 | 18 | fixat al 26 | 18 | es rebutja la petició |
      | sense bloqueig | 19 | fixat al 26 | 19 | es rebutja la petició |
      | sense bloqueig | 19 | fixat al 26 | 25 | es rebutja la petició |
      | sense bloqueig | 19 | fixat al 26 | 26 | es confirma la reserva |
      | amb bloqueig fins al 28 | 19 | fixat al 28 | 26 | es rebutja la petició |

  @RF-14
  Escenari: GS-14 Retirar una unitat en reparació i tornar-la a oferir
    Donada l'única unitat publicada i lliure d'un model per a l'interval consultat
    Quan el personal marca la unitat en reparació
    Aleshores es mostra com a «En reparació» a l'inventari i el catàleg mostra zero unitats disponibles del model
    Quan el personal torna a activar la unitat
    Aleshores es mostra com a «Publicada i disponible» a l'inventari i es pot tornar a reservar

  @RF-15
  Esquema de l'escenari: GS-15 Resoldre una incidència de recollida
    Donada una reserva pendent del 20 al 21 de desembre de 2026 amb la unitat original <estat>
    I una unitat publicada d'un altre model que és lliure durant tot l'interval
    I una altra unitat publicada del mateix model que <equivalent>
    Quan el personal intenta <accio> en el moment de la recollida, el 20 de desembre de 2026
    Aleshores <resultat>

    Exemples:
      | estat | equivalent | accio | resultat |
      | en préstec amb termini vençut i sense devolució | és lliure els dies 20 i 21 | reassignar la reserva | la reserva pendent passa a aquesta unitat i conserva les dates i el compte |
      | en reparació | és lliure els dies 20 i 21 | reassignar la reserva | la reserva pendent passa a aquesta unitat i conserva les dates i el compte |
      | en préstec amb termini vençut i sense devolució | està reservada el dia 21 | cancel·lar amb el motiu «Material encara en préstec» | la reserva queda cancel·lada i el motiu és visible a «Les meves reserves» |
      | en reparació | està reservada el dia 21 | cancel·lar amb el motiu «Material en reparació» | la reserva queda cancel·lada i el motiu és visible a «Les meves reserves» |
      | en reparació | està reservada el dia 21 | cancel·lar amb el motiu buit | es rebutja la cancel·lació i la reserva continua pendent |
```
