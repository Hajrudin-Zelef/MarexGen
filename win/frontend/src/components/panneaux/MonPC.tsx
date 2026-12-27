// Page « Mon PC » : santé du PC en lecture seule, réparations du Gardien
// sur clic et accord seulement. Page pleine comme Actualités (chat monté
// caché inerte derrière, retour par la barre de MarexGen). Une barre
// étroite à gauche mène aux écrans ; aucun onglet. Présentationnel :
// l'état vient de Chat.tsx (seul abonné à « monpc:maj »), celui du Gardien
// de useGardien ; les compteurs viennent tous des mêmes listes, pour que
// chaque écran dise la même chose.
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'
import { app } from '../../wails'
import { panneMontree, panneVisee, surPanneVisee } from '../../gardien-cible'
import {
  GROUPES_SECTIONS,
  LIBELLES_PAGES,
  NOMS_SECTIONS,
  PAGE_WINDOWS_SECTION,
  ROLES_SECTIONS,
  SECTIONS_CONSEIL,
  SECTION_DOMAINE,
  conseilsAffiches,
  dateLisible,
  dureeUsageLisible,
  heureReleve,
  jourHeureLisible,
  jourLisible,
  libelleNiveau,
  niveauMonPC,
  questionGenerale,
  questionSection,
  resumeGardien,
  sectionsMonPC,
  tailleLisible,
  trierPannes,
} from '../../monpc'
import type {
  AppliMaj, BaseSection, Conseil, EtatSante, PanneGardien, PauseMajGardien,
} from '../../monpc'
import { BoutonAnnulerReparation, CartePanneGardien, useGardien } from '../Gardien'
import type { GardienMonPC } from '../Gardien'
import { DetailPlace, DetailSection, Kv, lignesSection, msLisible } from './MonPCDetails'
import ParametresMonPC from './ParametresMonPC'
import { Dessin, Icone, IconeTrois, Rond, RondEtat } from './monpc-dessins'
import {
  eclats, useArc, useCascade, useCompteur, useEffetsMonPC, useGlissement,
} from './monpc-effets'
import './monpc.css'
import './monpc-effets.css'

const NIVEAUX = ['vert', 'orange', 'rouge', 'inconnu'] as const
const REUSSITES = new Set(['Réparé et vérifié', 'Annulé et vérifié'])
const DUREE_AVIS_MS = 6500
const LISTE = new Intl.ListFormat('fr')

// Une clé de section est aussi un écran : son détail.
const RAIL: Array<{ id: string; nom: string; icone: string; bas?: boolean }> = [
  { id: 'bord', nom: 'Tableau de bord', icone: 'bord' },
  { id: 'faire', nom: 'Que faire ?', icone: 'faire' },
  { id: 'verif', nom: 'Vérifier', icone: 'verif' },
  { id: 'sections', nom: 'Sections', icone: 'tout' },
  { id: 'bilan', nom: 'Bilan', icone: 'semaine' },
  { id: 'historique', nom: 'Historique', icone: 'suivi' },
  { id: 'sam', nom: 'SAM', icone: 'sam' },
  { id: 'reparations', nom: 'Réparations', icone: 'reparations', bas: true },
  { id: 'alertes', nom: 'Alertes', icone: 'alertes' },
]

// Tout ce qu'un écran lit ou déclenche, calculé une fois par la page.
interface Vue {
  etat: EtatSante
  sections: BaseSection[]
  pannes: PanneGardien[]
  conseils: Conseil[]
  gardien: GardienMonPC
  niveau: string
  marque: number // change à chaque travail terminé : relance les halos
  enCours: boolean
  verifier: () => void
  voir: (ecran: string) => void
  ouvrirPage: (cle: string) => void
  demander: (question: string) => void
  demandeBloquee: boolean
  ignorer: (id: string) => void
  conseilEnCours: string | null
  visible: boolean
}

// ── petites pièces ────────────────────────────────────────────────

const nombre = (sections: BaseSection[], niveau: string) =>
  sections.filter((s) => s.niveau === niveau).length

function Nombre({ valeur }: { valeur: number }) {
  return <span ref={useCompteur(valeur)}>{valeur}</span>
}

function Point({ niveau }: { niveau: string }) {
  return <span className={`monpc-pt monpc-n-${niveau}`} aria-hidden="true" />
}

function Etat({ niveau }: { niveau: string }) {
  return <span className={`monpc-etat monpc-n-${niveau}`}>{libelleNiveau(niveau)}</span>
}

function Etiquette({ niveau = '', children }: { niveau?: string; children: ReactNode }) {
  return <span className={`monpc-pill${niveau ? ` monpc-n-${niveau}` : ''}`}>{children}</span>
}

// Lumière qui balaie une carte pendant qu'un travail tourne.
function Balai({ actif }: { actif: boolean }) {
  return actif ? <span className="monpc-balai" aria-hidden="true"><i /></span> : null
}

function Bouton({ fort = false, off = false, titre, onClick, children }: {
  fort?: boolean; off?: boolean; titre?: string; onClick: () => void; children: ReactNode
}) {
  return (
    <button type="button" className={`monpc-b${fort ? ' monpc-fort' : ''}`} disabled={off} title={titre} onClick={onClick}>
      {children}
    </button>
  )
}

function Lien({ off = false, titre, onClick, children }: {
  off?: boolean; titre?: string; onClick: () => void; children: ReactNode
}) {
  return (
    <button type="button" className="monpc-lien" disabled={off} title={titre} onClick={onClick}>
      {children}
    </button>
  )
}

const aideSam = (vue: Vue) => (vue.demandeBloquee ? 'Indisponible pour le moment' : undefined)

function BoutonSam({ vue, question, fort, lien = false, children = 'Demander à SAM' }: {
  vue: Vue; question: string; fort?: boolean; lien?: boolean; children?: ReactNode
}) {
  const props = { off: vue.demandeBloquee, titre: aideSam(vue), onClick: () => vue.demander(question) }
  return lien ? <Lien {...props}>{children}</Lien> : <Bouton fort={fort} {...props}>{children}</Bouton>
}

function BoutonVerifier({ vue, fort }: { vue: Vue; fort?: boolean }) {
  return (
    <Bouton fort={fort} off={vue.enCours} onClick={vue.verifier}>
      {vue.enCours ? 'Vérification en cours…' : 'Vérifier maintenant'}
    </Bouton>
  )
}

// État illisible : la recherche reste possible, c'est elle qui le relit.
const chercherOff = (vue: Vue) => {
  const e = vue.gardien.etat
  return vue.gardien.enDiagnostic || Boolean(e?.verrouille || e?.reparationEnCours)
}

function BoutonChercher({ vue, lien = false }: { vue: Vue; lien?: boolean }) {
  const texte = vue.gardien.enDiagnostic ? 'Recherche en cours…' : 'Chercher les pannes'
  const props = { off: chercherOff(vue), onClick: vue.gardien.chercher }
  return lien ? <Lien {...props}>{texte}</Lien> : <Bouton {...props}>{texte}</Bouton>
}

type Choix = { nom: string; off?: boolean; faire: () => void }

