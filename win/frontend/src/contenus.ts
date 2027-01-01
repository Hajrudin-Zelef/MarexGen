// Lot 19-36 : fichiers collés ou lâchés sans chemin. Leur contenu passe par Go
// (JoindreContenu), qui les enregistre et rend un fichier joint ordinaire.
import { app, type InfoFichier } from './wails'

const CONTENU_MAX = 20 * 1024 * 1024 // même limite que Go
const CONTENUS_MAX = 20

function enBase64(fichier: File): Promise<string> {
  return new Promise((ok, echec) => {
    const lecteur = new FileReader()
    lecteur.onload = () => ok(String(lecteur.result).split(',', 2)[1] ?? '')
    lecteur.onerror = () => echec(lecteur.error)
    lecteur.readAsDataURL(fichier)
  })
}

// Un par un : pas vingt images en mémoire à la fois.
export async function lireContenus(fichiers: File[]): Promise<InfoFichier[]> {
  const infos: InfoFichier[] = []
  for (const fichier of fichiers.slice(0, CONTENUS_MAX)) {
    const nom = fichier.name || 'image.png'
    try {
      infos.push(fichier.size > CONTENU_MAX
        ? { nom, taille: fichier.size, erreur: 'trop lourd (20 Mo au plus) : joins-le avec + → Joindre des fichiers' }
        : await app.JoindreContenu(nom, await enBase64(fichier)))
    } catch {
      infos.push({ nom, taille: 0, erreur: 'illisible (un dossier se joint avec +)' })
    }
  }
  return infos
}
