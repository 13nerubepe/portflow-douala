import { Component, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ButtonModule } from 'primeng/button';
import { IconFieldModule } from 'primeng/iconfield';
import { InputIconModule } from 'primeng/inputicon';
import { InputTextModule } from 'primeng/inputtext';
import { MessageModule } from 'primeng/message';
import { SelectModule } from 'primeng/select';
import { TableLazyLoadEvent, TableModule } from 'primeng/table';
import { TagModule } from 'primeng/tag';
import { ApiService, Filtres, Prediction } from '@/app/core/api.service';

@Component({
    selector: 'app-predictions',
    standalone: true,
    imports: [TableModule, SelectModule, InputTextModule, IconFieldModule, InputIconModule, ButtonModule, TagModule, MessageModule, FormsModule, DecimalPipe],
    template: `
        <div class="card">
            <div class="font-semibold text-xl mb-1">Prédictions conteneur par conteneur</div>
            <p class="text-muted-color mb-6">Délai réel et délai prédit par le modèle pour chaque conteneur des semaines de test. L'erreur est l'écart entre les deux.</p>

            @if (erreur()) {
                <p-message severity="error" styleClass="mb-4">{{ erreur() }}</p-message>
            }

            <div class="grid grid-cols-12 gap-4 mb-6">
                <p-iconfield class="col-span-12 md:col-span-6 xl:col-span-3">
                    <p-inputicon styleClass="pi pi-search" />
                    <input pInputText type="text" [(ngModel)]="recherche" (keyup.enter)="appliquer()" placeholder="Identifiant conteneur (ex. MSKU)" class="w-full" />
                </p-iconfield>
                <p-select class="col-span-12 md:col-span-6 xl:col-span-2" [options]="filtres()?.circuit ?? []" [(ngModel)]="circuit" (onChange)="appliquer()" placeholder="Circuit" [showClear]="true" styleClass="w-full" />
                <p-select class="col-span-12 md:col-span-6 xl:col-span-3" [options]="filtres()?.type_marchandise ?? []" [(ngModel)]="marchandise" (onChange)="appliquer()" placeholder="Marchandise" [showClear]="true" [filter]="true" styleClass="w-full" />
                <p-select class="col-span-12 md:col-span-6 xl:col-span-2" [options]="filtres()?.pays_origine ?? []" [(ngModel)]="pays" (onChange)="appliquer()" placeholder="Pays" [showClear]="true" [filter]="true" styleClass="w-full" />
                <p-select class="col-span-12 md:col-span-6 xl:col-span-2" [options]="filtres()?.agent_declarant ?? []" [(ngModel)]="agent" (onChange)="appliquer()" placeholder="Agent" [showClear]="true" [filter]="true" styleClass="w-full" />
            </div>

            <p-table
                [value]="lignes()"
                [lazy]="true"
                (onLazyLoad)="charger($event)"
                [paginator]="true"
                [rows]="20"
                [first]="premier"
                [rowsPerPageOptions]="[20, 50, 100]"
                [totalRecords]="total()"
                [loading]="chargement()"
                sortField="erreur"
                [sortOrder]="-1"
                [showCurrentPageReport]="true"
                currentPageReportTemplate="{first} à {last} sur {totalRecords} conteneurs"
                styleClass="p-datatable-sm"
            >
                <ng-template #header>
                    <tr>
                        <th pSortableColumn="conteneur">Conteneur <p-sortIcon field="conteneur" /></th>
                        <th>Semaine</th>
                        <th>Marchandise</th>
                        <th>Pays</th>
                        <th>Agent</th>
                        <th>Circuit</th>
                        <th pSortableColumn="reel" class="text-right">Délai réel <p-sortIcon field="reel" /></th>
                        <th pSortableColumn="predit" class="text-right">Délai prédit <p-sortIcon field="predit" /></th>
                        <th pSortableColumn="erreur" class="text-right">Erreur <p-sortIcon field="erreur" /></th>
                    </tr>
                </ng-template>
                <ng-template #body let-p>
                    <tr>
                        <td class="font-medium">{{ p.container_id }}</td>
                        <td>{{ p.semaine }}</td>
                        <td>{{ p.type_marchandise }}</td>
                        <td>{{ p.pays_origine }}</td>
                        <td>{{ p.agent_declarant }}</td>
                        <td><p-tag [value]="p.circuit" [severity]="p.circuit === 'rouge' ? 'danger' : p.circuit === 'jaune' ? 'warn' : 'success'" /></td>
                        <td class="text-right">{{ p.delai_reel_h | number: '1.0-0' }} h</td>
                        <td class="text-right">{{ p.delai_predit_h | number: '1.0-0' }} h</td>
                        <td class="text-right">
                            <p-tag [value]="(p.erreur_h > 0 ? '+' : '') + (p.erreur_h | number: '1.0-0') + ' h'" [severity]="niveau(p)" />
                        </td>
                    </tr>
                </ng-template>
                <ng-template #emptymessage>
                    <tr>
                        <td colspan="9" class="text-center text-muted-color py-6">Aucun conteneur ne correspond aux filtres.</td>
                    </tr>
                </ng-template>
            </p-table>
            <p class="text-muted-color text-sm mt-4 mb-0">
                Couleur de l'erreur : <span class="text-green-500 font-medium">moins de 12 h</span> · <span class="text-orange-500 font-medium">12 à 36 h</span> · <span class="text-red-500 font-medium">plus de 36 h</span>. Une erreur positive signifie que le modèle a surestimé le délai.
            </p>
        </div>
    `
})
export class Predictions {
    private api = inject(ApiService);

    lignes = signal<Prediction[]>([]);
    total = signal(0);
    chargement = signal(false);
    filtres = signal<Filtres | null>(null);
    erreur = signal<string | null>(null);

    recherche = '';
    circuit: string | null = null;
    marchandise: string | null = null;
    pays: string | null = null;
    agent: string | null = null;
    premier = 0;

    private dernier: TableLazyLoadEvent = { first: 0, rows: 20, sortField: 'erreur', sortOrder: -1 };

    constructor() {
        this.api.filtres().subscribe({ next: (f) => this.filtres.set(f), error: () => {} });
    }

    niveau(p: Prediction): 'success' | 'warn' | 'danger' {
        const e = Math.abs(p.erreur_h);
        return e < 12 ? 'success' : e < 36 ? 'warn' : 'danger';
    }

    appliquer() {
        this.premier = 0;
        this.charger({ ...this.dernier, first: 0 });
    }

    charger(evenement: TableLazyLoadEvent) {
        this.dernier = evenement;
        const taille = evenement.rows ?? 20;
        const page = Math.floor((evenement.first ?? 0) / taille);
        const tri = (Array.isArray(evenement.sortField) ? evenement.sortField[0] : evenement.sortField) ?? 'erreur';
        this.chargement.set(true);
        this.api
            .predictions({
                page,
                taille,
                recherche: this.recherche,
                circuit: this.circuit,
                type_marchandise: this.marchandise,
                pays_origine: this.pays,
                agent_declarant: this.agent,
                tri,
                ordre: evenement.sortOrder ?? -1
            })
            .subscribe({
                next: (r) => {
                    this.erreur.set(null);
                    this.lignes.set(r.lignes);
                    this.total.set(r.total);
                    this.chargement.set(false);
                },
                error: () => {
                    this.erreur.set("Impossible de charger les prédictions depuis l'API.");
                    this.chargement.set(false);
                }
            });
    }
}
