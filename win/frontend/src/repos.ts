// Mise au repos des animations décoratives (robot, logo, halos, pastille).
// Animées sans fin, elles redessinent la fenêtre 60 fois par seconde même
// quand personne ne touche à rien : 12 à 24 % d'un processeur mesurés. Elles
// se figent sur place après quelques secondes sans geste, ou dès que la
// fenêtre perd le focus, et repartent au premier clic ou à la première touche.
// Lot 19-43 : bouger la souris ne les réveille plus, et défiler les fige :
// l'écran garde toute sa force pour le mouvement demandé.
const DELAI_REPOS = 4_000

export function installerRepos(racine: HTMLElement = document.documentElement): () => void {
  let minuteur = 0
  let dernier = 0
  const reposer = () => {
    window.clearTimeout(minuteur)
    racine.classList.add('au-repos')
  }
  const reveiller = () => {
    if (document.hidden) return
    const maintenant = Date.now()
    const endormi = racine.classList.contains('au-repos')
    // Une touche tenue se répète : un réarmement par seconde.
    if (!endormi && maintenant - dernier < 1000) return
    dernier = maintenant
    if (endormi) racine.classList.remove('au-repos')
    window.clearTimeout(minuteur)
    minuteur = window.setTimeout(reposer, DELAI_REPOS)
  }
  const visibilite = () => (document.hidden ? reposer() : reveiller())
  const gestes = ['pointerdown', 'keydown'] as const
  const options = { passive: true, capture: true }
  gestes.forEach((g) => window.addEventListener(g, reveiller, options))
  window.addEventListener('wheel', reposer, options)
  window.addEventListener('focus', reveiller)
  window.addEventListener('blur', reposer)
  document.addEventListener('visibilitychange', visibilite)
  reveiller()
  return () => {
    window.clearTimeout(minuteur)
    gestes.forEach((g) => window.removeEventListener(g, reveiller, options))
    window.removeEventListener('wheel', reposer, options)
    window.removeEventListener('focus', reveiller)
    window.removeEventListener('blur', reposer)
    document.removeEventListener('visibilitychange', visibilite)
    racine.classList.remove('au-repos')
  }
}
