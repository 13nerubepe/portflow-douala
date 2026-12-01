# Hypothèses de simulation · PortFlow Douala

Les données de ce projet sont **simulées** par `data_generator/generate.py`.
Elles ne proviennent pas du Port Autonome de Douala, dont les données ne sont pas publiques.

| Paramètre | Valeur |
|---|---|
| Graine aléatoire | 42 (mêmes données à chaque lancement) |
| Période | 12 semaines ISO, de 2026-W40 (lundi 28 septembre 2026) à 2026-W51 |
| Nombre de conteneurs | 20 000 par défaut (variable d'environnement `N_CONTENEURS`) |
| Sources produites | douane (CSV, virgule), manutention (JSON, un événement par ligne), scanning (CSV, point-virgule) |
| Découpage des fichiers | un fichier par source et par semaine ISO du dépôt de la déclaration |

## 1. Caractéristiques des conteneurs

| Élément | Règle |
|---|---|
| Identifiant | préfixe propriétaire ISO 6346 (MSKU, CMAU, MSCU…) + 7 chiffres, unique |
| Marchandise | 16 catégories équiprobables, avec leur code SH (`referentiels.py`) |
| Pays d'origine | 15 pays équiprobables |
| Agent déclarant | 50 agents (AGT_001 à AGT_050) équiprobables |
| Type de conteneur | 20DV 35 %, 40DV 30 %, 40HC 25 %, 40RF 10 % |
| Poids | uniforme entre 5 000 et 28 000 kg |
| Valeur déclarée | poids × prix moyen au kilo de la marchandise × aléa de 0,7 à 1,3 |
| Arrivée du navire | uniforme sur la période |
| Dépôt de la déclaration | 2 à 48 h après l'arrivée |

## 2. Contrôle douanier et scanner

| Élément | Règle |
|---|---|
| Circuit (cas général) | vert 50 %, jaune 30 %, rouge 20 % |
| Circuit (marchandise sensible) | vert 30 %, jaune 30 %, rouge 40 % |
| Scan SUSPECT | 50 % en rouge, 15 % en jaune, 3 % en vert |
| Inspection physique | si scan SUSPECT, ou une fois sur deux en circuit rouge |
| Durée de l'inspection | 4 à 36 h |
| Date du scan | 1 à 24 h après la mise en parc |

## 3. Règles de calcul du délai de dédouanement

Le délai (en heures) va du dépôt de la déclaration à la mainlevée.

| Facteur | Effet |
|---|---|
| Délai de base | loi log-normale de médiane 48 h (écart-type du log : 0,35) |
| Circuit jaune | + 24 h |
| Circuit rouge | + 48 à 96 h |
| Inspection physique | + durée de l'inspection (4 à 36 h) |
| Marchandises sensibles : Véhicules, Médicaments, Produits chimiques | × 1,3 |
| Pays à contrôle renforcé : Thaïlande, Brésil, Espagne | × 1,2 |
| Agents lents : AGT_004, 009, 017, 023, 028, 036, 041, 047 | × 1,4 |
| Dépôt un vendredi ou un samedi | + 24 à 48 h |
| Jour d'arrivée encombré (nombre d'arrivées au-dessus du 75e centile) | × 1,15 |
| Bruit aléatoire | × 0,9 à 1,1 |

Manutention : déchargement à l'arrivée, mise en parc 1 à 6 h plus tard, 0 à 4 déplacements
entre la mise en parc et la mainlevée, sortie 2 à 48 h après la mainlevée.

## 4. Défauts volontaires

| Défaut | Où | Proportion |
|---|---|---|
| Identifiant écrit différemment : `MSKU1234567` / `msku-123456-7` / `MSKU 1234567` | douane / manutention / scanning | 100 % |
| Trois formats de date : `jj/mm/aaaa HH:mm` / ISO 8601 / timestamp Unix (secondes) | douane / manutention / scanning | 100 % |
| Identifiant invalide (2 chiffres en moins) | douane | 0,5 % |
| Valeurs manquantes : `valeur_cfa`, `poids_kg`, `zone_parc` | douane, manutention | 3 % |
| Conteneur absent | scanning | 2 % |
| Lignes en double | douane, manutention | 2 % |

## 5. Limites

- Les pays, agents et marchandises « à risque » sont des **choix arbitraires** de simulation :
  ils ne décrivent pas la réalité du port.
- Le modèle retrouvera ces règles : c'est la preuve que le pipeline fonctionne de bout en bout,
  pas une conclusion sur le Port de Douala.
- Pour une application réelle, il faudrait remplacer le générateur par les exports des systèmes
  douanier, de manutention et de scanning du PAD, sans changer le reste du pipeline.
