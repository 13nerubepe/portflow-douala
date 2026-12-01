"""Étape GOLD : une ligne par conteneur, prête pour le modèle.

  1. Reconstitue la séquence d'opérations de chaque conteneur (manutention).
  2. Rejoint douane + manutention + scanning et calcule le délai de dédouanement.
  3. Ajoute les variables explicatives (jour du dépôt, occupation du parc,
     historique de l'agent...).
  4. Écrit s3a://gold/conteneurs, partitionné par semaine.

Lancement :
    docker compose exec jupyter python work/spark_jobs/03_gold.py
"""
import sys

sys.path.append("/home/jovyan/work/spark_jobs")
from spark_session import get_spark
from pyspark.sql import Window
from pyspark.sql import functions as F

SILVER = "s3a://silver/"
GOLD = "s3a://gold/conteneurs"
FORMAT = "delta"

spark = get_spark("03_gold")

for nom in ["douane", "manutention", "scanning"]:
    spark.read.format(FORMAT).load(SILVER + nom).createOrReplaceTempView("silver_" + nom)

# ------------------------------------------------------------------
# 1. SÉQUENCE D'OPÉRATIONS DE CHAQUE CONTENEUR (A10)
# ------------------------------------------------------------------
manutention_agregee = spark.sql("""
    SELECT container_id,
           sort_array(collect_list(struct(timestamp, event_type, zone_parc))) AS sequence,
           MIN(CASE WHEN event_type = 'DECHARGEMENT' THEN timestamp END) AS t_dechargement,
           MIN(CASE WHEN event_type = 'MISE_EN_PARC' THEN timestamp END) AS t_mise_en_parc,
           MAX(CASE WHEN event_type = 'SORTIE'       THEN timestamp END) AS t_sortie,
           COUNT(CASE WHEN event_type = 'DEPLACEMENT' THEN 1 END)        AS nb_deplacements,
           FIRST(navire, true)         AS navire,
           FIRST(type_conteneur, true) AS type_conteneur
    FROM silver_manutention
    GROUP BY container_id
""")
# Lecture humaine du parcours : DECHARGEMENT > MISE_EN_PARC > ... > SORTIE
manutention_agregee = manutention_agregee.withColumn(
    "parcours", F.concat_ws(" > ", F.col("sequence.event_type")))
manutention_agregee.createOrReplaceTempView("manutention_agregee")

# ------------------------------------------------------------------
# 2. JOINTURE DES 3 SOURCES ET CALCUL DU DÉLAI (A11)
# ------------------------------------------------------------------
jointure = spark.sql("""
    SELECT d.num_declaration, d.container_id, d.semaine,
           d.date_depot, d.date_mainlevee,
           d.code_sh, d.type_marchandise, d.pays_origine, d.agent_declarant,
           d.valeur_cfa, d.poids_kg, d.circuit,
           m.navire, m.type_conteneur, m.t_dechargement, m.t_mise_en_parc, m.t_sortie,
           m.nb_deplacements, m.sequence, m.parcours,
           s.date_scan, s.resultat, s.inspection_physique, s.duree_inspection_h,
           (unix_timestamp(d.date_mainlevee) - unix_timestamp(d.date_depot)) / 3600
               AS delai_dedouanement_h
    FROM silver_douane d
    LEFT JOIN manutention_agregee m ON d.container_id = m.container_id
    LEFT JOIN silver_scanning s     ON d.container_id = s.container_id
""").cache()

# Contrôles
nb_declarations = spark.table("silver_douane").count()
nb_jointure = jointure.count()
print(f"Déclarations en silver : {nb_declarations} · lignes après jointure : {nb_jointure}")
if nb_jointure != nb_declarations:
    raise ValueError("La jointure a créé des doublons : un container_id n'est pas unique.")

sans_manutention = jointure.filter(F.col("t_dechargement").isNull()).count()
sans_scan = jointure.filter(F.col("date_scan").isNull()).count()
print(f"Sans correspondance manutention : {sans_manutention} ({100 * sans_manutention / nb_jointure:.1f} %)")
print(f"Sans correspondance scanning    : {sans_scan} ({100 * sans_scan / nb_jointure:.1f} %)")

aberrants = jointure.filter(F.col("delai_dedouanement_h").isNull() | (F.col("delai_dedouanement_h") <= 0))
nb_aberrants = aberrants.count()
print(f"Délais nuls, négatifs ou absents écartés : {nb_aberrants}")
gold = jointure.filter(F.col("delai_dedouanement_h") > 0)

