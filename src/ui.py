from .constants import LANGUAGES, LANG_NAMES, LANG_MARKETS


def select_language_interactive() -> str:
    """Menu interactif de sélection de la langue cible."""
    line = "─" * 52
    print(f"\n{line}")
    print("  TRADUCTION AMAZON SEO — Sélection de la langue")
    print(line)
    for i, lang in enumerate(LANGUAGES, 1):
        print(f"  {i}.  {lang}  —  {LANG_NAMES[lang]:<18} ({LANG_MARKETS[lang]})")
    print(line)

    while True:
        raw = input("\n  Entrez le numéro ou le code de la langue : ").strip().upper()
        if raw in LANGUAGES:
            return raw
        try:
            idx = int(raw) - 1
            if 0 <= idx < len(LANGUAGES):
                return LANGUAGES[idx]
        except ValueError:
            pass
        print(f"  Choix invalide. Saisissez un numéro (1-{len(LANGUAGES)}) ou un code ({', '.join(LANGUAGES)}).")


def select_asins_interactive(indexed: list[tuple[int, dict]]) -> list[tuple[int, dict]]:
    """
    Affiche la liste des ASINs disponibles et permet à l'utilisateur de choisir
    lesquels traiter.

    Modes de saisie acceptés :
      - "TOUT" ou "0"      → traiter tous les ASINs
      - "1,3,5"            → numéros séparés par virgules
      - "2-6"              → plage inclusive
      - "B08XYZ,B09ABC"    → codes ASIN directement
      - combinaisons       → "1,3,7-10,B08XYZ"
    """
    line = "─" * 70
    print(f"\n{line}")
    print("  SÉLECTION DES ASINs À TRAITER")
    print(line)
    print(f"  {'N°':<5} {'Ligne':<7} {'ASIN':<14} {'Titre (aperçu)'}")
    print(f"  {'─'*4} {'─'*6} {'─'*13} {'─'*44}")

    for display_idx, (sheet_row, rec) in enumerate(indexed, 1):
        asin  = rec.get("ASIN", "—") or "—"
        titre = rec.get("TITRE", "") or ""
        titre_preview = titre[:44] + "…" if len(titre) > 44 else titre
        print(f"  {display_idx:<5} {sheet_row:<7} {asin:<14} {titre_preview}")

    print(line)
    print("  Exemples de saisie :")
    print("    0          → Tout sélectionner")
    print("    1,3,5      → Numéros spécifiques")
    print("    2-6        → Plage (de 2 à 6 inclus)")
    print("    B08XYZ...  → Code(s) ASIN directement")
    print("    1,4-7,B0X  → Combinaison mixte")
    print(line)

    asin_map = {rec["ASIN"].upper(): (sheet_row, rec) for sheet_row, rec in indexed if rec.get("ASIN")}
    num_map  = {i + 1: (sheet_row, rec) for i, (sheet_row, rec) in enumerate(indexed)}
    total    = len(indexed)

    while True:
        raw = input(f"\n  Votre sélection [{total} ASIN(s) disponible(s)] : ").strip().upper()

        if not raw:
            print("  Saisie vide. Recommencez.")
            continue

        if raw in ("0", "TOUT", "ALL"):
            print(f"  → {total} ASIN(s) sélectionné(s) (TOUS).")
            return list(indexed)

        selected_keys: list[tuple[int, dict]] = []
        seen_rows: set[int] = set()
        errors: list[str] = []

        tokens = [t.strip() for t in raw.replace(";", ",").split(",") if t.strip()]

        for token in tokens:
            if "-" in token and not token.startswith("B"):
                parts = token.split("-", 1)
                try:
                    start, end = int(parts[0]), int(parts[1])
                    if start < 1 or end > total or start > end:
                        errors.append(f"Plage invalide : {token} (valeurs 1-{total})")
                        continue
                    for n in range(start, end + 1):
                        entry = num_map[n]
                        if entry[0] not in seen_rows:
                            selected_keys.append(entry)
                            seen_rows.add(entry[0])
                except (ValueError, KeyError):
                    errors.append(f"Plage invalide : {token}")
                continue

            try:
                n = int(token)
                if n < 1 or n > total:
                    errors.append(f"Numéro hors plage : {n} (valeurs 1-{total})")
                    continue
                entry = num_map[n]
                if entry[0] not in seen_rows:
                    selected_keys.append(entry)
                    seen_rows.add(entry[0])
                continue
            except ValueError:
                pass

            if token in asin_map:
                entry = asin_map[token]
                if entry[0] not in seen_rows:
                    selected_keys.append(entry)
                    seen_rows.add(entry[0])
            else:
                errors.append(f"ASIN introuvable : {token}")

        if errors:
            for err in errors:
                print(f"  ⚠  {err}")
            if not selected_keys:
                print("  Aucun ASIN valide sélectionné. Recommencez.")
                continue
            confirm = input(
                f"  {len(selected_keys)} ASIN(s) valide(s) trouvé(s) malgré les erreurs. Continuer ? [O/n] : "
            ).strip().upper()
            if confirm in ("", "O", "OUI", "Y", "YES"):
                break
            continue
        else:
            break

    print(f"  → {len(selected_keys)} ASIN(s) sélectionné(s).")
    return selected_keys
