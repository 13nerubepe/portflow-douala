# Échantillon de test

Trois petits fichiers au format du contrat de données, pour développer
`01_bronze.py` et `02_silver.py` avant de recevoir les données du générateur.

Défauts volontaires inclus :
- douane : la déclaration `DCL-2026-000003` est en double ;
- douane : `TGHU99887` est un identifiant invalide (5 chiffres au lieu de 7) et sa valeur est manquante ;
- les 3 sources écrivent l'identifiant et les dates dans des formats différents.

Utilisation : déposer les 3 fichiers dans MinIO, dans `bronze/raw/`
(console http://localhost:9001, bouton Upload).
Les fichiers du générateur portant les mêmes noms les remplaceront.
