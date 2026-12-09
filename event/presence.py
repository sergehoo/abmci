"""Présence intelligente aux événements : zones de géorepérage, états de présence, QR code dynamique signé.

Principes :
- la détection dans une zone (géorepérage natif du téléphone) ne valide JAMAIS la présence : elle invite à scanner le
  QR code de l'événement ; seule la validation du QR code marque la participation « présente » ;
- le serveur décide à chaque signal (pointage ouvert, déjà confirmé, refusé, terminé, position trop imprécise) et
  l'application programme des rappels locaux, annulés dès la confirmation, le refus, la sortie ou la fin ;
- les changements (confirmation sur un autre appareil, annulation, fin) sont propagés par FCM silencieux ;
- aucune position n'est conservée : seuls la distance arrondie, la précision et les horodatages le sont."""
import hashlib
import hmac
import logging
import time
from datetime import timedelta

from django.conf import settings
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from .models import AnnoncePresence, DetectionPresence, Evenement, ParticipationEvenement, ZonePresence

logger = logging.getLogger(__name__)

PRECISION_MAX_M = 500        # position plus imprécise : pas de notification (attendre un meilleur relevé)
TOLERANCE_MAX_M = 100        # marge accordée à l'imprécision GPS au-delà du rayon
HORIZON_HEURES = 24          # zones envoyées au téléphone : pointages ouverts dans les 24 h
MAX_ZONES = 18               # iOS surveille 20 régions par application : marge de 2
RAYON_ASSEMBLEE_M = 150
QR_PAS_S = 30                # le QR dynamique change toutes les 30 s…
QR_VALIDITE_PAS = 3          # … et reste valable 90 s (lecture lente, horloges décalées)
ANNONCE_HORIZON_JOURS = 7    # « prochain événement » annoncé s'il a lieu dans les 7 jours
RAPPELS_MAX = 24


# ------------------------------------------------------------------------------------------------ zones et fenêtres
def zone_de(evenement):
    """Zone de l'événement, ou celle de l'événement d'origine de sa série."""
    for e in (evenement, evenement.parent if evenement.parent_id else None):
        if e is None:
            continue
        try:
            return e.zone_presence
        except ZonePresence.DoesNotExist:
            continue
    return None


def fenetre(evenement, zone):
    """(ouverture, fermeture) du pointage : avant le début, jusqu'à N min après (jamais après la fin)."""
    ouverture = evenement.date_debut - timedelta(minutes=zone.ouverture_min)
    fermeture = min(evenement.date_debut + timedelta(minutes=zone.fermeture_min), evenement.date_fin)
    return ouverture, max(fermeture, ouverture)


def planning_rappels(zone, depuis, fermeture):
    """Minutes après la détection : rappels configurés, puis un rappel toutes les `intervalle_min` jusqu'à la
    fermeture du pointage (borné)."""
    restant = (fermeture - depuis).total_seconds() / 60
    rappels = sorted({int(m) for m in (zone.rappels or []) if str(m).isdigit() and 0 < int(m) <= restant})
    pas = max(int(zone.intervalle_min or 15), 5)
    suivant = (rappels[-1] if rappels else 0) + pas
    while suivant <= restant and len(rappels) < RAPPELS_MAX:
        rappels.append(suivant)
        suivant += pas
    return rappels[:RAPPELS_MAX]


def evenements_du_fidele(fidele):
    """Événements nationaux, de son assemblée, ou auxquels il est inscrit."""
    regles = Q(eglise__isnull=True) | Q(pk__in=ParticipationEvenement.objects.filter(fidele=fidele)
                                       .values("evenement_id"))
    if fidele.eglise_id:
        regles |= Q(eglise_id=fidele.eglise_id)
    return Evenement.objects.filter(regles)


def _point(zone):
    return {"latitude": zone.position.y, "longitude": zone.position.x}


