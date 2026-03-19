#!/usr/bin/env python3
"""
Script de traduction Amazon SEO : lit une Google Sheet (ASIN + Titres + BP1-5 + Description en français),
demande la langue cible en terminal, traduit via Gemini et enregistre les résultats
dans le même format que redaction.py (generated_content + JSON/CSV).
"""

import csv
import json
import logging
import os
import sys
import threading
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# ─── Répertoires de sortie ────────────────────────────────────────────────────

_OUTPUTS_DIR = Path(__file__).parent / "src" / "outputs"
_LOG_DIR     = _OUTPUTS_DIR / "log"
_CSV_DIR     = _OUTPUTS_DIR / "csv"
_JSON_DIR    = _OUTPUTS_DIR / "json"

for _d in (_LOG_DIR, _CSV_DIR, _JSON_DIR):
    _d.mkdir(parents=True, exist_ok=True)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from src.constants import LANGUAGES, LANG_NAMES, LANG_MARKETS
from src.gemini_client import GeminiClient
from src.processor import ContentProcessor
from src.prompts import build_system_prompt, build_desc_system_prompt
from src.sheet_client import SheetClient
from src.ui import select_language_interactive, select_asins_interactive


def setup_logger(log_path: str) -> logging.Logger:
    logger = logging.getLogger("seo_translate")
    logger.setLevel(logging.DEBUG)

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger


