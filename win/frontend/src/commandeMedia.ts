// « mets la vidéo en pause » : commande du lecteur du chat, exécutée tout de
// suite par l'appli, sans appeler le modèle. Le message ENTIER doit être une
// commande : « mets en pause la musique et cherche un devis » part à SAM.
export type ActionMedia = 'pause' | 'lecture' | 'muet' | 'son' | 'fermer'

const MEDIA =
  "(?:(?:la|le|les|l'|cette|ce|ma|mon)\\s*)?(?:videos?|musiques?|lecture|lecteur|youtube|chansons?|film|dessin anime|audio)"
const FIN = '(?: (?:du chat|dans le chat|youtube|en cours|maintenant|tout de suite))*'
const MET = '(?:mets?|mettre|met|remets?)'
const COUPE = '(?:arretes?|arreter|stoppes?|stopper|stop|coupes?|couper|eteins?|eteindre)'
const REPREND = '(?:reprends?|reprendre|relances?|relancer|continues?|continuer|remets?|remettre|joues?|lis)'

const entier = (motif: string) => new RegExp(`^(?:${motif})$`)
const REGLES: Array<[ActionMedia, RegExp]> = [
  ['muet', entier(`(?:${COUPE}|enleves?|enlever) (?:le )?(?:son|volume)(?: de ${MEDIA})?${FIN}|muet|${MET} (?:${MEDIA} )?en (?:muet|sourdine)${FIN}`)],
  ['son', entier(`(?:remets?|remettre|reactives?|retablis) (?:le )?(?:son|volume)(?: de ${MEDIA})?${FIN}`)],
  ['fermer', entier(`(?:fermes?|fermer|enleves?|enlever) ${MEDIA}${FIN}`)],
  ['pause', entier(`(?:${MET} )?(?:(?:${MEDIA}|le navigateur) )?(?:en |sur )?pause(?: ${MEDIA})?${FIN}|${COUPE}(?: ${MEDIA})?${FIN}`)],
  ['lecture', entier(`${REPREND} ${MEDIA}${FIN}|(?:reprends?|play|lecture|enleves? la pause)`)],
]

export function commandeMedia(texte: string): ActionMedia | null {
  if (texte.length > 80) return null
  const t = texte
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[’`]/g, "'")
    .replace(/[.,!?;:«»"]/g, ' ')
    .replace(/-/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^(?:(?:ok|sam|stp|svp|s'il te plait|s'il vous plait|peux tu|tu peux|vas y) )+/, '')
    .replace(/ (?:stp|svp|sam|s'il te plait|s'il vous plait|merci)$/, '')
  return REGLES.find(([, regle]) => regle.test(t))?.[0] ?? null
}