def zones_pour(fidele, maintenant=None):
    """Zones à surveiller par le téléphone : événements dont le pointage s'ouvre dans les 24 h (et pas encore
    fermé), puis la zone de l'assemblée (annonce du prochain événement)."""
    maintenant = maintenant or timezone.now()
    candidats = (evenements_du_fidele(fidele)
                 .filter(date_debut__lte=maintenant + timedelta(hours=HORIZON_HEURES), date_fin__gte=maintenant)
                 .filter(Q(zone_presence__actif=True) | Q(parent__zone_presence__actif=True))
                 .select_related("parent", "eglise").order_by("date_debut")[:60])
    etats = {d.evenement_id: d for d in DetectionPresence.objects.filter(fidele=fidele,
                                                                         evenement_id__in=[e.pk for e in candidats])}
    confirmes = set(ParticipationEvenement.objects.filter(fidele=fidele, qr_code_scanned=True,
                                                          evenement_id__in=[e.pk for e in candidats])
                    .values_list("evenement_id", flat=True))
    zones = []
    for e in candidats:
        z = zone_de(e)
        if not z or not z.actif:
            continue
        ouverture, fermeture = fenetre(e, z)
        if fermeture < maintenant or ouverture > maintenant + timedelta(hours=HORIZON_HEURES):
            continue
        d = etats.get(e.pk)
        etat = "confirmee" if e.pk in confirmes else (d.etat if d else None)
        if etat in ("confirmee", "refusee"):
            continue  # plus rien à surveiller pour cet événement
        zones.append({
            "id": f"ev-{e.pk}", "type": "evenement", "evenement": e.pk, "code": e.code, "titre": e.titre,
            "lieu": z.libelle_lieu or e.lieu, **_point(z), "rayon_m": z.rayon_m,
            "debut": e.date_debut, "fin": e.date_fin, "ouverture": ouverture, "fermeture": fermeture,
            "rappels": [int(m) for m in (z.rappels or []) if str(m).isdigit()], "intervalle_min": z.intervalle_min,
            "qr_dynamique": z.qr_dynamique, "etat": etat,
        })
        if len(zones) >= MAX_ZONES - 1:
            break
    eglise = getattr(fidele, "eglise", None)
    if eglise is not None and eglise.location:
        zones.append({"id": f"as-{eglise.pk}", "type": "assemblee", "assemblee": eglise.pk, "titre": eglise.name,
                      "latitude": eglise.location.y, "longitude": eglise.location.x, "rayon_m": RAYON_ASSEMBLEE_M})
    return zones


# ------------------------------------------------------------------------------------------------ signaux
def _distance(zone, lat, lon):
    point = Point(float(lon), float(lat), srid=4326)
    d = ZonePresence.objects.filter(pk=zone.pk).annotate(d=Distance("position", point)).values_list("d", flat=True)
    return d[0].m if d else None


def _confirmee(fidele, evenement):
    return ParticipationEvenement.objects.filter(fidele=fidele, evenement=evenement, qr_code_scanned=True).exists()


def _evenement_info(e, zone=None):
    return {"evenement": e.pk, "code": e.code, "titre": e.titre, "lieu": (zone.libelle_lieu if zone else "") or e.lieu,
            "debut": e.date_debut, "fin": e.date_fin}


