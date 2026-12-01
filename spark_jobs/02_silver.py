"""Étape SILVER : nettoyage des 3 sources.

Pour chaque source lue en bronze :
  - normalise l'identifiant conteneur (MSKU1234567 partout) ;
  - convertit les 3 formats de date en timestamp ;
  - type les colonnes (nombres, textes) ;
  - supprime les doublons ;
  - isole les lignes invalides dans s3a://silver/rejets_<source>.
Produit aussi un rapport qualité : docs/rapport_qualite_silver.json

Lancement :
    docker compose exec jupyter python work/spark_jobs/02_silver.py
"""
import json
import sys
from pathlib import Path

sys.path.append("/home/jovyan/work/spark_jobs")
from spark_session import get_spark
from pyspark.sql import functions as F

BRONZE = "s3a://bronze/"
SILVER = "s3a://silver/"
FORMAT = "delta"
RAPPORT = Path(__file__).resolve().parent.parent / "docs" / "rapport_qualite_silver.json"

FORMAT_ID = "^[A-Z]{4}[0-9]{7}$"          # norme ISO 6346 : 4 lettres + 7 chiffres
EVENEMENTS = ["DECHARGEMENT", "MISE_EN_PARC", "DEPLACEMENT", "SORTIE"]

spark = get_spark("02_silver")


def normaliser_id(colonne):
    """msku-123456-7, MSKU 1234567, MSKU1234567 -> MSKU1234567."""
    return F.regexp_replace(F.upper(F.trim(F.col(colonne))), "[^A-Z0-9]", "")


def texte(colonne):
    """Supprime les espaces autour d'un texte ; une chaîne vide devient null."""
    c = F.trim(F.col(colonne))
    return F.when(c == "", None).otherwise(c)


def nettoyer(nom, df, cles_doublons, regles):
    """Supprime les doublons, sépare lignes valides et rejetées, écrit en silver.

    regles : liste de (motif, condition_de_rejet).
    Renvoie les chiffres du rapport qualité pour cette source.
    """
    lues = df.count()
    df = df.dropDuplicates(cles_doublons)
    apres_doublons = df.count()

    # Le motif de rejet est la première règle non respectée
    motif = F.lit(None).cast("string")
    for libelle, condition in reversed(regles):
        motif = F.when(condition, F.lit(libelle)).otherwise(motif)
    df = df.withColumn("_motif_rejet", motif).cache()

    valides = df.filter(F.col("_motif_rejet").isNull()).drop("_motif_rejet")
    rejets = df.filter(F.col("_motif_rejet").isNotNull())

    (valides.write.format(FORMAT).mode("overwrite").option("overwriteSchema", "true")
     .partitionBy("semaine").save(SILVER + nom))
    (rejets.write.format(FORMAT).mode("overwrite").option("overwriteSchema", "true")
     .save(SILVER + "rejets_" + nom))

    detail_rejets = {r["_motif_rejet"]: r["count"] for r in rejets.groupBy("_motif_rejet").count().collect()}
    chiffres = {
        "lignes_lues": lues,
        "doublons_supprimes": lues - apres_doublons,
        "lignes_rejetees": sum(detail_rejets.values()),
        "motifs_de_rejet": detail_rejets,
        "lignes_ecrites": valides.count(),
    }
    df.unpersist()
    print(f"\n{nom.upper()} : {chiffres}")
    return chiffres


rapport = {}

