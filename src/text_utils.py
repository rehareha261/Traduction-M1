import json
import logging

from google import genai
from google.genai import types

from .constants import (
    LANG_NAMES,
    TITRE_MIN, TITRE_MAX,
    TITLE_LOWERCASE_WORDS,
    FR_SENTINEL_WORDS,
    CROSS_LANG_AMBIGUOUS,
)
from .prompts import build_classification_prompt, build_word_substitution_prompt


# ─── Utilitaires texte ────────────────────────────────────────────────────────

def get_title_from_fiche(content: str) -> str:
    if not content or not content.strip():
        return ""
    lines = [line.strip() for line in content.split("\n") if line.strip()]
    return lines[0] if lines else ""


def titre_length_ok(content: str) -> bool:
    titre = get_title_from_fiche(content)
    return TITRE_MIN <= len(titre) <= TITRE_MAX


def fix_bp_intro_case(text: str) -> str:
    """
    Post-traitement déterministe : met l'intro de chaque bullet point
    (le segment avant le premier « : ») en casse de titre (Title Case adapté),
    c'est-à-dire première lettre majuscule, reste en minuscules.

    Les majuscules situées APRÈS le « : » (corps du BP) ne sont PAS touchées,
    ce qui préserve les termes techniques comme LED, IP67, ZENITECH, USB, etc.
    """
    lines = text.split("\n")
    result = []
    title_passed = False

    for line in lines:
        stripped = line.strip()

        if not stripped:
            result.append(line)
            continue

        if not title_passed:
            title_passed = True
            result.append(line)
            continue

        colon_pos = stripped.find(":")
        if colon_pos > 0:
            intro = stripped[:colon_pos]
            rest  = stripped[colon_pos:]

            if intro == intro.upper() and any(c.isalpha() for c in intro):
                intro = intro.capitalize()

            result.append(intro + rest)
        else:
            result.append(line)

    return "\n".join(result)


def apply_title_case(title: str, lang: str) -> str:
    """
    Title Case adapté Amazon :
    - Chaque mot commence par une majuscule
    - SAUF les conjonctions/prépositions/articles de la langue (restent en minuscules)
    - SAUF les termes tout-en-majuscules (ex: LED, IP67, USB → conservés tels quels)
    - Le 1er mot est TOUJOURS en majuscule (même si fonctionnel)
    - Les segments entre « - » : le 1er mot de chaque segment est en majuscule
    """
    lowercase_words = TITLE_LOWERCASE_WORDS.get(lang, set())
    segments = title.split(" - ")
    result_segments = []

    for segment in segments:
        words = segment.split()
        result_words = []
        for w_idx, word in enumerate(words):
            if word.isupper() and len(word) > 1:
                result_words.append(word)
            elif w_idx == 0:
                result_words.append(word.capitalize())
            elif word.lower() in lowercase_words:
                result_words.append(word.lower())
            else:
                result_words.append(word.capitalize())
        result_segments.append(" ".join(result_words))

    return " - ".join(result_segments)


# ─── Correction langue — pipeline 2 étapes ───────────────────────────────────

def detect_suspects(text: str, lang: str) -> tuple[list[str], list[str]]:
    """
    Analyse déterministe du texte.

    Retourne deux listes :
      - confirmed : mots sans ambiguïté dans cette langue → français résiduel certain
      - ambiguous : mots qui existent à la fois en FR et dans la langue cible
                    → nécessitent une vérification contextuelle LLM
    """
    words_in_text = {
        w.lower().strip(".,;:!?()[]\"'«»—–")
        for w in text.split()
        if len(w) > 1
    }

    confirmed: list[str] = []
    ambiguous: list[str] = []

    for word in words_in_text:
        if word not in FR_SENTINEL_WORDS:
            continue
        ambig = CROSS_LANG_AMBIGUOUS.get(word)
        if ambig and lang in ambig["langs"]:
            ambiguous.append(word)
        else:
            confirmed.append(word)

    return confirmed, ambiguous


