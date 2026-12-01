#!/usr/bin/env bash
# Lance tout le projet PortFlow Douala dans l'ordre, dans le conteneur Jupyter.
#
#   docker compose exec jupyter bash work/run_all.sh
#
# Nombre de conteneurs simulés (20 000 par défaut) :
#   docker compose exec -e N_CONTENEURS=100000 jupyter bash work/run_all.sh
set -euo pipefail
cd /home/jovyan/work

etape() { echo; echo "=================================================="; echo "  $1"; echo "=================================================="; }

debut=$(date +%s)

etape "0/10 · Dépendance MongoDB (pymongo)"
pip install --quiet pymongo

etape "1/10 · Génération des données simulées"
python data_generator/generate.py

etape "2/10 · Dépôt des fichiers bruts dans MinIO"
python spark_jobs/00_deposer_raw.py

etape "3/10 · Bronze : ingestion"
python spark_jobs/01_bronze.py

etape "4/10 · Silver : nettoyage et rapport qualité"
python spark_jobs/02_silver.py

etape "5/10 · Gold : jointure, délai et variables"
python spark_jobs/03_gold.py

etape "6/10 · Versionnement hebdomadaire (Delta time travel)"
python spark_jobs/04_versionnement.py

etape "7/10 · Entraînement : baseline et GBT"
python ml/train.py

etape "8/10 · Analyse des facteurs de retard"
python ml/facteurs.py

etape "9/10 · Comparaison des modèles dans le temps"
python ml/comparer_versions.py

etape "10/10 · Enregistrement des résultats dans MongoDB"
python ml/enregistrer_mongodb.py

fin=$(date +%s)
etape "Terminé en $(( (fin - debut) / 60 )) min $(( (fin - debut) % 60 )) s"
echo "Résultats : docs/ (rapport qualité, métriques, comparaison) et docs/figures/ (graphiques)"