# ------------------------------------------------------------------
# 1. DOUANE
# ------------------------------------------------------------------
douane = (spark.read.format(FORMAT).load(BRONZE + "douane")
          .withColumn("num_declaration", texte("num_declaration"))
          .withColumn("container_id", normaliser_id("container_id"))
          .withColumn("date_depot", F.to_timestamp(F.trim("date_depot"), "dd/MM/yyyy HH:mm"))
          .withColumn("date_mainlevee", F.to_timestamp(F.trim("date_mainlevee"), "dd/MM/yyyy HH:mm"))
          .withColumn("code_sh", texte("code_sh"))
          .withColumn("type_marchandise", texte("type_marchandise"))
          .withColumn("pays_origine", texte("pays_origine"))
          .withColumn("agent_declarant", F.upper(texte("agent_declarant")))
          .withColumn("valeur_cfa", F.col("valeur_cfa").cast("double"))
          .withColumn("poids_kg", F.col("poids_kg").cast("double"))
          .withColumn("circuit", F.lower(texte("circuit"))))

rapport["douane"] = nettoyer("douane", douane, ["num_declaration"], [
    ("identifiant conteneur invalide", ~F.col("container_id").rlike(FORMAT_ID) | F.col("container_id").isNull()),
    ("date de dépôt illisible", F.col("date_depot").isNull()),
    ("date de mainlevée illisible", F.col("date_mainlevee").isNull()),
    ("circuit inconnu", ~F.col("circuit").isin("vert", "jaune", "rouge") | F.col("circuit").isNull()),
])

# ------------------------------------------------------------------
# 2. MANUTENTION
# ------------------------------------------------------------------
manutention = (spark.read.format(FORMAT).load(BRONZE + "manutention")
               .withColumn("container_id", normaliser_id("container_id"))
               .withColumn("event_type", F.upper(texte("event_type")))
               .withColumn("timestamp", F.to_timestamp(F.trim("timestamp"), "yyyy-MM-dd'T'HH:mm:ss"))
               .withColumn("zone_parc", F.upper(texte("zone_parc")))
               .withColumn("navire", texte("navire"))
               .withColumn("type_conteneur", F.upper(texte("type_conteneur"))))

rapport["manutention"] = nettoyer("manutention", manutention, ["container_id", "event_type", "timestamp"], [
    ("identifiant conteneur invalide", ~F.col("container_id").rlike(FORMAT_ID) | F.col("container_id").isNull()),
    ("date illisible", F.col("timestamp").isNull()),
    ("type d'événement inconnu", ~F.col("event_type").isin(EVENEMENTS) | F.col("event_type").isNull()),
])

# ------------------------------------------------------------------
# 3. SCANNING
# ------------------------------------------------------------------
scanning = (spark.read.format(FORMAT).load(BRONZE + "scanning")
            .withColumn("container_id", normaliser_id("id_conteneur"))
            .drop("id_conteneur")
            .withColumn("date_scan", F.timestamp_seconds(F.trim("date_scan").cast("long")))
            .withColumn("resultat", F.upper(texte("resultat")))
            .withColumn("inspection_physique", F.upper(texte("inspection_physique")))
            .withColumn("duree_inspection_h", F.col("duree_inspection_h").cast("double")))

rapport["scanning"] = nettoyer("scanning", scanning, ["container_id"], [
    ("identifiant conteneur invalide", ~F.col("container_id").rlike(FORMAT_ID) | F.col("container_id").isNull()),
    ("date de scan illisible", F.col("date_scan").isNull()),
    ("résultat inconnu", ~F.col("resultat").isin("OK", "SUSPECT") | F.col("resultat").isNull()),
])

# ------------------------------------------------------------------
# 4. RAPPORT QUALITÉ
# ------------------------------------------------------------------
RAPPORT.parent.mkdir(parents=True, exist_ok=True)
RAPPORT.write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")

print("\n================ RAPPORT QUALITÉ ================")
print(f"{'Source':<13}{'Lues':>8}{'Doublons':>10}{'Rejets':>8}{'Écrites':>9}")
for nom, c in rapport.items():
    print(f"{nom:<13}{c['lignes_lues']:>8}{c['doublons_supprimes']:>10}"
          f"{c['lignes_rejetees']:>8}{c['lignes_ecrites']:>9}")
print(f"\nRapport enregistré dans {RAPPORT}")
print("Étape silver terminée.")
