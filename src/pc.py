"""Lot 16d : outil pc.py — commander le PC, uniquement sur demande explicite.

    python pc.py son volume|plus|moins|muet|app|sorties|sortie ...
    python pc.py ecran luminosite|theme|nuit ...
    python pc.py fenetres lister|devant|reduire-tout|cote-a-cote ...
    python pc.py lancer <nom> | capture [--fenetre <id|nom>] | copier <texte>
    python pc.py minuteur <quand> <texte> | verrouiller | remettre | annuler [id]
    python pc.py diagnostic
    python pc.py fermer <id|nom> [--forcer] | veille | arreter <delai> | redemarrer <delai>
    python pc.py wifi|bluetooth|avion on|off | processeur <50-100> | economie on|off
    python pc.py souris demarrer|voir|cliquer|ecrire|defiler|touche|valider|finir (souris.py)
    python pc.py lire-presse-papiers | lire-fenetre [--fenetre <id|nom>] [--debut N]

Une ligne JSON sur stdout (UTF-8), erreurs courtes en français. Aucune valeur
venue de SAM n'est collée dans un script ou une commande : elle passe par des
arguments validés ou des variables d'environnement fixes.
"""

import argparse
import ctypes
import json
import os
import re
import secrets
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import rappels
import souris
from fichiers import Erreur
try:
    import bridge_securite
    _masquer = bridge_securite.masquer
except Exception:  # pragma: no cover
    def _masquer(texte):
        return texte

MAX_TEXTE = 5500
MAX_FENETRES = 2000       # parcours de fenêtres : jamais sans borne
MAX_SESSIONS = 256
TITRE_PROTEGE = "(fenêtre protégée)"
CAPTURES_JOURS = 30
_BANQUES_INTERDITES = (
    r"société générale|societe generale|sgci|sgbci|bicici|nsia|coris|ecobank|boa|"
    r"bank of africa|sib|bni|bridge bank|uba|orabank|banque atlantique|"
    r"versus bank|moov money|djamo"
)
FORBIDDEN_WINDOW = re.compile(
    r"\b(?:keepass|bitwarden|1password|dashlane|lastpass|keeper|roboform|nordpass)\b|"
    r"\bproton\s*pass\b|\bgestionnaire\s+de\s+mots(?:\s+de\s+passe)?\b|"
    r"\bpassword\s+manager\b|"
    r"\b(?:banque|bank|paypal|stripe|wise|visa|mastercard|paiement|payment|checkout|wave)\b|"
    r"\borange\s*money\b|\bmtn\s*momo\b|"
    r"\bimp[oô]ts?\b|\btax(?:e|es)?\b|"
    r"\binprivate\b|\bincognito\b|\bnavigation\s+priv[ée]e\b|\bprivate\s+browsing\b|"
    r"\b(?:" + _BANQUES_INTERDITES + r")\b",
    re.IGNORECASE,
)
FORBIDDEN_PROCESS = re.compile(
    r"\b(?:keepass|bitwarden|1password|dashlane|lastpass|keeper|roboform|nordpass|"
    r"marexgen|bank|banque|paypal|stripe|wise)(?:\.exe)?\b|"
    r"\b(?:" + _BANQUES_INTERDITES + r")(?:\.exe)?\b",
    re.IGNORECASE,
)
DOMAINES_INTERDITS = (
    "sgci.ci", "sgbci.ci", "bicici.ci", "nsia.com", "nsia.net", "ecobank.com",
    "ecobank.net", "coris.com", "coris.net", "moovmoney.com", "djamo.com",
    "paypal.com", "paypal.me", "stripe.com", "wise.com", "societegenerale.com",
    "orangemoney.com", "orange.money", "labank.com",
)
NAVIGATEURS = {"chrome", "msedge", "firefox", "brave", "opera"}


def _nom_processus(proc):
    p = str(proc or "").strip().lower()
    return p[:-4] if p.endswith(".exe") else p


def est_bloc_notes(nom):
    """Le Bloc-notes de Windows, dans les deux langues ; jamais Notepad++."""
    mots = re.sub(r"[\s_-]+", " ", _nom_processus(nom))
    mots = re.sub(r"^(?:le )|(?: de)?(?: microsoft| windows)$", "", mots)
    return mots in ("notepad", "bloc notes", "bloc note", "blocnotes", "blocnote")


def _domaine_interdit(texte):
    if not texte:
        return False
    for m in re.finditer(r"(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)",
                         str(texte), re.I):
        hote = m.group(1).lower().rstrip(".")
        for d in DOMAINES_INTERDITS:
            if hote == d or hote.endswith("." + d):
                return True
    return False


PROCESSUS_WINDOWS = {
    "system", "system idle process", "smss.exe", "csrss.exe", "wininit.exe",
    "services.exe", "lsass.exe", "winlogon.exe", "explorer.exe", "svchost.exe",
    "dwm.exe", "fontdrvhost.exe", "msmpeng.exe", "mssense.exe", "securityhealthservice.exe",
    "nissrv.exe", "widgets.exe", "searchhost.exe", "sihost.exe", "taskhostw.exe",
    "ctfmon.exe", "spoolsv.exe", "audiodg.exe", "conhost.exe", "registry",
    "memory compression", "secure system", "antimalware service executable",
}

COMMANDES_B = {
    ("son", "volume"), ("son", "plus"), ("son", "moins"), ("son", "muet"),
    ("son", "app"), ("son", "sorties"), ("son", "sortie"), ("ecran", "luminosite"), ("ecran", "theme"),
    ("ecran", "nuit"), ("fenetres", "lister"), ("fenetres", "devant"),
    ("fenetres", "reduire-tout"), ("fenetres", "cote-a-cote"), ("lancer",),
    ("capture",), ("copier",), ("minuteur",), ("verrouiller",), ("diagnostic",),
    ("remettre",), ("annuler",),
}
COMMANDES_C = {
    ("fermer",), ("veille",), ("arreter",), ("redemarrer",), ("wifi",),
    ("bluetooth",), ("avion",), ("processeur",), ("economie",),
    ("lire-presse-papiers",), ("lire-fenetre",),
}
PLAN_TYPES = {"arret", "redemarrage", "wifi_on", "bluetooth_on"}
SCHEME_MAX = "a1841308-3541-4fab-bc81-f71556f20b4a"
SCHEME_MIN = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
SCHEME_BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
_GUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


class ErreurPC(Erreur):
    pass


class ChoixFenetres(Exception):
    def __init__(self, choix):
        super().__init__("plusieurs fenêtres correspondent")
        self.choix = choix


class _RECT32(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int32), ("top", ctypes.c_int32),
                ("right", ctypes.c_int32), ("bottom", ctypes.c_int32)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("rcMonitor", _RECT32),
                ("rcWork", _RECT32), ("dwFlags", ctypes.c_uint32)]


def dossier_pc(dossier=None):
    if dossier:
        return os.path.abspath(str(dossier))
    base = os.environ.get("MAREXGEN_APP", "").strip() or "data"
    return os.path.abspath(os.path.join(base, "pc"))


def _ecrire_atomique(chemin, donnees):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    tmp = f"{chemin}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, chemin)


def _lire_json(chemin, defaut):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defaut


class EtatJour:
    """Anciennes valeurs des réglages du jour pour « remets comme avant »."""
    def __init__(self, dossier=None, maintenant=None):
        self.chemin = os.path.join(dossier_pc(dossier), "etat.json")
        self.jour = (maintenant or datetime.now()).strftime("%Y-%m-%d")

    def _lire(self):
        d = _lire_json(self.chemin, {})
        if not isinstance(d, dict) or d.get("jour") != self.jour or not isinstance(d.get("reglages"), dict):
            return {"jour": self.jour, "reglages": {}}
        return d

    def avant(self, cle, valeur):
        d = self._lire()
        if cle not in d["reglages"]:
            d["reglages"][cle] = valeur
            _ecrire_atomique(self.chemin, d)

    def ancienne(self, cle):
        return self._lire()["reglages"].get(cle)

    def toutes(self):
        return self._lire()["reglages"]

    def effacer(self):
        _ecrire_atomique(self.chemin, {"jour": self.jour, "reglages": {}})


def _valider_nom(valeur, quoi="nom"):
    if not isinstance(valeur, str):
        raise ErreurPC(f"{quoi} invalide")
    v = valeur.strip()
    if not v or len(v) > 200 or any(ord(c) < 32 for c in v):
        raise ErreurPC(f"{quoi} invalide")
    return v


def _valider_int(valeur, mini, maxi, quoi):
    if isinstance(valeur, bool):
        raise ErreurPC(f"{quoi} invalide")
    try:
        n = int(str(valeur), 10)
    except (TypeError, ValueError):
        raise ErreurPC(f"{quoi} invalide")
    if n < mini or n > maxi:
        raise ErreurPC(f"{quoi} hors limites ({mini} à {maxi})")
    return n


def parser_delai(texte):
    """« 10m », « 90s », « 2h » → secondes ; bornes 2 min à 24 h."""
    m = re.fullmatch(r"\s*(\d+)\s*([smh])\s*", str(texte or ""), re.I)
    if not m:
        raise ErreurPC("délai invalide (ex. 10m, 2h)")
    secondes = int(m.group(1)) * {"s": 1, "m": 60, "h": 3600}[m.group(2).lower()]
    if secondes < 120 or secondes > 86400:
        raise ErreurPC("délai entre 2 minutes et 24 heures")
    return secondes


def _iso_futur(dt):
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _lire_plans(dossier):
    liste = _lire_json(os.path.join(dossier_pc(dossier), "plans.json"), [])
    return liste if isinstance(liste, list) else []


def annuler_plans_pour_type(types, dossier=None):
    chemin = os.path.join(dossier_pc(dossier), "plans.json")
    with rappels.verrou_fichier(chemin):
        plans = _lire_plans(dossier)
        retires = [p for p in plans if isinstance(p, dict) and p.get("type") in types]
        gardes = [p for p in plans if not (isinstance(p, dict) and p.get("type") in types)]
        _ecrire_atomique(chemin, gardes)
        return retires


def _accuses(dossier):
    d = _lire_json(os.path.join(dossier_pc(dossier), "accuses.json"), {})
    return d if isinstance(d, dict) else {}


def ecrire_plan(type_plan, quand, dossier=None, maintenant=None, attendre=3.0):
    """Écrit un plan validé, attend l'accusé de réception de MarexGen (3 s)."""
    if type_plan not in PLAN_TYPES:
        raise ErreurPC("type de plan refusé")
    maintenant = maintenant or datetime.now().astimezone()
    if isinstance(quand, datetime):
        dt = quand
    else:
        try:
            dt = datetime.fromisoformat(str(quand))
        except ValueError:
            raise ErreurPC("date du plan invalide")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=maintenant.tzinfo)
    dt = dt.astimezone(timezone.utc)
    maintenant = maintenant.astimezone(timezone.utc)
    delta = (dt - maintenant).total_seconds()
    if type_plan in ("arret", "redemarrage"):
        if delta < 120 or delta > 86400:
            raise ErreurPC("arrêt ou redémarrage entre 2 minutes et 24 heures")
        for p in _lire_plans(dossier):
            if isinstance(p, dict) and p.get("type") in ("arret", "redemarrage"):
                raise ErreurPC("un arrêt ou redémarrage est déjà programmé")
    elif type_plan in ("wifi_on", "bluetooth_on"):
        if delta < 0 or delta > 86400:
            raise ErreurPC("retour automatique hors limites")
    plan = {
        "id": secrets.token_hex(8), "type": type_plan,
        "quand": _iso_futur(dt), "cree": _iso_futur(maintenant),
    }
    chemin = os.path.join(dossier_pc(dossier), "plans.json")
    with rappels.verrou_fichier(chemin):
        plans = _lire_plans(dossier)
        if type_plan in ("arret", "redemarrage") and any(isinstance(p, dict) and p.get("type") in ("arret", "redemarrage") for p in plans):
            raise ErreurPC("un arrêt ou redémarrage est déjà programmé")
        plans.append(plan)
        _ecrire_atomique(chemin, plans)
    fin = time.monotonic() + max(0.0, float(attendre))
    while time.monotonic() < fin:
        if plan["id"] in _accuses(dossier):
            return plan
        time.sleep(0.05)
    # Pas d'accusé : on retire notre plan, rien n'est programmé.
    with rappels.verrou_fichier(chemin):
        restants = [p for p in _lire_plans(dossier) if not (isinstance(p, dict) and p.get("id") == plan["id"])]
        _ecrire_atomique(chemin, restants)
    raise ErreurPC("MarexGen n'a pas accusé réception : rien n'est programmé")


