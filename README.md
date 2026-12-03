# PortFlow Douala

Projet 02 · IND5049 · M2 Data Science · Institut Supérieur Saint Jean, Yaoundé · Groupe 6
EBANGA MBALLA Télèsphore Jim Rolin (2526m403) · NGONO BEPE Marguerite Claudelle (2526m421)

Pipeline Big Data qui fusionne trois sources de données portuaires (douane, manutention,
scanning), reconstitue le parcours de chaque conteneur au Port de Douala, **prédit le délai
de dédouanement** et identifie les facteurs qui l'allongent : type de marchandise, pays
d'origine, agent déclarant.

> Les données sont **simulées** (`data_generator/`) : les règles sont décrites dans
> [`docs/hypotheses_simulation.md`](docs/hypotheses_simulation.md).

## Architecture

```
data_generator/generate.py          3 sources brutes, 12 semaines, défauts volontaires
        │
        ▼  spark_jobs/00_deposer_raw.py
MinIO  bronze/raw/                   fichiers CSV et JSON
        │  spark_jobs/01_bronze.py   ingestion sans correction
        ▼
       bronze/<source>               tables Delta brutes
        │  spark_jobs/02_silver.py   identifiants, dates, types, doublons, rejets
        ▼
       silver/<source>               tables Delta propres (+ silver/rejets_<source>)
        │  spark_jobs/03_gold.py     séquence, jointure, délai, variables
        ▼
       gold/conteneurs               une ligne par conteneur
        │  spark_jobs/04_versionnement.py   une version Delta par semaine (time travel)
        ▼
       gold/conteneurs_hebdo
        │  ml/train.py · ml/facteurs.py · ml/comparer_versions.py
        ▼
MinIO  models/                       modèles GBT (Spark MLlib)
MongoDB portflow                     predictions · metrics · feature_importance
```

| Outil | Rôle |
|---|---|
| Docker Compose | lance MinIO, MongoDB et Jupyter + Spark en une commande |
| MinIO (image `pgsty/silo`) | stockage S3 local : buckets `bronze`, `silver`, `gold`, `models` |
| Spark SQL 3.5 | nettoyage, jointures, reconstitution des séquences |
| Delta Lake 3.2 | tables versionnées, *time travel* |
| Spark MLlib (GBT) | prédiction du délai de dédouanement |
| MongoDB 7 | stockage des résultats |

> L'image officielle `minio/minio` a été retirée de Docker Hub : le projet utilise `pgsty/silo`,
> une version communautaire compatible (mêmes ports, mêmes commandes).

## Prérequis

- Docker Desktop (Docker Compose v2), au moins **8 Go de RAM** et **10 Go libres** sur le disque
- Git
- Une connexion internet au premier lancement (images Docker et bibliothèques Delta/S3)

## Lancement en 4 étapes

1. **Récupérer le projet**
   ```bash
   git clone https://github.com/13nerubepe/portflow-douala.git
   cd portflow-douala
   ```
