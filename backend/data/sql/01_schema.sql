-- =============================================================
-- 01_schema.sql : création des tables
-- Exécuté automatiquement au premier démarrage du conteneur PostgreSQL
-- (dossier /docker-entrypoint-initdb.d/).
-- =============================================================

-- Extension pgvector : permet de stocker les embeddings du RAG dans PostgreSQL
CREATE EXTENSION IF NOT EXISTS vector;
-- Extension unaccent : recherche sans accents ("orbite zero" trouve "Orbite Zéro")
CREATE EXTENSION IF NOT EXISTS unaccent;

-- -------------------------------------------------------------
-- Données métier (interrogées par les tools)
-- -------------------------------------------------------------

CREATE TABLE films (
    id              SERIAL PRIMARY KEY,
    titre           VARCHAR(200) NOT NULL UNIQUE,
    genre           VARCHAR(50)  NOT NULL,
    realisateur     VARCHAR(100) NOT NULL,
    duree_min       INTEGER      NOT NULL CHECK (duree_min > 0),
    classification  VARCHAR(50)  NOT NULL,   -- 'Tous publics', '-12', '-16'
    note_presse     NUMERIC(2,1) CHECK (note_presse BETWEEN 0 AND 5)
);

CREATE TABLE salles (
    id              SERIAL PRIMARY KEY,
    nom             VARCHAR(50) NOT NULL UNIQUE,
    type_salle      VARCHAR(20) NOT NULL,    -- 'Standard', 'IMAX', '4DX'
    capacite        INTEGER     NOT NULL CHECK (capacite > 0),
    accessible_pmr  BOOLEAN     NOT NULL     -- accessible en fauteuil roulant
);

CREATE TABLE seances (
    id                SERIAL PRIMARY KEY,
    film_id           INTEGER      NOT NULL REFERENCES films(id),
    salle_id          INTEGER      NOT NULL REFERENCES salles(id),
    date_heure        TIMESTAMP    NOT NULL,
    langue            VARCHAR(10)  NOT NULL, -- 'VF', 'VOST', 'VFST'
    prix              NUMERIC(5,2) NOT NULL, -- tarif plein en euros
    places_restantes  INTEGER      NOT NULL CHECK (places_restantes >= 0),
    UNIQUE (salle_id, date_heure)            -- une salle = une séance à la fois
);

CREATE INDEX idx_seances_date ON seances (date_heure);
CREATE INDEX idx_seances_film ON seances (film_id);

-- -------------------------------------------------------------
-- Historique des conversations (une conversation = plusieurs messages)
-- -------------------------------------------------------------

CREATE TABLE conversations (
    id          SERIAL PRIMARY KEY,
    user_id     VARCHAR(50)  NOT NULL,
    titre       VARCHAR(200) NOT NULL DEFAULT 'Nouvelle conversation',
    created_at  TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMP    NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_conversations_user ON conversations (user_id);

CREATE TABLE messages (
    id               SERIAL PRIMARY KEY,
    conversation_id  INTEGER     NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role             VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant')),
    content          TEXT        NOT NULL,
    created_at       TIMESTAMP   NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_messages_conversation ON messages (conversation_id);

-- -------------------------------------------------------------
-- RAG : morceaux (chunks) de documents + leur embedding
-- nomic-embed-text produit des vecteurs de dimension 768
-- -------------------------------------------------------------

CREATE TABLE chunks (
    id         SERIAL PRIMARY KEY,
    source     VARCHAR(200) NOT NULL,   -- nom du fichier d'origine
    titre      VARCHAR(200),            -- titre de la section
    contenu    TEXT         NOT NULL,
    embedding  vector(768)  NOT NULL
);
