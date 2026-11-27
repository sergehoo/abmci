"""Reçus de dons (chaîne paiement → webhook → confirmation → reçu → rapprochement) : PDF A5 remis au seul
donateur, après confirmation Paystack. Aucune donnée bancaire ; référence de transaction pour le rapprochement."""
import io

from django.http import HttpResponse
from django.utils import timezone
from reportlab.pdfgen import canvas

from event.attestations import date_longue

LARGEUR, HAUTEUR = 420, 595  # A5 portrait


def montant(valeur, devise="XOF"):
    texte = f"{int(valeur):,}".replace(",", " ")
    return f"{texte} F CFA" if devise in ("XOF", "XAF") else f"{texte} {devise}"


def recu_pdf(don):
    tampon = io.BytesIO()
    c = canvas.Canvas(tampon, pagesize=(LARGEUR, HAUTEUR))
    c.setTitle(f"Reçu de don {don.reference}")
    c.setAuthor("ABMCI — Alliance Connect")
    c.setFillColorRGB(0.216, 0.188, 0.639)
    c.rect(0, HAUTEUR - 100, LARGEUR, 100, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(28, HAUTEUR - 50, "REÇU DE DON")
    c.setFont("Helvetica", 11)
    c.drawString(28, HAUTEUR - 72, "Église ABMCI — Alliance Connect")
    c.setFillColorRGB(0.06, 0.09, 0.16)
    y = HAUTEUR - 140
    paye = timezone.localtime(don.paid_at or don.created_at)
    donateur = "Donateur anonyme" if don.anonymous or don.user is None else (
        don.user.get_full_name() or don.user.username)
    lignes = [
        ("Donateur", donateur),
        ("Nature du don", don.category.name),
        ("Projet soutenu", don.campagne.titre if don.campagne_id else ""),
        ("Montant", montant(don.amount, don.currency)),
        ("Date du paiement", f"{date_longue(paye)} à {paye:%H:%M}"),
        ("Moyen de paiement", "Paystack (Mobile Money / carte)"),
        ("Référence de transaction", don.reference),
    ]
    for libelle, valeur in lignes:
        if not valeur:
            continue
        c.setFont("Helvetica", 10)
        c.setFillColorRGB(0.36, 0.39, 0.47)
        c.drawString(28, y, libelle)
        c.setFont("Helvetica-Bold", 12)
        c.setFillColorRGB(0.06, 0.09, 0.16)
        c.drawString(28, y - 16, str(valeur)[:58])
        y -= 44
    c.setFont("Helvetica-Oblique", 10)
    c.setFillColorRGB(0.36, 0.39, 0.47)
    c.drawString(28, 70, "« Dieu aime celui qui donne avec joie. » — 2 Corinthiens 9:7")
    c.drawString(28, 52, "Merci pour votre générosité.")
    c.showPage()
    c.save()
    reponse = HttpResponse(tampon.getvalue(), content_type="application/pdf")
    reponse["Content-Disposition"] = f'inline; filename="recu-{don.reference}.pdf"'
    reponse["Cache-Control"] = "private, no-store"
    return reponse
