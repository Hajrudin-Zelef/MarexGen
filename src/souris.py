"""Souris de SAM : il voit les boutons d'une appli, glisse jusqu'à eux et clique,
sous les yeux de l'utilisateur. Appelé par pc.py (« pc.py souris … »).

    souris demarrer <fenêtre> <but>   accord demandé ; ouvre une prise de 3 min
    souris voir [--cherche MOT]       éléments cliquables, numérotés
    souris cliquer <n|nom> [--double|--droit]
    souris ecrire <texte> [--dans <n|nom>] [--entree]
    souris defiler haut|bas | touche echap|entree
    souris valider <nom exact> [--double]  accord demandé : envoyer, supprimer, payer…
    souris finir <message>

Une prise couvre UNE appli. L'utilisateur garde la main : bouger la souris,
Échap ou Stop l'arrêtent. MarexGen écrit souris-ordre.json, pc.py souris.json :
jamais deux écrivains pour un fichier.
"""

import ctypes
import math
import os
import re
import secrets
import threading
import time

from fichiers import Erreur

DUREE_PRISE = 180
PAUSE_MAX = 60
MAX_ELEMENTS = 120
MAX_SAISIE = 4000
ACTIONS = ("voir", "cliquer", "ecrire", "defiler", "touche", "finir")
AVEC_ACCORD = ("demarrer", "valider")

# Écrire ou cliquer là-dedans, c'est lancer des commandes sans la carte d'accord.
_PROCESSUS_REFUSES = {
    "cmd", "powershell", "powershell_ise", "pwsh", "windowsterminal", "conhost", "openconsole",
    "wsl", "bash", "mintty", "putty", "python", "pythonw", "regedit", "mmc", "taskmgr",
    "searchhost", "searchapp", "startmenuexperiencehost", "shellexperiencehost",
    "consent", "credentialuibroker", "msiexec", "-",
}
_TITRES_REFUSES = re.compile(r"^\s*(?:ex[ée]cuter|run|invite de commandes|command prompt)\b", re.I)
_SENSIBLE = re.compile(
    r"\b(?:envoy\w*|send|publi\w*|post|poster|partag\w*|share|transf[ée]r\w*|forward|"
    r"supprim\w*|delete|remove|retirer|effac\w*|vider|empty|erase|remplac\w*|replace|formater|"
    r"valid\w*|confirm\w*|soumet\w*|submit|sign(?:er|ez)|accept\w*|autoris\w*|allow|"
    r"pa(?:yer|yez|iement|y)|achet\w*|buy|command(?:er|ez)|checkout|order|abonn\w*|subscribe|"
    r"d[ée]sinstall\w*|uninstall|install\w*|r[ée]initialis\w*|reset|d[ée]connect\w*|"
    r"sign out|log ?out|ne pas enregistrer|don.?t save|oui|yes|ok|appliquer|apply|"
    r"r[ée]pondre à tous|appel\w*|call)\b", re.I)
_FICHIER_LANCABLE = re.compile(
    r"\.(?:exe|bat|cmd|com|ps1|psm1|vbs|vbe|js|jse|wsf|msi|msix|appx|reg|scr|lnk|hta|jar|py)\b", re.I)
_RECHERCHE = re.compile(r"\b(?:recherch\w*|search|adresse|address|url|filtr\w*|filter|trouver|find)\b", re.I)


class SourisReprise(Erreur):
    """L'utilisateur a repris la main : la prise est finie."""


def categorie(mots):
    sous = mots[1].lower() if len(mots) > 1 else ""
    return "B" if sous in ACTIONS else "C" if sous in AVEC_ACCORD else None


def refus_appli(titre, processus):
    nom = str(processus or "").lower()
    nom = nom[:-4] if nom.endswith(".exe") else nom
    if nom in _PROCESSUS_REFUSES or _TITRES_REFUSES.search(str(titre or "")):
        return "je ne prends pas la souris dans une console ou un outil système"
    return ""