function Menu({ nom, choix }: { nom: string; choix: Choix[] }) {
  const ref = useRef<HTMLDetailsElement | null>(null)
  const fermer = () => { if (ref.current) ref.current.open = false }
  return (
    <details
      ref={ref}
      className="monpc-trois"
      onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) fermer() }}
      onKeyDown={(e: KeyboardEvent<HTMLDetailsElement>) => {
        if (e.key !== 'Escape' || !ref.current?.open) return
        e.preventDefault()
        e.stopPropagation()
        fermer()
        ref.current.querySelector('summary')?.focus()
      }}
    >
      <summary aria-label={`${nom} : autres actions`}><IconeTrois /></summary>
      <div className="monpc-choix">
        {choix.map((c) => (
          <button key={c.nom} type="button" disabled={c.off} onClick={() => { fermer(); c.faire() }}>
            {c.nom}
          </button>
        ))}
      </div>
    </details>
  )
}

// Écran « feuille » : titre, bouton fermer vers l'écran d'où l'on vient.
function Feuille({ vue, vers, titre, children }: { vue: Vue; vers: string; titre: ReactNode; children: ReactNode }) {
  return (
    <section className="monpc-plein">
      <button type="button" className="monpc-nu" aria-label="Fermer" title="Fermer" onClick={() => vue.voir(vers)}>
        <Icone nom="fermer" taille={24} gras={2} />
      </button>
      <h2 className="monpc-titre" tabIndex={-1}>{titre}</h2>
      {children}
    </section>
  )
}

function Jauge({ vue, petite = false }: { vue: Vue; petite?: boolean }) {
  const total = vue.sections.length
  const ok = nombre(vue.sections, 'vert')
  const pourcent = total > 0 ? Math.round((ok / total) * 100) : 0
  const arc = 'M47.8 170.2A88 88 0 1 1 172.2 170.2'
  const valeur = useArc(pourcent)
  return (
    <div className={`monpc-arc monpc-n-${vue.niveau}${petite ? ' monpc-petite' : ''}${vue.enCours ? ' monpc-cherche' : ''}`}>
      <svg viewBox="0 0 220 186" fill="none" aria-hidden="true">
        <path className="monpc-arc-piste" d={arc} strokeWidth="22" strokeLinecap="round" />
        <path
          ref={valeur} className={`monpc-arc-val${ok === 0 ? ' monpc-vide' : ''}`} d={arc} strokeWidth="22"
          strokeLinecap="round" pathLength={100} strokeDasharray={`${pourcent} 200`}
        />
        {!petite && <circle className="monpc-arc-points" cx="110" cy="108" r="68" strokeWidth="1.5" strokeDasharray="1 5" />}
      </svg>
      <div>
        <strong><Nombre valeur={ok} /><small> sur {total}</small></strong>
        <span>sections OK</span>
      </div>
    </div>
  )
}

const texteReleve = (vue: Vue) => {
  if (vue.enCours) return 'Vérification en cours…'
  const releve = heureReleve(vue.etat.releveLe)
  return releve ? `Relevé à ${releve}` : 'Pas encore de relevé'
}

const texteDiagnostic = (vue: Vue) => {
  if (vue.gardien.enDiagnostic) return 'Recherche des pannes en cours…'
  const heure = heureReleve(vue.gardien.etat?.diagnosticLe)
  return heure ? `Dernier diagnostic à ${heure}` : 'Pas encore de diagnostic'
}

// La phrase de Go ne parle que des sections : le Gardien est dit à part, et
// un « tout va bien » se tait quand le Gardien a trouvé une panne.
const phraseGenerale = (vue: Vue) => [
  vue.etat.niveau === 'vert' && vue.niveau !== 'vert' ? '' : vue.etat.phrase,
  vue.pannes.length > 0 ? `Gardien du PC : ${resumeGardien(vue.gardien.etat)}.` : '',
].filter(Boolean).join(' ')

// Réparation en cours ou résultat, montré en haut des écrans concernés.
function SuiviReparation({ vue }: { vue: Vue }) {
  const { etat, resultat, annulation, annuler } = vue.gardien
  const enCours = etat?.reparationEnCours
  if (enCours) {
    return (
      <div key="en-cours" className="monpc-carte monpc-bandeau monpc-en-cours" role="status">
        <Balai actif />
        <Rond nom="reparations" />
        <p>Réparation en cours : {enCours.titre}… Tu peux fermer cet écran, l'état sera juste au retour.</p>
      </div>
    )
  }
  if (!resultat) return null
  const reussi = REUSSITES.has(resultat.resultat)
  const passee = etat?.dernieresReparations.find((r) => r.panneId === resultat.panneId)
  return (
    <div
      key={`${resultat.panneId}-${resultat.resultat}`}
      className={`monpc-carte monpc-bandeau ${reussi ? 'monpc-reussi' : 'monpc-rate'}`}
      role="status"
    >
      <RondEtat niveau={reussi ? 'vert' : 'orange'} />
      <p><strong>{resultat.resultat}</strong>{resultat.message ? ` — ${resultat.message}` : ''}</p>
      {passee?.annulable && (
        <BoutonAnnulerReparation
          titre={passee.titre}
          enCours={annulation === passee.panneId}
          bloque={annulation !== null}
          surAnnuler={() => annuler(passee.panneId)}
        />
      )}
    </div>
  )
}

const suiviActif = (vue: Vue) => Boolean(vue.gardien.etat?.reparationEnCours || vue.gardien.resultat)

// ── Tableau de bord ───────────────────────────────────────────────

function CarteSection({ vue, section }: { vue: Vue; section: BaseSection }) {
  const page = PAGE_WINDOWS_SECTION[section.cle]
  return (
    <>
      <Rond nom={section.cle} niveau={section.niveau} />
      <div><h3>{section.nom}</h3><p>{section.phrase}</p></div>
      <Etiquette niveau={section.niveau}>{libelleNiveau(section.niveau)}</Etiquette>
      <Menu
        nom={section.nom}
        choix={[
          { nom: 'Voir le détail', faire: () => vue.voir(section.cle) },
          ...(page ? [{ nom: page.libelle, faire: () => vue.ouvrirPage(page.cle) }] : []),
          { nom: 'Demander à SAM', off: vue.demandeBloquee, faire: () => vue.demander(questionSection(section)) },
        ]}
      />
    </>
  )
}

function CarteReseau({ vue, section }: { vue: Vue; section: BaseSection }) {
  const reseau = vue.etat.reseau
  const carte = reseau?.carte
  return (
    <section className="monpc-carte monpc-haute monpc-lueur">
      <Balai actif={vue.enCours} />
      <div className="monpc-rang"><CarteSection vue={vue} section={section} /></div>
      <div className="monpc-deux">
        {section.erreur ? <p>{section.erreur}</p> : !dateLisible(section.releveLe) ? <p>Pas encore relevé.</p> : (
          <>
            {carte ? (
              <div>
                <p>Carte utilisée : <strong>{carte.type === 'wifi' ? 'Wi-Fi' : 'Câble'}</strong></p>
                <p className="monpc-petit">
                  {[carte.debitMbps !== undefined && `${carte.debitMbps} Mbps`, carte.bande].filter(Boolean).join(' · ')}
                </p>
              </div>
            ) : (
              <p>
                {reseau?.localisationRefusee
                  ? 'Carte non lisible : la localisation est désactivée dans Windows.'
                  : 'Aucune carte active détectée.'}
              </p>
            )}
            {carte?.signalPourcent !== undefined && (
              <div>
                <p>Signal</p>
                <p className="monpc-avec">
                  <span className="monpc-barre-signal">
                    <i style={{ width: `${Math.min(100, Math.max(0, carte.signalPourcent))}%` }} />
                  </span>
                  <strong>{carte.signalPourcent} %</strong>
                </p>
              </div>
            )}
          </>
        )}
      </div>
    </section>
  )
}