2. **Créer le fichier `.env`** (il n'est pas sur GitHub)
   ```
   MINIO_ROOT_USER=minioadmin
   MINIO_ROOT_PASSWORD=minioadmin123
   ```
   Sous PowerShell : `Set-Content .env "MINIO_ROOT_USER=minioadmin``nMINIO_ROOT_PASSWORD=minioadmin123"`
3. **Démarrer les services**
   ```bash
   docker compose up -d
   ```
4. **Lancer tout le pipeline**
   ```bash
   docker compose exec jupyter bash work/run_all.sh
   ```
   Avec un autre nombre de conteneurs (20 000 par défaut) :
   ```bash
   docker compose exec -e N_CONTENEURS=100000 jupyter bash work/run_all.sh
   ```

## Tableau de bord (Angular)

Une interface web présente les résultats : chiffres clés, facteurs de retard, prédictions
conteneur par conteneur, qualité des données et versions du modèle. Elle est construite avec
Angular et PrimeNG à partir du template [Sakai](https://github.com/primefaces/sakai-ng) (licence MIT),
et lit les résultats dans MongoDB grâce à une petite API FastAPI.

```
MongoDB (résultats de run_all.sh)  →  api/ (FastAPI, port 8000)  →  dashboard/ (Angular, port 4200)
```

À lancer **après** `run_all.sh` (il faut que MongoDB contienne les résultats) :

```bash
docker compose --profile interface up -d --build
```

Puis ouvrir **http://localhost:4200**. La documentation de l'API est sur http://localhost:8000/docs.

> Le premier lancement construit deux images (environ 1 à 2 Go d'espace disque pendant la construction).
> Sans `--profile interface`, `docker compose up -d` ne lance que le pipeline, comme avant.

**Développement sans Docker** (Node.js 20 ou plus) :

```bash
cd dashboard
npm install
npm start            # http://localhost:4200, les appels /api vont vers http://localhost:8000
```

| Page | Contenu |
|---|---|
| Tableau de bord | conteneurs analysés, délai moyen, erreur du modèle, gain sur la baseline, importances, délai par circuit, validation |
| Facteurs de retard | top 10 et tableau complet par marchandise, pays ou agent, avec intervalle de confiance |
| Prédictions | tableau paginé et filtrable : délai réel, délai prédit et erreur de chaque conteneur |
| Qualité des données | lignes lues, doublons, rejets et lignes propres par source |
| Versions du modèle | modèles v1 à v3 entraînés par time travel Delta |

## PC avec peu de mémoire (4 Go de RAM)

Réduisez la mémoire de Spark, le nombre de conteneurs et le réglage du modèle :

```bash
docker compose exec -d -e N_CONTENEURS=2000 -e SPARK_DRIVER_MEMORY=1g -e GRILLE_RAPIDE=1 jupyter bash -c "bash work/run_all.sh > work/run_all.log 2>&1"
```

Avant de lancer l'interface, arrêtez Jupyter pour libérer de la mémoire :
`docker compose stop jupyter`, puis `docker compose --profile interface up -d --build`.

## Adresses utiles

| Service | Adresse | Accès |
|---|---|---|
| Console MinIO | http://localhost:9001 | identifiants du fichier `.env` |
| Jupyter | http://localhost:8888 | jeton : `portflow` |
| Interface Spark (pendant un calcul) | http://localhost:4040 | — |
| MongoDB | mongodb://localhost:27017 | base `portflow` |
| Tableau de bord | http://localhost:4200 | avec `--profile interface` |
| API | http://localhost:8000/docs | avec `--profile interface` |

## Lancer une étape seule

```bash
docker compose exec jupyter python work/spark_jobs/02_silver.py
```

| Ordre | Script | Produit |
|---|---|---|
| 1 | `data_generator/generate.py` | `data/raw/` : 36 fichiers (3 sources × 12 semaines) |
| 2 | `spark_jobs/00_deposer_raw.py` | `bronze/raw/` dans MinIO |
| 3 | `spark_jobs/01_bronze.py` | `bronze/douane`, `bronze/manutention`, `bronze/scanning` |
| 4 | `spark_jobs/02_silver.py` | tables silver, rejets, `docs/rapport_qualite_silver.json` |
| 5 | `spark_jobs/03_gold.py` | `gold/conteneurs` |
| 6 | `spark_jobs/04_versionnement.py` | `gold/conteneurs_hebdo` (12 versions), `docs/versions_gold.json` |
| 7 | `ml/train.py` | `models/gbt_v1`, `docs/metriques_v1.json` |
| 8 | `ml/facteurs.py` | graphiques dans `docs/figures/` |
| 9 | `ml/comparer_versions.py` | `docs/comparaison_versions.json`, `docs/figures/evolution_mae.png` |
| 10 | `ml/enregistrer_mongodb.py` | collections MongoDB |

Le notebook `notebooks/01_exploration.ipynb` explore la table gold (à ouvrir dans Jupyter).

## Structure du dépôt

```
portflow-douala/
├── docker-compose.yml        services MinIO, MongoDB, Jupyter + Spark
├── run_all.sh                tout le pipeline dans l'ordre
├── data_generator/           referentiels.py, generate.py
├── spark_jobs/               spark_session.py, 00 à 04
├── ml/                       train.py, facteurs.py, comparer_versions.py, enregistrer_mongodb.py
├── notebooks/                exploration
├── tests/echantillon/        3 petits fichiers de test au format du contrat
└── docs/                     hypothèses, rapport qualité, métriques, figures
```

## Choix importants

- **Découpage temporel** : entraînement sur les 9 premières semaines, test sur les 3 dernières.
- **Pas de fuite de données** : seules les informations connues au dépôt de la déclaration
  servent au modèle ; l'historique des agents n'utilise que les semaines précédentes.
- **Cible** : log(1 + délai), puis retour en heures pour les métriques (MAE, RMSE, R²).
- **Baseline** : délai médian par (marchandise, circuit) ; le GBT doit faire mieux.

## Dépannage

| Problème | Solution |
|---|---|
| Docker Desktop se ferme au téléchargement | `wsl --shutdown`, relancer Docker Desktop, puis `docker compose up -d` |
| `pull access denied for minio/minio` | utiliser l'image `pgsty/silo` (déjà dans `docker-compose.yml`) |
| Jupyter demande un mot de passe | saisir `portflow` |
| `Path does not exist: s3a://...` | lancer les étapes précédentes, dans l'ordre |
| Calcul très long | réduire `N_CONTENEURS` (par exemple 5 000) |
