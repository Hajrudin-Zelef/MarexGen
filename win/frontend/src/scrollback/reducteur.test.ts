import { describe, expect, it } from 'vitest'
import {
  etatInitial,
  formaterMeta,
  scrollbackReducer,
  type EtatScrollback,
  type EvenementScrollback,
  type MetaTour,
} from './reducteur'

// Miroir exact du meta émis par src/bridge.py (tour_fin, spec §4.2) : champs
// absents quand le backend ne les expose pas.
const metaComplet: MetaTour = {
  repondu: true,
  code_execute: false,
  temps: 3.2,
  modele: 'GPT-5.1 → Ollama local',
  tokens_entree: 120,
  tokens_sortie: 45,
  tokens_total: 165,
  cache: 80,
  cout: 0.0043,
}

// Purity check : état profondément gelé → le réducteur ne doit NI muter l'état
// ni les événements qu'on lui passe (réducteur pur, aucune donnée modifiée).
function geler<T>(valeur: T): T {
  if (valeur !== null && typeof valeur === 'object') {
    Object.values(valeur as Record<string, unknown>).forEach(geler)
    Object.freeze(valeur)
  }
  return valeur
}

function reduire(etat: EtatScrollback, ...evenements: EvenementScrollback[]): EtatScrollback {
  return evenements.reduce(scrollbackReducer, etat)
}

const tourDebut: EvenementScrollback = { type: 'tourDebut' }
const delta = (texte: string): EvenementScrollback => ({ type: 'texteDelta', texte })

describe('blocs d’activité mis à jour en place (spec §5.1)', () => {
  it('(a) 3 texte_delta d’un même tour → 1 seul bloc, contenu concaténé', () => {
    const etat = reduire(etatInitial(), tourDebut, delta('Bonjour'), delta(' le'), delta(' monde'))

    expect(etat.blocs).toHaveLength(1)
    const bloc = etat.blocs.at(0)
    expect(bloc?.genre).toBe('message')
    expect(bloc?.contenu).toBe('Bonjour le monde')
    expect(bloc?.fige).toBe(false)
  })

  it('2 exec_output d’un même tour → 1 bloc d’activité, sortie accumulée', () => {
    const etat = reduire(etatInitial(), tourDebut, { type: 'execOutput', texte: '$ ls\n' }, { type: 'execOutput', texte: 'a  b\n' })

    expect(etat.blocs).toHaveLength(1)
    expect(etat.blocs.at(0)?.id.startsWith('sortie-')).toBe(true)
    expect(etat.blocs.at(0)?.contenu).toBe('$ ls\na  b\n')
  })

  it('statut périodique → le MÊME bloc est réécrit en place, pas empilé', () => {
    const etat = reduire(
      etatInitial(),
      tourDebut,
      { type: 'statut', texte: 'Phase : exécution' },
      { type: 'statut', texte: 'Phase : rédaction de la réponse' },
    )

    expect(etat.blocs).toHaveLength(1)
    expect(etat.blocs.at(0)?.id.startsWith('statut-')).toBe(true)
    expect(etat.blocs.at(0)?.contenu).toBe('Phase : rédaction de la réponse')
  })

  it('statutEfface retire le bloc de statut vivant (le spinner n’est pas un artefact final)', () => {
    const etat = reduire(
      etatInitial(),
      tourDebut,
      { type: 'statut', texte: 'Phase : exécution' },
      { type: 'statutEfface' },
    )

    expect(etat.blocs).toHaveLength(0)
  })

  it('un texte_delta après une méta figée démarre un NOUVEAU bloc (id unique)', () => {
    const etat = reduire(
      etatInitial(),
      tourDebut,
      delta('tour un'),
      { type: 'tourFin', meta: metaComplet },
      tourDebut,
      delta('tour deux'),
    )

    expect(etat.blocs).toHaveLength(3)
    const [premier, , troisieme] = etat.blocs
    expect(premier?.id).not.toBe(troisieme?.id)
    expect(troisieme?.contenu).toBe('tour deux')
  })
})