def raison_accord(element):
    """Pourquoi ce clic veut un accord à part, « » s'il est libre."""
    nom = element.get("nom", "")
    if _FICHIER_LANCABLE.search(nom):
        return "ce fichier lancerait un programme"
    genre = element.get("genre")
    # Un long lien est un titre d'article (« Comment installer… »), pas un ordre.
    if genre not in ("champ", "onglet", "élément") and not (genre == "lien" and len(nom) > 40) \
            and _SENSIBLE.search(nom):
        return "ce bouton engage quelque chose"
    return ""


def trajet(depart, arrivee, cadence=120):
    """Points d'un geste de main : départ et arrivée doux, légère courbe."""
    (x0, y0), (x1, y1) = depart, arrivee
    dx, dy = x1 - x0, y1 - y0
    distance = math.hypot(dx, dy)
    if distance < 2:
        return [(x1, y1)], 0.0
    duree = min(0.85, 0.28 + distance / 2400)
    pas = max(8, int(duree * cadence))
    creux = min(38.0, distance * 0.07) * (1 if dx * dy >= 0 else -1)
    points = []
    for i in range(1, pas + 1):
        t = i / pas
        e = t * t * t * (10 - 15 * t + 6 * t * t)
        c = math.sin(math.pi * e) * creux
        points.append((round(x0 + dx * e - dy / distance * c), round(y0 + dy * e + dx / distance * c)))
    points[-1] = (x1, y1)
    return points, duree


# ── Lecture des éléments (UI Automation) ─────────────────────────────────────
_PS_TETE = r"""
Add-Type -Namespace SG -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[void][SG.U]::SetProcessDPIAware()
Add-Type -AssemblyName UIAutomationClient; Add-Type -AssemblyName UIAutomationTypes; Add-Type -AssemblyName WindowsBase
$AE = [Windows.Automation.AutomationElement]; $CT = [Windows.Automation.ControlType]
"""

SCRIPT_VOIR = _PS_TETE + r"""
$types = $CT::Button, $CT::Hyperlink, $CT::Edit, $CT::CheckBox, $CT::RadioButton, $CT::ComboBox,
  $CT::MenuItem, $CT::TabItem, $CT::ListItem, $CT::TreeItem, $CT::SplitButton, $CT::DataItem, $CT::Document
$conds = New-Object System.Collections.Generic.List[Windows.Automation.Condition]
foreach ($t in $types) { $conds.Add([Windows.Automation.PropertyCondition]::new($AE::ControlTypeProperty, $t)) }
$cond = [Windows.Automation.OrCondition]::new($conds.ToArray())
$cr = New-Object Windows.Automation.CacheRequest
foreach ($p in $AE::NameProperty, $AE::ControlTypeProperty, $AE::BoundingRectangleProperty, $AE::IsEnabledProperty,
  $AE::IsOffscreenProperty, $AE::IsPasswordProperty) { $cr.Add($p) }
$cr.Add([Windows.Automation.ValuePattern]::Pattern)
$cr.Add([Windows.Automation.ValuePattern]::ValueProperty)
$mdp = $false; $out = @(); $adr = @()
for ($essai = 0; $essai -lt 3; $essai++) {
  $out = @(); $adr = @(); $mdp = $false
  foreach ($h in $env:PC_HWNDS.Split(',')) {
    try {
      $e = $AE::FromHandle([IntPtr][long]$h)
      $act = $cr.Activate()
      try { $tous = $e.FindAll([Windows.Automation.TreeScope]::Descendants, $cond) } finally { $act.Dispose() }
      foreach ($x in $tous) {
        $c = $x.Cached
        if ($c.IsPassword) { $mdp = $true; continue }
        $t = $c.ControlType.ProgrammaticName.Replace('ControlType.', '')
        $v = ''
        if ($t -eq 'Edit' -or $t -eq 'Document') {
          $p = $null
          if ($x.TryGetCachedPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$p)) { $v = [string]$p.Cached.Value }
          if ($v) { $adr += $v.Substring(0, [Math]::Min(300, $v.Length)) }
        }
        $r = $c.BoundingRectangle
        if ($c.IsOffscreen -or -not $c.IsEnabled -or $r.IsEmpty -or $r.Width -lt 4 -or $r.Height -lt 4) { continue }
        $n = [string]$c.Name
        if (-not $n -and $t -ne 'Edit' -and $t -ne 'Document') { continue }
        $out += ,@($t, $n.Substring(0, [Math]::Min(90, $n.Length)), [int]$r.X, [int]$r.Y, [int]$r.Width, [int]$r.Height)
        if ($out.Count -ge 600) { break }
      }
    } catch {}
  }
  if ($mdp -or $out.Count -ge 6) { break }
  Start-Sleep -Milliseconds 500
}
[PSCustomObject]@{ motDePasse=$mdp; champs=$adr.Count; adresse=($adr -join "`n"); elements=$out } | ConvertTo-Json -Compress -Depth 4
"""