def signal(fidele, evenement, transition, lat=None, lon=None, precision=None, maintenant=None):
    """Signal du téléphone (« entree », « presence » ou « sortie ») pour un événement. Retourne la consigne :
    notifier (avec le planning des rappels), attendre, suspendre ou stop. Idempotent."""
    maintenant = maintenant or timezone.now()
    zone = zone_de(evenement)
    if zone is None or not zone.actif:
        return {"action": "stop", "raison": "inactive"}
    ouverture, fermeture = fenetre(evenement, zone)
    if _confirmee(fidele, evenement):
        return {"action": "stop", "raison": "confirmee"}
    detection = DetectionPresence.objects.filter(fidele=fidele, evenement=evenement).first()
    if detection and detection.etat == DetectionPresence.Etat.REFUSEE:
        return {"action": "stop", "raison": "refusee"}
    if maintenant > fermeture:
        return {"action": "stop", "raison": "terminee"}

    if transition == "sortie":
        if detection and detection.etat == DetectionPresence.Etat.DANS_ZONE:
            detection.etat, detection.derniere_sortie = DetectionPresence.Etat.HORS_ZONE, maintenant
            detection.save(update_fields=["etat", "derniere_sortie", "updated_at"])
        return {"action": "suspendre", "raison": "sortie"}

    distance = None
    if lat is not None and lon is not None:
        try:
            distance = _distance(zone, lat, lon)
        except (TypeError, ValueError):
            return {"action": "attendre", "raison": "position_invalide"}
        if precision is not None and float(precision) > PRECISION_MAX_M:
            return {"action": "attendre", "raison": "precision"}
        marge = min(float(precision or 0), TOLERANCE_MAX_M)
        if distance is not None and distance - marge > zone.rayon_m:
            return {"action": "attendre", "raison": "hors_zone", "distance_m": round(distance)}

    if maintenant < ouverture:
        return {"action": "attendre", "raison": "pas_encore_ouvert", "ouverture": ouverture, **_evenement_info(evenement, zone)}

    with transaction.atomic():
        try:
            detection, cree = DetectionPresence.objects.select_for_update().get_or_create(
                fidele=fidele, evenement=evenement, defaults={"premiere_entree": maintenant})
        except IntegrityError:
            detection, cree = DetectionPresence.objects.select_for_update().get(fidele=fidele, evenement=evenement), False
        nouvelle_entree = cree or detection.etat != DetectionPresence.Etat.DANS_ZONE
        detection.etat = DetectionPresence.Etat.DANS_ZONE
        detection.derniere_position = maintenant
        if nouvelle_entree:
            detection.derniere_entree = maintenant
            detection.entrees += 1
        if distance is not None:
            detection.distance_m = round(distance)
        if precision is not None:
            detection.precision_m = round(float(precision))
        detection.save()
    depuis = detection.derniere_entree or maintenant
    return {"action": "notifier" if nouvelle_entree else "maintenir", "raison": "dans_zone",
            **_evenement_info(evenement, zone), "fermeture": fermeture, "qr_dynamique": zone.qr_dynamique,
            "rappels": planning_rappels(zone, depuis, fermeture), "depuis": depuis}


def signal_assemblee(fidele, eglise, transition, lat=None, lon=None, precision=None, maintenant=None):
    """Entrée dans la zone de l'assemblée : l'événement dont le pointage est ouvert l'emporte ; sinon le prochain
    événement est annoncé une seule fois."""
    maintenant = maintenant or timezone.now()
    if transition == "sortie":
        return {"action": "aucune"}
    actifs = (Evenement.objects.filter(eglise=eglise, date_fin__gte=maintenant,
                                       date_debut__lte=maintenant + timedelta(hours=6))
              .filter(Q(zone_presence__actif=True) | Q(parent__zone_presence__actif=True)).order_by("date_debut"))
    for e in actifs:
        zone = zone_de(e)
        ouverture, fermeture = fenetre(e, zone)
        if ouverture <= maintenant <= fermeture:
            return signal(fidele, e, transition, lat, lon, precision, maintenant)
    prochain = (Evenement.objects.filter(Q(eglise=eglise) | Q(eglise__isnull=True), date_debut__gt=maintenant,
                                         date_debut__lte=maintenant + timedelta(days=ANNONCE_HORIZON_JOURS))
                .order_by("date_debut").first())
    if prochain is None:
        return {"action": "aucune"}
    try:
        with transaction.atomic():
            AnnoncePresence.objects.create(fidele=fidele, evenement=prochain)
    except IntegrityError:
        return {"action": "aucune", "raison": "deja_annonce"}
    return {"action": "annoncer", **_evenement_info(prochain)}


def refuser(fidele, evenement):
    detection, _ = DetectionPresence.objects.get_or_create(fidele=fidele, evenement=evenement)
    if detection.etat != DetectionPresence.Etat.CONFIRMEE:
        detection.etat = DetectionPresence.Etat.REFUSEE
        detection.save(update_fields=["etat", "updated_at"])
    notifier_stop([fidele.user_id], evenement, "refusee")
    return {"action": "stop", "raison": "refusee"}


