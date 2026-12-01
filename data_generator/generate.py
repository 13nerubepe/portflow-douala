"""Générateur de données simulées PortFlow Douala.

Produit 3 sources (douane, manutention, scanning), un fichier par source et
par semaine, dans data/raw/. Les règles de calcul du délai et les défauts
volontaires sont documentés dans docs/hypotheses_simulation.md.

Lancement (dans le conteneur Jupyter) :
    docker compose exec jupyter python work/data_generator/generate.py
Avec un autre nombre de conteneurs :
    docker compose exec -e N_CONTENEURS=100000 jupyter python work/data_generator/generate.py
"""
import os
from pathlib import Path

import numpy as np
import pandas as pd

from referentiels import (
    AGENTS, AGENTS_LENTS, MARCHANDISES, MARCHANDISES_SENSIBLES, NAVIRES,
    PAYS, PAYS_CONTROLE_RENFORCE, PREFIXES, TYPES_CONTENEUR, ZONES_PARC,
)

# ------------------------------------------------------------------
# 0. PARAMÈTRES
# ------------------------------------------------------------------
# 5 000 pour développer vite, 20 000 par défaut, 100 000 si le PC le permet
N_CONTENEURS = int(os.environ.get("N_CONTENEURS", 20000))
N_SEMAINES = 12
DEBUT = pd.Timestamp("2026-09-28")   # lundi de la semaine ISO 2026-W40
SEED = 42                    # même graine = mêmes données à chaque lancement
DOSSIER_SORTIE = Path(__file__).resolve().parent.parent / "data" / "raw"

rng = np.random.default_rng(SEED)
n = N_CONTENEURS


def heures(x):
    """Convertit un tableau de nombres d'heures en durées pandas."""
    return pd.to_timedelta(np.asarray(x, dtype=float), unit="h")


# ------------------------------------------------------------------
# 1. LES CONTENEURS ET LEURS CARACTÉRISTIQUES
# ------------------------------------------------------------------
numeros = rng.choice(10_000_000, size=n, replace=False)       # 7 chiffres uniques
prefixes = rng.choice(PREFIXES, size=n)
container_id = [f"{p}{num:07d}" for p, num in zip(prefixes, numeros)]

noms_marchandises = list(MARCHANDISES)
marchandise = rng.choice(noms_marchandises, size=n)
code_sh = np.array([MARCHANDISES[m][0] for m in marchandise])
prix_kg = np.array([MARCHANDISES[m][1] for m in marchandise])

pays = rng.choice(PAYS, size=n)
agent = rng.choice(AGENTS, size=n)
navire = rng.choice(NAVIRES, size=n)
type_conteneur = rng.choice(list(TYPES_CONTENEUR), size=n, p=list(TYPES_CONTENEUR.values()))

poids_kg = rng.integers(5_000, 28_001, size=n)
valeur_cfa = (poids_kg * prix_kg * rng.uniform(0.7, 1.3, size=n)).round(-3).astype(np.int64)

# ------------------------------------------------------------------
# 2. LES DATES : ARRIVÉE DU NAVIRE ET DÉPÔT DE LA DÉCLARATION
# ------------------------------------------------------------------
duree_periode_h = N_SEMAINES * 7 * 24 - 72          # on garde 3 jours de marge à la fin
arrivee = DEBUT + heures(rng.uniform(0, duree_periode_h, size=n)).round("min")
attente_depot_h = rng.uniform(2, 48, size=n)          # temps avant le dépôt de la déclaration
date_depot = (arrivee + heures(attente_depot_h)).round("min")

# Semaine ISO du dépôt : sert à découper les fichiers (ex. 2026-W40)
iso = date_depot.isocalendar()
semaine = [f"{a}-W{s:02d}" for a, s in zip(iso.year, iso.week)]

# ------------------------------------------------------------------
# 3. LE CIRCUIT DOUANIER ET LE SCANNER
# ------------------------------------------------------------------
sensible = np.isin(marchandise, MARCHANDISES_SENSIBLES)
proba_circuits = np.where(sensible[:, None], [0.30, 0.30, 0.40], [0.50, 0.30, 0.20])
tirage = rng.random(n)
circuit = np.where(tirage < proba_circuits[:, 0], "vert",
                   np.where(tirage < proba_circuits[:, 0] + proba_circuits[:, 1], "jaune", "rouge"))

