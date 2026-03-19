import logging
from typing import Callable

from .constants import BP_MIN, BP_MAX, TITRE_MIN, TITRE_MAX, DESC_MIN, DESC_MAX
from .gemini_client import GeminiClient
from .text_utils import (
    get_title_from_fiche,
    titre_length_ok,
    fix_bp_intro_case,
    apply_title_case,
    fix_language,
)
from .prompts import (
    build_title_correction_prompt,
    build_bp_correction_prompt,
    build_translation_input,
)


def validate_lengths(generated_content: str, description: str) -> dict:
    """Rapport de validation des longueurs pour le log."""
    lines = [l.strip() for l in generated_content.split("\n") if l.strip()]
    titre = lines[0] if lines else ""
    bps   = lines[1:6]

    return {
        "titre_len": len(titre),
        "titre_ok":  TITRE_MIN <= len(titre) <= TITRE_MAX,
        "bp_lens":   [len(bp) for bp in bps],
        "bps_ok":    [BP_MIN <= len(bp) <= BP_MAX for bp in bps],
        "desc_len":  len(description),
        "desc_ok":   DESC_MIN <= len(description) <= DESC_MAX if description else True,
    }


class ContentProcessor:
    """
    Orchestre la traduction d'une fiche produit (Titre + BPs + Description)
    avec tous les filets de sécurité :
      - correction ciblée du titre hors plage
      - correction ciblée de chaque BP hors plage
      - application du Title Case après chaque génération/correction de titre
      - détection et correction des mots français résiduels (titre/BPs et description)
        avec vérification contextuelle LLM pour les mots ambigus cross-langue
    """

    def __init__(
        self,
        lang: str,
        gemini: GeminiClient,
        system_prompt: str,
        desc_system_prompt: str,
        logger: logging.Logger,
        save_result: Callable[[dict], None],
    ):
        self.lang               = lang
        self.gemini             = gemini
        self.system_prompt      = system_prompt
        self.desc_system_prompt = desc_system_prompt
        self.logger             = logger
        self.save_result        = save_result

    def process_row(self, sheet_row: int, record: dict) -> None:
        asin = record.get("ASIN", "")
        translation_input = build_translation_input(record)
        self.logger.info(f"Traduction ligne {sheet_row} | ASIN: {asin} | → {self.lang}")

        try:
            generated_content = self._translate_title_and_bps(sheet_row, translation_input)
            description       = self._translate_description(sheet_row, record)

            self._log_validation(sheet_row, generated_content, description)

            self.save_result({
                "row":               sheet_row,
                "ASIN":              asin,
                "language":          self.lang,
                "TITRE":             get_title_from_fiche(generated_content),
                "generated_content": generated_content,
                "DESCRIPTION":       description,
                "error":             "",
            })

        except Exception as e:
            self.logger.error(f"Erreur Gemini ligne {sheet_row} (ASIN: {asin}) : {e}")
            self.save_result({
                "row":               sheet_row,
                "ASIN":              asin,
                "language":          self.lang,
                "TITRE":             record.get("TITRE", ""),
                "generated_content": "",
                "DESCRIPTION":       "",
                "error":             str(e),
            })

    # ── Traduction Titre + BPs ─────────────────────────────────────────────────

    def _translate_title_and_bps(self, sheet_row: int, translation_input: str) -> str:
        generated_content = self.gemini.translate(
            translation_input, self.system_prompt, temperature=0.2,
        )
        generated_content = fix_bp_intro_case(generated_content)

        # Appliquer le Title Case sur le titre initial
        generated_content = self._apply_title_case_to_content(generated_content)

        # Filet de sécurité titre
        generated_content = self._fix_title_if_needed(sheet_row, generated_content)

        # Filet de sécurité BPs
        generated_content = self._fix_bps_if_needed(sheet_row, generated_content)

        # Vérification des mots français résiduels dans titre/BPs
        generated_content = self._fix_language_if_needed(sheet_row, generated_content)

        return generated_content

    def _apply_title_case_to_content(self, generated_content: str) -> str:
        """Applique apply_title_case sur la première ligne (titre) du contenu."""
        lines = [l.strip() for l in generated_content.split("\n") if l.strip()]
        if not lines:
            return generated_content
        lines[0] = apply_title_case(lines[0], self.lang)
        return lines[0] + "\n\n" + "\n".join(lines[1:6])

    def _fix_title_if_needed(self, sheet_row: int, generated_content: str) -> str:
        if titre_length_ok(generated_content):
            return generated_content

        titre = get_title_from_fiche(generated_content)
        self.logger.warning(
            f"Ligne {sheet_row} : titre hors limites ({len(titre)} car.) — correction ciblée..."
        )
        titre_corrige = self.gemini.translate(
            titre,
            build_title_correction_prompt(self.lang, titre),
            temperature=0.3,
        ).strip().strip('"\'')

        titre = apply_title_case(titre_corrige, self.lang)
        lines = [l.strip() for l in generated_content.split("\n") if l.strip()]
        if lines:
            lines[0] = titre
        generated_content = lines[0] + "\n\n" + "\n".join(lines[1:6])
        generated_content = fix_bp_intro_case(generated_content)
        self.logger.info(f"  → Titre corrigé : {len(titre)} car.")
        return generated_content

    def _fix_bps_if_needed(self, sheet_row: int, generated_content: str) -> str:
        lines_bp = [l.strip() for l in generated_content.split("\n") if l.strip()]
        bps = lines_bp[1:6]
        bps_corrected = False

        for i, bp in enumerate(bps):
            if BP_MIN <= len(bp) <= BP_MAX:
                continue
            self.logger.warning(
                f"Ligne {sheet_row} : BP{i+1} hors limite "
                f"({len(bp)} car. / {len(bp.split())} mots) — correction ciblée..."
            )
            try:
                bp_corrige = self.gemini.translate(
                    bp,
                    build_bp_correction_prompt(self.lang, bp, i + 1),
                    temperature=0.4,
                ).strip().strip('"\'')
                bp_corrige = (
                    fix_bp_intro_case("TITRE_PLACEHOLDER\n\n" + bp_corrige)
                    .split("\n")[-1]
                    .strip()
                )
                bps[i] = bp_corrige
                bps_corrected = True
                self.logger.info(
                    f"  → BP{i+1} corrigé : {len(bp_corrige)} car. / {len(bp_corrige.split())} mots"
                )
            except Exception as e_bp:
                self.logger.warning(f"  Ligne {sheet_row} : échec correction BP{i+1} ({e_bp})")

        if bps_corrected:
            generated_content = lines_bp[0] + "\n\n" + "\n".join(bps)
        return generated_content

    def _fix_language_if_needed(self, sheet_row: int, generated_content: str) -> str:
        """
        Détecte et corrige les mots français résiduels dans titre/BPs
        via le pipeline 2 étapes (classification + substitution chirurgicale).
        """
        self.logger.debug(f"  Ligne {sheet_row} : vérification langue titre/BPs...")
        corrected, changed = fix_language(
            generated_content, self.lang,
            api_key=self.gemini.api_key, model=self.gemini.model, logger=self.logger,
        )
        if not changed:
            return generated_content

        corrected = fix_bp_intro_case(corrected)
        lines_fixed = [l.strip() for l in corrected.split("\n") if l.strip()]
        if lines_fixed:
            lines_fixed[0] = apply_title_case(lines_fixed[0], self.lang)
            corrected = lines_fixed[0] + "\n\n" + "\n".join(lines_fixed[1:6])
        self.logger.info(f"  Ligne {sheet_row} : correction langue titre/BPs appliquée.")
        return corrected

    # ── Traduction Description ─────────────────────────────────────────────────

    def _translate_description(self, sheet_row: int, record: dict) -> str:
        source_desc = record.get("DESC", "").strip()
        if not source_desc:
            return ""

        try:
            description = self.gemini.translate(
                source_desc, self.desc_system_prompt, temperature=0.2,
            )
        except Exception as e_desc:
            self.logger.warning(f"  Ligne {sheet_row} : échec description ({e_desc})")
            return ""

        self.logger.debug(f"  Ligne {sheet_row} : vérification langue description...")
        description, changed = fix_language(
            description, self.lang,
            api_key=self.gemini.api_key, model=self.gemini.model, logger=self.logger,
        )
        if changed:
            self.logger.info(f"  Ligne {sheet_row} : correction langue description appliquée.")

        return description

    # ── Rapport de validation ──────────────────────────────────────────────────

    def _log_validation(
        self, sheet_row: int, generated_content: str, description: str
    ) -> None:
        v      = validate_lengths(generated_content, description)
        bp_str = "/".join(map(str, v["bp_lens"])) if v["bp_lens"] else "—"

        flag_t   = " ⚠ TITRE HORS LIMITE"   if not v["titre_ok"] else ""
        flag_bps = (
            f" ⚠ BP(s) HORS LIMITE: {[i+1 for i, ok in enumerate(v['bps_ok']) if not ok]}"
            if not all(v["bps_ok"]) else ""
        )
        flag_d = " ⚠ DESC HORS LIMITE" if not v["desc_ok"] else ""

        self.logger.info(
            f"  Ligne {sheet_row} : "
            f"Titre {v['titre_len']} car.{flag_t} | "
            f"BPs [{bp_str}] car.{flag_bps} | "
            f"Description {v['desc_len']} car.{flag_d}"
        )
