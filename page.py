"""
Baromètre YouTube - fabrication du site

Ce programme lit les chiffres rangés dans data/ et fabrique le site (dossier docs/) :
- l'accueil : le N°1, le Top 10 France, les accélérations, les vidéos qui marchent
  dans plusieurs pays, et le N°1 de chaque pays
- une page par pays : le Top 35 avec les montées et les descentes, les nouvelles entrées
- une page des accélérations : les vidéos qui font bien plus que d'habitude pour leur chaîne
- les archives : le classement de chaque jour passé
GitHub Pages publie ensuite ce dossier sur internet.
"""

import csv
import html
import os
from datetime import date, timedelta

DOSSIER = os.path.dirname(os.path.abspath(__file__))
FICHIER_SUIVI = os.path.join(DOSSIER, "data", "suivi.csv")
FICHIER_VUES = os.path.join(DOSSIER, "data", "vues.csv")
FICHIER_CLASSEMENTS = os.path.join(DOSSIER, "data", "classements.csv")
FICHIER_CHAINES = os.path.join(DOSSIER, "data", "chaines.csv")
DOSSIER_SITE = os.path.join(DOSSIER, "docs")
TOP = 35                    # taille du classement mis en avant sur chaque page pays
SEUIL_ACCELERATION = 3      # une vidéo "accélère" si elle fait au moins 3 fois la moyenne de sa chaîne
JOURS_SEMAINE = 7

# Les catégories de YouTube (choisies par le créateur) et la rubrique du baromètre qui leur correspond
RUBRIQUE_PAR_CATEGORIE = {
    "1": "Humour et divertissement",          # Film et animation
    "2": "Auto-moto-mécanique",               # Auto et véhicules
    "10": "Musique (exclue)",                 # Musique
    "15": "Vie pratique",                     # Animaux
    "17": "Sport",                            # Sport
    "19": "Vie pratique",                     # Voyages et événements
    "20": "Jeux vidéo",                       # Jeux vidéo
    "22": "Humour et divertissement",         # Vlogs et personnalités
    "23": "Humour et divertissement",         # Humour
    "24": "Humour et divertissement",         # Divertissement
    "25": "Actualité et société",             # Actualités et politique
    "26": "Vie pratique",                     # Conseils et style
    "27": "Science-technologie-éducation",    # Éducation
    "28": "Science-technologie-éducation",    # Science et technologie
    "29": "Actualité et société",             # Associations et militantisme
}

# Mots qui trahissent une chaîne de média (télé, radio, journal)
MOTS_MEDIAS = [
    "tf1", "france 2", "france 3", "france 4", "france 5", "france tv", "france.tv", "francetv", "france inter",
    "france info", "franceinfo", "france 24", "france culture", "bfm", "rmc", "cnews", "lci", "m6", "w9",
    "c8", "canal+", "arte", "tmc", "quotidien", "le monde", "le figaro", "libération", "le parisien",
    "l'équipe", "europe 1", "rtl", "rts", "rtbf", "radio-canada", "tva", "brut", "konbini", "20 minutes",
    "mediapart", "l'express", "le point", "ouest-france", "tv5monde", "france télévisions", "public sénat",
    "lcp", "allociné", "filmsactu", "aucine",
]


def rubrique_de(categorie, titre, chaine):
    """Choisit la rubrique du baromètre à partir de la catégorie YouTube, du titre et de la chaîne."""
    titre_bas = titre.lower()
    chaine_bas = chaine.lower()
    if "bande annonce" in titre_bas or "bande-annonce" in titre_bas or "trailer" in titre_bas or "teaser" in titre_bas:
        return "Bande-annonce (exclue)"
    if chaine_bas.endswith(" - topic") or "clip officiel" in titre_bas or "official video" in titre_bas \
            or "official music video" in titre_bas or "official audio" in titre_bas:
        return "Musique (exclue)"
    if any(mot in chaine_bas for mot in MOTS_MEDIAS):
        return "Médias"
    return RUBRIQUE_PAR_CATEGORIE.get(categorie, "À classer")


