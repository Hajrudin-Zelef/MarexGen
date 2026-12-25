// Lot 14m : état du bouton cerveau (raisonnement par modèle).
import type { Modele } from './components/panneaux/Modeles'

export interface EtatRaisonnement {
  actif: boolean
  disponible: boolean
  titre: string
}

const ACTIVE = 'Raisonnement activé : plus réfléchi, plus lent'
const DESACTIVE = 'Raisonnement désactivé : plus rapide'

export function cleRaisonnement(modele: Pick<Modele, 'label' | 'fournisseur'>): string {
  return `${modele.fournisseur}|${modele.label}`
}

function valeurReglage(
  modele: Pick<Modele, 'label' | 'fournisseur'>,
  reglages: Record<string, boolean> | undefined,
): boolean | undefined {
  const v = reglages?.[cleRaisonnement(modele)]
  return typeof v === 'boolean' ? v : undefined
}

export function etatRaisonnement(
  modele: Modele | null | undefined,
  reglages: Record<string, boolean> | undefined,
): EtatRaisonnement {
  if (!modele) {
    return { actif: false, disponible: false, titre: 'Réglage non disponible chez ce fournisseur' }
  }
  if (modele.fournisseur === 'DeepSeek') {
    const actif = valeurReglage(modele, reglages) ?? true
    return { actif, disponible: true, titre: actif ? ACTIVE : DESACTIVE }
  }
  if (modele.fournisseur === 'OpenCodeGo') {
    return { actif: false, disponible: false, titre: 'Réglage non disponible chez ce fournisseur' }
  }
  const info = modele.raisonnement
  if (modele.fournisseur === 'OpenRouter' && !info) {
    return { actif: false, disponible: false, titre: 'Information pas encore disponible' }
  }
  if (!info) {
    return { actif: false, disponible: false, titre: 'Réglage non disponible chez ce fournisseur' }
  }
  if (info.etat === 'inconnu') {
    return { actif: false, disponible: false, titre: 'Information pas encore disponible' }
  }
  if (info.etat === 'aucun') {
    return { actif: false, disponible: false, titre: 'Ce modèle ne raisonne pas' }
  }
  if (info.etat === 'toujours') {
    return { actif: true, disponible: false, titre: 'Ce modèle raisonne toujours' }
  }
  const actif = valeurReglage(modele, reglages) ?? Boolean(info.defaut)
  return { actif, disponible: true, titre: actif ? ACTIVE : DESACTIVE }
}

export function basculerRaisonnement(
  modele: Modele | null | undefined,
  reglages: Record<string, boolean> | undefined,
): Record<string, boolean> | null {
  if (!modele) return null
  const etat = etatRaisonnement(modele, reglages)
  if (!etat.disponible) return null
  return { ...(reglages ?? {}), [cleRaisonnement(modele)]: !etat.actif }
}
