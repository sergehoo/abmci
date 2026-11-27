"""Mentorat — accès, présentation et notifications (sans contenu confidentiel)."""
from abmci.services.acces import nom
from abmci.services.notifier import notifier_apres_commit
from pastorale.services import presenter as presenter_rdv
from rbac.services import resolve_grants, utilisateurs_avec

from .models import TYPES


def notifier(ids, titre, corps, **data):
    notifier_apres_commit(ids, "MENTORAT", titre, corps, {k: str(v) for k, v in data.items()})


def responsables(eglise_id):
    return utilisateurs_avec("pastorale.manage", eglise_id)


def pastorale(user, eglise_id, action="view"):
    return resolve_grants(user).has(f"pastorale.{action}", eglise_id)


def mentor_data(m, public=False):
    data = {"id": m.pk, "nom": nom(m.user), "domaines": m.domaines, "presentation": m.presentation, "eglise": m.eglise.name}
    if not public:
        data.update({"statut": m.statut, "statut_label": m.get_statut_display(), "capacite": m.capacite,
                     "disponible": m.disponible, "actifs": m.accompagnements.filter(statut="actif").count()})
    return data


def accompagnement_data(request, a, role):
    """role : « mentor », « mentore » ou « pastorale » (notes privées exclues pour le mentoré)."""
    objectifs = list(a.objectifs.all())
    notes = a.notes.select_related("auteur") if role != "mentore" else a.notes.filter(partagee=True).select_related("auteur")
    atteints = sum(1 for o in objectifs if o.atteint_le)
    return {
        "id": a.pk, "type": a.type, "type_label": dict(TYPES)[a.type], "statut": a.statut, "statut_label": a.get_statut_display(),
        "debut": a.debut, "fin": a.fin, "mentor": {"nom": nom(a.mentor.user), "id": a.mentor_id}, "mentore": {"nom": nom(a.mentore)},
        "progression": round(atteints * 100 / len(objectifs)) if objectifs else 0, "role": role,
        "cours_recommande": ({"slug": a.modele.cours_academy.formation.slug, "titre": a.modele.cours_academy.formation.nom}
                             if a.modele_id and a.modele.cours_academy_id else None),
        "objectifs": [{"id": o.pk, "titre": o.titre, "description": o.description, "echeance": o.echeance, "atteint_le": o.atteint_le}
                      for o in objectifs],
        "notes": [{"id": n.pk, "texte": n.texte, "partagee": n.partagee, "auteur": nom(n.auteur), "le": n.created_at} for n in notes],
        "rencontres": [{**presenter_rdv(request, r.rendez_vous, confidentiel=False), "sujet": r.sujet}
                       for r in a.rencontres.select_related("rendez_vous__eglise", "rendez_vous__pasteur", "rendez_vous__creneau")
                       .order_by("-rendez_vous__debut")],
    }
