// Page « Mon PC » : ce que montre chaque section. `lignesSection` donne les
// faits principaux (nom + étiquette d'état), `DetailSection` le reste. Les
// mêmes informations qu'avant la refonte, lues dans l'état de Go.
import type { ReactNode } from 'react'
import {
  jourHeureLisible,
  jourLisible,
  pluriel,
  tailleLisible,
} from '../../monpc'
import type { BaseSection, EtatSante, Imprimante, MajItem } from '../../monpc'

export function Kv({ nom, long = false, children }: { nom: ReactNode; long?: boolean; children?: ReactNode }) {
  return (
    <div className="monpc-kv">
      <dt>{nom}</dt>
      <dd className={long ? 'monpc-long' : undefined}>{children}</dd>
    </div>
  )
}

export function Panneau({ titre, note, children }: { titre: string; note?: string; children: ReactNode }) {
  return (
    <div className="monpc-panneau">
      <h4>{titre}</h4>
      {note && <p className="monpc-petit">{note}</p>}
      {children}
    </div>
  )
}

export interface LigneSection {
  icone: string
  nom: string
  texte: string
  niveau: string // vide = information neutre
}

const compte = (n: number, niveau: string) => ({ texte: String(n), niveau: n > 0 ? niveau : 'vert' })

const ETATS_DISQUE: Record<string, [string, string]> = {
  Healthy: ['sain', 'vert'],
  Warning: ['à surveiller', 'orange'],
  Unhealthy: ['non sain', 'rouge'],
}

const NIVEAU_SERVICE: Record<string, string> = { 'en cours': 'vert', 'arrêté': 'rouge' }

export function lignesSection(cle: string, etat: EtatSante): LigneSection[] {
  switch (cle) {
    case 'securite':
      return [
        ...(etat.securite.antivirus ?? []).map((a) => ({
          icone: 'securite', nom: `Antivirus : ${a.nom}`,
          texte: a.actif ? 'actif' : 'inactif', niveau: a.actif ? 'vert' : 'rouge',
        })),
        ...(etat.securite.pareFeu ?? []).map((p) => ({
          icone: 'reseau', nom: `Pare-feu : ${p.nom}`,
          texte: p.actif ? 'actif' : 'coupé', niveau: p.actif ? 'vert' : 'rouge',
        })),
      ]
    case 'maj': {
      const maj = etat.maj
      return [
        { icone: 'securite', nom: 'Mises à jour de sécurité', ...compte((maj.securite ?? []).length, 'orange') },
        { icone: 'maj', nom: 'Autres mises à jour', ...compte((maj.autres ?? []).length, 'orange') },
        { icone: 'appareils', nom: 'Pilotes facultatifs', texte: String((maj.pilotes ?? []).length), niveau: '' },
        {
          icone: 'reparations', nom: 'Redémarrage en attente',
          texte: !maj.redemarrageEnAttente ? 'non'
            : maj.redemarrageJours ? `depuis ${pluriel(maj.redemarrageJours, 'jour', 'jours')}` : 'oui',
          niveau: maj.redemarrageEnAttente ? 'orange' : 'vert',
        },
      ]
    }
    case 'disque':
      return (etat.disque.disques ?? []).map((d) => {
        const [texte, niveau] = ETATS_DISQUE[d.etat] ?? [d.etat, 'inconnu']
        return { icone: 'disque', nom: d.nom, texte, niveau }
      })
    case 'batterie': {
      const b = etat.batterie
      const lignes: LigneSection[] = []
      if (b.santePourcent !== undefined && b.santePourcent !== null) {
        lignes.push({ icone: 'batterie', nom: 'Santé de la batterie', texte: `${b.santePourcent} %`, niveau: b.niveau })
      }
      if (b.capaciteActuelleMwh) {
        lignes.push({ icone: 'suivi', nom: 'Capacité pleine actuelle', texte: `${b.capaciteActuelleMwh} mWh`, niveau: '' })
      }
      if (b.capaciteOrigineMwh) {
        lignes.push({ icone: 'suivi', nom: "À l'origine", texte: `${b.capaciteOrigineMwh} mWh`, niveau: '' })
      }
      return lignes
    }
    case 'plantages': {
      const p = etat.plantages
      return [
        { icone: 'tout', nom: 'Arrêts brutaux en 30 jours', ...compte(p.arrets30Jours, 'orange') },
        {
          icone: 'suivi', nom: 'Dont ces 7 derniers jours', texte: String(p.arrets7Jours),
          niveau: p.arrets7Jours >= 3 ? 'rouge' : p.arrets7Jours > 0 ? 'orange' : 'vert',
        },
        { icone: 'plantages', nom: 'Écrans bleus', ...compte(p.ecransBleus, 'rouge') },
        { icone: 'applis', nom: 'Applications qui plantent (30 jours)', ...compte((p.applis ?? []).length, 'orange') },
      ]
    }
    case 'imprimantes': {
      const i = etat.imprimantes
      if (!i) return []
      return [
        { icone: 'imprimantes', nom: "Service d'impression", texte: i.serviceEtat, niveau: NIVEAU_SERVICE[i.serviceEtat] ?? 'inconnu' },
        ...(i.parDefaut ? [{ icone: 'ok', nom: 'Imprimante par défaut', texte: i.parDefaut, niveau: '' }] : []),
      ]
    }
    case 'appareils':
      return (etat.appareils?.appareils ?? []).map((a) => ({
        icone: 'appareils', nom: a.nom, texte: a.information ? 'information' : `code ${a.code}`,
        niveau: a.information ? '' : 'orange',
      }))
    default:
      return []
  }
}