# La langue gardée dans chaque pays : langues déclarées acceptées, pays de chaîne acceptés,
# et petits mots qui trahissent la langue dans un titre quand rien n'est déclaré
LANGUE_PAR_PAYS = {
    "US": {
        "nom": "anglais",
        "langues": ("en",),
        "pays_chaine": {"US", "GB", "CA", "AU", "IE", "NZ"},
        "mots": {"the", "a", "an", "i", "my", "you", "your", "we", "with", "of", "to", "in", "and",
                 "is", "are", "how", "why", "what", "this", "that", "for", "on", "it", "vs", "official"},
        "lettres": "",
    },
    "BR": {
        "nom": "portugais",
        "langues": ("pt",),
        "pays_chaine": {"BR", "PT"},
        "mots": {"não", "você", "voce", "com", "para", "uma", "meu", "minha", "eu", "é", "os", "do",
                 "da", "dos", "das", "no", "na", "nos", "pra", "como", "mais", "muito", "ele", "ela"},
        "lettres": "ãõç",
    },
    "IN": {
        "nom": "hindi ou anglais",
        "langues": ("hi", "en"),
        "pays_chaine": {"IN"},
        "mots": {"the", "a", "my", "you", "with", "of", "to", "in", "and", "is", "how", "why",
                 "what", "this", "official", "hai", "ka", "ki", "ke", "se", "mein", "aur"},
        "lettres": "अआइईउऊएऐओऔकखगघचछजझटठडढणतथदधनपफबभमयरलवशषसह",
    },
}
LANGUE_PAR_PAYS["GB"] = dict(LANGUE_PAR_PAYS["US"])


def dans_la_langue(l, code):
    """Dit si une vidéo est dans la langue du pays de l'onglet."""
    if code == "FR":
        return l["francophone"] != "non"
    regle = LANGUE_PAR_PAYS.get(code)
    if not regle:
        return True
    langue = l["langue"]
    if langue:
        return langue.startswith(regle["langues"])
    if l["pays_chaine"]:
        return l["pays_chaine"] in regle["pays_chaine"]
    titre = l["titre"].lower().replace("’", "'")
    mots = {m.strip(".,!?:;()[]\"«»|-#") for m in titre.split()}
    if mots & regle["mots"]:
        return True
    return any(c in titre for c in regle["lettres"])


# Les onglets de la page, dans cet ordre (code du pays, nom affiché)
PAYS = [
    ("FR", "en France", "France"),
    ("US", "aux États-Unis", "États-Unis"),
    ("GB", "au Royaume-Uni", "Royaume-Uni"),
    ("BR", "au Brésil", "Brésil"),
    ("IN", "en Inde", "Inde"),
]


def lire_csv(chemin):
    if not os.path.exists(chemin):
        return []
    with open(chemin, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def nombre(n):
    """1234567 devient 1 234 567, plus facile à lire."""
    if n is None:
        return "-"
    return f"{n:,}".replace(",", " ")


def date_fr(texte):
    """2026-12-18 ou 2026-12-18T17:00:10Z devient 18/12/2026."""
    if not texte:
        return "-"
    morceaux = texte[:10].split("-")
    if len(morceaux) != 3:
        return texte
    a, m, j = morceaux
    return f"{j}/{m}/{a}"


def miniature(video_id):
    return f"https://i.ytimg.com/vi/{html.escape(video_id)}/mqdefault.jpg"


def lien_video(video_id):
    return f"https://www.youtube.com/watch?v={html.escape(video_id)}"


def court(n):
    """1234567 devient 1,2 M : pour les petites étiquettes."""
    if n is None:
        return "-"
    if n < 0:
        return "-" + court(-n)
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f} Md".replace(".", ",")
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} M".replace(".", ",")
    if n >= 1_000:
        return f"{n / 1_000:.0f} k"
    return str(n)


