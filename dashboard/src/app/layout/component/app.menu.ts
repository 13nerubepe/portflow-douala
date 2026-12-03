import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { MenuItem } from 'primeng/api';
import { AppMenuitem } from './app.menuitem';

@Component({
    selector: 'app-menu',
    standalone: true,
    imports: [CommonModule, AppMenuitem, RouterModule],
    template: `<ul class="layout-menu">
        @for (item of model; track item.label) {
            @if (!item.separator) {
                <li app-menuitem [item]="item" [root]="true"></li>
            } @else {
                <li class="menu-separator"></li>
            }
        }
    </ul> `,
})
export class AppMenu {
    model: MenuItem[] = [];

    ngOnInit() {
        this.model = [
            {
                label: 'Résultats',
                items: [
                    { label: 'Tableau de bord', icon: 'pi pi-fw pi-home', routerLink: ['/'] },
                    { label: 'Facteurs de retard', icon: 'pi pi-fw pi-chart-bar', routerLink: ['/facteurs'] },
                    { label: 'Prédictions', icon: 'pi pi-fw pi-table', routerLink: ['/predictions'] }
                ]
            },
            {
                label: 'Pipeline',
                items: [
                    { label: 'Qualité des données', icon: 'pi pi-fw pi-filter', routerLink: ['/qualite'] },
                    { label: 'Versions du modèle', icon: 'pi pi-fw pi-history', routerLink: ['/versions'] }
                ]
            },
            {
                label: 'Projet',
                items: [
                    { label: 'À propos', icon: 'pi pi-fw pi-info-circle', routerLink: ['/a-propos'] },
                    { label: 'Code source', icon: 'pi pi-fw pi-github', url: 'https://github.com/13nerubepe/portflow-douala', target: '_blank' }
                ]
            }
        ];
    }
}
