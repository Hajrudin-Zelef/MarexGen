# commun-version.ps1 -- VERSION racine et empreinte des composants
# lourds (lot 19-4, allegee au lot 19-6). Dot-source par les scripts
# de fabrication. ASCII pur (PowerShell 5.1 sans BOM).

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

# Empreinte des composants lourds : Python embarque et requirements.txt
# exact. Chromium n'y est plus (lot 19-6) : il n'est plus colle dans
# l'installateur, il se telecharge seulement si la personne le choisit.
# Meme empreinte sur le PC et dans mise-a-jour.json : installateur
# leger. Sinon : installateur complet (qui contient Python, plus
# Chromium). Le meme calcul sert dans assembler-portable.ps1 (ecrit
# composants-lourds.txt) et publier.ps1.
#
# Transition depuis les PC d'avant le lot 19-6 : leur
# composants-lourds.txt contient l'ancienne empreinte, avec la ligne
# chromium (voir EmpreinteComposantsLourdsAncienne). Elle ne sera
# jamais egale a la nouvelle, meme si Python n'a pas bouge : sans
# precaution cote appli, ces PC telechargeront l'installateur complet
# une fois pour rien (Python identique, juste le format qui change).
# Le complet ne contient plus Chromium, donc ce telechargement unique
# reste borne ; mais pour l'eviter, l'appli devrait accepter aussi
# l'ancienne empreinte quand elle correspond au Python et au
# requirements.txt deja sur le PC (le nom du dossier chromium-* est
# lisible dans ms-playwright, requirements.txt est a cote de l'exe).
# Une fois le leger passe, composants-lourds.txt est au nouveau format
# et la question ne se pose plus.
function EmpreinteComposantsLourds {
    param([string]$RacineProjet, [string]$DossierPortable)
    # DossierPortable garde pour les appels existants : l'empreinte ne
    # depend plus du contenu du paquet, seulement de Python et de
    # requirements.txt.
    $requirements = [System.IO.File]::ReadAllBytes(
        (Join-Path $RacineProjet "requirements.txt"))
    $entete = [System.Text.Encoding]::ASCII.GetBytes("python=3.12.10`n")
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $sha.TransformBlock($entete, 0, $entete.Length, $null, 0) | Out-Null
        $sha.TransformFinalBlock($requirements, 0, $requirements.Length) | Out-Null
        return ([System.BitConverter]::ToString($sha.Hash) -replace "-", "").ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}

# Ancienne empreinte (avant le lot 19-6), avec le nom du dossier
# Chromium embarque (chromium-*). Ne sert plus a fabriquer : elle
# permet de reconnaitre l'empreinte d'un PC installe avant ce lot
# (transition ci-dessus) et de la verifier a la main.
function EmpreinteComposantsLourdsAncienne {
    param([string]$RacineProjet, [string]$NomDossierChromium)
    $requirements = [System.IO.File]::ReadAllBytes(
        (Join-Path $RacineProjet "requirements.txt"))
    $entete = [System.Text.Encoding]::ASCII.GetBytes(
        "python=3.12.10`nchromium=$NomDossierChromium`n")
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $sha.TransformBlock($entete, 0, $entete.Length, $null, 0) | Out-Null
        $sha.TransformFinalBlock($requirements, 0, $requirements.Length) | Out-Null
        return ([System.BitConverter]::ToString($sha.Hash) -replace "-", "").ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
}