const morceaux = (...m: Array<string | false | undefined | null | 0>) => m.filter(Boolean).join(' · ')

function ListeMaj({ titre, items }: { titre: string; items: MajItem[] }) {
  if (items.length === 0) return null
  return (
    <Panneau titre={`${titre} (${items.length})`}>
      <dl>
        {items.map((item, i) => (
          <Kv key={`${item.titre}-${i}`} nom={item.titre} long>
            {morceaux(item.kb?.join(', '), item.severite,
              item.depuisJours && `depuis ${pluriel(item.depuisJours, 'jour', 'jours')}`)}
          </Kv>
        ))}
      </dl>
    </Panneau>
  )
}

function DetailMaj({ etat }: { etat: EtatSante }) {
  const maj = etat.maj
  const securite = maj.securite ?? []
  const autres = maj.autres ?? []
  const pilotes = maj.pilotes ?? []
  return (
    <>
      {maj.redemarrageEnAttente && (
        <p>
          Windows demande un redémarrage
          {maj.redemarrageJours ? ` depuis ${pluriel(maj.redemarrageJours, 'jour', 'jours')}` : ''}
          . Enregistre ton travail, puis redémarre quand tu peux.
        </p>
      )}
      <ListeMaj titre="Mises à jour de sécurité" items={securite} />
      <ListeMaj titre="Autres mises à jour" items={autres} />
      {pilotes.length > 0 && (
        <Panneau
          titre={`Pilotes facultatifs (${pilotes.length})`}
          note="Facultatifs : ils ne donnent ni alerte ni orange. À installer seulement si un périphérique pose problème."
        >
          <ul>{pilotes.map((item, i) => <li key={`${item.titre}-${i}`}>{item.titre}</li>)}</ul>
        </Panneau>
      )}
      {securite.length + autres.length + pilotes.length === 0 && !maj.redemarrageEnAttente && (
        <p>Aucune mise à jour en attente.</p>
      )}
    </>
  )
}

