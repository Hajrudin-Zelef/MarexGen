// Lot 18-4 A : onglet Notes — Markdown, titre, étiquettes, client lié,
// épingle, recherche dans tout le texte, enregistrement tout seul
// pendant la saisie, dictée avec ce qui existe. Une note = un fichier
// .md dans data/notes (backend notes.py) ; changée des deux côtés, les
// deux versions sont gardées et c'est dit. Supprimer : corbeille de
// Windows après la question Oui/Non (« Non » par défaut).
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { app } from '../../wails'
import { ecouterAgenda, type Note } from '../../agenda'
import { correspondRecherche } from '../../listes'
import { BarrePages, MenuAfficher, useListe } from '../Listes'
import { Question } from './TableurPanneaux'
import './agenda.css'

// Aperçu Markdown sobre : titres, gras, listes, paragraphes. Le texte
// est échappé avant tout rendu (une note est une donnée).
function apercuMarkdown(texte: string): string {
  const echapper = (t: string) => t
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  const lignes = texte.split('\n')
  const sortie: string[] = []
  let dansListe = false
  for (const ligne of lignes) {
    const propre = echapper(ligne)
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      .replace(/\*([^*]+)\*/g, '<em>$1</em>')
      .replace(/`([^`]+)`/g, '<code>$1</code>')
    const titre = /^(#{1,3})\s+(.*)$/.exec(ligne)
    const item = /^[-*]\s+(.*)$/.exec(ligne)
    if (item) {
      if (!dansListe) { sortie.push('<ul>'); dansListe = true }
      sortie.push(`<li>${echapper(item[1] ?? '').replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')}</li>`)
      continue
    }
    if (dansListe) { sortie.push('</ul>'); dansListe = false }
    if (titre) sortie.push(`<h${(titre[1] ?? '').length + 2}>${echapper(titre[2] ?? '')}</h${(titre[1] ?? '').length + 2}>`)
    else if (ligne.trim()) sortie.push(`<p>${propre}</p>`)
  }
  if (dansListe) sortie.push('</ul>')
  return sortie.join('')
}