def confirmer(fidele, evenement):
    """Appelé après un scan QR validé : état « confirmée » et annulation des rappels sur tous les appareils."""
    maintenant = timezone.now()
    detection, _ = DetectionPresence.objects.get_or_create(fidele=fidele, evenement=evenement)
    detection.etat, detection.confirmee_le, detection.stop_envoye = DetectionPresence.Etat.CONFIRMEE, maintenant, True
    detection.save(update_fields=["etat", "confirmee_le", "stop_envoye", "updated_at"])
    notifier_stop([fidele.user_id], evenement, "confirmee")
    try:  # rappels et relances d'invitation arrêtés eux aussi
        from invitations.services import sur_presence_confirmee
        sur_presence_confirmee(fidele, evenement)
    except Exception:
        logger.exception("Arrêt des rappels d'invitation non effectué")


# ------------------------------------------------------------------------------------------------ FCM silencieux
def _envoyer_donnees(cibles, donnees):
    """Messages FCM de données seules (sans bannière) : l'application annule ou recalcule ses rappels."""
    try:
        from firebase_admin import messaging

        from abmci.notifications.fcm import _ensure_initialized, _str_dict, is_configured
        if not is_configured():
            return 0
        _ensure_initialized()
        messages = [messaging.Message(
            data=_str_dict(donnees), topic=c,
            android=messaging.AndroidConfig(priority="high", ttl=3600),
            apns=messaging.APNSConfig(headers={"apns-priority": "5", "apns-push-type": "background"},
                                      payload=messaging.APNSPayload(aps=messaging.Aps(content_available=True))))
            for c in cibles]
        envoyes = 0
        for i in range(0, len(messages), 500):
            envoyes += messaging.send_each(messages[i:i + 500]).success_count
        return envoyes
    except Exception:
        logger.exception("Message de présence non envoyé")
        return 0


def notifier_stop(user_ids, evenement, raison):
    ids = sorted({u for u in user_ids if u})
    if not ids:
        return
    donnees = {"type": "presence", "action": "stop", "evenement": evenement.pk, "raison": raison}
    transaction.on_commit(lambda: _envoyer_donnees([f"user_{u}" for u in ids], donnees))


def notifier_zones(evenement):
    """Zone créée, modifiée ou désactivée : les téléphones concernés rechargent leurs zones."""
    topic = f"eglise_{evenement.eglise_id}" if evenement.eglise_id else "events"
    donnees = {"type": "presence", "action": "zones", "evenement": evenement.pk}
    transaction.on_commit(lambda: _envoyer_donnees([topic], donnees))


def arreter_pour_evenement(evenement, raison):
    """Événement supprimé, annulé ou zone désactivée : annulation des rappels des personnes détectées."""
    confirmes = ParticipationEvenement.objects.filter(evenement=evenement, qr_code_scanned=True).values("fidele_id")
    ids = list(DetectionPresence.objects.filter(evenement=evenement, stop_envoye=False)
               .exclude(etat=DetectionPresence.Etat.CONFIRMEE).exclude(fidele_id__in=confirmes)
               .values_list("fidele__user_id", flat=True))
    DetectionPresence.objects.filter(evenement=evenement).update(stop_envoye=True)
    notifier_stop(ids, evenement, raison)


def suivre(maintenant=None):
    """Tâche périodique : pour les pointages fermés, annule les rappels encore programmés (une seule fois)."""
    maintenant = maintenant or timezone.now()
    n = 0
    for d in (DetectionPresence.objects.filter(stop_envoye=False)
              .exclude(etat__in=[DetectionPresence.Etat.CONFIRMEE, DetectionPresence.Etat.REFUSEE])
              .select_related("evenement__parent", "fidele")):
        zone = zone_de(d.evenement)
        if zone is None or fenetre(d.evenement, zone)[1] < maintenant or not zone.actif:
            notifier_stop([d.fidele.user_id], d.evenement, "terminee")
            DetectionPresence.objects.filter(pk=d.pk).update(stop_envoye=True)
            n += 1
    return n


