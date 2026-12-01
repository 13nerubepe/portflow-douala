# Brouillon du rapport · parties de la personne B

Parties 1, 3, 5 et 6 du rapport. Les valeurs entre crochets `[…]` sont à remplir
après le lancement final (`run_all.sh`), à partir des fichiers indiqués.

---

## 1. Introduction

Le Port Autonome de Douala est la principale porte d'entrée maritime du Cameroun et
dessert aussi plusieurs pays enclavés d'Afrique centrale. Chaque jour, des centaines de
conteneurs y transitent. Le temps nécessaire pour les dédouaner pèse directement sur les
coûts des importateurs et sur la fluidité du port.

Les informations sur un conteneur sont dispersées entre trois systèmes : la douane
(déclaration, marchandise, agent), la manutention (déchargement, mise en parc,
déplacements, sortie) et le scanning (passage au scanner, inspection). Ces systèmes
utilisent des formats différents et aucun ne voit le parcours complet d'un conteneur.

**Problématique.** Comment fusionner des données portuaires hétérogènes à grande échelle
pour prédire le délai de dédouanement d'un conteneur et identifier les facteurs qui le
prolongent ?

**Objectifs.**
1. Construire un pipeline Big Data multi-sources (Spark SQL, Delta Lake, MinIO).
2. Prédire le délai de dédouanement avec un modèle Gradient Boosted Trees (Spark MLlib).
3. Identifier les facteurs qui allongent le plus les délais : type de marchandise, pays
   d'origine, agent déclarant.
4. Versionner les données par semaine pour comparer les modèles dans le temps.

---

## 3. Données simulées

Les données réelles du Port Autonome de Douala n'étant pas publiques, nous avons écrit un
générateur (`data_generator/generate.py`) qui produit trois sources conformes à un contrat
de données fixé avant le développement :

| Source | Format | Contenu | Volume |
|---|---|---|---|
| Douane | CSV, virgule | une ligne par déclaration (11 colonnes) | [nombre] lignes |
| Manutention | JSON, un événement par ligne | 3 à 7 événements par conteneur | [nombre] lignes |
| Scanning | CSV, point-virgule | une ligne par conteneur scanné | [nombre] lignes |

Volumes : voir `docs/rapport_qualite_silver.json` (« lignes_lues »).

Les données couvrent 12 semaines (2026-W40 à 2026-W51) et [N] conteneurs. Le délai de
dédouanement est calculé par des règles explicites : un délai de base de l'ordre de 48 h,
augmenté selon le circuit douanier (jaune, rouge), l'inspection physique, la nature de la
marchandise, le pays d'origine, l'agent déclarant, le jour du dépôt et l'encombrement du
parc. Le détail figure en annexe (`docs/hypotheses_simulation.md`).

Pour rendre l'intégration réaliste, des **défauts volontaires** ont été introduits :
identifiant du conteneur écrit de trois façons différentes, trois formats de date,
2 % de lignes en double, 3 % de valeurs manquantes, 2 % de conteneurs absents du
scanning et 0,5 % d'identifiants invalides.

**Limite assumée.** Les catégories « à risque » (8 agents lents, 3 pays, 3 marchandises
sensibles) sont des choix arbitraires. Le modèle retrouvera ces règles : nous nous en
servons comme preuve que la chaîne fonctionne, et non comme conclusion sur le port réel.

---

## 5. Modélisation

**Variables.** Le modèle utilise uniquement des informations connues au moment du dépôt
de la déclaration : marchandise, pays, agent, circuit, type de conteneur, résultat du scan,
valeur, poids, valeur au kilo, jour et mois du dépôt, attente avant dépôt, occupation du
parc, et l'historique de l'agent calculé sur les semaines précédentes. La date de
mainlevée, la durée de l'inspection et le nombre de déplacements sont exclus, car ils ne
sont connus qu'après coup (fuite de données).

**Cible.** Les délais sont très asymétriques. Le modèle prédit donc log(1 + délai) ; les
prédictions sont ensuite reconverties en heures pour le calcul des métriques.

**Découpage temporel.** Entraînement sur les semaines 2026-W40 à W48 ([n] conteneurs),
test sur les semaines W49 à W51 ([n] conteneurs). Un découpage aléatoire aurait permis au
modèle de « voir le futur ».

**Baseline.** Délai médian observé pour chaque couple (marchandise, circuit).

**Modèle.** Pipeline Spark MLlib : `StringIndexer` (variables texte), `Imputer` (valeurs
manquantes, par la médiane), `VectorAssembler`, puis `GBTRegressor`. Les hyperparamètres
(profondeur, nombre d'arbres, pas d'apprentissage) sont choisis par `TrainValidationSplit`
sur 8 combinaisons.

**Résultats** (source : `docs/metriques_v1.json`) :

| Modèle | MAE (h) | RMSE (h) | R² |
|---|---|---|---|
| Baseline | [ ] | [ ] | [ ] |
| GBT | [ ] | [ ] | [ ] |

Le GBT réduit l'erreur moyenne de [gain_mae_pct] % par rapport à la baseline.
Réglages retenus : maxDepth = [ ], maxIter = [ ], stepSize = [ ].

À titre indicatif, sur un essai à 5 000 conteneurs, la baseline obtenait une MAE de 29 h
et le GBT de 24 h (R² 0,73), soit environ 19 % d'erreur en moins.

---

## 6. Facteurs qui allongent les délais

**Importance des variables** (figure `docs/figures/importance_variables.png`). Les
variables les plus utilisées par le modèle sont [à compléter : en pratique l'agent
déclarant, le circuit, le pays d'origine et la marchandise].

**Analyse par facteur.** Pour chaque modalité ayant au moins 30 dossiers, nous comparons
le délai moyen au délai moyen général, avec un intervalle de confiance à 95 %
(figures `top_marchandises.png`, `top_pays.png`, `top_agents.png`).

- **Marchandises** : [les 3 premières] ajoutent environ [x] h au délai moyen.
- **Pays d'origine** : [les 3 premiers] ajoutent environ [x] h.
- **Agents déclarants** : [les agents en tête] ajoutent jusqu'à [x] h.

**Validation par la simulation** (sortie de `ml/facteurs.py`) :

| Règle codée dans la simulation | Retrouvée ? |
|---|---|
| 8 agents lents (× 1,4) | [x / 8 dans le top 8] |
| 3 pays à contrôle renforcé (× 1,2) | [x / 3 dans le top 3] |
| 3 marchandises sensibles (× 1,3) | [x / 3 dans le top 3] |
| Circuit rouge (+ 48 à 96 h) | [oui / non : voir `delai_par_circuit.png`] |
| Dépôt vendredi ou samedi (+ 24 à 48 h) | [oui / non : voir `delai_par_jour.png`] |

**Recommandations** (valables si les mêmes effets étaient observés sur données réelles) :
1. Accompagner les agents déclarants dont les délais sont durablement supérieurs à la moyenne.
2. Renforcer les équipes d'inspection pour les circuits rouges et les marchandises sensibles.
3. Éviter l'accumulation des dépôts en fin de semaine (traitement le samedi, rendez-vous).
4. Utiliser la prédiction pour prévenir les importateurs d'un délai probablement long dès le dépôt.
