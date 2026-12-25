// Lot 16A B2 : coloration du code façon VS Code, partout pareil (bloc
// montré, code exécuté déplié, étapes, aperçu de fichier, pendant
// l'écriture). Les couleurs vivent en variables dans theme.css
// (--code-* clair et sombre) ; ce module ne produit que les classes
// hljs-*. Il remplace rehype-highlight (qui embarquait un 2e
// highlight.js via lowlight) par un petit plugin rehype sur le
// highlight.js déjà déclaré, augmenté d'une grammaire « reseau »
// pour les équipements (huawei, cisco…).
import hljs from 'highlight.js/lib/common'
import type { LanguageFn } from 'highlight.js'

export const ALIAS_RESEAU = [
  'huawei', 'vrp', 'cisco', 'ios', 'aruba', 'comware', 'mikrotik', 'fortios',
] as const

const ALIAS = new Set<string>(ALIAS_RESEAU)

// Commandes en tête de ligne (colorées mot-clé) : VRP/Comware, IOS,
// Aruba, MikroTik (après /…), FortiOS.
const COMMANDES = [
  'system-view', 'sysname', 'display', 'show', 'vlan', 'interface',
  'ip', 'ipv6', 'ospf', 'bgp', 'isis', 'rip', 'dhcp', 'acl', 'rule', 'permit',
  'hostname', 'enable', 'configure',
  'conf', 'router', 'network', 'neighbor', 'switchport', 'spanning-tree',
  'port', 'description', 'name', 'quit', 'return', 'save', 'commit', 'set',
  'delete', 'edit', 'next', 'end', 'exit', 'aaa', 'user-interface',
  'local-user', 'snmp-agent', 'stp', 'eth-trunk', 'bridge-aggregation',
  'vrrp', 'track', 'bfd', 'mpls', 'route-policy', 'ip-prefix',
  'traffic-filter', 'firewall', 'zone', 'policy', 'config', 'get',
  'diagnose', 'execute', 'ping', 'traceroute', 'tracert', 'telnet', 'ssh',
  'copy', 'erase', 'reload', 'reboot', 'reset', 'clear', 'debug', 'terminal',
  'clock', 'ntp-service', 'info-center', 'header', 'banner', 'service',
  'password', 'username', 'privilege', 'line', 'console', 'vty', 'bridge',
  'add', 'remove', 'chain', 'action', 'comment', 'log-prefix', 'mode',
  'speed', 'duplex', 'mtu', 'bandwidth', 'peer', 'group', 'domain', 'scheme',
  'radius-server', 'hwtacacs-server', 'nat', 'tunnel', 'gre', 'ipsec', 'ike',
  'traffic', 'classifier', 'behavior', 'qos', 'queue', 'arp', 'mac-address',
  'storm-control', 'dhcp-snooping', 'user-bind', 'ip-source', 'security-policy',
  'address-group', 'service-group', 'schedule', 'log', 'session', 'route',
  'gateway', 'dns', 'pool', 'host', 'range', 'option', 'class', 'prefix-list',
  'community', 'as-path', 'import', 'export', 'filter', 'source', 'destination',
  'protocol', 'virtual-ip', 'preempt', 'discriminator', 'multiplier',
]

