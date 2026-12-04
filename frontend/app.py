"""Interface Streamlit de CinéBot.

Lancement : streamlit run app.py
L'apparence (CSS, affiches) est dans interface.py ; ce fichier contient la logique.
"""

import re

import streamlit as st

import api_client
import interface
from api_client import ApiError

USER_ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,50}$")

# Boutons de questions rapides : (texte du bouton, question envoyée)
QUESTIONS_RAPIDES = [
    ("🎬 À l'affiche", "Quels films sont à l'affiche en ce moment ?"),
    ("🌙 Ce soir", "Quelles sont les séances ce soir ?"),
    ("🎟️ Tarifs", "Quels sont les tarifs ?"),
    ("🚗 Venir au cinéma", "Comment venir au cinéma et où se garer ?"),
]

st.set_page_config(page_title="CinéBot", page_icon="🎬", layout="wide")
st.markdown(interface.CSS, unsafe_allow_html=True)

# Valeurs gardées entre deux actions de l'utilisateur
st.session_state.setdefault("user_id", None)
st.session_state.setdefault("conversation_id", None)


def afficher_erreur(error: ApiError) -> None:
    """Affiche une erreur de l'API dans un encadré rouge."""
    st.error(str(error))


@st.cache_data(ttl=300, show_spinner=False)
def charger_films() -> list[dict]:
    """Films à l'affiche, gardés 5 minutes en mémoire pour ne pas rappeler l'API à chaque clic."""
    return api_client.get_films()


def afficher_affiches() -> None:
    """Affiche la rangée d'affiches (rien si l'API ne répond pas)."""
    try:
        films = charger_films()
    except ApiError:
        return  # pas d'affiches si l'API est injoignable : le reste de la page fonctionne
    if films:
        st.markdown(interface.rangee_affiches(films), unsafe_allow_html=True)


# ---------------------------------------------------------------------
# Écran de connexion (« Qui regarde ? »)
# ---------------------------------------------------------------------
if not st.session_state.user_id:
    st.markdown(interface.barre_du_haut(None), unsafe_allow_html=True)
    st.markdown(interface.banniere(), unsafe_allow_html=True)

    _, centre, _ = st.columns([1, 1.4, 1])
    with centre:
        st.markdown('<div class="qui">Qui regarde ?</div>'
                    '<div class="qui-sous">Entre ton identifiant pour retrouver tes '
                    'conversations.</div>', unsafe_allow_html=True)
        # Un formulaire : un seul clic sur « Entrer » (ou la touche Entrée) suffit
        with st.form("connexion", border=False):
            saisie = st.text_input("Identifiant", placeholder="ex. amine",
                                   label_visibility="collapsed")
            if st.form_submit_button("Entrer", use_container_width=True, type="primary"):
                if USER_ID_PATTERN.match(saisie):
                    st.session_state.user_id = saisie
                    st.session_state.conversation_id = None
                    st.rerun()
                else:
                    st.warning("Identifiant invalide : lettres, chiffres, '.', '-' ou '_' "
                               "uniquement.")

    afficher_affiches()
    st.stop()

user_id = st.session_state.user_id

# ---------------------------------------------------------------------
# Barre latérale : profil et conversations
# ---------------------------------------------------------------------
with st.sidebar:
    st.markdown(interface.barre_du_haut(user_id), unsafe_allow_html=True)
    if st.button("↩️ Changer d'identifiant", use_container_width=True):
        st.session_state.user_id = None
        st.session_state.conversation_id = None
        st.rerun()

    st.subheader("Mes conversations")
    if st.button("➕ Nouvelle conversation", use_container_width=True, type="primary"):
        st.session_state.conversation_id = None

    try:
        conversations = api_client.list_conversations(user_id)
    except ApiError as error:
        afficher_erreur(error)
        conversations = []

    for conversation in conversations:
        selectionnee = conversation["id"] == st.session_state.conversation_id
        libelle = ("▶ " if selectionnee else "") + conversation["titre"]
        if st.button(libelle, key=f"conv_{conversation['id']}", use_container_width=True):
            st.session_state.conversation_id = conversation["id"]
            st.rerun()

    if conversations:
        st.divider()
        if st.session_state.conversation_id and st.button(
                "🗑️ Supprimer cette conversation", use_container_width=True):
            try:
                api_client.delete_conversation(user_id, st.session_state.conversation_id)
                st.session_state.conversation_id = None
                st.rerun()
            except ApiError as error:
                afficher_erreur(error)

        confirmer = st.checkbox("Je confirme vouloir tout supprimer")
        if st.button("🗑️ Supprimer tout l'historique", use_container_width=True,
                     disabled=not confirmer):
            try:
                api_client.delete_all_conversations(user_id)
                st.session_state.conversation_id = None
                st.rerun()
            except ApiError as error:
                afficher_erreur(error)

# ---------------------------------------------------------------------
# Zone principale : bannière, affiches, questions rapides et chat
# ---------------------------------------------------------------------
if st.session_state.conversation_id is None:
    st.markdown(interface.banniere(), unsafe_allow_html=True)
afficher_affiches()

colonnes = st.columns(len(QUESTIONS_RAPIDES))
for colonne, (libelle, texte) in zip(colonnes, QUESTIONS_RAPIDES, strict=True):
    if colonne.button(libelle, use_container_width=True):
        st.session_state.question_rapide = texte

def afficher_details(resultat: dict) -> None:
    """Sources et trace de la boucle d'agent sous la dernière réponse."""
    if resultat["sources"] or resultat["tools_utilises"]:
        with st.expander("Sources utilisées"):
            for source in resultat["sources"]:
                st.markdown(f"- 📄 {source['source']} — {source['titre']}")
            for tool in dict.fromkeys(resultat["tools_utilises"]):
                st.markdown(f"- 🛠️ tool `{tool}`")
    # Trace de la boucle d'agent : tools, observations, contrôles, arrêt
    if resultat.get("trace"):
        with st.expander("🔁 Boucle de l'agent (trace)"):
            for ligne in interface.lignes_trace(resultat["trace"], resultat.get("usage", {})):
                st.markdown(ligne)


# Messages de la conversation sélectionnée
if st.session_state.conversation_id:
    try:
        messages = api_client.get_messages(user_id, st.session_state.conversation_id)
        for message in messages:
            st.chat_message(message["role"]).write(message["content"])
        # La dernière réponse garde ses sources et sa trace (même après rechargement)
        dernier = st.session_state.get("dernier_resultat")
        if dernier and dernier["conversation_id"] == st.session_state.conversation_id:
            afficher_details(dernier)
    except ApiError as error:
        afficher_erreur(error)
else:
    st.chat_message("assistant").write(
        "Bonjour ! Pose-moi une question sur les films, les séances ou les tarifs, "
        "ou choisis une question rapide ci-dessus.")

# Nouveau message : tapé dans la zone de saisie, ou choisi avec un bouton rapide
question = st.chat_input("Pose ta question à CinéBot...") or st.session_state.pop(
    "question_rapide", None)
if question:
    st.chat_message("user").write(question)
    with st.chat_message("assistant"):
        with st.spinner("CinéBot réfléchit..."):
            try:
                resultat = api_client.send_message(
                    user_id, question, st.session_state.conversation_id)
            except ApiError as error:
                afficher_erreur(error)
                st.stop()
        st.write(resultat["reponse"])
        afficher_details(resultat)

    st.session_state.dernier_resultat = resultat
    if st.session_state.conversation_id is None:
        # Nouvelle conversation : on la sélectionne pour qu'elle apparaisse à gauche
        st.session_state.conversation_id = resultat["conversation_id"]
        st.rerun()