def annuler_plans(dossier=None, identifiant=None):
    chemin = os.path.join(dossier_pc(dossier), "plans.json")
    with rappels.verrou_fichier(chemin):
        plans = _lire_plans(dossier)
        gardes, retires = [], []
        for p in plans:
            if not isinstance(p, dict):
                continue
            if identifiant is None or p.get("id") == identifiant:
                retires.append(p)
            else:
                gardes.append(p)
        if identifiant is not None and not retires:
            raise ErreurPC("plan introuvable")
        _ecrire_atomique(chemin, gardes)
    return retires


def _resultat(avant=None, apres=None, verifie=None, message="", **extra):
    obj = {}
    if avant is not None:
        obj["avant"] = avant
    if apres is not None:
        obj["apres"] = apres
    if verifie is not None:
        obj["verifie"] = bool(verifie)
    if message:
        obj["message"] = message
    obj.update(extra)
    return obj


def _relire(lecteur, cle):
    try:
        return lecteur()
    except Exception:
        return None


def _regler(etat, cle, setter, lecteur, valeur, conforme=None):
    avant = _relire(lecteur, cle)
    if etat is not None and avant is not None:
        etat.avant(cle, avant)
    try:
        setter(valeur)
    except Exception as e:
        raise ErreurPC(str(e) or "action refusée")
    apres = _relire(lecteur, cle)
    if apres is None:
        return _resultat(avant=avant if avant is not None else "inconnu", verifie=False,
                         message="demandé, mais je n'ai pas pu vérifier")
    ok = conforme(apres, valeur) if conforme else (apres == valeur)
    if not ok:
        return _resultat(avant=avant if avant is not None else "inconnu", apres=apres,
                         verifie=False, message=f"Windows a gardé {apres}")
    return _resultat(avant=avant if avant is not None else "inconnu", apres=apres, verifie=True)


def _etat_radio(backend, genre):
    res = backend.radio(genre)
    if isinstance(res, dict):
        return res.get("etat")
    return res


def _regler_radio(backend, genre, voulu):
    return _regler(None, f"radio_{genre}",
                   lambda etat: backend.radio(genre, etat),
                   lambda: _etat_radio(backend, genre), voulu,
                   conforme=lambda a, v: a == v)


def fenetre_interdite(titre, processus="", adresse=None):
    t, p = str(titre or ""), str(processus or "")
    if _domaine_interdit(adresse):
        return "fenêtre interdite (site bancaire ou paiement)"
    if FORBIDDEN_WINDOW.search(t) or FORBIDDEN_PROCESS.search(p):
        return "fenêtre interdite (mot de passe, banque, paiement, navigation privée ou MarexGen)"
    if not t.strip():
        return "fenêtre sans titre : refus par prudence"
    return ""


def _valider_texte(valeur, maxi=50000):
    if not isinstance(valeur, str) or not valeur.strip():
        raise ErreurPC("texte vide")
    if len(valeur) > maxi:
        raise ErreurPC(f"texte trop long ({maxi} caractères max)")
    return valeur


# ── Backend Windows (ctypes déclarés : argtypes et restype partout) ───────────
class Backend:
    """Backend réel ; chaque méthode échoue proprement hors Windows."""
    def __init__(self):
        self.win = os.name == "nt"

    def _non(self, quoi="action"):
        raise ErreurPC(f"{quoi} indisponible sur ce système")

    def volume(self): self._non("volume")
    def regler_volume(self, v): self._non("volume")
    def muet(self, etat=None): self._non("muet")
    def volume_app(self, nom, valeur=None): self._non("volume application")
    def sorties_audio(self): self._non("sorties audio")
    def sortie_audio(self, sortie=None): self._non("sortie audio")
    def luminosite(self): self._non("luminosité")
    def regler_luminosite(self, v): self._non("luminosité")
    def theme(self, valeur): self._non("thème")
    def ouvrir_settings(self, uri): self._non("page Windows")
    def fenetres(self): self._non("fenêtres")
    def fenetres_visibles(self):
        return [f for f in self.fenetres() if not f.get("reduite")]
    def fenetre_est_interdite(self, f):
        return fenetre_interdite(f.get("titre", ""), f.get("processus", ""))
    def activer_fenetre(self, cible): self._non("fenêtre")
    def reduire_tout(self): self._non("fenêtres")
    def cote_a_cote(self, a, b): self._non("fenêtres")
    def lancer(self, nom): self._non("lancement")
    def capture(self, cible=None): self._non("capture")
    def copier(self, texte): self._non("presse-papiers")
    def lire_presse_papiers(self): self._non("presse-papiers")
    def lire_fenetre(self, cible=None, debut=0): self._non("lecture de fenêtre")
    def fenetre_cible(self, cible=None): self._non("fenêtre")
    def verrouiller(self): self._non("verrouillage")
    def fermer(self, cible, forcer=False): self._non("fermeture")
    def veille(self): self._non("veille")
    def radio(self, genre, etat=None): self._non("radio")
    def processeur(self, valeur=None, economie=None): self._non("processeur")
    def economie_mode(self, actif, etat=None): self._non("économie")
    def diagnostic(self): self._non("diagnostic")


PREFIXE_PS = ("[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
              "$OutputEncoding = [Console]::OutputEncoding; $ErrorActionPreference = 'Stop'; ")

# PowerShell ignore l'échelle de l'écran (125 %, 150 %) : sans cet appel, fait
# avant toute mesure, l'image serait coupée.
_PS_ECHELLE = r"""
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class PW {
  [StructLayout(LayoutKind.Sequential)] public struct R { public int L, T, Ri, B; }
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
}
'@
[void][PW]::SetProcessDPIAware()
Add-Type -AssemblyName System.Drawing
"""

SCRIPT_CAPTURE_ECRAN = _PS_ECHELLE + r"""
Add-Type -AssemblyName System.Windows.Forms
$b = [Windows.Forms.Screen]::PrimaryScreen.Bounds
if ($b.Width -le 0 -or $b.Height -le 0) { throw 'écran sans taille' }
$bmp = New-Object Drawing.Bitmap $b.Width, $b.Height
$g = [Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Location, [Drawing.Point]::Empty, $b.Size)
$bmp.Save($env:PC_CAPTURE, [Drawing.Imaging.ImageFormat]::Png)
"""

SCRIPT_CAPTURE_FENETRE = _PS_ECHELLE + r"""
$h = [IntPtr][long]$env:PC_HWND; $r = New-Object PW+R
if (-not [PW]::GetWindowRect($h, [ref]$r)) { throw 'fenêtre introuvable' }
$l = $r.Ri - $r.L; $ht = $r.B - $r.T
if ($l -le 0 -or $ht -le 0) { throw 'fenêtre sans taille' }
$bmp = New-Object Drawing.Bitmap $l, $ht
$g = [Drawing.Graphics]::FromImage($bmp); $dc = $g.GetHdc()
$ok = [PW]::PrintWindow($h, $dc, 2); $g.ReleaseHdc($dc)
if (-not $ok) { throw 'capture refusée' }
$bmp.Save($env:PC_CAPTURE, [Drawing.Imaging.ImageFormat]::Png)
"""