function EcranBord({ vue }: { vue: Vue }) {
  const { sections, voir, niveau } = vue
  const grave = vue.pannes.find((p) => p.gravite !== 'info')
  const conseil = vue.conseils[0]
  const premier = grave
    ? { niveau: grave.gravite, titre: grave.titre, suite: grave.solution }
    : conseil ? { niveau: 'info', titre: conseil.phrase, suite: conseil.raison } : null
  const securite = sections.find((s) => s.cle === 'securite')
  const reseau = sections.find((s) => s.cle === 'reseau')
  return (
    <>
      {suiviActif(vue) ? <SuiviReparation vue={vue} /> : premier && (
        <div className="monpc-carte monpc-bandeau monpc-lueur">
          <RondEtat niveau={premier.niveau} />
          <p><strong>{premier.titre}</strong><br />{premier.suite}</p>
          <Bouton fort onClick={() => voir('faire')}>Que faire ?</Bouton>
        </div>
      )}
      <div className="monpc-bord">
        <div className="monpc-pile monpc-large">
          <section className="monpc-carte monpc-rang monpc-lueur">
            <Balai actif={vue.enCours} />
            <Rond nom="verif" />
            <div><h3>Sections</h3><p>{texteReleve(vue)}</p></div>
            <BoutonVerifier vue={vue} />
            <Menu
              nom="Sections"
              choix={[
                { nom: 'Voir les sections', faire: () => voir('sections') },
                { nom: 'Historique (30 jours)', faire: () => voir('historique') },
                { nom: 'Bilan de la semaine', faire: () => voir('bilan') },
              ]}
            />
          </section>
          <section className="monpc-carte monpc-rang monpc-lueur">
            <Balai actif={vue.gardien.enDiagnostic} />
            <Rond nom="reparations" />
            <div>
              <h3>Gardien du PC</h3>
              {!vue.gardien.enDiagnostic && <p>{resumeGardien(vue.gardien.etat)}</p>}
              <p className="monpc-petit">{texteDiagnostic(vue)}</p>
            </div>
            <BoutonChercher vue={vue} />
            <Menu
              nom="Gardien du PC"
              choix={[
                { nom: 'Voir les pannes', faire: () => voir('faire') },
                { nom: 'Dernières réparations', faire: () => voir('reparations') },
              ]}
            />
          </section>
          {securite && (
            <section className="monpc-carte monpc-rang monpc-lueur">
              <Balai actif={vue.enCours} />
              <CarteSection vue={vue} section={securite} />
            </section>
          )}
          {reseau && <CarteReseau vue={vue} section={reseau} />}
        </div>
        <section className="monpc-carte monpc-score monpc-lueur" aria-label="État général">
          <div className={`monpc-haut monpc-verdict monpc-n-${niveau}`} role="status">
            <span key={vue.marque} className="monpc-halo" aria-hidden="true" />
            <h2 className={`monpc-titre monpc-etat monpc-n-${niveau}`} tabIndex={-1}>{libelleNiveau(niveau)}</h2>
            <Jauge vue={vue} />
            <p className="monpc-phrase-generale">{phraseGenerale(vue)}</p>
            <Lien onClick={() => voir('faire')}>Que faire ?</Lien>
          </div>
          <div className="monpc-bas">
            <ul>
              {sections.slice(0, 5).map((s) => (
                <li key={s.cle}>
                  <button type="button" onClick={() => voir(s.cle)}>
                    <Icone nom={s.cle} taille={19} /><span>{s.nom}</span><Etat niveau={s.niveau} />
                  </button>
                </li>
              ))}
            </ul>
            <Lien onClick={() => voir('sections')}>Voir les {sections.length} sections</Lien>
          </div>
        </section>
      </div>
    </>
  )
}

// ── Que faire ? ───────────────────────────────────────────────────

function Volet({ niveau, titre, phrase, ouvert = false, children }: {
  niveau: string; titre: string; phrase: ReactNode; ouvert?: boolean; children: ReactNode
}) {
  return (
    <details open={ouvert} className={ouvert ? 'monpc-premier' : undefined}>
      <summary>
        <RondEtat niveau={niveau} />
        <div><h3>{titre}</h3><p>{phrase}</p></div>
        <span className="monpc-chev"><Icone nom="bas" taille={24} gras={2} /></span>
      </summary>
      <div className="monpc-etapes">{children}</div>
    </details>
  )
}

function VoletSections({ vue, niveau, titre, sections }: {
  vue: Vue; niveau: string; titre: string; sections: BaseSection[]
}) {
  if (sections.length === 0) return null
  return (
    <Volet niveau={niveau} titre={`${titre} (${sections.length})`} phrase={`${LISTE.format(sections.map((s) => s.nom))}.`}>
      <ul className="monpc-lignes">
        {sections.map((s) => (
          <li key={s.cle}>
            <Icone nom={s.cle} />
            <span><strong>{s.nom}</strong><span className="monpc-petit">{s.phrase}</span></span>
            <Lien onClick={() => vue.voir(s.cle)}>Voir le détail</Lien>
          </li>
        ))}
      </ul>
    </Volet>
  )
}

function VoletGardien({ vue }: { vue: Vue }) {
  const { pannes, gardien } = vue
  const etat = gardien.etat
  const inconnus = etat?.inconnus ?? []
  const niveau = pannes[0]?.gravite ??
    (etat?.diagnosticLe && inconnus.length === 0 ? 'vert' : 'inconnu')
  const titre = pannes.length > 0
    ? resumeGardien(etat)
    : etat?.diagnosticLe ? 'aucune panne trouvée' : 'pas encore de diagnostic'
  return (
    <Volet
      ouvert
      niveau={niveau}
      titre={`Gardien du PC : ${titre}`}
      phrase="Rien n'est changé sur ton PC sans ton clic sur « Appliquer », puis ton accord."
    >
      {etat?.verrouille ? (
        <p className="monpc-etape">
          Coffre verrouillé : déverrouille l'application pour voir les pannes et réparer.
        </p>
      ) : pannes.length === 0 ? (
        <p className="monpc-etape">{gardien.enDiagnostic ? texteDiagnostic(vue) : resumeGardien(etat)}</p>
      ) : (
        <div className="monpc-pannes">
          {pannes.map((panne) => (
            <CartePanneGardien
              key={panne.id}
              panne={panne}
              bloque={Boolean(etat?.reparationEnCours) || gardien.annulation !== null}
              afficherResultatLocal={false}
              surAppliquer={gardien.appliquer}
              surOuvrirPage={vue.ouvrirPage}
            />
          ))}
        </div>
      )}
      {inconnus.length > 0 && (
        <ul>
          {inconnus.map((inconnu, i) => (
            <li key={`${inconnu}-${i}`} className="monpc-petit">
              {/pas pu vérifier/i.test(inconnu) ? inconnu : `Pas pu vérifier : ${inconnu}`}
            </li>
          ))}
        </ul>
      )}
      <div className="monpc-actions">
        <BoutonChercher vue={vue} />
        <span className="monpc-petit">{texteDiagnostic(vue)}</span>
      </div>
    </Volet>
  )
}

function EtapeConseil({ vue, conseil: c }: { vue: Vue; conseil: Conseil }) {
  return (
    <li className="monpc-etape">
      <h4>{c.phrase}</h4>
      <p>{c.raison}</p>
      <div className="monpc-actions">
        {c.action === 'page' && c.clePage && (
          <Bouton onClick={() => vue.ouvrirPage(c.clePage as string)}>{LIBELLES_PAGES[c.clePage] ?? 'Ouvrir'}</Bouton>
        )}
        {c.action === 'sam' && c.question && <BoutonSam vue={vue} question={c.question} />}
        <Bouton
          off={vue.conseilEnCours === c.id}
          titre="Masquer ce conseil pendant 30 jours"
          onClick={() => vue.ignorer(c.id)}
        >
          Ignorer
        </Bouton>
      </div>
    </li>
  )
}

