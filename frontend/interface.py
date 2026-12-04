"""Apparence de l'interface : feuille de style et morceaux de HTML.

Séparé de app.py pour que la logique (appels à l'API, historique) reste
lisible. Style inspiré des plateformes de streaming : fond sombre, accent
rouge, rangée d'affiches qui défile horizontalement.
"""

from html import escape
from pathlib import Path

from affiches import image_affiche

ROUGE = "#E50914"

# Couleurs et icône de chaque genre, pour dessiner les affiches (les films sont fictifs :
# il n'y a pas de vraies images, les affiches sont générées en CSS)
GENRES = {
    "Science-fiction": ("#1E3C72", "#2A5298", "🚀"),
    "Thriller": ("#232526", "#5B5F66", "🕵️"),
    "Comédie": ("#F7971E", "#C9772B", "😂"),
    "Animation": ("#8E2DE2", "#4A00E0", "🐉"),
    "Drame": ("#614385", "#516395", "🎭"),
    "Horreur": ("#2B0000", "#8B0000", "👻"),
    "Action": ("#CB2D3E", "#7A1020", "🏎️"),
    "Documentaire": ("#134E5E", "#4C8C6A", "🌊"),
    "Romance": ("#D76D77", "#7B3F61", "💕"),
}
GENRE_PAR_DEFAUT = ("#333333", "#555555", "🎬")

# La feuille de style est dans style.css (plus lisible qu'une longue chaîne Python)
CSS = "<style>" + (Path(__file__).parent / "style.css").read_text(encoding="utf-8") + "</style>"


def barre_du_haut(user_id: str | None) -> str:
    """Logo à gauche, profil connecté à droite."""
    profil = ""
    if user_id:
        profil = (f'<div class="profil">{escape(user_id)}'
                  f'<div class="avatar">{escape(user_id[0].upper())}</div></div>')
    return f'<div class="barre"><div class="logo">CinéBot</div>{profil}</div>'


def banniere() -> str:
    """Bannière d'accueil (HTML)."""
    return """
<div class="hero">
  <span class="hero-etiquette">CINÉMA LE LUMIÈRE · MARSEILLE</span>
  <h1>Ton prochain film commence ici.</h1>
  <p>Demande à CinéBot les séances, les tarifs, l'histoire d'un film ou les infos pratiques.</p>
</div>"""


def _duree(minutes: int) -> str:
    return f"{minutes // 60} h {minutes % 60:02d}"


def rangee_affiches(films: list[dict]) -> str:
    """Rangée d'affiches générées en CSS (dégradé + icône selon le genre)."""
    cartes = []
    for film in films:
        couleur1, couleur2, icone = GENRES.get(film["genre"], GENRE_PAR_DEFAUT)
        image = image_affiche(film["titre"])
        # Illustration dessinée pour le film si elle existe, sinon l'icône du genre
        visuel = (f'<img class="affiche-img" src="{image}" alt="">' if image
                  else f'<div class="affiche-icone">{icone}</div>')
        note = f"{film['note_presse']:.1f}".replace(".", ",")
        cartes.append(f"""
<div class="affiche" style="background: linear-gradient(160deg, {couleur1}, {couleur2});">
  {visuel}
  <div class="affiche-bas">
    <div class="affiche-titre">{escape(film['titre'])}</div>
    <div class="affiche-infos">{escape(film['genre'])} · {_duree(film['duree_min'])}</div>
    <div class="badges"><span class="badge">★ {note}</span>
      <span class="badge age">{escape(film['classification'])}</span></div>
  </div>
</div>""")
    return ('<div class="titre-rangee">À l\'affiche cette semaine</div>'
            f'<div class="rangee">{"".join(cartes)}</div>')


def lignes_trace(trace: list[dict], usage: dict) -> list[str]:
    """Met la trace de la boucle d'agent en forme, une ligne Markdown par étape."""
    lignes = []
    for etape in trace:
        nature = etape["etape"]
        if nature == "orthographe":
            lignes.append(f"🔤 **Correction des fautes** : {', '.join(etape['corrections'])}")
        elif nature == "recherche":
            lignes.append(f"🔎 **Recherche** : {etape['detail']}")
        elif nature == "llm":
            lignes.append(f"🧠 **LLM, tour {etape['tour']}** : {etape['decision']}")
        elif nature == "tool":
            icone = {"ok": "🟢", "vide": "🟡", "erreur": "🔴"}[etape["statut"]]
            correction = " _(paramètres corrigés par le code)_" if etape[
                "corrige_par_le_code"] else ""
            lignes.append(f"🛠️ **Tool** `{etape['nom']}({etape['arguments']})` → "
                          f"{icone} {etape['statut']}{correction}")
        elif nature == "arret":
            lignes.append(f"⏹️ **Arrêt de la boucle** : {etape['raison']}")
        elif nature == "controle":
            icone = "✅" if etape["resultat"].startswith("ok") else "❌"
            lignes.append(f"{icone} **Contrôle « {etape['nom']} »** : {etape['resultat']}")
    if usage:
        lignes.append(f"📊 {usage.get('appels_llm', 0)} appels au LLM · "
                      f"{usage.get('tokens_prompt', 0)} tokens lus · "
                      f"{usage.get('tokens_reponse', 0)} tokens écrits · "
                      f"{usage.get('duree_s', 0)} s · coût 0 € (modèle local)")
    return lignes
