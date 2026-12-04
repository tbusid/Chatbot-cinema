"""Découpage des documents Markdown en chunks.

Stratégie :
1. On coupe d'abord le document par section (titres `## `). Une section
   correspond à un sujet précis (un film, une règle...), ce qui donne des
   chunks cohérents.
2. Si une section dépasse CHUNK_SIZE caractères, on la redécoupe par
   paragraphes. Le dernier paragraphe d'un chunk est répété au début du
   suivant (chevauchement) pour ne pas perdre le contexte.
3. Chaque chunk commence par « titre du document — titre de la section » :
   l'embedding sait ainsi de quoi parle le chunk.
"""

from src import config


def split_sections(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Renvoie le titre du document et la liste (titre_section, contenu)."""
    doc_title = ""
    sections: list[tuple[str, str]] = []
    current_title, current_lines = "Introduction", []

    for line in text.splitlines():
        if line.startswith("# ") and not doc_title:
            doc_title = line[2:].strip()
        elif line.startswith("## "):
            sections.append((current_title, "\n".join(current_lines).strip()))
            current_title, current_lines = line[3:].strip(), []
        else:
            current_lines.append(line)
    sections.append((current_title, "\n".join(current_lines).strip()))

    # On enlève les sections vides (ex. : rien entre le titre et la 1re section)
    return doc_title, [(title, body) for title, body in sections if body]


def split_paragraphs(text: str, size: int, overlap: int) -> list[str]:
    """Regroupe les paragraphes en morceaux d'au plus `size` caractères.

    Un paragraphe plus long que `size` reste entier (on ne coupe pas une phrase).
    """
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[list[str]] = [[]]

    for paragraph in paragraphs:
        current = chunks[-1]
        if current and len("\n\n".join(current + [paragraph])) > size:
            # Nouveau chunk qui reprend les `overlap` derniers paragraphes
            kept = current[-overlap:] if overlap else []
            chunks.append(kept + [paragraph])
        else:
            current.append(paragraph)

    return ["\n\n".join(chunk) for chunk in chunks if chunk]


def chunk_document(text: str, source: str) -> list[dict]:
    """Découpe un document en chunks prêts à être indexés."""
    doc_title, sections = split_sections(text)
    chunks = []
    for section_title, body in sections:
        for part in split_paragraphs(body, config.CHUNK_SIZE, config.CHUNK_OVERLAP_PARAGRAPHS):
            chunks.append({
                "source": source,
                "titre": section_title,
                "contenu": f"{doc_title} — {section_title}\n\n{part}",
            })
    return chunks