function DetailSecurite({ etat }: { etat: EtatSante }) {
  const securite = etat.securite
  const signatures = jourLisible(securite.signaturesDate)
  return (
    <>
      {(securite.antivirus ?? []).length === 0 && <p>Aucun antivirus vu par Windows.</p>}
      {(securite.pareFeu ?? []).length === 0 && <p>État du pare-feu non lu.</p>}
      {signatures && (
        <p>
          Signatures de l'antivirus : {signatures}
          {securite.signaturesAgeJours ? ` (il y a ${pluriel(securite.signaturesAgeJours, 'jour', 'jours')})` : ''}.
        </p>
      )}
    </>
  )
}

function DetailDisque({ etat }: { etat: EtatSante }) {
  const disques = etat.disque.disques ?? []
  if (disques.length === 0) return <p>Aucun disque lu.</p>
  return (
    <dl>
      {disques.map((d, i) => (
        <Kv key={`${d.nom}-${i}`} nom={d.nom} long>
          {morceaux(
            d.media,
            d.tailleOctets && tailleLisible(d.tailleOctets),
            ETATS_DISQUE[d.etat]?.[0] ?? d.etat,
            d.usure !== undefined && d.usure !== null
              ? `usure ${d.usure} %`
              : d.usureNote && `usure ${d.usureNote}`,
          )}
        </Kv>
      ))}
    </dl>
  )
}

function DetailBatterie({ etat }: { etat: EtatSante }) {
  const pourcent = etat.batterie.santePourcent
  return pourcent !== undefined && pourcent !== null
    ? <p>Santé de la batterie : {pourcent} % de sa capacité d'origine.</p>
    : <p>Capacité d'origine inconnue : santé non calculable.</p>
}

function DetailPlantages({ etat }: { etat: EtatSante }) {
  const plantages = etat.plantages
  const applis = plantages.applis ?? []
  const arrets = plantages.arrets ?? []
  const causes = plantages.causesPossibles ?? []
  return (
    <>
      {plantages.constat && <p>{plantages.constat}</p>}
      {applis.length > 0 && (
        <Panneau titre="Applications qui plantent (30 jours)">
          <dl>
            {applis.map((a) => (
              <Kv key={a.nom} nom={a.nom} long>
                {a.nombre} fois
                {a.nombre7Jours ? `, dont ${a.nombre7Jours} ces 7 derniers jours` : ''}
                {jourLisible(a.derniereDate) ? ` · dernière fois le ${jourLisible(a.derniereDate)}` : ''}
                {a.module ? ` · module : ${a.module}` : ''}
                {a.phraseCode ? ` · ${a.phraseCode}` : ''}
              </Kv>
            ))}
          </dl>
        </Panneau>
      )}
      {arrets.length > 0 && (
        <Panneau titre="Arrêts brutaux">
          <dl>
            {arrets.map((a, i) => (
              <Kv key={`${a.date}-${i}`} nom={jourHeureLisible(a.date) ?? a.date}>
                {a.ecranBleu ? 'écran bleu' : 'arrêt brutal'}
                {a.approximative ? ' (heure approximative)' : ''}
              </Kv>
            ))}
          </dl>
        </Panneau>
      )}
      {causes.length > 0 && (
        <Panneau titre="Causes possibles" note="À confirmer : ce sont des pistes, pas un diagnostic.">
          <ul>{causes.map((cause) => <li key={cause}>{cause}</li>)}</ul>
        </Panneau>
      )}
      {applis.length === 0 && plantages.arrets30Jours === 0 && !plantages.constat && (
        <p>Aucun plantage relevé ces 30 derniers jours.</p>
      )}
    </>
  )
}

function noteElement(note: string | undefined, sansRisque: boolean): string {
  const base = sansRisque ? 'nettoyable sans risque via Windows' : 'à trier'
  const texte = (note ?? '').trim()
  // La note de Go le dit parfois déjà : une seule mention par ligne.
  const deja = texte !== '' && (sansRisque ? /nettoy/i.test(texte) : /à trier/i.test(texte))
  return deja ? texte : texte ? `${base} · ${texte}` : base
}

