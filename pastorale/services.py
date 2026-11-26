"""Rendez-vous pastoral : destinataires, notifications (sans contenu confidentiel) et présentation."""
import logging

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from rbac.models import RoleAssignment

from .models import Mode, RendezVous

logger = logging.getLogger(__name__)
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def quand(dt):
    if not dt:
        return "date à convenir"
    d = timezone.localtime(dt)
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} à {d:%H:%M}"


def nom(u):
    return (u.get_full_name() or u.username).strip() if u else ""


def pasteurs_de(eglise_id):
    """Personnes ayant un accès pastoral sur l'assemblée (rôle national compris)."""
    ids = set()
    for a in (RoleAssignment.objects.filter(is_active=True, user__is_active=True)
              .filter(Q(eglise_id=eglise_id) | Q(eglise__isnull=True)).select_related("role")):
        if "pastorale.view" in (a.role.permissions or []):
            ids.add(a.user_id)
    return ids


def notifier(user_ids, titre, corps, rdv):
    """Notification in-app + push, après validation de la transaction ; jamais bloquante."""
    ids = {i for i in user_ids if i}
    if not ids:
        return

    def envoyer():
        try:
            from abmci.services.notifications import push_inapp_notification
            push_inapp_notification(ids, type="RENDEZ_VOUS", title=titre, body=corps,
                                    data={"type": "RENDEZ_VOUS", "rendez_vous_id": str(rdv.pk)})
        except Exception:
            logger.exception("Notification de rendez-vous non envoyée (#%s)", rdv.pk)

    transaction.on_commit(envoyer)


def presenter(request, r, confidentiel=True):
    """`confidentiel` : inclut le message et les coordonnées (demandeur ou accès pastoral uniquement)."""
    data = {
        "id": r.pk, "statut": r.statut, "statut_label": r.get_statut_display(),
        "motif": r.motif, "motif_label": r.get_motif_display(),
        "mode": r.mode, "mode_label": Mode(r.mode).label,
        "debut": r.debut, "fin": r.fin, "quand": quand(r.debut),
        "lieu": r.creneau.lieu if r.creneau_id else "",
        "pasteur": nom(r.pasteur) or None,
        "eglise": {"id": r.eglise_id, "nom": r.eglise.name},
        "note_pasteur": r.note_pasteur,
        "lien_visio": r.lien_visio if r.statut == RendezVous.Statut.CONFIRME and r.mode == Mode.VISIO else "",
        "annulable": r.statut in RendezVous.ACTIFS and (r.debut is None or r.debut > timezone.now()),
        "created_at": r.created_at,
    }
    if confidentiel:
        data.update({"message": r.message, "telephone": r.telephone})
    return data
