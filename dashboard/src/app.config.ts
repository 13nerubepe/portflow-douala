import { provideHttpClient, withFetch } from '@angular/common/http';
import { registerLocaleData } from '@angular/common';
import localeFr from '@angular/common/locales/fr';
import { ApplicationConfig, LOCALE_ID, provideZonelessChangeDetection } from '@angular/core';
import { provideRouter, withEnabledBlockingInitialNavigation, withInMemoryScrolling } from '@angular/router';
import Aura from '@primeuix/themes/aura';
import { providePrimeNG } from 'primeng/config';
import { appRoutes } from './app.routes';

// Nombres et dates au format français (1 234,5)
registerLocaleData(localeFr, 'fr');

export const appConfig: ApplicationConfig = {
    providers: [
        provideRouter(appRoutes, withInMemoryScrolling({ anchorScrolling: 'enabled', scrollPositionRestoration: 'enabled' }), withEnabledBlockingInitialNavigation()),
        provideHttpClient(withFetch()),
        provideZonelessChangeDetection(),
        { provide: LOCALE_ID, useValue: 'fr' },
        providePrimeNG({
            theme: { preset: Aura, options: { darkModeSelector: '.app-dark' } },
            translation: {
                startsWith: 'Commence par',
                contains: 'Contient',
                equals: 'Égal à',
                clear: 'Effacer',
                apply: 'Appliquer',
                emptyMessage: 'Aucun résultat',
                emptyFilterMessage: 'Aucun résultat',
                searchMessage: '{0} résultats',
                selectionMessage: '{0} éléments sélectionnés',
                emptySearchMessage: 'Aucun résultat'
            }
        })
    ]
};