export function DetailPlace({ etat }: { etat: EtatSante }) {
  const place = etat.place
  const top = place.appDataTop ?? []
  const releve = jourLisible(place.releveLe)
  return (
    <>
      {releve && <p className="monpc-petit">Relevé du {releve} (la place est mesurée une fois par semaine).</p>}
      <p>
        Nettoyable sans risque par l'outil de Windows : {tailleLisible(place.totalNettoyableOctets)}
        {' · '}à trier à la main : {tailleLisible(place.totalATrierOctets)}.
      </p>
      <dl>
        {(place.elements ?? []).map((e) => (
          <Kv key={e.cle} nom={e.nom} long>
            {e.absent ? 'absent' : tailleLisible(e.tailleOctets)}
            {e.partiel ? ' (mesure partielle)' : ''}
            {' · '}{noteElement(e.note, e.nettoyableSansRisque)}
          </Kv>
        ))}
      </dl>
      {top.length > 0 && (
        <Panneau titre="Plus gros dossiers d'AppData\Local">
          <dl>{top.map((d) => <Kv key={d.nom} nom={d.nom}>{tailleLisible(d.tailleOctets)}</Kv>)}</dl>
        </Panneau>
      )}
      <p className="monpc-petit">
        MarexGen ne supprime rien : le nettoyage se fait dans Paramètres &gt; Stockage.
      </p>
    </>
  )
}

export const msLisible = (v?: number | null) =>
  (v === undefined || v === null ? '—' : `${Math.round(v)} ms`)

function DetailReseau({ etat }: { etat: EtatSante }) {
  const reseau = etat.reseau
  if (!reseau) return null
  const carte = reseau.carte
  const cable = carte?.type === 'cable'
  const lu = (v?: number | null) => v !== undefined && v !== null
  return (
    <>
      <Panneau titre="Carte utilisée">
        {carte ? (
          <dl>
            <Kv nom={carte.type === 'wifi' ? 'Wi-Fi' : 'Câble'}>
              {morceaux(
                carte.debitMbps !== undefined && `${carte.debitMbps} Mbps`,
                carte.signalPourcent !== undefined && `signal ${carte.signalPourcent} %`,
                carte.bande,
                carte.canal !== undefined && `canal ${carte.canal}`,
              )}
            </Kv>
          </dl>
        ) : (
          <p>
            {reseau.localisationRefusee
              ? 'Carte non lisible : la localisation est désactivée dans Windows.'
              : 'Aucune carte active détectée.'}
          </p>
        )}
      </Panneau>
      <Panneau titre="Temps de réponse">
        <dl>
          {lu(reseau.boxMs) && (
            <Kv nom="Box (passerelle)">moyenne {msLisible(reseau.boxMs)} · max {msLisible(reseau.boxMaxMs)}</Kv>
          )}
          {lu(reseau.internetMs) && (
            <Kv nom="Internet (1.1.1.1)">moyenne {msLisible(reseau.internetMs)} · max {msLisible(reseau.internetMaxMs)}</Kv>
          )}
          <Kv nom="DNS">
            {reseau.dnsOk ? `OK${lu(reseau.dnsMs) ? ` (${msLisible(reseau.dnsMs)})` : ''}` : 'ne répond pas'}
          </Kv>
          <Kv nom="HTTPS">{reseau.httpsOk ? 'OK' : 'ne répond pas'}</Kv>
        </dl>
        {reseau.mesureBloquee && (
          <p className="monpc-petit">
            Mesure bloquée par ce réseau : le ping ne répond pas, mais DNS et HTTPS fonctionnent.
          </p>
        )}
      </Panneau>
      {reseau.deconnexions7Jours > 0 && (
        <p>
          {pluriel(reseau.deconnexions7Jours, 'déconnexion', 'déconnexions')}{' '}
          {cable ? 'sans fil' : 'Wi-Fi'} en 7 jours (hors veille et arrêt).
        </p>
      )}
      {reseau.probleme === 'connexion' && (
        <p>
          {cable
            ? 'La box répond vite et la connexion par câble est bonne : la connexion est en cause.'
            : 'La box répond vite et le Wi-Fi est bon : la connexion est en cause.'}
        </p>
      )}
      {reseau.probleme === 'wifi' && <p>Le Wi-Fi est en cause (box lente ou signal faible).</p>}
      {reseau.probleme === 'cable' && <p>La connexion par câble est en cause (box lente).</p>}
      {reseau.probleme === 'dns' && <p>Les noms de sites ne se résolvent pas (DNS).</p>}
      {(reseau.probleme === 'internet' || reseau.sansInternet) && (
        <p>
          {cable
            ? 'Ta connexion par câble marche, mais Internet ne répond pas.'
            : 'Ton Wi-Fi marche, mais Internet ne répond pas.'}
        </p>
      )}
    </>
  )
}

