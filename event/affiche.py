"""Affiche A4 portrait « Confirmez votre présence » (PDF vectoriel prêt à imprimer) générée depuis les données réelles
de l'événement : logo ABMCI, visuel officiel (ou dégradé de repli), titre, catégorie, dates, horaires et lieu, QR code
de présence existant (contenu inchangé : le code de l'événement, mêmes règles de validation), instructions et accès
au téléchargement de l'application par ses seuls liens officiels."""
import io
from datetime import timedelta
from pathlib import Path

from django.core.files.storage import default_storage
from django.utils import timezone
from django.utils.text import slugify
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ACTIFS = Path(__file__).resolve().parent / "assets"
INDIGO_FONCE = HexColor("#1E1B4B")
INDIGO = HexColor("#312E81")
INDIGO_VIF = HexColor("#4F46E5")
VIOLET = HexColor("#7C3AED")
OR = HexColor("#D4A72C")
OR_CLAIR = HexColor("#FACC15")
ENCRE = HexColor("#111827")
GRIS = HexColor("#4B5563")
GRIS_CLAIR = HexColor("#EEF0F7")
DEVISE = "Connectés par la foi, unis pour la vie"
SITE = "www.abmci.com"
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre"]
L, H = A4  # 210 × 297 mm


def _polices():
    if "Nunito" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Nunito", str(ACTIFS / "Nunito-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("Nunito-Bold", str(ACTIFS / "Nunito-Bold.ttf")))


def nom_fichier(evenement):
    return f"presence-{slugify(evenement.titre)[:80] or evenement.code}-A4.pdf"


def _date_longue(d):
    return f"{JOURS[d.weekday()]} {d.day}{'er' if d.day == 1 else ''} {MOIS[d.month - 1]} {d.year}"


def libelle_dates(evenement):
    """(ligne des dates, ligne des horaires), dans le fuseau du site."""
    debut, fin = timezone.localtime(evenement.date_debut), timezone.localtime(evenement.date_fin)
    heure = lambda d: d.strftime("%Hh%M").replace("h00", "h")  # noqa: E731
    if debut.date() == fin.date():
        return _date_longue(debut).capitalize(), f"De {heure(debut)} à {heure(fin)}"
    if fin - debut < timedelta(days=40) and debut.year == fin.year:
        jours = f"Du {debut.day}{'er' if debut.day == 1 else ''}" + (
            f" {MOIS[debut.month - 1]}" if debut.month != fin.month else "") + f" au {fin.day} {MOIS[fin.month - 1]} {fin.year}"
        return jours, f"Ouverture à {heure(debut)} · clôture à {heure(fin)}"
    return f"Du {_date_longue(debut)} au {_date_longue(fin)}", f"À partir de {heure(debut)}"


def _lignes(texte, police, taille, largeur, max_lignes):
    """Découpe en lignes tenant dans `largeur` ; la dernière est abrégée d'une ellipse si nécessaire."""
    mots, lignes, courante = (texte or "").split(), [], ""
    for mot in mots:
        essai = f"{courante} {mot}".strip()
        if pdfmetrics.stringWidth(essai, police, taille) <= largeur:
            courante = essai
        else:
            if courante:
                lignes.append(courante)
            courante = mot
    if courante:
        lignes.append(courante)
    if len(lignes) > max_lignes:
        lignes = lignes[:max_lignes]
        while lignes[-1] and pdfmetrics.stringWidth(lignes[-1] + "…", police, taille) > largeur:
            lignes[-1] = lignes[-1][:-1].rstrip()
        lignes[-1] += "…"
    return lignes


def _titre_ajuste(texte, largeur, tailles=(30, 27, 24, 21, 19, 17), max_lignes=2):
    """Plus grande taille où le titre tient en `max_lignes` lignes (sinon la plus petite, abrégée)."""
    for t in tailles:
        lignes = _lignes(texte, "Nunito-Bold", t, largeur, 99)
        if len(lignes) <= max_lignes:
            return t, lignes
    return tailles[-1], _lignes(texte, "Nunito-Bold", tailles[-1], largeur, max_lignes)


def _degrade(c, x, y, w, h, couleurs, horizontal=True):
    c.saveState()
    p = c.beginPath()
    p.rect(x, y, w, h)
    c.clipPath(p, stroke=0, fill=0)
    c.linearGradient(x, y + h, x + w if horizontal else x, y if not horizontal else y + h, couleurs, extend=True)
    c.restoreState()


