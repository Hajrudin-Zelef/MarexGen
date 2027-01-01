// Lot 19-45 : quand l'écran se fige, le journal le dit (marexgen.log) avec le
// nom de la page, rien d'autre. Le navigateur mesure lui-même : aucun coût.
import { app } from './wails'

const SEUIL_MS = 300

export function suivreLenteurs(): () => void {
  if (typeof PerformanceObserver === 'undefined'
    || !PerformanceObserver.supportedEntryTypes?.includes('longtask')) return () => undefined
  const observateur = new PerformanceObserver((liste) => {
    const pire = Math.max(...liste.getEntries().map((e) => e.duration))
    if (pire < SEUIL_MS) return
    const page = document.querySelector('.barre .barre-bouton.actif')?.textContent?.trim() || 'ouverture'
    void app.NoterLenteur(page, Math.round(pire)).catch(() => undefined)
  })
  observateur.observe({ type: 'longtask', buffered: true })
  return () => observateur.disconnect()
}