class Donnees:
    """Toutes les données lues une fois, et les calculs pour une date donnée."""

    def __init__(self):
        self.suivi = {l["video_id"]: l for l in lire_csv(FICHIER_SUIVI)}
        self.vues = {}
        for l in lire_csv(FICHIER_VUES):
            self.vues.setdefault(l["video_id"], {})[l["date"]] = int(l["vues"])
        self.chaines = {l["chaine_id"]: l for l in lire_csv(FICHIER_CHAINES)}
        # listes[date][pays] = vidéos dans l'ordre de YouTube
        self.listes = {}
        for l in sorted(lire_csv(FICHIER_CLASSEMENTS), key=lambda l: int(l["rang"])):
            self.listes.setdefault(l["date"], {}).setdefault(l["pays"], []).append(l["video_id"])
        if not self.listes:
            # pas encore de places enregistrées : on range par vues totales
            jour = max((d for v in self.vues.values() for d in v), default=None)
            if jour:
                for code, _, _ in PAYS:
                    ids = [i for i, info in self.suivi.items()
                           if code in (info.get("pays_listes") or "FR").split() and jour in self.vues.get(i, {})]
                    ids.sort(key=lambda i: self.vues[i][jour], reverse=True)
                    self.listes.setdefault(jour, {})[code] = ids
        self.dates = sorted(self.listes)
        self._classes = {}
        self.premiere_entree = {}
        for d in self.dates:
            for code, _, _ in PAYS:
                for i in self.classement(d, code):
                    self.premiere_entree.setdefault((code, i), d)

    def info(self, video_id):
        info = self.suivi.get(video_id, {})
        return {
            "id": video_id,
            "titre": info.get("titre", video_id),
            "chaine": info.get("chaine", ""),
            "chaine_id": info.get("chaine_id", ""),
            "publiee": info.get("publiee_le", ""),
            "francophone": info.get("francophone", ""),
            "langue": (info.get("langue") or "").lower(),
            "pays_chaine": (info.get("pays_chaine") or "").upper(),
            "rubrique": rubrique_de(info.get("categorie_yt", ""), info.get("titre", ""), info.get("chaine", "")),
        }

    def classement(self, d, code):
        """Les vidéos du pays ce jour-là, dans la langue du pays, dans l'ordre de YouTube."""
        cle = (d, code)
        if cle not in self._classes:
            ids = self.listes.get(d, {}).get(code, [])
            self._classes[cle] = [i for i in ids if dans_la_langue(self.info(i), code)]
        return self._classes[cle]

    def rangs(self, d, code):
        cle = ("rangs", d, code)
        if cle not in self._classes:
            self._classes[cle] = {i: n for n, i in enumerate(self.classement(d, code), start=1)}
        return self._classes[cle]

    def veille(self, d):
        avant = [x for x in self.dates if x < d]
        return avant[-1] if avant else None

    def vues_a(self, video_id, d):
        return self.vues.get(video_id, {}).get(d)

    def gain(self, video_id, d, jours):
        """Vues gagnées sur les derniers jours, depuis le plus ancien relevé de la période."""
        par_jour = self.vues.get(video_id, {})
        if d not in par_jour:
            return None
        debut = (date.fromisoformat(d) - timedelta(days=jours)).isoformat()
        avant = [x for x in sorted(par_jour) if debut <= x < d]
        return par_jour[d] - par_jour[avant[0]] if avant else None

    def multiplicateur(self, video_id, d):
        """Combien de fois la moyenne de la chaîne (vues totales / nombre de vidéos)."""
        info = self.suivi.get(video_id, {})
        ch = self.chaines.get(info.get("chaine_id", ""))
        vues = self.vues_a(video_id, d)
        if not ch or vues is None:
            return None
        try:
            moyenne = int(ch["vues_totales"]) / int(ch["nb_videos"])
        except (ValueError, ZeroDivisionError):
            return None
        if moyenne <= 0:
            return None
        return vues / moyenne

    def ligne(self, video_id, d, code):
        """Tout ce qu'on affiche pour une vidéo dans un pays à une date."""
        l = self.info(video_id)
        l["rang"] = self.rangs(d, code).get(video_id)
        v = self.veille(d)
        if v is None:
            l["mouvement"] = ""
        else:
            rangs_veille = self.rangs(v, code)
            if video_id in rangs_veille:
                l["mouvement"] = rangs_veille[video_id] - l["rang"]
            elif self.premiere_entree.get((code, video_id), d) < d:
                l["mouvement"] = "retour"
            else:
                l["mouvement"] = "nouveau"
        l["vues"] = self.vues_a(video_id, d)
        l["gain_jour"] = self.gain(video_id, d, 1)
        l["gain_semaine"] = self.gain(video_id, d, 7)
        l["mult"] = self.multiplicateur(video_id, d)
        l["pays_classes"] = [(c, n) for c, _, n in PAYS if video_id in self.rangs(d, c)]
        return l


