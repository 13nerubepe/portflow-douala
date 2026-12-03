import { Component, effect, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ChartModule } from 'primeng/chart';
import { MessageModule } from 'primeng/message';
import { SelectButtonModule } from 'primeng/selectbutton';
import { TableModule } from 'primeng/table';
import { TagModule } from 'primeng/tag';
import { ApiService, Facteur, LigneFacteur } from '@/app/core/api.service';
import { couleursTheme, optionsAxes } from '@/app/core/chart-theme';
import { LayoutService } from '@/app/layout/service/layout.service';

@Component({
    selector: 'app-facteurs',
    standalone: true,
    imports: [ChartModule, MessageModule, SelectButtonModule, TableModule, TagModule, FormsModule, DecimalPipe],
    template: `
        <div class="card">
            <div class="flex flex-col md:flex-row md:items-center md:justify-between gap-4 mb-2">
                <div>
                    <div class="font-semibold text-xl mb-1">Facteurs qui allongent le délai de dédouanement</div>
                    <p class="text-muted-color m-0">Écart au délai moyen, avec un intervalle de confiance à 95 %. Seules les catégories d'au moins 30 dossiers sont gardées.</p>
                </div>
                <p-selectbutton [options]="choix" [(ngModel)]="facteur" (onChange)="charger()" optionLabel="label" optionValue="value" [allowEmpty]="false" />
            </div>
        </div>

        @if (erreur()) {
            <p-message severity="error" styleClass="mb-6">{{ erreur() }}</p-message>
        }

        <div class="grid grid-cols-12 gap-8">
            <div class="col-span-12 xl:col-span-7">
                <div class="card">
                    <div class="font-semibold text-xl mb-1">Top 10 : {{ libelle() }} les plus lents</div>
                    <p class="text-muted-color mb-4">Heures ajoutées par rapport au délai moyen</p>
                    <p-chart type="bar" [data]="donnees()" [options]="options()" height="28rem" />
                </div>
            </div>
            <div class="col-span-12 xl:col-span-5">
                <div class="card">
                    <div class="font-semibold text-xl mb-4">Toutes les catégories</div>
                    <p-table [value]="lignes()" [scrollable]="true" scrollHeight="28rem" sortField="ecart_h" [sortOrder]="-1" styleClass="p-datatable-sm">
                        <ng-template #header>
                            <tr>
                                <th pSortableColumn="modalite">{{ entete() }} <p-sortIcon field="modalite" /></th>
                                <th pSortableColumn="n" class="text-right">Dossiers <p-sortIcon field="n" /></th>
                                <th pSortableColumn="moyenne_h" class="text-right">Moyenne <p-sortIcon field="moyenne_h" /></th>
                                <th pSortableColumn="ecart_h" class="text-right">Écart <p-sortIcon field="ecart_h" /></th>
                            </tr>
                        </ng-template>
                        <ng-template #body let-l>
                            <tr>
                                <td class="font-medium">{{ l.modalite }}</td>
                                <td class="text-right">{{ l.n }}</td>
                                <td class="text-right">{{ l.moyenne_h | number: '1.0-0' }} h</td>
                                <td class="text-right">
                                    <p-tag [value]="(l.ecart_h > 0 ? '+' : '') + (l.ecart_h | number: '1.0-0') + ' h'" [severity]="l.ecart_h > 15 ? 'danger' : l.ecart_h > 0 ? 'warn' : 'success'" />
                                    <div class="text-xs text-muted-color mt-1">± {{ l.ic95_h | number: '1.0-0' }} h</div>
                                </td>
                            </tr>
                        </ng-template>
                    </p-table>
                </div>
            </div>
        </div>
    `
})
export class Facteurs {
    private api = inject(ApiService);
    private layout = inject(LayoutService);

    choix = [
        { label: 'Marchandises', value: 'marchandise' },
        { label: 'Pays', value: 'pays' },
        { label: 'Agents', value: 'agent' }
    ];
    facteur: Facteur = 'marchandise';

    lignes = signal<LigneFacteur[]>([]);
    erreur = signal<string | null>(null);
    libelle = signal('marchandises');
    entete = signal('Marchandise');
    donnees = signal<any>(null);
    options = signal<any>(null);

    constructor() {
        this.charger();
        effect(() => {
            this.layout.layoutConfig().darkTheme;
            const l = this.lignes();
            setTimeout(() => this.dessiner(l), 150);
        });
    }

    charger() {
        const noms: Record<Facteur, [string, string]> = {
            marchandise: ['marchandises', 'Marchandise'],
            pays: ['pays', 'Pays'],
            agent: ['agents', 'Agent']
        };
        this.libelle.set(noms[this.facteur][0]);
        this.entete.set(noms[this.facteur][1]);
        this.api.facteurs(this.facteur).subscribe({
            next: (l) => {
                this.erreur.set(null);
                this.lignes.set(l);
            },
            error: () => this.erreur.set("Impossible de charger les facteurs depuis l'API.")
        });
    }

    private dessiner(lignes: LigneFacteur[]) {
        const c = couleursTheme();
        const top = [...lignes].sort((a, b) => b.ecart_h - a.ecart_h).slice(0, 10);
        this.donnees.set({
            labels: top.map((l) => l.modalite),
            datasets: [
                {
                    label: 'Écart au délai moyen (h)',
                    data: top.map((l) => l.ecart_h),
                    backgroundColor: top.map((l) => (l.ecart_h > 0 ? c.orange : c.primaire)),
                    borderRadius: 6,
                    barThickness: 20
                }
            ]
        });
        const opts: any = optionsAxes(true, 'heures en plus du délai moyen');
        opts.plugins.legend.display = false;
        opts.plugins.tooltip = {
            callbacks: {
                afterLabel: (ctx: any) => {
                    const l = top[ctx.dataIndex];
                    return `moyenne ${l.moyenne_h.toFixed(0)} h · ${l.n} dossiers · IC95 ± ${l.ic95_h.toFixed(0)} h`;
                }
            }
        };
        this.options.set(opts);
    }
}
