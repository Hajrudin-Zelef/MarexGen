"""Filtre réseau local du lot 14d : seule sortie du navigateur sans fenêtre.

``page.route`` de Playwright ne voit ni les redirections HTTP, ni les
WebSocket, ni les requêtes d'un service worker, et le navigateur refait sa
propre résolution DNS. Ici, chaque connexion est résolue UNE fois, contrôlée,
puis ouverte vers l'adresse contrôlée : une adresse du réseau local est
inatteignable, quel que soit le chemin pris par la page.

Ce n'est pas un proxy de déguisement : il tourne sur ce PC, n'ajoute aucun
en-tête et ne lit pas le contenu HTTPS (simple tunnel).
"""
import asyncio
import urllib.parse

import page_securite as secu

_ENTETES_RETIRES = {"connection", "proxy-connection", "proxy-authorization", "keep-alive"}


class FiltreReseau:
    def __init__(self, resolveur=None, autoriser_local_test=False, sur_refus=None):
        self.resolveur = resolveur
        self.autoriser_local_test = autoriser_local_test
        self.sur_refus = sur_refus
        self._serveur = None
        self._ecrivains = set()
        self.port = 0

    async def demarrer(self):
        self._serveur = await asyncio.start_server(self._client, "127.0.0.1", 0)
        self.port = self._serveur.sockets[0].getsockname()[1]

    async def arreter(self):
        if self._serveur is not None:
            self._serveur.close()
            self._serveur = None
        for ecrivain in list(self._ecrivains):
            ecrivain.close()

    async def _connecter(self, hote, port, url):
        boucle = asyncio.get_running_loop()
        adresses = await boucle.run_in_executor(
            None, secu.adresses_autorisees, hote, self.resolveur, self.autoriser_local_test)
        if not adresses:
            if self.sur_refus:
                self.sur_refus(url)
            return None
        for ip in adresses[:4]:
            try:
                return await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=6)
            except (OSError, asyncio.TimeoutError):
                continue
        return None

    async def _client(self, lecteur, ecrivain):
        self._ecrivains.add(ecrivain)
        distant = None
        try:
            tete = await asyncio.wait_for(lecteur.readuntil(b"\r\n\r\n"), timeout=30)
            premiere, *entetes = tete.decode("iso-8859-1").split("\r\n")
            methode, cible, version = premiere.split(" ", 2)
            tunnel = methode.upper() == "CONNECT"
            morceaux = urllib.parse.urlsplit("//" + cible if tunnel else cible)
            if not morceaux.hostname or (not tunnel and morceaux.scheme != "http"):
                return
            url = f"https://{cible}" if tunnel else cible
            connexion = await self._connecter(
                morceaux.hostname, morceaux.port or (443 if tunnel else 80), url)
            if connexion is None:
                return              # fermé sans réponse : le navigateur dit l'échec
            lu, distant = connexion
            self._ecrivains.add(distant)
            if tunnel:
                ecrivain.write(b"HTTP/1.1 200 OK\r\n\r\n")
            else:
                # Une seule requête par connexion : la suivante, peut-être
                # vers un autre site, repasse par le contrôle.
                chemin = urllib.parse.urlunsplit(("", "", morceaux.path or "/", morceaux.query, ""))
                gardes = [e for e in entetes if e and e.split(":", 1)[0].strip().lower() not in _ENTETES_RETIRES]
                distant.write("\r\n".join([f"{methode} {chemin} {version}", *gardes,
                                           "Connection: close", "", ""]).encode("iso-8859-1"))
            await asyncio.gather(self._copier(lecteur, distant), self._copier(lu, ecrivain, ferme=True))
        except (OSError, ValueError, asyncio.TimeoutError, asyncio.IncompleteReadError,
                asyncio.LimitOverrunError):
            pass
        finally:
            for e in (ecrivain, distant):
                if e is not None:
                    self._ecrivains.discard(e)
                    e.close()

    @staticmethod
    async def _copier(source, sortie, ferme=False):
        try:
            while donnees := await source.read(65536):
                sortie.write(donnees)
                await sortie.drain()
        except OSError:
            pass
        finally:
            if ferme:
                sortie.close()      # réponse finie : l'autre sens s'arrête aussi