# ---------- morceaux de HTML ----------

STYLE = """
:root{--fond:#fbfaf7;--carte:#ffffff;--texte:#17171a;--doux:#6b6b72;--ligne:#e8e6e1;--accent:#e0352b;--monte:#14804a;--descend:#c2410c;--nouveau:#2563eb;--surligne:#fff3ef}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--fond:#121214;--carte:#1b1b1f;--texte:#f0f0f2;--doux:#a0a0aa;--ligne:#2c2c33;--accent:#ff5a4f;--monte:#3ecf8e;--descend:#fb923c;--nouveau:#60a5fa;--surligne:#2a1a18}}
*{box-sizing:border-box}
body{margin:0;background:var(--fond);color:var(--texte);font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline}
header.haut{border-bottom:1px solid var(--ligne);background:var(--carte)}
header.haut .dedans{max-width:1120px;margin:0 auto;padding:12px 16px;display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center}
.logo{font-weight:800;font-size:19px;letter-spacing:-.02em}.logo span{color:var(--accent)}
nav.menu{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:14px;color:var(--doux)}
nav.menu a.actif{color:var(--texte);font-weight:600}
main{max-width:1120px;margin:0 auto;padding:20px 16px 56px}
h1{font-size:26px;margin:4px 0 6px;letter-spacing:-.02em}
h2{font-size:19px;margin:32px 0 10px;letter-spacing:-.01em}
.doux{color:var(--doux)}.petit{font-size:13px}
.puces{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
.puce{padding:6px 12px;border-radius:999px;border:1px solid var(--ligne);background:var(--carte);font-size:14px}
.puce.actif{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
.une{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:20px;align-items:center;background:var(--carte);border:1px solid var(--ligne);border-radius:16px;padding:16px;margin:12px 0}
.une img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:10px;display:block;background:var(--ligne)}
.une .titre{font-size:20px;font-weight:700;line-height:1.3;margin:6px 0}
@media (max-width:700px){.une{grid-template-columns:1fr}}
.liste{background:var(--carte);border:1px solid var(--ligne);border-radius:14px;overflow:hidden}
.rangee{display:grid;grid-template-columns:44px 64px 128px minmax(0,1fr) 96px 84px 84px 92px;gap:12px;align-items:center;padding:10px 14px;border-top:1px solid var(--ligne)}
.rangee .n{text-align:right;font-size:13px;color:var(--doux);font-variant-numeric:tabular-nums;white-space:nowrap}
.rangee .n b{color:var(--texte);font-size:15px}
.rangee .lib{display:none}
.rangee.entete{font-size:11px;color:var(--doux);font-weight:600;line-height:1.25;background:var(--fond);padding-top:8px;padding-bottom:8px}
.rangee.entete .n{white-space:normal;font-size:11px;color:var(--doux)}
.aide{background:var(--carte);border:1px solid var(--ligne);border-radius:12px;padding:8px 14px;margin:12px 0}
.aide summary{cursor:pointer;font-weight:600}.aide p{margin:8px 0;font-size:14px}
.soustitre{color:var(--doux);font-size:14px;margin:-4px 0 10px}
.rangee:first-child{border-top:0}
.rangee .rang{font-weight:800;font-size:18px;text-align:center}
.rangee img{width:128px;aspect-ratio:16/9;object-fit:cover;border-radius:8px;display:block;background:var(--ligne)}
.rangee .titre{font-weight:600;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.rangee .meta{color:var(--doux);font-size:13px;margin-top:2px}
.rangee .chiffres{text-align:right;font-size:13px;color:var(--doux);white-space:nowrap;font-variant-numeric:tabular-nums}
.rangee .chiffres b{color:var(--texte);font-size:15px}
@media (max-width:900px){.rangee{grid-template-columns:34px 52px minmax(0,1fr) auto}.rangee .vignette{display:none}.rangee.entete{display:none}
.rangee .n{grid-column:3 / 5;text-align:left;white-space:normal}.rangee .lib{display:inline}.rangee .n:nth-of-type(n){margin-top:-8px}}
.mvt{font-size:12px;font-weight:700;text-align:center;white-space:nowrap}
.mvt.monte{color:var(--monte)}.mvt.descend{color:var(--descend)}.mvt.nouveau{color:var(--nouveau)}.mvt.egal{color:var(--doux)}
.etiquette{display:inline-block;font-size:11px;padding:1px 7px;border-radius:999px;border:1px solid var(--ligne);color:var(--doux);margin-right:4px}
.fois{display:inline-block;font-weight:800;color:var(--accent)}
.cartes{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:14px}
.carte{background:var(--carte);border:1px solid var(--ligne);border-radius:14px;overflow:hidden;display:flex;flex-direction:column}
.carte img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;background:var(--ligne)}
.carte .corps{padding:10px 12px;display:flex;flex-direction:column;gap:4px}
.carte .titre{font-weight:600;line-height:1.3;font-size:14px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.carte .haut-carte{font-size:12px;color:var(--doux);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
details.reste{margin-top:14px}details.reste summary{cursor:pointer;color:var(--doux);padding:8px 0}
.info{border-left:3px solid var(--accent);padding:8px 12px;background:var(--surligne);border-radius:0 8px 8px 0;margin:12px 0}
footer{max-width:1120px;margin:0 auto;padding:24px 16px 40px;color:var(--doux);font-size:13px;border-top:1px solid var(--ligne)}
.jours{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:10px}
"""