def _image_couverture(c, lecteur, x, y, w, h):
    """Image recadrée pour couvrir le cadre (comme object-fit: cover), sans déformation."""
    iw, ih = lecteur.getSize()
    echelle = max(w / iw, h / ih)
    dw, dh = iw * echelle, ih * echelle
    c.saveState()
    p = c.beginPath()
    p.roundRect(x, y, w, h, 4 * mm)
    c.clipPath(p, stroke=0, fill=0)
    c.drawImage(lecteur, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh, mask="auto")
    c.restoreState()


def _visuel(evenement):
    if not evenement.banner:
        return None
    try:
        with default_storage.open(evenement.banner.name, "rb") as f:
            return ImageReader(io.BytesIO(f.read()))
    except (OSError, ValueError):
        return None


def _qr(c, contenu, x, y, cote):
    """QR code vectoriel noir sur blanc (correction M), marge de sécurité de 4 modules incluse dans `cote`."""
    w = QrCodeWidget(contenu, barLevel="M", barBorder=4, barFillColor=ENCRE)
    x0, y0, x1, y1 = w.getBounds()
    d = Drawing(cote, cote, transform=[cote / (x1 - x0), 0, 0, cote / (y1 - y0), 0, 0])
    d.add(w)
    renderPDF.draw(d, c, x, y)


def _pastille(c, x, y, texte, fond=OR_CLAIR, encre=INDIGO_FONCE, taille=9):
    largeur = pdfmetrics.stringWidth(texte, "Nunito-Bold", taille) + 8 * mm
    c.setFillColor(fond)
    c.roundRect(x, y, largeur, 6.5 * mm, 3.25 * mm, stroke=0, fill=1)
    c.setFillColor(encre)
    c.setFont("Nunito-Bold", taille)
    c.drawString(x + 4 * mm, y + 2.1 * mm, texte)
    return largeur


def _icone_calendrier(c, x, y, t=4.2 * mm):
    c.setStrokeColor(INDIGO_VIF)
    c.setLineWidth(0.9)
    c.roundRect(x, y, t, t * 0.9, 0.6 * mm, stroke=1, fill=0)
    c.line(x, y + t * 0.62, x + t, y + t * 0.62)
    c.line(x + t * 0.28, y + t * 0.9, x + t * 0.28, y + t * 1.05)
    c.line(x + t * 0.72, y + t * 0.9, x + t * 0.72, y + t * 1.05)


def _icone_horloge(c, x, y, t=4.2 * mm):
    c.setStrokeColor(INDIGO_VIF)
    c.setLineWidth(0.9)
    c.circle(x + t / 2, y + t / 2, t / 2, stroke=1, fill=0)
    c.line(x + t / 2, y + t / 2, x + t / 2, y + t * 0.82)
    c.line(x + t / 2, y + t / 2, x + t * 0.75, y + t / 2)


def _icone_lieu(c, x, y, t=4.2 * mm):
    c.setStrokeColor(INDIGO_VIF)
    c.setLineWidth(0.9)
    p = c.beginPath()
    p.moveTo(x + t / 2, y)
    p.curveTo(x - t * 0.1, y + t * 0.55, x + t * 0.05, y + t * 1.05, x + t / 2, y + t * 1.05)
    p.curveTo(x + t * 0.95, y + t * 1.05, x + t * 1.1, y + t * 0.55, x + t / 2, y)
    c.drawPath(p, stroke=1, fill=0)
    c.circle(x + t / 2, y + t * 0.66, t * 0.16, stroke=1, fill=0)


def _etape(c, x, y, numero, titre, texte, dessin, largeur, hauteur):
    """Étape illustrée : pictogramme dans un cercle numéroté et titre, explication dessous sur toute la largeur."""
    r = 5.5 * mm
    cy = y + hauteur - r - 1 * mm
    c.setFillColor(GRIS_CLAIR)
    c.circle(x + r, cy, r, stroke=0, fill=1)
    c.saveState()
    c.translate(x + r, cy)
    c.scale(0.85, 0.85)
    dessin(c, 0, 0)
    c.restoreState()
    c.setFillColor(OR)
    c.circle(x + 2 * r - 0.5 * mm, cy + r - 0.5 * mm, 2.4 * mm, stroke=0, fill=1)
    c.setFillColor(INDIGO_FONCE)
    c.setFont("Nunito-Bold", 8)
    c.drawCentredString(x + 2 * r - 0.5 * mm, cy + r - 1.4 * mm, str(numero))
    tx, tl = x + 2 * r + 3 * mm, largeur - 2 * r - 3 * mm
    lignes_titre = _lignes(titre, "Nunito-Bold", 9.5, tl, 2)
    ty = cy + (1.6 * mm if len(lignes_titre) > 1 else -1.2 * mm)
    c.setFillColor(ENCRE)
    c.setFont("Nunito-Bold", 9.5)
    for ligne in lignes_titre:
        c.drawString(tx, ty, ligne)
        ty -= 4 * mm
    ty = cy - r - 4 * mm
    c.setFillColor(GRIS)
    c.setFont("Nunito", 7.8)
    for ligne in _lignes(texte, "Nunito", 7.8, largeur, 3):
        c.drawString(x, ty, ligne)
        ty -= 3.4 * mm


