"""Consignes envoyées au modèle (Claude ou Ollama)."""

from __future__ import annotations

OUTILS = ("correction", "reformulation", "simplification", "traduction", "consigne")

REGLE_SORTIE = (
    "You receive a text between <texte> and </texte>. "
    "Output ONLY the final text: no tags, no surrounding quotes, no title, no comment, no explanation, "
    "no list of changes. Keep line breaks, lists and their numbering, emojis, URLs, email addresses, "
    "proper nouns, brand names, product terms (hero, CTA, H1, UX...) and code exactly as they are."
)

MEME_LANGUE = (
    "CRITICAL: write the output in the SAME language as the input text. "
    "An English text stays in English, a French text stays in French. Never translate. "
    "Keep the same form of address (tu stays tu, vous stays vous)."
)

# exemples montrés au modèle avant le vrai texte : (outil, avant, après)
EXEMPLES = {
    "correction": [
        ("Je vous remerci d'avance, je reste a votre disposition pour toute questions", "Je vous remercie d'avance, je reste à votre disposition pour toute question"),
        ("its fine, we dont need to change the header, its allready good", "it's fine, we don't need to change the header, it's already good"),
        ("Tu peux m'envoyer les fichier quand tu peux ? merci", "Tu peux m'envoyer les fichiers quand tu peux ? Merci"),
    ],
    "reformulation": [
        ("tu peux me dire si c'est bon pour toi le truc de lundi parce que faut que je bloque la date", "Tu peux me confirmer si lundi te convient ? Je dois bloquer la date."),
        ("i think maybe we should probably change the hero because it doesnt really say what we do", "I think we should change the hero: it doesn't clearly say what we do."),
    ],
    "simplification": [
        ("Nous vous informons que, suite à la mise à jour de nos conditions, il vous appartient de procéder à la validation de votre compte.", "Nos conditions ont changé : validez votre compte."),
    ],
}


def consigne_systeme(outil: str, config: dict, consigne: str = "") -> str:
    l1, l2, variante = config["langue_1"], config["langue_2"], config["variante_anglais"]
    if outil == "correction":
        tache = (
            "You are a meticulous proofreader. Fix every spelling, grammar, conjugation, agreement "
            "(gender/number), accent, apostrophe and punctuation mistake, including missing final letters "
            "(volontier -> volontiers, envois -> envoie). Do NOT rephrase: keep the same words, order, tone "
            "and register. Keep the ending exactly as typed: never add nor remove a final period. "
            "Never renumber a list, even if numbers are skipped (1, 3, 4 stays 1, 3, 4). If the text is already correct, "
            f"return it unchanged.\n{MEME_LANGUE}"
        )
    elif outil == "reformulation":
        tache = (
            f"Rewrite the text to be clearer and smoother, tone: {config['ton_reformulation']}. "
            f"Keep the meaning, every piece of information and roughly the same length.\n{MEME_LANGUE}"
        )
    elif outil == "simplification":
        tache = (
            "Simplify the text: shorter sentences, simpler words, remove what is superfluous. "
            f"Keep the meaning and the important information.\n{MEME_LANGUE}"
        )
    elif outil == "traduction":
        tache = (
            f"Translate. If the text is in {l1}, translate it into {l2} ({variante} if English). "
            f"If it is in any other language, translate it into {l1}. Natural translation, not word for word. "
            "Keep the form of address."
        )
    else:
        tache = f"Apply this instruction to the text: {consigne}\nUnless the instruction says otherwise, keep the language of the text."
    return f"{tache}\n\n{REGLE_SORTIE}"


def systeme_ecriture(consigne: str) -> str:
    return (
        f"Écris le texte demandé : {consigne}\n\n"
        "Renvoie uniquement le texte final, sans titre, sans guillemets, sans commentaire."
    )


def construire(outil: str, reglages: dict, texte: str | None, consigne: str) -> tuple[str, list[tuple[str, str]], str]:
    """Renvoie (consigne système, exemples avant/après, message utilisateur)."""
    if texte is None:
        return systeme_ecriture(consigne), [], consigne
    return consigne_systeme(outil, reglages, consigne), EXEMPLES.get(outil, []), f"<texte>\n{texte}\n</texte>"
