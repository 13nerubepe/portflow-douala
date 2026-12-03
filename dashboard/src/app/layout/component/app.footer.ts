import { Component } from '@angular/core';

@Component({
    standalone: true,
    selector: 'app-footer',
    template: `<div class="layout-footer">
        PortFlow Douala · Groupe 6 · IND5049 M2 Data Science — interface basée sur
        <a href="https://github.com/primefaces/sakai-ng" target="_blank" rel="noopener noreferrer" class="text-primary font-bold hover:underline">Sakai</a>
        (PrimeNG)
    </div>`
})
export class AppFooter {}