function EcranFaire({ vue }: { vue: Vue }) {
  const { sections, conseils } = vue
  const de = (...niveaux: string[]) => sections.filter((s) => niveaux.includes(s.niveau))
  return (
    <Feuille vue={vue} vers="bord" titre="Que faire ?">
      <SuiviReparation vue={vue} />
      <div className="monpc-conseil">
        <aside className="monpc-teinte" aria-label="Résumé des sections">
          <Jauge vue={vue} petite />
          <ul className="monpc-legende">
            {NIVEAUX.map((n) => (
              <li key={n} className={n === vue.niveau ? `monpc-ici monpc-etat monpc-n-${n}` : undefined}>
                <Point niveau={n} /><span>{libelleNiveau(n)}</span>
                <strong><Nombre valeur={nombre(sections, n)} /></strong>
              </li>
            ))}
          </ul>
          <BoutonSam vue={vue} question={questionGenerale(vue.etat)}>Demander à SAM par quoi commencer</BoutonSam>
        </aside>
        <div className="monpc-accordeon">
          <VoletGardien vue={vue} />
          {conseils.length > 0 && (
            <Volet niveau="info" titre={`Conseils (${conseils.length})`} phrase={conseils[0]?.phrase}>
              <ul className="monpc-colonnes">{conseils.map((c) => <EtapeConseil key={c.id} vue={vue} conseil={c} />)}</ul>
            </Volet>
          )}
          <VoletSections vue={vue} titre="Sections à regarder" sections={de('rouge', 'orange')}
            niveau={de('rouge').length > 0 ? 'rouge' : 'orange'} />
          <VoletSections vue={vue} titre="Sections OK" sections={de('vert')} niveau="vert" />
          <VoletSections vue={vue} titre="Sections non lues" sections={de('inconnu')} niveau="inconnu" />
        </div>
      </div>
    </Feuille>
  )
}

// ── Vérifier ──────────────────────────────────────────────────────

function EcranVerif({ vue }: { vue: Vue }) {
  const actif = vue.enCours || vue.gardien.enDiagnostic
  const diagnostic = heureReleve(vue.gardien.etat?.diagnosticLe)
  return (
    <Feuille vue={vue} vers="bord" titre="Vérifier">
      <div className="monpc-moities">
        <div className="monpc-visuel">
          <div className={`monpc-disque${actif ? ' monpc-radar' : ''}`}>
            {actif && (
              <>
                <span className="monpc-ondes-radar" aria-hidden="true"><i /><i /><i /></span>
                <span className="monpc-aiguille" aria-hidden="true" />
                <span className="monpc-sondes" aria-hidden="true"><i /><i /><i /><i /><i /></span>
              </>
            )}
            <Dessin nom="verif" fondu={false} />
          </div>
          <BoutonVerifier vue={vue} fort />
          <div className="monpc-liens"><BoutonChercher vue={vue} lien /></div>
          <p className="monpc-petit">
            Les sections sont en lecture seule : MarexGen regarde et explique. Seul le Gardien
            peut réparer, et seulement avec ton accord.
          </p>
        </div>
        <section className="monpc-teinte monpc-resume">
          <h3>Dernier relevé</h3>
          <p className="monpc-petit" role="status">{texteReleve(vue)}</p>
          <dl>
            {NIVEAUX.map((n) => (
              <Kv key={n} nom={`Sections : ${libelleNiveau(n)}`}><Nombre valeur={nombre(vue.sections, n)} /></Kv>
            ))}
          </dl>
          <dl>
            <Kv nom="Gardien du PC">{diagnostic ?? '—'}</Kv>
            <Kv nom="Pannes trouvées">{diagnostic || vue.pannes.length > 0 ? <Nombre valeur={vue.pannes.length} /> : '—'}</Kv>
            <Kv nom="Conseils"><Nombre valeur={vue.conseils.length} /></Kv>
          </dl>
          <Bouton onClick={() => vue.voir('sections')}>Voir les sections</Bouton>
        </section>
      </div>
    </Feuille>
  )
}

// ── Sections ──────────────────────────────────────────────────────

function EcranSections({ vue }: { vue: Vue }) {
  const rangees = GROUPES_SECTIONS.map((g) => ({
    nom: g.nom,
    sections: g.cles.flatMap((cle) => vue.sections.filter((s) => s.cle === cle)),
  }))
  // Section inconnue de l'écran (moteur plus récent) : montrée quand même.
  const connues = new Set(GROUPES_SECTIONS.flatMap((g) => g.cles))
  rangees.push({ nom: 'Autres', sections: vue.sections.filter((s) => !connues.has(s.cle)) })
  return (
    <>
      <div className="monpc-titre-ligne">
        <h2 className="monpc-titre" tabIndex={-1}>Sections</h2>
        <span className="monpc-petit">{texteReleve(vue)}</span>
      </div>
      <div className="monpc-familles">
        {rangees.filter((g) => g.sections.length > 0).map((g) => (
          <section key={g.nom} className="monpc-famille" aria-label={g.nom}>
            <h3 className="monpc-sous-titre">{g.nom}</h3>
            <div className="monpc-outils">
              {g.sections.map((s) => (
                <button
                  key={s.cle}
                  type="button"
                  className={`monpc-outil monpc-lueur monpc-penche monpc-n-${s.niveau}`}
                  aria-label={`${s.nom} — ${libelleNiveau(s.niveau)} : ${s.phrase}`}
                  onClick={() => vue.voir(s.cle)}
                >
                  <Balai actif={vue.enCours} />
                  <Dessin nom={s.cle} niveau={s.niveau} pourcent={vue.etat.batterie.santePourcent} />
                  <span className="monpc-tete">
                    <strong>{s.nom}</strong>
                    <span className="monpc-avec"><Point niveau={s.niveau} /><Etat niveau={s.niveau} /></span>
                  </span>
                  <span className="monpc-phrase">{s.phrase}</span>
                </button>
              ))}
            </div>
          </section>
        ))}
      </div>
    </>
  )
}

// ── Détail d'une section ──────────────────────────────────────────

const lue = (s: BaseSection) => !s.erreur && (s.niveau !== 'inconnu' || dateLisible(s.releveLe) !== null)

function Suite({ titre, children }: { titre: string; children: ReactNode }) {
  return <section className="monpc-suite" aria-label={titre}><h3>{titre}</h3>{children}</section>
}

function PauseMaj({ vue, pause }: { vue: Vue; pause: PauseMajGardien }) {
  const fin = jourLisible(pause.fin)
  return (
    <Suite titre="Pause des mises à jour">
      <p>
        {pause.gereEntreprise
          ? pause.phrase ?? 'Les mises à jour de ce PC sont gérées par ton entreprise : la pause se règle avec elle.'
          : !pause.connue
            ? pause.phrase ?? 'Pas pu vérifier si les mises à jour sont en pause.'
            : pause.phrase ?? (pause.active
              ? `Mises à jour en pause${fin ? ` jusqu'au ${fin}` : ''}. Pendant la pause, les corrections de sécurité attendent aussi.`
              : 'Aucune pause des mises à jour en cours.')}
      </p>
      <div className="monpc-actions">
        <Bouton onClick={() => vue.ouvrirPage('windows-update')}>Choisir une date</Bouton>
      </div>
    </Suite>
  )
}

