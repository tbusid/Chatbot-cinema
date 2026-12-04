-- =============================================================
-- 02_donnees.sql : données simulées du cinéma Le Lumière
-- Les films sont fictifs (le LLM ne peut pas les connaître).
-- =============================================================

INSERT INTO films (titre, genre, realisateur, duree_min, classification, note_presse) VALUES
    ('Les Ombres du Vieux-Port',      'Thriller',        'Claire Mazet',  118, '-12',          4.0),
    ('Orbite Zéro',                   'Science-fiction', 'Hugo Lenoir',   142, 'Tous publics', 4.5),
    ('La Recette de Mamie Rose',      'Comédie',         'Samia Benali',   96, 'Tous publics', 3.5),
    ('Pixel et le Dragon de Verre',   'Animation',       'Tom Garnier',    88, 'Tous publics', 4.0),
    ('Le Dernier Hiver',              'Drame',           'Inès Duval',    127, 'Tous publics', 4.5),
    ('Nuit Blanche à l''Hôtel Morel', 'Horreur',         'Victor Kahn',   101, '-16',          3.0),
    ('Vitesse Max',                   'Action',          'Marco Rossi',   115, '-12',          3.0),
    ('Calanques, l''eau et la pierre','Documentaire',    'Léa Fontaine',   79, 'Tous publics', 4.0),
    ('Deux Billets pour Lisbonne',    'Romance',         'Julien Arnaud', 104, 'Tous publics', 3.5),
    ('Le Procès Delcourt',            'Drame',           'Nadia Haddad',  134, 'Tous publics', 4.5),
    ('Mission Banquise',              'Animation',       'Paul Lemaire',   92, 'Tous publics', 3.5),
    ('Code Rouge',                    'Thriller',        'Sarah Klein',   110, '-16',          4.0);

INSERT INTO salles (nom, type_salle, capacite, accessible_pmr) VALUES
    ('Lumière',  'IMAX',     320, TRUE),
    ('Méliès',   'Standard', 180, TRUE),
    ('Varda',    'Standard', 120, TRUE),
    ('Pagnol',   '4DX',       90, TRUE),
    ('Truffaut', 'Standard',  60, FALSE);

-- -------------------------------------------------------------
-- Séances : générées pour les 30 jours qui suivent la création de la base.
--   * 4 horaires par salle : 11h00 (week-end uniquement), 14h00, 17h30, 20h45
--   * prix : 7,50 € le matin, 11,50 € sinon, + 3 € en IMAX, + 5 € en 4DX
--     (mêmes règles que dans le document tarifs_et_reductions.md)
--   * places restantes : tirées au hasard (graine fixe => toujours les mêmes)
-- -------------------------------------------------------------

SELECT setseed(0.42);

INSERT INTO seances (film_id, salle_id, date_heure, langue, prix, places_restantes)
SELECT
    p.film_id,
    p.salle_id,
    p.jour + p.heure,
    CASE
        WHEN p.film_id IN (2, 9) AND p.creneau = 4 THEN 'VOST'
        WHEN p.film_id = 5       AND p.creneau = 2 THEN 'VFST'
        ELSE 'VF'
    END,
    CASE WHEN p.creneau = 1 THEN 7.50 ELSE 11.50 END
        + CASE p.type_salle WHEN 'IMAX' THEN 3.00 WHEN '4DX' THEN 5.00 ELSE 0 END,
    FLOOR(random() * (p.capacite + 1))::INTEGER
FROM (
    SELECT
        CURRENT_DATE + j                    AS jour,
        h.creneau,
        h.heure,
        s.id                                AS salle_id,
        s.type_salle,
        s.capacite,
        ((j * 7 + s.id * 3 + h.creneau) % 12) + 1 AS film_id  -- rotation des 12 films
    FROM generate_series(0, 29) AS j
    CROSS JOIN salles AS s
    CROSS JOIN (VALUES
        (1, TIME '11:00'),
        (2, TIME '14:00'),
        (3, TIME '17:30'),
        (4, TIME '20:45')
    ) AS h (creneau, heure)
    -- la séance de 11h n'existe que le samedi (6) et le dimanche (7)
    WHERE h.creneau > 1 OR EXTRACT(ISODOW FROM CURRENT_DATE + j) >= 6
) AS p;
