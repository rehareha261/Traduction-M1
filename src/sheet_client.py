import os
from pathlib import Path

import gspread
from google.oauth2.service_account import Credentials

from .constants import (
    DEFAULT_SCOPES,
    COL_ASIN, COL_TITRE,
    COL_BP1, COL_BP2, COL_BP3, COL_BP4, COL_BP5,
    COL_DESC,
)


class SheetClient:
    """Lecture des fiches produit depuis une Google Sheet."""

    def __init__(self, credentials_path: str | None = None):
        creds_path = credentials_path or os.environ.get(
            "GOOGLE_APPLICATION_CREDENTIALS",
            str(Path(__file__).parent.parent / "credentials.json"),
        )
        if not os.path.isfile(creds_path):
            raise FileNotFoundError(
                f"Fichier credentials introuvable : {creds_path}. "
                "Créez un compte de service Google Cloud et téléchargez le JSON."
            )
        creds = Credentials.from_service_account_file(creds_path, scopes=DEFAULT_SCOPES)
        self._gc = gspread.authorize(creds)

    def fetch_data(
        self,
        spreadsheet: str,
        worksheet_name: str | None = None,
        range_name: str | None = None,
    ) -> list[dict]:
        """
        Retourne la liste des enregistrements (dicts ASIN/TITRE/BP1-5/DESC)
        depuis la feuille cible.
        """
        is_id = len(spreadsheet) >= 40 and " " not in spreadsheet and "/" not in spreadsheet
        sh  = self._gc.open_by_key(spreadsheet) if is_id else self._gc.open(spreadsheet)
        wks = sh.worksheet(worksheet_name) if worksheet_name else sh.sheet1

        rows = wks.get(range_name or "A:H")
        if not rows or len(rows) < 2:
            return []

        records = []
        for row in rows[1:]:
            while len(row) <= COL_DESC:
                row.append("")
            asin  = (row[COL_ASIN]  or "").strip()
            titre = (row[COL_TITRE] or "").strip()
            if not asin and not titre:
                continue
            records.append({
                "ASIN":  asin,
                "TITRE": titre,
                "BP1":   (row[COL_BP1] or "").strip(),
                "BP2":   (row[COL_BP2] or "").strip(),
                "BP3":   (row[COL_BP3] or "").strip(),
                "BP4":   (row[COL_BP4] or "").strip(),
                "BP5":   (row[COL_BP5] or "").strip(),
                "DESC":  (row[COL_DESC] or "").strip(),
            })
        return records