# Un objet WinRT est vu par PowerShell 5.1 comme System.__ComObject : le type
# du résultat ne se déduit pas, il est toujours donné. Attente bornée.
_PS_WINRT = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Attendre($op, $type) {
  $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
  if (-not $t.Wait(15000)) { throw 'Windows ne répond pas' }
  return $t.Result
}
"""

SCRIPT_RADIO = _PS_WINRT + r"""
$null = [Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType=WindowsRuntime]
$null = [Windows.Devices.Radios.RadioKind, Windows.System.Devices, ContentType=WindowsRuntime]
$null = [Windows.Devices.Radios.RadioState, Windows.System.Devices, ContentType=WindowsRuntime]
$null = [Windows.Devices.Radios.RadioAccessStatus, Windows.System.Devices, ContentType=WindowsRuntime]
try {
  $acces = Attendre ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus])
  $radios = Attendre ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
  $genre = if ($env:PC_RADIO -eq 'wifi') { 'WiFi' } else { 'Bluetooth' }
  $cible = $null
  foreach ($r in $radios) { if ([string]$r.Kind -eq $genre) { $cible = $r; break } }
  if ($null -eq $cible) { [PSCustomObject]@{ ok=$false; etat='absente'; acces=[string]$acces } | ConvertTo-Json -Compress; exit 0 }
  if ($env:PC_RADIO_ETAT) {
    $voulu = if ($env:PC_RADIO_ETAT -eq 'on') { [Windows.Devices.Radios.RadioState]::On } else { [Windows.Devices.Radios.RadioState]::Off }
    $rep = Attendre ($cible.SetStateAsync($voulu)) ([Windows.Devices.Radios.RadioAccessStatus])
    if ([string]$rep -ne 'Allowed') { throw "refus : $rep" }
    for ($i = 0; $i -lt 30 -and [string]$cible.State -ne [string]$voulu; $i++) { Start-Sleep -Milliseconds 100 }
  }
  [PSCustomObject]@{ ok=$true; etat=([string]$cible.State).ToLower(); acces=[string]$acces } | ConvertTo-Json -Compress
} catch {
  [PSCustomObject]@{ ok=$false; etat='refus'; erreur=$_.Exception.Message } | ConvertTo-Json -Compress
}
"""

_PS_UIA = r"""
Add-Type -AssemblyName UIAutomationClient; Add-Type -AssemblyName UIAutomationTypes
$AE = [Windows.Automation.AutomationElement]
$e = $AE::FromHandle([IntPtr][long]$env:PC_HWND)
$tout = [Windows.Automation.TreeScope]::Descendants
"""

SCRIPT_ADRESSE = _PS_UIA + r"""
$cond = New-Object Windows.Automation.PropertyCondition($AE::ControlTypeProperty, [Windows.Automation.ControlType]::Edit)
$out = @()
foreach ($x in $e.FindAll($tout, $cond)) {
  $p = $null
  if ($x.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$p)) { $out += [string]$p.Current.Value }
}
[PSCustomObject]@{ champs=$out.Count; adresse=($out -join "`n") } | ConvertTo-Json -Compress
"""

# Champ mot de passe cherché avant ET après la lecture : un navigateur ne
# construit son arbre qu'au premier appel, donc la première réponse peut être
# incomplète. Parcours borné à 5 000 éléments et 15 s.
SCRIPT_LIRE = _PS_UIA + r"""
$cmdp = New-Object Windows.Automation.PropertyCondition($AE::IsPasswordProperty, $true)
function MotDePasse { return $null -ne $e.FindFirst($tout, $cmdp) }
function Sortir($t, $m) { [PSCustomObject]@{ texte=$t; motDePasse=$m } | ConvertTo-Json -Compress }
if (MotDePasse) { Sortir '' $true; exit 0 }
Start-Sleep -Milliseconds 800
if (MotDePasse) { Sortir '' $true; exit 0 }
$w = [Windows.Automation.TreeWalker]::ControlViewWalker
$montre = [Diagnostics.Stopwatch]::StartNew()
$pile = New-Object System.Collections.Stack
$pile.Push($e)
$out = New-Object System.Collections.Generic.List[string]
$vus = 0
while ($pile.Count -gt 0 -and $vus -lt 5000 -and $montre.ElapsedMilliseconds -lt 15000) {
  $x = $pile.Pop(); $vus++
  try {
    $t = ''; $lu = $false; $p = $null
    if ($x.TryGetCurrentPattern([Windows.Automation.TextPattern]::Pattern, [ref]$p)) {
      $t = [string]$p.DocumentRange.GetText(200000); $lu = $t.Trim().Length -gt 0
    }
    if (-not $lu) {
      $t = [string]$x.Current.Name; $p = $null
      if ($x.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$p)) {
        $v = [string]$p.Current.Value
        if ($v -and $v -ne $t) { $t = ($t + ' ' + $v).Trim() }
      }
    }
    if ($t -and ($out.Count -eq 0 -or $out[$out.Count - 1] -ne $t)) { $out.Add($t) }
    if (-not $lu) {
      $enfants = @(); $c = $w.GetFirstChild($x)
      while ($null -ne $c -and $enfants.Count -lt 5000 -and $montre.ElapsedMilliseconds -lt 15000) { $enfants += $c; $c = $w.GetNextSibling($c) }
      for ($i = $enfants.Count - 1; $i -ge 0; $i--) { $pile.Push($enfants[$i]) }
    }
  } catch {}
}
if (MotDePasse) { Sortir '' $true; exit 0 }
Sortir ($out -join "`n") $false
"""

SCRIPT_OCR = _PS_WINRT + r"""
Add-Type -AssemblyName System.Drawing
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]
$moteur = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $moteur) { throw 'lecture de texte Windows (OCR) non installée' }
$f = Attendre ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:PC_IMAGE)) ([Windows.Storage.StorageFile])
$flux = Attendre ($f.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$dec = Attendre ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($flux)) ([Windows.Graphics.Imaging.BitmapDecoder])
$max = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension
if ($dec.PixelWidth -gt $max -or $dec.PixelHeight -gt $max) { throw 'fenêtre trop grande pour être lue' }
$bmp = Attendre ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$res = Attendre ($moteur.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
$lignes = @(); foreach ($l in $res.Lines) { $lignes += [string]$l.Text }
[PSCustomObject]@{ texte=($lignes -join "`n") } | ConvertTo-Json -Compress
"""

SCRIPT_OCR_PRESENT = r"""
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$l = @([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { [string]$_.LanguageTag })
[PSCustomObject]@{ langues=($l -join ', ') } | ConvertTo-Json -Compress
"""

_FUNCTYPE = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)

# Table unique des numéros de méthode COM (endpointvolume.h, mmdeviceapi.h,
# audiopolicy.h, propsys.h) — relevée dans Docs Prive/archives/lot16d-fix.txt.
COM_INDEX = {
    "IAudioEndpointVolume_SetScalar": 7,
    "IAudioEndpointVolume_GetScalar": 9,
    "IAudioEndpointVolume_SetMute": 14,
    "IAudioEndpointVolume_GetMute": 15,
    "IMMDeviceEnumerator_EnumAudioEndpoints": 3,
    "IMMDeviceEnumerator_GetDefaultAudioEndpoint": 4,
    "IMMDevice_Activate": 3,
    "IMMDevice_OpenPropertyStore": 4,
    "IMMDevice_GetId": 5,
    "IMMDevice_GetState": 6,
    "IAudioSessionManager2_GetAudioSessionControl": 3,
    "IAudioSessionManager2_GetSimpleAudioVolume": 4,
    "IAudioSessionManager2_GetSessionEnumerator": 5,
    "IAudioSessionEnumerator_GetCount": 3,
    "IAudioSessionEnumerator_GetSession": 4,
    "IAudioSessionControl2_GetProcessId": 14,
    "IAudioSessionControl2_IsSystemSoundsSession": 15,
    "ISimpleAudioVolume_SetMasterVolume": 3,
    "ISimpleAudioVolume_GetMasterVolume": 4,
    "ISimpleAudioVolume_SetMute": 5,
    "ISimpleAudioVolume_GetMute": 6,
    "IMMDeviceCollection_GetCount": 3,
    "IMMDeviceCollection_Item": 4,
    "IPropertyStore_GetValue": 5,
    "IPolicyConfig_SetDefaultEndpoint": 13,
}


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_uint32)]


class _PROPVARIANT(ctypes.Structure):
    # Union à l'octet 8 ; 24 octets en 64 bits.
    _fields_ = [("vt", ctypes.c_uint16), ("r1", ctypes.c_uint16), ("r2", ctypes.c_uint16),
                ("r3", ctypes.c_uint16), ("val", ctypes.c_void_p), ("val2", ctypes.c_void_p)]


def _guid(texte):
    return _GUID.from_buffer_copy(uuid.UUID(texte).bytes_le)


CLSID_ENUM = _guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_ENUM = _guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_VOL = _guid("5CDF2C82-841E-4546-9722-0CF74078229A")
IID_SESSIONS = _guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
IID_CONTROLE2 = _guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")
IID_SIMPLE_VOL = _guid("87CE5498-68D6-44E5-9215-6DA47EF883D8")
CLSID_POLITIQUE = _guid("870AF99C-171D-4F9E-AF0D-E63DF40C2BC9")
IID_POLITIQUE = _guid("F8679F50-850A-41CF-9C72-430F290290C8")
CLE_NOM = _PROPERTYKEY(_guid("A45C254E-DF1C-4EFD-8020-67D146A850E0"), 14)
CLE_FORME = _PROPERTYKEY(_guid("1DA5D803-D492-4EDD-8C23-E0C0FFEE7F0E"), 0)
_RE_CASQUE = re.compile(r"casque|[ée]couteur|headphone|headset|earphone|buds|airpods|hands-free", re.I)


def _genre_sortie(nom, forme):
    """EndpointFormFactor : 1 enceintes, 3 casque, 5 casque avec micro."""
    if forme in (3, 5) or _RE_CASQUE.search(nom or ""):
        return "casque"
    return "haut-parleurs" if forme == 1 else "autre"


def _choisir_sortie(sorties, voulu):
    """Sorties qui correspondent, de la plus sûre à la plus large."""
    v = str(voulu).strip().casefold()
    for test in (lambda x: x["id"].casefold() == v, lambda x: x["nom"].casefold() == v,
                 lambda x: x["genre"] == v, lambda x: v in x["nom"].casefold()):
        trouve = [x for x in sorties if test(x)]
        if trouve:
            return trouve
    return []


def _vt(ptr, idx, *argtypes):
    table = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0],
                        ctypes.POINTER(ctypes.c_void_p))
    return _FUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(table[idx])


def _release(ptr):
    if ptr and ptr.value:
        table = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0],
                            ctypes.POINTER(ctypes.c_void_p))
        _FUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(ptr)


class BackendWindows(Backend):
    def __init__(self):
        super().__init__()
        self._libs()

    def _libs(self):
        from ctypes import wintypes
        self.wt = wintypes
        u = ctypes.WinDLL("user32", use_last_error=True)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        d = ctypes.WinDLL("dxva2", use_last_error=True)
        o = ctypes.WinDLL("ole32", use_last_error=True)
        p = ctypes.WinDLL("powrprof", use_last_error=True)
        self.u, self.k, self.dx, self.ole, self.powr = u, k, d, o, p
        # user32 — signatures officielles (HWND = uintptr, BOOL = int, LPARAM = intptr)
        decl = [
            (u, "IsWindow", [wintypes.HWND], wintypes.BOOL),
            (u, "IsWindowVisible", [wintypes.HWND], wintypes.BOOL),
            (u, "IsIconic", [wintypes.HWND], wintypes.BOOL),
            (u, "GetWindowTextW", [wintypes.HWND, ctypes.c_wchar_p, ctypes.c_int], ctypes.c_int),
            (u, "GetWindowTextLengthW", [wintypes.HWND], ctypes.c_int),
            (u, "GetClassNameW", [wintypes.HWND, ctypes.c_wchar_p, ctypes.c_int], ctypes.c_int),
            (u, "GetMonitorInfoW", [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)], wintypes.BOOL),
            (u, "GetForegroundWindow", [], wintypes.HWND),
            (u, "GetTopWindow", [wintypes.HWND], wintypes.HWND),
            (u, "GetWindow", [wintypes.HWND, wintypes.UINT], wintypes.HWND),
            (u, "GetWindowThreadProcessId", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
            (u, "ShowWindow", [wintypes.HWND, ctypes.c_int], wintypes.BOOL),
            (u, "SetForegroundWindow", [wintypes.HWND], wintypes.BOOL),
            (u, "GetWindowRect", [wintypes.HWND, ctypes.POINTER(wintypes.RECT)], wintypes.BOOL),
            (u, "MoveWindow", [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL], wintypes.BOOL),
            (u, "PostMessageW", [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], wintypes.BOOL),
            (u, "LockWorkStation", [], wintypes.BOOL),
            (u, "OpenClipboard", [wintypes.HWND], wintypes.BOOL),
            (u, "EmptyClipboard", [], wintypes.BOOL),
            (u, "CloseClipboard", [], wintypes.BOOL),
            (u, "GetClipboardData", [wintypes.UINT], wintypes.HANDLE),
            (u, "SetClipboardData", [wintypes.UINT, wintypes.HANDLE], wintypes.HANDLE),
            (u, "EnumWindows", [ctypes.c_void_p, wintypes.LPARAM], wintypes.BOOL),
            (k, "GlobalAlloc", [wintypes.UINT, ctypes.c_size_t], wintypes.HGLOBAL),
            (k, "GlobalLock", [wintypes.HGLOBAL], ctypes.c_void_p),
            (k, "GlobalUnlock", [wintypes.HGLOBAL], wintypes.BOOL),
            (k, "OpenProcess", [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
            (k, "CloseHandle", [wintypes.HANDLE], wintypes.BOOL),
            (k, "QueryFullProcessImageNameW", [wintypes.HANDLE, wintypes.DWORD, ctypes.c_wchar_p, ctypes.POINTER(wintypes.DWORD)], wintypes.BOOL),
            (o, "CoInitialize", [ctypes.c_void_p], ctypes.c_long),
            (o, "CoCreateInstance", [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)], ctypes.c_long),
            (o, "CoUninitialize", [], None),
            (o, "PropVariantClear", [ctypes.c_void_p], ctypes.c_long),
            (self.powr, "SetSuspendState", [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_ubyte], ctypes.c_ubyte),
            (d, "GetNumberOfPhysicalMonitorsFromHMONITOR", [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)], wintypes.BOOL),
            (d, "GetPhysicalMonitorsFromHMONITOR", [ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p], wintypes.BOOL),
            (d, "GetMonitorBrightness", [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)], wintypes.BOOL),
            (d, "SetMonitorBrightness", [wintypes.HANDLE, wintypes.DWORD], wintypes.BOOL),
            (d, "DestroyPhysicalMonitor", [wintypes.HANDLE], wintypes.BOOL),
        ]
        for lib, nom, args, ret in decl:
            fn = getattr(lib, nom)
            fn.argtypes = args
            fn.restype = ret
        dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
        self.dwm = dwm
        dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmGetWindowAttribute.restype = ctypes.c_long
        u.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        u.MonitorFromWindow.restype = wintypes.HANDLE
        u.SendMessageTimeoutW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_wchar_p,
            wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
        u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
        proc_moniteurs = _FUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.c_void_p, wintypes.LPARAM)
        u.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                          proc_moniteurs, wintypes.LPARAM]
        u.EnumDisplayMonitors.restype = wintypes.BOOL
        k.GetCurrentProcess.argtypes = []
        k.GetCurrentProcess.restype = wintypes.HANDLE
        o.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        o.CoTaskMemFree.restype = None

    def _powershell(self, script, variables=None, timeout=20):
        script = PREFIXE_PS + script
        env = os.environ.copy()
        for k, v in (variables or {}).items():
            env[k] = str(v)
        creation = 0x08000000
        p = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", script],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, env=env, creationflags=creation,
        )
        if p.returncode != 0:
            raise ErreurPC((p.stderr or p.stdout or "Windows a refusé l'action").strip()[:200])
        sortie = (p.stdout or "").strip()
        if not sortie:
            return None
        try:
            return json.loads(sortie)
        except ValueError:
            return sortie

    def ouvrir_settings(self, uri):
        if uri not in ("ms-settings:sound", "ms-settings:nightlight", "ms-settings:network-wifi",
                       "ms-settings:bluetooth", "ms-settings:network-airplanemode", "ms-settings:powersleep"):
            raise ErreurPC("page Windows refusée")
        subprocess.Popen(["cmd.exe", "/c", "start", "", uri], creationflags=0x08000000)

    def _titre(self, hwnd):
        n = self.u.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(n + 1)
        self.u.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value[:300]

    def _processus(self, hwnd):
        pid = self.wt.DWORD(0)
        self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return self._nom_pid(pid.value)

    def _nom_pid(self, pid):
        h = self.k.OpenProcess(0x1000, False, pid)
        if not h:
            return "-"
        try:
            buf = ctypes.create_unicode_buffer(512)
            taille = self.wt.DWORD(512)
            if self.k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(taille)):
                return os.path.basename(buf.value)
        finally:
            self.k.CloseHandle(h)
        return "-"

    def _cachee(self, hwnd):
        val = ctypes.c_int(0)
        h = self.dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(val), ctypes.sizeof(val))
        return h == 0 and val.value != 0

    def _adresse_navigateur(self, hwnd, processus):
        """Adresse(s) lues dans la fenêtre ; « » si vide, None si illisible."""
        if _nom_processus(processus) not in NAVIGATEURS:
            return ""
        try:
            res = self._powershell(SCRIPT_ADRESSE, {"PC_HWND": int(hwnd)}, timeout=10)
        except Exception:
            return None
        if not isinstance(res, dict) or not res.get("champs"):
            return None
        return str(res.get("adresse") or "")

    def fenetre_est_interdite(self, f):
        titre, proc = f.get("titre", ""), f.get("processus", "")
        interdit = fenetre_interdite(titre, proc)
        if interdit or _nom_processus(proc) not in NAVIGATEURS:
            return interdit
        # Une commande dure quelques secondes : une lecture par fenêtre et titre.
        cache = self.__dict__.setdefault("_adresses", {})
        cle = (str(f.get("id", "0")), titre)
        if cle not in cache:
            cache[cle] = self._adresse_navigateur(cle[0], proc)
        if cache[cle] is None:
            return "adresse de la page illisible : refus par prudence"
        if _domaine_interdit(cache[cle]):
            return "fenêtre interdite (site bancaire ou paiement)"
        return ""

    def _publique(self, f):
        """Seule forme d'une fenêtre rendue à SAM : titre masqué si protégée."""
        g = dict(f)
        if self.fenetre_est_interdite(f):
            g["titre"] = TITRE_PROTEGE
            g["protegee"] = True
        return g

    def _classe(self, hwnd):
        buf = ctypes.create_unicode_buffer(256)
        if self.u.GetClassNameW(hwnd, buf, 256) <= 0:
            return ""
        return buf.value

    def _fenetres_brutes(self):
        liste = []
        vus = set()
        hwnd = self.u.GetTopWindow(None)
        # L'ordre des fenêtres peut changer pendant le parcours : borne et
        # arrêt sur répétition, sinon la boucle peut ne jamais finir.
        while hwnd and hwnd not in vus and len(vus) < MAX_FENETRES:
            vus.add(hwnd)
            if self.u.IsWindowVisible(hwnd) and not self._cachee(hwnd):
                titre = self._titre(hwnd)
                classe = self._classe(hwnd).lower()
                if titre and classe not in ("progman", "workerw") \
                        and titre.strip().casefold() != "program manager":
                    liste.append({"id": str(int(hwnd)), "titre": titre,
                                  "processus": self._processus(hwnd),
                                  "reduite": bool(self.u.IsIconic(hwnd))})
            hwnd = self.u.GetWindow(hwnd, 2)  # GW_HWNDNEXT
        return liste

    def fenetres(self):
        return [self._publique(f) for f in self._fenetres_brutes()]

    def fenetres_visibles(self):
        return [f for f in self._fenetres_brutes() if not f.get("reduite")]

    def fenetre_cible(self, cible=None):
        fen = self._fenetres_brutes()
        if cible:
            c = str(cible).strip()
            cf = c.casefold()
            cproc = cf[:-4] if cf.endswith(".exe") else cf
            match = [f for f in fen if f["id"] == c]
            if not match and est_bloc_notes(c):
                # Par processus seulement : « notepad » est aussi dans les
                # titres de Notepad++, donc dans les fichiers ouverts.
                fen = [f for f in fen if _nom_processus(f["processus"]) == "notepad"]
                match = fen
            if not match:
                match = [f for f in fen if f["titre"].casefold() == cf]
            if not match:
                match = [f for f in fen if cf in f["titre"].casefold()]
            if not match:
                def racine(proc):
                    p = str(proc or "").casefold()
                    return p[:-4] if p.endswith(".exe") else p
                match = [f for f in fen if racine(f["processus"]) == cproc]
            if not match:
                raise ErreurPC("fenêtre introuvable")
            if len(match) > 1:
                raise ChoixFenetres([{"id": f["id"], "titre": self._publique(f)["titre"],
                                      "processus": f["processus"]} for f in match])
            return match[0]
        # Première fenêtre sous MarexGen : parcours z-order, non réduite.
        for f in fen:
            if f.get("reduite"):
                continue
            if "marexgen" in str(f.get("processus", "")).lower():
                continue
            return f
        raise ErreurPC("aucune fenêtre lisible devant MarexGen")

    def activer_fenetre(self, cible):
        f = self.fenetre_cible(cible)
        hwnd = int(f["id"])
        self.u.ShowWindow(hwnd, 9)  # SW_RESTORE
        ok = self.u.SetForegroundWindow(hwnd)
        return {"fenetre": self._publique(f), "active": bool(ok)}

    def reduire_tout(self):
        # Simule le bouton « Afficher le bureau » : réduit les fenêtres visibles.
        for f in self._fenetres_brutes():
            self.u.ShowWindow(int(f["id"]), 6)  # SW_MINIMIZE
        return {"reduites": True}

    def cote_a_cote(self, a, b):
        fa, fb = self.fenetre_cible(a), self.fenetre_cible(b)
        hm = self.u.MonitorFromWindow(int(fa["id"]), 2)  # MONITOR_DEFAULTTONEAREST
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not hm or not self.u.GetMonitorInfoW(hm, ctypes.byref(mi)):
            raise ErreurPC("zone de travail du moniteur introuvable")
        g1, g2 = _geometrie_cote_a_cote(mi.rcWork.left, mi.rcWork.top,
                                        mi.rcWork.right, mi.rcWork.bottom)
        for f, (x, y, w, h) in ((fa, g1), (fb, g2)):
            self.u.ShowWindow(int(f["id"]), 9)  # SW_RESTORE
            self.u.MoveWindow(int(f["id"]), x, y, w, h, True)
        return {"gauche": self._publique(fa), "droite": self._publique(fb)}

    def verrouiller(self):
        if not self.u.LockWorkStation():
            raise ErreurPC("verrouillage refusé par Windows")
        return {"verrouille": True}

    def copier(self, texte):
        if not self.u.OpenClipboard(None):
            raise ErreurPC("presse-papiers occupé")
        try:
            self.u.EmptyClipboard()
            data = (str(texte) + "\0").encode("utf-16-le")
            h = self.k.GlobalAlloc(0x0002, len(data))
            if not h:
                raise ErreurPC("presse-papiers mémoire insuffisante")
            p = self.k.GlobalLock(h)
            ctypes.memmove(p, data, len(data))
            self.k.GlobalUnlock(h)
            if not self.u.SetClipboardData(13, h):  # CF_UNICODETEXT
                raise ErreurPC("écriture du presse-papiers refusée")
            return {"copie": True, "longueur": len(texte)}
        finally:
            self.u.CloseClipboard()

    def lire_presse_papiers(self):
        if not self.u.OpenClipboard(None):
            raise ErreurPC("presse-papiers occupé")
        try:
            h = self.u.GetClipboardData(13)
            if not h:
                return {"texte": ""}
            p = self.k.GlobalLock(h)
            try:
                texte = ctypes.wstring_at(p)
            finally:
                self.k.GlobalUnlock(h)
            return {"texte": _masquer(texte)}
        finally:
            self.u.CloseClipboard()

    def _radio_ps(self, genre, etat=None):
        vars = {"PC_RADIO": genre, "PC_RADIO_ETAT": etat or ""}
        return self._powershell(SCRIPT_RADIO, vars, timeout=55)

    def radio(self, genre, etat=None):
        res = self._radio_ps(genre, etat)
        if not isinstance(res, dict) or not res.get("ok"):
            page = {"wifi": "ms-settings:network-wifi", "bluetooth": "ms-settings:bluetooth"}.get(genre, "ms-settings:network-airplanemode")
            try:
                self.ouvrir_settings(page)
            except Exception:
                pass
            msg = "radio absente" if isinstance(res, dict) and res.get("etat") == "absente" else "Windows a refusé le changement de radio"
            raise ErreurPC(msg)
        return {"etat": res.get("etat", "inconnu")}

    def veille(self):
        if not self.powr.SetSuspendState(0, 0, 0):
            raise ErreurPC("veille refusée par Windows")
        return {"veille": True}

    def fermer(self, cible, forcer=False):
        f = self.fenetre_cible(cible)
        titre, proc = str(f["titre"]), str(f["processus"])
        bas = proc.lower()
        if bas in PROCESSUS_WINDOWS or any(x in bas for x in ("msmpeng", "mssense", "securityhealth", "marexgen")):
            raise ErreurPC("fermeture refusée : processus de Windows, antivirus ou MarexGen")
        hwnd = int(f["id"])
        publique = self._publique(f)
        if forcer:
            pid = self.wt.DWORD(0)
            self.u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            self._powershell("Stop-Process -Id $env:PC_PID -Force -ErrorAction Stop; '{}'", {"PC_PID": int(pid.value)})
            return {"ferme": True, "force": True, "fenetre": publique}
        self.u.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
        for _ in range(10):
            time.sleep(0.5)
            if not self.u.IsWindow(hwnd):
                return {"ferme": True, "force": False, "fenetre": publique}
        raise ErreurPC("application encore ouverte après 5 s (proposer de forcer)")

    @contextmanager
    def _com(self):
        """COM ouvert ; donne une liste d'objets, tous relâchés à la sortie."""
        if self.ole.CoInitialize(None) not in (0, 1):
            raise ErreurPC("audio Windows indisponible")
        objets = []
        try:
            yield objets
        finally:
            for o in reversed(objets):
                _release(o)
            self.ole.CoUninitialize()

    def _creer(self, objets, clsid, iid):
        o = ctypes.c_void_p()
        hr = self.ole.CoCreateInstance(ctypes.byref(clsid), None, 0x17,
                                       ctypes.byref(iid), ctypes.byref(o))
        if hr < 0 or not o.value:
            raise ErreurPC("audio Windows indisponible")
        objets.append(o)
        return o

    @staticmethod
    def _obtenir(objets, source, methode, types, args, erreur):
        """Appelle une méthode COM dont le dernier paramètre reçoit un objet."""
        o = ctypes.c_void_p()
        hr = _vt(source, COM_INDEX[methode], *types, ctypes.POINTER(ctypes.c_void_p))(
            source, *args, ctypes.byref(o))
        if hr < 0 or not o.value:
            raise ErreurPC(erreur)
        objets.append(o)
        return o

    def _activer(self, objets, appareil, iid, erreur):
        return self._obtenir(objets, appareil, "IMMDevice_Activate",
                             (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p),
                             (ctypes.addressof(iid), 0x17, None), erreur)

    @staticmethod
    def _interroger(objets, source, iid):
        o = ctypes.c_void_p()
        hr = _vt(source, 0, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
            source, ctypes.addressof(iid), ctypes.byref(o))
        if hr < 0 or not o.value:
            return None
        objets.append(o)
        return o

    def _sortie_defaut(self, objets, enum):
        return self._obtenir(objets, enum, "IMMDeviceEnumerator_GetDefaultAudioEndpoint",
                             (ctypes.c_int, ctypes.c_int), (0, 0), "sortie audio introuvable")

    @contextmanager
    def _audio_com(self):
        with self._com() as objets:
            enum = self._creer(objets, CLSID_ENUM, IID_ENUM)
            appareil = self._sortie_defaut(objets, enum)
            yield self._activer(objets, appareil, IID_VOL, "volume Windows indisponible")

    def _appareils(self, objets, enum):
        """Sorties audio branchées et actives."""
        col = self._obtenir(objets, enum, "IMMDeviceEnumerator_EnumAudioEndpoints",
                            (ctypes.c_int, ctypes.c_uint32), (0, 1), "sorties audio illisibles")
        n = ctypes.c_uint32(0)
        if _vt(col, COM_INDEX["IMMDeviceCollection_GetCount"],
               ctypes.POINTER(ctypes.c_uint32))(col, ctypes.byref(n)) < 0:
            raise ErreurPC("sorties audio illisibles")
        return [self._obtenir(objets, col, "IMMDeviceCollection_Item", (ctypes.c_uint32,), (i,),
                              "sorties audio illisibles") for i in range(min(n.value, 32))]

    def _id_appareil(self, appareil):
        p = ctypes.c_void_p()
        hr = _vt(appareil, COM_INDEX["IMMDevice_GetId"],
                 ctypes.POINTER(ctypes.c_void_p))(appareil, ctypes.byref(p))
        if hr < 0 or not p.value:
            return ""
        try:
            return ctypes.wstring_at(p.value)
        finally:
            self.ole.CoTaskMemFree(p)

    def _propriete(self, magasin, cle):
        v = _PROPVARIANT()
        hr = _vt(magasin, COM_INDEX["IPropertyStore_GetValue"], ctypes.c_void_p, ctypes.c_void_p)(
            magasin, ctypes.addressof(cle), ctypes.addressof(v))
        if hr < 0:
            return None
        try:
            if v.vt == 31 and v.val:            # VT_LPWSTR
                return ctypes.wstring_at(v.val)
            if v.vt == 19:                      # VT_UI4
                return (v.val or 0) & 0xFFFFFFFF
            return None
        finally:
            self.ole.PropVariantClear(ctypes.addressof(v))

    def sorties_audio(self):
        with self._com() as objets:
            enum = self._creer(objets, CLSID_ENUM, IID_ENUM)
            try:
                actuel = self._id_appareil(self._sortie_defaut(objets, enum))
            except ErreurPC:
                actuel = ""
            liste = []
            for a in self._appareils(objets, enum):
                magasin = self._obtenir(objets, a, "IMMDevice_OpenPropertyStore",
                                        (ctypes.c_uint32,), (0,), "sorties audio illisibles")
                nom = self._propriete(magasin, CLE_NOM) or "sortie sans nom"
                ident = self._id_appareil(a)
                liste.append({"id": ident, "nom": nom,
                              "genre": _genre_sortie(nom, self._propriete(magasin, CLE_FORME)),
                              "actuelle": bool(ident) and ident == actuel})
            return liste

    def sortie_audio(self, sortie=None):
        """Sans argument : sortie actuelle. Sinon la change, puis relit."""
        def actuelle(liste):
            return next(({"id": x["id"], "nom": x["nom"]} for x in liste if x["actuelle"]), None)
        sorties = self.sorties_audio()
        if sortie is None:
            return actuelle(sorties)
        trouve = _choisir_sortie(sorties, sortie)
        if len(trouve) > 1:
            raise ChoixFenetres([x["nom"] for x in trouve])
        noms = ", ".join(x["nom"] for x in sorties) or "aucune"
        if not trouve:
            raise ErreurPC(f"aucune sortie « {sortie} » ; branchées : {noms}"[:300])
        cible = trouve[0]
        try:
            with self._com() as objets:
                pol = self._creer(objets, CLSID_POLITIQUE, IID_POLITIQUE)
                for role in (0, 1, 2):          # console, multimédia, communications
                    hr = _vt(pol, COM_INDEX["IPolicyConfig_SetDefaultEndpoint"],
                             ctypes.c_wchar_p, ctypes.c_int)(pol, cible["id"], role)
                    if hr < 0:
                        raise ErreurPC("changement refusé")
            apres = actuelle(self.sorties_audio())
        except ErreurPC:
            apres = None
        if apres and apres["id"] == cible["id"]:
            return {**apres, "verifie": True}
        self.ouvrir_settings("ms-settings:sound")
        raise ErreurPC("Windows a refusé le changement de sortie : page Son ouverte, choisis "
                       + cible["nom"])

    def _sessions(self, objets):
        """(processus, ISimpleAudioVolume) de chaque appli qui a une session audio."""
        enum = self._creer(objets, CLSID_ENUM, IID_ENUM)
        res = []
        for a in self._appareils(objets, enum):
            try:
                gest = self._activer(objets, a, IID_SESSIONS, "sessions audio indisponibles")
                liste = self._obtenir(objets, gest, "IAudioSessionManager2_GetSessionEnumerator",
                                      (), (), "sessions audio indisponibles")
            except ErreurPC:
                continue
            n = ctypes.c_int(0)
            if _vt(liste, COM_INDEX["IAudioSessionEnumerator_GetCount"],
                   ctypes.POINTER(ctypes.c_int))(liste, ctypes.byref(n)) < 0:
                continue
            for i in range(min(n.value, MAX_SESSIONS)):
                try:
                    ctl = self._obtenir(objets, liste, "IAudioSessionEnumerator_GetSession",
                                        (ctypes.c_int,), (i,), "session audio illisible")
                except ErreurPC:
                    continue
                ctl2 = self._interroger(objets, ctl, IID_CONTROLE2)
                vol = self._interroger(objets, ctl, IID_SIMPLE_VOL)
                if ctl2 is None or vol is None:
                    continue
                pid = ctypes.c_uint32(0)
                hr = _vt(ctl2, COM_INDEX["IAudioSessionControl2_GetProcessId"],
                         ctypes.POINTER(ctypes.c_uint32))(ctl2, ctypes.byref(pid))
                if hr < 0 or not pid.value:     # 0 = sons de Windows
                    continue
                res.append((_nom_processus(self._nom_pid(pid.value)), vol))
        return res

    @staticmethod
    def _lire_session(vol):
        v, m = ctypes.c_float(0), ctypes.c_int(0)
        if _vt(vol, COM_INDEX["ISimpleAudioVolume_GetMasterVolume"],
               ctypes.POINTER(ctypes.c_float))(vol, ctypes.byref(v)) < 0 \
                or _vt(vol, COM_INDEX["ISimpleAudioVolume_GetMute"],
                       ctypes.POINTER(ctypes.c_int))(vol, ctypes.byref(m)) < 0:
            raise ErreurPC("volume de l'application illisible")
        return {"volume": int(round(v.value * 100)), "muet": bool(m.value)}

    def volume_app(self, nom, valeur=None):
        """valeur : None (lecture), « muet » ou 0 à 100 (rétablit aussi le son)."""
        with self._com() as objets:
            sessions = self._sessions(objets)
            cherche = _nom_processus(nom)
            noms = sorted({p for p, _ in sessions if p not in ("", "-")})
            choisis = [p for p in noms if p == cherche] or [p for p in noms if cherche in p]
            if not choisis:
                raise ErreurPC(f"aucun son pour « {nom} » ; applis avec du son : "
                               f"{', '.join(noms) or 'aucune'}"[:300])
            if len(choisis) > 1:
                raise ChoixFenetres(choisis)
            vols = [v for p, v in sessions if p == choisis[0]]
            for vol in vols if valeur is not None else ():
                hr = 0
                if valeur != "muet":
                    hr = _vt(vol, COM_INDEX["ISimpleAudioVolume_SetMasterVolume"],
                             ctypes.c_float, ctypes.c_void_p)(vol, valeur / 100.0, None)
                if hr >= 0:
                    hr = _vt(vol, COM_INDEX["ISimpleAudioVolume_SetMute"],
                             ctypes.c_int, ctypes.c_void_p)(vol, int(valeur == "muet"), None)
                if hr < 0:
                    raise ErreurPC("Windows a refusé le volume de l'application")
            etats = [self._lire_session(v) for v in vols]
            res = {"application": choisis[0], **etats[0]}
            if valeur is not None:
                res["verifie"] = all(e["muet"] if valeur == "muet" else
                                     not e["muet"] and abs(e["volume"] - valeur) <= 1 for e in etats)
            return res

    def volume(self):
        from ctypes import wintypes
        with self._audio_com() as vol:
            val = ctypes.c_float()
            hr = _vt(vol, COM_INDEX["IAudioEndpointVolume_GetScalar"],
                     ctypes.POINTER(ctypes.c_float))(vol, ctypes.byref(val))
            if hr < 0:
                raise ErreurPC("lecture du volume refusée")
            mute = wintypes.BOOL(0)
            hr = _vt(vol, COM_INDEX["IAudioEndpointVolume_GetMute"],
                     ctypes.POINTER(wintypes.BOOL))(vol, ctypes.byref(mute))
            if hr < 0:
                raise ErreurPC("lecture du muet refusée")
            return {"volume": int(round(val.value * 100)), "muet": bool(mute.value)}

    def regler_volume(self, v):
        with self._audio_com() as vol:
            hr = _vt(vol, COM_INDEX["IAudioEndpointVolume_SetScalar"],
                     ctypes.c_float, ctypes.c_void_p)(
                vol, ctypes.c_float(v / 100.0), None)
            if hr < 0:
                raise ErreurPC("Windows a refusé le volume")
        return self.volume()

    def muet(self, etat=None):
        if etat is None:
            return self.volume()
        with self._audio_com() as vol:
            hr = _vt(vol, COM_INDEX["IAudioEndpointVolume_SetMute"],
                     self.wt.BOOL, ctypes.c_void_p)(
                vol, self.wt.BOOL(1 if etat else 0), None)
            if hr < 0:
                raise ErreurPC("Windows a refusé le muet")
        return self.volume()

    def _wmi_luminosite(self):
        res = self._powershell(
            "(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness | "
            "Select-Object -First 1).CurrentBrightness", timeout=10)
        val = None
        if isinstance(res, dict):
            val = res.get("CurrentBrightness")
        elif isinstance(res, (int, float)) and not isinstance(res, bool):
            val = res
        elif isinstance(res, str):
            try:
                val = float(res.strip())
            except ValueError:
                val = None
        if val is None:
            return None
        try:
            n = int(round(float(val)))
        except (TypeError, ValueError):
            return None
        return n if 0 <= n <= 100 else None

    def _wmi_regler(self, v):
        res = self._powershell(
            "$m = Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods | "
            "Select-Object -First 1; if ($null -eq $m) { throw 'luminosité WMI absente' }; "
            "Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness "
            "-Arguments @{ Timeout = [uint32]0; Brightness = [byte]$env:PC_LUM } | Out-Null; '{}'",
            {"PC_LUM": int(v)}, timeout=10)
        if res is None:
            raise ErreurPC("luminosité WMI absente")

    def _moniteurs(self):
        handles = []
        class PHYS(ctypes.Structure):
            _fields_ = [("hPhysicalMonitor", self.wt.HANDLE), ("description", self.wt.WCHAR * 128)]

        def cb(hm, _hdc, _rect, _lparam):
            n = self.wt.DWORD(0)
            if self.dx.GetNumberOfPhysicalMonitorsFromHMONITOR(hm, ctypes.byref(n)) and 0 < n.value <= 32:
                arr = (PHYS * n.value)()
                if self.dx.GetPhysicalMonitorsFromHMONITOR(hm, n.value, ctypes.cast(arr, ctypes.c_void_p)):
                    for i in range(n.value):
                        handles.append(arr[i].hPhysicalMonitor)
            return True

        proc = _FUNCTYPE(self.wt.BOOL, ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, self.wt.LPARAM)(cb)
        self.u.EnumDisplayMonitors(None, None, proc, 0)
        return handles

    def luminosite(self):
        try:
            w = self._wmi_luminosite()
        except Exception:
            w = None
        if w is not None:
            return {"luminosite": w}
        handles = self._moniteurs()
        try:
            for h in handles:
                mn, cur, mx = self.wt.DWORD(0), self.wt.DWORD(0), self.wt.DWORD(0)
                if self.dx.GetMonitorBrightness(h, ctypes.byref(mn), ctypes.byref(cur), ctypes.byref(mx)):
                    return {"luminosite": _ddc_pourcentage(mn.value, cur.value, mx.value)}
            raise ErreurPC("cet écran ne permet pas le réglage de luminosité")
        finally:
            for h in handles:
                self.dx.DestroyPhysicalMonitor(h)

    def regler_luminosite(self, v):
        try:
            self._wmi_regler(v)
            w = self._wmi_luminosite()
            if w is not None:
                return {"luminosite": w}
        except Exception:
            pass
        handles = self._moniteurs()
        try:
            modifie, resultat = False, None
            for h in handles:
                mn, cur, mx = self.wt.DWORD(0), self.wt.DWORD(0), self.wt.DWORD(0)
                if self.dx.GetMonitorBrightness(h, ctypes.byref(mn), ctypes.byref(cur), ctypes.byref(mx)):
                    cible = _ddc_cible(mn.value, mx.value, v)
                    if not self.dx.SetMonitorBrightness(h, cible):
                        raise ErreurPC("Windows a refusé la luminosité")
                    modifie = True
                    if resultat is None:
                        mn2, cur2, mx2 = self.wt.DWORD(0), self.wt.DWORD(0), self.wt.DWORD(0)
                        if self.dx.GetMonitorBrightness(h, ctypes.byref(mn2), ctypes.byref(cur2), ctypes.byref(mx2)):
                            resultat = _ddc_pourcentage(mn2.value, cur2.value, mx2.value)
            if not modifie:
                raise ErreurPC("cet écran ne permet pas le réglage de luminosité")
            return {"luminosite": resultat if resultat is not None else v}
        finally:
            for h in handles:
                self.dx.DestroyPhysicalMonitor(h)

    def _reg(self, chemin, nom, valeur=None):
        import winreg
        if valeur is None:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chemin) as k:
                return winreg.QueryValueEx(k, nom)[0]
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chemin, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, nom, 0, winreg.REG_DWORD, int(valeur))
        return self._reg(chemin, nom)

    def _diffuser_theme(self):
        res = ctypes.c_size_t(0)
        self.u.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet",
                                   0x0002, 5000, ctypes.byref(res))

    def theme(self, valeur=None):
        cle = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        if valeur is None:
            return {"theme": "sombre" if self._reg(cle, "AppsUseLightTheme") == 0 else "clair"}
        self._reg(cle, "AppsUseLightTheme", 0 if valeur == "sombre" else 1)
        self._reg(cle, "SystemUsesLightTheme", 0 if valeur == "sombre" else 1)
        self._diffuser_theme()
        return self.theme()

    def _applis(self, nom):
        """Applis du menu Démarrer dont le nom contient « nom ». La liste met
        2 s à venir : elle est gardée, et relue si l'appli n'y est pas."""
        chemin = os.path.join(dossier_pc(), "applis.json")
        gardee = _lire_json(chemin, {})
        cherche = nom.casefold()

        def filtrer(liste):
            return [{"nom": x["nom"], "id": x["id"]} for x in liste if isinstance(x, dict)
                    and isinstance(x.get("nom"), str) and x["nom"].strip()
                    and isinstance(x.get("id"), str) and x["id"].strip()
                    and cherche in x["nom"].casefold()]

        if isinstance(gardee, dict) and isinstance(gardee.get("applis"), list) \
                and 0 <= time.time() - float(gardee.get("date") or 0) < DUREE_APPLIS:
            trouvees = filtrer(gardee["applis"])
            if trouvees:
                return trouvees
        res = self._powershell(
            "$a = @(Get-StartApps | ForEach-Object { [PSCustomObject]@{ nom=$_.Name; id=$_.AppID } }); "
            "ConvertTo-Json -InputObject $a -Compress", timeout=15)
        res = [res] if isinstance(res, dict) else res if isinstance(res, list) else []
        if res:
            try:
                _ecrire_atomique(chemin, {"date": time.time(), "applis": res})
            except OSError:
                pass                    # relue la prochaine fois
        return filtrer(res)

    def lancer(self, nom):
        if est_bloc_notes(nom):
            # Le menu Démarrer le nomme selon la langue, et y propose Notepad++.
            subprocess.Popen([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                           "System32", "notepad.exe")])
            return {"lance": "Bloc-notes", "verifie": False}
        apps = self._applis(nom)
        if not apps:
            raise ErreurPC("aucune application du menu Démarrer ne correspond")
        exact = [x for x in apps if x["nom"].casefold() == nom.casefold()]
        if len(exact) == 1:
            apps = exact
        if len(apps) > 1:
            return {"choix": [x["nom"] for x in apps[:3]]}
        appid = apps[0]["id"]
        if any(ord(c) < 32 for c in appid) or '"' in appid:
            raise ErreurPC("application du menu Démarrer invalide")
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{appid}"], creationflags=0x08000000)
        return {"lance": apps[0]["nom"], "verifie": False}

    def capture(self, cible=None):
        if cible is None:
            visibles = self.fenetres_visibles()
            if any(self.fenetre_est_interdite(x) for x in visibles):
                raise ErreurPC(self._refus_capture_ecran(visibles))
            f = None
            script = SCRIPT_CAPTURE_ECRAN
            variables = {}
        else:
            f = self.fenetre_cible(cible)
            interdit = self.fenetre_est_interdite(f)
            if interdit:
                raise ErreurPC(interdit)
            script = SCRIPT_CAPTURE_FENETRE
            variables = {"PC_HWND": int(f["id"])}
        dossier = os.path.join(dossier_pc(), "captures")
        os.makedirs(dossier, exist_ok=True)
        nom = f"pc-capture-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}.png"
        chemin = os.path.join(dossier, nom)
        variables["PC_CAPTURE"] = chemin
        reduite = bool(f and f.get("reduite"))
        if reduite:
            self.u.ShowWindow(int(f["id"]), 9)  # SW_RESTORE
        try:
            self._powershell(script, variables, timeout=20)
        finally:
            if reduite:
                self.u.ShowWindow(int(f["id"]), 6)  # SW_MINIMIZE
        if not os.path.isfile(chemin):
            raise ErreurPC("capture impossible")
        return {"fichier": chemin, "nom": nom, "fenetre": f and self._publique(f), "jeton": "capture"}

    @staticmethod
    def _refus_capture_ecran(visibles):
        marexgen = any("marexgen" in str(f.get("processus", "")).lower() for f in visibles)
        if marexgen:
            return ("une fenêtre protégée est visible (réduis MarexGen ou choisis une fenêtre) ; "
                    "capture une fenêtre précise")
        return "une fenêtre protégée est visible ; capture une fenêtre précise"

    def _ocr(self, hwnd):
        """Texte de l'image de la fenêtre, lu par Windows sur ce PC ; image effacée."""
        dossier = os.path.join(dossier_pc(), "captures")
        os.makedirs(dossier, exist_ok=True)
        image = os.path.join(dossier, f"lecture-{secrets.token_hex(6)}.png")
        try:
            self._powershell(SCRIPT_CAPTURE_FENETRE, {"PC_HWND": hwnd, "PC_CAPTURE": image}, timeout=20)
            res = self._powershell(SCRIPT_OCR, {"PC_IMAGE": image}, timeout=60)
        finally:
            try:
                os.remove(image)
            except OSError:
                pass
        return str(res.get("texte") or "") if isinstance(res, dict) else ""

    def lire_fenetre(self, cible=None, debut=0):
        f = self.fenetre_cible(cible)
        interdit = self.fenetre_est_interdite(f)
        if interdit:
            raise ErreurPC(interdit)
        res = self._powershell(SCRIPT_LIRE, {"PC_HWND": int(f["id"])}, timeout=40)
        if not isinstance(res, dict):
            raise ErreurPC("lecture de la fenêtre impossible")
        if res.get("motDePasse"):
            raise ErreurPC("champ mot de passe détecté : lecture refusée")
        texte, methode = str(res.get("texte") or ""), "texte"
        # Rien de plus que le titre : l'appli dessine son texte, on lit l'image.
        if len(texte.replace(f["titre"], "").strip()) < 20 and not f.get("reduite"):
            try:
                lu = self._ocr(int(f["id"]))
            except Exception:
                lu = ""
            if len(lu.strip()) > len(texte.strip()):
                texte, methode = lu, "image"
        texte = _masquer(texte)
        if not texte.strip():
            raise ErreurPC("aucun texte lisible dans cette fenêtre")
        return {"fenetre": self._publique(f), "texte": texte[debut:debut + MAX_TEXTE], "debut": debut,
                "tronque": len(texte) > debut + MAX_TEXTE, "methode": methode}

    def processeur(self, valeur=None, economie=None):
        return _powercfg_windows(valeur=valeur, economie=economie)

    def economie_mode(self, actif, etat=None):
        try:
            return _powercfg_windows(economie=actif, etat=etat)
        except ErreurPC as e:
            if actif and "mode économie absent" in str(e):
                try:
                    self.ouvrir_settings("ms-settings:powersleep")
                except Exception:
                    pass
                raise ErreurPC("mode économie absent de ce PC, page ouverte")
            raise

    def _diag_ddc(self):
        handles = self._moniteurs()
        try:
            ok = 0
            for h in handles:
                a, b, c = self.wt.DWORD(0), self.wt.DWORD(0), self.wt.DWORD(0)
                ok += bool(self.dx.GetMonitorBrightness(h, ctypes.byref(a), ctypes.byref(b), ctypes.byref(c)))
            return f"{ok} écran(s) réglable(s) sur {len(handles)}"
        finally:
            for h in handles:
                self.dx.DestroyPhysicalMonitor(h)

    def _diag_wmi(self):
        v = self._wmi_luminosite()
        if v is None:
            raise ErreurPC("absent (normal sur un écran externe)")
        return v

    def _diag_sessions(self):
        with self._com() as objets:
            return sorted({p for p, _ in self._sessions(objets)})

    def _diag_menu(self):
        n = self._powershell("@(Get-StartApps).Count", timeout=20)
        if not isinstance(n, int) or n <= 0:
            raise ErreurPC("menu Démarrer illisible")
        return f"{n} applications"

    def _diag_uia(self):
        self._powershell("Add-Type -AssemblyName UIAutomationClient; Add-Type -AssemblyName UIAutomationTypes; "
                         "if ($null -eq [Windows.Automation.AutomationElement]::RootElement) { throw 'absent' }",
                         timeout=20)
        return "accessible"

    def _diag_ocr(self):
        res = self._powershell(SCRIPT_OCR_PRESENT, timeout=20)
        if not isinstance(res, dict) or not res.get("langues"):
            raise ErreurPC("aucune langue installée")
        return res["langues"]

    def _diag_presse_papiers(self):
        if not self.u.OpenClipboard(None):
            raise ErreurPC("presse-papiers occupé")
        self.u.CloseClipboard()
        return "accessible (contenu non lu)"

    def _diag_radio(self, genre):
        r = self._radio_ps(genre)
        if not isinstance(r, dict) or not r.get("ok"):
            r = r if isinstance(r, dict) else {}
            raise ErreurPC(str(r.get("erreur") or r.get("etat") or "illisible"))
        return r.get("etat")

    def diagnostic(self):
        """Lecture seule : chaque partie est isolée, une panne n'arrête rien."""
        res = {}
        for nom, fn in (
                ("volume", self.volume), ("sorties audio", self.sorties_audio),
                ("applis avec du son", self._diag_sessions),
                ("luminosité WMI", self._diag_wmi), ("luminosité DDC", self._diag_ddc),
                ("thème", self.theme), ("fenêtres", lambda: len(self._fenetres_brutes())),
                ("menu Démarrer", self._diag_menu), ("lecture de fenêtre", self._diag_uia),
                ("lecture d'image", self._diag_ocr), ("presse-papiers", self._diag_presse_papiers),
                ("wifi", lambda: self._diag_radio("wifi")),
                ("bluetooth", lambda: self._diag_radio("bluetooth")),
                ("processeur", _powercfg_windows)):
            try:
                res[nom] = {"etat": "OK", "valeur": fn()}
            except Exception as e:
                res[nom] = {"etat": "erreur", "erreur": str(e)[:160]}
        return res


