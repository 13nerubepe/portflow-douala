"""API du tableau de bord PortFlow Douala.

Lit les résultats que ml/enregistrer_mongodb.py a déposés dans MongoDB (base « portflow »)
et les sert au front Angular (dossier dashboard/).

Lancement local (hors Docker) :
    pip install -r requirements.txt
    MONGO_URI=mongodb://localhost:27017 uvicorn main:app --reload
Documentation interactive : http://localhost:8000/docs
"""
import os
import re
import unicodedata
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pymongo import ASCENDING, DESCENDING, MongoClient

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://mongodb:27017")
db = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)["portflow"]

app = FastAPI(title="PortFlow Douala · API", version="1.0.0",
              description="Résultats du pipeline : métriques, facteurs de retard, prédictions, qualité.")
# Autorise le serveur de développement Angular (ng serve, port 4200)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

FACTEURS = {"marchandise": "type_marchandise", "pays": "pays_origine", "agent": "agent_declarant"}
TRIS = {"erreur": "erreur_abs", "reel": "delai_reel_h", "predit": "delai_predit_h", "conteneur": "container_id"}


def tri_fr(valeurs):
    """Trie en ignorant les accents (Électronique avec les E)."""
    return sorted(valeurs, key=lambda v: unicodedata.normalize("NFD", str(v)).encode("ascii", "ignore").decode().lower())


def sans_id(doc):
    if doc is not None:
        doc.pop("_id", None)
    return doc


def modele_principal():
    doc = db.metrics.find_one({"type": "modele_principal"})
    if doc is None:
        raise HTTPException(404, "Aucun résultat : lancez d'abord run_all.sh")
    return sans_id(doc)


@app.get("/api/sante")
def sante():
    """État de MongoDB et nombre de documents par collection."""
    try:
        db.command("ping")
    except Exception as e:  # noqa: BLE001
        return {"mongodb": "injoignable", "detail": str(e)}
    noms = ["predictions", "metrics", "feature_importance", "facteurs", "qualite"]
    return {"mongodb": "ok", "collections": {n: db[n].count_documents({}) for n in noms}}


@app.get("/api/resume")
def resume():
    """Chiffres clés pour la page d'accueil."""
    m = modele_principal()
    agreg = list(db.predictions.aggregate([{"$group": {
        "_id": None, "n": {"$sum": 1},
        "reel": {"$avg": "$delai_reel_h"}, "predit": {"$avg": "$delai_predit_h"}}}]))
    a = agreg[0] if agreg else {"n": 0, "reel": None, "predit": None}
    qualite = list(db.qualite.find({}, {"_id": 0}))
    resume_facteurs = sans_id(db.facteurs.find_one({"facteur": "_resume"})) or {}
    return {
        "version": m["version"],
        "semaines_train": m["semaines_train"], "semaines_test": m["semaines_test"],
        "baseline": m["baseline"], "gbt": m["gbt"], "gain_mae_pct": m["gain_mae_pct"],
        "reglages": m["reglages"],
        "conteneurs_test": a["n"],
        "delai_moyen_reel_h": round(a["reel"], 1) if a["reel"] is not None else None,
        "delai_moyen_predit_h": round(a["predit"], 1) if a["predit"] is not None else None,
        "conteneurs_gold": sum(q.get("lignes_ecrites", 0) for q in qualite if q.get("source") == "douane"),
        "delai_moyen_global_h": resume_facteurs.get("delai_moyen_global_h"),
        "validation": resume_facteurs.get("validation", []),
    }


@app.get("/api/metrics")
def metrics():
    """Modèle principal et versions v1 à v3 (comparaison dans le temps)."""
    return [sans_id(d) for d in db.metrics.find().sort("version", ASCENDING)]


@app.get("/api/importances")
def importances():
    return [sans_id(d) for d in db.feature_importance.find().sort("rang", ASCENDING)]


@app.get("/api/facteurs/{facteur}")
def facteurs(facteur: str):
    """Délai moyen par marchandise, pays ou agent, classé du plus long au plus court."""
    if facteur not in FACTEURS:
        raise HTTPException(404, f"Facteur inconnu : choisir parmi {list(FACTEURS)}")
    doc = db.facteurs.find_one({"facteur": facteur})
    return doc["lignes"] if doc else []


@app.get("/api/qualite")
def qualite():
    """Rapport qualité du nettoyage silver, par source."""
    return list(db.qualite.find({}, {"_id": 0}))


@app.get("/api/circuits")
def circuits():
    """Délai réel et prédit moyens par circuit douanier, sur le jeu de test."""
    lignes = db.predictions.aggregate([
        {"$group": {"_id": "$circuit", "n": {"$sum": 1},
                    "reel": {"$avg": "$delai_reel_h"}, "predit": {"$avg": "$delai_predit_h"}}},
        {"$sort": {"reel": 1}}])
    return [{"circuit": l["_id"], "n": l["n"], "reel_h": round(l["reel"], 1), "predit_h": round(l["predit"], 1)}
            for l in lignes]


@app.get("/api/predictions/filtres")
def filtres():
    """Valeurs possibles des filtres de la page Prédictions."""
    return {
        "circuit": tri_fr(db.predictions.distinct("circuit")),
        "type_marchandise": tri_fr(db.predictions.distinct("type_marchandise")),
        "pays_origine": tri_fr(db.predictions.distinct("pays_origine")),
        "agent_declarant": tri_fr(db.predictions.distinct("agent_declarant")),
    }


@app.get("/api/predictions")
def predictions(page: int = Query(0, ge=0), taille: int = Query(20, ge=1, le=200),
                recherche: Optional[str] = None, circuit: Optional[str] = None,
                type_marchandise: Optional[str] = None, pays_origine: Optional[str] = None,
                agent_declarant: Optional[str] = None,
                tri: str = "erreur", ordre: int = Query(-1)):
    """Prédictions du jeu de test, paginées et filtrables."""
    filtre = {}
    if recherche:
        filtre["container_id"] = {"$regex": re.escape(recherche.strip().upper())}
    for nom, valeur in [("circuit", circuit), ("type_marchandise", type_marchandise),
                        ("pays_origine", pays_origine), ("agent_declarant", agent_declarant)]:
        if valeur:
            filtre[nom] = valeur
    champ = TRIS.get(tri, "erreur_abs")
    sens = DESCENDING if ordre < 0 else ASCENDING
    total = db.predictions.count_documents(filtre)
    pipeline = [{"$match": filtre},
                {"$addFields": {"erreur_abs": {"$abs": "$erreur_h"}}},
                {"$sort": {champ: sens, "container_id": ASCENDING}},
                {"$skip": page * taille}, {"$limit": taille},
                {"$project": {"_id": 0}}]
    return {"total": total, "page": page, "taille": taille, "lignes": list(db.predictions.aggregate(pipeline))}