# Ce qui est VRAIMENT sous la souris, relu pendant le glissement.
SCRIPT_SOUS = _PS_TETE + r"""
$x = $AE::FromPoint((New-Object Windows.Point([double]$env:PC_X, [double]$env:PC_Y)))
$w = [Windows.Automation.TreeWalker]::ControlViewWalker
$noms = @(); $mdp = $false
for ($i = 0; $i -lt 6 -and $null -ne $x; $i++) {
  if ($x.Current.IsPassword) { $mdp = $true }
  $noms += [string]$x.Current.Name; $x = $w.GetParent($x)
}
[PSCustomObject]@{ motDePasse=$mdp; noms=$noms } | ConvertTo-Json -Compress
"""

# L'Explorateur cache souvent l'extension : le vrai chemin dit si c'est un programme.
SCRIPT_CHEMINS = r"""
$out = @()
foreach ($w in (New-Object -ComObject Shell.Application).Windows()) {
  try { if ([long]$w.HWND -eq [long]$env:PC_HWND) {
    foreach ($i in $w.Document.Folder.Items()) { if ($i.Name -eq $env:PC_NOM) { $out += [string]$i.Path + $(if ($i.IsFolder) { '|dossier' } else { '|fichier' }) } }
  } } catch {}
}
[PSCustomObject]@{ chemins=$out } | ConvertTo-Json -Compress
"""

_GENRES = {
    "Button": "bouton", "SplitButton": "bouton", "Hyperlink": "lien", "Edit": "champ", "Document": "champ",
    "CheckBox": "case", "RadioButton": "choix", "ComboBox": "liste", "MenuItem": "menu",
    "TabItem": "onglet", "ListItem": "élément", "TreeItem": "élément", "DataItem": "élément",
}


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16), ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("mouseData", ctypes.c_uint32),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class _UNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("u", _UNION)]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


_VK = {"echap": 0x1B, "entree": 0x0D}


