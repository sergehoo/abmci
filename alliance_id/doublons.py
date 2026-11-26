"""Détection des comptes suspectés en double, limitée au périmètre de consultation de l'administrateur."""
import unicodedata
from collections import defaultdict
from itertools import combinations

from .models import DecisionDoublon


def _norme(texte):
    texte = unicodedata.normalize("NFD", (texte or "").strip().lower())
    return " ".join("".join(c for c in texte if unicodedata.category(c) != "Mn").split())


def candidats(fideles, limite=200):
    """Paires (fidele_a, fidele_b, score, raisons) triées par score, hors paires déjà décidées."""
    fideles = [f for f in fideles if f.user_id and f.user.is_active]
    paires = defaultdict(lambda: [0, []])

    def ajouter(groupe, points, raison):
        if len(groupe) > 20:  # valeur trop commune (ex. téléphone générique) : ignorée
            return
        for a, b in combinations(sorted(groupe, key=lambda f: f.user_id), 2):
            p = paires[(a, b)]
            if raison not in p[1]:
                p[0] += points
                p[1].append(raison)

    par_tel, par_nom_naissance, par_nom_eglise, par_email = (defaultdict(list) for _ in range(4))
    for f in fideles:
        nom = _norme(f"{f.user.first_name} {f.user.last_name}")
        if f.phone:
            par_tel[str(f.phone)].append(f)
        if nom and f.birthdate:
            par_nom_naissance[(nom, f.birthdate)].append(f)
        if nom and f.eglise_id:
            par_nom_eglise[(nom, f.eglise_id)].append(f)
        local = (f.user.email or "").split("@")[0].lower()
        if len(local) >= 5:
            par_email[local].append(f)
    for g in par_tel.values():
        ajouter(g, 60, "Même téléphone")
    for g in par_nom_naissance.values():
        ajouter(g, 80, "Même nom et même date de naissance")
    for g in par_nom_eglise.values():
        ajouter(g, 40, "Même nom dans la même assemblée")
    for g in par_email.values():
        ajouter(g, 25, "Même identifiant d'e-mail")

    decidees = set(DecisionDoublon.objects.values_list("user_a_id", "user_b_id"))
    resultat = [(a, b, min(100, score), raisons) for (a, b), (score, raisons) in paires.items()
                if (a.user_id, b.user_id) not in decidees and score >= 40]
    resultat.sort(key=lambda x: -x[2])
    return resultat[:limite]