describe('gel à tour_fin (spec §5.1)', () => {
  it('(b) tour_fin fige tous les blocs vivants et ajoute le bloc méta figé', () => {
    const etat = reduire(
      etatInitial(),
      tourDebut,
      { type: 'statut', texte: 'Phase : exécution' },
      delta('La réponse.'),
      { type: 'tourFin', meta: metaComplet },
    )

    expect(etat.blocs).toHaveLength(3)
    expect(etat.blocs.every((b) => b.fige)).toBe(true)
    const meta = etat.blocs.at(-1)
    expect(meta?.genre).toBe('meta')
    expect(meta?.contenu).toBe(formaterMeta(metaComplet))
  })

  it('tour_debut fige les reliquats d’un tour interrompu (jamais de concat across tours)', () => {
    const etat = reduire(etatInitial(), delta('réponse inachevée…'), tourDebut, delta('suite'))

    expect(etat.blocs).toHaveLength(2)
    expect(etat.blocs.at(0)?.fige).toBe(true)
    expect(etat.blocs.at(1)?.contenu).toBe('suite')
  })
})

describe('suivi auto et gel du défilement (spec §5.2–5.3)', () => {
  it('(c) delta après utilisateurRemonte : le bloc grossit en place, compté UNE fois', () => {
    let etat = reduire(etatInitial(), tourDebut, delta('première ligne'))
    expect(etat.suiviAuto).toBe(true)
    // le bloc a été créé pendant le suivi auto : il compte déjà pour une
    // arrivée (le compteur n'est affiché qu'après la remontée, §5.3)
    expect(etat.nonVus).toBe(1)

    etat = reduire(etat, { type: 'utilisateurRemonte' })
    expect(etat.suiviAuto).toBe(false)

    etat = reduire(etat, delta(' — suite du flux'))
    // une série de deltas qui fait grossir le MÊME bloc = toujours la même
    // arrivée : nonVus ne s'incrémente PAS par événement
    expect(etat.nonVus).toBe(1)
    // le flux continue quand même : le bloc vivant reçoit le texte en place
    expect(etat.blocs.at(-1)?.contenu).toBe('première ligne — suite du flux')
  })

  it('(d) retourAuBas → suiviAuto:true et nonVus:0', () => {
    let etat = reduire(
      etatInitial(),
      tourDebut,
      delta('un'),
      { type: 'utilisateurRemonte' },
      delta('deux'),
      delta('trois'),
    )
    // 3 deltas → 1 seul bloc créé : le compteur compte l'arrivée, pas les événements
    expect(etat.nonVus).toBe(1)

    etat = reduire(etat, { type: 'retourAuBas' })

    expect(etat.suiviAuto).toBe(true)
    expect(etat.nonVus).toBe(0)
  })

  it('en stream, 40 deltas après utilisateurRemonte → nonVus = 1 (le bloc), puis +1 au tourFin', () => {
    let etat = reduire(etatInitial(), { type: 'utilisateurRemonte' })
    expect(etat.nonVus).toBe(0) // remontée sans contenu sous la position gelée

    const deltas = Array.from({ length: 40 }, (_, i) => delta(`mot ${i} `))
    etat = reduire(etat, tourDebut, ...deltas)

    expect(etat.blocs).toHaveLength(1)
    // 40 événements, 1 seul bloc créé : le compteur compte le NOUVEAU CONTENU,
    // pas les événements (sinon « Nouveau contenu ↓ (40) » pendant le streaming)
    expect(etat.nonVus).toBe(1)

    etat = reduire(etat, { type: 'tourFin', meta: metaComplet })
    // fin de réponse visible : le pied de page méta est une arrivée de plus
    expect(etat.nonVus).toBe(2)
  })

  it('les créations de blocs alimentent le compteur même pendant le suivi (affiché seulement après remontée)', () => {
    const etat = reduire(etatInitial(), tourDebut, delta('x'), { type: 'execOutput', texte: 'y' })

    expect(etat.suiviAuto).toBe(true)
    expect(etat.nonVus).toBe(2) // 2 blocs créés ; le bouton n'apparaît qu'après remontée
    expect(scrollbackReducer(etat, { type: 'retourAuBas' }).nonVus).toBe(0)
  })

  it('(e) un nouveau bloc d’activité pendant le gel s’ajoute EN BAS, sans toucher aux blocs figés', () => {
    const etatFige = reduire(
      etatInitial(),
      tourDebut,
      delta('réponse précédente'),
      { type: 'tourFin', meta: { repondu: true, code_execute: false, temps: 1.0 } },
      { type: 'utilisateurRemonte' },
    )
    const fige = etatFige.blocs.at(0)

    const etat = reduire(etatFige, tourDebut, delta('nouveau tour, l’utilisateur est remonté'))

    expect(etat.suiviAuto).toBe(false)
    // compteur depuis le dernier retourAuBas : message + méta (créés pendant le
    // suivi, non affichés car suivi auto) + le nouveau bloc créé après remontée
    expect(etat.nonVus).toBe(3)
    expect(etat.blocs).toHaveLength(3) // message figé + méta de fin + nouveau message
    expect(etat.blocs.at(0)).toBe(fige) // même objet : rien n’a bougé
    expect(etat.blocs.at(-1)?.contenu).toBe('nouveau tour, l’utilisateur est remonté')
  })

  it('retourAuBas sans avoir remonté est un no-op (identité conservée)', () => {
    const etat = etatInitial()
    expect(scrollbackReducer(etat, { type: 'retourAuBas' })).toBe(etat)
  })

  it('utilisateurRemonte répété est un no-op (la vue reste gelée, nonVus continue de compter)', () => {
    let etat = reduire(etatInitial(), delta('a'), { type: 'utilisateurRemonte' })
    etat = reduire(etat, { type: 'utilisateurRemonte' }, delta('b'))

    expect(etat.suiviAuto).toBe(false)
    expect(etat.nonVus).toBe(1)
  })
})

