"""Billets PDF : une page par billet, QR signé (contrôle d'accès), sans autre donnée personnelle que le
titulaire choisi à la commande."""
import io

import qrcode
from django.http import HttpResponse
from django.utils import timezone
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from event.attestations import date_longue

from .services import qr_billet

LARGEUR, HAUTEUR = 420, 595  # format A5 portrait


def billets_pdf(commande, billets):
    e = commande.evenement
    tampon = io.BytesIO()
    c = canvas.Canvas(tampon, pagesize=(LARGEUR, HAUTEUR))
    c.setTitle(f"Billets — {e.titre}")
    c.setAuthor("ABMCI — Alliance Connect")
    titulaire_defaut = (commande.user.get_full_name() or commande.user.username).strip() if commande.user else ""
    for b in billets:
        c.setFillColorRGB(0.216, 0.188, 0.639)
        c.rect(0, HAUTEUR - 90, LARGEUR, 90, stroke=0, fill=1)
        c.setFillColorRGB(1, 1, 1)
        c.setFont("Helvetica-Bold", 18)
        c.drawString(28, HAUTEUR - 45, "BILLET D'ENTRÉE")
        c.setFont("Helvetica", 11)
        c.drawString(28, HAUTEUR - 65, "ABMCI — Alliance Connect")
        c.setFillColorRGB(0.06, 0.09, 0.16)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(28, HAUTEUR - 125, e.titre[:42])
        c.setFont("Helvetica", 11)
        debut = timezone.localtime(e.date_debut)
        c.drawString(28, HAUTEUR - 147, f"{date_longue(e.date_debut)} à {debut:%H:%M}")
        lieu = ", ".join(x for x in [e.lieu, e.eglise.name if e.eglise_id else ""] if x)
        c.drawString(28, HAUTEUR - 165, lieu[:60])
        c.setFont("Helvetica-Bold", 13)
        c.drawString(28, HAUTEUR - 195, f"{b.categorie.nom}" + (f" — {b.categorie.prix} {b.categorie.devise}"
                                                                if b.categorie.prix else " — gratuit"))
        c.setFont("Helvetica", 11)
        c.drawString(28, HAUTEUR - 213, f"Titulaire : {(b.titulaire or titulaire_defaut)[:48]}")
        image = qrcode.make(qr_billet(b), box_size=8, border=2)
        flux = io.BytesIO()
        image.save(flux, format="PNG")
        flux.seek(0)
        c.drawImage(ImageReader(flux), (LARGEUR - 230) / 2, 120, width=230, height=230)
        c.setFont("Courier-Bold", 16)
        c.drawCentredString(LARGEUR / 2, 98, b.code)
        c.setFont("Helvetica", 8)
        c.drawCentredString(LARGEUR / 2, 70, f"Commande {commande.reference} — billet personnel, valable pour une seule entrée.")
        c.drawCentredString(LARGEUR / 2, 58, "Toute copie est détectée : seul le premier passage est accepté.")
        c.showPage()
    c.save()
    resp = HttpResponse(tampon.getvalue(), content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="billets-{commande.reference}.pdf"'
    resp["Cache-Control"] = "no-store"
    return resp
