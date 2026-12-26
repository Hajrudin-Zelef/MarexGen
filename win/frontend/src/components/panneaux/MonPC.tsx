// Page « Mon PC » (lot 16A, Gardien lot 16E en haut) : santé du PC
// en lecture seule, réparations du Gardien sur clic seulement, page
// pleine comme Actualités (chat monté caché inerte derrière, retour
// par la barre latérale). Colonne 760 px, une ligne par section
// (pastille + nom + phrase + état écrit), rouges d'abord, clic =
// détail déplié sous la ligne. Présentationnel : l'état vient de
// Chat.tsx (seul abonné à « monpc:maj ») ; les actions ponctuelles
// (ouvrir une page Windows, clé fixe) passent par les bindings.
import { useEffect, useRef, useState } from 'react'
import { app } from '../../wails'
import {
  LIBELLES_PAGES,
  NOMS_SECTIONS,
  PAGE_WINDOWS_SECTION,
  dureeUsageLisible,
  heureReleve,
  jourHeureLisible,
  jourLisible,
  libelleNiveau,
  questionGenerale,
  questionSection,
  tailleLisible,
  trierSections,
} from '../../monpc'
import type { BaseSection, Conseil, EtatSante, Imprimante, MajItem } from '../../monpc'
import { BlocGardien } from '../Gardien'
import './monpc.css'

function Pastille({ niveau }: { niveau: string }) {
  return <span className={`monpc-pastille niveau-${niveau}`} aria-hidden="true" />
}

function IconeReglages() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="3.2" />
      <path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3M5.5 5.5l2.1 2.1M16.4 16.4l2.1 2.1M18.5 5.5l-2.1 2.1M7.6 16.4l-2.1 2.1" />
    </svg>
  )
}