proba_suspect = np.select([circuit == "rouge", circuit == "jaune"], [0.50, 0.15], default=0.03)
resultat = np.where(rng.random(n) < proba_suspect, "SUSPECT", "OK")
inspection = (resultat == "SUSPECT") | ((circuit == "rouge") & (rng.random(n) < 0.5))
inspection_physique = np.where(inspection, "O", "N")
duree_inspection_h = np.where(inspection, rng.integers(4, 37, size=n), 0)

# ------------------------------------------------------------------
# 4. LE DÉLAI DE DÉDOUANEMENT (RÈGLES DE SIMULATION)
# ------------------------------------------------------------------
delai = np.exp(rng.normal(np.log(48), 0.35, size=n))                 # base : ~48 h
delai += np.where(circuit == "jaune", 24, 0)                           # circuit jaune : +24 h
delai += np.where(circuit == "rouge", rng.uniform(48, 96, size=n), 0)  # circuit rouge : +48 à 96 h
delai += duree_inspection_h                                            # inspection physique
delai *= np.where(sensible, 1.3, 1.0)                                  # marchandise sensible
delai *= np.where(np.isin(pays, PAYS_CONTROLE_RENFORCE), 1.2, 1.0)     # pays à contrôle renforcé
delai *= np.where(np.isin(agent, AGENTS_LENTS), 1.4, 1.0)              # agent lent
vendredi_samedi = np.isin(date_depot.dayofweek, [4, 5])
delai += np.where(vendredi_samedi, rng.uniform(24, 48, size=n), 0)     # dépôt vendredi ou samedi

# Parc encombré : jours où les arrivées dépassent le 75e centile
jour_arrivee = arrivee.normalize()
arrivees_par_jour = pd.Series(1, index=jour_arrivee).groupby(level=0).sum()
seuil = arrivees_par_jour.quantile(0.75)
jour_charge = jour_arrivee.map(arrivees_par_jour > seuil).to_numpy(dtype=bool)
delai *= np.where(jour_charge, 1.15, 1.0)

delai *= rng.uniform(0.9, 1.1, size=n)                                 # bruit aléatoire ±10 %
date_mainlevee = (date_depot + heures(delai)).round("min")

# ------------------------------------------------------------------
# 5. LES TABLES « PROPRES » DES 3 SOURCES
# ------------------------------------------------------------------
douane = pd.DataFrame({
    "num_declaration": [f"DCL-2026-{i:06d}" for i in range(1, n + 1)],
    "container_id": container_id,
    "date_depot": date_depot,
    "date_mainlevee": date_mainlevee,
    "code_sh": code_sh,
    "type_marchandise": marchandise,
    "pays_origine": pays,
    "agent_declarant": agent,
    "valeur_cfa": valeur_cfa,
    "poids_kg": poids_kg,
    "circuit": circuit,
    "semaine": semaine,
})

# Manutention : plusieurs événements par conteneur
evenements = []
mise_en_parc = arrivee + heures(rng.uniform(1, 6, size=n))
sortie = date_mainlevee + heures(rng.uniform(2, 48, size=n))
nb_deplacements = rng.integers(0, 5, size=n)
for i in range(n):
    commun = {"container_id": container_id[i], "navire": navire[i],
              "type_conteneur": type_conteneur[i], "semaine": semaine[i]}
    zone = rng.choice(ZONES_PARC)
    evenements.append({**commun, "event_type": "DECHARGEMENT", "timestamp": arrivee[i], "zone_parc": None})
    evenements.append({**commun, "event_type": "MISE_EN_PARC", "timestamp": mise_en_parc[i], "zone_parc": zone})
    instants = np.sort(rng.uniform(0, 1, size=nb_deplacements[i]))
    for t in instants:
        zone = rng.choice(ZONES_PARC)
        moment = mise_en_parc[i] + (date_mainlevee[i] - mise_en_parc[i]) * t
        evenements.append({**commun, "event_type": "DEPLACEMENT", "timestamp": moment, "zone_parc": zone})
    evenements.append({**commun, "event_type": "SORTIE", "timestamp": sortie[i], "zone_parc": zone})
