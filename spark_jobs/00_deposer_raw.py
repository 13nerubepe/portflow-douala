"""Dépose les fichiers bruts générés (data/raw/) dans MinIO (s3a://bronze/raw/).

Remplace le dépôt manuel par la console MinIO : utile pour run_all.sh.
Utilise le système de fichiers de Spark/Hadoop, déjà configuré pour MinIO.

Lancement :
    docker compose exec jupyter python work/spark_jobs/00_deposer_raw.py
"""
import sys
from pathlib import Path

sys.path.append("/home/jovyan/work/spark_jobs")
from spark_session import get_spark

LOCAL = Path(__file__).resolve().parent.parent / "data" / "raw"
DESTINATION = "s3a://bronze/raw/"

fichiers = sorted(p for p in LOCAL.glob("*") if p.suffix in (".csv", ".json"))
if not fichiers:
    sys.exit(f"Aucun fichier dans {LOCAL} : lancez d'abord data_generator/generate.py")

spark = get_spark("00_deposer_raw")
jvm = spark._jvm
Chemin = jvm.org.apache.hadoop.fs.Path
fs = Chemin(DESTINATION).getFileSystem(spark._jsc.hadoopConfiguration())

for f in fichiers:
    # copyFromLocalFile(supprimer_source, ecraser, source, destination)
    fs.copyFromLocalFile(False, True, Chemin(f"file://{f}"), Chemin(DESTINATION + f.name))

print(f"{len(fichiers)} fichiers déposés dans {DESTINATION}")
