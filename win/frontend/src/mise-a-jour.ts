// Lot 19-4 : mise à jour, côté écran — taille lisible et lecture
// prudente de l'état (binding absent dans les tests/ancienne appli :
// aucun bandeau inventé).
import { app, type EtatMiseAJour } from './wails'

// État vide local (le module wails a le sien pour ses replis) :
// aucun bandeau inventé quand le binding est absent.
export const ETAT_MAJ_VIDE: EtatMiseAJour = {
  version_actuelle: '', installee: false, licence_ok: false, prevenir: true,
  disponible: false, version_disponible: '', date: '', nouveautes: [],
  taille: 0, complet: false, prete: false, telechargement: false, recu: 0,
  sam_en_cours: false, attente_sam: false, bandeau: false, pastille: false,
  ecartee: false, message: '', erreur: '', message_a_jour: '',
  nouveautes_montrees: null,
}

export function formaterTailleMAJ(octets: number): string {
  if (!octets || octets <= 0) return ''
  const mo = octets / (1024 * 1024)
  if (mo < 1) return `${Math.max(1, Math.round(octets / 1024))} Ko`
  if (mo < 1024) return `${mo < 10 ? mo.toFixed(1).replace('.', ',') : Math.round(mo)} Mo`
  return `${(mo / 1024).toFixed(1).replace('.', ',')} Go`
}

export async function lireEtatMAJ(): Promise<EtatMiseAJour> {
  try {
    if (typeof app.MiseAJourEtat !== 'function') return ETAT_MAJ_VIDE
    return { ...ETAT_MAJ_VIDE, ...(await app.MiseAJourEtat()) }
  } catch {
    return ETAT_MAJ_VIDE
  }
}
