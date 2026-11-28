"""Charge côté Django des salons de prière : délivrance des jetons LiveKit et diffusion de la Live Bible.

    python scripts/charge/jetons_salons.py http://127.0.0.1:8001 /chemin/jetons.json [navigations] [processus]

`processus` > 1 répartit les salons entre plusieurs processus clients (un seul processus Python sature avant le
serveur au-delà de quelques centaines de connexions). La première navigation de chaque salon (mise en route) est
mesurée à part : les centiles « régime établi » portent sur les suivantes.

Mesures : latence de délivrance des jetons (p50/p95), connexions WebSocket ouvertes, latence de diffusion d'une
navigation de l'organisateur à tous les participants de son salon (p50/p95/max). Le serveur média (LiveKit) n'est
pas sollicité : son test de charge se fait avec `lk load-test` (deploy/livekit/README.md)."""
import asyncio
import json
import os
import statistics
import subprocess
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
        with urllib.request.urlopen(req, timeout=120) as r:
            r.read()
            return r.status, time.perf_counter() - debut
    except urllib.error.HTTPError as e:
        return e.code, time.perf_counter() - debut
    except OSError as e:  # connexion fermée ou délai dépassé : compté, sans interrompre la mesure
        return type(e).__name__, time.perf_counter() - debut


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


async def salon_live(clients, navigations, mesures, premieres, erreurs):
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

            durees = await asyncio.gather(*[attendre(ws) for ws in clients])
            (premieres if n == 0 else mesures).extend(durees)
            await asyncio.sleep(0.5)
    except Exception as e:  # noqa: BLE001 — rapport de charge
        erreurs.append(repr(e))
    finally:
        await asyncio.gather(*[ws.close() for ws in clients], return_exceptions=True)
    return len(clients)


async def mesurer(base, donnees, navigations):
    """Mesures brutes d'un processus client (listes de durées en secondes)."""
    brut = {"jetons": [], "codes": {}, "connexions": [], "mesures": [], "premieres": [], "erreurs": [], "connectes": 0}
    taches = [asyncio.to_thread(jeton_salle, base, s["id"], j) for s in donnees["salons"] for j in s["jetons"]]
    lot = int(os.getenv("CHARGE_CONCURRENCE", "10"))  # requêtes HTTP simultanées par processus client
    for i in range(0, len(taches), lot):
        for code, d in await asyncio.gather(*taches[i:i + lot]):
            brut["codes"][str(code)] = brut["codes"].get(str(code), 0) + 1
            if code == 200:
                brut["jetons"].append(d)
    debut = time.perf_counter()
    groupes = await asyncio.gather(*[connecter(base.replace("http", "ws", 1), s["id"], s["jetons"], brut["erreurs"], brut["connexions"])
                                     for s in donnees["salons"]])
    brut["duree_connexion_s"] = round(time.perf_counter() - debut, 1)
    await asyncio.sleep(2)
    brut["connectes"] = sum(await asyncio.gather(*[salon_live(g, navigations, brut["mesures"], brut["premieres"], brut["erreurs"])
                                                   for g in groupes]))
    brut["erreurs"] = [e if isinstance(e, str) else json.dumps(e) for e in brut["erreurs"]]
    return brut


def rapport(brut_liste, salons, participants):
    tout = {k: [x for b in brut_liste for x in b[k]] for k in ("jetons", "connexions", "mesures", "premieres", "erreurs")}
    codes = {}
    for b in brut_liste:
        for c, n in b["codes"].items():
            codes[c] = codes.get(c, 0) + n
    m = tout["mesures"]
    return {"salons": salons, "participants": participants, "processus_clients": len(brut_liste),
            "jetons": {"demandes": sum(codes.values()), "codes": codes, "p50_ms": centile(tout["jetons"], 0.5), "p95_ms": centile(tout["jetons"], 0.95)},
            "connexions": {"ouvertes": len(tout["connexions"]), "p50_ms": centile(tout["connexions"], 0.5),
                           "p95_ms": centile(tout["connexions"], 0.95), "duree_s": max(b["duree_connexion_s"] for b in brut_liste)},
            "live_bible": {"connexions": sum(b["connectes"] for b in brut_liste), "diffusions_recues": len(m) + len(tout["premieres"]),
                           "mise_en_route_p95_ms": centile(tout["premieres"], 0.95),
                           "regime_etabli": {"diffusions": len(m), "p50_ms": centile(m, 0.5), "p95_ms": centile(m, 0.95),
                                             "p99_ms": centile(m, 0.99), "max_ms": centile(m, 1.0),
                                             "moyenne_ms": round(statistics.mean(m) * 1000, 1) if m else None},
                           "erreurs": len(tout["erreurs"]), "exemple_erreur": tout["erreurs"][:2]}}


def main():
    base, fichier = sys.argv[1], sys.argv[2]
    navigations = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    processus = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    donnees = json.load(open(fichier))
    salons = donnees["salons"]
    tranche = os.getenv("CHARGE_TRANCHE")
    if tranche:  # processus enfant : sa part des salons, mesures brutes sur la sortie standard
        i, n = map(int, tranche.split("/"))
        print(json.dumps(asyncio.run(mesurer(base, {"salons": salons[i::n]}, navigations))))
        return
    if processus <= 1:
        bruts = [asyncio.run(mesurer(base, donnees, navigations))]
    else:
        enfants = [subprocess.Popen([sys.executable, *sys.argv[:4]], stdout=subprocess.PIPE, text=True,
                                    env={**os.environ, "CHARGE_TRANCHE": f"{i}/{processus}"}) for i in range(processus)]
        bruts = [json.loads(e.communicate()[0]) for e in enfants]
    print(json.dumps(rapport(bruts, len(salons), sum(len(s["jetons"]) for s in salons)), ensure_ascii=False, indent=2))


main()
