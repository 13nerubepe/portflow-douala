import { Routes } from '@angular/router';
import { AppLayout } from './app/layout/component/app.layout';
import { TableauDeBord } from './app/pages/tableau-de-bord';
import { Facteurs } from './app/pages/facteurs';
import { Predictions } from './app/pages/predictions';
import { Qualite } from './app/pages/qualite';
import { Versions } from './app/pages/versions';
import { APropos } from './app/pages/a-propos';

export const appRoutes: Routes = [
    {
        path: '',
        component: AppLayout,
        children: [
            { path: '', component: TableauDeBord, title: 'Tableau de bord · PortFlow Douala' },
            { path: 'facteurs', component: Facteurs, title: 'Facteurs de retard · PortFlow Douala' },
            { path: 'predictions', component: Predictions, title: 'Prédictions · PortFlow Douala' },
            { path: 'qualite', component: Qualite, title: 'Qualité des données · PortFlow Douala' },
            { path: 'versions', component: Versions, title: 'Versions du modèle · PortFlow Douala' },
            { path: 'a-propos', component: APropos, title: 'À propos · PortFlow Douala' }
        ]
    },
    { path: '**', redirectTo: '' }
];
