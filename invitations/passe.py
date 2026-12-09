"""Pass d'entrée personnel (PDF A6 portrait) : QR signé scanné par l'agent d'accueil (console)."""
import io
from pathlib import Path

from django.utils import timezone
from django.utils.text import slugify
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A6
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from event import affiche

from . import liens, spirituel

INDIGO_FONCE, INDIGO, OR = HexColor("#1E1B4B"), HexColor("#4F46E5"), HexColor("#D4A72C")
GRIS, FOND = HexColor("#4B5563"), HexColor("#EEF0F7")


def nom_fichier(invitation):
    return f"pass-{slugify(invitation.evenement.titre)[:60] or invitation.evenement.code}.pdf"


def nom_titulaire(invitation):
    if invitation.fidele_id:
        u = invitation.fidele.user
        return u.get_full_name() or u.username
    return invitation.externe.nom_complet


def generer(invitation):
    affiche._polices()
    ev = invitation.evenement
    L, H = A6
    sortie = io.BytesIO()
    c = canvas.Canvas(sortie, pagesize=A6)
    c.setTitle(f"Pass — {ev.titre}")
    c.setAuthor("ABMCI · Alliance Connect")
    marge = 8 * mm

    # Bandeau
    c.setFillColor(INDIGO_FONCE)
    c.rect(0, H - 22 * mm, L, 22 * mm, stroke=0, fill=1)
    try:
        logo = Path(__file__).resolve().parent / "static" / "invitations" / "logo-abmci-160.png"  # léger (pass ~30 Ko)
        c.drawImage(str(logo), marge, H - 18 * mm, 14 * mm, 14 * mm, mask="auto", preserveAspectRatio=True)
    except OSError:
        pass
    c.setFillColor(white)
    c.setFont("Nunito-Bold", 11)
    c.drawString(marge + 17 * mm, H - 10.5 * mm, "PASS D'ENTRÉE")
    c.setFont("Nunito", 7.5)
    c.drawString(marge + 17 * mm, H - 15 * mm, "Alliance Biblique Missionnaire · Alliance Connect")

    # Événement
    y = H - 31 * mm
    c.setFillColor(INDIGO_FONCE)
    taille, lignes = affiche._titre_ajuste(ev.titre, L - 2 * marge, tailles=(15, 13.5, 12, 11), max_lignes=2)
    c.setFont("Nunito-Bold", taille)
    for ligne in lignes:
        c.drawString(marge, y, ligne)
        y -= taille * 0.42 * mm + 1.2 * mm
    jours, horaires = affiche.libelle_dates(ev)
    c.setFillColor(GRIS)
    c.setFont("Nunito", 8.2)
    for texte in (jours, horaires, *affiche._lignes(ev.lieu, "Nunito", 8.2, L - 2 * marge, 2)):
        c.drawString(marge, y, texte)
        y -= 4.2 * mm

    # QR
    cote = 46 * mm
    x_qr, y_qr = (L - cote) / 2, 27 * mm
    c.setFillColor(white)
    c.setStrokeColor(OR)
    c.setLineWidth(1.2)
    c.roundRect(x_qr - 3 * mm, y_qr - 3 * mm, cote + 6 * mm, cote + 6 * mm, 3 * mm, stroke=1, fill=1)
    affiche._qr(c, liens.url_pass(invitation), x_qr, y_qr, cote)

    # Titulaire
    c.setFillColor(FOND)
    c.roundRect(marge, 7 * mm, L - 2 * marge, 15 * mm, 2.5 * mm, stroke=0, fill=1)
    c.setFillColor(INDIGO_FONCE)
    c.setFont("Nunito-Bold", 10)
    c.drawCentredString(L / 2, 16 * mm, affiche._lignes(nom_titulaire(invitation), "Nunito-Bold", 10, L - 2 * marge - 4 * mm, 1)[0])
    c.setFillColor(GRIS)
    c.setFont("Nunito", 6.8)
    statut = "Invitation acceptée" if invitation.statut == "acceptee" else invitation.get_statut_display()
    c.drawCentredString(L / 2, 11.5 * mm, f"{statut} · pass personnel, non transférable")
    c.setFont("Nunito", 5.8)
    c.drawCentredString(L / 2, 3.5 * mm, f"Valable jusqu'au {spirituel.date_fr(liens.expire_le(invitation))} · "
                                         f"émis le {timezone.localtime().strftime('%d/%m/%Y %H:%M')}")
    c.showPage()
    c.save()
    return sortie.getvalue()