def main():
    parser = argparse.ArgumentParser(
        description="Traduction fiches produit SEO Amazon via Google Sheet + Gemini"
    )
    parser.add_argument("--spreadsheet", "-s",
        default=os.environ.get("GOOGLE_SHEET_ID") or os.environ.get("GOOGLE_SHEET_NAME"),
        help="ID ou nom de la Google Sheet")
    parser.add_argument("--sheet",
        default=os.environ.get("GOOGLE_SHEET_TAB", "Feuille 1"),
        help="Nom de l'onglet")
    parser.add_argument("--range",
        default=os.environ.get("GOOGLE_SHEET_RANGE"),
        help="Plage optionnelle (ex: A1:H100)")
    parser.add_argument("--credentials", "-c",
        default=os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"),
        help="Chemin credentials JSON")
    parser.add_argument("--gemini-key", "-k",
        default=os.environ.get("GEMINI_API_KEY"),
        help="Clé API Gemini")
    parser.add_argument("--model", "-m",
        default="gemini-3.1-flash-lite-preview",
        help="Modèle Gemini")
    parser.add_argument("--language", "-L",
        default=None, choices=LANGUAGES,
        help=f"Langue cible (bypass du menu interactif) : {', '.join(LANGUAGES)}")
    parser.add_argument("--asins", "-A",
        default=None,
        help="ASINs à traiter séparés par virgules, ou 'TOUT'. Bypass du menu interactif.")
    parser.add_argument("--output", "-o",
        default=None,
        help="Fichier JSON de sortie (défaut: traduction_XX.json)")
    parser.add_argument("--log", "-l",
        default=None,
        help="Fichier de log (défaut: traduction_XX.log)")
    parser.add_argument("--workers", "-w",
        type=int, default=8,
        help="Nombre de fiches traitées en parallèle (défaut: 8)")
    parser.add_argument("--timeout", "-t",
        type=int, default=600,
        help="Timeout par fiche en secondes (défaut: 600)")
    parser.add_argument("--row", "-r",
        type=int, default=None,
        help="Traiter une seule ligne (numéro sheet, ex: 2)")
    parser.add_argument("--start-row",
        type=int, default=None,
        help="Commencer à partir de cette ligne sheet")
    args = parser.parse_args()

    if not args.spreadsheet:
        parser.error("Indiquez --spreadsheet ou GOOGLE_SHEET_ID / GOOGLE_SHEET_NAME")
    if not args.gemini_key:
        parser.error("Indiquez --gemini-key ou GEMINI_API_KEY")

    lang       = args.language.upper() if args.language else select_language_interactive()
    lang_label = f"{lang} — {LANG_NAMES[lang]} ({LANG_MARKETS[lang]})"

    output_path = args.output or str(_JSON_DIR / f"traduction_{lang}.json")
    log_path    = args.log    or str(_LOG_DIR  / f"traduction_{lang}.log")
    csv_path    = str(_CSV_DIR / f"traduction_{lang}.csv")

    logger = setup_logger(log_path)
    logger.info(
        f"Démarrage traduction {lang_label} — "
        f"Sheet: {args.spreadsheet} | Onglet: {args.sheet} | "
        f"Workers: {args.workers} | Log: {log_path}"
    )

    sheet_client = SheetClient(args.credentials)
    records      = sheet_client.fetch_data(args.spreadsheet, args.sheet, args.range)

    if not records:
        logger.warning("Aucune donnée dans la feuille.")
        return

    logger.info(f"{len(records)} lignes chargées depuis la feuille.")

    nb_with_desc = sum(1 for r in records if r.get("DESC", "").strip())
    if nb_with_desc == 0:
        logger.warning("DIAGNOSTIC : colonne Description (H) vide pour TOUTES les lignes.")
    else:
        logger.info(f"Colonne Description : {nb_with_desc}/{len(records)} fiches renseignées.")

    indexed: list[tuple[int, dict]] = [(i + 2, rec) for i, rec in enumerate(records)]

    if args.start_row is not None and args.start_row > 2:
        indexed = [(n, r) for n, r in indexed if n >= args.start_row]
        logger.info(f"Traitement à partir de la ligne sheet {args.start_row} ({len(indexed)} fiches).")

    if args.row is not None:
        indexed = [(n, r) for n, r in indexed if n == args.row]
        if not indexed:
            logger.error(f"Ligne {args.row} introuvable.")
            return

    # ── Sélection des ASINs ───────────────────────────────────────────────────
    if args.asins:
        raw_asins = args.asins.strip().upper()
        if raw_asins not in ("TOUT", "ALL", "0"):
            asin_set = {a.strip() for a in raw_asins.replace(";", ",").split(",") if a.strip()}
            filtered = [(n, r) for n, r in indexed if r.get("ASIN", "").upper() in asin_set]
            not_found = asin_set - {r.get("ASIN", "").upper() for _, r in filtered}
            if not_found:
                logger.warning(f"ASINs introuvables : {', '.join(sorted(not_found))}")
            indexed = filtered
            if not indexed:
                logger.error("Aucun ASIN valide après filtrage CLI. Arrêt.")
                return
            logger.info(f"Filtrage CLI : {len(indexed)} ASIN(s) sélectionné(s).")
    else:
        indexed = select_asins_interactive(indexed)
        if not indexed:
            logger.warning("Aucun ASIN sélectionné. Arrêt.")
            return

    logger.info(f"{len(indexed)} fiche(s) à traduire en {lang}.")

    results: list[dict] = []
    results_lock = threading.Lock()
    fieldnames = ["row", "ASIN", "language", "TITRE", "generated_content", "DESCRIPTION", "error"]

    csv_file   = open(csv_path, "w", encoding="utf-8", newline="")
    csv_writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
    csv_writer.writeheader()
    csv_file.flush()

    def save_result(r: dict):
        try:
            with results_lock:
                results.append(r)
                csv_writer.writerow(r)
                csv_file.flush()
        except Exception as e:
            logger.exception(f"Erreur écriture résultat (ASIN {r.get('ASIN')}) : {e}")

    gemini    = GeminiClient(args.gemini_key, args.model, logger=logger)
    processor = ContentProcessor(
        lang               = lang,
        gemini             = gemini,
        system_prompt      = build_system_prompt(lang),
        desc_system_prompt = build_desc_system_prompt(lang),
        logger             = logger,
        save_result        = save_result,
    )

    # ── Traitement parallèle ──────────────────────────────────────────────────
    try:
        max_workers = min(args.workers, len(indexed))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(processor.process_row, row_num, rec): row_num
                for row_num, rec in indexed
            }
            for fut in as_completed(futures):
                row_num = futures[fut]
                try:
                    fut.result(timeout=args.timeout)
                except TimeoutError:
                    logger.error(f"Timeout ({args.timeout}s) pour la ligne {row_num}.")
                    rec = next((r for n, r in indexed if n == row_num), {})
                    save_result({
                        "row": row_num, "ASIN": rec.get("ASIN", ""), "language": lang,
                        "TITRE": rec.get("TITRE", ""), "generated_content": "",
                        "DESCRIPTION": "", "error": f"Timeout après {args.timeout}s",
                    })
                except Exception as e:
                    logger.error(f"Erreur inattendue ligne {row_num} : {e}", exc_info=True)
                    try:
                        rec = next((r for n, r in indexed if n == row_num), {})
                        save_result({
                            "row": row_num, "ASIN": rec.get("ASIN", ""), "language": lang,
                            "TITRE": rec.get("TITRE", ""), "generated_content": "",
                            "DESCRIPTION": "", "error": str(e),
                        })
                    except Exception as e2:
                        logger.exception(f"Impossible d'enregistrer l'erreur ligne {row_num} : {e2}")
    finally:
        try:
            csv_file.close()
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(results, f, ensure_ascii=False, indent=2)
            logger.info(f"Résultats JSON : {output_path}")
        except Exception as e:
            logger.exception(f"Erreur sauvegarde finale : {e}")

    logger.info(f"Résultats CSV  : {csv_path}")
    logger.info(f"Total traité   : {len(results)} fiche(s) en {lang}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n  Interruption utilisateur. Au revoir.")
        sys.exit(0)
    except Exception as e:
        logger = logging.getLogger("seo_translate")
        if not logger.handlers:
            logging.basicConfig(
                level=logging.INFO,
                format="%(asctime)s [%(levelname)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        logger.critical(f"Arrêt brutal : {e}", exc_info=True)
        sys.exit(1)
