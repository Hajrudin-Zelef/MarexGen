// Lot 18-2 E : rond de chargement partagé (lancement, connexion).
// role="status" + aria-live pour les lecteurs d'écran ; l'animation
// s'arrête avec prefers-reduced-motion (theme.css).
export function RondChargement({ texte }: { texte: string }) {
  return (
    <p className="chargement" role="status" aria-live="polite">
      <span className="chargement-rond" aria-hidden="true" />
      <span>{texte}</span>
    </p>
  )
}