def _picto_telephone(c, cx, cy):
    c.setStrokeColor(INDIGO)
    c.setLineWidth(1.2)
    c.roundRect(cx - 3 * mm, cy - 5 * mm, 6 * mm, 10 * mm, 1.2 * mm, stroke=1, fill=0)
    c.line(cx - 1 * mm, cy - 3.8 * mm, cx + 1 * mm, cy - 3.8 * mm)


def _picto_scanner(c, cx, cy):
    c.setStrokeColor(INDIGO)
    c.setLineWidth(1.2)
    t, b = 4.5 * mm, 1.6 * mm
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        c.line(cx + sx * t, cy + sy * t, cx + sx * (t - b), cy + sy * t)
        c.line(cx + sx * t, cy + sy * t, cx + sx * t, cy + sy * (t - b))
    c.setFillColor(INDIGO)
    for dx, dy in ((-1.6, 0.4), (0.4, 0.4), (-1.6, -1.6), (0.9, -1.1)):
        c.rect(cx + dx * mm, cy + dy * mm, 1.2 * mm, 1.2 * mm, stroke=0, fill=1)


def _picto_valide(c, cx, cy):
    c.setStrokeColor(HexColor("#059669"))
    c.setLineWidth(1.6)
    c.circle(cx, cy, 4.6 * mm, stroke=1, fill=0)
    p = c.beginPath()
    p.moveTo(cx - 2.2 * mm, cy)
    p.lineTo(cx - 0.5 * mm, cy - 1.8 * mm)
    p.lineTo(cx + 2.4 * mm, cy + 1.8 * mm)
    c.drawPath(p, stroke=1, fill=0)


def _badge_store(c, x, y, ligne1, ligne2, dessin, largeur=40 * mm):
    """Badge sobre (texte, sans reproduction de logos de marque) renvoyant au magasin officiel."""
    hauteur = 11 * mm
    c.setFillColor(ENCRE)
    c.roundRect(x, y, largeur, hauteur, 2.2 * mm, stroke=0, fill=1)
    dessin(c, x + 5.5 * mm, y + hauteur / 2)
    c.setFillColor(white)
    c.setFont("Nunito", 6.2)
    c.drawString(x + 10.5 * mm, y + 7 * mm, ligne1)
    taille = 10
    while taille > 7 and pdfmetrics.stringWidth(ligne2, "Nunito-Bold", taille) > largeur - 12 * mm:
        taille -= 0.5
    c.setFont("Nunito-Bold", taille)
    c.drawString(x + 10.5 * mm, y + 2.7 * mm, ligne2)
    return largeur


def _triangle_lecture(c, cx, cy):
    c.setFillColor(white)
    p = c.beginPath()
    p.moveTo(cx - 2 * mm, cy - 2.6 * mm)
    p.lineTo(cx - 2 * mm, cy + 2.6 * mm)
    p.lineTo(cx + 2.6 * mm, cy)
    p.close()
    c.drawPath(p, stroke=0, fill=1)


def _telephone_blanc(c, cx, cy):
    c.setStrokeColor(white)
    c.setLineWidth(1)
    c.roundRect(cx - 2 * mm, cy - 3.2 * mm, 4 * mm, 6.4 * mm, 0.8 * mm, stroke=1, fill=0)


def liens_application(request=None):
    """Liens officiels de téléchargement (paramètres de l'application mobile) ; QR unique : le lien Play Store, ou
    la redirection officielle /telecharger/ quand l'App Store est aussi configuré."""
    from rbac.models import ParametresMobile
    p = ParametresMobile.courant()
    liens = {"android": p.url_android or "", "ios": p.url_ios or ""}
    if liens["android"] and liens["ios"] and request is not None:
        liens["telechargement"] = request.build_absolute_uri("/telecharger/")
    return liens