export default function Notes() {
  const [notes, setNotes] = useState<Note[]>([])
  const [recherche, setRecherche] = useState('')
  const [ouverte, setOuverte] = useState<Note | null>(null)
  const [message, setMessage] = useState('')
  const [erreur, setErreur] = useState('')
  const [aSupprimer, setASupprimer] = useState<Note | null>(null)
  const [dictee, setDictee] = useState(false)
  const [etiquettes, setEtiquettes] = useState('')
  const minuteur = useRef<ReturnType<typeof setTimeout> | null>(null)
  // Vérité de la saisie : l'écran suit, une réponse tardive du disque
  // n'écrase jamais ce qui vient d'être tapé.
  const courante = useRef<Note | null>(null)
  const aEcrire = useRef(false)
  const file = useRef<Promise<void>>(Promise.resolve())
  // Compteur de frappe et d'écriture : une lecture partie avant est périmée.
  const mouvement = useRef(0)
  // Empreinte écrite par nous → version qui l'a remplacée.
  const suites = useRef(new Map<string, Note>())

  const montrer = useCallback((note: Note | null) => {
    courante.current = note
    setOuverte(note)
  }, [])

  const charger = useCallback(async () => {
    const repere = mouvement.current
    const rep = await app.NotesOutil('lister', {})
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    setErreur('')
    const liste = (rep.notes as Note[]) ?? []
    setNotes(liste)
    // Fichier changé à la main, rien en cours de saisie : relu.
    const ici = courante.current
    const disque = ici && liste.find((n) => n.id === ici.id)
    if (ici && disque && !aEcrire.current && repere === mouvement.current
      && disque.empreinte !== ici.empreinte) {
      montrer(disque)
      setEtiquettes(disque.etiquettes.join(', '))
    }
  }, [montrer])

  const visibles = useMemo(() => notes.filter((n) => correspondRecherche(
    [n.titre, n.texte, n.client, ...n.etiquettes].join(' '), recherche)),
  [notes, recherche])
  const etatListe = useListe('agenda-notes', visibles, { cleFiltre: recherche })

  // Une écriture à la fois : la suivante part de l'empreinte à jour,
  // sinon la note se croirait changée à la main.
  const ecrireNote = useCallback((lire: () => Note | null) => {
    file.current = file.current.then(async () => {
      let note = lire()
      if (!note) return
      for (let s = suites.current.get(note.empreinte); s; s = suites.current.get(s.empreinte)) {
        note = { ...note, id: s.id, empreinte: s.empreinte }
      }
      const { id, empreinte } = note
      mouvement.current += 1
      const rep = await app.NotesOutil('ecrire', {
        note: { ...note, empreinte_base: note.empreinte },
      })
      if (rep.erreur) {
        setErreur(String(rep.erreur))
        return
      }
      setMessage(rep.conflit
        ? String(rep.message ?? 'Les deux versions sont gardées.') : 'Enregistré.')
      // Conflit : la saisie continue dans l'autre version.
      const gardee = (rep.conflit ? rep.autre : rep.note) as Note | undefined
      const ici = courante.current
      mouvement.current += 1
      if (gardee && gardee.empreinte !== empreinte) {
        suites.current.set(empreinte, gardee)
      }
      if (gardee && ici?.id === id) {
        montrer({
          ...ici, id: gardee.id, empreinte: gardee.empreinte,
          fichier: gardee.fichier, titre: rep.conflit ? gardee.titre : ici.titre,
        })
      }
      if (gardee && !rep.conflit) {
        setNotes((avant) => [gardee, ...avant.filter((n) => n.id !== gardee.id)]
          .sort((a, b) => Number(b.epingle) - Number(a.epingle)))
      } else await charger()
    }).catch(() => setErreur('Note non enregistrée, réessaie.'))
  }, [charger, montrer])

  // Ce qui est tapé part tout de suite : autre note, fermeture, départ.
  const vider = useCallback(() => {
    if (minuteur.current) clearTimeout(minuteur.current)
    minuteur.current = null
    if (!aEcrire.current) return
    aEcrire.current = false
    const note = courante.current
    ecrireNote(() => (courante.current?.id === note?.id ? courante.current : note))
  }, [ecrireNote])

  useEffect(() => {
    void charger()
    const arreter = ecouterAgenda(() => void charger())
    return () => { arreter(); vider() }
  }, [charger, vider])

  function modifier(champs: Partial<Note>) {
    if (!courante.current) return
    montrer({ ...courante.current, ...champs })
    aEcrire.current = true
    mouvement.current += 1
    if (minuteur.current) clearTimeout(minuteur.current)
    // Enregistrement tout seul pendant la saisie.
    minuteur.current = setTimeout(vider, 800)
  }

  function ouvrir(note: Note | null) {
    vider()
    montrer(note)
    setEtiquettes(note ? note.etiquettes.join(', ') : '')
    setMessage('')
  }

  function epingler(note: Note) {
    if (courante.current?.id === note.id) {
      modifier({ epingle: !note.epingle })
      vider()
    } else {
      ecrireNote(() => ({ ...note, epingle: !note.epingle }))
    }
  }

  async function nouvelle() {
    const rep = await app.NotesOutil('ecrire', {
      note: { titre: 'Nouvelle note', texte: '', etiquettes: [], client: '' },
    })
    if (rep.erreur) {
      setErreur(String(rep.erreur))
      return
    }
    ouvrir(rep.note as Note)
    void charger()
  }

  async function basculerDictee() {
    if (!dictee) {
      const rep = await app.DicteeDemarrer()
      if (rep.erreur) {
        setErreur(String(rep.erreur))
        return
      }
      setDictee(true)
    } else {
      const rep = await app.DicteeArreter()
      setDictee(false)
      const texte = String(rep.texte ?? '').trim()
      const deja = courante.current?.texte
      if (texte) modifier({ texte: (deja ? deja + '\n' : '') + texte })
    }
  }

  return (
    <div className={`contenu-panneau panneau-notes${ouverte ? ' avec-volet' : ''}`}>
      <div className="agenda-corps">
      <div className="documents-filtres">
        <input
          type="search"
          aria-label="Rechercher dans les notes"
          placeholder="Rechercher dans les notes…"
          value={recherche}
          onChange={(e) => setRecherche(e.target.value)}
        />
        <button type="button" className="bouton-panneau" onClick={() => void nouvelle()}>
          Nouvelle note
        </button>
      </div>
      {erreur && <p className="rappel-erreur" role="alert">{erreur}</p>}
      {message && <p className="agenda-message" role="status">{message}</p>}
      {notes.length === 0 && !ouverte && (
        <p className="panneau-vide">Aucune note pour l'instant.</p>
      )}
      <ul className="notes-liste">
        {etatListe.affiches.map((note) => (
          <li key={note.id} className={ouverte?.id === note.id ? 'active' : ''}>
            <button
              type="button"
              className="notes-ligne"
              onClick={() => { if (note.id !== ouverte?.id) ouvrir(note) }}
              aria-label={`Ouvrir la note : ${note.titre}`}
            >
              <span className="notes-titre">
                {note.epingle ? '📌 ' : ''}{note.titre}
              </span>
              {note.client && <span className="agenda-client">{note.client}</span>}
              {note.etiquettes.length > 0 && (
                <span className="notes-etiquettes">{note.etiquettes.join(' · ')}</span>
              )}
            </button>
            <button
              type="button"
              className="bouton-oublier"
              aria-label={note.epingle ? `Désépingler : ${note.titre}` : `Épingler : ${note.titre}`}
              onClick={() => epingler(note)}
            >
              {note.epingle ? '★' : '☆'}
            </button>
            <button
              type="button"
              className="bouton-oublier"
              aria-label={`Supprimer : ${note.titre}`}
              onClick={() => setASupprimer(note)}
            >
              ✕
            </button>
          </li>
        ))}
      </ul>
      <MenuAfficher etat={etatListe} libelle="Affichage des notes" />
      <BarrePages etat={etatListe} libelle="Pages des notes" />

      </div>
      {ouverte && (
        <div className="notes-editeur agenda-volet">
          <label>
            Titre
            <input value={ouverte.titre} maxLength={200}
              onChange={(e) => modifier({ titre: e.target.value })} />
          </label>
          <label>
            Étiquettes (séparées par des virgules)
            <input
              value={etiquettes}
              onChange={(e) => {
                setEtiquettes(e.target.value)
                modifier({
                  etiquettes: e.target.value.split(',').map((x) => x.trim()).filter(Boolean),
                })
              }}
            />
          </label>
          <label>
            Client lié
            <input value={ouverte.client} maxLength={200}
              onChange={(e) => modifier({ client: e.target.value })} />
          </label>
          <label>
            Texte (Markdown)
            <textarea
              value={ouverte.texte}
              rows={10}
              onChange={(e) => modifier({ texte: e.target.value })}
            />
          </label>
          <div className="volet-boutons">
            <button type="button" onClick={() => void basculerDictee()}
              aria-pressed={dictee}>
              {dictee ? 'Arrêter la dictée' : 'Dicter'}
            </button>
            <button type="button" onClick={() => ouvrir(null)}>Fermer</button>
          </div>
          <div
            className="notes-apercu"
            aria-label="Aperçu de la note"
            dangerouslySetInnerHTML={{ __html: apercuMarkdown(ouverte.texte) }}
          />
        </div>
      )}

      {aSupprimer && (
        <Question
          titre="Supprimer ?"
          texte={`« ${aSupprimer.titre} » ira dans la corbeille de Windows.`}
          danger
          surReponse={(reponse) => {
            const note = aSupprimer
            setASupprimer(null)
            if (reponse !== 'oui') return
            // Fermée d'abord : un enregistrement tardif la recréerait.
            if (courante.current?.id === note.id) {
              if (minuteur.current) clearTimeout(minuteur.current)
              aEcrire.current = false
              montrer(null)
            }
            void file.current
              .then(() => app.NotesOutil('supprimer', { id: note.id }))
              .then(async (rep) => {
                await charger()
                if (rep.erreur) setErreur(String(rep.erreur))
              })
          }}
        />
      )}
    </div>
  )
}
