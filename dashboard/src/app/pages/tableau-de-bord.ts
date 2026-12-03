import { Component, effect, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { forkJoin } from 'rxjs';
import { ChartModule } from 'primeng/chart';
import { MessageModule } from 'primeng/message';
import { TagModule } from 'primeng/tag';
import { ApiService, Circuit, Importance, Resume } from '@/app/core/api.service';
import { couleursTheme, NOMS_VARIABLES, optionsAxes } from '@/app/core/chart-theme';
import { LayoutService } from '@/app/layout/service/layout.service';

@Component({
    selector: 'app-tableau-de-bord',
    standalone: true,
    imports: [ChartModule, MessageModule, TagModule, DecimalPipe],
    template: `
        @if (erreur()) {
            <p-message severity="error" styleClass="mb-6">{{ erreur() }}</p-message>
        }
        @if (resume(); as r) {
            <div class="grid grid-cols-12 gap-8">
                <!-- Chiffres clés -->
                <div class="col-span-12 lg:col-span-6 xl:col-span-3">
                    <div class="card mb-0 h-full">
                        <div class="flex justify-between mb-4">
                            <div>
                                <span class="block text-muted-color font-medium mb-4">Conteneurs analysés</span>
                                <div class="text-surface-900 dark:text-surface-0 font-medium text-xl">{{ r.conteneurs_gold | number: '1.0-0' : 'fr' }}</div>
                            </div>
                            <div class="flex items-center justify-center bg-blue-100 dark:bg-blue-400/10 rounded-border" style="width: 2.5rem; height: 2.5rem">
                                <i class="pi pi-box text-blue-500 text-xl!"></i>
                            </div>
                        </div>
                        <span class="text-primary font-medium">{{ r.conteneurs_test | number: '1.0-0' : 'fr' }} </span>
                        <span class="text-muted-color">dans le jeu de test</span>
                    </div>
                </div>
                <div class="col-span-12 lg:col-span-6 xl:col-span-3">
                    <div class="card mb-0 h-full">
                        <div class="flex justify-between mb-4">
                            <div>
                                <span class="block text-muted-color font-medium mb-4">Délai moyen de dédouanement</span>
                                <div class="text-surface-900 dark:text-surface-0 font-medium text-xl">{{ r.delai_moyen_global_h | number: '1.0-0' : 'fr' }} h</div>
                            </div>
                            <div class="flex items-center justify-center bg-orange-100 dark:bg-orange-400/10 rounded-border" style="width: 2.5rem; height: 2.5rem">
                                <i class="pi pi-clock text-orange-500 text-xl!"></i>
                            </div>
                        </div>
                        <span class="text-primary font-medium">{{ (r.delai_moyen_global_h ?? 0) / 24 | number: '1.1-1' : 'fr' }} jours </span>
                        <span class="text-muted-color">en moyenne</span>
                    </div>
                </div>
                <div class="col-span-12 lg:col-span-6 xl:col-span-3">
                    <div class="card mb-0 h-full">
                        <div class="flex justify-between mb-4">
                            <div>
                                <span class="block text-muted-color font-medium mb-4">Erreur moyenne du modèle</span>
                                <div class="text-surface-900 dark:text-surface-0 font-medium text-xl">{{ r.gbt.mae | number: '1.1-1' : 'fr' }} h</div>
                            </div>
                            <div class="flex items-center justify-center bg-cyan-100 dark:bg-cyan-400/10 rounded-border" style="width: 2.5rem; height: 2.5rem">
                                <i class="pi pi-bullseye text-cyan-500 text-xl!"></i>
                            </div>
                        </div>
                        <span class="text-primary font-medium">{{ r.baseline.mae | number: '1.1-1' : 'fr' }} h </span>
                        <span class="text-muted-color">pour la baseline</span>
                    </div>
                </div>
                <div class="col-span-12 lg:col-span-6 xl:col-span-3">
                    <div class="card mb-0 h-full">
                        <div class="flex justify-between mb-4">
                            <div>
                                <span class="block text-muted-color font-medium mb-4">Gain du GBT</span>
                                <div class="text-surface-900 dark:text-surface-0 font-medium text-xl">− {{ r.gain_mae_pct | number: '1.1-1' : 'fr' }} %</div>
                            </div>
                            <div class="flex items-center justify-center bg-green-100 dark:bg-green-400/10 rounded-border" style="width: 2.5rem; height: 2.5rem">
                                <i class="pi pi-chart-line text-green-500 text-xl!"></i>
                            </div>
                        </div>
                        <span class="text-primary font-medium">R² = {{ r.gbt.r2 | number: '1.2-2' : 'fr' }} </span>
                        <span class="text-muted-color">(baseline {{ r.baseline.r2 | number: '1.2-2' : 'fr' }})</span>
                    </div>
                </div>

                <!-- Graphiques -->
                <div class="col-span-12 xl:col-span-6">
                    <div class="card">
                        <div class="font-semibold text-xl mb-1">Ce qui pèse le plus dans la prédiction</div>
                        <p class="text-muted-color mb-4">Importance des variables dans le modèle GBT (en % des décisions des arbres)</p>
                        <p-chart type="bar" [data]="donneesImportances()" [options]="optionsImportances()" height="24rem" />
                    </div>
                </div>
                <div class="col-span-12 xl:col-span-6">
                    <div class="card">
                        <div class="font-semibold text-xl mb-1">Délai réel et délai prédit par circuit</div>
                        <p class="text-muted-color mb-4">Moyennes sur les semaines de test {{ r.semaines_test[0] }} à {{ r.semaines_test[r.semaines_test.length - 1] }}</p>
                        <p-chart type="bar" [data]="donneesCircuits()" [options]="optionsCircuits()" height="24rem" />
                    </div>
                </div>

                <!-- Validation et découpage -->
                <div class="col-span-12 xl:col-span-6">
                    <div class="card">
                        <div class="font-semibold text-xl mb-1">Validation par la simulation</div>
                        <p class="text-muted-color mb-4">Le modèle retrouve-t-il les règles inscrites dans le générateur de données ?</p>
                        <ul class="list-none p-0 m-0">
                            @for (v of r.validation; track v.regle) {
                                <li class="flex items-center justify-between py-3 border-b border-surface last:border-b-0">
                                    <div>
                                        <div class="font-medium">{{ v.regle }}</div>
                                        <div class="text-muted-color text-sm">dans le {{ v.dans }}</div>
                                    </div>
                                    <p-tag [value]="v.retrouves + ' / ' + v.attendus" [severity]="v.retrouves === v.attendus ? 'success' : v.retrouves > 0 ? 'warn' : 'danger'" />
                                </li>
                            }
                        </ul>
                    </div>
                </div>
                <div class="col-span-12 xl:col-span-6">
                    <div class="card">
                        <div class="font-semibold text-xl mb-1">Comment le modèle a été évalué</div>
                        <p class="text-muted-color mb-4">Découpage dans le temps : le modèle n'a jamais vu les semaines de test</p>
                        <ul class="list-none p-0 m-0">
                            <li class="flex justify-between py-3 border-b border-surface">
                                <span class="text-muted-color">Entraînement</span>
                                <span class="font-medium">{{ r.semaines_train[0] }} → {{ r.semaines_train[r.semaines_train.length - 1] }} ({{ r.semaines_train.length }} semaines)</span>
                            </li>
                            <li class="flex justify-between py-3 border-b border-surface">
                                <span class="text-muted-color">Test</span>
                                <span class="font-medium">{{ r.semaines_test[0] }} → {{ r.semaines_test[r.semaines_test.length - 1] }} ({{ r.semaines_test.length }} semaines)</span>
                            </li>
                            <li class="flex justify-between py-3 border-b border-surface">
                                <span class="text-muted-color">RMSE (GBT / baseline)</span>
                                <span class="font-medium">{{ r.gbt.rmse | number: '1.1-1' : 'fr' }} h / {{ r.baseline.rmse | number: '1.1-1' : 'fr' }} h</span>
                            </li>
                            <li class="flex justify-between py-3">
                                <span class="text-muted-color">Réglages retenus</span>
                                <span class="font-medium">profondeur {{ r.reglages.maxDepth }} · {{ r.reglages.maxIter }} arbres · pas {{ r.reglages.stepSize | number: '1.2-2' }}</span>
                            </li>
                        </ul>
                    </div>
                </div>
            </div>
        } @else if (!erreur()) {
            <div class="card text-muted-color"><i class="pi pi-spin pi-spinner mr-2"></i>Chargement des résultats…</div>
        }
    `
})
export class TableauDeBord {
    private api = inject(ApiService);
    private layout = inject(LayoutService);

    resume = signal<Resume | null>(null);
    importances = signal<Importance[]>([]);
    circuits = signal<Circuit[]>([]);
    erreur = signal<string | null>(null);

    donneesImportances = signal<any>(null);
    optionsImportances = signal<any>(null);
    donneesCircuits = signal<any>(null);
    optionsCircuits = signal<any>(null);

    constructor() {
        forkJoin({ resume: this.api.resume(), importances: this.api.importances(), circuits: this.api.circuits() }).subscribe({
            next: (d) => {
                this.resume.set(d.resume);
                this.importances.set(d.importances);
                this.circuits.set(d.circuits);
            },
            error: () => this.erreur.set("Impossible de joindre l'API. Vérifiez que les services api et mongodb tournent et que run_all.sh a été lancé.")
        });

        effect(() => {
            this.layout.layoutConfig().darkTheme;
            const imp = this.importances();
            const circ = this.circuits();
            setTimeout(() => this.dessiner(imp, circ), 150);
        });
    }

    private dessiner(importances: Importance[], circuits: Circuit[]) {
        const c = couleursTheme();
        const top = importances.slice(0, 10);
        this.donneesImportances.set({
            labels: top.map((i) => NOMS_VARIABLES[i.variable] ?? i.variable),
            datasets: [{ label: 'Importance (%)', data: top.map((i) => +(i.importance * 100).toFixed(1)), backgroundColor: c.primaire, borderRadius: 6, barThickness: 18 }]
        });
        const opts: any = optionsAxes(true, '% des décisions');
        opts.plugins.legend.display = false;
        this.optionsImportances.set(opts);

        this.donneesCircuits.set({
            labels: circuits.map((x) => `Circuit ${x.circuit} (${x.n})`),
            datasets: [
                { label: 'Délai réel moyen (h)', data: circuits.map((x) => x.reel_h), backgroundColor: c.orange, borderRadius: 6, barThickness: 32 },
                { label: 'Délai prédit moyen (h)', data: circuits.map((x) => x.predit_h), backgroundColor: c.primaire, borderRadius: 6, barThickness: 32 }
            ]
        });
        this.optionsCircuits.set(optionsAxes(false, 'heures'));
    }
}