manutention = pd.DataFrame(evenements)
manutention["timestamp"] = manutention["timestamp"].dt.round("min")

date_scan = (mise_en_parc + heures(rng.uniform(1, 24, size=n))).round("min")
scanning = pd.DataFrame({
    "id_conteneur": container_id,
    "date_scan": date_scan,
    "resultat": resultat,
    "inspection_physique": inspection_physique,
    "duree_inspection_h": np.where(inspection, duree_inspection_h, np.nan),
    "semaine": semaine,
})

# ------------------------------------------------------------------
# 6. LES DÉFAUTS VOLONTAIRES
# ------------------------------------------------------------------
# 6a. Identifiant écrit différemment selon la source
#     douane : MSKU1234567 · manutention : msku-123456-7 · scanning : MSKU 1234567
manutention["container_id"] = manutention["container_id"].map(
    lambda c: f"{c[:4].lower()}-{c[4:10]}-{c[10]}")
scanning["id_conteneur"] = scanning["id_conteneur"].map(lambda c: f"{c[:4]} {c[4:]}")

# 6b. Identifiants invalides dans la douane (0,5 %) : on retire 2 chiffres
invalides = rng.random(n) < 0.005
douane.loc[invalides, "container_id"] = douane.loc[invalides, "container_id"].str[:-2]

# 6c. Valeurs manquantes (3 %)
douane["valeur_cfa"] = douane["valeur_cfa"].astype("Int64")
douane["poids_kg"] = douane["poids_kg"].astype("Int64")
douane.loc[rng.random(n) < 0.03, "valeur_cfa"] = pd.NA
douane.loc[rng.random(n) < 0.03, "poids_kg"] = pd.NA
masque = (manutention["event_type"] != "DECHARGEMENT") & (rng.random(len(manutention)) < 0.03)
manutention.loc[masque, "zone_parc"] = None

# 6d. Conteneurs absents du scanning (2 %)
scanning = scanning[rng.random(n) >= 0.02]

# 6e. Lignes en double (2 %) dans la douane et la manutention
douane = pd.concat([douane, douane.sample(frac=0.02, random_state=SEED)])
manutention = pd.concat([manutention, manutention.sample(frac=0.02, random_state=SEED)])

# 6f. Trois formats de date différents
douane["date_depot"] = douane["date_depot"].dt.strftime("%d/%m/%Y %H:%M")
douane["date_mainlevee"] = douane["date_mainlevee"].dt.strftime("%d/%m/%Y %H:%M")
manutention["timestamp"] = manutention["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%S")
scanning["date_scan"] = (scanning["date_scan"] - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)
scanning["duree_inspection_h"] = scanning["duree_inspection_h"].astype("Int64")

# On mélange l'ordre des lignes, comme dans un vrai export
douane = douane.sample(frac=1, random_state=SEED)
manutention = manutention.sample(frac=1, random_state=SEED)
scanning = scanning.sample(frac=1, random_state=SEED)

# ------------------------------------------------------------------
# 7. EXPORT : UN FICHIER PAR SOURCE ET PAR SEMAINE
# ------------------------------------------------------------------
DOSSIER_SORTIE.mkdir(parents=True, exist_ok=True)
for s in sorted(set(semaine)):
    d = douane[douane["semaine"] == s].drop(columns="semaine")
    m = manutention[manutention["semaine"] == s].drop(columns="semaine")
    sc = scanning[scanning["semaine"] == s].drop(columns="semaine")
    d.to_csv(DOSSIER_SORTIE / f"douane_{s}.csv", index=False, encoding="utf-8")
    m.to_json(DOSSIER_SORTIE / f"manutention_{s}.json", orient="records", lines=True, force_ascii=False)
    sc.to_csv(DOSSIER_SORTIE / f"scanning_{s}.csv", index=False, sep=";", encoding="utf-8")
    print(f"{s} : {len(d):>6} déclarations · {len(m):>6} événements · {len(sc):>6} scans")

print(f"\nTerminé : fichiers écrits dans {DOSSIER_SORTIE}")
print(f"Délai moyen simulé : {delai.mean():.1f} h · médian : {np.median(delai):.1f} h")
