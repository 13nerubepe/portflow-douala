import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

/** Métriques d'un modèle sur le jeu de test (en heures, sauf R²). */
export interface Metriques {
    mae: number;
    rmse: number;
    r2: number;
}

export interface Validation {
    regle: string;
    attendus: number;
    retrouves: number;
    dans: string;
}

export interface Resume {
    version: string;
    semaines_train: string[];
    semaines_test: string[];
    baseline: Metriques;
    gbt: Metriques;
    gain_mae_pct: number;
    reglages: { maxDepth: number; maxIter: number; stepSize: number };
    conteneurs_test: number;
    delai_moyen_reel_h: number | null;
    delai_moyen_predit_h: number | null;
    conteneurs_gold: number;
    delai_moyen_global_h: number | null;
    validation: Validation[];
}

export interface VersionModele {
    version: string;
    type: 'modele_principal' | 'comparaison_temporelle';
    semaines_train: string | string[];
    semaine_test?: string;
    version_delta_lue?: number;
    n_train?: number;
    n_test?: number;
    baseline: Metriques;
    gbt: Metriques;
}

export interface Importance {
    variable: string;
    importance: number;
    rang: number;
}

export interface LigneFacteur {
    modalite: string;
    n: number;
    moyenne_h: number;
    mediane_h: number;
    ecart_h: number;
    ic95_h: number;
}

export interface QualiteSource {
    source: string;
    lignes_lues: number;
    doublons_supprimes: number;
    lignes_rejetees: number;
    motifs_de_rejet: Record<string, number>;
    lignes_ecrites: number;
}

export interface Circuit {
    circuit: string;
    n: number;
    reel_h: number;
    predit_h: number;
}

export interface Prediction {
    container_id: string;
    num_declaration: string;
    semaine: string;
    type_marchandise: string;
    pays_origine: string;
    agent_declarant: string;
    circuit: string;
    delai_reel_h: number;
    delai_predit_h: number;
    erreur_h: number;
}

export interface PagePredictions {
    total: number;
    page: number;
    taille: number;
    lignes: Prediction[];
}

export interface Filtres {
    circuit: string[];
    type_marchandise: string[];
    pays_origine: string[];
    agent_declarant: string[];
}

export type Facteur = 'marchandise' | 'pays' | 'agent';

/** Accès à l'API FastAPI (dossier api/). En développement, /api est redirigé par proxy.conf.json. */
@Injectable({ providedIn: 'root' })
export class ApiService {
    private http = inject(HttpClient);
    private base = '/api';

    sante(): Observable<{ mongodb: string; collections?: Record<string, number>; detail?: string }> {
        return this.http.get<any>(`${this.base}/sante`);
    }

    resume(): Observable<Resume> {
        return this.http.get<Resume>(`${this.base}/resume`);
    }

    metrics(): Observable<VersionModele[]> {
        return this.http.get<VersionModele[]>(`${this.base}/metrics`);
    }

    importances(): Observable<Importance[]> {
        return this.http.get<Importance[]>(`${this.base}/importances`);
    }

    facteurs(facteur: Facteur): Observable<LigneFacteur[]> {
        return this.http.get<LigneFacteur[]>(`${this.base}/facteurs/${facteur}`);
    }

    qualite(): Observable<QualiteSource[]> {
        return this.http.get<QualiteSource[]>(`${this.base}/qualite`);
    }

    circuits(): Observable<Circuit[]> {
        return this.http.get<Circuit[]>(`${this.base}/circuits`);
    }

    filtres(): Observable<Filtres> {
        return this.http.get<Filtres>(`${this.base}/predictions/filtres`);
    }

    predictions(criteres: Record<string, string | number | null | undefined>): Observable<PagePredictions> {
        let params = new HttpParams();
        for (const [cle, valeur] of Object.entries(criteres)) {
            if (valeur !== null && valeur !== undefined && valeur !== '') {
                params = params.set(cle, String(valeur));
            }
        }
        return this.http.get<PagePredictions>(`${this.base}/predictions`, { params });
    }
}
