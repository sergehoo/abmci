"""Attestations de présence (INN-14) : PDF délivré au participant dont la présence est enregistrée (QR scanné
ou pointage par l'équipe), une fois l'événement terminé.

Chaque attestation porte un code signé (clé secrète du serveur) et un QR menant à la page de vérification
`/attestations/<code>` : falsifier un nom ou un événement invalide la signature ; une présence retirée ensuite
rend l'attestation invalide."""
import io

import qrcode
from django.core import signing
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import escape
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .models import ParticipationEvenement

SEL = "attestation-presence"
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]


def date_longue(dt):
    d = timezone.localtime(dt)
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year}"


def nom_participant(p):
    u = p.fidele.user
    return (u.get_full_name() or u.username).strip()


def code_attestation(p):
    return signing.dumps({"p": p.pk}, salt=SEL, compress=True)


def attestation_valide(p):
    return bool(p and p.qr_code_scanned and p.evenement.date_fin <= timezone.now())


def participation_du_code(code):
    try:
        pk = int(signing.loads(code, salt=SEL)["p"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None
    p = ParticipationEvenement.objects.select_related("fidele__user", "evenement__eglise").filter(pk=pk).first()
    return p if attestation_valide(p) else None


def attestation_pdf(request, p):
    e = p.evenement
    code = code_attestation(p)
    url = request.build_absolute_uri(f"/attestations/{code}")
    tampon = io.BytesIO()
    largeur, hauteur = landscape(A4)
    c = canvas.Canvas(tampon, pagesize=(largeur, hauteur))
    c.setTitle(f"Attestation de présence — {e.titre}")
    c.setAuthor("ABMCI — Alliance Connect")
    c.setStrokeColorRGB(0.216, 0.188, 0.639)
    c.setLineWidth(3)
    c.rect(28, 28, largeur - 56, hauteur - 56)
    c.setFillColorRGB(0.216, 0.188, 0.639)
    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(largeur / 2, hauteur - 110, "ATTESTATION DE PRÉSENCE")
    c.setFont("Helvetica", 13)
    c.setFillColorRGB(0.3, 0.3, 0.35)
    c.drawCentredString(largeur / 2, hauteur - 135, "ABMCI — Alliance Connect")
    c.setFillColorRGB(0.06, 0.09, 0.16)
    c.setFont("Helvetica", 15)
    c.drawCentredString(largeur / 2, hauteur - 200, "Nous attestons que")
    c.setFont("Helvetica-Bold", 24)
    c.drawCentredString(largeur / 2, hauteur - 235, nom_participant(p)[:60])
    c.setFont("Helvetica", 15)
    c.drawCentredString(largeur / 2, hauteur - 270, "a participé à l'événement")
    c.setFont("Helvetica-Bold", 19)
    c.drawCentredString(largeur / 2, hauteur - 302, e.titre[:80])
    c.setFont("Helvetica", 14)
    lieu = ", ".join(x for x in [e.lieu, e.eglise.name if e.eglise_id else ""] if x)
    c.drawCentredString(largeur / 2, hauteur - 332, f"le {date_longue(e.date_debut)}" + (f" — {lieu}" if lieu else ""))
    c.setFont("Helvetica", 11)
    c.drawString(70, 95, f"Délivrée le {date_longue(timezone.now())} par la plateforme Alliance Connect.")
    c.drawString(70, 78, "Authenticité vérifiable en scannant le QR code ou à l'adresse :")
    c.setFont("Helvetica", 8)
    c.drawString(70, 64, url[:140])
    image = qrcode.make(url, box_size=6, border=1)
    flux = io.BytesIO()
    image.save(flux, format="PNG")
    flux.seek(0)
    c.drawImage(ImageReader(flux), largeur - 190, 55, width=120, height=120)
    c.showPage()
    c.save()
    resp = HttpResponse(tampon.getvalue(), content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="attestation-{e.code}.pdf"'
    resp["Cache-Control"] = "no-store"
    return resp


def verifier_attestation(request, code):
    """Page publique de vérification (non indexée) : valide / invalide, sans autre donnée personnelle."""
    p = participation_du_code(code)
    if p:
        e = p.evenement
        corps = (f"<h1>Attestation authentique ✔</h1><p><strong>{escape(nom_participant(p))}</strong> a participé à "
                 f"<strong>{escape(e.titre)}</strong>, le {escape(date_longue(e.date_debut))}"
                 + (f" ({escape(e.eglise.name)})" if e.eglise_id else "") + ".</p>")
        statut = 200
    else:
        corps = "<h1>Attestation non valide</h1><p>Ce code ne correspond à aucune présence enregistrée.</p>"
        statut = 404
    html = ("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
            "content=\"width=device-width,initial-scale=1\"><meta name=\"robots\" content=\"noindex,nofollow\">"
            "<title>Vérification d'attestation — ABMCI</title><style>body{font-family:system-ui,sans-serif;"
            "max-width:40rem;margin:3rem auto;padding:0 1rem;line-height:1.6;color:#0f172a}h1{color:#3730a3}</style>"
            f"</head><body>{corps}<p><small>ABMCI — Alliance Connect</small></p></body></html>")
    resp = HttpResponse(html, status=statut, content_type="text/html; charset=utf-8")
    resp["X-Robots-Tag"] = "noindex, nofollow"
    resp["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
    resp["Cache-Control"] = "no-store"
    return resp
