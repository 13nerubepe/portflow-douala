"""Comparaison des modèles dans le temps grâce aux versions Delta (time travel).

Pour chaque version, on relit la table gold « telle qu'elle était » à une
semaine donnée, on entraîne sur les semaines passées et on teste sur la
semaine suivante :
  v1 : entraînement semaines 1 à 6,  test semaine 7
  v2 : entraînement semaines 1 à 8,  test semaine 9
  v3 : entraînement semaines 1 à 10, test semaine 11
Résultats : docs/comparaison_versions.json et docs/figures/evolution_mae.png

À lancer après spark_jobs/04_versionnement.py et ml/train.py.
    docker compose exec jupyter python work/ml/comparer_versions.py
"""
import json
import sys
from pathlib import Path

sys.path.append("/home/jovyan/work/spark_jobs")
from spark_session import get_spark

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pyspark.ml import Pipeline
from pyspark.ml.evaluation import RegressionEvaluator
from pyspark.ml.feature import Imputer, StringIndexer, VectorAssembler
from pyspark.ml.regression import GBTRegressor
from pyspark.sql import functions as F

HEBDO = "s3a://gold/conteneurs_hebdo"
FORMAT = "delta"
MODELES = "s3a://models/comparaison/"
RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "docs" / "comparaison_versions.json"
FIGURE = RACINE / "docs" / "figures" / "evolution_mae.png"
VERSIONS = {"v1": 6, "v2": 8, "v3": 10}       # nombre de semaines d'entraînement

# Mêmes variables que ml/train.py
CAT_COLS = ["type_marchandise", "pays_origine", "agent_declarant", "circuit",
            "type_conteneur", "resultat", "inspection_physique"]
NUM_COLS = ["valeur_cfa", "poids_kg", "valeur_par_kg", "jour_semaine_depot", "mois_depot",
            "attente_avant_depot_h", "occupation_parc",
            "agent_delai_moyen_hist", "agent_volume_hist"]

# Réglages : ceux retenus par train.py s'ils existent, sinon des valeurs par défaut
reglages = {"maxDepth": 4, "maxIter": 50, "stepSize": 0.1}
metriques_train = RACINE / "docs" / "metriques_v1.json"
if metriques_train.exists():
    reglages = json.loads(metriques_train.read_text(encoding="utf-8"))["reglages"]
print("Réglages utilisés :", reglages)

spark = get_spark("comparer_versions")


def evaluer(predictions, col_pred):
    res = {}
    for nom in ["mae", "rmse", "r2"]:
        ev = RegressionEvaluator(labelCol="delai_dedouanement_h", predictionCol=col_pred, metricName=nom)
        res[nom] = round(ev.evaluate(predictions), 3)
    return res


def pipeline():
    indexers = [StringIndexer(inputCol=c, outputCol=c + "_idx", handleInvalid="keep") for c in CAT_COLS]
    imputer = Imputer(inputCols=NUM_COLS, outputCols=[c + "_imp" for c in NUM_COLS], strategy="median")
    assembler = VectorAssembler(inputCols=[c + "_idx" for c in CAT_COLS] + [c + "_imp" for c in NUM_COLS],
                                outputCol="features")
    gbt = GBTRegressor(featuresCol="features", labelCol="log_delai", maxBins=64, seed=42,
                       maxDepth=int(reglages["maxDepth"]), maxIter=int(reglages["maxIter"]),
                       stepSize=float(reglages["stepSize"]))
    return Pipeline(stages=indexers + [imputer, assembler, gbt])


resultats = []
for nom, k in VERSIONS.items():
    # Time travel : version k = semaines 1 à k+1 (voir docs/versions_gold.json)
    lecteur = spark.read.format(FORMAT)
    if FORMAT == "delta":
        lecteur = lecteur.option("versionAsOf", k)
    table = (lecteur.load(HEBDO)
             .filter(F.col("delai_dedouanement_h") > 0)
             .withColumn("log_delai", F.log1p("delai_dedouanement_h")))
    for c in NUM_COLS:
        table = table.withColumn(c, F.col(c).cast("double"))

    semaines = sorted(r["semaine"] for r in table.select("semaine").distinct().collect())
    if len(semaines) < k + 1:
        print(f"{nom} ignorée : seulement {len(semaines)} semaines disponibles")
        continue
    sem_train, sem_test = semaines[:k], semaines[k]
    train = table.filter(F.col("semaine").isin(sem_train)).cache()
    test = table.filter(F.col("semaine") == sem_test).cache()

    # Baseline : médiane par (marchandise, circuit)
    medianes = train.groupBy("type_marchandise", "circuit").agg(
        F.percentile_approx("delai_dedouanement_h", 0.5).alias("pred_baseline"))
    globale = train.approxQuantile("delai_dedouanement_h", [0.5], 0.001)[0]
    m_base = evaluer(test.join(medianes, ["type_marchandise", "circuit"], "left")
                     .fillna({"pred_baseline": globale}), "pred_baseline")

    modele = pipeline().fit(train)
    m_gbt = evaluer(modele.transform(test).withColumn("pred_gbt", F.expm1("prediction")), "pred_gbt")
    modele.write().overwrite().save(MODELES + "gbt_" + nom)

    ligne = {"version": nom, "version_delta_lue": k,
             "semaines_train": f"{sem_train[0]} à {sem_train[-1]}", "semaine_test": sem_test,
             "n_train": train.count(), "n_test": test.count(),
             "baseline": m_base, "gbt": m_gbt}
    resultats.append(ligne)
    print(f"{nom} | train {ligne['semaines_train']} | test {sem_test} | "
          f"MAE baseline {m_base['mae']:.1f} h | MAE GBT {m_gbt['mae']:.1f} h")
    train.unpersist()
    test.unpersist()

# ------------------------------------------------------------------
# SAUVEGARDES
# ------------------------------------------------------------------
SORTIE.parent.mkdir(parents=True, exist_ok=True)
SORTIE.write_text(json.dumps({"reglages": reglages, "versions": resultats}, indent=2, ensure_ascii=False),
                  encoding="utf-8")

if resultats:
    FIGURE.parent.mkdir(parents=True, exist_ok=True)
    noms = [f"{r['version']}\n(test {r['semaine_test']})" for r in resultats]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(noms, [r["baseline"]["mae"] for r in resultats], "o--", color="#8A96A3", label="Baseline")
    ax.plot(noms, [r["gbt"]["mae"] for r in resultats], "o-", color="#D96B27", linewidth=2, label="GBT")
    ax.set_ylabel("MAE (heures)")
    ax.set_title("Erreur moyenne du modèle selon la version des données")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURE, dpi=150)

print(f"\nRésultats dans {SORTIE}")
print("Comparaison terminée.")