describe('blocs ajoutés directement dans leur forme finale', () => {
  it('messageUtilisateur → bloc message figé', () => {
    const etat = reduire(etatInitial(), { type: 'messageUtilisateur', texte: 'salut SAM' })

    expect(etat.blocs).toHaveLength(1)
    expect(etat.blocs.at(0)).toMatchObject({ genre: 'message', contenu: 'salut SAM', fige: true })
  })

  it('erreur → bloc d’activité figé portant le message', () => {
    const etat = reduire(etatInitial(), { type: 'erreur', message: 'coffre verrouillé' })

    expect(etat.blocs.at(0)?.fige).toBe(true)
    expect(etat.blocs.at(0)?.contenu).toBe('coffre verrouillé')
  })

  it('crash → bloc figé mentionnant la tentative de relance', () => {
    const etat = reduire(etatInitial(), { type: 'crash', tentative: 2 })

    expect(etat.blocs.at(0)?.fige).toBe(true)
    expect(etat.blocs.at(0)?.contenu).toContain('2')
  })

  it('suiteProposee → bloc figé (la demande « continuer ? » du CLI v2.1)', () => {
    const etat = reduire(etatInitial(), { type: 'suiteProposee' })

    expect(etat.blocs.at(0)?.fige).toBe(true)
    expect(etat.blocs.at(0)?.contenu).toBeTruthy()
  })
})

describe('sessionChargee', () => {
  it('réinitialise le déroulé (nouveau transcript) : blocs vides, suivi auto, compteur 0', () => {
    const etat = reduire(
      etatInitial(),
      delta('ancienne conversation'),
      { type: 'utilisateurRemonte' },
      delta('plus'),
      { type: 'sessionChargee' },
    )

    expect(etat).toEqual({ blocs: [], suiviAuto: true, nonVus: 0 })
  })
})

describe('pureté du réducteur', () => {
  it('ne mute ni l’état ni les événements (deepFreeze)', () => {
    const etatBrut: EtatScrollback = {
      blocs: [{ id: 'message-1', genre: 'message', contenu: 'a', fige: false }],
      suiviAuto: true,
      nonVus: 0,
    }
    const etat = geler(etatBrut)
    const evenement = geler<EvenementScrollback>({ type: 'texteDelta', texte: 'b' })

    const suivant = scrollbackReducer(etat, evenement)

    expect(suivant.blocs.at(0)?.contenu).toBe('ab')
    expect(etat.blocs.at(0)?.contenu).toBe('a') // l’état d’entrée est intact
    expect(suivant).not.toBe(etat)
  })

  it('texte vide est ignoré (aucun bloc fantôme, aucune mutation)', () => {
    const etat = etatInitial()
    expect(scrollbackReducer(etat, delta(''))).toBe(etat)
  })
})