def gabarit(titre, corps, racine, actif, date_maj):
    menu = [("index.html", "Aujourd'hui", "accueil"), ("pays/FR.html", "Pays", "pays"),
            ("accelerations.html", "Accélérations", "accelerations"), ("archives/index.html", "Archives", "archives")]
    liens = "".join(f'<a href="{racine}{h}" class="{"actif" if c == actif else ""}">{t}</a>' for h, t, c in menu)
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Cache-Control" content="no-cache">
<title>{html.escape(titre)}</title>
<link rel="stylesheet" href="{racine}style.css">
</head>
<body>
<header class="haut"><div class="dedans">
<a class="logo" href="{racine}index.html">Baromètre <span>YouTube</span></a>
<nav class="menu">{liens}</nav>
<span class="doux petit">Mis à jour le {date_fr(date_maj)}</span>
</div></header>
<main>
{corps}
</main>
<footer>Données : API YouTube Data, relevées une fois par jour. Les vidéos viennent des listes "populaires" de YouTube
dans chaque pays, filtrées par langue. Les vues sont des vues mondiales. "×N" compare les vues de la vidéo
à la moyenne de sa chaîne (vues totales divisées par le nombre de vidéos) : c'est une estimation.</footer>
</body>
</html>
"""


def badge_mouvement(m):
    if m == "":
        return '<div class="mvt egal">·</div>'
    if m == "nouveau":
        return '<div class="mvt nouveau">NOUVEAU</div>'
    if m == "retour":
        return '<div class="mvt nouveau">RETOUR</div>'
    if m > 0:
        return f'<div class="mvt monte">▲ {m}</div>'
    if m < 0:
        return f'<div class="mvt descend">▼ {-m}</div>'
    return '<div class="mvt egal">=</div>'


def signe(n):
    if n is None:
        return "-"
    return ("+" if n >= 0 else "") + court(n)


ENTETE = """<div class="rangee entete">
<div>Place</div><div>Évolution<br>depuis hier</div><div></div><div>Vidéo</div>
<div class="n">Vues au total<br>depuis la mise en ligne</div><div class="n">Vues gagnées<br>en 24 h</div>
<div class="n">Vues gagnées<br>en 7 jours</div><div class="n">Par rapport à<br>la moyenne de la chaîne</div>
</div>"""


def liste(lignes):
    return '<div class="liste">' + ENTETE + "".join(rangee(l) for l in lignes) + "</div>"


def rangee(l):
    lien = lien_video(l["id"])
    titre = html.escape(l["titre"])
    mult = f'<span class="fois">×{l["mult"]:.0f}</span>' if l["mult"] and l["mult"] >= SEUIL_ACCELERATION else (
        f'×{l["mult"]:.1f}'.replace(".", ",") if l["mult"] else "-")
    return f"""<div class="rangee">
