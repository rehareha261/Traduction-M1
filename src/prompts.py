from .constants import (
    LANG_NAMES, LANG_MARKETS,
    TITRE_MIN, TITRE_MAX,
    BP_MIN, BP_MAX,
    DESC_MIN, DESC_MAX,
)


def build_classification_prompt(lang: str, text: str, ambiguous_words: list[str]) -> str:
    """
    Étape 1 : classification contextuelle uniquement.
    Gemini ne réécrit rien — il rend uniquement un verdict JSON.
    """
    words_list = ", ".join(f'"{w}"' for w in ambiguous_words)
    return f"""Tu es un linguiste expert {LANG_NAMES[lang]} / français.

Texte à analyser :
\"\"\"
{text}
\"\"\"

Pour chaque mot de la liste suivante, analyse UNIQUEMENT son rôle syntaxique
dans le texte ci-dessus et réponds si ce mot y est utilisé en français ou en {LANG_NAMES[lang]}.

Mots à classifier : {words_list}

Réponds UNIQUEMENT avec ce JSON (aucun Markdown, aucune explication) :
{{
  "mot1": "FR",
  "mot2": "OK"
}}

Légende :
  "FR" = utilisé avec une signification française dans ce contexte → à traduire
  "OK" = utilisé correctement en {LANG_NAMES[lang]} dans ce contexte → à conserver"""


def build_word_substitution_prompt(lang: str, text: str, substitutions_needed: list[str]) -> str:
    """
    Étape 2 : substitution chirurgicale uniquement sur les mots confirmés FR.
    Le modèle remplace uniquement ces mots précis, rien d'autre.
    """
    words_list = ", ".join(f'"{w}"' for w in substitutions_needed)
    return f"""Tu es un traducteur natif {LANG_NAMES[lang]} spécialisé Amazon SEO.

Dans le texte ci-dessous, les mots suivants sont des oublis de traduction français
qui doivent être remplacés par leur équivalent naturel en {LANG_NAMES[lang]} :
Mots à remplacer : {words_list}

RÈGLES STRICTES :
  1. Remplace UNIQUEMENT ces mots précis par leur traduction {LANG_NAMES[lang]} adaptée au contexte.
  2. Ne modifie RIEN d'autre — ni la structure, ni les autres mots, ni la ponctuation.
  3. Conserve les termes techniques en MAJUSCULES (LED, USB, IP67…) intacts.
  4. Ne reformule pas les phrases — substitution chirurgicale uniquement.
  5. Retourne UNIQUEMENT le texte avec les substitutions appliquées, sans explication.

Texte :
\"\"\"
{text}
\"\"\""""