function HistoriqueSection({ vue, cle }: { vue: Vue; cle: string }) {
  const changements = (vue.etat.historique ?? []).filter((c) => c.section === cle).toReversed()
  if (changements.length === 0) return null
  return (
    <Suite titre="Historique (30 jours)">
      <dl>
        {changements.map((c, i) => (
          <Kv key={`${c.date}-${i}`} nom={`${libelleNiveau(c.de)} → ${libelleNiveau(c.a)}`}>{jourLisible(c.date)}</Kv>
        ))}
      </dl>
    </Suite>
  )
}

// Panne ou conseil sur le même sujet : le chemin vers « Que faire ? ».
function Offre({ vue, cle }: { vue: Vue; cle: string }) {
  const panne = vue.pannes.find((p) => SECTION_DOMAINE[p.domaine] === cle)
  const conseil = vue.conseils.find((c) => SECTIONS_CONSEIL[c.id]?.includes(cle))
  if (!panne && !conseil) return null
  return (
    <div className={`monpc-offre${panne && panne.gravite !== 'info' ? ' monpc-n-orange' : ''}`}>
      <RondEtat niveau={panne?.gravite ?? 'info'} />
      <p>{panne?.titre ?? conseil?.phrase}</p>
      <Bouton fort onClick={() => vue.voir('faire')}>Que faire ?</Bouton>
    </div>
  )
}

function ErreurSection({ section }: { section: BaseSection }) {
  const releve = jourHeureLisible(section.releveLe)
  return (
    <>
      <p role="alert">Cette section n'a pas pu être lue : {section.erreur}</p>
      {releve && <p className="monpc-petit">Dernier relevé réussi : {releve}.</p>}
    </>
  )
}

interface PropsSection { vue: Vue; section: BaseSection }

function EcranSection({ vue, section }: PropsSection) {
  const page = PAGE_WINDOWS_SECTION[section.cle]
  const estLue = lue(section)
  const lignes = estLue ? lignesSection(section.cle, vue.etat) : []
  const pause = vue.gardien.etat?.pauseMaj
  // Place : le dernier résultat réussi reste affiché, avec sa date.
  const placeGardee = section.cle === 'place' && Boolean(section.erreur) && (vue.etat.place.elements?.length ?? 0) > 0
  return (
    <Feuille vue={vue} vers="sections" titre={section.nom}>
      <SuiviReparation vue={vue} />
      <div className="monpc-moities">
        <section className="monpc-teinte">
          <p className="monpc-avec"><Icone nom={section.cle} taille={21} /><span>{ROLES_SECTIONS[section.cle]}</span></p>
          <p className="monpc-champ">{section.phrase}</p>
          {section.avertissement && <p role="note">{section.avertissement}</p>}
          {section.erreur && <ErreurSection section={section} />}
          {lignes.length > 0 && (
            <ul className="monpc-lignes">
              {lignes.map((l, i) => (
                <li key={`${l.nom}-${i}`}>
                  <Icone nom={l.icone} taille={21} /><span>{l.nom}</span><Etiquette niveau={l.niveau}>{l.texte}</Etiquette>
                </li>
              ))}
            </ul>
          )}
        </section>
        <div className="monpc-visuel">
          <div className={`monpc-disque monpc-verdict monpc-n-${section.niveau}`}>
            <span key={vue.marque} className="monpc-halo" aria-hidden="true" />
            <Dessin nom={section.cle} fondu={false} pourcent={vue.etat.batterie.santePourcent} />
          </div>
          <p className={`monpc-grand-etat monpc-etat monpc-n-${section.niveau}`}>{libelleNiveau(section.niveau)}</p>
          <hr />
          <div className="monpc-liens">
            {page && <Lien onClick={() => vue.ouvrirPage(page.cle)}>{page.libelle}</Lien>}
            <BoutonSam vue={vue} lien question={questionSection(section)} />
          </div>
        </div>
      </div>
      <Offre vue={vue} cle={section.cle} />
      <div className="monpc-suites">
        {(estLue || placeGardee) && (
          <Suite titre="Détail">
            {placeGardee ? <DetailPlace etat={vue.etat} /> : <DetailSection section={section} etat={vue.etat} />}
          </Suite>
        )}
        {section.cle === 'maj' && pause && <PauseMaj vue={vue} pause={pause} />}
        <HistoriqueSection vue={vue} cle={section.cle} />
      </div>
    </Feuille>
  )
}

function Noeud({ icone, nom, texte }: { icone: string; nom: string; texte: string }) {
  return (
    <div>
      <span className="monpc-disque"><Icone nom={icone} taille={34} gras={1.6} /></span>
      <strong>{nom}</strong><br />{texte}
    </div>
  )
}

function EcranReseau({ vue, section }: PropsSection) {
  const r = vue.etat.reseau
  if (!r) return <EcranSection vue={vue} section={section} />
  const internet = !r.sansInternet && r.httpsOk
  const page = PAGE_WINDOWS_SECTION.reseau
  const mesuree = r.boxMs !== undefined && r.boxMs !== null
  return (
    <Feuille
      vue={vue}
      vers="sections"
      titre={<>{section.nom} <Etiquette niveau={section.niveau}>{libelleNiveau(section.niveau)}</Etiquette></>}
    >
      <SuiviReparation vue={vue} />
      <p className="monpc-role">{ROLES_SECTIONS.reseau}</p>
      <div className="monpc-moities">
        <div>
          <h3>Temps de réponse</h3>
          <div className="monpc-chemin">
            <Noeud icone="tout" nom="PC" texte={r.carte ? (r.carte.type === 'wifi' ? 'Wi-Fi' : 'Câble') : '—'} />
            <i className={mesuree ? undefined : 'monpc-gris'} />
            <Noeud icone="reseau" nom="Box" texte={msLisible(r.boxMs)} />
            <i className={internet ? undefined : 'monpc-coupe'} />
            <Noeud
              icone="monde" nom="Internet"
              texte={r.internetMs !== undefined && r.internetMs !== null
                ? msLisible(r.internetMs) : internet ? 'OK' : 'ne répond pas'}
            />
          </div>
          {page && <Lien onClick={() => vue.ouvrirPage(page.cle)}>{page.libelle}</Lien>}
        </div>
        <div>
          <div className="monpc-raison">
            <RondEtat niveau={section.niveau} />
            <div>
              <h3>{libelleNiveau(section.niveau)}</h3>
              <p>{section.phrase}</p>
              {section.avertissement && <p role="note">{section.avertissement}</p>}
            </div>
          </div>
          <div className="monpc-raison">
            <Rond nom="sam" />
            <div><BoutonSam vue={vue} lien question={questionSection(section)} /></div>
          </div>
        </div>
      </div>
      <Offre vue={vue} cle="reseau" />
      <div className="monpc-suites">
        <Suite titre="Détail"><DetailSection section={section} etat={vue.etat} /></Suite>
        <HistoriqueSection vue={vue} cle="reseau" />
      </div>
    </Feuille>
  )
}