function LigneImprimante({ imprimante: i }: { imprimante: Imprimante }) {
  return (
    <Kv nom={`${i.nom}${i.parDefaut ? ' (par défaut)' : ''}${i.virtuelle ? ' (virtuelle)' : ''}`} long>
      {i.erreur ? `erreur : ${i.erreur}` : "Windows ne signale pas d'erreur"}
      {i.travauxEnAttente > 0
        ? ` · ${pluriel(i.travauxEnAttente, 'travail', 'travaux')} en attente` +
          (i.travailPlusAncienMinutes ? `, le plus ancien depuis ${i.travailPlusAncienMinutes} min` : '')
        : ''}
      {i.portTeste && i.portRepond === false
        ? " · ne répond pas d'ici : éteinte, ou tu n'es pas sur le même réseau"
        : ''}
      {i.portTeste && i.portRepond === true ? ' · le port 9100 répond' : ''}
    </Kv>
  )
}

function DetailImprimantes({ etat }: { etat: EtatSante }) {
  const section = etat.imprimantes
  if (!section) return null
  const reelles = section.imprimantes ?? []
  const virtuelles = section.virtuelles ?? []
  return (
    <>
      {section.travailBloque && <p>Un travail d'impression est bloqué depuis plus de 15 min.</p>}
      {reelles.length > 0 ? (
        <Panneau titre={`Imprimantes (${reelles.length})`}>
          <dl>{reelles.map((im) => <LigneImprimante key={im.nom} imprimante={im} />)}</dl>
        </Panneau>
      ) : (
        <p>Aucune imprimante réelle détectée.</p>
      )}
      {virtuelles.length > 0 && (
        <Panneau titre={`Imprimantes virtuelles (${virtuelles.length})`}>
          <dl>{virtuelles.map((im) => <LigneImprimante key={im.nom} imprimante={im} />)}</dl>
        </Panneau>
      )}
      <p className="monpc-petit">
        Windows peut dire « prête » pour une imprimante éteinte : ici on dit seulement
        ce que Windows signale.
      </p>
    </>
  )
}

function DetailAppareils({ etat }: { etat: EtatSante }) {
  const appareils = etat.appareils?.appareils ?? []
  if (appareils.length === 0) return <p>Aucun appareil en erreur signalé par Windows.</p>
  return (
    <dl>
      {appareils.map((a) => (
        <Kv key={`${a.nom}-${a.code}`} nom={a.nom} long>
          code {a.code} · {a.phrase}{a.information ? ' (information)' : ''}
        </Kv>
      ))}
    </dl>
  )
}

export function DetailSection({ section, etat }: { section: BaseSection; etat: EtatSante }) {
  switch (section.cle) {
    case 'maj': return <DetailMaj etat={etat} />
    case 'securite': return <DetailSecurite etat={etat} />
    case 'disque': return <DetailDisque etat={etat} />
    case 'batterie': return <DetailBatterie etat={etat} />
    case 'plantages': return <DetailPlantages etat={etat} />
    case 'reseau': return <DetailReseau etat={etat} />
    case 'imprimantes': return <DetailImprimantes etat={etat} />
    case 'appareils': return <DetailAppareils etat={etat} />
    case 'place': return <DetailPlace etat={etat} />
    default: return null
  }
}