// Sous-commandes connues (colorées variable, comme une propriété).
const SOUS_COMMANDES = [
  'address', 'route-static', 'static', 'dynamic', 'trunk', 'access', 'hybrid',
  'link-type', 'allowed', 'untagged', 'tagged', 'default', 'mask', 'subnet',
  'lease', 'binding', 'snooping', 'relay', 'agent', 'level', 'cipher', 'simple',
  'irreversible-cipher', 'service-type', 'terminal', 'http', 'https', 'community',
  'trap', 'tcp', 'udp', 'icmp', 'mac', 'table', 'entry', 'learning', 'limit',
  'maximum', 'broadcast', 'multicast', 'unicast', 'suppression', 'rstp', 'mstp',
  'instance', 'region', 'priority', 'cost', 'pathcost', 'edge', 'bpdu', 'guard',
  'root', 'loop-protection', 'arp-inspection', 'check', 'master', 'backup',
  'session', 'min-rx', 'min-tx', 'detect', 'ldp', 'lsr-id', 'remote-peer',
  'vpn-instance', 'route-distinguisher', 'vpn-target', 'proposal', 'sa',
  'lifetime', 'authentication-method', 'pre-shared-key', 'encryption-algorithm',
  'dh', 'outbound', 'inbound', 'global', 'inside', 'outside', 'source-zone',
  'destination-zone', 'application', 'user', 'device', 'timeout', 'ftp', 'smtp',
  'pop3', 'imap', 'ldap', 'radius', 'hwtacacs', 'accounting', 'authorization',
  'authentication', 'negotiation', 'mdi', 'flow-control', 'jumboframe',
  'port-security', 'sticky', 'violation', 'protect', 'restrict', 'err-disable',
  'voice', 'data', 'native', 'pruning', 'channel-group', 'lacp', 'mode',
  'active', 'passive', 'on', 'off', 'auto', 'full', 'half', 'flow', 'input',
  'output', 'in', 'out', 'both', 'all', 'any', 'eq', 'gt', 'lt', 'neq', 'range',
  'established', 'log', 'remark', 'sequence', 'insert', 'move', 'renumber',
]

// Négations et bascules : rôle « contrôle » (violet VS Code).
const CONTROLE_RESEAU = [
  'undo', 'no', 'not', 'disable', 'disabled', 'shutdown', 'deny', 'drop',
  'reject', 'block', 'disable-learning',
]

const INTERFACE_RE =
  '\\b(?:GigabitEthernet|Ten-?GigabitEthernet|XGigabitEthernet|FortyGigabitEthernet|HundredGigabitEthernet|FastEthernet|Ethernet|Vlan-?if|Vlan|Loop-?Back|Eth-Trunk|Port-channel|Bridge-Aggregation|Tunnel|Serial|Dialer|Virtual-Template|Management|Mgmt|GE|XGE|xe|ge|et|ae|ether|sfp|combo|port|wan|lan|dmz)[-\\w./]*\\d[\\w./-]*'

