"""Ciblage des invitations : résolution des cibles en fidèles, périmètre RBAC, déduplication, aperçu.

Règle de périmètre : les destinataires sont les fidèles actifs que l'organisateur peut gérer
(`evenements.update` sur leur assemblée, ou national). Une cible hors périmètre n'est jamais élargie : ses
membres hors périmètre sont comptés comme exclus dans l'aperçu.
"""
from collections import OrderedDict

from django.db.models import Q

from .models import CibleInvitation

PERMISSION = "evenements.update"
TYPES = {t.value for t in CibleInvitation.Type}


def eligibles():
    """Fidèles joignables : compte actif, fiche non supprimée, toujours membre."""
    from fidele.models import Fidele
    return (Fidele.objects.filter(user__is_active=True).exclude(is_deleted=1)
            .filter(Q(sortie__isnull=True) | Q(sortie=0)))


def _membres(type_, objet_id):
    """Fidèles éligibles d'une cible (sans restriction de périmètre)."""
    base = eligibles()
    if type_ == CibleInvitation.Type.INDIVIDU:
        return base.filter(pk=objet_id)
    if type_ == CibleInvitation.Type.ASSEMBLEE:
        return base.filter(eglise_id=objet_id)
    if type_ == CibleInvitation.Type.DEPARTEMENT:
        return base.filter(departement_id=objet_id)
    if type_ == CibleInvitation.Type.GROUPE:
        from communaute.models import Adhesion
        return base.filter(user_id__in=Adhesion.objects.filter(groupe_id=objet_id, statut=Adhesion.Statut.ACTIF)
                           .values("user_id"))
    if type_ == CibleInvitation.Type.COMMUNAUTE:
        return base
    return base.none()


def libelle(type_, objet_id):
    """Libellé lisible d'une cible, ou None si l'objet n'existe pas."""
    if type_ == CibleInvitation.Type.COMMUNAUTE:
        return "Toute la communauté"
    if type_ == CibleInvitation.Type.EXTERNE:
        from .models import InviteExterne
        x = InviteExterne.objects.filter(pk=objet_id).first()
        return x.nom_complet if x else None
    if type_ == CibleInvitation.Type.INDIVIDU:
        from fidele.models import Fidele
        f = Fidele.objects.select_related("user").filter(pk=objet_id).first()
        return (f.user.get_full_name() or f.user.username) if f else None
    if type_ == CibleInvitation.Type.ASSEMBLEE:
        from fidele.models import Eglise
        e = Eglise.objects.filter(pk=objet_id).first()
        return e.name if e else None
    if type_ == CibleInvitation.Type.DEPARTEMENT:
        from fidele.models import Department
        d = Department.objects.filter(pk=objet_id).first()
        return d.name if d else None
    if type_ == CibleInvitation.Type.GROUPE:
        from communaute.models import Groupe
        g = Groupe.objects.filter(pk=objet_id, actif=True).first()
        return g.nom if g else None
    return None


def normaliser(cibles):
    """Valide la liste [{type, id}] ; renvoie (cibles uniques [(type, id, libellé)], erreurs)."""
    sortie, erreurs, vues = [], [], set()
    for c in cibles or []:
        type_ = str((c or {}).get("type") or "")
        brut = (c or {}).get("id")
        if type_ not in TYPES:
            erreurs.append(f"Type de cible inconnu : {type_ or '—'}.")
            continue
        objet_id = None
        if type_ != CibleInvitation.Type.COMMUNAUTE:
            if not str(brut).isdigit():
                erreurs.append(f"Cible {type_} sans identifiant.")
                continue
            objet_id = int(brut)
        if (type_, objet_id) in vues:
            continue
        nom = libelle(type_, objet_id)
        if nom is None:
            erreurs.append(f"Cible introuvable ({type_} {objet_id}).")
            continue
        vues.add((type_, objet_id))
        sortie.append((type_, objet_id, nom))
    return sortie, erreurs


