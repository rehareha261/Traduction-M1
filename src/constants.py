# ─── Langues disponibles ───────────────────────────────────────────────────────

LANGUAGES: list[str] = ["ES", "UK", "DE", "IT", "NL", "PL", "SE"]

LANG_NAMES: dict[str, str] = {
    "ES": "Espagnol",
    "UK": "Anglais (UK)",
    "DE": "Allemand",
    "IT": "Italien",
    "NL": "Néerlandais",
    "PL": "Polonais",
    "SE": "Suédois",
}

LANG_MARKETS: dict[str, str] = {
    "ES": "Amazon.es",
    "UK": "Amazon.co.uk",
    "DE": "Amazon.de",
    "IT": "Amazon.it",
    "NL": "Amazon.nl",
    "PL": "Amazon.pl",
    "SE": "Amazon.se",
}

# ─── Google Sheet — colonnes (A:H) ────────────────────────────────────────────
# A=ASIN  B=Titres  C=BP1  D=BP2  E=BP3  F=BP4  G=BP5  H=Description

DEFAULT_SCOPES: list[str] = [
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
]

COL_ASIN  = 0  # A
COL_TITRE = 1  # B
COL_BP1   = 2  # C
COL_BP2   = 3  # D
COL_BP3   = 4  # E
COL_BP4   = 5  # F
COL_BP5   = 6  # G
COL_DESC  = 7  # H

# ─── Seuils de validation ─────────────────────────────────────────────────────

TITRE_MIN, TITRE_MAX = 175, 185
BP_MIN,    BP_MAX    = 185, 240
DESC_MIN,  DESC_MAX  = 700, 900

# ─── Mots fonctionnels par langue (minuscules dans les titres) ─────────────────

TITLE_LOWERCASE_WORDS: dict[str, set[str]] = {
    "ES": {"a","ante","bajo","con","contra","de","del","desde","durante","el","en",
           "entre","hacia","hasta","la","las","lo","los","para","pero","por","que",
           "se","sin","sobre","su","sus","tras","un","una","unos","unas","y","o","ni","sino"},
    "UK": {"a","an","and","as","at","but","by","for","in","nor","of","on","or","so",
           "the","to","up","via","yet"},
    "DE": {"am","an","auf","aus","bei","bis","da","das","dem","den","der","des","die",
           "durch","ein","eine","einem","einen","einer","eines","für","gegen","im","in",
           "ins","mit","nach","neben","ohne","seit","über","um","und","unter","vom",
           "von","vor","während","wegen","wie","zu","zum","zur","zwischen"},
    "IT": {"a","al","alla","alle","allo","agli","che","con","da","dal","dalla","dalle",
           "dallo","dagli","dei","del","della","delle","dello","degli","di","e","ed",
           "fra","gli","i","il","in","l","la","le","lo","nel","nella","nelle","nello",
           "negli","o","per","su","sul","sulla","sulle","sullo","sugli","tra","un",
           "una","uno"},
    "NL": {"aan","als","bij","dat","de","door","een","en","het","in","met","naar",
           "of","om","op","over","te","ten","ter","tot","uit","van","voor","maar",
           "noch"},
    "PL": {"a","ale","bo","by","co","dla","do","i","jak","jako","ku","lub","na","nad",
           "nie","o","od","po","pod","przez","przy","się","to","u","w","we","z","za",
           "ze","że"},
    "SE": {"att","av","den","det","de","du","efter","eller","en","ett","för","i","in",
           "med","men","mot","ned","och","om","på","som","till","under","upp","ut",
           "via","vid","över"},
}

# ─── Mots-sentinelles français à détecter dans les traductions ────────────────

FR_SENTINEL_WORDS: set[str] = {
    # Articles / déterminants
    "le","la","les","un","une","des","du","de","ce","cet","cette","ces",
    # Prépositions
    "pour","par","sur","sous","dans","avec","sans","entre","vers","chez",
    "avant","après","depuis","pendant","contre","selon","malgré",
    # Conjonctions
    "et","ou","mais","donc","or","ni","car","que","quand","si","comme",
    # Adverbes fréquents
    "très","plus","aussi","bien","tout","tous","toute","toutes","encore",
    "déjà","souvent","toujours","jamais","même","ainsi","notamment","également",
    # Pronoms
    "votre","notre","son","sa","ses","leur","leurs","qui","quoi","dont","où",
    # Verbes courants oubliés
    "est","sont","avoir","être","faire","permet","garantit","assure","offre",
    "inclus","comprend","disponible","grâce",
    # Adjectifs typiquement oubliés
    "qualité","haute","compatible","idéal","idéale","parfait","parfaite",
}

# ─── Mots ambigus cross-langue (existent FR + langue cible, sens différent) ───
# Ces mots ne sont pas ignorés mais soumis à une vérification contextuelle via LLM.

CROSS_LANG_AMBIGUOUS: dict[str, dict] = {
    # ── Ambigus FR / ES ───────────────────────────────────────────────────────
    "de":    {"langs": ["ES","DE","NL","IT","PL","SE"],
              "hint": "suivi d'un nom commun français ou d'un infinitif français"},
    "la":    {"langs": ["ES","IT"],
              "hint": "article défini féminin FR devant un nom français"},
    "las":   {"langs": ["ES"],
              "hint": "article défini pluriel féminin FR devant un nom français"},
    "los":   {"langs": ["ES"],
              "hint": "article défini pluriel masculin FR (rare mais possible)"},
    "un":    {"langs": ["ES","DE","IT","NL","SE"],
              "hint": "article indéfini FR devant un nom français"},
    "una":   {"langs": ["ES","IT"],
              "hint": "article indéfini féminin FR devant un nom français"},
    "con":   {"langs": ["ES","IT"],
              "hint": "préposition FR 'avec' devant un nom français"},
    "por":   {"langs": ["ES"],
              "hint": "préposition FR 'pour/par' dans un contexte français"},
    "para":  {"langs": ["ES"],
              "hint": "préposition FR 'pour' dans un contexte français"},
    "sur":   {"langs": ["SE"],
              "hint": "préposition FR 'sur' devant un nom français"},
    "a":     {"langs": ["ES","IT","PL"],
              "hint": "article / préposition FR devant un nom français"},
    "or":    {"langs": ["UK"],
              "hint": "conjonction FR 'or' (sens logique) dans contexte français"},
    "in":    {"langs": ["UK","DE","NL"],
              "hint": "préposition FR rare mais présente dans certains emprunts"},
    "so":    {"langs": ["UK","DE"],
              "hint": "adverbe FR rare / interjection FR dans contexte français"},
    "ni":    {"langs": ["ES"],
              "hint": "conjonction FR 'ni' devant un nom français"},
    "i":     {"langs": ["PL","IT"],
              "hint": "conjonction FR 'i' (rare) dans contexte français"},
    "e":     {"langs": ["IT","PL"],
              "hint": "conjonction IT/PL homonyme du FR 'e' (abrév.)"},
    "per":   {"langs": ["IT"],
              "hint": "préposition IT homonyme du préfixe FR 'per'"},
    "como":  {"langs": ["ES"],
              "hint": "conjonction ES homonyme du FR 'comme' (rare)"},
    "van":   {"langs": ["NL"],
              "hint": "préposition NL identique au FR 'van' (nom propre)"},
    "men":   {"langs": ["SE","NL"],
              "hint": "conjonction SE/NL homonyme du FR 'men'"},
    "som":   {"langs": ["SE"],
              "hint": "pronom SE homonyme du FR 'som'"},
}