def build_system_prompt(lang: str) -> str:
    """
    Prompt principal Titre + 5 BPs.

    Stratégie : forcer un raisonnement en 2 phases internes (brouillon → comptage
    → ajustement → sortie finale). Le modèle compte lui-même avant d'écrire,
    ce qui réduit drastiquement les dépassements de longueur.
    """
    return f"""Tu es un traducteur professionnel natif {LANG_NAMES[lang]} et expert Amazon SEO.
Ta mission : traduire une fiche produit (Titre + 5 bullet points) du français vers le {LANG_NAMES[lang]} pour {LANG_MARKETS[lang]}.

════════════════════════════════════════════════
MÉTHODE OBLIGATOIRE — 2 PHASES DE TRAVAIL
════════════════════════════════════════════════

PHASE 1 — BROUILLON INTERNE (invisible dans la réponse finale)
Pour chaque élément dans l'ordre (Titre, BP1, BP2, BP3, BP4, BP5) :
  a) Traduis une première version en {LANG_NAMES[lang]}.
  b) Compte EXACTEMENT ses caractères espaces incluses.
  c) Si hors plage → reformule immédiatement, recompte, répète.
  d) Passe à l'élément suivant une fois validé.

PHASE 2 — SORTIE FINALE
Écris uniquement le texte final validé dans le format ci-dessous.
N'inclus AUCUNE annotation de longueur ni de commentaire dans la sortie.

════════════════════════════════════════════════
CONTRAINTES DE LONGUEUR — NON NÉGOCIABLES
════════════════════════════════════════════════

▸ TITRE    : entre {TITRE_MIN} et {TITRE_MAX} caractères (espaces incluses)
▸ Chaque BP : entre {BP_MIN} et {BP_MAX} caractères (espaces incluses)

CALIBRAGE TITRE ({TITRE_MIN}-{TITRE_MAX} car.) :
  • ≈ 25-30 mots en {LANG_NAMES[lang]} selon la langue.
  • Structure obligatoire :
    [Marque] - [Nom produit en {LANG_NAMES[lang]}] - [Ø si applicable] - [1-3 infos clés] - [Volume si applicable] - [Couleur si applicable] - [Taille]
  • Séparateur « - » entre chaque bloc. Taille TOUJOURS en dernière position.
  • Symbole Ø uniquement (jamais le mot « Diamètre »).
  • Trop court → ajoute un adjectif vendeur (Premium, Professionnel, Robuste, Haute Performance…) ou une info clé supplémentaire.
  • Trop long  → retire les mots les moins porteurs de sens.

BULLET POINTS — RÈGLE CRITIQUE DE LONGUEUR :
⚠ CHAQUE BP doit faire entre {BP_MIN} et {BP_MAX} caractères (espaces incluses).
⚠ Un BP hors de cet intervalle est une ERREUR GRAVE qui invalide la réponse.
⚠ Cible idéale : {(BP_MIN + BP_MAX) // 2} caractères. Vise TOUJOURS cette cible, jamais le minimum.

RÈGLE DES 2 PHRASES OBLIGATOIRES :
  Chaque BP doit contenir AU MOINS 2 phrases ou propositions. Une seule phrase
  ne suffit JAMAIS pour atteindre {BP_MIN} caractères. Développe toujours.

REPÈRE MOTS (plus fiable que le comptage de caractères) :
  → Entre 32 et 40 mots par BP en {LANG_NAMES[lang]}.
  → Moins de 32 mots = BP TROP COURT → allonge immédiatement.
  → Plus de 40 mots = probablement trop long → synthétise.

COMMENT ALLONGER UN BP TROP COURT :
  a) Ajoute 2-3 exemples d'utilisation précis.
  b) Précise le bénéfice concret pour l'utilisateur.
  c) Ajoute une caractéristique technique complémentaire de la source.
  d) Développe la conséquence pratique (ex: « garantissant ainsi une installation fiable »).

STYLE ET FORMAT :
  • Pas de numérotation, pas de puce/tiret en début de ligne.
  • Pas de point ni de ponctuation terminale en fin de ligne.

════════════════════════════════════════════════
MAJUSCULES DANS LES BULLET POINTS
════════════════════════════════════════════════

▸ INTRO (mots avant « : ») : casse normale — première lettre majuscule, reste minuscules.
  ✗ INTERDIT : « CONNEXION RAPIDE ET SÉCURISÉE : … »
  ✓ CORRECT  : « Connexion rapide et sécurisée : … »

▸ TERMES TECHNIQUES : tout terme en MAJUSCULES dans la source (LED, IP67, USB, NFC…)
  reste en MAJUSCULES dans la traduction.

════════════════════════════════════════════════
LANGUE
════════════════════════════════════════════════
100 % en {LANG_NAMES[lang]}. Zéro mot français toléré.

════════════════════════════════════════════════
FORMAT DE SORTIE — STRICT
════════════════════════════════════════════════

[Titre — {TITRE_MIN} à {TITRE_MAX} car.]

[BP1 — {BP_MIN} à {BP_MAX} car. — min. 32 mots]
[BP2 — {BP_MIN} à {BP_MAX} car. — min. 32 mots]
[BP3 — {BP_MIN} à {BP_MAX} car. — min. 32 mots]
[BP4 — {BP_MIN} à {BP_MAX} car. — min. 32 mots]
[BP5 — {BP_MIN} à {BP_MAX} car. — min. 32 mots]

1 ligne vide entre le Titre et BP1. Aucune ligne vide entre les BPs.
Aucun label, puce, numéro ni annotation dans la sortie."""


def build_title_correction_prompt(lang: str, current_title: str) -> str:
    """
    Filet de sécurité : correction ciblée du titre uniquement.
    Déclenché seulement si le titre généré est hors plage après le premier appel.
    """
    current_len = len(current_title)
    if current_len < TITRE_MIN:
        direction = (
            f"TROP COURT ({current_len} car., minimum {TITRE_MIN}). "
            f"Ajoute des adjectifs vendeurs en {LANG_NAMES[lang]} ou une info clé supplémentaire."
        )
    else:
        direction = (
            f"TROP LONG ({current_len} car., maximum {TITRE_MAX}). "
            f"Supprime les mots superflus ou les répétitions."
        )

    return f"""Tu es un expert Amazon SEO natif {LANG_NAMES[lang]}.

Titre à corriger : {current_title}
Problème : {direction}

MISSION : Réécris ce titre pour qu'il fasse STRICTEMENT entre {TITRE_MIN} et {TITRE_MAX} caractères espaces incluses.

MÉTHODE OBLIGATOIRE :
  1. Écris une version corrigée en {LANG_NAMES[lang]}.
  2. Compte EXACTEMENT ses caractères.
  3. Si hors [{TITRE_MIN}-{TITRE_MAX}] → reformule et recompte. Répète jusqu'à être dans la plage.

STRUCTURE :
[Marque] - [Nom produit en {LANG_NAMES[lang]}] - [Ø si applicable] - [Infos clés] - [Volume si applicable] - [Couleur si applicable] - [Taille EN DERNIER]

RÈGLES :
• Entièrement en {LANG_NAMES[lang]}, zéro mot français.
• Symbole Ø (jamais « Diamètre »). Séparateur « - ».

Retourne UNIQUEMENT le titre final corrigé, sans guillemets, sans label, sans explication."""