describe('formaterMeta (pied de page du CLI, spec §4.2)', () => {
  it('forme complète : modèle · temps · tokens · cache · coût', () => {
    expect(formaterMeta(metaComplet)).toBe(
      // cout < 0.01 → 5 décimales, comme pied_de_page du CLI
      '↳ GPT-5.1 → Ollama local · 3.2s · ↑ 120 ↓ 45 ⇅ 165 tokens · en cache 80 tokens · Coût estimé : $0.00430',
    )
  })

  it('lot 15 : modèle réel + fournisseur dans le pied', () => {
    expect(
      formaterMeta({
        repondu: true,
        code_execute: false,
        temps: 2,
        modele: 'Auto',
        modele_reel: 'auto/chat:free',
        fournisseur: 'OpenRouter',
      }),
    ).toBe('↳ auto/chat:free · OpenRouter · 2.0s')
    // sans modèle réel : label · fournisseur
    expect(
      formaterMeta({
        repondu: true,
        code_execute: false,
        temps: 2,
        modele: 'DeepSeek Flash',
        fournisseur: 'DeepSeek',
      }),
    ).toBe('↳ DeepSeek Flash · DeepSeek · 2.0s')
  })

  it('champs absents → parties omises (comportement pied_de_page du CLI)', () => {
    expect(formaterMeta({ repondu: true, code_execute: false, temps: 12 })).toBe('↳ 12.0s')
    expect(
      formaterMeta({ repondu: true, code_execute: true, temps: 5, cout: 0.00042 }),
    ).toBe('↳ 5.0s · Coût estimé : $0.00042')
  })
})


describe('modeleRelais (lot 15)', () => {
  it('ligne discrète figée, hors console (pas un bloc sortie)', () => {
    const etat = reduire(etatInitial(), tourDebut, {
      type: 'modeleRelais',
      texte: "GLM 5.3 n'a pas répondu (limite de débit). DeepSeek Flash prend le relais.",
    })
    const bloc = etat.blocs[etat.blocs.length - 1]
    expect(bloc?.id.startsWith('relais-')).toBe(true)
    expect(bloc?.fige).toBe(true)
    expect(bloc?.contenu).toContain('prend le relais')
  })

  it('texte vide ignoré', () => {
    const etat = etatInitial()
    expect(scrollbackReducer(etat, { type: 'modeleRelais', texte: '' })).toBe(etat)
  })
})

describe('chargerTranscript (lot rapidité)', () => {
  const transcript = [
    { role: 'user' as const, content: 'bonjour' },
    { role: 'assistant' as const, content: 'salut !' },
    { role: 'user' as const, content: 'et ensuite ?' },
    { role: 'assistant' as const, content: 'voici la suite' },
    { role: 'assistant' as const, content: '' }, // vide : ignoré, comme avant
  ]

  it('résultat identique à l’ancien replay message par message', () => {
    const ancien = reduire(
      etatInitial(),
      { type: 'sessionChargee' },
      { type: 'messageUtilisateur', texte: 'bonjour' },
      delta('salut !'),
      tourDebut,
      { type: 'messageUtilisateur', texte: 'et ensuite ?' },
      delta('voici la suite'),
      tourDebut,
      { type: 'retourAuBas' },
    )
    const nouveau = reduire(
      etatInitial(),
      { type: 'sessionChargee' },
      { type: 'chargerTranscript', messages: transcript },
      { type: 'retourAuBas' },
    )
    expect(nouveau).toEqual(ancien)
  })

  it('500 messages chargés en un seul dispatch', () => {
    const messages = Array.from({ length: 500 }, (_, i) => ({
      role: (i % 2 === 0 ? 'user' : 'assistant') as 'user' | 'assistant',
      content: `message ${i}`,
    }))
    const etat = scrollbackReducer(etatInitial(), { type: 'chargerTranscript', messages })
    expect(etat.blocs).toHaveLength(500)
    expect(etat.blocs.every((b) => b.fige && b.genre === 'message')).toBe(true)
    expect(etat.blocs[0]).toEqual({ id: 'message-1', genre: 'message', contenu: 'message 0', fige: true, role: 'user' })
    expect(etat.blocs[499]?.id).toBe('message-500')
    expect(etat.nonVus).toBe(500)
  })
})
