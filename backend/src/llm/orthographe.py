"""Correction des fautes de frappe dans les questions (« commedie » -> « comédie »).

Principe simple et explicable :
1. Expressions courantes mal écrites : « se soir » -> « ce soir ».
2. Synonymes de genres : « policier », « polar », « crime »... -> « thriller ».
3. Mots proches du vocabulaire du cinéma (genres, titres, mots du domaine) :
   on compare chaque mot, sans accents, au vocabulaire avec difflib
   (similarité >= 0,8). Seuls les mots du domaine peuvent servir de
   correction : un mot français correct comme « regarder » n'est pas modifié.
"""

import re
import unicodedata
from difflib import get_close_matches
from functools import lru_cache

from src import config

SIMILARITE_MIN = 0.8

# Expressions fréquentes mal orthographiées (comparées sans accents, en minuscules)
EXPRESSIONS = {
    "se soir": "ce soir",
    "ce soire": "ce soir",
    "aujourdhui": "aujourd'hui",
    "aujourd hui": "aujourd'hui",
    "apres demain": "après-demain",
}

# Synonymes -> genre utilisé dans la base
SYNONYMES = {
    "policier": "thriller", "polar": "thriller", "crime": "thriller", "crim": "thriller",
    "criminel": "thriller", "suspense": "thriller", "enquete": "thriller",
    "comique": "comédie", "drole": "comédie", "rigolo": "comédie",
    "dessin anime": "animation", "dessins animes": "animation",
    "epouvante": "horreur", "peur": "horreur",
    "amour": "romance", "romantique": "romance",
    "sf": "science-fiction", "espace": "science-fiction",
    "docu": "documentaire",
}

# Mots du domaine qui peuvent servir de correction
MOTS_DU_DOMAINE = [
    "action", "animation", "comédie", "documentaire", "drame", "horreur", "romance",
    "science-fiction", "thriller", "film", "films", "séance", "séances", "horaire",
    "horaires", "soir", "demain", "matin", "week-end", "samedi", "dimanche", "lundi",
    "mardi", "mercredi", "jeudi", "vendredi", "tarif", "tarifs", "prix", "réduction",
    "réductions", "étudiant", "étudiants", "enfant", "enfants", "place", "places",
    "billet", "billets", "rembourser", "remboursement", "abonnement", "fidélité",
    "parking", "salle", "salles", "affiche", "réalisateur", "acteurs", "critique",
    "résumé", "histoire", "cinéma", "chien", "animaux", "accessible", "fauteuil",
    "confiserie", "lunettes", "réserver", "réservation", "imax", "version", "sous-titres",
]


def sans_accents(texte: str) -> str:
    """Minuscules sans accents : « Comédie » -> « comedie »."""
    texte = unicodedata.normalize("NFD", texte.lower())
    return "".join(c for c in texte if unicodedata.category(c) != "Mn")


@lru_cache(maxsize=1)
def vocabulaire() -> dict[str, str]:
    """{mot sans accents: mot correct} : mots du domaine + mots des titres de films."""
    mots = list(MOTS_DU_DOMAINE)
    fiches = config.DOCUMENTS_DIR / "fiches_films.md"
    if fiches.exists():
        for titre in re.findall(r"^## (.+)$", fiches.read_text(encoding="utf-8"), re.MULTILINE):
            mots += [m for m in re.findall(r"[\wÀ-ÿ-]+", titre) if len(m) >= 4]
    return {sans_accents(mot): mot.lower() for mot in mots}


def corriger(question: str) -> tuple[str, list[tuple[str, str]]]:
    """Renvoie (question corrigée, [(mot d'origine, correction), ...])."""
    corrections = []
    texte = question

    # 1. Expressions
    for faute, correct in EXPRESSIONS.items():
        motif = re.compile(rf"\b{re.escape(faute)}\b", re.IGNORECASE)
        if motif.search(sans_accents(texte)) and correct not in texte.lower():
            texte_sans = sans_accents(texte)
            debut = motif.search(texte_sans).start()
            origine = texte[debut:debut + len(faute)]
            texte = texte[:debut] + correct + texte[debut + len(faute):]
            corrections.append((origine, correct))

    # 2. Synonymes (expressions de deux mots d'abord)
    for synonyme, genre in sorted(SYNONYMES.items(), key=lambda s: -len(s[0])):
        motif = re.compile(rf"\b{re.escape(synonyme)}\b")
        trouve = motif.search(sans_accents(texte))
        if trouve:
            origine = texte[trouve.start():trouve.end()]
            texte = texte[:trouve.start()] + genre + texte[trouve.end():]
            corrections.append((origine, genre))

    # 3. Fautes de frappe : mots proches du vocabulaire du cinéma
    vocab = vocabulaire()

    def remplacer(trouve: re.Match) -> str:
        """Remplace un mot par le mot du domaine le plus proche, s'il y en a un."""
        mot = trouve.group(0)
        cle = sans_accents(mot)
        if len(cle) < 4 or cle in vocab:
            return mot
        proche = get_close_matches(cle, vocab.keys(), n=1, cutoff=SIMILARITE_MIN)
        if not proche:
            return mot
        correction = vocab[proche[0]]
        corrections.append((mot, correction))
        return correction

    texte = re.sub(r"[A-Za-zÀ-ÿ]+(?:-[A-Za-zÀ-ÿ]+)?", remplacer, texte)
    return texte, corrections