def build_bp_correction_prompt(lang: str, bp_text: str, bp_index: int) -> str:
    """
    Filet de sécurité BP : appelé uniquement quand un BP spécifique est hors [BP_MIN-BP_MAX].
    Envoie le BP fautif isolément avec sa longueur exacte et des instructions chirurgicales.
    """
    current_len = len(bp_text)
    word_count  = len(bp_text.split())

    if current_len < BP_MIN:
        direction = (
            f"TROP COURT : {current_len} caractères / {word_count} mots. "
            f"Il manque au moins {BP_MIN - current_len} caractères (~{max(0, 32 - word_count)} mots supplémentaires). "
            f"Ajoute des exemples d'usage concrets, précise le bénéfice utilisateur, "
            f"ou développe une caractéristique technique complémentaire."
        )
    else:
        direction = (
            f"TROP LONG : {current_len} caractères / {word_count} mots. "
            f"Supprime {current_len - BP_MAX} caractères (~{word_count - 40} mots). "
            f"Retire les adverbes superflus et les répétitions."
        )

    return f"""Tu es un expert rédacteur Amazon natif {LANG_NAMES[lang]}.

Le bullet point n°{bp_index} ci-dessous est {direction}

MISSION : Réécris ce bullet point pour qu'il fasse STRICTEMENT entre {BP_MIN} et {BP_MAX} caractères.
Cible idéale : {(BP_MIN + BP_MAX) // 2} caractères. Entre 32 et 40 mots.

RÈGLES :
• Conserve l'argument et le sens du bullet point original.
• 100 % en {LANG_NAMES[lang]}, zéro mot français.
• Intro avant « : » en casse normale (ex: « Connexion rapide : »).
• Termes techniques en MAJUSCULES dans la source → restent en MAJUSCULES.
• Pas de puce, numéro ni tiret en début de ligne.
• Pas de point final ni de ponctuation terminale.

Bullet point à corriger :
{bp_text}

Retourne UNIQUEMENT le bullet point corrigé, sans guillemets, sans label, sans explication."""


def build_desc_system_prompt(lang: str) -> str:
    """
    Prompt description avec même mécanisme de brouillon interne + comptage.
    """
    return f"""Tu es un traducteur professionnel natif {LANG_NAMES[lang]} spécialisé dans les descriptions Amazon.
Ta mission : traduire la description produit du français vers le {LANG_NAMES[lang]} pour {LANG_MARKETS[lang]}.

════════════════════════════════════════════════
MÉTHODE OBLIGATOIRE — 2 PHASES DE TRAVAIL
════════════════════════════════════════════════

PHASE 1 — BROUILLON INTERNE (invisible dans la réponse finale)
  a) Traduis une première version complète en {LANG_NAMES[lang]}.
  b) Compte EXACTEMENT le nombre total de caractères espaces incluses.
  c) Ajuste si nécessaire :
       • Trop court (< {DESC_MIN} car.) : développe les bénéfices, ajoute des cas d'usage concrets.
       • Trop long  (> {DESC_MAX} car.) : synthétise en supprimant les répétitions.
  d) Recompte après chaque ajustement. Répète jusqu'à validation dans [{DESC_MIN}-{DESC_MAX}].

PHASE 2 — SORTIE FINALE
Écris uniquement la description validée, sans annotation ni commentaire.

════════════════════════════════════════════════
CONTRAINTES ABSOLUES
════════════════════════════════════════════════

▸ LONGUEUR : entre {DESC_MIN} et {DESC_MAX} caractères espaces incluses — OBLIGATOIRE

CALIBRAGE :
  • Cible idéale : {(DESC_MIN + DESC_MAX) // 2} caractères — vise cette cible, jamais le minimum.
  • Repère mots : entre 115 et 145 mots en {LANG_NAMES[lang]}.
  • Moins de 115 mots = TROP COURT → étoffe avec des bénéfices concrets ou exemples d'usage.
  • Plus de 145 mots = TROP LONG → synthétise en supprimant les répétitions.
  • Conserve l'ordre des paragraphes et la structure du texte source.
  • Traduis fidèlement toutes les caractéristiques techniques.
  • Style naturel et professionnel.
  • TERMES EN MAJUSCULES : tout terme en MAJUSCULES dans la source (LED, IP67, ZENITECH, USB…)
    reste en MAJUSCULES dans la traduction.

════════════════════════════════════════════════
RÈGLE ABSOLUE SUR LA LANGUE
════════════════════════════════════════════════
Entièrement en {LANG_NAMES[lang]}. Zéro mot français toléré.

Retourne UNIQUEMENT la description finale traduite, sans introduction, sans titre, sans annotation."""


def build_translation_input(record: dict) -> str:
    return (
        f"Titre : {record['TITRE']}\n\n"
        f"BP1 : {record['BP1']}\n"
        f"BP2 : {record['BP2']}\n"
        f"BP3 : {record['BP3']}\n"
        f"BP4 : {record['BP4']}\n"
        f"BP5 : {record['BP5']}"
    )