def _geometrie_cote_a_cote(left, top, right, bottom):
    w = right - left
    h = bottom - top
    demi = w // 2
    return ((left, top, demi, h), (left + demi, top, w - demi, h))


def _ddc_pourcentage(mn, cur, mx):
    return int(round(100 * (cur - mn) / max(1, mx - mn)))


def _ddc_cible(mn, mx, v):
    return max(mn, min(mx, mn + int(round((mx - mn) * v / 100))))


def _lire_guid_schema(sortie):
    m = _GUID_RE.search(str(sortie or ""))
    return m.group(0).lower() if m else None


def _powercfg_windows(valeur=None, economie=None, etat=None, run=None):
    creation = 0x08000000

    def executer(args):
        if run is not None:
            return run(list(args))
        p = subprocess.run(["powercfg.exe"] + args, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", creationflags=creation)
        if p.returncode != 0:
            raise ErreurPC("Windows a refusé le changement d'alimentation")
        return p.stdout

    if economie is not None:
        if economie:
            actif = _lire_guid_schema(executer(["/getactivescheme"]))
            if not actif:
                raise ErreurPC("schéma d'alimentation illisible")
            if etat is not None:
                etat.avant("economie_precedent", actif)
            try:
                executer(["/setactive", SCHEME_MAX])
            except ErreurPC:
                raise ErreurPC("mode économie absent")
            apres = _lire_guid_schema(executer(["/getactivescheme"]))
            ok = apres == SCHEME_MAX
            res = {"actif": apres or "inconnu", "precedent": actif, "verifie": ok}
            if not ok:
                res["message"] = f"Windows a gardé {apres}"
            return res
        precedent = etat.ancienne("economie_precedent") if etat is not None else None
        if not precedent or not _GUID_RE.fullmatch(str(precedent)):
            raise ErreurPC("mode économie non activé par MarexGen, rien à remettre")
        precedent = str(precedent).lower()
        executer(["/setactive", precedent])
        apres = _lire_guid_schema(executer(["/getactivescheme"]))
        ok = apres == precedent
        res = {"actif": apres or "inconnu", "verifie": ok}
        if not ok:
            res["message"] = f"Windows a gardé {apres}"
        return res

    # Lecture / écriture de la limite processeur (une seule requête /qh,
    # les deux dernières valeurs = courant alternatif puis courant continu).
    def lire_processeur():
        out = executer(["/qh", "SCHEME_CURRENT", "SUB_PROCESSOR", "PROCTHROTTLEMAX"])
        vals = re.findall(r"0x([0-9a-fA-F]+)", out or "")
        if len(vals) < 2:
            raise ErreurPC("limite processeur illisible")
        return {"secteur": int(vals[-2], 16), "batterie": int(vals[-1], 16)}

    if valeur is None:
        return lire_processeur()
    if isinstance(valeur, dict):
        if "secteur" not in valeur or "batterie" not in valeur:
            raise ErreurPC("limite processeur invalide")
        ac = _valider_int(valeur["secteur"], 50, 100, "limite processeur")
        dc = _valider_int(valeur["batterie"], 50, 100, "limite processeur")
    else:
        ac = dc = _valider_int(valeur, 50, 100, "limite processeur")
    executer(["/setacvalueindex", "SCHEME_CURRENT", "SUB_PROCESSOR", "PROCTHROTTLEMAX", str(ac)])
    executer(["/setdcvalueindex", "SCHEME_CURRENT", "SUB_PROCESSOR", "PROCTHROTTLEMAX", str(dc)])
    executer(["/setactive", "SCHEME_CURRENT"])
    apres = lire_processeur()
    ok = apres["secteur"] == ac and apres["batterie"] == dc
    res = {"secteur": apres["secteur"], "batterie": apres["batterie"], "verifie": ok}
    if not ok:
        res["message"] = f"Windows a gardé {apres}"
    return res

DUREE_APPLIS = 86400       # secondes : la liste des applis est relue chaque jour
ATTENTE_FENETRE = 8.0      # secondes : une grosse appli met du temps à paraître


def _lancer_et_voir(backend, nom):
    """Lance l'appli puis regarde si sa fenêtre est là : SAM n'a plus à douter
    ni à demander. Déjà ouverte, elle passe simplement devant."""
    def fenetres():
        try:
            return [f for f in backend.fenetres_visibles()
                    if "marexgen" not in str(f.get("processus", "")).lower()]
        except Exception:
            return []

    avant = fenetres()
    connues, devant = {f["id"] for f in avant}, avant[0]["id"] if avant else ""
    res = backend.lancer(nom)
    if not res.get("lance"):
        return res                  # plusieurs applis : à lui de choisir
    mots = {_nom_processus(nom), str(res["lance"]).casefold()}
    fin = time.monotonic() + ATTENTE_FENETRE
    while time.monotonic() < fin:
        for rang, f in enumerate(fenetres()):
            sienne = _nom_processus(f.get("processus")) in mots or any(
                m in str(f.get("titre", "")).casefold() for m in mots)
            if f["id"] not in connues or (rang == 0 and sienne) or (
                    rang == 0 and f["id"] != devant):
                return {"lance": res["lance"], "ouverte": True}
        time.sleep(0.2)
    return {"lance": res["lance"], "ouverte": False,
            "message": "lancée, mais sa fenêtre n'est pas encore visible"}


def backend_par_defaut():
    return BackendWindows() if os.name == "nt" else Backend()


def _commande_categorie(argv):
    if not argv:
        return None
    tete = argv[0].lower()
    if tete == "souris":
        return souris.categorie(argv)
    if len(argv) >= 2 and (tete, argv[1].lower()) in COMMANDES_B:
        return "B"
    if len(argv) >= 2 and (tete, argv[1].lower()) in COMMANDES_C:
        return "C"
    if (tete,) in COMMANDES_B:
        return "B"
    if (tete,) in COMMANDES_C:
        return "C"
    return None


def classer_commande(argv):
    """Verdict d'autorisation : « B » (sans question), « C » (carte
    d'accord, lot 19-5 : fermer, veille, arrêt, radios, lire le
    presse-papiers ou une fenêtre, souris valider), « inconnu »
    (refusé ici même, sans carte). Souris demarrer est B : libre."""
    cat = _commande_categorie(argv)
    if cat is None:
        return "inconnu"
    return cat


def executer(argv, backend=None, maintenant=None):
    backend = backend or backend_par_defaut()
    maintenant = maintenant or datetime.now().astimezone()
    if not argv:
        raise ErreurPC("commande pc.py manquante")
    cat = _commande_categorie(argv)
    if cat is None:
        if argv[0].lower().startswith("souris"):
            raise ErreurPC("commande souris mal écrite : " + souris.EXEMPLE)
        raise ErreurPC("commande pc.py inconnue ou incomplète : chaque mot est un "
                       "élément séparé de la liste, après PC")
    cmd = argv[0].lower()
    args = argv[1:]
    sub = args[0].lower() if args else ""
    etat = EtatJour(maintenant=maintenant)
    try:
        if cmd == "souris":
            return souris.executer(args, backend, sys.modules[__name__])
        if cmd == "diagnostic":
            return backend.diagnostic()
        if cmd == "son":
            if sub == "volume":
                if len(args) != 2:
                    raise ErreurPC("volume attendu entre 0 et 100")
                v = _valider_int(args[1], 0, 100, "volume")
                return _regler(etat, "volume", backend.regler_volume, backend.volume, v,
                               conforme=lambda a, x: isinstance(a, dict)
                               and abs(int(a.get("volume", -999)) - x) <= 1)
            if sub == "plus":
                cur = backend.volume()["volume"]
                return _regler(etat, "volume", backend.regler_volume, backend.volume, min(100, cur + 10),
                               conforme=lambda a, x: isinstance(a, dict)
                               and abs(int(a.get("volume", -999)) - x) <= 1)
            if sub == "moins":
                cur = backend.volume()["volume"]
                return _regler(etat, "volume", backend.regler_volume, backend.volume, max(0, cur - 10),
                               conforme=lambda a, x: isinstance(a, dict)
                               and abs(int(a.get("volume", -999)) - x) <= 1)
            if sub == "muet":
                if len(args) != 2 or args[1].lower() not in ("on", "off", "basculer"):
                    raise ErreurPC("muet attendu on, off ou basculer")
                v = args[1].lower()
                if v == "basculer":
                    v = "off" if backend.volume().get("muet") else "on"
                return _regler(etat, "muet", lambda x: backend.muet(x == "on"), backend.volume, v,
                               conforme=lambda a, x: isinstance(a, dict)
                               and bool(a.get("muet")) == (x == "on"))
            if sub == "app":
                if len(args) != 3:
                    raise ErreurPC("son app <nom> <0-100|muet>")
                nom = _valider_nom(args[1], "application")
                cible = _valider_int(args[2], 0, 100, "volume") if args[2].isdigit() else args[2].lower()
                if cible not in ("muet",) and not isinstance(cible, int):
                    raise ErreurPC("volume application invalide")
                avant = _relire(lambda: backend.volume_app(nom, None), "app")
                res = backend.volume_app(nom, cible)
                if isinstance(avant, dict) and isinstance(avant.get("volume"), int):
                    etat.avant("app:" + str(avant.get("application") or nom), avant)
                out = {"application": nom, "apres": res}
                if isinstance(res, dict) and "verifie" in res:
                    out["verifie"] = bool(res["verifie"])
                    if res.get("message"):
                        out["message"] = res["message"]
                    elif not res["verifie"]:
                        out["message"] = f"Windows a gardé {res}"
                else:
                    out["verifie"] = False
                    out["message"] = "demandé, mais je n'ai pas pu vérifier"
                return out
            if sub == "sortie":
                if len(args) != 2:
                    raise ErreurPC("sortie attendue : casque, haut-parleurs ou un nom")
                voulu = _valider_nom(args[1], "sortie")
                avant = _relire(lambda: backend.sortie_audio(None), "sortie")
                res = backend.sortie_audio(voulu)
                if isinstance(avant, dict) and avant.get("id"):
                    etat.avant("sortie", avant)
                ok = isinstance(res, dict) and res.get("verifie") is True
                return _resultat(avant=avant, apres=res, verifie=ok,
                                 message="" if ok else "demandé, mais je n'ai pas pu vérifier")
            if sub == "sorties":
                if len(args) != 1:
                    raise ErreurPC("arguments sorties invalides")
                return {"sorties": backend.sorties_audio()}
            raise ErreurPC("commande son invalide")
        if cmd == "ecran":
            if sub == "luminosite":
                if len(args) != 2:
                    raise ErreurPC("luminosité attendue entre 10 et 100")
                v = _valider_int(args[1], 10, 100, "luminosité")
                return _regler(etat, "luminosite", backend.regler_luminosite, backend.luminosite, v,
                               conforme=lambda a, x: isinstance(a, dict)
                               and abs(int(a.get("luminosite", -999)) - x) <= 2)
            if sub == "theme":
                if len(args) != 2 or args[1].lower() not in ("sombre", "clair"):
                    raise ErreurPC("thème attendu sombre ou clair")
                v = args[1].lower()
                return _regler(etat, "theme", backend.theme, backend.theme, v,
                               conforme=lambda a, x: isinstance(a, dict) and a.get("theme") == x)
            if sub == "nuit":
                backend.ouvrir_settings("ms-settings:nightlight")
                return {"page": "ms-settings:nightlight", "message": "mode nuit : page Windows ouverte (pas d'API publique)"}
            raise ErreurPC("commande ecran invalide")
        if cmd == "fenetres":
            if sub == "lister":
                return {"fenetres": backend.fenetres()}
            if sub == "devant":
                if len(args) != 2:
                    raise ErreurPC("fenêtre attendue")
                return backend.activer_fenetre(_valider_nom(args[1], "fenêtre"))
            if sub == "reduire-tout":
                return backend.reduire_tout()
            if sub == "cote-a-cote":
                if len(args) != 3:
                    raise ErreurPC("deux fenêtres attendues")
                return backend.cote_a_cote(_valider_nom(args[1], "fenêtre"), _valider_nom(args[2], "fenêtre"))
            raise ErreurPC("commande fenetres invalide")
        if cmd == "lancer":
            if len(args) != 1:
                raise ErreurPC("nom d'application attendu")
            return _lancer_et_voir(backend, _valider_nom(args[0], "application"))
        if cmd == "capture":
            cible = None
            if len(args) == 2 and args[0] == "--fenetre":
                cible = _valider_nom(args[1], "fenêtre")
            elif args:
                raise ErreurPC("arguments capture invalides")
            if cible is None:
                visibles = backend.fenetres_visibles()
                if any(backend.fenetre_est_interdite(f) for f in visibles):
                    raise ErreurPC(BackendWindows._refus_capture_ecran(visibles))
            res = backend.capture(cible)
            if "fichier" in res:
                res.setdefault("carte", ':::carte {"type":"fichier","chemin":' + json.dumps(res["fichier"]) + '} :::')
            return res
        if cmd == "copier":
            if len(args) != 1:
                raise ErreurPC("texte à copier attendu")
            texte = _valider_texte(args[0])
            return {"copie": backend.copier(texte), "verifie": False}
        if cmd == "minuteur":
            if len(args) != 2:
                raise ErreurPC("minuteur <quand> <texte>")
            r = rappels.Rappels(rappels.dossier_par_defaut()).ajouter(args[0], args[1], maintenant=maintenant)
            return {"rappel": r}
        if cmd == "verrouiller":
            if args:
                raise ErreurPC("arguments verrouiller invalides")
            return backend.verrouiller()
        if cmd == "annuler":
            if len(args) > 1:
                raise ErreurPC("annuler [id]")
            return {"annules": annuler_plans(identifiant=args[0] if args else None)}
        if cmd == "remettre":
            if args:
                raise ErreurPC("arguments remettre invalides")
            return _remettre(backend, etat)
        if cmd == "fermer":
            forcer = False
            cible = None
            for a in args:
                if a == "--forcer":
                    forcer = True
                elif cible is None:
                    cible = _valider_nom(a, "fenêtre")
                else:
                    raise ErreurPC("arguments fermer invalides")
            if not cible:
                raise ErreurPC("fenêtre à fermer attendue")
            return backend.fermer(cible, forcer=forcer)
        if cmd == "veille":
            if args:
                raise ErreurPC("arguments veille invalides")
            return backend.veille()
        if cmd in ("arreter", "redemarrer"):
            if len(args) != 1:
                raise ErreurPC("délai attendu (2m à 24h)")
            secondes = parser_delai(args[0])
            type_plan = "arret" if cmd == "arreter" else "redemarrage"
            quand = maintenant + timedelta(seconds=secondes)
            plan = ecrire_plan(type_plan, quand, maintenant=maintenant)
            return {"plan": plan, "message": "MarexGen tiendra le délai ; si MarexGen est fermé, l'action n'aura pas lieu."}
        if cmd in ("wifi", "bluetooth", "avion"):
            if len(args) != 1 or args[0].lower() not in ("on", "off"):
                raise ErreurPC("état attendu : on ou off")
            cible = args[0].lower()
            if cmd == "avion":
                # Mode avion = Wi-Fi et Bluetooth coupés (pas le mode avion Windows).
                if cible == "on":
                    plan_w = ecrire_plan("wifi_on", maintenant + timedelta(minutes=5), maintenant=maintenant)
                    plan_b = ecrire_plan("bluetooth_on", maintenant + timedelta(minutes=5), maintenant=maintenant)
                    rw = _regler_radio(backend, "wifi", "off")
                    rb = _regler_radio(backend, "bluetooth", "off")
                    verifie = rw.get("verifie") is True and rb.get("verifie") is True
                    msg = "Mode avion : Wi-Fi et Bluetooth coupés, retour dans 5 min"
                    if not verifie:
                        details = [x.get("message") for x in (rw, rb) if x.get("message")]
                        msg = " ; ".join(details) if details else f"Windows a gardé {rw.get('apres')}/{rb.get('apres')}"
                    return {"wifi": rw.get("apres"), "bluetooth": rb.get("apres"),
                            "message": msg, "plans": [plan_w, plan_b], "verifie": verifie}
                rw = _regler_radio(backend, "wifi", "on")
                rb = _regler_radio(backend, "bluetooth", "on")
                annuler_plans_pour_type(("wifi_on", "bluetooth_on"))
                verifie = rw.get("verifie") is True and rb.get("verifie") is True
                out = {"wifi": rw.get("apres"), "bluetooth": rb.get("apres"), "verifie": verifie}
                if not verifie:
                    details = [x.get("message") for x in (rw, rb) if x.get("message")]
                    out["message"] = " ; ".join(details) if details else f"Windows a gardé {rw.get('apres')}/{rb.get('apres')}"
                return out
            if cible == "off" and cmd in ("wifi", "bluetooth"):
                plan = ecrire_plan(cmd + "_on", maintenant + timedelta(minutes=5), maintenant=maintenant)
                res = _regler_radio(backend, cmd, "off")
                out = {"radio": cmd, "etat": res.get("apres"), "plan": plan,
                       "message": "Retour automatique dans 5 min."}
                if res.get("verifie") is not None:
                    out["verifie"] = res.get("verifie")
                if res.get("verifie") is False:
                    out["message"] = res.get("message", f"Windows a gardé {res.get('apres')}")
                return out
            return _regler_radio(backend, cmd, cible)
        if cmd == "processeur":
            if len(args) != 1:
                raise ErreurPC("limite processeur (50 à 100) attendue")
            v = _valider_int(args[0], 50, 100, "limite processeur")
            avant = backend.processeur()
            etat.avant("processeur", dict(avant) if isinstance(avant, dict) else avant)
            apres = backend.processeur(valeur=v)
            if isinstance(apres, dict):
                verifie = apres.get("verifie")
                if verifie is None:
                    verifie = apres.get("secteur") == v and apres.get("batterie") == v
                message = apres.get("message", "")
            else:
                verifie = False
                message = ""
            if verifie is False and not message:
                message = f"Windows a gardé {apres}"
            return _resultat(avant=avant, apres=apres, verifie=verifie, message=message)
        if cmd == "economie":
            if len(args) != 1 or args[0].lower() not in ("on", "off"):
                raise ErreurPC("economie on ou off attendu")
            v = args[0].lower() == "on"
            avant = etat.ancienne("economie_precedent")
            res = backend.economie_mode(v, etat)
            message = res.get("message", "") if isinstance(res, dict) else ""
            verifie = res.get("verifie") if isinstance(res, dict) else None
            if verifie is None and isinstance(res, dict):
                attendu = SCHEME_MAX if v else avant
                if attendu:
                    verifie = str(res.get("actif", "")).lower() == str(attendu).lower()
                    if not verifie:
                        message = message or f"Windows a gardé {res.get('actif')}"
            if verifie is False and not message:
                message = f"Windows a gardé {res}"
            return _resultat(avant=avant, apres=res, verifie=verifie, message=message)
        if cmd == "lire-presse-papiers":
            if args:
                raise ErreurPC("arguments invalides")
            res = backend.lire_presse_papiers()
            res["texte"] = _masquer(str(res.get("texte") or ""))[:MAX_TEXTE]
            return res
        if cmd == "lire-fenetre":
            cible, debut = None, 0
            i = 0
            while i < len(args):
                if args[i] == "--fenetre" and i + 1 < len(args):
                    cible = _valider_nom(args[i + 1], "fenêtre"); i += 2
                elif args[i] == "--debut" and i + 1 < len(args):
                    debut = _valider_int(args[i + 1], 0, 10_000_000, "debut"); i += 2
                else:
                    raise ErreurPC("arguments lire-fenetre invalides")
            res = backend.lire_fenetre(cible, debut)
            res["texte"] = _masquer(str(res.get("texte") or ""))[:MAX_TEXTE]
            return res
    except ChoixFenetres as e:
        return {"choix": e.choix}
    except ErreurPC:
        raise
    except Erreur as e:
        raise ErreurPC(str(e))
    except Exception as e:
        raise ErreurPC(str(e)[:200] or "action impossible")
    raise ErreurPC("commande inconnue")


def _remettre(backend, etat):
    anciennes = etat.toutes()
    if not anciennes:
        return {"message": "aucun réglage à remettre aujourd'hui"}
    res = []
    for cle, valeur in anciennes.items():
        try:
            if cle == "volume":
                avant = backend.volume()
                v = valeur.get("volume") if isinstance(valeur, dict) else valeur
                v = _valider_int(v, 0, 100, "volume")
                backend.regler_volume(v)
                apres = backend.volume()
                ok = isinstance(apres, dict) and abs(int(apres.get("volume", -999)) - v) <= 1
                entree = {"reglage": "volume", "avant": avant, "apres": apres, "verifie": ok}
                if not ok:
                    entree["message"] = f"Windows a gardé {apres}"
                res.append(entree)
            elif cle == "muet":
                avant = backend.muet()
                voulu = valeur.get("muet") if isinstance(valeur, dict) else valeur == "on"
                backend.muet(bool(voulu))
                apres = backend.muet()
                ok = isinstance(apres, dict) and bool(apres.get("muet")) == bool(voulu)
                entree = {"reglage": "muet", "avant": avant, "apres": apres, "verifie": ok}
                if not ok:
                    entree["message"] = f"Windows a gardé {apres}"
                res.append(entree)
            elif cle == "luminosite":
                avant = backend.luminosite()
                v = valeur.get("luminosite") if isinstance(valeur, dict) else valeur
                v = _valider_int(v, 10, 100, "luminosité")
                backend.regler_luminosite(v)
                apres = backend.luminosite()
                ok = isinstance(apres, dict) and abs(int(apres.get("luminosite", -999)) - v) <= 2
                entree = {"reglage": "luminosite", "avant": avant, "apres": apres, "verifie": ok}
                if not ok:
                    entree["message"] = f"Windows a gardé {apres}"
                res.append(entree)
            elif cle == "theme":
                avant = backend.theme()
                v = valeur.get("theme") if isinstance(valeur, dict) else valeur
                backend.theme(v)
                apres = backend.theme()
                ok = isinstance(apres, dict) and apres.get("theme") == v
                entree = {"reglage": "theme", "avant": avant, "apres": apres, "verifie": ok}
                if not ok:
                    entree["message"] = f"Windows a gardé {apres}"
                res.append(entree)
            elif cle == "sortie":
                apres = backend.sortie_audio(valeur["id"])
                res.append({"reglage": "sortie", "apres": apres, "verifie": bool(apres.get("verifie"))})
            elif cle.startswith("app:"):
                nom_app = cle[4:]
                apres = backend.volume_app(nom_app, _valider_int(valeur.get("volume"), 0, 100, "volume"))
                if valeur.get("muet"):
                    apres = backend.volume_app(nom_app, "muet")
                res.append({"reglage": "volume de " + nom_app, "apres": apres,
                            "verifie": bool(apres.get("verifie"))})
            elif cle == "economie_precedent":
                r = backend.economie_mode(False, etat)
                res.append({"reglage": "economie", **r})
            elif cle == "processeur":
                avant = backend.processeur()
                if isinstance(valeur, dict):
                    s = _valider_int(valeur.get("secteur"), 50, 100, "limite processeur")
                    b = _valider_int(valeur.get("batterie"), 50, 100, "limite processeur")
                    apres = backend.processeur(valeur={"secteur": s, "batterie": b})
                    ok = isinstance(apres, dict) and apres.get("secteur") == s and apres.get("batterie") == b
                else:
                    v = _valider_int(valeur, 50, 100, "limite processeur")
                    apres = backend.processeur(valeur=v)
                    ok = isinstance(apres, dict) and apres.get("secteur") == v and apres.get("batterie") == v
                entree = {"reglage": "processeur", "avant": avant, "apres": apres, "verifie": ok}
                if not ok:
                    entree["message"] = f"écart après remise : Windows a gardé {apres}"
                res.append(entree)
        except Exception as e:
            res.append({"reglage": cle, "message": "demandé, mais je n'ai pas pu remettre : " + str(e)[:120]})
    etat.effacer()
    return {"remis": res}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        resultat = executer(argv)
        sortie = json.dumps(resultat, ensure_ascii=False)
        sys.stdout.write(sortie + "\n")
        return 0
    except (ErreurPC, Erreur) as e:
        sys.stdout.write(json.dumps({"erreur": str(e)}, ensure_ascii=False) + "\n")
        return 1
    except Exception as e:
        sys.stdout.write(json.dumps({"erreur": "action impossible : " + str(e)[:160]}, ensure_ascii=False) + "\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
