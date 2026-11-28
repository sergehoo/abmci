"""Charge côté Django des salons de prière : délivrance des jetons LiveKit et diffusion de la Live Bible.

    python scripts/charge/jetons_salons.py http://127.0.0.1:8001 /chemin/jetons.json [navigations]

Mesures : latence de délivrance des jetons (p50/p95), connexions WebSocket ouvertes, latence de diffusion d'une
navigation de l'organisateur à tous les participants de son salon (p50/p95/max). Le serveur média (LiveKit) n'est
pas sollicité : son test de charge se fait avec `lk load-test` (deploy/livekit/README.md)."""
import asyncio
import json
import statistics
import sys
import time
import urllib.error
import urllib.request

import websockets


def centile(valeurs, p):
    if not valeurs:
        return None
    valeurs = sorted(valeurs)
    return round(valeurs[min(len(valeurs) - 1, int(len(valeurs) * p))] * 1000, 1)


def jeton_salle(base, salon, jwt):
    req = urllib.request.Request(f"{base}/api/v2/salons-priere/{salon}/jeton/", method="POST",
                                 headers={"Authorization": f"Bearer {jwt}", "Content-Type": "application/json"}, data=b"{}")
    debut = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
            return r.status, time.perf_counter() - debut
    except urllib.error.HTTPError as e:
        return e.code, time.perf_counter() - debut


async def jetons(base, donnees):
    taches = [asyncio.to_thread(jeton_salle, base, s["id"], j) for s in donnees["salons"] for j in s["jetons"]]
    resultats = []
    for i in range(0, len(taches), 50):  # 50 requêtes simultanées
        resultats += await asyncio.gather(*taches[i:i + 50])
    ok = [d for code, d in resultats if code == 200]
    codes = {}
    for code, _ in resultats:
        codes[code] = codes.get(code, 0) + 1
    return {"demandes": len(resultats), "codes": codes, "p50_ms": centile(ok, 0.5), "p95_ms": centile(ok, 0.95)}


async def connecter(base_ws, salon, jwts, erreurs, connexions):
    clients = []
    for jwt in jwts:
        debut = time.perf_counter()
        try:
            ws = await websockets.connect(f"{base_ws}/ws/salons/{salon}/bible/", max_size=2 ** 20, open_timeout=60)
            await ws.send(json.dumps({"type": "auth", "token": jwt}))
            premier = json.loads(await asyncio.wait_for(ws.recv(), 60))
            if premier.get("type") != "etat":
                erreurs.append(premier)
            clients.append(ws)
            connexions.append(time.perf_counter() - debut)
        except Exception as e:  # noqa: BLE001 — rapport de charge
            erreurs.append(repr(e))
    return clients


async def salon_live(clients, navigations, mesures, erreurs):
    if not clients:
        return 0
    try:
        organisateur = clients[0]
        for n in range(navigations):
            verset = 1 + n % 20
            depart = time.perf_counter()
            await organisateur.send(json.dumps({"type": "naviguer", "position": {
                "version": "LSG", "livre": "JHN", "chapitre": 3, "verset": verset}}))

            async def attendre(ws):
                while True:
                    m = json.loads(await asyncio.wait_for(ws.recv(), 30))
                    if m.get("type") == "etat" and (m.get("position") or {}).get("verset") == verset:
                        return time.perf_counter() - depart

            mesures += await asyncio.gather(*[attendre(ws) for ws in clients])
            await asyncio.sleep(0.5)
    except Exception as e:  # noqa: BLE001 — rapport de charge
        erreurs.append(repr(e))
    finally:
        await asyncio.gather(*[ws.close() for ws in clients], return_exceptions=True)
    return len(clients)


async def main():
    base, fichier = sys.argv[1], sys.argv[2]
    navigations = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    donnees = json.load(open(fichier))
    rapport = {"salons": len(donnees["salons"]), "participants": sum(len(s["jetons"]) for s in donnees["salons"])}
    rapport["jetons"] = await jetons(base, donnees)
    mesures, erreurs, connexions = [], [], []
    debut = time.perf_counter()
    groupes = await asyncio.gather(*[connecter(base.replace("http", "ws", 1), s["id"], s["jetons"], erreurs, connexions)
                                     for s in donnees["salons"]])
    rapport["connexions"] = {"ouvertes": sum(len(g) for g in groupes), "p50_ms": centile(connexions, 0.5),
                             "p95_ms": centile(connexions, 0.95), "duree_s": round(time.perf_counter() - debut, 1)}
    await asyncio.sleep(2)
    debut = time.perf_counter()
    connectes = await asyncio.gather(*[salon_live(g, navigations, mesures, erreurs) for g in groupes])
    rapport["live_bible"] = {"connexions": sum(connectes), "diffusions_recues": len(mesures),
                             "p50_ms": centile(mesures, 0.5), "p95_ms": centile(mesures, 0.95),
                             "max_ms": centile(mesures, 1.0),
                             "moyenne_ms": round(statistics.mean(mesures) * 1000, 1) if mesures else None,
                             "erreurs": len(erreurs), "exemple_erreur": erreurs[:2], "duree_s": round(time.perf_counter() - debut, 1)}
    print(json.dumps(rapport, ensure_ascii=False, indent=2))


asyncio.run(main())
