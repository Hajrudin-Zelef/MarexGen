# commun-version.ps1 -- VERSION racine et empreinte des composants
# lourds (lot 19-4). Dot-source par les scripts de fabrication.
# ASCII pur (PowerShell 5.1 sans BOM).

# Lit VERSION a la racine, valide X.Y.Z, rend la chaine.
function LireVersionMarexGen {
    param([string]$RacineProjet)
    $chemin = Join-Path $RacineProjet "VERSION"
    if (-not (Test-Path $chemin)) {
        throw "Fichier VERSION absent a la racine du depot."
    }
    $version = (Get-Content -Raw $chemin).Trim()
    if ($version -notmatch "^[0-9]+\.[0-9]+\.[0-9]+$") {
        throw "VERSION illisible : '$version' (forme attendue : 1.2.3)."
    }
    return $version
}

# Empreinte des composants lourds : Python embarque, requirements.txt
# exact et version de Chromium embarque (nom du dossier chromium-*).
# Meme empreinte sur le PC et dans mise-a-jour.json : installateur
# leger. Sinon : installateur complet. Le meme calcul sert dans
# assembler-portable.ps1 (ecrit composants-lourds.txt) et publier.ps1.
function EmpreinteComposantsLourds {
    param([string]$RacineProjet, [string]$DossierPortable)
    $requirements = [System.IO.File]::ReadAllBytes(
        (Join-Path $RacineProjet "requirements.txt"))
    $chromium = ""
    $dossierPw = Join-Path $DossierPortable "ms-playwright"
    if (Test-Path $dossierPw) {
        $trouve = Get-ChildItem $dossierPw -Directory -Filter "chromium-*" |
            Sort-Object Name | Select-Object -First 1
        if ($trouve) { $chromium = $trouve.Name }
    }
    $entete = [System.Text.Encoding]::ASCII.GetBytes(
        "python=3.12.10`nchromium=$chromium`n")
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $sha.TransformBlock($entete, 0, $entete.Length, $null, 0) | Out-Null
        $sha.TransformFinalBlock($requirements, 0, $requirements.Length) | Out-Null
        return ([System.BitConverter]::ToString($sha.Hash) -replace "-", "").ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}
