// Glisser-déposer (lot 10, corrigé) : retour visible. Wails rend les chemins
// par runtime.OnFileDrop (surDepotFichiers, wails.ts) ; ici on suit les
// événements DOM pour montrer un voile pendant le survol et prévenir si un
// fichier a été lâché sans qu'aucun chemin ne revienne (sinon : « rien ne
// se passe », impossible de savoir où ça bloque).

export const DELAI_CHEMIN_MS = 3000
const DELAI_SURVOL_MS = 250 // dragover se répète ~toutes les 50 ms pendant le survol

export const AVIS_SANS_CHEMIN =
  'Fichier lâché, mais Windows n’a pas transmis son chemin. Utilise + → Joindre des fichiers. ' +
  '(Si MarexGen est lancé en administrateur, Windows bloque le glisser-déposer depuis l’Explorateur.)'

function porteDesFichiers(e: Event): boolean {
  const types = (e as DragEvent).dataTransfer?.types
  return types ? Array.from(types).includes('Files') : false
}

export interface SuiviGlisser {
  recu: () => void // chemins arrivés de Wails : pas d'avis
  arreter: () => void
}

export function suivreGlisser(
  cible: Window,
  surSurvol: (actif: boolean) => void,
  surSansChemin: () => void,
): SuiviGlisser {
  let minuteurSurvol: number | undefined
  let minuteurChemin: number | undefined
  const finSurvol = () => {
    cible.clearTimeout(minuteurSurvol)
    minuteurSurvol = undefined
    surSurvol(false)
  }
  const survol = (e: Event) => {
    if (!porteDesFichiers(e)) return
    surSurvol(true)
    cible.clearTimeout(minuteurSurvol)
    minuteurSurvol = cible.setTimeout(finSurvol, DELAI_SURVOL_MS)
  }
  const depot = (e: Event) => {
    if (!porteDesFichiers(e)) return
    finSurvol()
    cible.clearTimeout(minuteurChemin)
    minuteurChemin = cible.setTimeout(() => {
      minuteurChemin = undefined
      surSansChemin()
    }, DELAI_CHEMIN_MS)
  }
  cible.addEventListener('dragenter', survol)
  cible.addEventListener('dragover', survol)
  cible.addEventListener('drop', depot)
  return {
    recu: () => {
      cible.clearTimeout(minuteurChemin)
      minuteurChemin = undefined
    },
    arreter: () => {
      cible.removeEventListener('dragenter', survol)
      cible.removeEventListener('dragover', survol)
      cible.removeEventListener('drop', depot)
      cible.clearTimeout(minuteurSurvol)
      cible.clearTimeout(minuteurChemin)
    },
  }
}