const grammaireReseau: LanguageFn = () => ({
  name: 'reseau',
  aliases: [...ALIAS_RESEAU],
  case_insensitive: true,
  keywords: {
    $pattern: /[a-z][\w-]*/,
    variable: SOUS_COMMANDES,
    controle: CONTROLE_RESEAU,
    keyword: COMMANDES,
  },
  contains: [
    // Commentaires ! (Cisco/VRP) et # (MikroTik, FortiOS, Aruba).
    { scope: 'comment', begin: /^[ \t]*!/, end: /$/ },
    { scope: 'comment', begin: /(^|\s)#(?=\s|$)/, end: /$/ },
    // Invite <SW1> / [SW1] / Router(config)# en tête de ligne.
    { scope: 'invite', match: /^[ \t]*(?:<[^>\n]{1,40}>|\[[^\]\n]{1,40}\])[ \t]*/ },
    { scope: 'invite', match: /^[ \t]*[A-Za-z][\w.-]*(?:\([\w/-]+\))?[>#](?=[ \t]|[A-Za-z])/ },
    // Chemin MikroTik /ip address, /interface vlan…
    { scope: 'keyword', match: /(^|\s)\/[a-z][\w-]*(?:\/[a-z][\w-]*)*/ },
    { scope: 'string', begin: /"/, end: /"/ },
    { scope: 'string', begin: /'/, end: /'/ },
    // Adresses IP (avec préfixe) et MAC, avant les nombres simples.
    { scope: 'number', match: /\b\d{1,3}(?:\.\d{1,3}){3}(?:\/\d{1,2})?\b/ },
    { scope: 'number', match: /\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b/ },
    { scope: 'number', match: /\b[0-9a-f]{4}(?:\.[0-9a-f]{4}){2}\b/ },
    // Interfaces : GigabitEthernet0/0/1, Vlanif10, Eth-Trunk1, ether1…
    { scope: 'type', match: new RegExp(INTERFACE_RE) },
    // Clé=valeur (MikroTik, FortiOS).
    { scope: 'variable', match: /\b[a-z][\w-]*(?==)/ },
    { scope: 'number', match: /\b\d+(?:\.\d+)?(?:%|kbps|mbps|gbps|ms|s|m|h)?\b/ },
  ],
})

if (!hljs.getLanguage('reseau')) {
  hljs.registerLanguage('reseau', grammaireReseau)
  hljs.registerAliases([...ALIAS_RESEAU], { languageName: 'reseau' })
}

// ── heuristique : un bloc text / sans langage ressemble-t-il à de la
// configuration réseau ? Prudente : au moins 2 lignes reconnues et la
// moitié des lignes non vides ; un bloc d'une seule ligne seulement si
// elle est sans ambiguïté. Le texte ordinaire reste du texte simple.
const LIGNE_RESEAU: RegExp[] = [
  /^[ \t]*!/, // commentaire Cisco/VRP
  /^[ \t]*(?:<[^>\n]+>|\[[^\]\n]+\]|[A-Za-z][\w.-]*(?:\([\w/-]+\))?[>#])[ \t]*\S/, // invite
  /^[ \t]*\/(?:ip|interface|routing|system|user|queue|firewall|ppp|mpls|ipv6)\b/i,
  /^[ \t]*(?:system-view|sysname|display|undo|user-interface|local-user|snmp-agent|switchport|spanning-tree|eth-trunk|bridge-aggregation|route-policy|ip-prefix|traffic-filter|security-policy|dhcp-snooping|stp\s+(?:enable|disable|mode)|port\s+(?:link-type|trunk|access|default)|vlan\s+(?:batch|\d)|interface\s+\S*\d|hostname\s+\S|router\s+(?:ospf|bgp|rip|eigrp|isis)|neighbor\s+\d+\.\d+\.\d+\.\d+|ip\s+(?:address|route|route-static|default-gateway|dhcp|nat|access-list|prefix-list)|ipv6\s+(?:address|route)|acl\s+(?:number|name|\d)|rule\s+\d+\s+(?:permit|deny)|permit\s+(?:ip|tcp|udp|icmp)\b|deny\s+(?:ip|tcp|udp|icmp)\b|ospf\s+\d|bgp\s+\d|dhcp\s+(?:enable|select|server)|config\s+(?:system|firewall|router|vpn|user)|set\s+(?:interface|address|service|policy|zone|system|srcaddr|dstaddr|srcintf|dstintf|action|status|alias|description)\b|edit\s+"|conf(?:igure)?\s+t(?:erminal)?\b|show\s+(?:ip|run|running-config|interface|vlan|version|arp|mac|route|spanning-tree|cdp|lldp|logging|access-lists|startup-config)\b|add\s+(?:address|name|interface|chain|action|comment)=)/i,
  new RegExp(`^[ \\t]*${INTERFACE_RE}[ \\t]*$`, 'i'),
  /^[ \t]*(?:ip\s+)?address[= \t]+\d{1,3}(?:\.\d{1,3}){3}\b/i,
]

export function ressembleReseau(source: string): boolean {
  const lignes = source.split('\n').filter((l) => l.trim())
  if (lignes.length === 0) return false
  const reconnues = lignes.filter((l) => LIGNE_RESEAU.some((re) => re.test(l))).length
  if (lignes.length === 1) return reconnues === 1
  return reconnues >= 2 && reconnues * 2 >= lignes.length
}

// Langage effectif de coloration, ou null = texte simple (jamais coloré).
export function langueEffective(langue: string, source: string): string | null {
  const l = langue.trim().toLowerCase()
  if (ALIAS.has(l) || l === 'reseau') return 'reseau'
  if (l === '' || l === 'text' || l === 'txt' || l === 'plaintext' || l === 'plain') {
    return ressembleReseau(source) ? 'reseau' : null
  }
  return hljs.getLanguage(l) ? l : null
}

export function echapperHtml(texte: string): string {
  return texte
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

// VS Code colore le contrôle de flux en violet, les autres mots-clés en
// bleu ; highlight.js met tout en hljs-keyword. On reclasse les mots de
// contrôle connus (jamais pour la grammaire réseau : ses commandes
// restent bleues, ses négations sont déjà en hljs-controle).
const MOTS_CONTROLE = new Set([
  'if', 'elif', 'else', 'for', 'while', 'do', 'switch', 'case', 'default',
  'return', 'break', 'continue', 'goto', 'try', 'except', 'catch', 'finally',
  'throw', 'throws', 'raise', 'yield', 'await', 'with', 'as', 'pass', 'in',
  'of', 'instanceof', 'typeof', 'delete', 'void', 'is', 'and', 'or', 'not',
  'import', 'from', 'export', 'then', 'fi', 'done', 'esac', 'match', 'when',
  'unless', 'until', 'repeat', 'loop', 'defer', 'go', 'select', 'fallthrough',
])

// HTML coloré, ou null si le bloc doit rester du texte simple.
export function colorerHtml(source: string, langue: string): string | null {
  const effective = langueEffective(langue, source)
  if (!effective) return null
  try {
    let html = hljs.highlight(source, { language: effective, ignoreIllegals: true }).value
    if (effective !== 'reseau') {
      html = html.replace(
        /<span class="hljs-keyword">([A-Za-z]+)<\/span>/g,
        (entier, mot: string) =>
          MOTS_CONTROLE.has(mot.toLowerCase())
            ? `<span class="hljs-controle">${mot}</span>`
            : entier,
      )
    }
    return html
  } catch {
    return null
  }
}

// ── plugin rehype (rendu figé et vivant) ────────────────────────────────────
// Même coloration que colorerHtml, appliquée aux <pre><code> du markdown.
interface NoeudHast {
  type: string
  tagName?: string
  properties?: Record<string, unknown>
  children?: NoeudHast[]
  value?: string
}

function texteHast(noeud: NoeudHast): string {
  if (noeud.type === 'text') return noeud.value ?? ''
  return (noeud.children ?? []).map(texteHast).join('')
}

function decoderEntites(texte: string): string {
  return texte
    .replace(/&#x27;|&#39;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&')
}

// Le HTML de highlight.js ne contient que des <span class="hljs-…">
// imbriqués et du texte échappé : petit parseur dédié, pas de dépendance.
export function htmlVersHast(html: string): NoeudHast[] {
  const racine: NoeudHast = { type: 'root', children: [] }
  const pile: NoeudHast[] = [racine]
  const jetons = /<span class="([^"]+)">|<\/span>|([^<]+)/g
  let m: RegExpExecArray | null
  while ((m = jetons.exec(html)) !== null) {
    const parent = pile[pile.length - 1] as NoeudHast
    if (m[1] !== undefined) {
      const span: NoeudHast = {
        type: 'element',
        tagName: 'span',
        properties: { className: m[1].split(/\s+/) },
        children: [],
      }
      parent.children?.push(span)
      pile.push(span)
    } else if (m[2] !== undefined) {
      parent.children?.push({ type: 'text', value: decoderEntites(m[2]) })
    } else if (pile.length > 1) {
      pile.pop()
    }
  }
  return racine.children ?? []
}

export function rehypeCodeCouleur() {
  return (arbre: NoeudHast) => {
    const visiter = (noeud: NoeudHast, parent: NoeudHast | null) => {
      if (noeud.type === 'element' && noeud.tagName === 'code' &&
          parent?.type === 'element' && parent.tagName === 'pre') {
        const props = (noeud.properties ??= {})
        const classes = Array.isArray(props.className)
          ? (props.className as string[])
          : typeof props.className === 'string'
            ? props.className.split(/\s+/)
            : []
        const langue = /language-([\w-]+)/.exec(classes.join(' '))?.[1] ?? ''
        // Le markdown termine le code par un \n : retiré, le texte du
        // bloc est exactement celui copié (figé comme pendant l'écriture).
        const source = texteHast(noeud).replace(/\n$/, '')
        const effective = langueEffective(langue, source)
        if (!classes.includes('hljs')) classes.unshift('hljs')
        if (effective === 'reseau' && !ALIAS.has(langue.toLowerCase()) &&
            langue.toLowerCase() !== 'reseau') {
          // Heuristique réseau sur un bloc text/sans langage : l'étiquette
          // dit « reseau », la copie reste le texte exact.
          const i = classes.findIndex((c) => c.startsWith('language-'))
          if (i >= 0) classes[i] = 'language-reseau'
          else classes.push('language-reseau')
        }
        props.className = classes
        const html = effective ? colorerHtml(source, langue) : null
        noeud.children = html !== null ? htmlVersHast(html) : [{ type: 'text', value: source }]
        return
      }
      noeud.children?.forEach((enfant) => visiter(enfant, noeud))
    }
    visiter(arbre, null)
  }
}