def classify_ambiguous_words(
    text: str,
    lang: str,
    ambiguous_words: list[str],
    api_key: str,
    model: str,
    logger: logging.Logger | None = None,
) -> list[str]:
    """
    Étape 1 — Appel Gemini classification uniquement (temperature=0, JSON pur).
    Retourne la liste des mots confirmés comme français résiduels.
    En cas d'échec, retourne une liste vide (prudence > faux positifs).
    """
    if not ambiguous_words:
        return []

    prompt = build_classification_prompt(lang, text, ambiguous_words)
    client = genai.Client(api_key=api_key)

    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0,
                top_p=1.0,
                response_mime_type="text/plain",
            ),
        )
        raw      = (response.text or "").strip().strip("```json").strip("```").strip()
        verdicts: dict = json.loads(raw)

        confirmed = []
        for word, verdict in verdicts.items():
            is_fr = isinstance(verdict, str) and verdict.strip().upper() == "FR"
            if logger:
                status = "→ FR résiduel" if is_fr else f"→ {LANG_NAMES[lang]} correct"
                logger.debug(f"  Ambiguïté '{word}' {status}")
            if is_fr:
                confirmed.append(word.lower())
        return confirmed

    except Exception as e:
        if logger:
            logger.warning(
                f"  Classification ambiguïtés échouée ({e}) "
                f"— mots ambigus ignorés par précaution."
            )
        return []


def apply_word_substitution(
    text: str,
    lang: str,
    words_to_replace: list[str],
    api_key: str,
    model: str,
    logger: logging.Logger | None = None,
) -> str:
    """
    Étape 2 — Substitution chirurgicale uniquement sur les mots confirmés FR.
    Ne touche à rien d'autre dans le texte.
    En cas d'échec, retourne le texte original intact.
    """
    if not words_to_replace:
        return text

    prompt = build_word_substitution_prompt(lang, text, words_to_replace)
    client = genai.Client(api_key=api_key)

    try:
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.1,
                top_p=0.95,
                response_mime_type="text/plain",
            ),
        )
        corrected = (response.text or "").strip().strip('"""').strip()
        if not corrected:
            if logger:
                logger.warning("  Substitution : réponse vide — texte original conservé.")
            return text
        return corrected

    except Exception as e:
        if logger:
            logger.warning(f"  Substitution échouée ({e}) — texte original conservé.")
        return text


def fix_language(
    text: str,
    lang: str,
    api_key: str,
    model: str,
    logger: logging.Logger | None = None,
) -> tuple[str, bool]:
    """
    Pipeline de correction langue en 2 étapes séparées :
      1. Détection déterministe → confirmed (FR certains) + ambiguous (cross-langue)
      2. Classification contextuelle Gemini des ambigus (1 appel JSON léger, temperature=0)
      3. Substitution chirurgicale Gemini sur les mots confirmés FR (1 appel ciblé)

    Court-circuite sans aucun appel API si aucun suspect n'est détecté.
    Retourne (texte_corrigé, correction_appliquée).
    """
    confirmed, ambiguous = detect_suspects(text, lang)

    if not confirmed and not ambiguous:
        return text, False

    if logger:
        if confirmed:
            logger.warning(f"  Mots FR certains : {confirmed}")
        if ambiguous:
            logger.warning(f"  Mots ambigus FR/{LANG_NAMES[lang]} : {ambiguous}")

    # Étape 1 : classifier les ambigus (appel léger — JSON uniquement)
    ambiguous_confirmed = classify_ambiguous_words(
        text, lang, ambiguous, api_key, model, logger
    )

    all_to_replace = confirmed + ambiguous_confirmed

    if not all_to_replace:
        if logger:
            logger.info("  Aucun mot FR résiduel confirmé — texte conservé intact.")
        return text, False

    if logger:
        logger.info(f"  Mots FR à substituer : {all_to_replace}")

    # Étape 2 : substitution chirurgicale (appel ciblé — texte minimal modifié)
    corrected = apply_word_substitution(
        text, lang, all_to_replace, api_key, model, logger
    )

    return corrected, corrected != text
