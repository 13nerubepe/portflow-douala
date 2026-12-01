"""Versionnement hebdomadaire de la table gold avec Delta Lake (time travel).

Recharge la table gold semaine par semaine dans s3a://gold/conteneurs_hebdo :
chaque semaine ajoutée crée une nouvelle version Delta.
  version 0  = semaine 1
  version 1  = semaines 1 à 2
  ...
  version 11 = semaines 1 à 12
On peut ensuite relire « la table telle qu'elle était » à n'importe quelle version.
La correspondance version -> semaine est enregistrée dans docs/versions_gold.json.

Lancement :
    docker compose exec jupyter python work/spark_jobs/04_versionnement.py
"""
import json
import sys
from pathlib import Path

sys.path.append("/home/jovyan/work/spark_jobs")
from spark_session import get_spark
from pyspark.sql import functions as F

GOLD = "s3a://gold/conteneurs"
HEBDO = "s3a://gold/conteneurs_hebdo"
SORTIE = Path(__file__).resolve().parent.parent / "docs" / "versions_gold.json"

spark = get_spark("04_versionnement")
gold = spark.read.format("delta").load(GOLD)
semaines = sorted(r["semaine"] for r in gold.select("semaine").distinct().collect())

# On repart d'une table vide pour que la version 0 corresponde à la première semaine
jvm = spark._jvm
chemin = jvm.org.apache.hadoop.fs.Path(HEBDO)
fs = chemin.getFileSystem(spark._jsc.hadoopConfiguration())
if fs.exists(chemin):
    fs.delete(chemin, True)


def derniere_version():
    return spark.sql(f"DESCRIBE HISTORY delta.`{HEBDO}` LIMIT 1").first()["version"]


# ------------------------------------------------------------------
# 1. CHARGEMENT SEMAINE PAR SEMAINE : UNE VERSION DELTA PAR SEMAINE
# ------------------------------------------------------------------
versions = []
cumul = 0
for semaine in semaines:
    lot = gold.filter(F.col("semaine") == semaine)
    n = lot.count()
    (lot.write.format("delta").mode("append")
        .option("userMetadata", f"ajout de la semaine {semaine}")
        .partitionBy("semaine").save(HEBDO))
    cumul += n
    v = derniere_version()
    versions.append({"version": v, "semaine_ajoutee": semaine,
                     "conteneurs_ajoutes": n, "conteneurs_cumules": cumul})
    print(f"Version {v:>2} : + {semaine} ({n} conteneurs, {cumul} au total)")

# ------------------------------------------------------------------
# 2. HISTORIQUE DE LA TABLE
# ------------------------------------------------------------------
print("\nHistorique Delta de la table :")
(spark.sql(f"DESCRIBE HISTORY delta.`{HEBDO}`")
 .select("version", "timestamp", "operation", "userMetadata",
         F.col("operationMetrics.numOutputRows").alias("lignes_ajoutees"))
 .orderBy("version")
 .show(len(semaines), truncate=False))

# ------------------------------------------------------------------
# 3. TIME TRAVEL : RELIRE D'ANCIENNES VERSIONS
# ------------------------------------------------------------------
print("Time travel : la table telle qu'elle était à chaque version")
for v in [0, len(semaines) // 2, len(semaines) - 1]:
    ancienne = spark.read.format("delta").option("versionAsOf", v).load(HEBDO)
    resume = ancienne.agg(F.count("*").alias("n"), F.max("semaine").alias("derniere")).first()
    print(f"  versionAsOf={v:>2} : {resume['n']:>7} conteneurs, dernière semaine {resume['derniere']}")

SORTIE.parent.mkdir(parents=True, exist_ok=True)
SORTIE.write_text(json.dumps({"table": HEBDO, "versions": versions}, indent=2, ensure_ascii=False),
                  encoding="utf-8")
print(f"\nCorrespondance version -> semaine enregistrée dans {SORTIE}")
print("Versionnement terminé.")
