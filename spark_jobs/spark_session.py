import glob
import os
import sys

# Dans l'image jupyter/pyspark-notebook, Spark est installé dans /usr/local/spark,
# mais il n'est ajouté au chemin de Python qu'au démarrage du notebook.
# Un script lancé avec « docker compose exec ... python » ne le trouve donc pas :
# on l'ajoute ici, avant d'importer pyspark.
SPARK_HOME = os.environ.setdefault("SPARK_HOME", "/usr/local/spark")
for chemin in [os.path.join(SPARK_HOME, "python")] + glob.glob(
        os.path.join(SPARK_HOME, "python", "lib", "py4j-*-src.zip")):
    if os.path.exists(chemin) and chemin not in sys.path:
        sys.path.insert(0, chemin)

from pyspark.sql import SparkSession  # noqa: E402


def get_spark(app_name="portflow"):
    """Démarre une session Spark configurée pour Delta Lake et MinIO."""
    spark = (
        SparkSession.builder
        .appName(app_name)
        .master("local[*]")
        # 1. Télécharger les bibliothèques Delta Lake et S3
        .config("spark.jars.packages",
                "io.delta:delta-spark_2.12:3.2.0,"
                "org.apache.hadoop:hadoop-aws:3.3.4")
        # 2. Activer Delta Lake
        .config("spark.sql.extensions",
                "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog",
                "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        # 3. Se connecter à MinIO
        .config("spark.hadoop.fs.s3a.endpoint", "http://minio:9000")
        .config("spark.hadoop.fs.s3a.access.key", os.environ["MINIO_ROOT_USER"])
        .config("spark.hadoop.fs.s3a.secret.key", os.environ["MINIO_ROOT_PASSWORD"])
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
        .config("spark.hadoop.fs.s3a.impl",
                "org.apache.hadoop.fs.s3a.S3AFileSystem")
        # 4. Réglages généraux
        .config("spark.sql.session.timeZone", "UTC")
        # Mémoire de Spark : 2g par défaut, 1g sur un PC à 4 Go de RAM
        # (docker compose exec -e SPARK_DRIVER_MEMORY=1g ...)
        .config("spark.driver.memory", os.environ.get("SPARK_DRIVER_MEMORY", "2g"))
        # Petites données : 16 partitions au lieu de 200, moins de mémoire et plus rapide
        .config("spark.sql.shuffle.partitions", os.environ.get("SPARK_PARTITIONS", "16"))
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark