"""E-mails des invités externes : carton d'invitation HTML responsive, relances, rappels, modification, annulation,
remerciement, code de pointage. Une connexion SMTP par lot ; erreurs temporaires → nouvelle tentative (moteur
d'envoi), définitives → échec journalisé. Chaque e-mail porte un lien de désinscription en un clic (RFC 8058).
"""
import logging
import smtplib
import socket

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string
from django.utils import timezone

from . import liens, spirituel
from .models import EnvoiInvitation, Invitation

logger = logging.getLogger(__name__)
Type = EnvoiInvitation.Type
SURTITRES = {Type.INVITATION: "Invitation", Type.RELANCE: "Votre réponse est attendue",
             Type.RELANCE_MANUELLE: "Votre réponse est attendue", Type.PEUT_ETRE: "Confirmation",
             Type.RAPPEL: "Rappel", Type.MODIFICATION: "Information importante", Type.ANNULATION: "Annulation",
             Type.REMERCIEMENT: "Merci"}


def expediteur():
    adresse = getattr(settings, "INVITATIONS_FROM_EMAIL", "") or settings.DEFAULT_FROM_EMAIL or "ne-pas-repondre@abmci.com"
    return adresse if "<" in adresse else f"ABMCI · Alliance Connect <{adresse}>"


def configure():
    backend = settings.EMAIL_BACKEND
    return not backend.endswith("smtp.EmailBackend") or bool(settings.EMAIL_HOST)


def _logo():
    return liens.base() + settings.STATIC_URL + "invitations/logo-abmci-160.png"


def _application():
    try:
        from event.affiche import liens_application
        l = liens_application()
        return l.get("telechargement") or l.get("android") or l.get("ios") or ""
    except Exception:
        return ""


def _periode(ev):
    debut, fin = timezone.localtime(ev.date_debut), timezone.localtime(ev.date_fin)
    if debut.date() == fin.date():
        return spirituel.date_fr(ev.date_debut).capitalize(), f"{spirituel.heure_fr(ev.date_debut)} – {spirituel.heure_fr(ev.date_fin)}"
    return (f"Du {spirituel.date_fr(ev.date_debut)} au {spirituel.date_fr(ev.date_fin)}",
            f"À partir de {spirituel.heure_fr(ev.date_debut)}")


def _programme(ev):
    from event.models import ProgrammeItem
    lignes = []
    for p in ProgrammeItem.objects.filter(evenement=ev).order_by("debut")[:12]:
        detail = " · ".join(x for x in (f"{p.intervenant} ({p.fonction})" if p.fonction else p.intervenant, p.lieu) if x)
        lignes.append({"heure": spirituel.heure_fr(p.debut), "titre": p.titre, "detail": detail})
    return lignes


def contexte(invitation, envoi_type, titre, corps, details_envoi=None):
    """Contexte du gabarit pour un invité externe."""
    c, ev, x = invitation.campagne, invitation.evenement, invitation.externe
    v = spirituel.valeurs(c)
    v["prenom"] = x.prenom or ""
    jour, horaires = _periode(ev)
    page = liens.url_invitation(invitation)
    details = [{"libelle": "Organisé par", "valeur": v["organisateur"]},
               {"libelle": "Date", "valeur": jour}, {"libelle": "Horaires", "valeur": horaires},
               {"libelle": "Lieu", "valeur": ev.lieu, "lien": liens.itineraire(ev), "lien_texte": "Itinéraire"}]
    paragraphes, boutons, secondaires = [], [], []
    versets, programme = [], []
    if envoi_type == Type.INVITATION:
        message = spirituel.rendre(c.message, v)
        if x.prenom and x.prenom not in message[:80]:  # le modèle salue déjà l'invité : pas de double salutation
            paragraphes.append(f"Bonjour {x.prenom},")
        # Ligne vide → nouveau paragraphe ; simple retour à la ligne → <br> (gabarit)
        paragraphes += [p.strip() for p in message.split("\n\n") if p.strip()] or [corps]
        versets, programme = c.versets or [], _programme(ev)
    else:
        paragraphes.append(corps)
    if envoi_type in (Type.INVITATION, Type.RELANCE, Type.RELANCE_MANUELLE, Type.PEUT_ETRE):
        boutons = [{"texte": "Je viens", "url": liens.url_invitation(invitation, "acceptee"), "principal": True},
                   {"texte": "Peut-être", "url": liens.url_invitation(invitation, "peut_etre")},
                   {"texte": "Je ne peux pas", "url": liens.url_invitation(invitation, "declinee")}]
    elif envoi_type == Type.RAPPEL or (envoi_type == Type.MODIFICATION and invitation.statut == Invitation.Statut.ACCEPTEE):
        boutons = [{"texte": "Mon pass d'entrée", "url": page, "principal": True},
                   {"texte": "Itinéraire", "url": liens.itineraire(ev)}]
    elif envoi_type == Type.REMERCIEMENT and c.lien_medias:
        boutons = [{"texte": "Voir les médias", "url": c.lien_medias, "principal": True}]
        details = []
    elif envoi_type in (Type.ANNULATION, Type.REMERCIEMENT):
        details = [] if envoi_type == Type.REMERCIEMENT else details[:2]
    if envoi_type not in (Type.ANNULATION, Type.REMERCIEMENT):
        secondaires = [{"texte": "Ajouter à mon agenda", "url": f"{liens.base()}/api/v2/invitations/publique/"
                                                                    f"{liens.jeton(invitation)}/calendrier.ics"},
                       {"texte": "Voir l'invitation", "url": page}]
    expire = spirituel.date_fr(liens.expire_le(invitation))
    return {
        "sujet": titre, "preentete": corps[:140], "logo": _logo(),
        "image": (liens.base() + ev.banner.url) if ev.banner else "",
        "evenement": ev, "surtitre": SURTITRES.get(envoi_type, "Invitation"),
        "titre": ev.titre if envoi_type == Type.INVITATION else titre,
        "paragraphes": paragraphes, "versets": versets, "details": details, "programme": programme,
        "boutons": boutons, "note_boutons": "Votre réponse est enregistrée après confirmation sur la page qui s'ouvre."
        if envoi_type == Type.INVITATION else "", "liens_secondaires": secondaires,
        "application": _application() if envoi_type in (Type.INVITATION, Type.REMERCIEMENT) else "",
        "pied": f"Vous recevez cet e-mail car {v['organisateur']} vous a invité(e) à « {ev.titre} ». Votre lien "
                f"personnel est valable jusqu'au {expire} : ne le transférez pas.",
        "desinscription": f"{liens.url_invitation(invitation)}?desinscription=1",
    }


def texte_brut(ctx):
    lignes = [ctx["surtitre"].upper(), ctx["titre"], "", "\n\n".join(ctx["paragraphes"])]
    for v in ctx["versets"]:
        lignes += ["", f"« {v['texte']} » — {v['reference']}"]
    if ctx["details"]:
        lignes.append("")
        lignes += [f"{d['libelle']} : {d['valeur']}" for d in ctx["details"]]
    if ctx["programme"]:
        lignes += ["", "Programme :"] + [f"  {p['heure']}  {p['titre']}" for p in ctx["programme"]]
    for b in ctx["boutons"]:
        lignes.append(f"{b['texte']} : {b['url']}")
    for l in ctx["liens_secondaires"]:
        lignes.append(f"{l['texte']} : {l['url']}")
    lignes += ["", ctx["pied"], f"Ne plus recevoir ces e-mails : {ctx['desinscription']}"]
    return "\n".join(lignes)


def message(invitation, envoi_type, titre, corps, connexion=None):
    ctx = contexte(invitation, envoi_type, titre, corps)
    m = EmailMultiAlternatives(
        subject=titre if envoi_type != Type.INVITATION else f"Invitation · {invitation.evenement.titre}",
        body=texte_brut(ctx), from_email=expediteur(), to=[invitation.externe.email], connection=connexion,
        headers={"List-Unsubscribe": f"<{liens.base()}/api/v2/invitations/publique/{liens.jeton(invitation)}"
                                     f"/desinscription/>",
                 "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
                 "X-Entity-Ref-ID": f"invitation-{invitation.pk}-{envoi_type}"})
    m.attach_alternative(render_to_string("invitations/email.html", ctx), "text/html")
    return m


def _temporaire(exc):
    if isinstance(exc, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, socket.timeout, ConnectionError,
                        TimeoutError, OSError)) and not isinstance(exc, smtplib.SMTPRecipientsRefused):
        return True
    code = getattr(exc, "smtp_code", None)
    return isinstance(code, int) and 400 <= code < 500


def envoyer(lot):
    """lot : [(envoi, contenu)] d'invités externes → {envoi_id: {email, ok | erreur, temporaire}}."""
    if not lot:
        return {}
    if not configure():
        return {e.pk: {"email": "non configuré", "erreur": "serveur d'e-mail non configuré", "temporaire": False}
                for e, _ in lot}
    resultats = {}
    try:
        connexion = get_connection(fail_silently=False)
        connexion.open()
    except Exception as exc:
        logger.warning("Serveur d'e-mail indisponible : %s", exc)
        return {e.pk: {"erreur": str(exc)[:200], "temporaire": True} for e, _ in lot}
    try:
        for e, c in lot:
            try:
                message(e.invitation, e.type, c["titre"], c["corps"], connexion).send()
                resultats[e.pk] = {"email": "envoyé"}
            except Exception as exc:
                resultats[e.pk] = {"erreur": str(exc)[:200], "temporaire": _temporaire(exc)}
    finally:
        try:
            connexion.close()
        except Exception:
            pass
    return resultats


def envoyer_code(evenement, email, code):
    """Code de pointage à usage unique (page web du QR de l'événement)."""
    titre = f"Votre code de présence : {code}"
    corps = (f"Saisissez ce code sur la page de pointage de « {evenement.titre} » pour confirmer votre présence. "
             f"Il est valable 10 minutes et ne sert qu'une fois. Si vous n'êtes pas à l'origine de cette demande, "
             f"ignorez cet e-mail.")
    ctx = {"sujet": titre, "preentete": f"Code {code} · {evenement.titre}", "logo": _logo(), "image": "",
           "evenement": evenement, "surtitre": "Présence", "titre": code, "paragraphes": [corps], "versets": [],
           "details": [], "programme": [], "boutons": [], "liens_secondaires": [], "application": "",
           "pied": "Message automatique de pointage Alliance Connect.", "desinscription": ""}
    m = EmailMultiAlternatives(subject=titre, body=f"{titre}\n\n{corps}", from_email=expediteur(), to=[email])
    m.attach_alternative(render_to_string("invitations/email.html", ctx), "text/html")
    m.send(fail_silently=False)


def envoyer_annulation_simple(destinataires):
    """Événement supprimé : e-mail d'annulation aux invités externes (leurs invitations n'existent plus)."""
    if not destinataires or not configure():
        return 0
    n = 0
    for email, prenom, titre, corps in destinataires:
        ctx = {"sujet": titre, "preentete": corps[:140], "logo": _logo(), "image": "", "evenement": None,
               "surtitre": "Annulation", "titre": titre, "paragraphes": ([f"Bonjour {prenom},"] if prenom else []) + [corps],
               "versets": [], "details": [], "programme": [], "boutons": [], "liens_secondaires": [], "application": "",
               "pied": "Message automatique d'Alliance Connect.", "desinscription": ""}
        try:
            m = EmailMultiAlternatives(subject=titre, body=corps, from_email=expediteur(), to=[email])
            m.attach_alternative(render_to_string("invitations/email.html", ctx), "text/html")
            m.send(fail_silently=False)
            n += 1
        except Exception:
            logger.exception("Annulation non envoyée à un invité externe")
    return n
