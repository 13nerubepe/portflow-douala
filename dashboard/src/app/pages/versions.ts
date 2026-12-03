import { Component, effect, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { ChartModule } from 'primeng/chart';
import { MessageModule } from 'primeng/message';
import { TableModule } from 'primeng/table';
import { TagModule } from 'primeng/tag';
import { ApiService, VersionModele } from '@/app/core/api.service';
import { couleursTheme, optionsAxes } from '@/app/core/chart-theme';
import { LayoutService } from '@/app/layout/service/layout.service';

@Component({
    selector: 'app-versions',
    standalone: true,
    imports: [ChartModule, MessageModule, TableModule, TagModule, DecimalPipe],
    template: `
        <div class="card">
            <div class="font-semibold text-xl mb-1">Le modèle dans le temps (Delta Lake time travel)</div>
            <p class="text-muted-color m-0">
                La table gold est rechargée semaine par semaine : chaque semaine crée une version Delta. Chaque modèle v1, v2, v3 relit une ancienne version, apprend sur les semaines passées et se teste sur la semaine qui suit.
            </p>
        </div>

        @if (erreur()) {
            <p-message severity="error" styleClass="mb-6">{{ erreur() }}</p-message>
        }

        <div class="grid grid-cols-12 gap-8">
            <div class="col-span-12 xl:col-span-6">
                <div class="card">
                    <div class="font-semibold text-xl mb-1">Erreur moyenne selon la version</div>
                    <p class="text-muted-color mb-4">MAE en heures, sur la semaine de test de chaque version</p>
                    <p-chart type="line" [data]="donnees()" [options]="options()" height="20rem" />
                </div>
            </div>
            <div class="col-span-12 xl:col-span-6">
                <div class="card">
                    <div class="font-semibold text-xl mb-4">Détail des versions</div>
                    <p-table [value]="versions()" styleClass="p-datatable-sm">
                        <ng-template #header>
                            <tr>
                                <th>Version</th>
                                <th>Entraînement</th>
                                <th>Test</th>
                                <th class="text-right">MAE baseline</th>
                                <th class="text-right">MAE GBT</th>
                                <th class="text-right">R² GBT</th>
                            </tr>
                        </ng-template>
                        <ng-template #body let-v>
                            <tr>
                                <td>
                                    <p-tag [value]="v.version" />
                                    <div class="text-xs text-muted-color mt-1">version Delta {{ v.version_delta_lue }}</div>
                                </td>
                                <td>{{ v.semaines_train }}<div class="text-xs text-muted-color">{{ v.n_train }} conteneurs</div></td>
                                <td>{{ v.semaine_test }}<div class="text-xs text-muted-color">{{ v.n_test }} conteneurs</div></td>
                                <td class="text-right">{{ v.baseline.mae | number: '1.1-1' }} h</td>
                                <td class="text-right font-semibold">{{ v.gbt.mae | number: '1.1-1' }} h</td>
                                <td class="text-right">{{ v.gbt.r2 | number: '1.2-2' }}</td>
                            </tr>
                        </ng-template>
                        <ng-template #emptymessage>
                            <tr><td colspan="6" class="text-center text-muted-color py-6">Aucune version : lancez ml/comparer_versions.py</td></tr>
                        </ng-template>
                    </p-table>
                    <p class="text-muted-color text-sm mt-4 mb-0">Le GBT doit rester sous la baseline à chaque version. Si son erreur remontait nettement, ce serait le signal qu'il faut réentraîner le modèle.</p>
                </div>
            </div>
        </div>
    `
})
export class Versions {
    private api = inject(ApiService);
    private layout = inject(LayoutService);

    versions = signal<VersionModele[]>([]);
    erreur = signal<string | null>(null);
    donnees = signal<any>(null);
    options = signal<any>(null);

    constructor() {
        this.api.metrics().subscribe({
            next: (m) => this.versions.set(m.filter((x) => x.type === 'comparaison_temporelle')),
            error: () => this.erreur.set("Impossible de charger les versions depuis l'API.")
        });
        effect(() => {
            this.layout.layoutConfig().darkTheme;
            const v = this.versions();
            setTimeout(() => this.dessiner(v), 150);
        });
    }

    private dessiner(versions: VersionModele[]) {
        const c = couleursTheme();
        this.donnees.set({
            labels: versions.map((v) => `${v.version} (test ${v.semaine_test})`),
            datasets: [
                { label: 'Baseline', data: versions.map((v) => v.baseline.mae), borderColor: c.gris, backgroundColor: c.gris, borderDash: [6, 4], tension: 0.3 },
                { label: 'GBT', data: versions.map((v) => v.gbt.mae), borderColor: c.orange, backgroundColor: c.orange, borderWidth: 3, tension: 0.3 }
            ]
        });
        const opts: any = optionsAxes(false, 'MAE (heures)');
        opts.scales.y.beginAtZero = true;
        this.options.set(opts);
    }
}