class MainWindows:
    """Gestes bruts sous Windows. Le reste du module ne touche pas à ctypes."""

    def __init__(self, backend):
        self.b = backend
        u = self.u = backend.u
        wt = backend.wt
        # Mêmes coordonnées que l'écran réel, même à 125 % ou sur deux écrans.
        try:
            u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except AttributeError:
            u.SetProcessDPIAware()
        u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        u.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
        u.GetAsyncKeyState.argtypes = [ctypes.c_int]
        u.GetAsyncKeyState.restype = ctypes.c_short
        u.WindowFromPoint.argtypes = [_POINT]
        u.WindowFromPoint.restype = wt.HWND
        u.GetAncestor.argtypes = [wt.HWND, wt.UINT]
        u.GetAncestor.restype = wt.HWND
        u.SendInput.argtypes = [wt.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
        u.SendInput.restype = wt.UINT

    def position(self):
        p = _POINT()
        self.u.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def placer(self, x, y):
        self.u.SetCursorPos(int(x), int(y))

    def echap(self):
        return bool(self.u.GetAsyncKeyState(0x1B) & 0x8000)

    def pid(self, hwnd):
        v = self.b.wt.DWORD(0)
        self.u.GetWindowThreadProcessId(int(hwnd), ctypes.byref(v))
        return int(v.value)

    def sous(self, x, y):
        """(pid, processus) de la fenêtre visible à ce point."""
        h = self.u.WindowFromPoint(_POINT(int(x), int(y)))
        h = self.u.GetAncestor(h, 2) if h else 0
        return (self.pid(h), self.b._processus(h)) if h else (0, "")

    def devant(self):
        h = self.u.GetForegroundWindow()
        return (int(h), self.pid(h)) if h else (0, 0)

    def fenetres(self, pid):
        """Fenêtres visibles de l'appli, celle de devant en premier (dialogues)."""
        return [f for f in self.b._fenetres_brutes() if not f.get("reduite") and self.pid(f["id"]) == pid]

    def activer(self, hwnd):
        hwnd = int(hwnd)
        if self.u.IsIconic(hwnd):
            self.u.ShowWindow(hwnd, 9)
        if self.devant()[0] != hwnd:
            # Windows refuse le premier plan à un programme sans saisie récente :
            # un Alt vide lui en donne une.
            self._envoyer([(1, 0x12, 0, 0), (1, 0x12, 0, 2)])
            self.u.SetForegroundWindow(hwnd)
            time.sleep(0.15)

    def _envoyer(self, touches):
        lot = (_INPUT * len(touches))()
        for i, (genre, a, b, drapeaux) in enumerate(touches):
            lot[i].type = genre
            if genre == 1:
                lot[i].u.ki = _KEYBDINPUT(a, b, drapeaux, 0, 0)
            else:
                lot[i].u.mi = _MOUSEINPUT(0, 0, a & 0xFFFFFFFF, drapeaux, 0, 0)
        if self.u.SendInput(len(touches), lot, ctypes.sizeof(_INPUT)) != len(touches):
            raise Erreur("Windows a refusé le geste (appli lancée en administrateur ?)")

    def bouton(self, droit=False):
        bas, haut = (0x0008, 0x0010) if droit else (0x0002, 0x0004)
        self._envoyer([(0, 0, 0, bas)])
        time.sleep(0.05)
        self._envoyer([(0, 0, 0, haut)])

    def molette(self, crans):
        self._envoyer([(0, 120 * crans, 0, 0x0800)])

    def touche(self, nom):
        self._envoyer([(1, _VK[nom], 0, 0), (1, _VK[nom], 0, 2)])

    def tout_selectionner(self):
        self._envoyer([(1, 0x11, 0, 0), (1, 0x41, 0, 0), (1, 0x41, 0, 2), (1, 0x11, 0, 2)])

    def caractere(self, c):
        if c == "\n":  # Maj+Entrée : à la ligne, sans envoyer un message
            self._envoyer([(1, 0x10, 0, 0), (1, 0x0D, 0, 0), (1, 0x0D, 0, 2), (1, 0x10, 0, 2)])
            return
        brut = c.encode("utf-16-le")
        codes = [int.from_bytes(brut[i:i + 2], "little") for i in range(0, len(brut), 2)]
        self._envoyer([(1, 0, k, 4) for k in codes] + [(1, 0, k, 6) for k in codes])

    def lire(self, hwnds):
        return self.b._powershell(SCRIPT_VOIR, {"PC_HWNDS": ",".join(map(str, hwnds))}, timeout=30)

    def chemins(self, hwnd, nom):
        res = self.b._powershell(SCRIPT_CHEMINS, {"PC_HWND": int(hwnd), "PC_NOM": nom}, timeout=15)
        lus = res.get("chemins") if isinstance(res, dict) else None
        return [lus] if isinstance(lus, str) else lus or []

    def relire(self, x, y):
        return self.b._powershell(SCRIPT_SOUS, {"PC_X": int(x), "PC_Y": int(y)}, timeout=10)


class Souris:
    def __init__(self, backend, noyau, main=None):
        self.b, self.n = backend, noyau
        self.m = main or MainWindows(backend)
        dossier = noyau.dossier_pc()
        self.f_etat = os.path.join(dossier, "souris.json")
        self.f_ordre = os.path.join(dossier, "souris-ordre.json")
        self.f_vue = os.path.join(dossier, "souris-vue.json")
        self.s = noyau._lire_json(self.f_etat, {}) or {}

    # ── état partagé avec la petite fenêtre ──
    def _noter(self, **champs):
        self.s.update(champs)
        self.n._ecrire_atomique(self.f_etat, self.s)

    def dire(self, texte, cible=None):
        self._noter(etape=texte[:200], cible=cible)

    def _fermer(self, texte):
        self._noter(actif=False, etape=texte[:400], cible=None)

    def _ordre(self):
        o = self.n._lire_json(self.f_ordre, {}) or {}
        return o if o.get("prise") == self.s.get("prise") else {}

    def _exiger_prise(self, accord=False):
        if not self.s.get("actif"):
            raise Erreur("souris non prise : commence par « souris demarrer <fenêtre> <but> »")
        if accord and time.time() < self.s.get("fin", 0) + 180:
            # Il vient d'accepter : le temps passé à lire la carte ne compte pas.
            self.s["fin"] = max(self.s["fin"], time.time() + 60)
        if time.time() > self.s.get("fin", 0):
            self._fermer("Temps écoulé")
            raise Erreur("les 3 minutes sont passées : redemande avec « souris demarrer »")

    def _attendre_utilisateur(self):
        """Stop, pause pendant qu'il écrit, message, souris en mouvement.
        Rend son message s'il en a laissé un : l'action n'est alors pas faite."""
        debut = time.time()
        while True:
            o = self._ordre()
            if o.get("stop") or self.m.echap():
                self._reprise()
            message, numero = str(o.get("message") or "").strip(), int(o.get("numero") or 0)
            if message and numero > int(self.s.get("lu") or 0):
                self._noter(lu=numero, etape="J'ai lu ton message", fin=self.s["fin"] + time.time() - debut)
                return self.n._masquer(message)[:2000]
            if not o.get("pause") or time.time() - debut > PAUSE_MAX:
                break
            time.sleep(0.15)
        self._attendre_calme(debut)
        self.s["fin"] += time.time() - debut
        return ""

    def _attendre_calme(self, debut):
        """Il bouge la souris entre deux gestes : on attend qu'il ait fini."""
        avant, calme = self.m.position(), time.time()
        while time.time() - calme < 0.25:
            time.sleep(0.05)
            ici = self.m.position()
            if ici != avant:
                avant, calme = ici, time.time()
            if time.time() - debut > PAUSE_MAX + 20:
                self._reprise()

    def _reprise(self):
        self._fermer("Je te rends la souris")
        raise SourisReprise("l'utilisateur a repris la main : arrête-toi et demande-lui la suite")

    # ── fenêtre ──
    def _verifier_fenetres(self):
        """Celle de devant seulement : une boîte de dialogue, ou l'appli."""
        fen = self.m.fenetres(self.s["pid"])[:1]
        if not fen:
            self._fermer("La fenêtre est fermée")
            raise Erreur("la fenêtre est fermée")
        for f in fen:
            refus = self.n.fenetre_interdite(f["titre"], f["processus"]) or refus_appli(f["titre"], f["processus"])
            if refus:
                self._fermer("Je m'arrête ici : page protégée")
                raise Erreur(refus)
        return fen

    def _lire(self, fen):
        res = self.m.lire([f["id"] for f in fen])
        if not isinstance(res, dict):
            raise Erreur("lecture des boutons impossible dans cette appli")
        navigateur = self.n._nom_processus(fen[0]["processus"]) in self.n.NAVIGATEURS
        if navigateur and not res.get("champs"):
            raise Erreur("adresse de la page illisible : refus par prudence")
        if self.n._domaine_interdit(res.get("adresse")):
            self._fermer("Je m'arrête ici : page protégée")
            raise Erreur("page interdite (site bancaire ou paiement)")
        if res.get("motDePasse"):
            self._fermer("À toi : il y a un mot de passe à taper")
            raise Erreur("champ mot de passe : c'est à l'utilisateur de le remplir")
        vus, elements = set(), []
        for brut in res.get("elements") or []:
            if not isinstance(brut, list) or len(brut) != 6:
                continue
            t, nom, x, y, l, h = brut
            nom = " ".join(str(nom or "").split())
            if (nom, x, y) in vus:
                continue
            vus.add((nom, x, y))
            if t == "Document" and navigateur:
                continue  # la page elle-même, pas un champ
            elements.append({"n": len(elements) + 1, "genre": _GENRES.get(t, "élément"), "nom": nom,
                             "r": [int(x), int(y), int(l), int(h)]})
        self.n._ecrire_atomique(self.f_vue, {"prise": self.s["prise"], "elements": elements})
        return elements

    def _montrer(self, elements, cherche=""):
        c = cherche.casefold()
        choix = [e for e in elements if c in e["nom"].casefold()] if c else elements
        lignes = [f'{e["n"]} {e["genre"]} : {self.n._masquer(e["nom"]) or "(sans nom)"}'
                  + (" [accord : souris valider]" if raison_accord(e) else "") for e in choix[:MAX_ELEMENTS]]
        out = {"elements": lignes, "reste": int(max(0, self.s["fin"] - time.time()))}
        if len(choix) > MAX_ELEMENTS:
            out["autres"] = len(choix) - MAX_ELEMENTS
        return out

    def _trouver(self, cible, exact=False):
        vue = self.n._lire_json(self.f_vue, {}) or {}
        elements = vue.get("elements") if vue.get("prise") == self.s.get("prise") else None
        if not elements:
            raise Erreur("fais d'abord « souris voir »")
        if cible.isdigit() and not exact:
            e = next((e for e in elements if e["n"] == int(cible)), None)
            if e:
                return e
        c = cible.casefold().strip()
        trouves = [e for e in elements if e["nom"].casefold() == c]
        if not trouves and not exact:
            trouves = [e for e in elements if c and c in e["nom"].casefold()]
        if not trouves:
            raise Erreur("élément introuvable : refais « souris voir »")
        if len(trouves) > 1 and not exact:
            raise Erreur("plusieurs éléments : donne le numéro (" +
                         ", ".join(str(e["n"]) for e in trouves[:8]) + ")")
        if len(trouves) > 1:
            raise Erreur("plusieurs boutons portent ce nom : laisse l'utilisateur cliquer")
        return trouves[0]

    # ── gestes ──
    def _aller(self, x, y):
        points, duree = trajet(self.m.position(), (x, y))
        debut = time.perf_counter()
        for i, (px, py) in enumerate(points):
            self.m.placer(px, py)
            attente = debut + duree * (i + 1) / len(points) - time.perf_counter()
            if attente > 0:
                time.sleep(attente)
            ici = self.m.position()
            if math.hypot(ici[0] - px, ici[1] - py) > 14 or self.m.echap():
                self._reprise()

    def _pointer(self, e):
        """Va sur l'élément et prouve qu'il est toujours là avant tout clic."""
        x, y, l, h = e["r"]
        px, py = x + min(l // 2, 260), y + h // 2
        # La petite fenêtre se pousse si elle couvre la cible.
        for _ in range(12):
            pid, proc = self.m.sous(px, py)
            if "marexgen" not in proc.lower():
                break
            time.sleep(0.1)
        if pid != self.s["pid"]:
            self.m.activer(self.m.fenetres(self.s["pid"])[0]["id"])
            pid, proc = self.m.sous(px, py)
            if pid != self.s["pid"]:
                raise Erreur("une autre fenêtre couvre cet endroit")
        lu = {}

        def relire():
            try:
                lu.update(self.m.relire(px, py) or {})
            except Exception:
                pass
        fil = threading.Thread(target=relire, daemon=True)
        fil.start()
        self._aller(px, py)
        fil.join(10)
        noms = lu.get("noms") or []
        noms = [noms] if isinstance(noms, str) else noms
        if lu.get("motDePasse"):
            raise Erreur("champ mot de passe : c'est à l'utilisateur de le remplir")
        if not noms or (e["nom"] and not any(" ".join(str(n).split())[:90] == e["nom"] for n in noms)):
            raise Erreur("l'écran a changé : refais « souris voir »")
        if self._ordre().get("stop") or self.m.echap() or self.m.sous(px, py)[0] != self.s["pid"]:
            self._reprise()

    def _apres(self, attente=0.45):
        """Nouvelle vue dans la même réponse : un aller-retour de moins."""
        time.sleep(attente)
        return self._montrer(self._lire(self._verifier_fenetres()))

    def _cliquer(self, e, double=False, droit=False):
        self.dire(f'Je clique sur « {e["nom"] or "le champ"} »', [e["r"][0] + min(e["r"][2] // 2, 260),
                                                                e["r"][1] + e["r"][3] // 2])
        self._pointer(e)
        self._noter(champ=e["genre"] in ("champ", "liste") and not droit, entree_libre=False)
        self.m.bouton(droit)
        if double:
            time.sleep(0.06)
            self.m.bouton()

    def _verifier_fichier(self, hwnd, nom):
        chemins = self.m.chemins(hwnd, nom)
        if not chemins or any(c.endswith("|fichier") and _FICHIER_LANCABLE.search(c.rsplit("|", 1)[0])
                              for c in chemins):
            raise Erreur(f'ce fichier peut lancer un programme : « souris valider "{nom}" --double »')

    def _clavier_ici(self):
        if self.m.devant()[1] != self.s["pid"]:
            raise Erreur("l'appli n'est plus devant : rien n'a été écrit")

    # ── commandes ──
    def demarrer(self, args):
        if len(args) != 2:
            raise Erreur("souris demarrer <fenêtre> <but>")
        but = self.n._valider_texte(args[1], 200)
        f = self.b.fenetre_cible(self.n._valider_nom(args[0], "fenêtre"))
        refus = self.b.fenetre_est_interdite(f) or refus_appli(f["titre"], f["processus"])
        if refus:
            raise Erreur(refus)
        self.s = {"prise": secrets.token_hex(8), "actif": True, "pid": self.m.pid(f["id"]), "but": but,
                  "fenetre": f["titre"][:80], "fin": time.time() + DUREE_PRISE, "lu": 0, "cible": None}
        self.dire(but)
        self.m.activer(f["id"])
        return dict(self._montrer(self._lire(self._verifier_fenetres())), fenetre=f["titre"][:80])

    def executer(self, args):
        sous, reste = args[0].lower(), args[1:]
        if sous == "demarrer":
            return self.demarrer(reste)
        self._exiger_prise(sous == "valider")
        if sous == "finir":
            self._fermer(" ".join(reste).strip() or "C'est fini")
            return {"fini": True}
        message = self._attendre_utilisateur()
        if message:
            return {"fait": False, "message_utilisateur": message,
                    "consigne": "il vient d'écrire ça : adapte-toi, puis continue ou finis"}
        fen = self._verifier_fenetres()
        if sous == "voir":
            if reste and (len(reste) != 2 or reste[0] != "--cherche"):
                raise Erreur("souris voir [--cherche MOT]")
            self.dire("Je regarde l'écran")
            return self._montrer(self._lire(fen), reste[1] if reste else "")
        if sous == "cliquer":
            options = {a for a in reste if a in ("--double", "--droit")}
            noms = [a for a in reste if a not in options]
            if len(noms) != 1 or len(options) > 1:
                raise Erreur("souris cliquer <n|nom> [--double|--droit]")
            e = self._trouver(noms[0])
            raison = raison_accord(e)
            if raison and "--droit" not in options:
                raise Erreur(f'{raison} : utilise « souris valider "{e["nom"]}" »')
            if "--double" in options and self.n._nom_processus(fen[0]["processus"]) == "explorer":
                self._verifier_fichier(fen[0]["id"], e["nom"])
            self._cliquer(e, "--double" in options, "--droit" in options)
            return self._apres()
        if sous == "valider":
            noms = [a for a in reste if a != "--double"]
            if len(noms) != 1:
                raise Erreur("souris valider <nom exact> [--double]")
            self._cliquer(self._trouver(noms[0], exact=True), "--double" in reste)
            return self._apres(0.8)
        if sous == "ecrire":
            return self._ecrire(reste, fen)
        if sous == "defiler":
            if len(reste) != 1 or reste[0] not in ("haut", "bas"):
                raise Erreur("souris defiler haut|bas")
            self.dire("Je fais défiler la page")
            if self.m.sous(*self.m.position())[0] != self.s["pid"]:
                raise Erreur("place d'abord la souris dans l'appli (clique un élément)")
            for _ in range(6):
                self.m.molette(1 if reste[0] == "haut" else -1)
                time.sleep(0.05)
            return self._apres(0.3)
        if sous == "touche":
            if len(reste) != 1 or reste[0] not in _VK:
                raise Erreur("souris touche echap|entree")
            if reste[0] == "entree" and not self.s.get("entree_libre"):
                raise Erreur("Entrée peut envoyer ou valider : clique le bouton, ou « souris valider »")
            self._clavier_ici()
            self.m.touche(reste[0])
            return self._apres()
        raise Erreur("commande souris inconnue")

    def _ecrire(self, reste, fen):
        texte, dans, entree, i = None, None, False, 0
        while i < len(reste):
            if reste[i] == "--dans" and i + 1 < len(reste):
                dans, i = reste[i + 1], i + 2
            elif reste[i] == "--entree":
                entree, i = True, i + 1
            elif texte is None:
                texte, i = reste[i], i + 1
            else:
                raise Erreur("souris ecrire <texte> [--dans <n|nom>] [--entree]")
        texte = self.n._valider_texte(texte or "", MAX_SAISIE).replace("\r\n", "\n").replace("\r", "\n")
        if any(ord(c) < 32 and c != "\n" for c in texte):
            raise Erreur("caractère invisible refusé")
        if dans is not None:
            e = self._trouver(dans)
            if e["genre"] not in ("champ", "liste"):
                raise Erreur("ce n'est pas un champ où écrire")
            libre = bool(_RECHERCHE.search(e["nom"]))
            if self.n._nom_processus(fen[0]["processus"]) == "explorer" and re.search(r"adress|address", e["nom"], re.I):
                raise Erreur("la barre d'adresse de l'Explorateur peut lancer un programme : ouvre le dossier autrement")
            if entree and not libre:
                raise Erreur("Entrée peut envoyer ou valider : écris sans --entree, puis « souris valider »")
            self._cliquer(e)
            self._noter(entree_libre=libre)
            time.sleep(0.12)
            if libre:
                self.m.tout_selectionner()
        elif not self.s.get("champ"):
            raise Erreur("dis où écrire : --dans <n|nom>")
        elif entree and not self.s.get("entree_libre"):
            raise Erreur("Entrée peut envoyer ou valider : écris sans --entree, puis « souris valider »")
        self._clavier_ici()
        self.dire("J'écris le texte")
        pause = min(0.018, 3.0 / len(texte))
        for k, c in enumerate(texte):
            if k % 8 == 0:
                if self.m.echap() or self._ordre().get("stop"):
                    self._reprise()
                self._clavier_ici()
            self.m.caractere(c)
            time.sleep(pause)
        if entree:
            self._clavier_ici()
            self.m.touche("entree")
        return self._apres(0.9 if entree else 0.2)


def executer(args, backend, noyau, main=None):
    if not args:
        raise Erreur("commande souris manquante")
    if main is None and os.name != "nt":
        raise Erreur("souris disponible sous Windows seulement")
    return Souris(backend, noyau, main).executer(args)