def telecharger(request):
    """Redirection vers le magasin officiel selon le téléphone (QR de téléchargement de l'affiche)."""
    from django.http import HttpResponseRedirect
    liens = liens_application()
    agent = (request.headers.get("User-Agent") or "").lower()
    if liens["ios"] and any(m in agent for m in ("iphone", "ipad", "ipod")):
        return HttpResponseRedirect(liens["ios"])
    return HttpResponseRedirect(liens["android"] or liens["ios"] or "/portail/")


def generer(evenement, liens):
    """PDF A4 portrait (octets). `liens` : {"android": url|"", "ios": url|"", "telechargement": url|""}."""
    _polices()
    sortie = io.BytesIO()
    c = canvas.Canvas(sortie, pagesize=A4, pageCompression=1)
    c.setTitle(f"Confirmez votre présence — {evenement.titre}")
    c.setAuthor("ABMCI — Alliance Connect")
    c.setSubject("Affiche de présence (QR code)")
    marge = 12 * mm
    largeur_utile = L - 2 * marge

    # Fond et bandeau d'en-tête
    c.setFillColor(white)
    c.rect(0, 0, L, H, stroke=0, fill=1)
    _degrade(c, 0, H - 24 * mm, L, 24 * mm, [INDIGO_FONCE, INDIGO, VIOLET])
    logo = ImageReader(str(ACTIFS / "logo-abmci.png"))
    c.setFillColor(white)
    c.roundRect(marge, H - 20.5 * mm, 17 * mm, 17 * mm, 3 * mm, stroke=0, fill=1)
    c.drawImage(logo, marge + 1.2 * mm, H - 19.3 * mm, 14.6 * mm, 14.6 * mm * 758 / 797, mask="auto")
    c.setFillColor(white)
    c.setFont("Nunito-Bold", 15)
    c.drawString(marge + 21 * mm, H - 11 * mm, "ABMCI")
    c.setFont("Nunito", 9)
    c.setFillColor(HexColor("#E0E7FF"))
    c.drawString(marge + 21 * mm, H - 16 * mm, "Alliance Biblique Missionnaire de Côte d'Ivoire")
    c.setFillColor(OR_CLAIR)
    c.setFont("Nunito-Bold", 12)
    c.drawRightString(L - marge, H - 11 * mm, "Alliance Connect")
    c.setFillColor(HexColor("#E0E7FF"))
    c.setFont("Nunito", 8.5)
    c.drawRightString(L - marge, H - 16 * mm, "Votre Église, partout avec vous")

    # Visuel officiel (ou repli élégant)
    haut_visuel = H - 28 * mm
    _t, _l = _titre_ajuste(evenement.titre, largeur_utile)
    h_visuel = 70 * mm if len(_l) == 1 else 60 * mm  # titre sur deux lignes : visuel un peu moins haut
    y_visuel = haut_visuel - h_visuel
    visuel = _visuel(evenement)
    if visuel is not None:
        iw, ih = visuel.getSize()
        if abs((iw / ih) / (largeur_utile / h_visuel) - 1) < 0.25:
            _image_couverture(c, visuel, marge, y_visuel, largeur_utile, h_visuel)
        else:
            # Visuel officiel montré en entier (souvent une affiche avec du texte) sur un fond tiré de lui-même
            _image_couverture(c, visuel, marge, y_visuel, largeur_utile, h_visuel)
            c.saveState()
            p = c.beginPath()
            p.roundRect(marge, y_visuel, largeur_utile, h_visuel, 4 * mm)
            c.clipPath(p, stroke=0, fill=0)
            c.setFillColor(Color(0.04, 0.04, 0.1, alpha=0.72))
            c.rect(marge, y_visuel, largeur_utile, h_visuel, stroke=0, fill=1)
            c.restoreState()
            echelle = min(largeur_utile / iw, (h_visuel - 4 * mm) / ih)
            dw, dh = iw * echelle, ih * echelle
            c.drawImage(visuel, marge + (largeur_utile - dw) / 2, y_visuel + (h_visuel - dh) / 2, dw, dh, mask="auto")
    else:
        c.saveState()
        p = c.beginPath()
        p.roundRect(marge, y_visuel, largeur_utile, h_visuel, 4 * mm)
        c.clipPath(p, stroke=0, fill=0)
        c.linearGradient(marge, y_visuel + h_visuel, marge + largeur_utile, y_visuel, [INDIGO_FONCE, INDIGO_VIF, VIOLET],
                         extend=True)
        c.setFillColor(Color(1, 1, 1, alpha=0.07))
        for rx, ry, r in ((0.85, 0.85, 42), (0.1, 0.1, 34), (0.62, 0.05, 22)):
            c.circle(marge + rx * largeur_utile, y_visuel + ry * h_visuel, r * mm, stroke=0, fill=1)
        c.setStrokeColor(Color(0.98, 0.8, 0.08, alpha=0.55))
        c.setLineWidth(1.4)
        cx, cy = marge + largeur_utile * 0.78, y_visuel + h_visuel / 2  # croix stylisée
        c.line(cx, cy - 22 * mm, cx, cy + 22 * mm)
        c.line(cx - 13 * mm, cy + 9 * mm, cx + 13 * mm, cy + 9 * mm)
        debut = timezone.localtime(evenement.date_debut)  # date en grand
        c.setFillColor(OR_CLAIR)
        c.setFont("Nunito-Bold", 13)
        c.drawString(marge + 12 * mm, y_visuel + h_visuel - 16 * mm, MOIS[debut.month - 1].upper() + f" {debut.year}")
        c.setFillColor(white)
        c.setFont("Nunito-Bold", 64)
        c.drawString(marge + 10 * mm, y_visuel + 16 * mm, f"{debut.day:02d}")
        c.setFont("Nunito", 12)
        c.setFillColor(HexColor("#E0E7FF"))
        c.drawString(marge + 12 * mm, y_visuel + 9 * mm, JOURS[debut.weekday()].capitalize() + f" · {debut.strftime('%Hh%M')}")
        c.restoreState()

    # Informations de l'événement
    y = y_visuel - 9 * mm
    categorie = (evenement.type.name if evenement.type_id else "Événement").upper()
    _pastille(c, marge, y - 1.5 * mm, categorie[:40])
    if evenement.eglise_id:
        c.setFillColor(GRIS)
        c.setFont("Nunito", 9)
        c.drawRightString(L - marge, y + 0.5 * mm, (evenement.eglise.name or "")[:60])
    taille, lignes = _titre_ajuste(evenement.titre, largeur_utile)
    y -= 4 * mm
    c.setFillColor(ENCRE)
    c.setFont("Nunito-Bold", taille)
    for ligne in lignes:
        y -= taille * 1.08
        c.drawString(marge, y, ligne)
    dates, horaires = libelle_dates(evenement)
    y -= 7.5 * mm
    c.setFont("Nunito-Bold", 10.5)
    c.setFillColor(ENCRE)
    _icone_calendrier(c, marge, y - 0.6 * mm)
    c.drawString(marge + 6.5 * mm, y, dates[:70])
    milieu = marge + largeur_utile * 0.58
    _icone_horloge(c, milieu, y - 0.6 * mm)
    c.drawString(milieu + 6.5 * mm, y, horaires[:48])
    y -= 6.5 * mm
    _icone_lieu(c, marge, y - 0.8 * mm)
    c.setFont("Nunito", 10.5)
    for i, ligne in enumerate(_lignes(evenement.lieu, "Nunito", 10.5, largeur_utile - 7 * mm, 1)):
        c.drawString(marge + 6.5 * mm, y, ligne)

    # Titre principal
    y -= 12 * mm
    c.setFillColor(INDIGO)
    c.setFont("Nunito-Bold", 26)
    c.drawCentredString(L / 2, y, "CONFIRMEZ VOTRE PRÉSENCE")
    c.setFillColor(OR)
    c.rect(L / 2 - 14 * mm, y - 4 * mm, 28 * mm, 1.1 * mm, stroke=0, fill=1)

    # Rangée centrale : instructions | QR code de présence | téléchargement
    bas = 17 * mm
    cote = max(80 * mm, min(90 * mm, y - 10 * mm - (bas + 16 * mm) - 8 * mm))
    y_qr = y - 10 * mm - cote - 4 * mm
    x_qr = (L - cote) / 2
    carte_g, carte_b, carte_h = x_qr - 4 * mm, y_qr - 4 * mm, cote + 8 * mm
    c.setFillColor(white)
    c.setStrokeColor(OR)
    c.setLineWidth(1.6)
    c.roundRect(carte_g, carte_b, cote + 8 * mm, carte_h, 5 * mm, stroke=1, fill=1)
    from event.presence import url_qr
    _qr(c, url_qr(evenement), x_qr, y_qr, cote)  # adresse : appareil photo, page web ou application
    c.setFillColor(GRIS)
    c.setFont("Nunito", 8)
    c.drawCentredString(L / 2, carte_b - 5 * mm, f"Code de l'événement : {evenement.code}")

    largeur_col = carte_g - marge - 4 * mm
    c.setFillColor(INDIGO_FONCE)
    c.setFont("Nunito-Bold", 10.5)
    c.drawString(marge, carte_b + carte_h - 4 * mm, "Comment confirmer ?")
    etapes = [("Scannez ce QR code", "Avec l'appareil photo du téléphone ou le bouton « Scanner » d'Alliance "
                                     "Connect.", _picto_scanner),
              ("Identifiez-vous", "Application : rien à faire. Sans application : votre invitation ou un code reçu "
                                  "par e-mail.", _picto_telephone),
              ("Présence confirmée", "Validation immédiate ; les rappels s'arrêtent.", _picto_valide)]
    pas = (carte_h - 9 * mm) / 3
    for i, (titre, texte, dessin) in enumerate(etapes):
        _etape(c, marge, carte_b + carte_h - 9 * mm - (i + 1) * pas, i + 1, titre, texte, dessin, largeur_col, pas)

    x_dl = carte_g + cote + 8 * mm + 4 * mm
    w_dl = L - marge - x_dl
    c.setFillColor(GRIS_CLAIR)
    c.roundRect(x_dl, carte_b, w_dl, carte_h, 4 * mm, stroke=0, fill=1)
    y_dl = carte_b + carte_h - 7 * mm
    c.setFillColor(INDIGO_FONCE)
    c.setFont("Nunito-Bold", 10)
    for ligne in _lignes("Vous n'avez pas encore Alliance Connect ?", "Nunito-Bold", 10, w_dl - 7 * mm, 3):
        c.drawString(x_dl + 3.5 * mm, y_dl, ligne)
        y_dl -= 4.6 * mm
    c.setFillColor(GRIS)
    c.setFont("Nunito", 7.8)
    y_dl -= 1 * mm
    for ligne in _lignes("Téléchargez gratuitement l'application :", "Nunito", 7.8, w_dl - 7 * mm, 2):
        c.drawString(x_dl + 3.5 * mm, y_dl, ligne)
        y_dl -= 3.6 * mm
    y_dl -= 12 * mm
    largeur_badge = w_dl - 7 * mm
    if liens.get("android"):
        _badge_store(c, x_dl + 3.5 * mm, y_dl, "DISPONIBLE SUR", "Google Play", _triangle_lecture, largeur_badge)
        y_dl -= 13 * mm
    if liens.get("ios"):
        _badge_store(c, x_dl + 3.5 * mm, y_dl, "DISPONIBLE SUR", "l'App Store", _telephone_blanc, largeur_badge)
        y_dl -= 13 * mm
    cible = liens.get("telechargement") or liens.get("android") or liens.get("ios")
    if cible:
        cote_dl = min(26 * mm, y_dl - carte_b - 8 * mm + 11 * mm, w_dl - 10 * mm)
        x_dlqr, y_dlqr = x_dl + (w_dl - cote_dl) / 2, carte_b + 7 * mm
        c.setFillColor(white)
        c.roundRect(x_dlqr - 1.5 * mm, y_dlqr - 1.5 * mm, cote_dl + 3 * mm, cote_dl + 3 * mm, 2 * mm, stroke=0, fill=1)
        _qr(c, cible, x_dlqr, y_dlqr, cote_dl)
        c.setFillColor(GRIS)
        c.setFont("Nunito", 6.8)
        c.drawCentredString(x_dl + w_dl / 2, carte_b + 2.6 * mm, "Scannez pour télécharger")

    # Pied de page
    _degrade(c, 0, 0, L, bas, [INDIGO_FONCE, INDIGO, VIOLET])
    c.setFillColor(white)
    c.setFont("Nunito-Bold", 11)
    c.drawString(marge, 7 * mm, f"« {DEVISE} »")
    c.setFillColor(OR_CLAIR)
    c.drawRightString(L - marge, 7 * mm, SITE)
    c.showPage()
    c.save()
    return sortie.getvalue()
