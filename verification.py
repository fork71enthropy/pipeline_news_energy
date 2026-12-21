import re

LONGUEUR_MAX = 80

# Un nombre français : "5,9", "120", "1 600" ou "11 370" (espace, insécable ou fine
# entre les milliers), "0.5". Les exposants ("1er" stocké en "1 er") donnent "1" des deux côtés.
NOMBRE = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[,.]\d+)?|\d+(?:[,.]\d+)?"

# Un nombre se vérifie avec son unité : sinon "+6 %" passerait parce que l'article parle de "6 kVA".
# Un nombre suivi d'un mot absent de cette liste n'est vérifié que sur sa valeur.
UNITES = [
    # pourcentages et écarts
    "%", "points",
    # monnaies et prix
    "€/MWh", "€/kWh", "€/tCO2", "€/an", "€/t", "c€", "€", "euros", "euro",
    "$/baril", "$/MWh", "$/MMBtu", "$", "dollars", "dollar",
    # énergie et puissance
    "TWh", "GWh", "MWh", "kWh", "GW", "MW", "kW", "kVA", "GWc", "MWc",
    # volumes et masses
    "Mb/j", "barils", "baril", "m3", "Gm3", "Mds m3", "litres", "litre",
    "MtCO2", "GtCO2", "Mtep", "Gt", "Mt", "tonnes", "tonne",
    # multiplicateurs
    "milliards", "milliard", "millions", "million",
    # durées et dates
    "ans", "an", "mois", "jours", "jour", "heures", "°C",
    "janvier", "février", "mars", "avril", "mai", "juin", "juillet",
    "août", "septembre", "octobre", "novembre", "décembre", "er",
    # choses comptées dans le secteur
    "réacteurs", "réacteur", "centrales", "centrale", "éoliennes", "foyers",
    "ménages", "logements", "véhicules", "voitures", "pays", "emplois", "sites",
]
SYNONYMES = {"euros": "€", "euro": "€", "dollars": "$", "dollar": "$"}

# Les unités les plus longues d'abord, pour que "€/kWh" passe avant "€" et "MWh" avant "MW".
UNITE = "|".join(re.escape(u) for u in sorted(UNITES, key=len, reverse=True))
NOMBRE_ET_UNITE = re.compile(
    rf"({NOMBRE})(?:[ \u00a0\u202f]?({UNITE})(?![A-Za-zÀ-ÿ0-9]))?"
)


def normaliser_nombre(nombre):
    return re.sub(r"[ \u00a0\u202f]", "", nombre).replace(".", ",")


def extraire_nombres(texte):
    return [
        (normaliser_nombre(n), SYNONYMES.get(unite, unite))
        for n, unite in NOMBRE_ET_UNITE.findall(texte)
    ]


def normaliser_espaces(texte):
    return re.sub(r"\s+", " ", texte.replace("\u00a0", " ").replace("\u202f", " ")).strip()


def verifier(titre, passage_source, texte_source):
    # Renvoie None si le titre est valide, sinon la raison du rejet
    # (transmise à l'agent pour la tentative suivante). Pas d'IA ici.
    if len(titre) > LONGUEUR_MAX:
        return f"le titre fait {len(titre)} caractères, le maximum est {LONGUEUR_MAX}"

    paires_source = set(extraire_nombres(texte_source))
    nombres_source = {n for n, _ in paires_source}
    absents = []
    for nombre, unite in extraire_nombres(titre):
        present = (nombre, unite) in paires_source if unite else nombre in nombres_source
        if not present:
            absents.append(f"{nombre} {unite}".strip())
    if absents:
        return (
            "chiffre(s) introuvable(s) avec cette unité dans le texte de l'article : "
            + ", ".join(absents)
        )

    if normaliser_espaces(passage_source) not in normaliser_espaces(texte_source):
        return "le passage source n'est pas recopié mot pour mot depuis le texte de l'article"

    return None
