// Lot 16E : panne à montrer après un clic sur une bulle du Gardien.
// Mon PC peut être déjà ouvert ou s'ouvrir juste après : la cible attend
// ici jusqu'à ce que la panne soit affichée.
let cible = ''
const ecouteurs = new Set<() => void>()

export function viserPanne(id: string) {
  cible = id
  for (const ecouteur of [...ecouteurs]) ecouteur()
}

export function panneVisee(): string {
  return cible
}

export function panneMontree() {
  cible = ''
}

export function surPanneVisee(cb: () => void): () => void {
  ecouteurs.add(cb)
  return () => {
    ecouteurs.delete(cb)
  }
}
