"""Listes de référence utilisées par le générateur de données PortFlow Douala.

Toutes les valeurs « lents », « contrôle renforcé » et « sensibles » sont des
HYPOTHÈSES DE SIMULATION choisies par le groupe : elles ne décrivent pas la
réalité du Port de Douala. Elles sont recopiées dans docs/hypotheses_simulation.md.
"""

# Marchandises : nom -> (code SH, prix moyen en FCFA par kg)
MARCHANDISES = {
    "Riz": ("1006", 450),
    "Blé": ("1001", 300),
    "Sucre": ("1701", 500),
    "Huile végétale": ("1511", 900),
    "Poisson congelé": ("0303", 1200),
    "Ciment": ("2523", 90),
    "Engrais": ("3105", 400),
    "Produits chimiques": ("2815", 1500),
    "Médicaments": ("3004", 15000),
    "Véhicules": ("8703", 4000),
    "Pièces détachées": ("8708", 3500),
    "Électroménager": ("8418", 3000),
    "Électronique": ("8517", 9000),
    "Friperie": ("6309", 700),
    "Fers à béton": ("7214", 550),
    "Pneumatiques": ("4011", 1800),
}

# Marchandises plus contrôlées : délai x 1,3
MARCHANDISES_SENSIBLES = ["Véhicules", "Médicaments", "Produits chimiques"]

PAYS = [
    "Chine", "France", "Inde", "Turquie", "Belgique", "Nigeria", "États-Unis",
    "Allemagne", "Pays-Bas", "Espagne", "Brésil", "Thaïlande",
    "Émirats arabes unis", "Italie", "Afrique du Sud",
]

# Pays à contrôle renforcé (choix arbitraire de simulation) : délai x 1,2
PAYS_CONTROLE_RENFORCE = ["Thaïlande", "Brésil", "Espagne"]

# 50 agents déclarants : AGT_001 ... AGT_050
AGENTS = [f"AGT_{i:03d}" for i in range(1, 51)]

# 8 agents « lents » (choix arbitraire de simulation) : délai x 1,4
AGENTS_LENTS = ["AGT_004", "AGT_009", "AGT_017", "AGT_023",
                "AGT_028", "AGT_036", "AGT_041", "AGT_047"]

NAVIRES = [
    "MSC AURORA", "CMA CGM KRIBI", "MAERSK WOURI", "GRIMALDI LAGOS",
    "HAPAG SANAGA", "ONE ATLANTIC", "COSCO GUINEA", "EVERGREEN BIGHT",
    "MSC DOUALA", "ZIM CAMEROON",
]

ZONES_PARC = [f"Z{i}" for i in range(1, 9)]

# Types de conteneurs et leur fréquence
TYPES_CONTENEUR = {"20DV": 0.35, "40DV": 0.30, "40HC": 0.25, "40RF": 0.10}

# Préfixes propriétaires ISO 6346 (4 lettres, la dernière est U)
PREFIXES = ["MSKU", "MSCU", "CMAU", "MAEU", "HLXU", "TGHU", "ONEU", "OOLU", "CSNU", "EGHU"]
