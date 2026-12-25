// Lot 14n : helpers « Parler à SAM » (purs, testables sans micro).
export function estStopOuMerci(texte: string): boolean {
  const propre = texte.trim().toLowerCase().replace(/[.!?…]+$/, '').trim()
  return propre === 'stop' || propre === 'merci'
}

export function estCommandeSlash(texte: string): boolean {
  return texte.trim().startsWith('/')
}

// Détecteur de fin de phrase : bruit ambiant = 20e centile des niveaux
// des 3 dernières secondes, seuil = ambiant × 3 borné [0,015 ; 0,06],
// dès la première mesure réelle. Parler tout de suite est détecté :
// le seuil ne peut pas dépasser 0,06.
export class DetecteurSilence {
  private historique: Array<{ niveau: number; quand: number }> = []
  private parle = false
  private dernierSon = 0

  get aParle(): boolean {
    return this.parle
  }

  seuil(): number {
    if (this.historique.length === 0) return 0.06
    const tries = this.historique.map((m) => m.niveau).sort((a, b) => a - b)
    const ambiant = tries[Math.floor(tries.length * 0.2)] ?? 0
    return Math.min(0.06, Math.max(0.015, ambiant * 3))
  }

  // Rend true quand la phrase est finie (1,5 s de silence après parole).
  mesurer(niveau: number, maintenant: number): boolean {
    this.historique.push({ niveau, quand: maintenant })
    this.historique = this.historique.filter((m) => maintenant - m.quand <= 3000)
    if (niveau > this.seuil()) {
      this.parle = true
      this.dernierSon = maintenant
      return false
    }
    return this.parle && maintenant - this.dernierSon >= 1500
  }
}
