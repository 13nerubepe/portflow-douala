import { Component, inject, signal } from '@angular/core';
import { TagModule } from 'primeng/tag';
import { ApiService } from '@/app/core/api.service';

@Component({
    selector: 'app-a-propos',
    standalone: true,
    imports: [TagModule],
    template: `
        <div class="grid grid-cols-12 gap-8">
            <div class="col-span-12">
                <div class="card">
                    <div class="font-semibold text-xl mb-2">PortFlow Douala</div>
                    <p class="m-0 leading-normal">
                        Projet 02 · IND5049 · M2 Data Science · Institut Supérieur Saint Jean, Yaoundé · Groupe 6.<br />
                        Le pipeline rassemble trois sources de données portuaires (douane, manutention, scanning), reconstitue le parcours de chaque conteneur, prédit son délai de dédouanement et identifie ce qui l'allonge.
                        Les données sont <strong>simulées</strong> : les règles sont décrites dans <code>docs/hypotheses_simulation.md</code>.
                    </p>
                </div>
            </div>

            <div class="col-span-12 xl:col-span-7">
                <div class="card">
                    <div class="font-semibold text-xl mb-4">Les 10 étapes de run_all.sh</div>
                    <ol class="m-0 pl-5 leading-loose">
                        @for (e of etapes; track e.script) {
                            <li><code>{{ e.script }}</code> — {{ e.role }}</li>
                        }
                    </ol>
                </div>
            </div>

            <div class="col-span-12 xl:col-span-5">
                <div class="card">
                    <div class="font-semibold text-xl mb-4">Architecture</div>
                    <ul class="list-none p-0 m-0">
                        @for (o of outils; track o.nom) {
                            <li class="flex justify-between gap-4 py-2 border-b border-surface last:border-b-0">
                                <span class="font-medium">{{ o.nom }}</span><span class="text-muted-color text-right">{{ o.role }}</span>
                            </li>
                        }
                    </ul>
                </div>
                <div class="card">
                    <div class="font-semibold text-xl mb-4">État de l'API</div>
                    @if (sante(); as s) {
                        <p-tag [value]="'MongoDB : ' + s.mongodb" [severity]="s.mongodb === 'ok' ? 'success' : 'danger'" styleClass="mb-3" />
                        @if (s.collections) {
                            <ul class="list-none p-0 m-0 text-sm">
                                @for (c of collections(); track c[0]) {
                                    <li class="flex justify-between py-1"><code>{{ c[0] }}</code><span>{{ c[1] }} documents</span></li>
                                }
                            </ul>
                        }
                    } @else {
                        <span class="text-muted-color">Vérification…</span>
                    }
                </div>
            </div>
        </div>
    `
})
export class APropos {
    private api = inject(ApiService);
    sante = signal<{ mongodb: string; collections?: Record<string, number> } | null>(null);
    collections = signal<[string, number][]>([]);

    etapes = [
        { script: 'data_generator/generate.py', role: 'génère 12 semaines de données simulées' },
        { script: 'spark_jobs/00_deposer_raw.py', role: 'dépose les fichiers bruts dans MinIO' },
        { script: 'spark_jobs/01_bronze.py', role: 'ingestion sans correction (bronze)' },
        { script: 'spark_jobs/02_silver.py', role: 'nettoyage et rapport qualité (silver)' },
        { script: 'spark_jobs/03_gold.py', role: 'jointure, délai et variables (gold)' },
        { script: 'spark_jobs/04_versionnement.py', role: 'une version Delta par semaine' },
        { script: 'ml/train.py', role: 'baseline et modèle GBT' },
        { script: 'ml/facteurs.py', role: 'facteurs de retard et validation' },
        { script: 'ml/comparer_versions.py', role: 'modèles v1 à v3 par time travel' },
        { script: 'ml/enregistrer_mongodb.py', role: 'résultats dans MongoDB' }
    ];

    outils = [
        { nom: 'Docker Compose', role: 'lance tous les services' },
        { nom: 'MinIO', role: 'stockage S3 : bronze, silver, gold, models' },
        { nom: 'Spark SQL 3.5', role: 'nettoyage et jointures' },
        { nom: 'Delta Lake 3.2', role: 'versions des tables (time travel)' },
        { nom: 'Spark MLlib (GBT)', role: 'prédiction du délai' },
        { nom: 'MongoDB 7', role: 'stockage des résultats' },
        { nom: 'FastAPI', role: 'API lue par cette interface' },
        { nom: 'Angular + PrimeNG (Sakai)', role: 'tableau de bord' }
    ];

    constructor() {
        this.api.sante().subscribe({
            next: (s) => {
                this.sante.set(s);
                this.collections.set(Object.entries(s.collections ?? {}));
            },
            error: () => this.sante.set({ mongodb: 'API injoignable' })
        });
    }
}