function ListeMaj({ titre, items }: { titre: string; items: MajItem[] }) {
  if (items.length === 0) return null
  return (
    <div className="monpc-groupe">
      <h3>{titre} ({items.length})</h3>
      <ul className="monpc-liste">
        {items.map((item, i) => (
          <li key={`${item.titre}-${i}`}>
            <span>{item.titre}</span>
            <span className="monpc-detail-meta">
              {item.kb && item.kb.length > 0 ? ` ${item.kb.join(', ')}` : ''}
              {item.severite ? ` · ${item.severite}` : ''}
              {item.depuisJours ? ` · depuis ${item.depuisJours} jour${item.depuisJours > 1 ? 's' : ''}` : ''}
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function DetailMaj({ etat }: { etat: EtatSante }) {
  const maj = etat.maj
  const pilotes = maj.pilotes ?? []
  return (
    <>
      {maj.redemarrageEnAttente && (
        <p className="monpc-constat">
          Windows demande un redémarrage
          {maj.redemarrageJours
            ? ` depuis ${maj.redemarrageJours} jour${maj.redemarrageJours > 1 ? 's' : ''}`
            : ''}
          . Enregistre ton travail, puis redémarre quand tu peux.
        </p>
      )}
      <ListeMaj titre="Mises à jour de sécurité" items={maj.securite ?? []} />
      <ListeMaj titre="Autres mises à jour" items={maj.autres ?? []} />
      {pilotes.length > 0 && (
        <details className="monpc-replie">
          <summary>Pilotes facultatifs ({pilotes.length})</summary>
          <p className="monpc-note">
            Facultatifs : ils ne donnent ni alerte ni orange. À installer seulement
            si un périphérique pose problème.
          </p>
          <ul className="monpc-liste">
            {pilotes.map((item, i) => (
              <li key={`${item.titre}-${i}`}>{item.titre}</li>
            ))}
          </ul>
        </details>
      )}
      {(maj.securite ?? []).length === 0 && (maj.autres ?? []).length === 0 &&
        pilotes.length === 0 && !maj.redemarrageEnAttente && (
        <p className="monpc-note">Aucune mise à jour en attente.</p>
      )}
    </>
  )
}

function DetailApplis({ etat }: { etat: EtatSante }) {
  const applis = etat.applis
  if (applis.etat === 'winget-absent') {
    return (
      <p className="monpc-constat">
        winget n'est pas installé sur ce PC : la liste des applications à mettre
        à jour ne peut pas être lue. Rien n'est installé à ta place.
      </p>
    )
  }
  if (applis.etat === 'accord-demande') {
    return (
      <p className="monpc-constat">
        winget demande d'accepter ses conditions d'utilisation. MarexGen ne les
        accepte jamais à ta place : ouvre un terminal, lance « winget upgrade »
        une fois et réponds à sa question, puis reviens vérifier ici.
      </p>
    )
  }
  const prioritaires = applis.prioritaires ?? []
  const autres = applis.autres ?? []
  if (prioritaires.length === 0 && autres.length === 0) {
    return <p className="monpc-note">Aucune application à mettre à jour.</p>
  }
  const ligne = (a: (typeof prioritaires)[number]) => (
    <li key={a.id || a.nom}>
      <span>{a.nom}</span>
      <span className="monpc-detail-meta"> {a.version} → {a.disponible}</span>
    </li>
  )
  return (
    <>
      {prioritaires.length > 0 && (
        <div className="monpc-groupe">
          <h3>À faire en premier ({prioritaires.length})</h3>
          <p className="monpc-note">
            Applications exposées (navigateurs, archives, lecteurs…) : ce sont
            elles qu'on met à jour d'abord.
          </p>
          <ul className="monpc-liste">{prioritaires.map(ligne)}</ul>
        </div>
      )}
      {autres.length > 0 && (
        <details className="monpc-replie">
          <summary>Autres applications ({autres.length})</summary>
          <ul className="monpc-liste">{autres.map(ligne)}</ul>
        </details>
      )}
    </>
  )
}

function DetailSecurite({ etat }: { etat: EtatSante }) {
  const securite = etat.securite
  const signatures = jourLisible(securite.signaturesDate)
  return (
    <>
      <div className="monpc-groupe">
        <h3>Antivirus</h3>
        {(securite.antivirus ?? []).length === 0 ? (
          <p className="monpc-note">Aucun antivirus vu par Windows.</p>
        ) : (
          <ul className="monpc-liste">
            {(securite.antivirus ?? []).map((av) => (
              <li key={av.nom}>
                <span>{av.nom}</span>
                <span className="monpc-detail-meta"> — {av.actif ? 'actif' : 'inactif'}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="monpc-groupe">
        <h3>Pare-feu</h3>
        {(securite.pareFeu ?? []).length === 0 ? (
          <p className="monpc-note">État du pare-feu non lu.</p>
        ) : (
          <ul className="monpc-liste">
            {(securite.pareFeu ?? []).map((profil) => (
              <li key={profil.nom}>
                <span>{profil.nom}</span>
                <span className="monpc-detail-meta"> — {profil.actif ? 'actif' : 'coupé'}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {signatures && (
        <p className="monpc-note">
          Signatures de l'antivirus : {signatures}
          {securite.signaturesAgeJours
            ? ` (il y a ${securite.signaturesAgeJours} jour${securite.signaturesAgeJours > 1 ? 's' : ''})`
            : ''}
          .
        </p>
      )}
    </>
  )
}

const ETATS_DISQUE: Record<string, string> = {
  Healthy: 'sain',
  Warning: 'à surveiller',
  Unhealthy: 'non sain',
}

function DetailDisque({ etat }: { etat: EtatSante }) {
  const disques = etat.disque.disques ?? []
  if (disques.length === 0) return <p className="monpc-note">Aucun disque lu.</p>
  return (
    <ul className="monpc-liste">
      {disques.map((disque, i) => (
        <li key={`${disque.nom}-${i}`}>
          <span>{disque.nom}</span>
          <span className="monpc-detail-meta">
            {disque.media ? ` · ${disque.media}` : ''}
            {disque.tailleOctets ? ` · ${tailleLisible(disque.tailleOctets)}` : ''}
            {' — '}{ETATS_DISQUE[disque.etat] ?? disque.etat}
            {disque.usure !== undefined && disque.usure !== null
              ? ` · usure ${disque.usure} %`
              : ''}
          </span>
          {disque.usureNote && <span className="monpc-note"> Usure : {disque.usureNote}.</span>}
        </li>
      ))}
    </ul>
  )
}

function DetailBatterie({ etat }: { etat: EtatSante }) {
  const batterie = etat.batterie
  return (
    <>
      {batterie.santePourcent !== undefined && batterie.santePourcent !== null ? (
        <p className="monpc-constat">
          Santé de la batterie : {batterie.santePourcent} % de sa capacité d'origine.
        </p>
      ) : (
        <p className="monpc-constat">Capacité d'origine inconnue : santé non calculable.</p>
      )}
      {(batterie.capaciteActuelleMwh || batterie.capaciteOrigineMwh) ? (
        <p className="monpc-note">
          Capacité pleine actuelle : {batterie.capaciteActuelleMwh ?? '—'} mWh
          {batterie.capaciteOrigineMwh
            ? ` · à l'origine : ${batterie.capaciteOrigineMwh} mWh`
            : ''}
          .
        </p>
      ) : null}
    </>
  )
}

function DetailPlantages({ etat }: { etat: EtatSante }) {
  const plantages = etat.plantages
  const applis = plantages.applis ?? []
  const arrets = plantages.arrets ?? []
  const causes = plantages.causesPossibles ?? []
  return (
    <>
      {plantages.constat && <p className="monpc-constat">{plantages.constat}</p>}
      {applis.length > 0 && (
        <div className="monpc-groupe">
          <h3>Applications qui plantent (30 jours)</h3>
          <ul className="monpc-liste">
            {applis.map((appli) => (
              <li key={appli.nom}>
                <span>{appli.nom}</span>
                <span className="monpc-detail-meta">
                  {' — '}{appli.nombre} fois
                  {appli.nombre7Jours ? `, dont ${appli.nombre7Jours} ces 7 derniers jours` : ''}
                  {jourLisible(appli.derniereDate)
                    ? ` · dernière fois le ${jourLisible(appli.derniereDate)}`
                    : ''}
                  {appli.module ? ` · module : ${appli.module}` : ''}
                </span>
                {appli.phraseCode && <span className="monpc-note"> {appli.phraseCode}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {(plantages.arrets30Jours > 0 || arrets.length > 0) && (
        <div className="monpc-groupe">
          <h3>Arrêts brutaux</h3>
          <p className="monpc-note">
            {plantages.arrets30Jours} en 30 jours
            {plantages.arrets7Jours ? `, dont ${plantages.arrets7Jours} ces 7 derniers jours` : ''}
            {plantages.ecransBleus
              ? ` · ${plantages.ecransBleus} écran${plantages.ecransBleus > 1 ? 's' : ''} bleu${plantages.ecransBleus > 1 ? 's' : ''}`
              : ''}
            .
          </p>
          <ul className="monpc-liste">
            {arrets.map((arret, i) => (
              <li key={`${arret.date}-${i}`}>
                <span>{jourHeureLisible(arret.date) ?? arret.date}</span>
                <span className="monpc-detail-meta">
                  {arret.ecranBleu ? ' — écran bleu' : ' — arrêt brutal'}
                  {arret.approximative ? ' (heure approximative)' : ''}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {causes.length > 0 && (
        <div className="monpc-groupe">
          <h3>Causes possibles</h3>
          <p className="monpc-note">
            À confirmer : ce sont des pistes, pas un diagnostic.
          </p>
          <ul className="monpc-liste">
            {causes.map((cause) => (
              <li key={cause}>{cause}</li>
            ))}
          </ul>
        </div>
      )}
      {applis.length === 0 && plantages.arrets30Jours === 0 && !plantages.constat && (
        <p className="monpc-note">Aucun plantage relevé ces 30 derniers jours.</p>
      )}
    </>
  )
}

function DetailPlace({ etat }: { etat: EtatSante }) {
  const place = etat.place
  const elements = place.elements ?? []
  const top = place.appDataTop ?? []
  const releve = jourLisible(place.releveLe)
  return (
    <>
      {releve && <p className="monpc-note">Relevé du {releve} (la place est mesurée une fois par semaine).</p>}
      <p className="monpc-constat">
        Nettoyable sans risque par l'outil de Windows : {tailleLisible(place.totalNettoyableOctets)}
        {' · '}à trier à la main : {tailleLisible(place.totalATrierOctets)}.
      </p>
      <ul className="monpc-liste">
        {elements.map((element) => (
          <li key={element.cle}>
            <span>{element.nom}</span>
            <span className="monpc-detail-meta">
              {' — '}{element.absent ? 'absent' : tailleLisible(element.tailleOctets)}
              {element.partiel ? ' (mesure partielle)' : ''}
              {' · '}{(() => {
                const base = element.nettoyableSansRisque ? 'nettoyable sans risque via Windows' : 'à trier'
                const note = (element.note ?? '').trim()
                const deja = note !== '' && (element.nettoyableSansRisque ? /nettoy/i.test(note) : /à trier/i.test(note))
                return deja ? note : note ? `${base} · ${note}` : base
              })()}
            </span>
          </li>
        ))}
      </ul>
      {top.length > 0 && (
        <div className="monpc-groupe">
          <h3>Plus gros dossiers d'AppData\Local</h3>
          <ul className="monpc-liste">
            {top.map((dossier) => (
              <li key={dossier.nom}>
                <span>{dossier.nom}</span>
                <span className="monpc-detail-meta"> — {tailleLisible(dossier.tailleOctets)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="monpc-note">
        MarexGen ne supprime rien : le nettoyage se fait dans Paramètres &gt; Stockage.
      </p>
    </>
  )
}

function DetailReseau({ etat }: { etat: EtatSante }) {
  const reseau = etat.reseau
  if (!reseau) return null
  const carte = reseau.carte
  const ms = (v?: number) => (v === undefined || v === null ? '—' : `${Math.round(v)} ms`)
  return (
    <>
      <div className="monpc-groupe">
        <h3>Carte utilisée</h3>
        {carte ? (
          <ul className="monpc-liste">
            <li>
              <span>{carte.type === 'wifi' ? 'Wi-Fi' : 'Câble'}</span>
              <span className="monpc-detail-meta">
                {carte.debitMbps !== undefined ? ` — ${carte.debitMbps} Mbps` : ''}
                {carte.signalPourcent !== undefined ? ` · signal ${carte.signalPourcent} %` : ''}
                {carte.bande ? ` · ${carte.bande}` : ''}
                {carte.canal !== undefined ? ` · canal ${carte.canal}` : ''}
              </span>
            </li>
          </ul>
        ) : (
          <p className="monpc-note">
            {reseau.localisationRefusee
              ? 'Carte non lisible : la localisation est désactivée dans Windows.'
              : 'Aucune carte active détectée.'}
          </p>
        )}
      </div>
      <div className="monpc-groupe">
        <h3>Temps de réponse</h3>
        <ul className="monpc-liste">
          {reseau.boxMs !== undefined && reseau.boxMs !== null && (
            <li>
              <span>Box (passerelle)</span>
              <span className="monpc-detail-meta"> — moyenne {ms(reseau.boxMs)} · max {ms(reseau.boxMaxMs)}</span>
            </li>
          )}
          {reseau.internetMs !== undefined && reseau.internetMs !== null && (
            <li>
              <span>Internet (1.1.1.1)</span>
              <span className="monpc-detail-meta"> — moyenne {ms(reseau.internetMs)} · max {ms(reseau.internetMaxMs)}</span>
            </li>
          )}
          <li>
            <span>DNS</span>
            <span className="monpc-detail-meta">
              {' — '}{reseau.dnsOk ? `OK${reseau.dnsMs !== undefined && reseau.dnsMs !== null ? ` (${ms(reseau.dnsMs)})` : ''}` : 'ne répond pas'}
            </span>
          </li>
          <li>
            <span>HTTPS</span>
            <span className="monpc-detail-meta"> — {reseau.httpsOk ? 'OK' : 'ne répond pas'}</span>
          </li>
        </ul>
        {reseau.mesureBloquee && (
          <p className="monpc-note">
            Mesure bloquée par ce réseau : le ping ne répond pas, mais DNS et HTTPS fonctionnent.
          </p>
        )}
      </div>
      {reseau.deconnexions7Jours > 0 && (
        <p className="monpc-note">
          {reseau.deconnexions7Jours} déconnexion{reseau.deconnexions7Jours > 1 ? 's' : ''}{' '}
          {reseau.carte?.type === 'cable' ? 'sans fil' : 'Wi-Fi'} en 7 jours (hors veille et arrêt).
        </p>
      )}
      {reseau.probleme === 'connexion' && (
        <p className="monpc-constat">
          {reseau.carte?.type === 'cable'
            ? 'La box répond vite et la connexion par câble est bonne : la connexion est en cause.'
            : 'La box répond vite et le Wi-Fi est bon : la connexion est en cause.'}
        </p>
      )}
      {reseau.probleme === 'wifi' && (
        <p className="monpc-constat">Le Wi-Fi est en cause (box lente ou signal faible).</p>
      )}
      {reseau.probleme === 'cable' && (
        <p className="monpc-constat">La connexion par câble est en cause (box lente).</p>
      )}
      {reseau.probleme === 'dns' && (
        <p className="monpc-constat">Les noms de sites ne se résolvent pas (DNS).</p>
      )}
      {(reseau.probleme === 'internet' || reseau.sansInternet) && (
        <p className="monpc-constat">
          {reseau.carte?.type === 'cable'
            ? 'Ta connexion par câble marche, mais Internet ne répond pas.'
            : 'Ton Wi-Fi marche, mais Internet ne répond pas.'}
        </p>
      )}
    </>
  )
}

function LigneImprimante({ imprimante }: { imprimante: Imprimante }) {
  return (
    <li>
      <span>
        {imprimante.nom}
        {imprimante.parDefaut ? ' (par défaut)' : ''}
        {imprimante.virtuelle ? ' (virtuelle)' : ''}
      </span>
      <span className="monpc-detail-meta">
        {' — '}{imprimante.erreur ? `erreur : ${imprimante.erreur}` : 'Windows ne signale pas d\'erreur'}
        {imprimante.travauxEnAttente > 0
          ? ` · ${imprimante.travauxEnAttente} ${imprimante.travauxEnAttente > 1 ? 'travaux' : 'travail'} en attente` +
            (imprimante.travailPlusAncienMinutes ? `, le plus ancien depuis ${imprimante.travailPlusAncienMinutes} min` : '')
          : ''}
        {imprimante.portTeste && imprimante.portRepond === false
          ? ' · ne répond pas d\'ici : éteinte, ou tu n\'es pas sur le même réseau'
          : ''}
        {imprimante.portTeste && imprimante.portRepond === true
          ? ' · le port 9100 répond'
          : ''}
      </span>
    </li>
  )
}

function DetailImprimantes({ etat }: { etat: EtatSante }) {
  const section = etat.imprimantes
  if (!section) return null
  const reelles = section.imprimantes ?? []
  const virtuelles = section.virtuelles ?? []
  return (
    <>
      <p className="monpc-constat">
        Service d'impression : {section.serviceEtat}
        {section.parDefaut ? ` · Imprimante par défaut : ${section.parDefaut}` : ''}.
      </p>
      {section.travailBloque && (
        <p className="monpc-note">Un travail d'impression est bloqué depuis plus de 15 min.</p>
      )}
      {reelles.length > 0 && (
        <div className="monpc-groupe">
          <h3>Imprimantes ({reelles.length})</h3>
          <ul className="monpc-liste">
            {reelles.map((im) => <LigneImprimante key={im.nom} imprimante={im} />)}
          </ul>
        </div>
      )}
      {reelles.length === 0 && (
        <p className="monpc-note">Aucune imprimante réelle détectée.</p>
      )}
      {virtuelles.length > 0 && (
        <details className="monpc-replie">
          <summary>Imprimantes virtuelles ({virtuelles.length})</summary>
          <ul className="monpc-liste">
            {virtuelles.map((im) => <LigneImprimante key={im.nom} imprimante={im} />)}
          </ul>
        </details>
      )}
      <p className="monpc-note">
        Windows peut dire « prête » pour une imprimante éteinte : ici on dit seulement
        ce que Windows signale.
      </p>
    </>
  )
}

function DetailAppareils({ etat }: { etat: EtatSante }) {
  const section = etat.appareils
  if (!section) return null
  const appareils = section.appareils ?? []
  if (appareils.length === 0) {
    return <p className="monpc-note">Aucun appareil en erreur signalé par Windows.</p>
  }
  return (
    <ul className="monpc-liste">
      {appareils.map((a) => (
        <li key={`${a.nom}-${a.code}`}>
          <span>{a.nom}</span>
          <span className="monpc-detail-meta"> — code {a.code} · {a.phrase}</span>
          {a.information && <span className="monpc-detail-meta"> (information)</span>}
        </li>
      ))}
    </ul>
  )
}

function DetailSection({ section, etat }: { section: BaseSection; etat: EtatSante }) {
  // Section en erreur : la raison d'abord, pas le vieux détail comme
  // s'il était frais (le détail précédent est gardé côté Go).
  if (section.erreur) {
    const releve = jourHeureLisible(section.releveLe)
    return (
      <>
        <p className="monpc-erreur" role="alert">
          Cette section n'a pas pu être lue : {section.erreur}
        </p>
        {releve && <p className="monpc-note">Dernier relevé réussi : {releve}.</p>}
        {/* Place : le dernier résultat réussi reste affiché, avec sa date. */}
        {section.cle === 'place' && (etat.place.elements?.length ?? 0) > 0 && (
          <DetailPlace etat={etat} />
        )}
      </>
    )
  }
  const detail = (() => {
  switch (section.cle) {
    case 'maj': return <DetailMaj etat={etat} />
    case 'applis': return <DetailApplis etat={etat} />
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
  })()
  return (
    <>
      {section.avertissement && (
        <p className="monpc-note" role="note">{section.avertissement}</p>
      )}
      {detail}
    </>
  )
}

function Conseils({
  conseils,
  demandeBloquee,
  surPage,
  surDemander,
  surIgnorer,
  enCours,
}: {
  conseils: Conseil[]
  demandeBloquee: boolean
  surPage: (cle: string) => void
  surDemander: (question: string) => void
  surIgnorer: (id: string) => void
  enCours: string | null
}) {
  if (conseils.length === 0) return null
  return (
    <section className="monpc-conseils" aria-label="Conseils">
      <h2>Conseils</h2>
      <ul className="monpc-conseils-liste">
        {conseils.map((c) => (
          <li key={c.id} className="monpc-conseil">
            <div className="monpc-conseil-texte">
              <strong>{c.phrase}</strong>
              <span className="monpc-conseil-raison">{c.raison}</span>
            </div>
            <div className="monpc-conseil-actions">
              {c.action === 'page' && c.clePage && (
                <button type="button" className="monpc-bouton" onClick={() => surPage(c.clePage as string)}>
                  {LIBELLES_PAGES[c.clePage] ?? 'Ouvrir'}
                </button>
              )}
              {c.action === 'sam' && c.question && (
                <button
                  type="button"
                  className="monpc-bouton"
                  disabled={demandeBloquee}
                  onClick={() => surDemander(c.question as string)}
                >
                  Demander à SAM
                </button>
              )}
              <button
                type="button"
                className="monpc-bouton monpc-conseil-ignorer"
                disabled={enCours === c.id}
                title="Masquer ce conseil pendant 30 jours"
                onClick={() => surIgnorer(c.id)}
              >
                Ignorer
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

function BilanSemaineBloc({ etat }: { etat: EtatSante }) {
  const bilan = etat.bilan
  if (!bilan) return null
  return (
    <section className="monpc-bilan" aria-label="Bilan de la semaine">
      <h2>Bilan de la semaine</h2>
      {bilan.avertissement && (
        <p className="monpc-note" role="note">{bilan.avertissement}</p>
      )}
      <div className="monpc-bilan-colonnes">
        <div className="monpc-groupe">
          <h3>PC allumé par jour</h3>
          <ul className="monpc-liste">
            {(bilan.jours ?? []).map((j) => (
              <li key={j.date}>
                <span>{jourLisible(`${j.date}T12:00:00`) ?? j.date}</span>
                <span className="monpc-detail-meta"> — {j.releve === false ? 'pas de relevé' : dureeUsageLisible(j.minutes)}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="monpc-groupe">
          <h3>Applications le plus souvent au premier plan</h3>
          {(bilan.applications ?? []).length === 0 ? (
            <p className="monpc-note">Aucune application relevée.</p>
          ) : (
            <ul className="monpc-liste">
              {bilan.applications.map((a) => (
                <li key={a.nom}>
                  <span>{a.nom}</span>
                  <span className="monpc-detail-meta"> — {dureeUsageLisible(a.minutes)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
      <p className="monpc-note">
        Arrêts brutaux : {bilan.arretsBrutaux} · Plantages : {bilan.plantages}.
      </p>
      {(bilan.ameliorations ?? []).length > 0 && (
        <div className="monpc-groupe">
          <h3>Ce qui s'est amélioré</h3>
          <ul className="monpc-liste">
            {bilan.ameliorations.map((p, i) => <li key={i}>{p}</li>)}
          </ul>
        </div>
      )}
      {(bilan.degradations ?? []).length > 0 && (
        <div className="monpc-groupe">
          <h3>Ce qui s'est dégradé</h3>
          <ul className="monpc-liste">
            {bilan.degradations.map((p, i) => <li key={i}>{p}</li>)}
          </ul>
        </div>
      )}
    </section>
  )
}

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
  surOuvrirParametres: () => void
  surIgnorerConseil: (id: string) => Promise<EtatSante | null>
}

export default function MonPC({
  etat,
  demandeBloquee,
  visible = true,
  surVerifier,
  surDemander,
  surOuvrirParametres,
  surIgnorerConseil,
}: MonPCProps) {
  const [ouvertes, setOuvertes] = useState<Set<string>>(new Set())
  const [verificationDemandee, setVerificationDemandee] = useState(false)
  const [avis, setAvis] = useState<string | null>(null)
  const [conseilEnCours, setConseilEnCours] = useState<string | null>(null)
  const titrePage = useRef<HTMLHeadingElement | null>(null)

  // Arrivée sur la page : focus au titre, sans faire défiler (comme
  // Actualités — la position est retrouvée au retour).
  useEffect(() => {
    if (visible) titrePage.current?.focus({ preventScroll: true })
  }, [visible])

  const sections = trierSections(etat.sections ?? [])
  const releve = heureReleve(etat.releveLe)
  const enCours = Boolean(etat.enCours) || verificationDemandee
  const historique = etat.historique ?? []

  function basculer(cle: string) {
    setOuvertes((avant) => {
      const copie = new Set(avant)
      if (copie.has(cle)) copie.delete(cle)
      else copie.add(cle)
      return copie
    })
  }

  function verifier() {
    if (enCours || etat.verrouille) return
    setAvis(null)
    setVerificationDemandee(true)
    surVerifier()
      .then((resultat) => {
        // Anti-spam côté Go : enCours=false au retour = refus (déjà
        // vérifié il y a moins d'une minute), l'heure du relevé n'a
        // pas bougé. On le dit au lieu de laisser un bouton muet.
        if (resultat && !resultat.enCours && !resultat.verrouille) {
          setAvis('Vérification déjà faite il y a moins d’une minute : réessaie dans un instant.')
        }
      })
      .catch(() => setAvis('Vérification impossible pour le moment.'))
      .finally(() => setVerificationDemandee(false))
  }

  function ouvrirPageWindows(cle: string) {
    setAvis(null)
    app
      .MonPCOuvrirPageWindows(cle)
      .then((r) => {
        if (r?.erreur) setAvis(`Page Windows indisponible : ${r.erreur}`)
      })
      .catch(() => setAvis('Page Windows indisponible.'))
  }

  function ignorerConseil(id: string) {
    setAvis(null)
    setConseilEnCours(id)
    surIgnorerConseil(id)
      .catch(() => setAvis('Conseil non ignoré : l’application ne répond pas.'))
      .finally(() => setConseilEnCours(null))
  }

  const boutonDemander = (question: string, libelle = 'Demander à SAM') => (
    <button
      type="button"
      className="monpc-bouton"
      disabled={demandeBloquee}
      title={demandeBloquee ? 'Indisponible pour le moment' : undefined}
      onClick={() => surDemander(question)}
    >
      {libelle}
    </button>
  )

  const lignesHistorique = (
    <ul className="monpc-liste monpc-historique-liste">
      {historique.map((changement, i) => (
        <li key={`${changement.date}-${changement.section}-${i}`}>
          <span>{jourLisible(changement.date) ?? ''}</span>
          <span className="monpc-detail-meta">
            {' — '}{NOMS_SECTIONS[changement.section] ?? changement.section}
            {' : '}{libelleNiveau(changement.de)} → {libelleNiveau(changement.a)}
            {changement.phrase ? ` · ${changement.phrase}` : ''}
          </span>
        </li>
      ))}
    </ul>
  )

  return (
    <div className="monpc-page">
      <div className="monpc-zone">
        <div className="monpc-colonne">
          <header className="monpc-entete">
            <div className="monpc-entete-texte">
              <h1 ref={titrePage} tabIndex={-1} className="monpc-titre-page">
                Mon PC
              </h1>
              <p className="monpc-etat-general" role="status">
                <Pastille niveau={etat.niveau} />
                <span>
                  <strong>{libelleNiveau(etat.niveau)}</strong>
                  {' — '}{etat.phrase}
                </span>
              </p>
              <p className="monpc-releve">
                {etat.enCours
                  ? 'Vérification en cours…'
                  : releve
                    ? `Relevé à ${releve}`
                    : 'Pas encore de relevé'}
              </p>
            </div>
            <span className="monpc-entete-actions">
              <button
                type="button"
                className="monpc-bouton"
                onClick={verifier}
                disabled={enCours || Boolean(etat.verrouille)}
              >
                {enCours ? 'Vérification en cours…' : 'Vérifier maintenant'}
              </button>
              <button
                type="button"
                className="monpc-reglages"
                aria-label="Réglages des alertes Mon PC"
                title="Paramètres > Mon PC"
                onClick={surOuvrirParametres}
              >
                <IconeReglages />
              </button>
            </span>
          </header>

          {/* Lot 16E : le Gardien en haut — pannes graves d'abord,
              réparation seulement sur clic « Appliquer ». */}
          {!etat.verrouille && <BlocGardien visible={visible} />}

          {!etat.verrouille && (
            <Conseils
              conseils={etat.conseils ?? []}
              demandeBloquee={demandeBloquee}
              surPage={ouvrirPageWindows}
              surDemander={surDemander}
              surIgnorer={ignorerConseil}
              enCours={conseilEnCours}
            />
          )}

          <p className="monpc-note">
            Les sections ci-dessous sont en lecture seule : MarexGen regarde
            et explique. Seul le Gardien peut réparer, et seulement quand tu
            cliques sur « Appliquer ». Les autres boutons ouvrent les pages
            de Windows.
          </p>
          {avis && (
            <p className="monpc-avis" role="status">{avis}</p>
          )}

          {etat.verrouille ? (
            <p className="panneau-vide">
              Coffre verrouillé : déverrouille l'application pour voir l'état de ton PC.
            </p>
          ) : (
            <>
              <div className="monpc-actions-globales">
                {boutonDemander(questionGenerale(etat), 'Demander à SAM par quoi commencer')}
              </div>
              <ul className="monpc-sections">
                {sections.map((section) => {
                  const ouverte = ouvertes.has(section.cle)
                  const page = PAGE_WINDOWS_SECTION[section.cle]
                  return (
                    <li key={section.cle} className="monpc-section">
                      <button
                        type="button"
                        className="monpc-ligne"
                        aria-expanded={ouverte}
                        aria-controls={`monpc-detail-${section.cle}`}
                        aria-label={`${section.nom} — ${libelleNiveau(section.niveau)} : ${section.phrase}`}
                        onClick={() => basculer(section.cle)}
                      >
                        <Pastille niveau={section.niveau} />
                        <span className="monpc-ligne-texte">
                          <span className="monpc-ligne-nom">{section.nom}</span>
                          <span className="monpc-ligne-phrase">{section.phrase}</span>
                        </span>
                        <span className={`monpc-etat-ecrit niveau-${section.niveau}`}>
                          {libelleNiveau(section.niveau)}
                        </span>
                        <span className="monpc-chevron" aria-hidden="true">
                          {ouverte ? '▾' : '▸'}
                        </span>
                      </button>
                      {ouverte && (
                        <div
                          id={`monpc-detail-${section.cle}`}
                          className="monpc-detail"
                          role="region"
                          aria-label={`Détail : ${section.nom}`}
                        >
                          <DetailSection section={section} etat={etat} />
                          <div className="monpc-detail-actions">
                            {page && (
                              <button
                                type="button"
                                className="monpc-bouton"
                                onClick={() => ouvrirPageWindows(page.cle)}
                              >
                                {page.libelle}
                              </button>
                            )}
                            {boutonDemander(questionSection(section))}
                          </div>
                        </div>
                      )}
                    </li>
                  )
                })}
              </ul>

              <BilanSemaineBloc etat={etat} />

              <section className="monpc-historique" aria-label="Historique des changements d'état">
                <h2>Historique (30 jours)</h2>
                {historique.length === 0 ? (
                  <p className="monpc-note">Aucun changement d'état ces 30 derniers jours.</p>
                ) : historique.length > 8 ? (
                  <details className="monpc-replie">
                    <summary>Voir les {historique.length} changements</summary>
                    {lignesHistorique}
                  </details>
                ) : (
                  lignesHistorique
                )}
              </section>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
