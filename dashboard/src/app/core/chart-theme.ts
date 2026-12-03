/** Couleurs et options Chart.js lues dans le thème PrimeNG (clair ou sombre). */
export function couleursTheme() {
    const s = getComputedStyle(document.documentElement);
    const v = (nom: string) => s.getPropertyValue(nom).trim();
    return {
        texte: v('--text-color'),
        texteDiscret: v('--text-color-secondary'),
        bordure: v('--surface-border'),
        primaire: v('--p-primary-500'),
        primaireClair: v('--p-primary-200'),
        orange: v('--p-orange-500'),
        vert: v('--p-green-500'),
        rouge: v('--p-red-500'),
        gris: v('--p-surface-400')
    };
}

export function optionsAxes(horizontal = false, titreValeurs = '') {
    const c = couleursTheme();
    const axeValeurs = {
        ticks: { color: c.texteDiscret },
        grid: { color: c.bordure, drawTicks: false },
        title: { display: !!titreValeurs, text: titreValeurs, color: c.texteDiscret }
    };
    const axeCategories = { ticks: { color: c.texteDiscret }, grid: { display: false } };
    return {
        maintainAspectRatio: false,
        indexAxis: horizontal ? 'y' : 'x',
        plugins: { legend: { labels: { color: c.texte } } },
        scales: horizontal ? { x: axeValeurs, y: axeCategories } : { x: axeCategories, y: axeValeurs }
    };
}

/** Nom lisible des variables du modèle. */
export const NOMS_VARIABLES: Record<string, string> = {
    type_marchandise: 'Marchandise',
    pays_origine: "Pays d'origine",
    agent_declarant: 'Agent déclarant',
    circuit: 'Circuit douanier',
    type_conteneur: 'Type de conteneur',
    resultat: 'Résultat du scan',
    inspection_physique: 'Inspection physique',
    valeur_cfa: 'Valeur déclarée',
    poids_kg: 'Poids',
    valeur_par_kg: 'Valeur par kg',
    jour_semaine_depot: 'Jour du dépôt',
    mois_depot: 'Mois du dépôt',
    attente_avant_depot_h: 'Attente avant dépôt',
    occupation_parc: 'Occupation du parc',
    agent_delai_moyen_hist: "Historique de l'agent (délai)",
    agent_volume_hist: "Historique de l'agent (volume)"
};
