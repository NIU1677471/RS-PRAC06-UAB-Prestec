CREATE TABLE IF NOT EXISTS compte (
    id INTEGER PRIMARY KEY,
    niu TEXT NOT NULL UNIQUE,
    correu TEXT NOT NULL COLLATE NOCASE UNIQUE,
    resum_contrasenya TEXT NOT NULL,
    rol TEXT NOT NULL CHECK (rol IN ('estudiant', 'docent', 'personal')),
    actiu INTEGER NOT NULL DEFAULT 1 CHECK (actiu IN (0, 1)),
    bloqueig_fins TEXT CHECK (date(bloqueig_fins, '+0 days') IS bloqueig_fins)
);

CREATE TABLE IF NOT EXISTS model_material (
    id INTEGER PRIMARY KEY,
    nom TEXT NOT NULL,
    categoria TEXT NOT NULL,
    UNIQUE (nom, categoria)
);

CREATE TABLE IF NOT EXISTS unitat (
    id INTEGER PRIMARY KEY,
    model_id INTEGER NOT NULL REFERENCES model_material (id),
    codi_inventari TEXT NOT NULL UNIQUE,
    publicada INTEGER NOT NULL DEFAULT 0 CHECK (publicada IN (0, 1)),
    en_reparacio INTEGER NOT NULL DEFAULT 0 CHECK (en_reparacio IN (0, 1))
);

CREATE TABLE IF NOT EXISTS reserva (
    id INTEGER PRIMARY KEY,
    compte_id INTEGER NOT NULL REFERENCES compte (id),
    unitat_id INTEGER NOT NULL REFERENCES unitat (id),
    inici TEXT NOT NULL CHECK (date(inici, '+0 days') IS inici),
    fi TEXT NOT NULL CHECK (date(fi, '+0 days') IS fi),
    estat TEXT NOT NULL DEFAULT 'pendent'
        CHECK (estat IN ('pendent', 'recollida', 'retornada', 'cancellada')),
    motiu_cancel_lacio TEXT,
    CHECK (fi >= inici)
);

CREATE TABLE IF NOT EXISTS prestec (
    id INTEGER PRIMARY KEY,
    reserva_id INTEGER NOT NULL UNIQUE REFERENCES reserva (id),
    recollida TEXT NOT NULL CHECK (date(recollida, '+0 days') IS recollida),
    termini TEXT NOT NULL CHECK (date(termini, '+0 days') IS termini),
    devolucio TEXT CHECK (date(devolucio, '+0 days') IS devolucio),
    CHECK (termini >= recollida),
    CHECK (devolucio IS NULL OR devolucio >= recollida)
);
