"""Analyse des facteurs qui allongent le délai de dédouanement.

Lancement (dans le conteneur Jupyter) :
    docker compose exec jupyter python work/ml/facteurs.py
"""
import sys
from pathlib import Path

sys.path.append("/home/jovyan/work/spark_jobs")
sys.path.append("/home/jovyan/work/data_generator")
from spark_session import get_spark
from referentiels import AGENTS_LENTS, MARCHANDISES_SENSIBLES, PAYS_CONTROLE_RENFORCE

import matplotlib
matplotlib.use("Agg")                      # dessiner sans écran
import matplotlib.pyplot as plt
import pandas as pd
from pyspark.ml import PipelineModel
from pyspark.sql import functions as F

GOLD = "s3a://gold/conteneurs"
FORMAT = "delta"
MODELE = "s3a://models/gbt_v1"
FIGURES = Path(__file__).resolve().parent.parent / "docs" / "figures"
FIGURES.mkdir(parents=True, exist_ok=True)
MIN_DOSSIERS = 30                          # pas de conclusion sous 30 dossiers

spark = get_spark("facteurs")
gold = spark.read.format(FORMAT).load(GOLD).filter(F.col("delai_dedouanement_h") > 0)
modele = PipelineModel.load(MODELE)

# ------------------------------------------------------------------
# 1. IMPORTANCE DES VARIABLES (SELON LE GBT)
# ------------------------------------------------------------------
assembler = [s for s in modele.stages if s.__class__.__name__ == "VectorAssembler"][0]
noms = [c.replace("_idx", "").replace("_imp", "") for c in assembler.getInputCols()]
importances = modele.stages[-1].featureImportances.toArray()
imp = pd.Series(importances, index=noms).sort_values()
print("Importance des variables :\n", imp.sort_values(ascending=False).round(3))

fig, ax = plt.subplots(figsize=(8, 5))
imp.plot.barh(ax=ax, color="#24415B")
ax.set_xlabel("Importance (somme = 1)")
ax.set_title("Variables qui comptent le plus pour prédire le délai")
fig.tight_layout()
fig.savefig(FIGURES / "importance_variables.png", dpi=150)
plt.close(fig)

# ------------------------------------------------------------------
# 2. LES 3 FACTEURS DEMANDÉS : MARCHANDISE, PAYS, AGENT
# ------------------------------------------------------------------
moyenne_globale = gold.agg(F.avg("delai_dedouanement_h")).first()[0]
print(f"\nDélai moyen global : {moyenne_globale:.1f} h")


def analyse_facteur(colonne, titre, fichier):
    stats = (gold.groupBy(colonne).agg(
                 F.count("*").alias("n"),
                 F.avg("delai_dedouanement_h").alias("moyenne"),
                 F.percentile_approx("delai_dedouanement_h", 0.5).alias("mediane"),
                 F.stddev("delai_dedouanement_h").alias("ecart_type"))
             .filter(F.col("n") >= MIN_DOSSIERS)
             .toPandas())                                   # petit tableau : OK en pandas
    stats["ic95"] = 1.96 * stats["ecart_type"] / stats["n"] ** 0.5
    stats["ecart_h"] = stats["moyenne"] - moyenne_globale
    top = stats.sort_values("ecart_h", ascending=False).head(10).iloc[::-1]

    fig, ax = plt.subplots(figsize=(8, 5))
    couleurs = ["#D96B27" if e > 0 else "#24415B" for e in top["ecart_h"]]
    ax.barh(top[colonne], top["ecart_h"], xerr=top["ic95"], color=couleurs, capsize=3)
    ax.axvline(0, color="grey", linewidth=0.8)
    ax.set_xlabel("Écart au délai moyen (heures), avec intervalle de confiance à 95 %")
    ax.set_title(titre)
    fig.tight_layout()
    fig.savefig(FIGURES / fichier, dpi=150)
    plt.close(fig)
    print(f"\n{titre}\n", top.iloc[::-1][[colonne, "n", "moyenne", "ecart_h", "ic95"]].round(1).to_string(index=False))
    return stats.sort_values("ecart_h", ascending=False)


marchandises = analyse_facteur("type_marchandise", "Top 10 des marchandises qui allongent le délai", "top_marchandises.png")
pays = analyse_facteur("pays_origine", "Top 10 des pays qui allongent le délai", "top_pays.png")
agents = analyse_facteur("agent_declarant", "Top 10 des agents qui allongent le délai", "top_agents.png")

# ------------------------------------------------------------------
# 3. VALIDATION : LE MODÈLE RETROUVE-T-IL LES RÈGLES DE LA SIMULATION ?
# ------------------------------------------------------------------
top8_agents = set(agents.head(8)["agent_declarant"])
top3_pays = set(pays.head(3)["pays_origine"])
top3_march = set(marchandises.head(3)["type_marchandise"])
print("\nValidation par la simulation :")
print(f"  Agents lents retrouvés dans le top 8 : {len(top8_agents & set(AGENTS_LENTS))} / 8")
print(f"  Pays à contrôle renforcé dans le top 3 : {len(top3_pays & set(PAYS_CONTROLE_RENFORCE))} / 3")
print(f"  Marchandises sensibles dans le top 3 : {len(top3_march & set(MARCHANDISES_SENSIBLES))} / 3")
print(f"\nGraphiques enregistrés dans {FIGURES}")

# ------------------------------------------------------------------
# 4. EXPORT JSON (lu par ml/enregistrer_mongodb.py puis par le tableau de bord)
# ------------------------------------------------------------------
import json  # noqa: E402


def lignes(stats, colonne):
    return [{"modalite": r[colonne], "n": int(r["n"]), "moyenne_h": round(float(r["moyenne"]), 2),
             "mediane_h": round(float(r["mediane"]), 2), "ecart_h": round(float(r["ecart_h"]), 2),
             "ic95_h": round(float(r["ic95"]), 2)} for _, r in stats.iterrows()]


SORTIE_JSON = FIGURES.parent / "facteurs.json"
SORTIE_JSON.write_text(json.dumps({
    "delai_moyen_global_h": round(moyenne_globale, 2),
    "importances": [{"variable": n, "importance": round(float(v), 5)}
                    for n, v in imp.sort_values(ascending=False).items()],
    "facteurs": {
        "marchandise": lignes(marchandises, "type_marchandise"),
        "pays": lignes(pays, "pays_origine"),
        "agent": lignes(agents, "agent_declarant"),
    },
    "validation": [
        {"regle": "Agents lents (× 1,4)", "attendus": 8, "retrouves": len(top8_agents & set(AGENTS_LENTS)),
         "dans": "top 8 des agents"},
        {"regle": "Pays à contrôle renforcé (× 1,2)", "attendus": 3,
         "retrouves": len(top3_pays & set(PAYS_CONTROLE_RENFORCE)), "dans": "top 3 des pays"},
        {"regle": "Marchandises sensibles (× 1,3)", "attendus": 3,
         "retrouves": len(top3_march & set(MARCHANDISES_SENSIBLES)), "dans": "top 3 des marchandises"},
    ],
}, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Résultats détaillés enregistrés dans {SORTIE_JSON}")
