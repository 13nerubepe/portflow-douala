import { Component, effect, inject, signal } from '@angular/core';
import { DecimalPipe, KeyValuePipe } from '@angular/common';
import { ChartModule } from 'primeng/chart';
import { MessageModule } from 'primeng/message';
import { TableModule } from 'primeng/table';
import { ApiService, QualiteSource } from '@/app/core/api.service';
import { couleursTheme, optionsAxes } from '@/app/core/chart-theme';
import { LayoutService } from '@/app/layout/service/layout.service';

@Component({
    selector: 'app-qualite',
    standalone: true,
    imports: [ChartModule, MessageModule, TableModule, DecimalPipe, KeyValuePipe],
    template: `
        <div class="card">
            <div class="font-semibold text-xl mb-1">Qualité des données : ce que le nettoyage a corrigé</div>
            <p class="text-muted-color m-0">Résultat de l'étape silver (02_silver.py) : lignes lues en bronze, doublons supprimés, lignes rejetées et lignes propres écrites.</p>
        </div>

        @if (erreur()) {
            <p-message severity="error" styleClass="mb-6">{{ erreur() }}</p-message>
        }

        <div class="grid grid-cols-12 gap-8">
            @for (s of sources(); track s.source) {
                <div class="col-span-12 lg:col-span-4">
                    <div class="card mb-0 h-full">
                        <div class="flex items-center gap-3 mb-4">
                            <div class="flex items-center justify-center bg-primary-100 dark:bg-primary-400/10 rounded-border" style="width: 2.5rem; height: 2.5rem">
                                <i class="pi text-primary text-xl!" [class]="icone(s.source)"></i>
                            </div>
                            <div class="font-semibold text-xl capitalize">{{ s.source }}</div>
                        </div>
                        <ul class="list-none p-0 m-0">
                            <li class="flex justify-between py-2 border-b border-surface"><span class="text-muted-color">Lignes lues</span><span class="font-medium">{{ s.lignes_lues | number }}</span></li>
                            <li class="flex justify-between py-2 border-b border-surface"><span class="text-muted-color">Doublons supprimés</span><span class="font-medium text-orange-500">− {{ s.doublons_supprimes | number }}</span></li>
                            <li class="flex justify-between py-2 border-b border-surface"><span class="text-muted-color">Lignes rejetées</span><span class="font-medium text-red-500">− {{ s.lignes_rejetees | number }}</span></li>
                            <li class="flex justify-between py-2"><span class="text-muted-color">Lignes propres écrites</span><span class="font-semibold text-green-600">{{ s.lignes_ecrites | number }}</span></li>
                        </ul>
                        @if (s.lignes_rejetees > 0) {
                            <div class="mt-4 text-sm">
                                <div class="text-muted-color mb-1">Motifs de rejet</div>
                                @for (m of s.motifs_de_rejet | keyvalue; track m.key) {
                                    <div class="flex justify-between"><span>{{ m.key }}</span><span class="font-medium">{{ m.value }}</span></div>
                                }
                            </div>
                        }
                    </div>
                </div>
            }

            <div class="col-span-12 xl:col-span-7">
                <div class="card">
                    <div class="font-semibold text-xl mb-1">Part des lignes écartées par source</div>
                    <p class="text-muted-color mb-4">En % des lignes lues</p>
                    <p-chart type="bar" [data]="donnees()" [options]="options()" height="20rem" />
                </div>
            </div>
            <div class="col-span-12 xl:col-span-5">
                <div class="card">
                    <div class="font-semibold text-xl mb-4">Défauts volontaires et leur correction</div>
                    <p-table [value]="defauts" styleClass="p-datatable-sm">
                        <ng-template #header>
                            <tr><th>Défaut dans les données brutes</th><th>Corrigé à l'étape</th></tr>
                        </ng-template>
                        <ng-template #body let-d>
                            <tr><td>{{ d.defaut }}</td><td class="font-medium">{{ d.etape }}</td></tr>
                        </ng-template>
                    </p-table>
                </div>
            </div>
        </div>
    `
})
export class Qualite {
    private api = inject(ApiService);
    private layout = inject(LayoutService);

    sources = signal<QualiteSource[]>([]);
    erreur = signal<string | null>(null);
    donnees = signal<any>(null);
    options = signal<any>(null);

    defauts = [
        { defaut: 'Identifiant écrit de 3 façons', etape: 'silver : MSKU1234567 partout' },
        { defaut: '3 formats de date', etape: 'silver : un seul type date' },
        { defaut: '2 % de lignes en double', etape: 'silver : supprimées' },
        { defaut: "0,5 % d'identifiants invalides", etape: 'silver : table de rejets' },
        { defaut: '3 % de valeurs manquantes', etape: 'modèle : médiane (Imputer)' },
        { defaut: '2 % de conteneurs non scannés', etape: 'gold : jointure gauche' }
    ];

    constructor() {
        this.api.qualite().subscribe({
            next: (q) => this.sources.set(q),
            error: () => this.erreur.set("Impossible de charger le rapport qualité depuis l'API.")
        });
        effect(() => {
            this.layout.layoutConfig().darkTheme;
            const s = this.sources();
            setTimeout(() => this.dessiner(s), 150);
        });
    }

    icone(source: string) {
        return source === 'douane' ? 'pi-file' : source === 'manutention' ? 'pi-truck' : 'pi-camera';
    }

    private dessiner(sources: QualiteSource[]) {
        const c = couleursTheme();
        const pct = (x: number, total: number) => (total ? +((100 * x) / total).toFixed(2) : 0);
        this.donnees.set({
            labels: sources.map((s) => s.source),
            datasets: [
                { label: 'Doublons supprimés (%)', data: sources.map((s) => pct(s.doublons_supprimes, s.lignes_lues)), backgroundColor: c.orange, borderRadius: 6, barThickness: 32 },
                { label: 'Lignes rejetées (%)', data: sources.map((s) => pct(s.lignes_rejetees, s.lignes_lues)), backgroundColor: c.rouge, borderRadius: 6, barThickness: 32 }
            ]
        });
        this.options.set(optionsAxes(false, '% des lignes lues'));
    }
}