# ------------------------------------------------------------------
# 3. VARIABLES EXPLICATIVES (A12)
# ------------------------------------------------------------------
# 3a. Calendrier et valeur
gold = (gold
        .withColumn("jour_semaine_depot", F.dayofweek("date_depot"))     # 1 = dimanche ... 7 = samedi
        .withColumn("mois_depot", F.month("date_depot"))
        .withColumn("attente_avant_depot_h",
                    (F.unix_timestamp("date_depot") - F.unix_timestamp("t_dechargement")) / 3600)
        .withColumn("valeur_par_kg", F.col("valeur_cfa") / F.col("poids_kg")))

# 3b. Occupation du parc : conteneurs présents dans le parc le jour du dépôt
#     (mis en parc avant la fin de la journée et pas encore sortis au début de la journée)
jours = gold.select(F.to_date("date_depot").alias("jour")).distinct()
presences = spark.table("manutention_agregee").select("container_id", "t_mise_en_parc", "t_sortie")
occupation = (jours.crossJoin(F.broadcast(presences))
              .filter((F.col("t_mise_en_parc") < F.date_add("jour", 1)) &
                      (F.col("t_sortie").isNull() | (F.col("t_sortie") >= F.col("jour").cast("timestamp"))))
              .groupBy("jour").agg(F.count("*").alias("occupation_parc")))
gold = (gold.withColumn("jour", F.to_date("date_depot"))
        .join(occupation, "jour", "left")
        .fillna({"occupation_parc": 0})
        .drop("jour"))

# 3c. Historique de l'agent : uniquement les semaines PRÉCÉDENTES (pas de fuite de données)
semaines = sorted(r["semaine"] for r in gold.select("semaine").distinct().collect())
numeros = spark.createDataFrame([(s, i + 1) for i, s in enumerate(semaines)], ["semaine", "semaine_num"])
gold = gold.join(F.broadcast(numeros), "semaine")

par_agent_semaine = (gold.groupBy("agent_declarant", "semaine_num")
                     .agg(F.sum("delai_dedouanement_h").alias("somme_delais"),
                          F.count("*").alias("nb_dossiers")))
avant = (Window.partitionBy("agent_declarant").orderBy("semaine_num")
         .rowsBetween(Window.unboundedPreceding, -1))
historique = (par_agent_semaine
              .withColumn("agent_volume_hist", F.sum("nb_dossiers").over(avant))
              .withColumn("agent_delai_moyen_hist", F.sum("somme_delais").over(avant) / F.col("agent_volume_hist"))
              .select("agent_declarant", "semaine_num", "agent_delai_moyen_hist", "agent_volume_hist"))
gold = (gold.join(historique, ["agent_declarant", "semaine_num"], "left")
        .fillna({"agent_volume_hist": 0}))
# agent_delai_moyen_hist reste vide la première semaine d'un agent : le modèle le complétera (Imputer)

# ------------------------------------------------------------------
# 4. ÉCRITURE DE LA TABLE GOLD
# ------------------------------------------------------------------
colonnes = [
    # identification
    "num_declaration", "container_id", "semaine", "semaine_num",
    # dates
    "date_depot", "date_mainlevee", "t_dechargement", "t_mise_en_parc", "t_sortie", "date_scan",
    # variables explicatives
    "type_marchandise", "code_sh", "pays_origine", "agent_declarant", "circuit",
    "type_conteneur", "navire", "resultat", "inspection_physique",
    "valeur_cfa", "poids_kg", "valeur_par_kg",
    "jour_semaine_depot", "mois_depot", "attente_avant_depot_h", "occupation_parc",
    "agent_delai_moyen_hist", "agent_volume_hist",
    # connues après le dépôt : gardées pour l'analyse, PAS pour le modèle
    "duree_inspection_h", "nb_deplacements", "sequence", "parcours",
    # cible
    "delai_dedouanement_h",
]
gold = gold.select(*colonnes)

(gold.write.format(FORMAT).mode("overwrite").option("overwriteSchema", "true")
 .partitionBy("semaine").save(GOLD))

# ------------------------------------------------------------------
# 5. RÉSUMÉ
# ------------------------------------------------------------------
resultat = spark.read.format(FORMAT).load(GOLD)
print(f"\nTable gold : {resultat.count()} conteneurs écrits dans {GOLD}")
resultat.groupBy("semaine").count().orderBy("semaine").show(60)
resultat.select(F.round(F.avg("delai_dedouanement_h"), 1).alias("delai_moyen_h"),
                F.round(F.expr("percentile_approx(delai_dedouanement_h, 0.5)"), 1).alias("delai_median_h"),
                F.min("delai_dedouanement_h").alias("min_h"),
                F.max("delai_dedouanement_h").alias("max_h")).show()
resultat.select("container_id", "circuit", "parcours", "occupation_parc",
                "agent_delai_moyen_hist", "delai_dedouanement_h").show(5, truncate=False)
print("Étape gold terminée.")
