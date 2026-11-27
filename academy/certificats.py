"""Certificats Alliance Academy : PDF avec QR menant à la page publique de vérification `/certificats/<code>`
(code aléatoire non devinable ; un certificat révoqué n'est plus reconnu)."""
import io

import qrcode
from django.http import HttpResponse
from django.utils.html import escape
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from abmci.services.acces import nom
from event.attestations import date_longue

from .models import Certificat


def certificat_pdf(request, cert):
    i = cert.inscription
    formation = i.cours.formation
    url = request.build_absolute_uri(f"/certificats/{cert.code}")
    tampon = io.BytesIO()
    largeur, hauteur = landscape(A4)
    c = canvas.Canvas(tampon, pagesize=(largeur, hauteur))
    c.setTitle(f"Certificat — {formation.nom}")
    c.setAuthor("ABMCI — Alliance Academy")
    c.setStrokeColorRGB(0.216, 0.188, 0.639)
    c.setLineWidth(3)
    c.rect(28, 28, largeur - 56, hauteur - 56)
    c.setLineWidth(1)
    c.rect(36, 36, largeur - 72, hauteur - 72)
    c.setFillColorRGB(0.216, 0.188, 0.639)
    c.setFont("Helvetica-Bold", 30)
    c.drawCentredString(largeur / 2, hauteur - 110, "CERTIFICAT DE RÉUSSITE")
    c.setFont("Helvetica", 13)
    c.setFillColorRGB(0.3, 0.3, 0.35)
    c.drawCentredString(largeur / 2, hauteur - 135, "ABMCI — Alliance Academy")
    c.setFillColorRGB(0.06, 0.09, 0.16)
    c.setFont("Helvetica", 15)
    c.drawCentredString(largeur / 2, hauteur - 195, "Ce certificat est décerné à")
    c.setFont("Helvetica-Bold", 24)
    c.drawCentredString(largeur / 2, hauteur - 230, nom(i.user)[:60])
    c.setFont("Helvetica", 15)
    c.drawCentredString(largeur / 2, hauteur - 265, "pour avoir suivi et validé le parcours")
    c.setFont("Helvetica-Bold", 19)
    c.drawCentredString(largeur / 2, hauteur - 297, formation.nom[:80])
    c.setFont("Helvetica", 13)
    mention = f"Délivré le {date_longue(cert.delivre_le)}" + (f" — résultat moyen aux évaluations : {cert.note} %" if cert.note is not None else "")
    c.drawCentredString(largeur / 2, hauteur - 327, mention)
    c.setFont("Helvetica", 10)
    c.drawString(70, 95, f"Certificat n° {cert.code}")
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
    resp["Content-Disposition"] = f'attachment; filename="certificat-{formation.slug}.pdf"'
    resp["Cache-Control"] = "no-store"
    return resp


def verifier_certificat(request, code):
    cert = (Certificat.objects.select_related("inscription__user", "inscription__cours__formation")
            .filter(code=code, revoque=False).first())
    if cert:
        corps = (f"<h1>Certificat authentique ✔</h1><p><strong>{escape(nom(cert.inscription.user))}</strong> a validé le "
                 f"parcours <strong>{escape(cert.inscription.cours.formation.nom)}</strong> (certificat délivré le "
                 f"{escape(date_longue(cert.delivre_le))}).</p>")
        statut = 200
    else:
        corps = "<h1>Certificat non valide</h1><p>Ce code ne correspond à aucun certificat en vigueur.</p>"
        statut = 404
    html = ("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
            "content=\"width=device-width,initial-scale=1\"><meta name=\"robots\" content=\"noindex,nofollow\">"
            "<title>Vérification de certificat — ABMCI</title><style>body{font-family:system-ui,sans-serif;"
            "max-width:40rem;margin:3rem auto;padding:0 1rem;line-height:1.6;color:#0f172a}h1{color:#3730a3}</style>"
            f"</head><body>{corps}<p><small>ABMCI — Alliance Academy</small></p></body></html>")
    resp = HttpResponse(html, status=statut, content_type="text/html; charset=utf-8")
    resp["X-Robots-Tag"] = "noindex, nofollow"
    resp["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
    resp["Cache-Control"] = "no-store"
    return resp