function EcranPlace({ vue, section }: PropsSection) {
  const place = vue.etat.place
  const page = PAGE_WINDOWS_SECTION.place
  const taillesDe = (sansRisque: boolean) => (
    <dl>
      {(place.elements ?? []).filter((e) => e.nettoyableSansRisque === sansRisque && !e.absent).map((e) => (
        <Kv key={e.cle} nom={e.nom}>{tailleLisible(e.tailleOctets)}</Kv>
      ))}
    </dl>
  )
  return (
    <>
      <Lien onClick={() => vue.voir('sections')}>‹ Sections</Lien>
      <SuiviReparation vue={vue} />
      <div className="monpc-accroche">
        <div>
          <h2 className="monpc-titre" tabIndex={-1}>
            {section.nom} : {tailleLisible(place.totalNettoyableOctets)} nettoyables sans risque
          </h2>
          <p>{ROLES_SECTIONS.place}</p>
          <div className="monpc-saisie">
            <p className="monpc-champ">{section.phrase}</p>
            {page && <Bouton fort onClick={() => vue.ouvrirPage(page.cle)}>{page.libelle}</Bouton>}
          </div>
          {section.avertissement && <p role="note">{section.avertissement}</p>}
          <p className="monpc-avec">
            <Etiquette niveau={section.niveau}>{libelleNiveau(section.niveau)}</Etiquette>
            <BoutonSam vue={vue} lien question={questionSection(section)} />
          </p>
        </div>
        <Dessin nom="place" />
      </div>
      <div className="monpc-duo">
        <section className="monpc-carte">
          <div className="monpc-raison">
            <Rond nom="ok" />
            <div><h3>Nettoyable sans risque par l'outil de Windows : {tailleLisible(place.totalNettoyableOctets)}</h3></div>
          </div>
          {taillesDe(true)}
        </section>
        <section className="monpc-carte">
          <div className="monpc-raison">
            <Rond nom="question" niveau="inconnu" />
            <div><h3>À trier à la main : {tailleLisible(place.totalATrierOctets)}</h3></div>
          </div>
          {taillesDe(false)}
        </section>
      </div>
      <Offre vue={vue} cle="place" />
      <div className="monpc-bas-page">
        <div className="monpc-suites">
          <Suite titre="Détail"><DetailPlace etat={vue.etat} /></Suite>
          <HistoriqueSection vue={vue} cle="place" />
        </div>
      </div>
    </>
  )
}

function ListeApplis({ icone, applis }: { icone: string; applis: AppliMaj[] }) {
  return (
    <ul className="monpc-coches">
      {applis.map((a) => (
        <li key={a.id || a.nom}>
          <Icone nom={icone} />
          <span>{a.nom}<span className="monpc-petit">{a.version} → {a.disponible}</span></span>
        </li>
      ))}
    </ul>
  )
}

function EcranApplis({ vue, section }: PropsSection) {
  const applis = vue.etat.applis
  const prioritaires = applis.prioritaires ?? []
  const autres = applis.autres ?? []
  const page = PAGE_WINDOWS_SECTION.applis
  const historique = (vue.etat.historique ?? []).some((c) => c.section === 'applis')
  return (
    <>
      <Lien onClick={() => vue.voir('sections')}>‹ Sections</Lien>
      <h2 className="monpc-titre" tabIndex={-1}>{section.nom}</h2>
      <div className="monpc-abo">
        <div className="monpc-pile">
          <section className="monpc-carte monpc-rang">
            <Rond nom="applis" niveau={section.niveau} />
            <div>
              <p>{section.phrase}</p>
              {section.avertissement && <p role="note">{section.avertissement}</p>}
            </div>
            <Etiquette niveau={section.niveau}>{libelleNiveau(section.niveau)}</Etiquette>
          </section>
          <section className="monpc-carte monpc-grande" aria-label="Détail">
            <p>{ROLES_SECTIONS.applis}</p>
            {applis.etat === 'winget-absent' ? (
              <p>
                winget n'est pas installé sur ce PC : la liste des applications à mettre
                à jour ne peut pas être lue. Rien n'est installé à ta place.
              </p>
            ) : applis.etat === 'accord-demande' ? (
              <p>
                winget demande d'accepter ses conditions d'utilisation. MarexGen ne les
                accepte jamais à ta place : ouvre un terminal, lance « winget upgrade »
                une fois et réponds à sa question, puis reviens vérifier ici.
              </p>
            ) : (
              <>
                {prioritaires.length > 0 && (
                  <>
                    <hr />
                    <h3>À faire en premier ({prioritaires.length})</h3>
                    <ListeApplis icone="attention" applis={prioritaires} />
                  </>
                )}
                {autres.length > 0 && (
                  <>
                    <hr />
                    <h3>Autres applications ({autres.length})</h3>
                    <ListeApplis icone="applis" applis={autres} />
                  </>
                )}
                {prioritaires.length + autres.length === 0 && <p>Aucune application à mettre à jour.</p>}
              </>
            )}
            <div className="monpc-actions"><BoutonSam vue={vue} question={questionSection(section)} /></div>
          </section>
        </div>
        <section className="monpc-carte monpc-dalle">
          <Dessin nom="applis" />
          <h3>À faire en premier</h3>
          <p>
            Applications exposées (navigateurs, archives, lecteurs…) : ce sont elles
            qu'on met à jour d'abord.
          </p>
          {page && <Bouton fort onClick={() => vue.ouvrirPage(page.cle)}>{page.libelle}</Bouton>}
        </section>
      </div>
      <Offre vue={vue} cle="applis" />
      {historique && (
        <div className="monpc-bas-page"><HistoriqueSection vue={vue} cle="applis" /></div>
      )}
    </>
  )
}

function EcranDeSection({ vue, section }: PropsSection) {
  if (lue(section)) {
    if (section.cle === 'reseau') return <EcranReseau vue={vue} section={section} />
    if (section.cle === 'place') return <EcranPlace vue={vue} section={section} />
    if (section.cle === 'applis') return <EcranApplis vue={vue} section={section} />
  }
  return <EcranSection vue={vue} section={section} />
}

// ── Bilan, historique, réparations, SAM, alertes ──────────────────