def _externes(cibles, perimetre_qs):
    """Externes ciblés ; un e-mail correspondant à un membre du périmètre devient une invitation de membre."""
    from .models import InviteExterne
    ids = [i for t, i, _n in cibles if t == CibleInvitation.Type.EXTERNE]
    contacts = {x.pk: x for x in InviteExterne.objects.filter(pk__in=ids)}
    emails = {x.email for x in contacts.values()}
    membres = dict(perimetre_qs.filter(user__email__in=emails).values_list("user__email", "pk")) if emails else {}
    membres = {e.lower(): f for e, f in membres.items()}
    return contacts, membres


def resoudre(cibles, grants, avec_externes=False):
    """Destinataires dédupliqués du périmètre : (OrderedDict fidele_id → [origines], bilan par cible) ;
    `avec_externes` : (membres, externes OrderedDict externe_id → [origines], bilan)."""
    perimetre_qs = grants.filter(eligibles(), PERMISSION)
    perimetre = set(perimetre_qs.values_list("pk", flat=True))
    contacts, membres_par_email = _externes(cibles, perimetre_qs)
    destinataires, externes, bilan = OrderedDict(), OrderedDict(), []
    for type_, objet_id, nom in cibles:
        if type_ == CibleInvitation.Type.EXTERNE:
            x = contacts.get(objet_id)
            if x is None:
                continue
            origine = f"externe:{objet_id}"
            membre = membres_par_email.get(x.email)
            if membre:  # déjà membre : invitation dans l'application (aucun e-mail en double)
                destinataires.setdefault(membre, []).append(origine)
            else:
                externes.setdefault(x.pk, []).append(origine)
            bilan.append({"type": type_, "id": objet_id, "libelle": nom, "membres": 1, "retenus": 1,
                          "hors_perimetre": 0, "membre": bool(membre), "desinscrit": bool(x.desinscrit_le)})
            continue
        ids = list(_membres(type_, objet_id).order_by("pk").values_list("pk", flat=True))
        retenus = [i for i in ids if i in perimetre]
        origine = f"{type_}:{objet_id}" if objet_id is not None else type_
        for i in retenus:
            destinataires.setdefault(i, []).append(origine)
        bilan.append({"type": type_, "id": objet_id, "libelle": nom, "membres": len(ids), "retenus": len(retenus),
                      "hors_perimetre": len(ids) - len(retenus)})
    if avec_externes:
        return destinataires, externes, bilan
    return destinataires, bilan


def apercu(cibles, grants, deja_invites=None, deja_externes=None, echantillon=20):
    """Aperçu avant envoi : totaux, doublons supprimés, exclusions, nouveaux par rapport aux déjà invités."""
    from fidele.models import Fidele

    from .models import InviteExterne
    destinataires, externes, bilan = resoudre(cibles, grants, avec_externes=True)
    deja, deja_x = set(deja_invites or []), set(deja_externes or [])
    total_brut = sum(b["retenus"] for b in bilan)
    contacts = InviteExterne.objects.filter(pk__in=list(externes))
    noms = (Fidele.objects.filter(pk__in=list(destinataires)[:500]).select_related("user", "eglise")
            .order_by("user__last_name", "user__first_name")[:echantillon])
    par_assemblee = {}
    for eglise in Fidele.objects.filter(pk__in=list(destinataires)).values_list("eglise__name", flat=True):
        cle = eglise or "Sans assemblée"
        par_assemblee[cle] = par_assemblee.get(cle, 0) + 1
    return {
        "total": len(destinataires) + len(externes),
        "membres": len(destinataires),
        "externes": len(externes),
        "externes_desinscrits": contacts.filter(desinscrit_le__isnull=False).count(),
        "externes_deja_membres": len([b for b in bilan if b.get("membre")]),
        "doublons": total_brut - len(destinataires) - len(externes),
        "hors_perimetre": sum(b["hors_perimetre"] for b in bilan),
        "nouveaux": len([i for i in destinataires if i not in deja]) + len([i for i in externes if i not in deja_x]),
        "deja_invites": len([i for i in destinataires if i in deja]) + len([i for i in externes if i in deja_x]),
        "cibles": bilan,
        "par_assemblee": sorted(({"assemblee": k, "total": v} for k, v in par_assemblee.items()),
                                key=lambda x: -x["total"]),
        "echantillon": [{"id": f.pk, "nom": f.user.get_full_name() or f.user.username,
                         "assemblee": f.eglise.name if f.eglise_id else None} for f in noms],
    }
