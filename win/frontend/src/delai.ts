/** 90 s : le premier démarrage de Python peut être long.
 * Jamais de rond sans fin (lot 18-2 E) : au-delà du délai, l'appel
 * est abandonné côté écran et l'erreur s'affiche, champ réutilisable. */
export function avecDelai<T>(promesse: Promise<T>, ms = 90000): Promise<T> {
  return Promise.race([
    promesse,
    new Promise<never>((_, rejeter) =>
      setTimeout(() => rejeter(new Error('délai dépassé')), ms)),
  ])
}