function EcranBilan({ vue }: { vue: Vue }) {
  const bilan = vue.etat.bilan
  const changements: Array<[string, string[], string]> = [
    ["Ce qui s'est amélioré", bilan?.ameliorations ?? [], 'vert'],
    ["Ce qui s'est dégradé", bilan?.degradations ?? [], 'orange'],
  ]
  return (
    <Feuille vue={vue} vers="bord" titre="Bilan de la semaine">
      {!bilan ? <p className="monpc-role">Pas encore de relevé.</p> : (
        <div className="monpc-semaine">
          <div className="monpc-visuel">
            <Dessin nom="semaine" />
            <p>Arrêts brutaux : <strong>{bilan.arretsBrutaux}</strong></p>
            <p>Plantages : <strong>{bilan.plantages}</strong></p>
          </div>
          <div>
            {bilan.avertissement && <p className="monpc-avertissement" role="note">{bilan.avertissement}</p>}
            <section className="monpc-teinte">
              <h3>PC allumé par jour</h3>
              <ul className="monpc-petites">
                {(bilan.jours ?? []).map((j) => (
                  <li key={j.date}>
                    <Point niveau={j.releve === false ? 'inconnu' : 'vert'} />
                    <strong>{jourLisible(`${j.date}T12:00:00`) ?? j.date}</strong>
                    <span>{j.releve === false ? 'pas de relevé' : dureeUsageLisible(j.minutes)}</span>
                  </li>
                ))}
              </ul>
            </section>
            <section className="monpc-teinte">
              <h3>Applications le plus souvent au premier plan</h3>
              {(bilan.applications ?? []).length === 0 ? <p>Aucune application relevée.</p> : (
                <ul className="monpc-petites">
                  {bilan.applications.map((a) => (
                    <li key={a.nom}>
                      <Point niveau="info" /><strong>{a.nom}</strong><span>{dureeUsageLisible(a.minutes)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            {changements.filter(([, phrases]) => phrases.length > 0).map(([titre, phrases, niveau]) => (
              <section key={titre} className="monpc-carte monpc-mot">
                <RondEtat niveau={niveau} />
                <div><h3>{titre}</h3>{phrases.map((p, i) => <p key={i}>{p}</p>)}</div>
              </section>
            ))}
          </div>
        </div>
      )}
    </Feuille>
  )
}

function Tableau({ tetes, lignes }: { tetes: ReactNode[]; lignes: Array<{ cle: string; cases: ReactNode[] }> }) {
  return (
    <table>
      <thead><tr>{tetes.map((t, i) => <th key={i} scope="col">{t}</th>)}</tr></thead>
      <tbody>
        {lignes.map((l) => <tr key={l.cle}>{l.cases.map((c, i) => <td key={i}>{c}</td>)}</tr>)}
      </tbody>
    </table>
  )
}

function EcranHistorique({ vue }: { vue: Vue }) {
  // Go ajoute à la fin : le plus récent en haut ici.
  const historique = (vue.etat.historique ?? []).toReversed()
  return (
    <Feuille vue={vue} vers="bord" titre="Historique (30 jours)">
      {historique.length === 0 ? (
        <p className="monpc-role">Aucun changement d'état ces 30 derniers jours.</p>
      ) : (
        <Tableau
          tetes={['Section', 'État', 'Date']}
          lignes={historique.map((c, i) => ({
            cle: `${c.date}-${c.section}-${i}`,
            cases: [
              <><strong>{NOMS_SECTIONS[c.section] ?? c.section}</strong><br /><span className="monpc-petit">{c.phrase}</span></>,
              <>{libelleNiveau(c.de)} → <Etat niveau={c.a} /></>,
              jourLisible(c.date) ?? '',
            ],
          }))}
        />
      )}
    </Feuille>
  )
}

function EcranReparations({ vue }: { vue: Vue }) {
  const { etat, annulation, annuler } = vue.gardien
  const reparations = etat?.dernieresReparations ?? []
  return (
    <Feuille vue={vue} vers="bord" titre="Dernières réparations">
      <SuiviReparation vue={vue} />
      {reparations.length === 0 ? <p className="monpc-role">Aucune réparation.</p> : (
        <Tableau
          tetes={['Réparation', 'Résultat', <span key="action" className="monpc-sr">Action</span>]}
          lignes={reparations.map((r, i) => ({
            cle: `${r.date}-${r.panneId}-${i}`,
            cases: [
              <><strong>{r.titre}</strong><br /><span className="monpc-petit">{jourHeureLisible(r.date) ?? ''}</span></>,
              r.resultat,
              r.annulable && (
                <BoutonAnnulerReparation
                  titre={r.titre}
                  enCours={annulation === r.panneId}
                  bloque={Boolean(etat?.reparationEnCours) || annulation !== null}
                  surAnnuler={() => annuler(r.panneId)}
                />
              ),
            ],
          }))}
        />
      )}
    </Feuille>
  )
}

function EcranSam({ vue }: { vue: Vue }) {
  const question = questionGenerale(vue.etat)
  return (
    <section className="monpc-centre-sam">
      <Dessin nom="sam" />
      <h2 className="monpc-titre" tabIndex={-1}>Demander à SAM</h2>
      <p>La question est mise dans la saisie, sans être envoyée :</p>
      <p><strong>« {question} »</strong></p>
      <BoutonSam vue={vue} fort question={question}>Demander à SAM par quoi commencer</BoutonSam>
    </section>
  )
}

function Ecran({ ecran, vue }: { ecran: string; vue: Vue }) {
  const section = vue.sections.find((s) => s.cle === ecran)
  if (section) return <EcranDeSection vue={vue} section={section} />
  switch (ecran) {
    case 'faire': return <EcranFaire vue={vue} />
    case 'verif': return <EcranVerif vue={vue} />
    case 'sections': return <EcranSections vue={vue} />
    case 'bilan': return <EcranBilan vue={vue} />
    case 'historique': return <EcranHistorique vue={vue} />
    case 'reparations': return <EcranReparations vue={vue} />
    case 'sam': return <EcranSam vue={vue} />
    case 'alertes': return <ParametresMonPC page visible={vue.visible} />
    default: return <EcranBord vue={vue} />
  }
}

const SERRES = new Set(['faire', 'verif', 'bilan', 'historique', 'reparations'])

function estSerre(ecran: string, sections: BaseSection[]): boolean {
  const section = sections.find((s) => s.cle === ecran)
  return SERRES.has(ecran) || Boolean(section && !(lue(section) && (ecran === 'place' || ecran === 'applis')))
}

// ── Cadre : en-tête, barre étroite, écran ─────────────────────────

interface MonPCProps {
  etat: EtatSante
  // Même garde que Résumer (lot 17) : tour en cours, autorisation,
  // suite proposée ou mot de passe Godmode attendu.
  demandeBloquee: boolean
  visible?: boolean
  // Rend l'état renvoyé par Go (enCours dit si le relevé est parti) ;
  // la fin arrive par « monpc:maj », traitée dans Chat.tsx.
  surVerifier: () => Promise<EtatSante | null>
  surDemander: (question: string) => void
  surIgnorerConseil: (id: string) => Promise<EtatSante | null>
}

function Ondes() {
  return <span className="monpc-ondes" aria-hidden="true" />
}

function Fond() {
  return <div className="monpc-fond" aria-hidden="true"><i /><i /><i /></div>
}

function PageVerrouillee({ visible }: { visible: boolean }) {
  const racine = useRef<HTMLDivElement | null>(null)
  const titre = useRef<HTMLHeadingElement | null>(null)
  useEffetsMonPC(racine, visible, false)
  useEffect(() => {
    if (visible) titre.current?.focus({ preventScroll: true })
  }, [visible])
  return (
    <div ref={racine} className="monpc-page">
      <div className="monpc-cadre monpc-verrou" data-niveau="inconnu">
        <Fond />
        <header className="monpc-tetiere"><h1 ref={titre} tabIndex={-1}>Mon PC</h1></header>
        <div className="monpc-corps">
          <section className="monpc-centre-sam">
            <Dessin nom="coffre" />
            <h2 className="monpc-titre">Coffre verrouillé</h2>
            <p>Coffre verrouillé : déverrouille l'application pour voir l'état de ton PC.</p>
          </section>
        </div>
      </div>
      <Ondes />
    </div>
  )
}

function PageOuverte({
  etat, demandeBloquee, visible = true, surVerifier, surDemander, surIgnorerConseil,
}: MonPCProps) {
  const [ecran, setEcran] = useState('bord')
  const [verificationDemandee, setVerificationDemandee] = useState(false)
  const [avis, setAvis] = useState<{ texte: string; n: number } | null>(null)
  const [conseilEnCours, setConseilEnCours] = useState<string | null>(null)
  const [marque, setMarque] = useState(0)
  const [visee, setVisee] = useState(0)
  const racine = useRef<HTMLDivElement | null>(null)
  const corps = useRef<HTMLDivElement | null>(null)
  const barre = useRef<HTMLElement | null>(null)
  const titrePage = useRef<HTMLHeadingElement | null>(null)

  const dire = useCallback((texte: string | null) => {
    setAvis((avant) => (texte ? { texte, n: (avant?.n ?? 0) + 1 } : null))
  }, [])
  const gardien = useGardien(visible, dire)

  const sections = sectionsMonPC(etat)
  const pannes = gardien.etat && !gardien.etat.verrouille ? trierPannes(gardien.etat.pannes) : []
  const conseils = conseilsAffiches(etat.conseils ?? [], pannes)
  const niveau = niveauMonPC(etat, pannes)
  const enCours = Boolean(etat.enCours) || verificationDemandee
  const occupe = enCours || gardien.enDiagnostic || Boolean(gardien.etat?.reparationEnCours) ||
    gardien.annulation !== null
  const aFaire = pannes.length + conseils.length
  // Section disparue entre-temps (batterie retirée…) : retour à la liste.
  const connu = RAIL.some((r) => r.id === ecran) || sections.some((s) => s.cle === ecran)
  const montre = connu ? ecran : 'sections'
  const actif = RAIL.some((r) => r.id === montre) ? montre : 'sections'

  useEffetsMonPC(racine, visible, occupe)
  useCascade(racine, montre)
  useGlissement(barre, actif)

  // Arrivée sur la page : focus au titre, sans faire défiler (comme
  // Actualités — la position est retrouvée au retour).
  useEffect(() => {
    if (visible) titrePage.current?.focus({ preventScroll: true })
  }, [visible])

  // Changement d'écran : on repart du haut, le focus suit.
  const ecranAffiche = useRef(montre)
  useLayoutEffect(() => {
    if (ecranAffiche.current === montre) return
    ecranAffiche.current = montre
    if (corps.current) corps.current.scrollTop = 0
    corps.current?.querySelector<HTMLElement>('.monpc-titre')?.focus({ preventScroll: true })
  }, [montre])

  // Clic sur une bulle du Gardien : la panne visée vient à l'écran avec le
  // focus ; la fin de la pause des mises à jour ouvre la section concernée.
  useEffect(() => surPanneVisee(() => setVisee((n) => n + 1)), [])
  useEffect(() => {
    const id = panneVisee()
    if (!visible || !id || !gardien.etat) return
    const but = id === 'pause-maj' ? 'maj' : 'faire'
    if (ecran !== but) {
      setEcran(but)
      return
    }
    panneMontree()
    const carte = [...(corps.current?.querySelectorAll<HTMLElement>('[data-panne]') ?? [])]
      .find((e) => e.dataset.panne === id)
    carte?.scrollIntoView?.({ block: 'center' })
    carte?.focus({ preventScroll: true })
  }, [visible, gardien.etat, visee, ecran])

  // Un travail vient de finir : les étiquettes et le halo le montrent.
  const etaitOccupe = useRef(occupe)
  useEffect(() => {
    const fini = etaitOccupe.current && !occupe
    etaitOccupe.current = occupe
    if (!fini) return
    setMarque((m) => m + 1)
    const page = racine.current
    page?.classList.add('monpc-revele')
    const fin = window.setTimeout(() => page?.classList.remove('monpc-revele'), 1500)
    return () => {
      window.clearTimeout(fin)
      page?.classList.remove('monpc-revele')
    }
  }, [occupe])

  const resultat = gardien.resultat
  useEffect(() => {
    if (resultat && REUSSITES.has(resultat.resultat)) eclats(racine.current)
  }, [resultat])

  useEffect(() => {
    if (!avis) return
    const fin = window.setTimeout(() => setAvis(null), DUREE_AVIS_MS)
    return () => window.clearTimeout(fin)
  }, [avis])

  function verifier() {
    if (enCours) return
    dire(null)
    setVerificationDemandee(true)
    surVerifier()
      .then((r) => {
        // Anti-spam côté Go : enCours=false au retour = refus (déjà
        // vérifié il y a moins d'une minute), l'heure du relevé n'a
        // pas bougé. On le dit au lieu de laisser un bouton muet.
        if (r && !r.enCours && !r.verrouille) {
          dire('Vérification déjà faite il y a moins d’une minute : réessaie dans un instant.')
        }
      })
      .catch(() => dire('Vérification impossible pour le moment.'))
      .finally(() => setVerificationDemandee(false))
  }

  function ouvrirPage(cle: string) {
    dire(null)
    app
      .MonPCOuvrirPageWindows(cle)
      .then((r) => {
        if (r?.erreur) dire(`Page Windows indisponible : ${r.erreur}`)
      })
      .catch(() => dire('Page Windows indisponible.'))
  }

  function ignorer(id: string) {
    dire(null)
    setConseilEnCours(id)
    surIgnorerConseil(id)
      .catch(() => dire('Conseil non ignoré : l’application ne répond pas.'))
      .finally(() => setConseilEnCours(null))
  }

  const vue: Vue = {
    etat, sections, pannes, conseils, gardien, niveau, marque, enCours, verifier,
    voir: setEcran, ouvrirPage, demander: surDemander, demandeBloquee, ignorer, conseilEnCours, visible,
  }
  const texteVerifier = enCours ? 'Vérification en cours…' : 'Vérifier maintenant'

  return (
    <div ref={racine} className="monpc-page">
      <div className="monpc-cadre" data-niveau={niveau}>
        <Fond />
        <header className="monpc-tetiere">
          <h1 ref={titrePage} tabIndex={-1}>Mon PC</h1>
          <span className="monpc-jeton" title={libelleNiveau(niveau)}>
            <Point niveau={niveau} /><span>{libelleNiveau(niveau)}</span>
          </span>
          <div className="monpc-fin">
            <button type="button" className="monpc-b monpc-fort" aria-label={texteVerifier}
              title={texteVerifier} disabled={enCours} onClick={verifier}>
              <span className={`monpc-tour${enCours ? ' monpc-actif' : ''}`}><Icone nom="verif" taille={18} gras={2.2} /></span>
              <span className="monpc-texte">{texteVerifier}</span>
            </button>
            <button type="button" className="monpc-nu" aria-label="Réglages des alertes Mon PC"
              title="Alertes Mon PC" onClick={() => setEcran('alertes')}>
              <Icone nom="alertes" taille={23} />
            </button>
          </div>
          {occupe && <span className="monpc-fil" aria-hidden="true"><i /></span>}
        </header>
        <nav ref={barre} className="monpc-rail" aria-label="Menu de Mon PC">
          {RAIL.map((r) => (
            <button
              key={r.id}
              type="button"
              className={r.bas ? 'monpc-pousse' : undefined}
              aria-current={r.id === actif ? 'page' : undefined}
              onClick={() => setEcran(r.id)}
            >
              <i>
                {r.id === actif && <span className="monpc-rail-rond" />}
                <Icone nom={r.icone} taille={23} gras={1.8} />
                {r.id === 'faire' && aFaire > 0 && <b title="Pannes et conseils">{aFaire}</b>}
              </i>
              {r.nom}
            </button>
          ))}
        </nav>
        <div ref={corps} className={`monpc-corps${estSerre(montre, sections) ? ' monpc-serre' : ''}`}>
          <div key={montre} className="monpc-ecran"><Ecran ecran={montre} vue={vue} /></div>
        </div>
      </div>
      <div className="monpc-messages" role="status">
        {avis && (
          <p key={avis.n} className="monpc-message">
            {avis.texte}<i aria-hidden="true" />
          </p>
        )}
      </div>
      <Ondes />
    </div>
  )
}

export default function MonPC(props: MonPCProps) {
  return props.etat.verrouille
    ? <PageVerrouillee visible={props.visible ?? true} />
    : <PageOuverte {...props} />
}
