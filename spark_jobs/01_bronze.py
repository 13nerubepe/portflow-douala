"""Étape BRONZE : ingestion des fichiers bruts en tables Delta, sans correction.

Lit les 3 sources déposées dans s3a://bronze/raw/ et les range telles quelles
dans s3a://bronze/<source>, avec 4 colonnes techniques et une partition par semaine.

Lancement :
    docker compose exec jupyter python work/spark_jobs/01_bronze.py
"""
import sys

sys.path.append("/home/jovyan/work/spark_jobs")
from spark_session import get_spark
from pyspark.sql import functions as F

RAW = "s3a://bronze/raw/"
BRONZE = "s3a://bronze/"

# Comment lire chaque source (voir le contrat de données)
SOURCES = {
    "douane":      {"fichiers": "douane_*.csv",       "format": "csv",
                    "options": {"header": "true", "sep": ","}},
    "manutention": {"fichiers": "manutention_*.json", "format": "json",
                    "options": {"primitivesAsString": "true"}},
    "scanning":    {"fichiers": "scanning_*.csv",     "format": "csv",
                    "options": {"header": "true", "sep": ";"}},
}

spark = get_spark("01_bronze")

for nom, cfg in SOURCES.items():
    # 1. Lire tous les fichiers de la source (toutes les semaines).
    #    Pas d'inferSchema : en bronze, tout reste en texte.
    df = (spark.read.format(cfg["format"])
          .options(**cfg["options"])
          .load(RAW + cfg["fichiers"]))

    # 2. Ajouter les colonnes techniques
    df = (df
          .withColumn("_source", F.lit(nom))
          .withColumn("_fichier", F.input_file_name())
          .withColumn("_ingestion_ts", F.current_timestamp())
          .withColumn("semaine", F.regexp_extract("_fichier", r"(\d{4}-W\d{2})", 1)))

    # 3. Écrire en Delta, une partition par semaine
    (df.write.format("delta")
       .mode("overwrite")
       .option("overwriteSchema", "true")
       .partitionBy("semaine")
       .save(BRONZE + nom))

    # 4. Contrôle
    print(f"\n{nom} : {df.count()} lignes écrites dans {BRONZE + nom}")
    df.groupBy("semaine").count().orderBy("semaine").show()

print("Étape bronze terminée.")
