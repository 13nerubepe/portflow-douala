"""Enregistre les résultats du projet dans MongoDB (base « portflow »).

Collections :
  predictions        : délai prédit et délai réel de chaque conteneur du jeu de test
  metrics            : métriques du modèle principal et des versions v1 à v3
  feature_importance : importance de chaque variable du modèle principal

À lancer après ml/train.py (et ml/comparer_versions.py si disponible).
    docker compose exec jupyter python work/ml/enregistrer_mongodb.py
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.append("/home/jovyan/work/spark_jobs")
from spark_session import get_spark

try:
    from pymongo import MongoClient
except ImportError:
    sys.exit("pymongo manque : lancez  docker compose exec jupyter pip install pymongo")

from pyspark.ml import PipelineModel
from pyspark.sql import functions as F

MONGO_URI = "mongodb://mongodb:27017"
BASE = "portflow"
GOLD = "s3a://gold/conteneurs"
FORMAT = "delta"
MODELE = "s3a://models/gbt_v1"
RACINE = Path(__file__).resolve().parent.parent
METRIQUES = RACINE / "docs" / "metriques_v1.json"
COMPARAISON = RACINE / "docs" / "comparaison_versions.json"

if not METRIQUES.exists():
    sys.exit(f"{METRIQUES} introuvable : lancez d'abord ml/train.py")

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=10000)
db = client[BASE]
maintenant = datetime.now(timezone.utc)
spark = get_spark("enregistrer_mongodb")
metriques = json.loads(METRIQUES.read_text(encoding="utf-8"))
version = metriques["version"]

# ------------------------------------------------------------------
# 1. METRICS
# ------------------------------------------------------------------
documents = [{
    "version": version, "type": "modele_principal",
    "semaines_train": metriques["semaines_train"], "semaines_test": metriques["semaines_test"],
    "baseline": metriques["baseline"], "gbt": metriques["gbt"],
    "gain_mae_pct": metriques["gain_mae_pct"], "reglages": metriques["reglages"],
    "enregistre_le": maintenant,
}]
if COMPARAISON.exists():
    for r in json.loads(COMPARAISON.read_text(encoding="utf-8"))["versions"]:
        documents.append({**r, "type": "comparaison_temporelle", "enregistre_le": maintenant})
db.metrics.delete_many({})
db.metrics.insert_many(documents)

# ------------------------------------------------------------------
# 2. FEATURE_IMPORTANCE
# ------------------------------------------------------------------
modele = PipelineModel.load(MODELE)
assembler = [s for s in modele.stages if s.__class__.__name__ == "VectorAssembler"][0]
noms = [c.replace("_idx", "").replace("_imp", "") for c in assembler.getInputCols()]
importances = modele.stages[-1].featureImportances.toArray()
db.feature_importance.delete_many({})
db.feature_importance.insert_many([
    {"version": version, "variable": n, "importance": round(float(i), 5), "rang": rang + 1}
    for rang, (n, i) in enumerate(sorted(zip(noms, importances), key=lambda x: -x[1]))
])

# ------------------------------------------------------------------
# 3. PREDICTIONS (jeu de test du modèle principal)
# ------------------------------------------------------------------
test = (spark.read.format(FORMAT).load(GOLD)
        .filter(F.col("semaine").isin(metriques["semaines_test"]) & (F.col("delai_dedouanement_h") > 0)))
predictions = (modele.transform(test)
               .select("container_id", "num_declaration", "semaine", "type_marchandise",
                       "pays_origine", "agent_declarant", "circuit",
                       F.round("delai_dedouanement_h", 2).alias("delai_reel_h"),
                       F.round(F.expm1("prediction"), 2).alias("delai_predit_h"))
               .withColumn("erreur_h", F.round(F.col("delai_predit_h") - F.col("delai_reel_h"), 2))
               .toPandas())
predictions["version"] = version
db.predictions.delete_many({})
# Passage par JSON : convertit les types numpy en types Python acceptés par MongoDB
db.predictions.insert_many(json.loads(predictions.to_json(orient="records", force_ascii=False)))
db.predictions.create_index("container_id")

# ------------------------------------------------------------------
# 4. FACTEURS ET QUALITÉ (pour le tableau de bord Angular)
# ------------------------------------------------------------------
FACTEURS = RACINE / "docs" / "facteurs.json"
QUALITE = RACINE / "docs" / "rapport_qualite_silver.json"
db.facteurs.delete_many({})
if FACTEURS.exists():
    contenu = json.loads(FACTEURS.read_text(encoding="utf-8"))
    db.facteurs.insert_many(
        [{"facteur": f, "version": version, "lignes": lignes} for f, lignes in contenu["facteurs"].items()]
        + [{"facteur": "_resume", "version": version,
            "delai_moyen_global_h": contenu["delai_moyen_global_h"], "validation": contenu["validation"]}])
db.qualite.delete_many({})
if QUALITE.exists():
    db.qualite.insert_many([{"source": s, **c}
                            for s, c in json.loads(QUALITE.read_text(encoding="utf-8")).items()])

print(f"MongoDB « {BASE} » mis à jour :")
for nom in ["predictions", "metrics", "feature_importance", "facteurs", "qualite"]:
    print(f"  {nom:<20} {db[nom].count_documents({}):>7} documents")
