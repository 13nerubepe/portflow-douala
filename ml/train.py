"""Entraînement du modèle de prédiction du délai de dédouanement.

Lancement (dans le conteneur Jupyter) :
    docker compose exec jupyter python work/ml/train.py
"""
import json
import os
import sys
from pathlib import Path

sys.path.append("/home/jovyan/work/spark_jobs")
from spark_session import get_spark

from pyspark.ml import Pipeline
from pyspark.ml.evaluation import RegressionEvaluator
from pyspark.ml.feature import Imputer, StringIndexer, VectorAssembler
from pyspark.ml.regression import GBTRegressor
from pyspark.ml.tuning import ParamGridBuilder, TrainValidationSplit
from pyspark.sql import functions as F

# ------------------------------------------------------------------
# 0. PARAMÈTRES
# ------------------------------------------------------------------
GOLD = "s3a://gold/conteneurs"
FORMAT = "delta"
VERSION = "v1"
MODELE = f"s3a://models/gbt_{VERSION}"
N_SEMAINES_TEST = 3                     # les 3 dernières semaines servent de test
SORTIE_METRIQUES = Path(__file__).resolve().parent.parent / "docs" / f"metriques_{VERSION}.json"

CAT_COLS = ["type_marchandise", "pays_origine", "agent_declarant", "circuit",
            "type_conteneur", "resultat", "inspection_physique"]
NUM_COLS = ["valeur_cfa", "poids_kg", "valeur_par_kg", "jour_semaine_depot", "mois_depot",
            "attente_avant_depot_h", "occupation_parc",
            "agent_delai_moyen_hist", "agent_volume_hist"]
# Exclues volontairement (fuite de données) : date_mainlevee, duree_inspection_h,
# nb_deplacements, date de sortie : elles ne sont pas connues au moment du dépôt.

spark = get_spark("train")

# ------------------------------------------------------------------
# 1. CHARGER LA TABLE GOLD ET PRÉPARER LA CIBLE
# ------------------------------------------------------------------
gold = spark.read.format(FORMAT).load(GOLD)
df = (gold
      .filter(F.col("delai_dedouanement_h").isNotNull() & (F.col("delai_dedouanement_h") > 0))
      .withColumn("log_delai", F.log1p("delai_dedouanement_h")))
for c in NUM_COLS:
    df = df.withColumn(c, F.col(c).cast("double"))

# ------------------------------------------------------------------
# 2. DÉCOUPAGE DANS LE TEMPS
# ------------------------------------------------------------------
semaines = sorted(r["semaine"] for r in df.select("semaine").distinct().collect())
sem_train, sem_test = semaines[:-N_SEMAINES_TEST], semaines[-N_SEMAINES_TEST:]
train = df.filter(F.col("semaine").isin(sem_train)).cache()
test = df.filter(F.col("semaine").isin(sem_test)).cache()
print(f"Entraînement : {sem_train[0]} à {sem_train[-1]} ({train.count()} conteneurs)")
print(f"Test         : {sem_test[0]} à {sem_test[-1]} ({test.count()} conteneurs)")


def metriques(predictions, col_pred):
    """MAE, RMSE et R² en heures."""
    resultats = {}
    for nom in ["mae", "rmse", "r2"]:
        ev = RegressionEvaluator(labelCol="delai_dedouanement_h", predictionCol=col_pred, metricName=nom)
        resultats[nom] = round(ev.evaluate(predictions), 3)
    return resultats


# ------------------------------------------------------------------
# 3. BASELINE : DÉLAI MÉDIAN PAR (MARCHANDISE, CIRCUIT)
# ------------------------------------------------------------------
medianes = train.groupBy("type_marchandise", "circuit").agg(
    F.percentile_approx("delai_dedouanement_h", 0.5).alias("pred_baseline"))
mediane_globale = train.approxQuantile("delai_dedouanement_h", [0.5], 0.001)[0]
pred_base = (test.join(medianes, ["type_marchandise", "circuit"], "left")
             .fillna({"pred_baseline": mediane_globale}))
m_base = metriques(pred_base, "pred_baseline")
print("Baseline :", m_base)

# ------------------------------------------------------------------
# 4. PIPELINE MLLIB : TEXTE -> NOMBRES -> VECTEUR -> GBT
# ------------------------------------------------------------------
indexers = [StringIndexer(inputCol=c, outputCol=c + "_idx", handleInvalid="keep") for c in CAT_COLS]
imputer = Imputer(inputCols=NUM_COLS, outputCols=[c + "_imp" for c in NUM_COLS], strategy="median")
assembler = VectorAssembler(
    inputCols=[c + "_idx" for c in CAT_COLS] + [c + "_imp" for c in NUM_COLS],
    outputCol="features")
gbt = GBTRegressor(featuresCol="features", labelCol="log_delai", maxBins=64, seed=42)
pipeline = Pipeline(stages=indexers + [imputer, assembler, gbt])

# ------------------------------------------------------------------
# 5. RÉGLAGE DES HYPERPARAMÈTRES
# ------------------------------------------------------------------
# GRILLE_RAPIDE=1 : une seule combinaison (PC peu puissant ou test rapide)
if os.environ.get("GRILLE_RAPIDE") == "1":
    grille = (ParamGridBuilder()
              .addGrid(gbt.maxDepth, [4])
              .addGrid(gbt.maxIter, [50])
              .addGrid(gbt.stepSize, [0.1])
              .build())
else:
    grille = (ParamGridBuilder()
              .addGrid(gbt.maxDepth, [4, 6])
              .addGrid(gbt.maxIter, [50, 100])
              .addGrid(gbt.stepSize, [0.05, 0.1])
              .build())
tvs = TrainValidationSplit(
    estimator=pipeline, estimatorParamMaps=grille,
    evaluator=RegressionEvaluator(labelCol="log_delai", metricName="rmse"),
    trainRatio=0.8, seed=42)
modele_tvs = tvs.fit(train)
modele = modele_tvs.bestModel
meilleur_gbt = modele.stages[-1]
print("Meilleurs réglages :", {"maxDepth": meilleur_gbt.getMaxDepth(),
                               "maxIter": meilleur_gbt.getMaxIter(),
                               "stepSize": meilleur_gbt.getStepSize()})

# ------------------------------------------------------------------
# 6. ÉVALUATION SUR LE TEST (EN HEURES)
# ------------------------------------------------------------------
pred_gbt = modele.transform(test).withColumn("pred_gbt", F.expm1("prediction"))
m_gbt = metriques(pred_gbt, "pred_gbt")
print("GBT      :", m_gbt)
gain = 100 * (m_base["mae"] - m_gbt["mae"]) / m_base["mae"]
print(f"Le GBT réduit l'erreur moyenne de {gain:.1f} % par rapport à la baseline")

# ------------------------------------------------------------------
# 7. SAUVEGARDES
# ------------------------------------------------------------------
modele.write().overwrite().save(MODELE)
SORTIE_METRIQUES.parent.mkdir(parents=True, exist_ok=True)
SORTIE_METRIQUES.write_text(json.dumps({
    "version": VERSION, "semaines_train": sem_train, "semaines_test": sem_test,
    "baseline": m_base, "gbt": m_gbt, "gain_mae_pct": round(gain, 1),
    "reglages": {"maxDepth": meilleur_gbt.getMaxDepth(), "maxIter": meilleur_gbt.getMaxIter(),
                 "stepSize": meilleur_gbt.getStepSize()},
}, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Modèle sauvegardé dans {MODELE}, métriques dans {SORTIE_METRIQUES}")
