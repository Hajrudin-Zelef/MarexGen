// Panneau Modèles (spec §4.2 : ports de /modeles, /providers). La liste
// reflète l'ordre d'essai des slots du pont (pont:ok {modeles}, index 0 =
// prioritaire — même sémantique que /modeles du CLI) ; les autres restent en
// secours. Groupage par fournisseur (retour test Win11) : le nom du
// fournisseur est en MAJUSCULES gras avec une couleur par fournisseur —
// palette déterministe par nom (hash), indépendante de l'ordre. Les index
// passés à surChoisir restent ceux de la liste plate (sémantique set_model du
// CLI). Présentationnel : ChoisirModele est délégué à Chat.tsx.

// Modele : miroir exact de la réponse list_models de src/bridge.py
// ({label, fournisseur, prioritaire}), consommé aussi par la barre de saisie.
export interface RaisonnementModele {
  etat: 'reglable' | 'toujours' | 'aucun' | 'inconnu'
  defaut: boolean
}

export interface Modele {
  label: string
  fournisseur: string
  prioritaire: boolean
  raisonnement?: RaisonnementModele
  // Lot 15 : identifiant du fournisseur (deepseek, ollama…) et IA
  // locale (« Sur mon PC ») — optionnels, anciens payloads inchangés.
  fournisseur_id?: string
  local?: boolean
  // Lot 19-33 : « fournisseur/identifiant » et niveaux de réflexion acceptés.
  ref?: string
  niveaux?: string[]
}

// PALETTE_PROVIDEURS : couleurs de distinction, fixes pour les fournisseurs
// connus ; inconnus → couleur dérivée du nom (hash stable, pas d'ordre).
const PALETTE_PROVIDEURS: Record<string, string> = {
  DeepSeek: '#1e6feb',
  OpenRouter: '#8b5cf6',
  'OpenCode Go': '#0e9f6e',
  OpenCode: '#0e9f6e',
}

function couleurFournisseur(nom: string): string {
  const connue = PALETTE_PROVIDEURS[nom]
  if (connue) return connue
  let h = 0
  for (let i = 0; i < nom.length; i++) h = (h * 31 + nom.charCodeAt(i)) >>> 0
  const teinte = h % 360
  return `hsl(${teinte} 65% 45%)`
}

export interface GroupeFournisseur {
  nom: string
  couleur: string
  local?: boolean // lot 15 : IA « Sur mon PC »
  // index originaux dans la liste plate (sémantique set_model)
  entrees: Array<{ index: number; modele: Modele }>
}

export function grouper(modeles: Modele[]): GroupeFournisseur[] {
  const groupes = new Map<string, GroupeFournisseur>()
  modeles.forEach((modele, index) => {
    // Lot 15 : groupé par fournisseur_id quand le pont le donne
    // (deux fournisseurs peuvent partager un nom affiché).
    const cle = modele.fournisseur_id || modele.fournisseur
    let g = groupes.get(cle)
    if (!g) {
      g = {
        nom: modele.fournisseur,
        couleur: couleurFournisseur(modele.fournisseur),
        local: modele.local === true,
        entrees: [],
      }
      groupes.set(cle, g)
    }
    g.entrees.push({ index, modele })
  })
  return [...groupes.values()] // ordre d'apparition = ordre d'essai des slots
}

interface ModelesProps {
  modeles: Modele[] | null
  surChoisir: (index: number) => void
}

export default function Modeles({ modeles, surChoisir }: ModelesProps) {
  if (!modeles) {
    return (
      <div className="contenu-panneau">
        <p className="panneau-vide">Chargement des modèles…</p>
      </div>
    )
  }
  return (
    <div className="contenu-panneau">
      {grouper(modeles).map((groupe) => (
        <section key={groupe.nom} className="groupe-fournisseur">
          <h4
            className="titre-fournisseur"
            style={{ color: groupe.couleur }}
          >
            {groupe.nom.toUpperCase()}
            {groupe.local ? ' · SUR MON PC' : ''}
          </h4>
          <ul>
            {groupe.entrees.map(({ index, modele }) => (
              <li key={`${modele.label}-${index}`}>
                <span className="item-texte">{modele.label}</span>
                {modele.prioritaire && <span className="prioritaire">prioritaire</span>}
                <button type="button" className="bouton-choisir-modele" onClick={() => surChoisir(index)}>
                  Choisir {modele.label}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
      <p className="detail-contexte">
        Ordre d&apos;essai : le slot prioritaire répond d&apos;abord, les autres restent en secours.
      </p>
    </div>
  )
}
