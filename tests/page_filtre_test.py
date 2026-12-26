"""Lot 14d : le filtre est la seule sortie réseau du navigateur."""
import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import page_filtre  # noqa: E402
import page_securite as secu  # noqa: E402


def _echange(resolveur, requete, autoriser=True):
    """Serveur local (« site ») + filtre ; rend (réponse, requêtes reçues, refus)."""
    async def scenario():
        recues, refus = [], []

        async def site(lecteur, ecrivain):
            recues.append((await lecteur.readuntil(b"\r\n\r\n")).decode())
            ecrivain.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
            await ecrivain.drain()
            ecrivain.close()

        serveur = await asyncio.start_server(site, "127.0.0.1", 0)
        port = serveur.sockets[0].getsockname()[1]
        filtre = page_filtre.FiltreReseau(resolveur, autoriser, refus.append)
        await filtre.demarrer()
        lecteur, ecrivain = await asyncio.open_connection("127.0.0.1", filtre.port)
        ecrivain.write(requete.replace("PORT", str(port)).encode())
        reponse = await asyncio.wait_for(lecteur.read(), 5)
        ecrivain.close()
        await filtre.arreter()
        serveur.close()
        return reponse, recues, refus
    return asyncio.run(scenario())


def test_filtre_http_transmis_sans_entetes_de_proxy():
    reponse, recues, refus = _echange(
        lambda h: ["127.0.0.1"],
        "GET http://exemple.test:PORT/a?b=1 HTTP/1.1\r\nHost: exemple.test\r\n"
        "Proxy-Connection: keep-alive\r\n\r\n")
    assert reponse.endswith(b"ok") and not refus
    assert recues[0].startswith("GET /a?b=1 HTTP/1.1\r\n")
    assert "proxy" not in recues[0].lower() and "Connection: close" in recues[0]


@pytest.mark.parametrize("resolveur, requete", [
    (lambda h: ["192.168.1.1"], "CONNECT piege.test:443 HTTP/1.1\r\n\r\n"),
    (lambda h: ["8.8.8.8", "10.0.0.1"], "GET http://piege.test/ HTTP/1.1\r\n\r\n"),
    (None, "CONNECT 127.0.0.1:PORT HTTP/1.1\r\n\r\n"),
    (None, "CONNECT [::1]:PORT HTTP/1.1\r\n\r\n"),
    (None, "GET http://localhost:PORT/ HTTP/1.1\r\n\r\n"),
])
def test_filtre_refuse_le_reseau_local(resolveur, requete):
    reponse, recues, refus = _echange(resolveur, requete, autoriser=False)
    assert reponse == b"" and not recues and len(refus) == 1


def test_champs_sensibles_reconnus_par_leur_nom():
    for noms in (("cardnumber", ""), ("", "Numéro de carte"), ("cvc", ""), ("", "Mot de passe"), ("IBAN", "")):
        assert secu.champ_sensible("text", None, *noms), noms
    for noms in (("nom", "Nom"), ("carte_fidelite", "Carte de fidélité"), ("q", "Rechercher")):
        assert not secu.champ_sensible("text", None, *noms), noms


def test_filtre_tunnel_https():
    # Le contenu du tunnel n'est ni lu ni modifié.
    reponse, recues, refus = _echange(
        lambda h: ["127.0.0.1"], "CONNECT exemple.test:PORT HTTP/1.1\r\n\r\nGET /brut HTTP/1.1\r\n\r\n")
    assert reponse.startswith(b"HTTP/1.1 200 OK\r\n\r\n") and reponse.endswith(b"ok")
    assert recues == ["GET /brut HTTP/1.1\r\n\r\n"] and not refus