<div class="rang">{l["rang"] or "-"}</div>
{badge_mouvement(l["mouvement"])}
<a class="vignette" href="{lien}" target="_blank" rel="noopener"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="128" height="72"></a>
<div><a class="titre" href="{lien}" target="_blank" rel="noopener">{titre}</a>
<div class="meta">{html.escape(l["chaine"])} · mise en ligne le {date_fr(l["publiee"])}</div>
<div class="meta"><span class="etiquette">{html.escape(l["rubrique"])}</span></div></div>
<div class="n"><b>{court(l["vues"])}</b><span class="lib"> au total</span></div>
<div class="n">{signe(l["gain_jour"])}<span class="lib"> en 24 h</span></div>
<div class="n">{signe(l["gain_semaine"])}<span class="lib"> en 7 jours</span></div>
<div class="n">{mult}<span class="lib"> sa moyenne</span></div>
</div>"""


EXPLICATION = """<details class="aide"><summary>Comment lire ce classement ?</summary>
<p><b>La place</b> suit l'ordre de la liste des vidéos populaires que YouTube publie chaque jour pour ce pays
(l'ancienne page "Tendances"). Ce n'est <b>pas</b> un classement par nombre de vues : YouTube mélange les vues,
leur vitesse de progression et l'âge de la vidéo. C'est pour ça qu'une vidéo avec moins de vues peut être devant.</p>
<p><b>Vues au total</b> : toutes les vues depuis la mise en ligne, dans le monde entier.<br>
<b>Vues gagnées en 24 h / en 7 jours</b> : la différence entre deux relevés. Il faut au moins deux jours
de relevés pour la première, et une semaine pour la seconde (avant, le chiffre couvre seulement les jours disponibles).<br>
<b>Par rapport à la moyenne de la chaîne</b> : ×10 veut dire 10 fois plus de vues que la moyenne des vidéos de la chaîne.
C'est une estimation.<br>
<b>Évolution depuis hier</b> : ▲ places gagnées, ▼ places perdues, NOUVEAU pour une vidéo qui entre dans la liste.</p>
</details>"""


def carte(l, haut):
    lien = lien_video(l["id"])
    fois = f' · <span class="fois">×{l["mult"]:.0f}</span>' if l["mult"] and l["mult"] >= SEUIL_ACCELERATION else ""
    return f"""<div class="carte">
<a href="{lien}" target="_blank" rel="noopener"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="320" height="180"></a>
<div class="corps"><div class="haut-carte">{haut}</div>
<a class="titre" href="{lien}" target="_blank" rel="noopener">{html.escape(l["titre"])}</a>
<div class="doux petit">{html.escape(l["chaine"])} · {court(l["vues"])} vues au total{fois}</div></div>
</div>"""


def puces_pays(racine, actif, prefixe="pays/"):
    return '<div class="puces">' + "".join(
        f'<a class="puce{" actif" if c == actif else ""}" href="{racine}{prefixe}{c}.html">{html.escape(n)}</a>'
        for c, _, n in PAYS) + "</div>"


def accelerations(dn, d, codes, limite):
    vus = {}
    for code in codes:
        for i in dn.classement(d, code):
            l = dn.ligne(i, d, code)
            if l["mult"] and l["mult"] >= SEUIL_ACCELERATION:
                if i not in vus or vus[i]["rang"] > l["rang"]:
                    l["pays_nom"] = dict((c, n) for c, _, n in PAYS)[code]
                    vus[i] = l
    return sorted(vus.values(), key=lambda l: l["mult"], reverse=True)[:limite]


# ---------- les pages ----------

def page_accueil(dn, d, racine="", sortie="index.html", titre_page="Aujourd'hui", archive=False):
    fr = dn.classement(d, "FR")
    corps = []
    if fr:
        n1 = dn.ligne(fr[0], d, "FR")
        autres = len(n1["pays_classes"]) - 1
        corps.append(f"""<h1>N°1 en France le {date_fr(d)}</h1>
<div class="une"><a href="{lien_video(n1["id"])}" target="_blank" rel="noopener"><img src="https://i.ytimg.com/vi/{html.escape(n1["id"])}/hqdefault.jpg" alt=""></a>
<div><span class="etiquette">{html.escape(n1["rubrique"])}</span>
<div class="titre"><a href="{lien_video(n1["id"])}" target="_blank" rel="noopener">{html.escape(n1["titre"])}</a></div>
<div class="doux">{html.escape(n1["chaine"])}</div>
<p>N°1 de la liste "populaires" de YouTube France aujourd'hui<br><b>{nombre(n1["vues"])}</b> vues au total depuis sa mise en ligne{f" · aussi classée dans {autres} autre{'s' if autres > 1 else ''} pays" if autres > 0 else ""}</p></div></div>""")
    corps.append("<h2>Choisir un pays</h2>" + (puces_pays("", "", "") if archive else puces_pays(racine, "")))
    if fr:
        corps.append('<h2>Top 10 France</h2><p class="soustitre">Les 10 premières vidéos en français de la liste "populaires" de YouTube France aujourd\'hui, dans l\'ordre de YouTube.</p>'
                     + EXPLICATION + liste([dn.ligne(i, d, "FR") for i in fr[:10]]))
    acc = accelerations(dn, d, ["FR"], 8)
    if acc:
        corps.append(f'<h2>Accélérations en France</h2><p class="doux petit">Les vidéos qui font au moins {SEUIL_ACCELERATION} fois la moyenne de leur chaîne. <a href="{racine}accelerations.html">Voir tous les pays</a></p>'
                     '<div class="cartes">' + "".join(carte(l, f'×{l["mult"]:.0f} sa moyenne') for l in acc) + "</div>")
    if len(fr) > 10:
        corps.append(f'<h2>France, places 11 à 20</h2>' + liste([dn.ligne(i, d, "FR") for i in fr[10:20]]) + f'<p><a href="{"FR.html" if archive else racine + "pays/FR.html"}">Voir le classement complet</a></p>')
    # plusieurs pays
    compte = {}
    for code, _, _ in PAYS:
        for i in dn.classement(d, code):
            compte[i] = compte.get(i, 0) + 1
    multi = sorted((i for i, n in compte.items() if n >= 2), key=lambda i: -compte[i])[:6]
    if multi:
        blocs = []
        for i in multi:
            l = dn.ligne(i, d, "FR")
            rangs = []
            for code, _, nom in PAYS:
                cl = dn.classement(d, code)
                if i in cl:
                    rangs.append(f"{nom} n°{cl.index(i) + 1}")
            blocs.append(carte(l, f"{len(rangs)} pays") .replace('</div></div>\n</div>', f'</div><div class="doux petit">{" · ".join(rangs)}</div></div>\n</div>'))
        corps.append('<h2>Dans plusieurs pays à la fois</h2><div class="cartes">' + "".join(blocs) + "</div>")
    # N°1 de chaque pays
    n1s = []
    for code, _, nom in PAYS:
        cl = dn.classement(d, code)
        if cl:
            n1s.append(carte(dn.ligne(cl[0], d, code), f"N°1 {nom}"))
    if n1s:
        corps.append('<h2>Le N°1 de chaque pays</h2><div class="cartes">' + "".join(n1s) + "</div>")
    ecrire(sortie, gabarit(f"Baromètre YouTube - {titre_page}", "\n".join(corps), racine, "accueil", d))


def page_pays(dn, d, code, racine, sortie, archive=False):
    nom_long = dict((c, l) for c, l, _ in PAYS)[code]
    nom = dict((c, n) for c, _, n in PAYS)[code]
    cl = dn.classement(d, code)
    lignes = [dn.ligne(i, d, code) for i in cl]
    langue = "français" if code == "FR" else LANGUE_PAR_PAYS[code]["nom"]
    total = len(dn.listes.get(d, {}).get(code, []))
    corps = [f"<h1>Classement {html.escape(nom_long)}</h1>",
             f'<p class="doux">{date_fr(d)} · {len(lignes)} vidéos en {langue} sur les {total} de la liste populaire de YouTube</p>',
             puces_pays("", code, "") if archive else puces_pays(racine, code)]
    if dn.veille(d) is None:
        corps.append('<p class="info">Premier jour de relevé : les montées, descentes et nouvelles entrées apparaîtront dès le prochain relevé.</p>')
    nouvelles = [l for l in lignes if l["mouvement"] == "nouveau"]
    corps.append(f'<h2>Top {TOP}</h2><p class="soustitre">Les {TOP} premières vidéos en {langue} de la liste "populaires" de YouTube, dans l\'ordre de YouTube.</p>'
                 + EXPLICATION + liste(lignes[:TOP]))
    if nouvelles:
        corps.append(f'<h2>Nouvelles entrées des dernières 24 h</h2><div class="cartes">' + "".join(carte(l, f'Entrée n°{l["rang"]}') for l in nouvelles[:12]) + "</div>")
    if len(lignes) > TOP:
        corps.append(f'<details class="reste"><summary>Voir les places {TOP + 1} à {len(lignes)}</summary>' + liste(lignes[TOP:]) + "</details>")
    ecrire(sortie, gabarit(f"Baromètre YouTube - {nom}", "\n".join(corps), racine, "pays", d))


def page_accelerations(dn, d):
    corps = [f"<h1>Accélérations</h1><p class=\"doux\">Les vidéos qui font au moins {SEUIL_ACCELERATION} fois la moyenne de vues de leur chaîne, le {date_fr(d)}. C'est souvent là qu'un petit créateur perce.</p>"]
    for code, _, nom in PAYS:
        acc = accelerations(dn, d, [code], 12)
        corps.append(f"<h2>{html.escape(nom)}</h2>")
        if acc:
            corps.append('<div class="cartes">' + "".join(carte(l, f'×{l["mult"]:.0f} sa moyenne · n°{l["rang"]}') for l in acc) + "</div>")
        else:
            corps.append('<p class="doux">Aucune accélération ce jour-là.</p>')
    ecrire("accelerations.html", gabarit("Baromètre YouTube - Accélérations", "\n".join(corps), "", "accelerations", d))


def pages_archives(dn):
    blocs = []
    for d in reversed(dn.dates):
        racine = "../../"
        page_accueil(dn, d, racine, f"archives/{d}/index.html", f"Archives du {date_fr(d)}", archive=True)
        for code, _, _ in PAYS:
            page_pays(dn, d, code, racine, f"archives/{d}/{code}.html", archive=True)
        liens = " · ".join(f'<a href="{d}/{c}.html">{n}</a>' for c, _, n in PAYS)
        blocs.append(f'<div class="carte"><div class="corps"><a class="titre" href="{d}/index.html">{date_fr(d)}</a><div class="petit doux">{liens}</div></div></div>')
    corps = '<h1>Archives</h1><p class="doux">Le classement de chaque jour relevé, pour chaque pays.</p><div class="jours">' + "".join(blocs) + "</div>"
    ecrire("archives/index.html", gabarit("Baromètre YouTube - Archives", corps, "../", "archives", dn.dates[-1]))


def ecrire(chemin, contenu):
    complet = os.path.join(DOSSIER_SITE, chemin)
    os.makedirs(os.path.dirname(complet), exist_ok=True)
    with open(complet, "w", encoding="utf-8") as f:
        f.write(contenu)


def main():
    dn = Donnees()
    if not dn.dates:
        print("Pas encore de chiffres, pas de site.")
        return
    d = dn.dates[-1]
    ecrire("style.css", STYLE)
    page_accueil(dn, d)
    for code, _, _ in PAYS:
        page_pays(dn, d, code, "../", f"pays/{code}.html")
    page_accelerations(dn, d)
    pages_archives(dn)
    print(f"Site fabriqué pour le {d} : {len(PAYS)} pays, {len(dn.dates)} jour(s) d'archives")


if __name__ == "__main__":
    main()