# ------------------------------------------------------------------------------------------------ QR dynamique signé
def _signature(code, pas):
    cle = hashlib.sha256(f"presence-qr:{settings.SECRET_KEY}".encode()).digest()
    return hmac.new(cle, f"{code}:{pas}".encode(), hashlib.sha256).hexdigest()[:20]


SCAN_AVANT_MIN = 15  # pointage possible 15 min avant le début (ou à l'ouverture de la zone)…
SCAN_APRES_MIN = 6 * 60  # … et jusqu'à 6 h après la fin


def fenetre_scan(evenement):
    """Fenêtre de pointage (scan dans l'application, page web, pass à l'accueil) : mêmes règles partout."""
    zone = zone_de(evenement)
    avant = max(SCAN_AVANT_MIN, zone.ouverture_min if zone is not None and zone.actif else 0)
    return (evenement.date_debut - timedelta(minutes=avant),
            evenement.date_fin + timedelta(minutes=SCAN_APRES_MIN))


def url_qr(evenement, pas=None, signature=None):
    """Adresse encodée dans le QR de l'événement : lisible par l'appareil photo (page web ou application)."""
    from django.conf import settings
    base = (getattr(settings, "URL_PUBLIQUE", "") or settings.SITE_URL.rsplit("/api", 1)[0]).rstrip("/")
    return f"{base}/q/{evenement.code}" + (f"?d={pas}.{signature}" if pas is not None else "")


def qr_dynamique(evenement, instant=None):
    """QR affiché sur place, renouvelé toutes les 30 s : adresse /q/<code>?d=<pas>.<signature> (lisible par
    l'appareil photo ; la forme « ABMCI1:<code>:<pas>:<signature> » reste acceptée)."""
    pas = int((instant or time.time()) // QR_PAS_S)
    return {"contenu": url_qr(evenement, pas, _signature(evenement.code, pas)),
            "expire_dans": QR_PAS_S - int((instant or time.time()) % QR_PAS_S)}


def lire_qr(contenu):
    """(code, pas, signature) d'un contenu de QR d'événement : adresse /q/<code>[?d=<pas>.<sig>], forme
    « ABMCI1:… » ou code seul ; (None, None, None) si illisible."""
    import re
    from urllib.parse import parse_qs, urlparse
    texte = str(contenu or "").strip()
    if texte.startswith("ABMCI1:"):
        try:
            _p, code, pas, signature = texte.split(":")
            return code, int(pas), signature
        except ValueError:
            return None, None, None
    if texte.startswith("http"):
        u = urlparse(texte)
        m = re.search(r"/q/(EV\d+)/?$", u.path)
        if not m:
            return None, None, None
        d = (parse_qs(u.query).get("d") or [""])[0]
        pas, _, signature = d.partition(".")
        return m.group(1), (int(pas) if pas.isdigit() and signature else None), (signature or None)
    return (texte, None, None) if re.fullmatch(r"EV\d+", texte) else (None, None, None)


def qr_svg(contenu, taille_mm=None):
    """QR code vectoriel (SVG) noir sur blanc, avec la marge de sécurité réglementaire (4 modules)."""
    import io

    import qrcode
    import qrcode.image.svg
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4,
                       image_factory=qrcode.image.svg.SvgPathFillImage)
    qr.add_data(contenu)
    qr.make(fit=True)
    sortie = io.BytesIO()
    qr.make_image().save(sortie)
    return sortie.getvalue().decode()


def verifier_qr(contenu, instant=None):
    """Code de l'événement si le QR dynamique est authentique et récent, sinon None."""
    code, pas, signature = lire_qr(contenu)
    if code is None or pas is None or not signature:
        return None
    actuel = int((instant or time.time()) // QR_PAS_S)
    if not (actuel - QR_VALIDITE_PAS < pas <= actuel + 1):
        return None
    return code if hmac.compare_digest(signature, _signature(code, pas)) else None
