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
import json
import glob
import urllib.parse
import html
import os
import re
from datetime import date, timedelta

DOSSIER = os.path.dirname(os.path.abspath(__file__))
FICHIER_SUIVI = os.path.join(DOSSIER, "data", "suivi.csv")
FICHIER_VUES = os.path.join(DOSSIER, "data", "vues.csv")                  # ancien fichier unique
FICHIER_CLASSEMENTS = os.path.join(DOSSIER, "data", "classements.csv")    # ancien fichier unique
MOIS_CHARGES = 3            # on lit les 3 derniers mois de chiffres (assez pour le mois précédent complet)
FICHIER_CHAINES = os.path.join(DOSSIER, "data", "chaines.csv")
DOSSIER_SITE = os.path.join(DOSSIER, "docs")
TOP = 35                    # taille du classement mis en avant sur chaque page pays
SEUIL_ACCELERATION = 3      # une vidéo "accélère" si elle fait au moins 3 fois la moyenne de sa chaîne
JOURS_SEMAINE = 7

# Les catégories de YouTube (choisies par le créateur) et la rubrique du baromètre qui leur correspond
RUBRIQUE_PAR_CATEGORIE = {
    "1": "Humour et divertissement",          # Film et animation
    "2": "Auto-moto-mécanique",               # Auto et véhicules
    "10": "Clips et musique",                 # Musique
    "15": "Animaux",                          # Animaux
    "17": "Sport",                            # Sport
    "19": "Voyages",                          # Voyages et événements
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

# Toutes les rubriques, dans l'ordre d'affichage : les 9 du document de concept, puis les nouvelles
RUBRIQUES = [
    "Humour et divertissement", "Jeux vidéo", "Sport", "Auto-moto-mécanique",
    "Science-technologie-éducation", "Documentaires de créateurs", "Actualité et société",
    "Vie pratique", "Médias",
    "Clips et musique", "Lives et streams", "Podcasts et interviews", "Réactions",
    "Défis et expériences", "Cuisine", "Beauté et mode", "Forme et bien-être",
    "Enfants et famille", "Animaux", "Voyages",
]
RUBRIQUES_EXCLUES = ["Bande-annonce (exclue)"]

# Mots qui trahissent une rubrique dans le titre (français, anglais, portugais)
MOTS_RUBRIQUES = [
    ("Podcasts et interviews", r"podcast|interview|entretien|entrevista|épisode \d+|ep\.? ?\d+"),
    ("Réactions", r"réaction|reaction|react|reagindo|je réagis|reacting"),
    ("Cuisine", r"recette|cuisine|cuisiner|recipe|cooking|receita|cozinha|mukbang|food review|street food"),
    ("Beauté et mode", r"maquillage|makeup|make-up|skincare|beauté|beauty|fashion|mode homme|mode femme|outfit|tenue|maquiagem|haul"),
    ("Forme et bien-être", r"fitness|musculation|workout|entraînement|yoga|méditation|meditation|bien-être|wellness|treino|exercices?"),
]
MOTS_DEFIS = r"défi|defi|challenge|desafio|24 ?h|48 ?h|100 ?h|j'ai testé|i tried|i survived|j'ai survécu|sobrevivi|pendant \d+ (heures|jours)|for \d+ (hours|days)"
MOTS_BANDE_ANNONCE = r"bande[ -]annonce|trailer|teaser"
MOTS_CLIP = r"clip officiel|official video|official music video|official audio|lyric video|visualiser|visualizer|clipe oficial"

# Mots qui trahissent une chaîne de média (télé, radio, journal)
MOTS_MEDIAS = [
    "tf1", "france 2", "france 3", "france 4", "france 5", "france tv", "france.tv", "francetv", "france inter",
    "france info", "franceinfo", "france 24", "france culture", "bfm", "rmc", "cnews", "lci", "m6", "w9",
    "c8", "canal+", "arte", "tmc", "quotidien", "le monde", "le figaro", "libération", "le parisien",
    "l'équipe", "europe 1", "rtl", "rts", "rtbf", "radio-canada", "tva", "brut", "konbini", "20 minutes",
    "mediapart", "l'express", "le point", "ouest-france", "tv5monde", "france télévisions", "public sénat",
    "lcp", "allociné", "filmsactu", "aucine",
]


def contient(motif, texte):
    return re.search(r"(?<![\w])(?:" + motif + r")(?![\w])", texte) is not None


def rubrique_de(categorie, titre, chaine, enfants="", direct=""):
    """Choisit la rubrique du baromètre : d'abord les informations sûres de YouTube
    (enfants, direct, catégorie musique), puis les mots du titre, puis la catégorie YouTube."""
    titre_bas = titre.lower().replace("’", "'")
    chaine_bas = chaine.lower()
    if contient(MOTS_BANDE_ANNONCE, titre_bas):
        return "Bande-annonce (exclue)"
    if enfants == "oui":
        return "Enfants et famille"
    if categorie == "10" or chaine_bas.endswith(" - topic") or contient(MOTS_CLIP, titre_bas):
        return "Clips et musique"
    if direct == "oui":
        return "Lives et streams"
    for rubrique, motif in MOTS_RUBRIQUES:
        if contient(motif, titre_bas):
            return rubrique
    if categorie not in ("20", "10") and contient(MOTS_DEFIS, titre_bas):
        return "Défis et expériences"
    if any(mot in chaine_bas for mot in MOTS_MEDIAS):
        return "Médias"
    return RUBRIQUE_PAR_CATEGORIE.get(categorie, "À classer")


def format_de(duree_s, direct):
    """Short (3 minutes ou moins), Direct, ou Vidéo longue. Estimation : YouTube ne dit pas
    officiellement si une vidéo est un Short."""
    if direct == "oui":
        return "Direct"
    try:
        d = int(duree_s)
    except (TypeError, ValueError):
        return "Inconnu"
    if 0 < d <= 180:
        return "Short"
    return "Vidéo longue"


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


JOURS_DE_SUIVI = 30


def fichiers_recents(dossier, ancien):
    """Les fichiers mensuels les plus récents (data/vues/AAAA-MM.csv), plus l'ancien fichier unique s'il existe."""
    fichiers = sorted(glob.glob(os.path.join(DOSSIER, "data", dossier, "*.csv")))[-MOIS_CHARGES:]
    if os.path.exists(ancien):
        fichiers = [ancien] + fichiers
    return fichiers


class Donnees:
    """Toutes les données lues une fois, et les calculs pour une date donnée.

    Notre classement n'est PAS celui de YouTube : la liste "populaires" de YouTube sert
    seulement à repérer les vidéos. Ensuite, chaque vidéo repérée dans un pays est suivie
    30 jours, et on les classe par vues gagnées sur les 7 derniers jours (la dynamique)."""

    def __init__(self):
        self.suivi = {l["video_id"]: l for l in lire_csv(FICHIER_SUIVI)}
        self.vues = {}
        for chemin in fichiers_recents("vues", FICHIER_VUES):
            for l in lire_csv(chemin):
                self.vues.setdefault(l["video_id"], {})[l["date"]] = int(l["vues"])
        self.chaines = {l["chaine_id"]: l for l in lire_csv(FICHIER_CHAINES)}
        # entrees[pays][vidéo] = premier jour où la vidéo est apparue dans une liste YouTube du pays
        self.entrees = {code: {} for code, _, _ in PAYS}
        classements = [l for chemin in fichiers_recents("classements", FICHIER_CLASSEMENTS) for l in lire_csv(chemin)]
        for l in sorted(classements, key=lambda l: l["date"]):
            if l["pays"] in self.entrees:
                self.entrees[l["pays"]].setdefault(l["video_id"], l["date"])
        # vidéos repérées avant qu'on enregistre les places : on prend le carnet
        for video_id, info in self.suivi.items():
            for code in (info.get("pays_listes") or "FR").split():
                if code in self.entrees:
                    self.entrees[code].setdefault(video_id, info.get("reperee_le", ""))
        self.dates = sorted({d for v in self.vues.values() for d in v})
        self._cache = {}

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
            "rubrique": rubrique_de(info.get("categorie_yt", ""), info.get("titre", ""), info.get("chaine", ""),
                                    info.get("enfants", ""), info.get("direct", "")),
            "format": format_de(info.get("duree_s", ""), info.get("direct", "")),
        }

    def vues_a(self, video_id, d):
        return self.vues.get(video_id, {}).get(d)

    def gain(self, video_id, d, jours):
        """Vues gagnées sur les derniers jours. Renvoie (nombre, estimé ?).
        Sans relevé plus ancien, si la vidéo a été mise en ligne pendant la période,
        toutes ses vues ont été gagnées pendant la période : c'est une estimation."""
        par_jour = self.vues.get(video_id, {})
        if d not in par_jour:
            return None, False
        debut = (date.fromisoformat(d) - timedelta(days=jours)).isoformat()
        avant = [x for x in sorted(par_jour) if debut <= x < d]
        if avant:
            return par_jour[d] - par_jour[avant[0]], avant[0] > debut
        publiee = self.suivi.get(video_id, {}).get("publiee_le", "")[:10]
        if publiee and publiee >= debut:
            return par_jour[d], True
        return None, False

    def classement(self, d, code):
        """Nos vidéos du pays ce jour-là, dans la langue du pays, classées par vues gagnées en 7 jours."""
        cle = ("classement", d, code)
        if cle not in self._cache:
            limite = (date.fromisoformat(d) - timedelta(days=JOURS_DE_SUIVI)).isoformat()
            ids = [v for v, premier in self.entrees[code].items()
                   if limite < premier <= d and d in self.vues.get(v, {}) and dans_la_langue(self.info(v), code)]

            def cle_tri(v):
                g, _ = self.gain(v, d, 7)
                return (g is not None, g or 0, self.vues[v][d])
            ids.sort(key=cle_tri, reverse=True)
            self._cache[cle] = ids
        return self._cache[cle]

    def rangs(self, d, code):
        cle = ("rangs", d, code)
        if cle not in self._cache:
            self._cache[cle] = {i: n for n, i in enumerate(self.classement(d, code), start=1)}
        return self._cache[cle]

    def veille(self, d):
        avant = [x for x in self.dates if x < d]
        return avant[-1] if avant else None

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

    def lignes(self, d, code):
        cle = ("lignes", d, code)
        if cle not in self._cache:
            self._cache[cle] = [self.ligne(i, d, code) for i in self.classement(d, code)]
        return self._cache[cle]

    def stats_rubriques(self, d, code):
        """Pour chaque rubrique : nombre de vidéos, vues gagnées en 7 jours (total et moyenne par vidéo),
        et évolution de la moyenne par rapport au relevé d'il y a 7 jours (s'il existe)."""
        def calcul(jour):
            res = {}
            for l in self.lignes(jour, code):
                r = res.setdefault(l["rubrique"], {"nb": 0, "avec": 0, "total": 0})
                r["nb"] += 1
                if l["gain_semaine"] is not None:
                    r["avec"] += 1
                    r["total"] += l["gain_semaine"]
            for r in res.values():
                r["moyenne"] = r["total"] / r["avec"] if r["avec"] else None
            return res
        actuel = calcul(d)
        avant_jour = (date.fromisoformat(d) - timedelta(days=7)).isoformat()
        avant = calcul(avant_jour) if avant_jour in self.dates else {}
        for nom, r in actuel.items():
            a = avant.get(nom, {}).get("moyenne")
            r["evolution"] = (r["moyenne"] - a) / a if a and r["moyenne"] is not None else None
        return actuel

    def stats_formats(self, d, code):
        res = {}
        for l in self.lignes(d, code):
            r = res.setdefault(l["format"], {"nb": 0, "avec": 0, "total": 0})
            r["nb"] += 1
            if l["gain_semaine"] is not None:
                r["avec"] += 1
                r["total"] += l["gain_semaine"]
        return res

    def gain_periode(self, video_id, debut, fin):
        """Vues gagnées entre le début et la fin d'une période (dates "AAAA-MM-JJ" incluses).
        Exact si on a un relevé juste avant la période, ou si la vidéo est sortie pendant la période
        (elle avait alors 0 vue au départ). Sinon, estimé à partir du premier relevé de la période."""
        par_jour = self.vues.get(video_id, {})
        dans = [x for x in sorted(par_jour) if debut <= x <= fin]
        if not dans:
            return None, False
        valeur_fin = par_jour[dans[-1]]
        avant = [x for x in sorted(par_jour) if x < debut]
        publiee = self.suivi.get(video_id, {}).get("publiee_le", "")[:10]
        if avant:
            return valeur_fin - par_jour[avant[-1]], False
        if publiee and publiee >= debut:
            return valeur_fin, False
        if len(dans) < 2:
            return None, False
        return valeur_fin - par_jour[dans[0]], True

    def vues_j7(self, video_id):
        """Les vues 7 jours après la sortie. Renvoie (vues, âge en jours, définitif ?)
        ou None si on ne peut pas le savoir (vidéo repérée trop tard)."""
        par_jour = self.vues.get(video_id, {})
        publiee = self.suivi.get(video_id, {}).get("publiee_le", "")[:10]
        if not par_jour or not publiee:
            return None
        p = date.fromisoformat(publiee)
        cible, limite = (p + timedelta(days=7)).isoformat(), (p + timedelta(days=9)).isoformat()
        apres = [x for x in sorted(par_jour) if cible <= x <= limite]
        if apres:
            return par_jour[apres[0]], 7, True
        dernier = max(par_jour)
        if dernier < cible:
            return par_jour[dernier], (date.fromisoformat(dernier) - p).days, False
        return None

    def candidats_periode(self, code, debut, fin):
        """Les vidéos du pays repérées avant la fin de la période, avec au moins un relevé dedans."""
        return [v for v, premier in self.entrees[code].items()
                if premier <= fin and any(debut <= x <= fin for x in self.vues.get(v, {}))
                and dans_la_langue(self.info(v), code)]

    def ligne_periode(self, video_id, debut, fin):
        l = self.info(video_id)
        par_jour = self.vues.get(video_id, {})
        dans = [x for x in sorted(par_jour) if debut <= x <= fin]
        l["vues"] = par_jour[dans[-1]] if dans else None
        l["gain_periode"], l["periode_estime"] = self.gain_periode(video_id, debut, fin)
        l["j7"] = self.vues_j7(video_id)
        dernier = max((x for x in self.dates if x <= fin), default=fin)
        l["mult"] = self.multiplicateur(video_id, dernier)
        return l

    def courbe(self, video_id):
        """Les vues de la vidéo jour après jour (dates triées)."""
        par_jour = self.vues.get(video_id, {})
        return [(j, par_jour[j]) for j in sorted(par_jour)]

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
            else:
                l["mouvement"] = "nouveau"
        l["vues"] = self.vues_a(video_id, d)
        l["gain_jour"], l["jour_estime"] = self.gain(video_id, d, 1)
        l["gain_semaine"], l["semaine_estime"] = self.gain(video_id, d, 7)
        l["mult"] = self.multiplicateur(video_id, d)
        l["pays_classes"] = [(c, n) for c, _, n in PAYS if video_id in self.rangs(d, c)]
        return l


# ---------- morceaux de HTML ----------

STYLE = """
:root{--fond:#fbfaf7;--carte:#ffffff;--texte:#17171a;--doux:#6b6b72;--ligne:#e8e6e1;--accent:#e0352b;--monte:#14804a;--descend:#c2410c;--nouveau:#2563eb;--surligne:#fff3ef}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--fond:#121214;--carte:#1b1b1f;--texte:#f0f0f2;--doux:#a0a0aa;--ligne:#2c2c33;--accent:#ff5a4f;--monte:#3ecf8e;--descend:#fb923c;--nouveau:#60a5fa;--surligne:#2a1a18}}
*{box-sizing:border-box}
@font-face{font-family:"Drapeaux";src:url("drapeaux.woff2") format("woff2");unicode-range:U+1F1E6-1F1FF;font-display:swap}
body{margin:0;background:var(--fond);color:var(--texte);font:15px/1.45 "Drapeaux",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:inherit;text-decoration:none}a:hover{text-decoration:underline}
header.haut{border-bottom:1px solid var(--ligne);background:var(--carte)}
header.haut .dedans{max-width:1120px;margin:0 auto;padding:12px 16px;display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center}
.logo{font-family:"Roboto",system-ui,sans-serif;font-weight:900;font-size:24px;letter-spacing:-.055em;line-height:1;color:var(--texte)}.logo:hover{text-decoration:none}.logo span{background:linear-gradient(90deg,#f2a600,#f47230);-webkit-background-clip:text;background-clip:text;color:transparent;padding-right:.06em}.logo img{display:block;height:36px;width:auto}
nav.menu{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:14px;color:var(--doux)}
nav.menu a.actif{color:var(--texte);font-weight:600}
main{max-width:1120px;margin:0 auto;padding:20px 16px 56px}
h1{font-size:26px;margin:4px 0 6px;letter-spacing:-.02em}
h2{font-size:19px;margin:32px 0 10px;letter-spacing:-.01em}
.doux{color:var(--doux)}.petit{font-size:13px}
.puces{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
.puce{padding:6px 12px;border-radius:999px;border:1px solid var(--ligne);background:var(--carte);font-size:14px}
.puce.actif{background:var(--texte);border-color:var(--texte);color:var(--carte);font-weight:600}
.une{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:20px;align-items:center;background:var(--carte);border:1px solid var(--ligne);border-radius:16px;padding:16px;margin:12px 0}
.une img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:10px;display:block;background:var(--ligne)}
.une .titre{font-size:20px;font-weight:700;line-height:1.3;margin:6px 0}
@media (max-width:700px){.une{grid-template-columns:1fr}}
.liste{background:var(--carte);border:1px solid var(--ligne);border-radius:14px;overflow:hidden}
[hidden]{display:none !important}
.aide{background:var(--carte);border:1px solid var(--ligne);border-radius:12px;padding:8px 14px;margin:12px 0}
.aide summary{cursor:pointer;font-weight:600}.aide p{margin:8px 0;font-size:14px}
button.puce{font:inherit;cursor:pointer;color:var(--texte)}
.puce .compte{font-size:12px;color:var(--doux);margin-left:2px}.puce.actif .compte{color:inherit;opacity:.65}
.puce.vide-puce{opacity:.55}
.libelle-filtre{font-size:12px;color:var(--doux);font-weight:600;text-transform:uppercase;letter-spacing:.05em;align-self:center;margin-right:4px;min-width:70px}
.etiquette.format-short{border-color:#d946ef;color:#c026d3}.etiquette.format-direct{border-color:var(--accent);color:var(--accent)}.etiquette.format-long{border-color:#ffb020;color:#c97f00}.etiquette.fmt{font-weight:700;margin-right:6px;vertical-align:1px}.podium-format{margin:6px 0 4px;font-size:15px;font-weight:800;display:flex;align-items:center;gap:8px}.podiums{display:flex;flex-direction:column;gap:18px;margin-bottom:8px}.tdbx{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:14px 0}@media (max-width:950px){.tdbx{grid-template-columns:1fr}}.tdbx .rapport-carte{margin:0}.tdbx-chiffre{font-size:30px;font-weight:900;letter-spacing:-.02em;margin:4px 0 2px}.histo{display:flex;align-items:flex-end;gap:6px;height:90px;margin:12px 0 4px}.histo span{flex:1;background:var(--ligne);border-radius:5px 5px 2px 2px;position:relative;min-height:3px}.histo span.dernier{background:var(--accent)}.histo-jours{display:flex;gap:6px;font-size:11px;color:var(--doux)}.histo-jours span{flex:1;text-align:center}.fmt-lignes{display:flex;flex-direction:column;gap:9px;margin-top:12px}.fmt-ligne{display:grid;grid-template-columns:78px 1fr 46px;gap:8px;align-items:center;font-size:13px}.fmt-piste{height:10px;background:var(--ligne);border-radius:6px;overflow:hidden}.fmt-piste span{display:block;height:100%;border-radius:6px}.rub-lignes{display:flex;flex-direction:column;gap:8px;margin-top:12px}.rub-ligne{display:grid;grid-template-columns:1fr 46px;gap:8px;align-items:center;font-size:13px;text-decoration:none;color:inherit}.rub-nom{display:flex;flex-direction:column;gap:4px;min-width:0}.rub-nom b{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.tdbx-lien{display:inline-block;margin-top:12px;font-size:13px;font-weight:700;color:var(--accent);text-decoration:none}.mini-podiums{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px;margin:14px 0}.mini-podium{background:var(--carte);border:1px solid var(--ligne);border-radius:14px;padding:12px 14px}.mp-titre{display:flex;align-items:center;gap:8px;font-weight:800;font-size:14px;margin-bottom:8px;text-decoration:none;color:inherit}.mp-ligne{display:grid;grid-template-columns:26px 64px 1fr;gap:8px;align-items:center;padding:6px 0;border-top:1px solid var(--ligne);text-decoration:none;color:inherit}.mp-ligne:first-of-type{border-top:0}.mp-ligne img{width:64px;height:36px;object-fit:cover;border-radius:6px;background:var(--ligne)}.mp-med{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;font-weight:900;font-size:12px;color:#1a1a1a}.mp-med.m1{background:linear-gradient(135deg,#ffe27a,#f2a600)}.mp-med.m2{background:linear-gradient(135deg,#f1f1f4,#a9a9b3)}.mp-med.m3{background:linear-gradient(135deg,#f3c39a,#c0763f)}.mp-texte{min-width:0;display:flex;flex-direction:column;gap:2px}.mp-texte b{font-size:13px;font-weight:600;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.mp-texte small{font-size:12px;color:var(--doux)}/* ===== Thème "Pulse" (accueil et pages pays) : plateau télé, bandes pleine largeur, le rang comme héros ===== */body.page-pulse{--fond:#ffffff;--carte:#ffffff;--texte:#000000;--doux:#5b5d6b;--ligne:#dcdde3;--accent:#e10600;--monte:#00a35c;--descend:#e45a00;--nouveau:#1f4bff;--surligne:#fff7b3;--bande:#eef0f4;  background:#fff;color:#000;font-family:"Barlow","Drapeaux",system-ui,sans-serif;font-size:16px;overflow-x:clip}.page-pulse header.haut{background:#fff;border-bottom:3px solid #000}.page-pulse .menu a{color:#000;font-weight:600}.page-pulse .menu a.actif{box-shadow:inset 0 -3px 0 var(--accent)}.page-pulse h1,.page-pulse h2,.page-pulse h3{font-family:"Anton","Barlow","Drapeaux",sans-serif;font-weight:400;letter-spacing:.005em}.page-pulse .sombre{background:none;padding:0;margin:0;border-radius:0}.page-pulse .surtitre,.page-pulse .accueil-hero .surtitre{text-transform:none;letter-spacing:0;font-size:15px;font-weight:700;color:var(--accent)}.page-pulse .accueil-hero,.page-pulse .page-hero{background:#fff;color:#000;border:0;border-radius:0;padding:34px 0 26px;margin:0}.page-pulse .accueil-hero h1,.page-pulse .page-hero h1{font-size:clamp(36px,5vw,58px);line-height:1.02;letter-spacing:0;margin:10px 0 14px}.page-pulse .accueil-hero h1 b{font-weight:400}.page-pulse .hero-promesse{color:#2b2c35;font-size:18px;line-height:1.5;max-width:56ch}.page-pulse .hero-jauge,.page-pulse .ph-droite{color:#000}.page-pulse .jauge-phrase,.page-pulse .ph-libelle,.page-pulse .ph-detail{color:#3b3c47}.page-pulse .jauge-etat{font-family:"Anton","Drapeaux",sans-serif;font-weight:400;font-size:34px;background:none;color:var(--accent);-webkit-text-fill-color:currentColor}.page-pulse .ph-chiffre{font-family:"Anton","Drapeaux",sans-serif;font-weight:400;color:var(--accent)}.page-pulse .puce{border-radius:0;border:2px solid #000;background:#fff;color:#000;font-weight:700}.page-pulse .puce.actif{background:#000;color:#fff}/* la bande des chiffres clés */.page-pulse .kpis{gap:0;background:#000;color:#fff;margin:8px 0 0;box-shadow:0 0 0 100vmax #000;clip-path:inset(0 -100vmax);padding:6px 0}.page-pulse .kpi{background:none;border:0;border-left:1px solid #34353f;border-radius:0;padding:14px 18px}.page-pulse .kpi:first-child{border-left:0;padding-left:0}.page-pulse .kpi-libelle{text-transform:none;letter-spacing:0;font-size:14px;color:#c5c6d0;font-weight:500}.page-pulse .kpi-valeur{font-family:"Anton","Drapeaux",sans-serif;font-weight:400;font-size:44px;letter-spacing:.01em;color:#fff;margin:6px 0 4px}.page-pulse .kpi:first-child .kpi-valeur{color:#ffe500}.page-pulse .kpi-delta.neutre{color:#9a9ba8}.page-pulse .kpi-delta.hausse{color:#3ddc84}.page-pulse .kpi-delta.baisse{color:#ff8a3d}/* étiquettes de format : pleines et carrées */.page-pulse .etiquette{border-radius:2px;border:0;padding:2px 6px;font-size:11px;font-weight:800}.page-pulse .etiquette.format-long{background:#ff7a00;color:#000}.page-pulse .etiquette.format-short{background:#e5007d;color:#fff}.page-pulse .etiquette.format-direct{background:#1f4bff;color:#fff}/* les bandes de classement */.clt{--c:#ff7a00;--e:#000;background:var(--c);color:var(--e);box-shadow:0 0 0 100vmax var(--c);clip-path:inset(0 -100vmax);padding:34px 0 30px;margin:0;transition:background .2s,box-shadow .2s,color .2s}.clt-rubriques{background:var(--bande);box-shadow:0 0 0 100vmax var(--bande);color:#000;border-top:3px solid #000}.clt-tete h2{font-size:clamp(34px,4.4vw,52px);line-height:1;margin:0}.clt-tete p{margin:8px 0 0;font-size:16px;max-width:70ch;opacity:.85}.clt-fmts{display:flex;flex-wrap:wrap;gap:0;margin:22px 0 26px;border:3px solid var(--e)}.clt-fmt{flex:1 1 0;display:flex;align-items:center;gap:12px;padding:14px 18px;background:transparent;color:var(--e);border:0;border-left:3px solid var(--e);font:inherit;cursor:pointer;text-align:left;transition:background .15s,color .15s}.clt-fmt:first-child{border-left:0}.clt-fmt svg{width:34px;height:22px;flex:none}.clt-fmt-nom{font-family:"Anton","Drapeaux",sans-serif;font-size:24px;line-height:1}.clt-fmt-nb{margin-left:auto;font-weight:700;font-size:14px;opacity:.75}.clt-fmt:hover{background:color-mix(in srgb,var(--e) 12%,transparent)}.clt-fmt.actif{background:var(--e);color:var(--c)}.clt-fmt.actif .clt-fmt-nb{opacity:1}.clt-fmt:focus-visible,.clt-rub:focus-visible{outline:3px solid currentColor;outline-offset:3px}.clt-rubs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0 28px;margin:22px 0 26px}.clt-rub{--c:#000;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:3px 10px;align-items:baseline;padding:9px 8px 10px;background:none;border:0;border-bottom:1px solid #c9cbd3;font:inherit;color:#000;cursor:pointer;text-align:left}.clt-rub-nom{font-weight:700;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.clt-rub-part{font-family:"Anton","Drapeaux",sans-serif;font-size:17px}.clt-rub-barre{grid-column:1 / -1;height:5px;background:rgba(0,0,0,.08)}.clt-rub-barre span{display:block;height:100%;background:var(--c)}.clt-rub:hover{background:rgba(0,0,0,.05)}.clt-rub.actif{background:#000;color:#fff;border-bottom-color:#000}.clt-rub.actif .clt-rub-barre{background:rgba(255,255,255,.18)}/* le podium */.pods{display:grid;grid-template-columns:1.55fr 1fr;grid-template-rows:auto auto;gap:18px 26px}.pod{position:relative;display:grid;text-decoration:none;color:inherit}.pod-1{grid-row:1 / span 2;grid-template-rows:auto auto}.pod-2,.pod-3{grid-template-columns:44% minmax(0,1fr);gap:0 16px;align-items:start}.pod-img{display:block;aspect-ratio:16/9;overflow:hidden;background:rgba(0,0,0,.18)}.pod-img img{width:100%;height:100%;object-fit:cover;display:block}.pod-rang{position:absolute;font-family:"Anton","Drapeaux",sans-serif;line-height:.8;color:var(--e)}.pod-1 .pod-rang{left:-6px;top:-18px;font-size:150px;color:#ffe500;-webkit-text-stroke:4px #000;text-shadow:none}.clt-Direct .pod-1 .pod-rang,.clt-panneau .pod-1 .pod-rang{color:#ffe500}.pod-2 .pod-rang,.pod-3 .pod-rang{position:static;grid-row:1;grid-column:2;font-size:64px;margin-bottom:-4px}.pod-2 .pod-img,.pod-3 .pod-img{grid-row:1 / span 2}.pod-corps{display:flex;flex-direction:column;gap:3px;min-width:0}.pod-1 .pod-corps{padding-top:14px}.pod-gain{font-family:"Anton","Drapeaux",sans-serif;font-size:30px;line-height:1}.pod-1 .pod-gain{font-size:52px}.pod-unite{font-size:13px;font-weight:600;opacity:.75}.pod-titre{font-weight:700;font-size:16px;line-height:1.25;margin-top:6px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.pod-1 .pod-titre{font-size:21px}.pod-meta{font-size:13px;font-weight:600;opacity:.85;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.pod:hover .pod-titre{text-decoration:underline}/* la suite du classement : un tableau net, posé sur du blanc */.suite{list-style:none;margin:26px 0 0;padding:0;background:#fff;color:#000;border-top:3px solid #000}.suite li a{display:grid;grid-template-columns:64px 96px minmax(0,1fr) 170px;gap:16px;align-items:center;padding:10px 16px 10px 0;border-bottom:1px solid #e2e3e8;text-decoration:none;color:inherit}.suite li a:hover{background:#f6f6f8}.suite li a:hover b{text-decoration:underline}.suite-rang{font-family:"Anton","Drapeaux",sans-serif;font-size:34px;text-align:center;line-height:1}.suite img{width:96px;height:54px;object-fit:cover;display:block;background:#e9eaee}.suite-texte{min-width:0}.suite-texte b{display:block;font-weight:700;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.suite-texte small{display:flex;gap:8px;align-items:center;font-size:13px;color:#5b5d6b;margin-top:4px;white-space:nowrap;overflow:hidden}.suite-texte small .etiquette{margin:0}.suite-rub{color:#8a8c99}.suite-valeur{display:flex;flex-direction:column;align-items:flex-end;gap:6px;font-family:"Anton","Drapeaux",sans-serif;font-size:20px}.suite-piste{width:100%;height:6px;background:#eceef2}.suite-piste span{display:block;height:100%;background:var(--c)}.clt-formats .suite-piste span{background:var(--c)}.clt-tout{display:inline-block;margin-top:16px;font-weight:800;font-size:15px;color:var(--e);text-decoration:none;border-bottom:3px solid currentColor;padding-bottom:2px}.clt-rubriques .clt-tout{color:#000}/* les autres sections : façon page de journal, séparées par des filets épais */.page-pulse .bloc-titre{margin:44px 0 10px;border-top:3px solid #000;padding-top:14px}.page-pulse .bloc-titre h2{font-size:34px}.page-pulse .rapport-carte{background:none;border:0;border-top:3px solid #000;border-radius:0;padding:14px 0 6px;margin:36px 0 0}.page-pulse .rapport-carte h3{font-size:30px;line-height:1.05}.page-pulse .rc-entete p{font-size:15px;color:#4a4c58}.page-pulse .rc-lien{color:#000;font-weight:800;border-bottom:3px solid var(--accent);text-decoration:none}.page-pulse .duo{gap:40px}.page-pulse .tdbx{gap:32px}.page-pulse .tdbx .rapport-carte{border-top-width:1px;margin-top:0}.page-pulse .tdbx .rapport-carte h3{font-size:22px}.page-pulse .tdbx-chiffre{font-family:"Anton","Drapeaux",sans-serif;font-weight:400;font-size:46px}.page-pulse .histo span{border-radius:0;background:#d5d7de}.page-pulse .histo span.dernier{background:var(--accent)}.page-pulse .fmt-piste,.page-pulse .fmt-piste span{border-radius:0}.page-pulse .tdbx-lien{color:#000;border-bottom:3px solid var(--accent);text-decoration:none}.page-pulse .bc-rang{font-family:"Anton","Drapeaux",sans-serif;font-weight:400;font-size:20px;color:#000}.page-pulse .bc-ligne:nth-child(-n+3) .bc-rang{color:var(--accent)}.page-pulse .bc-video img,.page-pulse .pepite img{border-radius:0}.page-pulse .bc-piste{background:#eceef2;border-radius:0}.page-pulse .bc-barre{border-radius:0;background:var(--accent)}.page-pulse .bc-valeur{font-family:"Anton","Drapeaux",sans-serif;font-weight:400;font-size:18px}.page-pulse .pepite{border-radius:0;border-bottom:1px solid #e2e3e8;padding:8px 0}.page-pulse .pepite:hover{background:#f6f6f8}.page-pulse .pepite-fois{font-family:"Anton","Drapeaux",sans-serif;font-weight:400;font-size:34px;color:#1f4bff}.page-pulse .pepite-piste{background:#eceef2;border-radius:0}.page-pulse .pepite-piste span{background:#1f4bff}/* les flops */.flcs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:0;margin-top:10px;border-left:1px solid #dcdde3}.flc{display:flex;flex-direction:column;gap:6px;padding:4px 18px 10px;border-right:1px solid #dcdde3;text-decoration:none;color:inherit}.flc:hover .flc-titre{text-decoration:underline}.flc-img{position:relative;display:block;aspect-ratio:16/9;overflow:hidden;background:#e9eaee}.flc-img img{width:100%;height:100%;object-fit:cover;display:block;filter:grayscale(.5)}.flc-fois{position:absolute;left:0;bottom:0;background:#e45a00;color:#fff;font-family:"Anton","Drapeaux",sans-serif;font-size:30px;line-height:1;padding:6px 10px 4px}.flc-titre{font-weight:700;font-size:15px;line-height:1.25;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:2.5em}.flc-meta{font-size:13px;color:#5b5d6b;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.flc-barres{display:flex;flex-direction:column;gap:3px;margin-top:4px}.flc-ligne{display:flex;justify-content:space-between;font-size:13px;color:#4a4c58}.flc-ligne b{color:#000;font-family:"Anton","Drapeaux",sans-serif;font-weight:400;font-size:16px}.flc-piste{height:8px;background:#eceef2;margin-bottom:5px}.flc-barre{display:block;height:100%}.flc-barre.video{background:#e45a00}.flc-barre.habitude{background:#000}/* le N°1 de chaque pays */.n1s{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:0;margin-top:10px;border-left:1px solid #dcdde3}.n1{display:flex;flex-direction:column;border-right:1px solid #dcdde3;padding:0 16px 12px}.n1:first-child{background:#ffe500}.n1-pays{display:flex;align-items:center;gap:8px;padding:12px 0 10px;font-family:"Anton","Drapeaux",sans-serif;font-size:22px;text-decoration:none;color:#000}.n1-drapeau{font-size:22px;line-height:1}.n1-fleche{display:none}.n1-pays:hover{text-decoration:underline}.n1-video{display:flex;flex-direction:column;gap:5px;text-decoration:none;color:inherit}.n1-img{display:block;aspect-ratio:16/9;overflow:hidden;background:#e9eaee}.n1-img img{width:100%;height:100%;object-fit:cover;display:block}.n1-gain{font-family:"Anton","Drapeaux",sans-serif;font-size:30px;line-height:1;margin-top:8px;white-space:nowrap}.n1-gain small{font-family:"Barlow","Drapeaux",sans-serif;font-size:12px;font-weight:600;color:#4a4c58;margin-left:5px}.n1-piste{height:6px;background:rgba(0,0,0,.08)}.n1-piste span{display:block;height:100%;background:#000}.n1-titre{font-size:14px;font-weight:700;line-height:1.25;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}.n1-chaine{font-size:13px;color:#4a4c58;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.n1-video:hover .n1-titre{text-decoration:underline}/* raccourcis du bas */.page-pulse .nav-cartes{gap:0;border-top:3px solid #000;margin-top:40px}.page-pulse .nav-carte{background:none;border:0;border-left:1px solid #dcdde3;border-radius:0;padding:16px 20px}.page-pulse .nav-carte:first-child{border-left:0;padding-left:0}.page-pulse .nav-carte:hover .nav-titre{text-decoration:underline}.page-pulse .nav-chiffre{font-family:"Anton","Drapeaux",sans-serif;font-weight:400;font-size:40px}.page-pulse footer{border-top:3px solid #000}.page-pulse .liste,.page-pulse .aide,.page-pulse .info-direct{border-radius:0}.page-pulse a:focus-visible{outline:3px solid #1f4bff;outline-offset:2px}@media (max-width:1000px){.flcs{grid-template-columns:repeat(2,minmax(0,1fr))}.n1s{grid-template-columns:repeat(3,minmax(0,1fr))}.clt-rubs{grid-template-columns:repeat(2,minmax(0,1fr))}  .page-pulse .kpis{grid-template-columns:repeat(3,minmax(0,1fr))}.page-pulse .kpi:nth-child(4){border-left:0;padding-left:0}}@media (max-width:760px){  .page-pulse .kpis{grid-template-columns:1fr 1fr}.page-pulse .kpi{padding:12px 10px}.page-pulse .kpi:nth-child(odd){border-left:0;padding-left:0}.page-pulse .kpi:nth-child(4){border-left:1px solid #34353f;padding-left:10px}.page-pulse .kpi-valeur{font-size:34px}  .clt{padding:26px 0 22px}.clt-fmts{display:grid;grid-template-columns:1fr 1fr}.clt-fmt{border-left:0;border-top:3px solid var(--e);padding:11px 12px;gap:8px}.clt-fmt:nth-child(-n+2){border-top:0}.clt-fmt:nth-child(even){border-left:3px solid var(--e)}  .clt-fmt-nom{font-size:19px}.clt-fmt svg{width:26px;height:17px}.clt-fmt-nb{font-size:12px}  .clt-rubs{grid-template-columns:1fr 1fr;gap:0 14px}.clt-rub-nom{font-size:14px;white-space:normal;line-height:1.15}  .pods{grid-template-columns:1fr;gap:16px}.pod-1{grid-row:auto}.pod-1 .pod-rang{font-size:110px;top:-12px}.pod-1 .pod-gain{font-size:40px}.pod-1 .pod-titre{font-size:18px}  .pod-2,.pod-3{grid-template-columns:42% minmax(0,1fr);gap:0 12px}.pod-2 .pod-rang,.pod-3 .pod-rang{font-size:44px}.pod-gain{font-size:24px}.pod-titre{font-size:14px}  .suite li a{grid-template-columns:40px 72px minmax(0,1fr);gap:10px;padding-right:8px}.suite img{width:72px;height:40px}.suite-rang{font-size:26px}  .suite-valeur{grid-column:3;flex-direction:row;align-items:center;font-size:17px}.suite-piste{display:none}.suite-rub{display:none}  .flcs,.n1s{grid-template-columns:1fr;border-left:0}.flc,.n1{border-right:0;border-bottom:1px solid #dcdde3;padding:12px 0}  .flc{display:grid;grid-template-columns:130px minmax(0,1fr);column-gap:12px;row-gap:4px}.flc-img{grid-row:1 / span 3}.flc-titre{min-height:0;font-size:14px}.flc-fois{font-size:22px}.flc-barres{grid-column:1 / -1}  .n1{padding:0 12px 12px}.n1-video{display:grid;grid-template-columns:130px minmax(0,1fr);column-gap:12px;row-gap:4px}.n1-img{grid-row:1 / span 4}.n1-gain{margin:0;font-size:24px}  .page-pulse .nav-carte{border-left:0;border-top:1px solid #dcdde3;padding-left:0}}@media (prefers-reduced-motion:reduce){.clt,.clt-fmt{transition:none}}.page-pulse .page-hero .surtitre{color:var(--accent)}.page-pulse .page-hero .hero-promesse b,.page-pulse .accueil-hero .hero-promesse b{color:#000}.page-pulse .page-hero .puce{background:#fff;border:2px solid #000;color:#000;border-radius:0}.page-pulse .page-hero .puce.actif{background:#000;border-color:#000;color:#fff}.page-pulse .page-hero a.puce:hover{background:#ffe500;border-color:#000}.pods .etiquette.fmt{background:var(--e);color:var(--c)}.clt-rubriques .pods .etiquette.fmt{background:#000;color:#fff}@media (max-width:760px){.pod-2 .pod-rang,.pod-3 .pod-rang{margin-bottom:4px}.page-pulse .page-hero h1{font-size:40px}}body.page-pulse{--lo:#f0a04b;--sh:#e2689f;--di:#5b84ec;--to:#9b87f5;font-family:"Barlow","Drapeaux",sans-serif}body.page-pulse h1,body.page-pulse h2,body.page-pulse h3,body.page-pulse .pod-gain,body.page-pulse .pod-rang,body.page-pulse .suite-rang,body.page-pulse .suite-valeur,body.page-pulse .kpi-valeur,body.page-pulse .clt-fmt-nom,body.page-pulse .clt-rub-part,body.page-pulse .n1-gain,body.page-pulse .n1-pays,body.page-pulse .flc-fois,body.page-pulse .flc-ligne b,body.page-pulse .tdbx-chiffre,body.page-pulse .nav-chiffre,body.page-pulse .bc-valeur,body.page-pulse .bc-rang,body.page-pulse .pepite-fois,body.page-pulse .jauge-etat,body.page-pulse .ph-chiffre{font-family:"Bricolage Grotesque","Drapeaux",sans-serif!important;font-weight:800!important;letter-spacing:-.02em}body.page-pulse .clt{box-shadow:none;clip-path:none;border-radius:26px;padding:30px 30px 26px;margin:26px 0 0;border:1px solid color-mix(in srgb,var(--c) 28%,transparent)}body.page-pulse .clt-rubriques{border-top:1px solid #dfe3ec}body.page-pulse .clt-fmts{border:0;gap:8px;padding:6px;border-radius:18px;display:inline-flex;flex-wrap:wrap}body.page-pulse .clt-fmt{flex:0 0 auto;border:0!important;border-radius:13px;padding:10px 16px;gap:10px}body.page-pulse .clt-fmt-nom{font-size:17px}.body.page-pulse .clt-fmt-nb{margin-left:4px}body.page-pulse .clt-fmt svg{width:26px;height:17px}body.page-pulse .pod-img,body.page-pulse .suite img,body.page-pulse .flc-img,body.page-pulse .n1-img,body.page-pulse .bc-video img,body.page-pulse .pepite img{border-radius:12px}body.page-pulse .pod-1 .pod-rang{-webkit-text-stroke:0;font-size:120px;left:14px;top:10px;color:#fff;text-shadow:0 6px 24px rgba(0,0,0,.35)}body.page-pulse .pod-2 .pod-rang,body.page-pulse .pod-3 .pod-rang{font-size:54px}body.page-pulse .pod-1 .pod-gain{font-size:46px}body.page-pulse .suite{border:0;border-radius:18px;overflow:hidden;margin-top:24px}body.page-pulse .suite li a{border-bottom:1px solid rgba(0,0,0,.06)}body.page-pulse .suite-rang{font-size:26px}body.page-pulse .suite-piste,body.page-pulse .suite-piste span,body.page-pulse .clt-rub-barre,body.page-pulse .clt-rub-barre span,body.page-pulse .flc-piste,body.page-pulse .flc-barre,body.page-pulse .n1-piste,body.page-pulse .n1-piste span,body.page-pulse .bc-piste,body.page-pulse .bc-barre,body.page-pulse .pepite-piste,body.page-pulse .pepite-piste span,body.page-pulse .fmt-piste,body.page-pulse .fmt-piste span,body.page-pulse .histo span{border-radius:999px}body.page-pulse .etiquette{border-radius:6px}body.page-pulse .clt-tout{border-bottom:0;text-decoration:underline;text-underline-offset:4px}body.page-pulse .clt-rubs{gap:8px}body.page-pulse .clt-rub{border:0;border-radius:12px;padding:10px 12px}body.page-pulse .rapport-carte{border-radius:22px;padding:20px 22px;margin:22px 0 0;border-top-width:1px}body.page-pulse .bloc-titre{border-top:0;padding-top:0}body.page-pulse .flcs,body.page-pulse .n1s{border-left:0;gap:14px}body.page-pulse .flc,body.page-pulse .n1{border-right:0;border-radius:16px;padding:10px}body.page-pulse .n1-pays{font-size:18px}body.page-pulse .flc-fois{border-radius:10px;left:8px;bottom:8px;font-size:22px}body.page-pulse .nav-cartes{border-top:0;gap:14px}.body.page-pulse .nav-carte:first-child{padding-left:20px}body.page-pulse .nav-carte{border-radius:20px;border:1px solid}body.page-pulse .page-hero .puce,body.page-pulse .puce{border-radius:999px!important}body.page-pulse header.haut{border-bottom-width:1px}body.page-pulse .menu a.actif{box-shadow:none;text-decoration:underline;text-underline-offset:6px;text-decoration-thickness:2px}body.page-pulse{background:#f3f5fa;color:#1a1d2e;--texte:#1a1d2e;--doux:#646a85;--ligne:#e3e6ef;--bande:#ffffff}body.page-pulse header.haut{background:#171a2e;border-color:#171a2e}body.page-pulse .menu a{color:#c8cbe0}body.page-pulse .menu a.actif{color:#fff}body.page-pulse header .doux{color:#9aa0bd}body.page-pulse .accueil-hero,body.page-pulse .page-hero{background:#171a2e;color:#fff;box-shadow:0 0 0 100vmax #171a2e;clip-path:inset(0 -100vmax);padding-bottom:30px}body.page-pulse .hero-promesse,body.page-pulse .jauge-phrase{color:#c8cbe0}body.page-pulse .hero-promesse b{color:#fff}body.page-pulse .hero-jauge{color:#fff}body.page-pulse .kpis{background:#fff;color:#1a1d2e;box-shadow:0 1px 2px rgba(25,35,70,.05),0 10px 30px -12px rgba(25,35,70,.14);clip-path:none;border-radius:22px;padding:6px 18px;margin-top:-26px;position:relative}body.page-pulse .kpi{border-color:#eceef5}body.page-pulse .kpi-libelle{color:#646a85}body.page-pulse .kpi-valeur{color:#1a1d2e}body.page-pulse .kpi:first-child .kpi-valeur{color:#5b84ec}body.page-pulse .kpi-delta.hausse{color:#1f9d63}body.page-pulse .kpi-delta.baisse{color:#d86b2a}body.page-pulse .kpi-delta.neutre{color:#8a8fa8}body.page-pulse .clt{background:#fff;color:#1a1d2e;--e:#1a1d2e;box-shadow:0 1px 2px rgba(25,35,70,.05),0 18px 40px -20px rgba(25,35,70,.18);border:0;border-top:6px solid var(--c)}body.page-pulse .clt-fmts{background:#f3f5fa}body.page-pulse .clt-fmt{color:#3b4060}body.page-pulse .clt-fmt:hover{background:#e9ecf4}body.page-pulse .clt-fmt.actif{background:var(--c);color:#fff}body.page-pulse .suite{background:color-mix(in srgb,var(--c) 7%,#fff)}body.page-pulse .pods .etiquette.fmt,body.page-pulse .clt-rubriques .pods .etiquette.fmt{background:color-mix(in srgb,var(--c) 22%,#fff);color:#1a1d2e}body.page-pulse .pod-1 .pod-rang{color:#fff}body.page-pulse .clt-rub:hover{background:#f3f5fa}body.page-pulse .clt-rub.actif{background:#171a2e;color:#fff}body.page-pulse .clt-rub.actif .clt-rub-barre{background:rgba(255,255,255,.18)}body.page-pulse .rapport-carte{background:#fff;border:0;box-shadow:0 1px 2px rgba(25,35,70,.05),0 10px 30px -14px rgba(25,35,70,.12)}body.page-pulse .flc,body.page-pulse .n1{background:#f6f7fb}body.page-pulse .n1:first-child{background:#eef2ff}body.page-pulse .flc-barre.habitude{background:#c4c8da}body.page-pulse .flc-barre.video{background:#f0a04b}body.page-pulse .n1-piste span{background:#5b84ec}body.page-pulse .flc-fois{background:#f0a04b;color:#fff}body.page-pulse .nav-carte{background:#fff;border-color:#e3e6ef}body.page-pulse .accueil-hero .hero-promesse b{color:#fff}body.page-pulse main{padding-top:0}body.page-pulse .accueil-hero{margin-top:0;padding-top:34px}body.page-pulse .clt{outline:0}body.page-pulse .clt{clip-path:none!important}body.page-pulse .clt{box-shadow:0 1px 2px rgba(25,35,70,.05),0 18px 40px -20px rgba(25,35,70,.18)!important}body.page-pulse .clt-rubriques{border:1px solid #e3e6ef}body.page-pulse .clt{clip-path:none!important}body.page-pulse .clt{box-shadow:0 1px 2px rgba(25,35,70,.05),0 18px 40px -20px rgba(25,35,70,.18)!important}body.page-pulse .clt-rubriques{border:1px solid #e3e6ef}body.page-pulse .clt,body.page-pulse .clt-rubriques{--e:#1a1d2e!important}body.page-pulse .histo span{border-radius:8px 8px 3px 3px!important}body.page-pulse main{padding-top:0}body.page-pulse .accueil-hero{margin-top:0;padding-top:34px}body.page-pulse header.haut{background:#1b1422;border-color:#1b1422}body.page-pulse .accueil-hero,body.page-pulse .page-hero{background:#1b1422;box-shadow:0 0 0 100vmax #1b1422}body.page-pulse .hero-promesse,body.page-pulse .jauge-phrase,body.page-pulse .ph-libelle,body.page-pulse .ph-detail{color:#cfc4da}body.page-pulse .page-hero .hero-promesse b{color:#fff}body.page-pulse .page-hero .puce{background:transparent;border:1px solid #4a3b57;color:#f3eef7}body.page-pulse .page-hero .puce.actif{background:#f3eef7;border-color:#f3eef7;color:#1b1422}body.page-pulse .page-hero a.puce:hover{background:#2e2338;border-color:#6b5880}body.page-pulse .page-hero{color:#fff;padding-bottom:44px}body.page-pulse .page-hero+.sombre .kpis,body.page-pulse .page-hero~.sombre .kpis{margin-top:-26px}body.page-pulse .clt{background:linear-gradient(180deg,color-mix(in srgb,var(--c) 46%,#fff) 0,color-mix(in srgb,var(--c) 22%,#fff) 260px,color-mix(in srgb,var(--c) 8%,#fff) 620px,#fff 100%);border:0!important}body.page-pulse .clt-rubriques{background:linear-gradient(180deg,color-mix(in srgb,var(--c) 34%,#fff) 0,color-mix(in srgb,var(--c) 14%,#fff) 320px,#fff 760px);border:0!important}body.page-pulse .clt-fmts{background:rgba(255,255,255,.7);box-shadow:inset 0 0 0 1px rgba(26,29,46,.08)}body.page-pulse .clt-fmt.actif{box-shadow:0 6px 18px -8px color-mix(in srgb,var(--c) 90%,#000)}body.page-pulse .clt-rub.actif{background:#fff;color:#1a1d2e;box-shadow:inset 0 0 0 2px var(--c),0 6px 16px -10px rgba(0,0,0,.4)}body.page-pulse .clt-rub.actif .clt-rub-barre{background:rgba(0,0,0,.06)}body.page-pulse .clt-rub:hover{background:rgba(255,255,255,.6)}body.page-pulse .suite{background:#fff;box-shadow:0 1px 2px rgba(25,35,70,.05),0 10px 30px -16px rgba(25,35,70,.18)}body.page-pulse .pod-1 .pod-rang{color:#fff}body.page-pulse .pods .etiquette.fmt{background:rgba(255,255,255,.75);color:#1a1d2e}body.page-pulse .suite-piste span{background:var(--c)}body.page-pulse .kpi:first-child .kpi-valeur{color:#8e5bd6}body.page-pulse{--accent:#e5484d}body.page-pulse .etiquette.format-long{background:#f0a04b;color:#1a1d2e}body.page-pulse .etiquette.format-short{background:#e8789f;color:#fff}body.page-pulse .etiquette.format-direct{background:#7b93dc;color:#fff}body.page-pulse .pepite-fois{color:#5b84ec}body.page-pulse .pepite-piste span{background:#5b84ec}body.page-pulse .bc-barre{background:linear-gradient(90deg,#f0a04b,#e5484d)}body.page-pulse footer{border-top:1px solid #e3e6ef}html:has(body.page-pulse){overflow-x:clip}body.page-pulse .accueil-hero,body.page-pulse .page-hero{position:relative;isolation:isolate;background:transparent!important;box-shadow:none!important;clip-path:none!important}body.page-pulse .accueil-hero::before,body.page-pulse .page-hero::before{content:"";position:absolute;top:0;bottom:0;left:-100vmax;right:-100vmax;z-index:-1;background:radial-gradient(900px 460px at calc(50% + 380px) 35%,color-mix(in srgb,var(--theme) 40%,#1b1422),transparent 70%),linear-gradient(180deg,#1b1422 0,color-mix(in srgb,var(--theme) 16%,#1b1422) 100%)}@media (max-width:760px){body.page-pulse .accueil-hero::before,body.page-pulse .page-hero::before{background:radial-gradient(520px 420px at 50% 75%,color-mix(in srgb,var(--theme) 38%,#1b1422),transparent 70%),linear-gradient(180deg,#1b1422,color-mix(in srgb,var(--theme) 16%,#1b1422))}}body.page-pulse .kpi:first-child .kpi-valeur{color:color-mix(in srgb,var(--theme) 75%,#3a1d00)}body.page-pulse header.haut{background:#1b1422}body.page-pulse{--theme:#f0a04b;--s1:#f2a65a;--s2:#9b8cf0;--s3:#5fbf9a;--s4:#ec7fa8;--s5:#8fa1b8;--s6:#6aa8d8;--s7:#c9789b;--s-autres:#cbc5d1}body.page-pulse .kpis{background:linear-gradient(180deg,color-mix(in srgb,var(--theme) 30%,#fff) 0,color-mix(in srgb,var(--theme) 10%,#fff) 70%,#fff 100%)}body.page-pulse .accueil-hero::before,body.page-pulse .page-hero::before,body.page-pulse .kpis{transition:background .35s}body.page-pulse .kpi{border-color:rgba(26,29,46,.08)}body.page-pulse .rc-lien,body.page-pulse .tdbx-lien{border-bottom-width:2px}@media (max-width:760px){body.page-pulse .clt{padding:22px 16px 18px;border-radius:20px}body.page-pulse .clt-fmts{display:grid;grid-template-columns:1fr 1fr;width:100%;box-sizing:border-box}body.page-pulse .clt-fmt{padding:10px 10px;gap:8px;min-width:0}body.page-pulse .clt-fmt-nom{font-size:15px;white-space:nowrap}body.page-pulse .clt-fmt-nb{display:none}}.info-direct{background:var(--carte);border:1px solid var(--ligne);border-radius:14px;padding:12px 16px;margin:0 0 12px;font-size:14px;line-height:1.5}
.stat-table{width:100%;border-collapse:collapse;background:var(--carte);border:1px solid var(--ligne);border-radius:14px;overflow:hidden;font-size:14px}
.stat-table th,.stat-table td{padding:9px 12px;border-bottom:1px solid var(--ligne);text-align:left}
.stat-table th{font-size:12px;color:var(--doux);font-weight:600}
.stat-table td.n,.stat-table th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.barre{display:inline-block;height:8px;border-radius:0 4px 4px 0;background:var(--accent);vertical-align:middle;margin-right:6px;min-width:2px}
.tableau-defile{overflow-x:auto}
:root{--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--s6:#008a17;--s7:#6a4ce2;--s-autres:#b8b8bd}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;--s6:#0aac23;--s7:#9887ef;--s-autres:#5c5c66}}
.bloc-titre{margin:34px 0 12px}.bloc-titre h2{margin:0;font-size:22px;letter-spacing:-.02em}.bloc-titre p{margin:4px 0 0;color:var(--doux);font-size:14px}
.vide-bloc{color:var(--doux);font-size:14px;padding:14px;border:1px dashed var(--ligne);border-radius:12px;margin:0}
.podium{display:grid;grid-template-columns:1fr 1.15fr 1fr;gap:16px;align-items:end}
.marche{display:flex;flex-direction:column;gap:6px;text-decoration:none;color:inherit}
.marche:hover{text-decoration:none}.marche:hover .marche-titre{text-decoration:underline}
.marche-image{position:relative;display:block}
.marche-image img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:14px;display:block;background:var(--ligne);box-shadow:0 8px 24px rgba(0,0,0,.12)}
.medaille{position:absolute;top:-12px;left:-10px;width:40px;height:40px;border-radius:50%;display:grid;place-items:center;font-weight:900;font-size:18px;color:#1a1a1a;border:3px solid var(--fond)}
.marche-1 .medaille{background:linear-gradient(135deg,#ffe27a,#f2a600);width:48px;height:48px;font-size:22px}
.marche-2 .medaille{background:linear-gradient(135deg,#f1f1f4,#a9a9b3)}.marche-3 .medaille{background:linear-gradient(135deg,#f3c39a,#c0763f)}
.marche-titre{font-weight:700;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.marche-1 .marche-titre{font-size:17px}
.marche-meta{font-size:13px;color:var(--doux)}
.marche-valeur{font-size:26px;font-weight:900;letter-spacing:-.02em;font-variant-numeric:tabular-nums}.marche-1 .marche-valeur{font-size:32px;color:var(--accent)}
.marche-valeur small{font-size:12px;font-weight:600;color:var(--doux);letter-spacing:0;margin-left:4px}
.marche-socle{display:flex;align-items:flex-start;justify-content:center;border-radius:10px 10px 0 0;background:linear-gradient(180deg,var(--surligne),transparent);border:1px solid var(--ligne);border-bottom:0}
.marche-socle span{font-size:26px;font-weight:900;color:var(--doux);margin-top:6px}.marche-1 .marche-socle span{color:var(--accent)}
@media (max-width:700px){.podium{grid-template-columns:1fr}.marche-socle{display:none}.marche-1{order:-1}}
.anneau-zone{display:grid;grid-template-columns:240px minmax(0,1fr);gap:28px;align-items:center}
.anneau{width:100%;max-width:240px}
.anneau-valeur{font-size:22px;font-weight:900;fill:var(--texte);pointer-events:none}.anneau-libelle{font-size:10px;fill:var(--doux);pointer-events:none}
.legende-anneau{list-style:none;margin:0;padding:0}
.legende-anneau li{border-top:1px solid var(--ligne)}
.leg-lien{display:grid;grid-template-columns:14px minmax(0,1fr) 52px 110px 80px 18px;gap:10px;align-items:center;padding:7px 6px;font-size:14px;color:inherit;text-decoration:none;border-radius:8px}
.leg-lien:hover{background:var(--fond);text-decoration:none}.leg-lien:hover .leg-nom{text-decoration:underline}
.leg-fleche{color:var(--doux);text-align:right}.leg-lien:hover .leg-fleche{color:var(--accent)}
.anneau .arc{cursor:pointer;transition:stroke-width .15s}.anneau a:hover .arc{stroke-width:34}
.legende-anneau li:first-child{border-top:0}
.pastille-r{width:12px;height:12px;border-radius:3px}
.leg-part{font-weight:800;text-align:right;font-variant-numeric:tabular-nums}.leg-moy,.leg-nb{color:var(--doux);text-align:right;font-variant-numeric:tabular-nums;font-size:13px}
@media (max-width:700px){.anneau-zone{grid-template-columns:1fr}.anneau{margin:0 auto}.leg-lien{grid-template-columns:14px minmax(0,1fr) 46px 90px 14px}.leg-nb{display:none}}
.barres-classement{display:flex;flex-direction:column;gap:4px}
.bc-ligne{display:grid;grid-template-columns:22px minmax(0,1fr) 70px;gap:10px;align-items:center;padding:4px 0}
.bc-rang{font-weight:800;color:var(--doux);text-align:center}.bc-ligne:nth-child(-n+3) .bc-rang{color:var(--accent)}
.bc-video{display:grid;grid-template-columns:64px minmax(0,1fr);gap:10px;align-items:center;min-width:0;text-decoration:none;color:inherit}
.bc-video img{width:64px;aspect-ratio:16/9;object-fit:cover;border-radius:5px;background:var(--ligne)}
.bc-texte{display:flex;flex-direction:column;gap:4px;min-width:0}
.bc-titre{font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bc-piste{height:10px;background:var(--fond);border-radius:4px}.bc-barre{display:block;height:100%;border-radius:0 4px 4px 0;background:linear-gradient(90deg,#ffb020,var(--accent))}
.bc-valeur{font-weight:900;text-align:right;font-variant-numeric:tabular-nums}
.pepites{display:flex;flex-direction:column;gap:10px}
.pepite{display:grid;grid-template-columns:128px minmax(0,1fr);gap:12px;align-items:center;text-decoration:none;color:inherit;padding:6px;border-radius:12px}
.pepite:hover{background:var(--fond);text-decoration:none}
.pepite img{width:128px;aspect-ratio:16/9;object-fit:cover;border-radius:8px;background:var(--ligne)}
.pepite-texte{display:flex;flex-direction:column;gap:3px;min-width:0}
.pepite-fois{font-size:26px;font-weight:900;color:var(--accent);line-height:1}
.pepite-titre{font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pepite-meta{font-size:12px;color:var(--doux)}
.pepite-piste{height:6px;background:var(--fond);border-radius:3px;overflow:hidden}.pepite-piste span{display:block;height:100%;background:linear-gradient(90deg,#ffb020,var(--accent))}
.entrees{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:14px}
@media (max-width:1000px){.entrees{grid-template-columns:repeat(2,minmax(0,1fr))}}
.entree{display:flex;flex-direction:column;gap:5px;text-decoration:none;color:inherit}
.entree:hover .entree-titre{text-decoration:underline}
.entree-image{position:relative;display:block}.entree-image img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:10px;display:block;background:var(--ligne)}
.badge-nouveau{position:absolute;left:8px;bottom:8px;background:var(--nouveau);color:#fff;font-size:11px;font-weight:800;padding:3px 8px;border-radius:999px}
.entree-titre{font-size:13px;font-weight:700;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.entree-meta{font-size:12px;color:var(--doux)}
.pays-ligne{display:grid;grid-template-columns:150px minmax(0,1.3fr) minmax(0,1fr) 80px;gap:14px;align-items:center;padding:9px 0;border-top:1px solid var(--ligne)}
.pays-ligne:first-of-type{border-top:0}
.pays-nom{font-weight:800;display:flex;align-items:center;gap:8px}.drapeau{font-size:22px}
.pays-video{display:grid;grid-template-columns:96px minmax(0,1fr);gap:10px;align-items:center;min-width:0;text-decoration:none;color:inherit}
.pays-video img{width:96px;aspect-ratio:16/9;object-fit:cover;border-radius:6px;background:var(--ligne)}
.pays-video span{font-size:13px;font-weight:600;display:flex;flex-direction:column;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pays-video small{font-weight:400;color:var(--doux)}
.pays-piste{height:12px;background:var(--fond);border-radius:4px}.pays-barre{display:block;height:100%;background:var(--accent);border-radius:0 4px 4px 0}
.pays-valeur{font-weight:900;text-align:right;font-variant-numeric:tabular-nums}
@media (max-width:760px){.pays-ligne{grid-template-columns:110px minmax(0,1fr) 70px}.pays-piste{display:none}.pays-video img{display:none}.pays-video{grid-template-columns:1fr}}
.nav-carte{position:relative}.nav-chiffre{font-size:30px;font-weight:900;color:var(--accent);letter-spacing:-.02em;line-height:1}

.kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin:16px 0}
@media (max-width:1000px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
.kpi{background:var(--carte);border:1px solid var(--ligne);border-radius:14px;padding:14px 16px;border-top:3px solid var(--accent)}
.kpi-libelle{font-size:12px;color:var(--doux);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.kpi-valeur{font-size:30px;font-weight:800;letter-spacing:-.02em;margin:4px 0 2px;font-variant-numeric:tabular-nums}
.kpi-delta{font-size:12px;font-weight:600}.kpi-delta.hausse{color:var(--monte)}.kpi-delta.baisse{color:var(--descend)}.kpi-delta.neutre{color:var(--doux);font-weight:500}
.duo{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:14px 0}
@media (max-width:900px){.duo{grid-template-columns:1fr}}
.rapport-carte{background:var(--carte);border:1px solid var(--ligne);border-radius:16px;padding:16px 18px;margin:14px 0;min-width:0}
.duo .rapport-carte,.mouvements .rapport-carte{margin:0}
.rapport-carte h3{margin:0;font-size:17px;letter-spacing:-.01em}
.rc-entete{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:10px}
.rc-entete p{margin:2px 0 0;color:var(--doux);font-size:13px}
.rc-lien{font-size:13px;font-weight:600;color:var(--accent);white-space:nowrap}
.rt-liste{list-style:none;margin:0;padding:0}
.rt-ligne{display:grid;grid-template-columns:28px 96px minmax(0,1fr) 72px;gap:10px;align-items:center;padding:8px 0;border-top:1px solid var(--ligne)}
.rt-ligne:first-child{border-top:0}
.rt-rang{font-weight:800;font-size:16px;color:var(--doux);text-align:center}.rt-ligne:nth-child(-n+3) .rt-rang{color:var(--accent)}
.rt-vignette img{width:96px;aspect-ratio:16/9;object-fit:cover;border-radius:6px;display:block;background:var(--ligne)}
.rt-texte{display:flex;flex-direction:column;min-width:0;gap:2px}
.rt-titre{font-weight:600;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rt-meta{font-size:12px;color:var(--doux);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rt-barre{height:5px;background:var(--ligne);border-radius:3px;overflow:hidden;margin-top:3px}.rt-barre span{display:block;height:100%;background:var(--accent);border-radius:0 3px 3px 0}
.rt-valeur{font-weight:800;text-align:right;font-variant-numeric:tabular-nums;font-size:14px}
@media (max-width:600px){.rt-ligne{grid-template-columns:24px minmax(0,1fr) 64px}.rt-vignette{display:none}}
.repartition{display:flex;flex-direction:column;gap:8px}
.rep-ligne{display:grid;grid-template-columns:210px minmax(0,1fr) 48px 110px;gap:12px;align-items:center;font-size:14px}
.rep-nom{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.rep-piste{height:12px;background:var(--fond);border-radius:4px}
.rep-barre{display:block;height:100%;background:var(--accent);border-radius:0 4px 4px 0}
.rep-part{font-weight:800;text-align:right;font-variant-numeric:tabular-nums}.rep-moy{color:var(--doux);text-align:right;font-variant-numeric:tabular-nums}
@media (max-width:700px){.rep-ligne{grid-template-columns:120px minmax(0,1fr) 42px}.rep-moy{display:none}}
.mouvements{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:14px 0}
@media (max-width:900px){.mouvements{grid-template-columns:1fr}}
.mouvements h3{margin-bottom:8px}
.mv-liste{margin:0;padding:0;list-style:none;font-size:14px}
.rapport-carte .monde{border:0;border-radius:0;background:transparent}.rapport-carte .monde li{padding-left:0;padding-right:0}
.mv-liste li{padding:5px 0;display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:8px}
.mv-liste a{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600}
.mv-chaine{grid-column:1;font-size:12px;color:var(--doux)}.mv-valeur{grid-column:2;grid-row:1;font-weight:800;font-variant-numeric:tabular-nums}
.nav-cartes{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:14px 0}

.accueil-hero{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:28px;align-items:center;background:#0f1020;color:#f3f3fb;border-radius:22px;padding:30px 28px;margin:4px 0 8px}
.accueil-hero .surtitre{color:#a5a8c8}
.accueil-hero h1{font-size:34px;line-height:1.15;margin:8px 0 12px;letter-spacing:-.025em}
.hero-promesse{color:#c9cbe4;font-size:16px;margin:0;max-width:52ch}
.hero-jauge{text-align:center;color:#f3f3fb}
.jauge{width:100%;max-width:280px;display:block;margin:0 auto}
.jauge-etat{font-size:24px;font-weight:800;margin-top:4px;background:linear-gradient(90deg,#ffb020,#ff4f4f);-webkit-background-clip:text;background-clip:text;color:transparent}
.jauge-phrase{color:#c9cbe4;font-size:14px}.jauge-detail{color:#a5a8c8;font-size:12px;margin-top:6px}
@media (max-width:760px){.accueil-hero{grid-template-columns:1fr;padding:22px 18px}.accueil-hero h1{font-size:26px}}
.titre-section{font-size:22px;margin:40px 0 8px}
.faits{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}
.fait{display:block;background:var(--carte);border:1px solid var(--ligne);border-radius:16px;padding:16px 18px;text-decoration:none}
a.fait:hover{border-color:var(--accent);text-decoration:none}
.fait-icone{font-size:22px}.fait-titre{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--doux);margin-top:6px;font-weight:600}
.fait-valeur{font-size:24px;font-weight:800;margin:4px 0;letter-spacing:-.02em}
.fait-texte{font-size:13px;color:var(--doux);line-height:1.35}
.top-liste{list-style:none;margin:0;padding:0;background:var(--carte);border:1px solid var(--ligne);border-radius:16px;overflow:hidden}
.top-ligne{display:grid;grid-template-columns:40px 112px minmax(0,1fr) 180px;gap:14px;align-items:center;padding:10px 16px;border-top:1px solid var(--ligne)}
.top-ligne:first-child{border-top:0}
.top-rang{font-size:22px;font-weight:800;text-align:center;color:var(--doux)}
.top-ligne:nth-child(-n+3) .top-rang{color:var(--accent)}
.top-vignette img{width:112px;aspect-ratio:16/9;object-fit:cover;border-radius:8px;display:block;background:var(--ligne)}
.top-texte{display:flex;flex-direction:column;min-width:0}
.top-titre{font-weight:600;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.top-meta{font-size:13px;color:var(--doux);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.top-mesure{display:flex;flex-direction:column;gap:6px;align-items:flex-end}
.top-valeur{font-weight:800;font-size:17px;font-variant-numeric:tabular-nums}
.top-barre{width:100%;height:6px;background:var(--ligne);border-radius:3px;overflow:hidden}
.top-barre span{display:block;height:100%;background:linear-gradient(90deg,#ffb020,var(--accent));border-radius:0 3px 3px 0}
@media (max-width:700px){.top-ligne{grid-template-columns:30px minmax(0,1fr) 92px;gap:10px}.top-vignette{display:none}.top-valeur{font-size:14px}}
.lien-suite{margin-top:10px}
.meteo-bandeau{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.meteo-case{display:flex;flex-direction:column;gap:2px;background:var(--carte);border:1px solid var(--ligne);border-radius:14px;padding:12px 14px}
.meteo-icone{font-size:22px}.meteo-nom{font-size:13px;font-weight:600}.meteo-valeur{font-size:20px;font-weight:800;font-variant-numeric:tabular-nums}
.monde{list-style:none;padding:0;margin:0;background:var(--carte);border:1px solid var(--ligne);border-radius:16px;overflow:hidden}
.monde li{display:grid;grid-template-columns:130px minmax(0,1fr) auto;gap:14px;padding:11px 16px;border-top:1px solid var(--ligne);align-items:center}
.monde li:first-child{border-top:0}
.monde-pays{font-weight:700}.monde-titre{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.monde-valeur{font-weight:800;font-variant-numeric:tabular-nums}
@media (max-width:600px){.monde li{grid-template-columns:90px minmax(0,1fr)}.monde-valeur{grid-column:2}}
.nav-cartes{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}
.nav-carte{display:flex;flex-direction:column;gap:4px;background:var(--carte);border:1px solid var(--ligne);border-radius:16px;padding:16px 18px;text-decoration:none}
.nav-carte:hover{border-color:var(--accent);text-decoration:none}
.nav-titre{font-weight:700;font-size:16px}.nav-texte{font-size:13px;color:var(--doux)}

.statut{display:inline-block;font-size:13px;font-weight:600;padding:4px 10px;border-radius:999px}
.statut.fini{background:#14804a;color:#fff}.statut.encours{background:var(--surligne);color:var(--accent);border:1px solid var(--accent)}
.surtitre-clair{text-transform:uppercase;letter-spacing:.1em;font-size:12px;color:var(--doux);margin:0}
.tdb{--tdb-fond:#0f1020;--tdb-carte:#181a30;--tdb-ligne:#2a2d4a;--tdb-texte:#f3f3fb;--tdb-doux:#a5a8c8}
.tdb{background:var(--tdb-fond);color:var(--tdb-texte);border-radius:20px;padding:22px 18px 26px;margin:0 -4px}
.tdb .doux,.tdb .petit.doux{color:var(--tdb-doux)}
.tdb h2{color:var(--tdb-texte)}
.entete-tdb h1{font-size:34px;margin:0;background:linear-gradient(90deg,#ff5a4f,#ffb020 50%,#ff4fd8);-webkit-background-clip:text;background-clip:text;color:transparent}
.surtitre{text-transform:uppercase;letter-spacing:.12em;font-size:12px;color:var(--tdb-doux);margin:0}
.tdb .puce{background:var(--tdb-carte);border-color:var(--tdb-ligne);color:var(--tdb-texte)}
.tdb .puce.actif{background:linear-gradient(90deg,#ff5a4f,#ff4fd8);border-color:transparent}
.tuiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:16px 0}
.tuile{background:var(--tdb-carte,var(--carte));border:1px solid var(--tdb-ligne,var(--ligne));border-radius:16px;padding:14px 16px}
.tuile .valeur{font-size:32px;font-weight:800;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.tuile .libelle{font-size:13px;color:var(--tdb-doux,var(--doux));margin-top:2px}
.tuile .detail{font-size:12px;color:var(--tdb-doux,var(--doux));margin-top:6px;opacity:.85}
.grille-tdb{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.panneau-tdb{background:var(--tdb-carte);border:1px solid var(--tdb-ligne);border-radius:16px;padding:6px 16px 14px;margin-top:14px;min-width:0}
.grille-tdb .panneau-tdb{margin-top:0}.panneau-tdb.large{grid-column:1 / -1}
.panneau-tdb h2{font-size:17px;margin:12px 0 10px}
@media (max-width:800px){.grille-tdb{grid-template-columns:1fr}}
.tdb .stat-table{background:transparent;border-color:var(--tdb-ligne);color:var(--tdb-texte)}
.tdb .stat-table th,.tdb .stat-table td{border-color:var(--tdb-ligne)}.tdb .stat-table th{color:var(--tdb-doux)}
.tdb .barre{background:linear-gradient(90deg,#ff5a4f,#ff4fd8)}
.carte-chaleur td.case{background:color-mix(in srgb,#ff5a4f var(--i),transparent)}
.carte-chaleur td.vide-case{color:var(--tdb-doux)}
.duel{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.tdb .duel .tuile{background:var(--tdb-fond)}
.partage{display:flex;gap:2px;height:14px;margin:14px 0 8px}
.partage span{border-radius:4px}.seg-long{background:#ffb020}.seg-short{background:#ff4fd8}
.legende{display:flex;gap:16px;font-size:13px;color:var(--tdb-doux)}
.pastille{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px;vertical-align:middle}.pastille.long{background:#ffb020}.pastille.short{background:#ff4fd8}
.ligne-courbe{display:grid;grid-template-columns:22px minmax(0,1fr) 160px 70px;gap:10px;align-items:center;padding:8px 0;border-top:1px solid var(--tdb-ligne)}
.ligne-courbe:first-of-type{border-top:0}
.rang-mini{font-weight:800;color:#ffb020}.titre-mini{font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.spark{color:#ff4fd8;overflow:visible}
@media (max-width:600px){.ligne-courbe{grid-template-columns:22px minmax(0,1fr) 100px}.ligne-courbe .petit{display:none}.spark{width:100px}}
.tdb .carte{background:var(--tdb-carte);border-color:var(--tdb-ligne)}.tdb .carte .haut-carte{color:#ffb020}
.tdb a{color:inherit}

.soustitre{color:var(--doux);font-size:14px;margin:-4px 0 10px}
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
/* ---- classement aéré (pages pays, semaine, mois) ---- */
.rapport-carte .liste{border:0;border-radius:0;background:transparent}
.rangee{display:grid;grid-template-columns:34px 62px 112px minmax(0,1fr) 200px 56px;gap:14px;align-items:center;padding:10px 8px;border-top:1px solid var(--ligne);border-radius:10px}
.rangee:not(.entete):hover{background:var(--fond)}
.rangee .rang{font-weight:800;font-size:17px;text-align:center;font-variant-numeric:tabular-nums}
.rangee img{width:112px;aspect-ratio:16/9;object-fit:cover;border-radius:8px;display:block;background:var(--ligne)}
.r-texte{min-width:0}
.rangee .titre{font-weight:600;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.rangee .meta{color:var(--doux);font-size:12.5px;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.point{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:1px;flex:none}
.r-mesure{display:flex;flex-direction:column;gap:5px;align-items:flex-end;font-variant-numeric:tabular-nums;min-width:0}
.r-mesure b{font-size:16px;font-weight:800;white-space:nowrap}
.provisoire{font-size:11px;font-weight:600;color:var(--doux)}
.r-barre{width:100%;height:5px;background:var(--ligne);border-radius:3px;overflow:hidden}.r-barre span{display:block;height:100%;background:var(--accent);opacity:.8;border-radius:0 3px 3px 0}
.r-mesure small{font-size:12px;color:var(--doux);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.r-fois{font-size:13px;color:var(--doux);text-align:right;font-variant-numeric:tabular-nums}
.r-fois.fort{color:var(--texte);font-weight:800}
.mvt{font-size:12px;font-weight:600;text-align:center;white-space:nowrap;color:var(--doux)}
.mvt.monte{color:var(--monte)}.mvt.descend{color:var(--descend)}.mvt.nouveau{color:var(--nouveau);font-weight:500}
.rangee.entete{font-size:11px;color:var(--doux);font-weight:600;text-transform:uppercase;letter-spacing:.04em;padding-top:4px;padding-bottom:6px;border-top:0}
.rangee.entete .r-mesure,.rangee.entete .r-fois{font-size:11px;color:var(--doux);font-weight:600}
@media (max-width:760px){.rangee{grid-template-columns:26px 84px minmax(0,1fr);gap:10px;padding:10px 4px}.rangee img{width:84px}
.rangee .mvt,.rangee .r-fois,.rangee.entete{display:none}
.rangee .r-mesure{grid-column:2 / 4;flex-direction:row;align-items:center;gap:10px}.r-mesure b{font-size:14px}.r-barre{flex:1}.r-mesure small{display:none}}
.filtres-zone{display:flex;flex-direction:column;gap:6px;margin:2px 0 12px}
.filtres-zone .puces{margin:0;gap:6px}
.filtres .puce{font-size:13px;padding:5px 11px}
.segment{gap:0 !important}.segment .puce{border-radius:0;margin-left:-1px}
.segment .puce:first-of-type{border-radius:999px 0 0 999px;margin-left:0}.segment .puce:last-of-type{border-radius:0 999px 999px 0}
.plus-rubriques{color:var(--doux) !important;border-style:dashed !important}
@media (max-width:760px){.segment{gap:6px !important}.segment .puce{border-radius:999px !important;margin-left:0}}
.suite-liste{text-align:center;margin:14px 0 4px}
.rt-sous{display:block;font-size:11px;font-weight:500;color:var(--doux)}
a.kpi-lien{display:block;color:inherit;text-decoration:none;transition:border-color .15s,transform .15s}
a.kpi-lien:hover{border-color:var(--accent);text-decoration:none;transform:translateY(-2px)}
/* ---- bandeau sombre des pages ---- */
.page-hero{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:24px;align-items:center;background:#0f1020;color:#f3f3fb;border-radius:22px;padding:26px 28px;margin:4px 0 10px}
.page-hero .surtitre{color:#a5a8c8}
.page-hero h1{font-size:32px;line-height:1.15;margin:6px 0 10px;letter-spacing:-.025em}
.page-hero .hero-promesse b{color:#fff}
.page-hero .puces{margin:16px 0 0}
.page-hero .puce{background:#181a30;border-color:#2a2d4a;color:#f3f3fb}
.page-hero .puce.actif{background:#f3f3fb;border-color:#f3f3fb;color:#0f1020}
.page-hero a.puce:hover{border-color:#a5a8c8;text-decoration:none}
.page-hero .statut{margin-right:6px}
.ph-droite{text-align:right}
.ph-chiffre{font-size:46px;font-weight:900;letter-spacing:-.03em;line-height:1;background:linear-gradient(90deg,#ffb020,#ff5a4f);-webkit-background-clip:text;background-clip:text;color:transparent;font-variant-numeric:tabular-nums}
.ph-libelle{color:#c9cbe4;font-size:14px;margin-top:8px}.ph-detail{color:#a5a8c8;font-size:12px;margin-top:4px}
@media (max-width:760px){.page-hero{grid-template-columns:1fr;padding:22px 18px}.page-hero h1{font-size:25px}.ph-droite{text-align:left}.ph-chiffre{font-size:38px}}
.onglets-page{margin:18px 0 4px}
.an-fiche{display:flex;flex-direction:column;gap:12px}
.an-entete{display:grid;grid-template-columns:200px minmax(0,1fr);gap:16px;align-items:start}
.an-entete img{width:200px;aspect-ratio:16/9;object-fit:cover;border-radius:10px;display:block;background:var(--ligne)}
.an-titre{display:block;font-weight:800;font-size:17px;line-height:1.3;margin:6px 0 4px}
.an-chiffre{font-weight:800;margin-top:6px;font-variant-numeric:tabular-nums}
.an-badge{display:inline-block;font-size:12px;font-weight:700;padding:3px 10px;border-radius:999px}
.an-oui{background:color-mix(in srgb,var(--monte) 14%,transparent);color:var(--monte)}.an-non{background:color-mix(in srgb,var(--descend) 14%,transparent);color:var(--descend)}
.an-resume{margin:0;font-size:15px}
.an-fiche h4{margin:0 0 4px;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--doux)}
.an-fiche p{margin:0}
.an-explication{border-left:3px solid var(--texte);padding:4px 0 4px 12px}
.an-grille{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.an-bloc{background:var(--fond);border-radius:10px;padding:10px 12px;font-size:14px}
.an-lecons ul{margin:4px 0 0;padding-left:20px}
.an-script summary{cursor:pointer;font-weight:600}.an-script p{margin-top:8px;padding:12px;background:var(--fond);border-radius:10px;white-space:pre-line}
@media (max-width:700px){.an-entete{grid-template-columns:1fr}.an-entete img{width:100%}.an-grille{grid-template-columns:1fr}}
.flops{display:flex;flex-direction:column;gap:10px}
.flop{display:grid;grid-template-columns:128px minmax(0,1fr);gap:12px;align-items:center;color:inherit;text-decoration:none;padding:6px;border-radius:12px}
.flop:hover{background:var(--fond);text-decoration:none}
.flop img{width:128px;aspect-ratio:16/9;object-fit:cover;border-radius:8px;background:var(--ligne)}
.flop-texte{display:flex;flex-direction:column;gap:3px;min-width:0}
.flop-fois{font-size:18px;font-weight:900;color:var(--descend);line-height:1.1}
.flop-titre{font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.flop-meta{font-size:12px;color:var(--doux);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.flop-barres{display:flex;flex-direction:column;gap:3px;margin-top:2px}
.flop-ligne{display:grid;grid-template-columns:76px minmax(0,1fr) 56px;gap:8px;align-items:center;font-size:12px}
.flop-nom{color:var(--doux)}.flop-ligne b{text-align:right;font-variant-numeric:tabular-nums}
.flop-piste{height:6px;background:var(--fond);border-radius:3px;overflow:hidden}
.flop-barre{display:block;height:100%;border-radius:0 3px 3px 0}.flop-barre.video{background:var(--descend)}.flop-barre.habitude{background:var(--s-autres)}
@media (max-width:600px){.flop{grid-template-columns:96px minmax(0,1fr)}.flop img{width:96px}}
.an-duree{font-size:13px;color:var(--doux);margin-top:4px}.an-duree b{color:var(--monte);font-weight:700}
.an-tranches{display:flex;flex-direction:column;gap:10px;margin-top:10px}
.an-tranche{background:var(--fond);border-radius:10px;padding:10px 12px;font-size:14px}.an-script .an-tranche p{margin:4px 0 0;padding:0;background:none}
.an-plus{color:var(--monte)}.an-moins{color:var(--descend)}
.an-partielle{margin:0;padding:8px 12px;border-radius:10px;background:color-mix(in srgb,var(--descend) 12%,transparent);color:var(--descend);font-weight:600;font-size:13px}
.kpis-3{grid-template-columns:repeat(3,minmax(0,1fr))}@media (max-width:760px){.kpis-3{grid-template-columns:1fr}}
.rs-ligne{grid-template-columns:28px minmax(0,1fr) 90px}
.kpi .statut{font-size:14px}
.duo .anneau-zone{grid-template-columns:1fr;gap:16px}.duo .anneau{max-width:200px;margin:0 auto}
.duo .leg-lien{grid-template-columns:14px minmax(0,1fr) 46px 100px 14px}.duo .leg-nb{display:none}
.jour-carte{margin:0;display:flex;flex-direction:column;gap:4px}.jour-titre{font-weight:800;font-size:17px}
.jour-carte .puces{margin:6px 0 0;gap:6px}.jour-carte .puce{font-size:13px;padding:4px 10px}
.jours{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;margin-top:14px}
/* ---- lignes de tableau cliquables (météo) ---- */
tr.ligne-cliquable{position:relative;cursor:pointer}
tr.ligne-cliquable:hover td{background:color-mix(in srgb,var(--accent) 7%,transparent)}
.lien-ligne{font-weight:600}.lien-ligne::after{content:"";position:absolute;inset:0}
.fleche-ligne{color:var(--doux);text-align:right;width:20px}tr.ligne-cliquable:hover .fleche-ligne{color:var(--accent)}
/* ---- tableau de bord : liens et fusées adoucies ---- */
a.tuile-lien{display:block;color:inherit;text-decoration:none;transition:border-color .15s,transform .15s}
a.tuile-lien:hover{border-color:#a5a8c8;text-decoration:none;transform:translateY(-2px)}
.tdb-entete{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.tdb-lien{font-size:13px;font-weight:600;color:#ffb020 !important;white-space:nowrap}
.tdb-suite{margin:14px 0 4px}
.tdb-bouton{display:inline-block;padding:9px 16px;border-radius:999px;border:1px solid var(--tdb-ligne);background:var(--tdb-carte);font-weight:600;font-size:14px}
.tdb-bouton:hover{border-color:#a5a8c8;text-decoration:none}
.tdb .puce.actif{background:#f3f3fb;border-color:#f3f3fb;color:#0f1020}
.tdb .bc-piste{background:var(--tdb-ligne)}.tdb .bc-barre{background:#ffb020;opacity:.85}
.tdb .bc-rang{color:var(--tdb-doux)}.tdb .bc-ligne:nth-child(-n+3) .bc-rang{color:#ffb020}
.tdb tr.ligne-cliquable:hover td{background:rgba(255,255,255,.05)}
.carte-chaleur td.case{padding:0}
.carte-chaleur td.case a{display:block;padding:9px 12px;color:inherit}
.carte-chaleur td.case a:hover{outline:2px solid #ffb020;outline-offset:-2px;text-decoration:none}
.carte-chaleur td.vide-case{padding:9px 12px}
.carte-chaleur th a{color:inherit}
"""


# Un numéro de version du style : il change dès que le style change, ce qui oblige
# les navigateurs à recharger le nouveau style au lieu de garder l'ancien en mémoire.
import hashlib
VERSION_STYLE = hashlib.md5(STYLE.encode("utf-8")).hexdigest()[:8]


def gabarit(titre, corps, racine, actif, date_maj, sombre=False):
    menu = [("index.html", "Aujourd'hui", "accueil"), ("tableau-de-bord.html", "Tableau de bord", "tdb"),
            ("semaine/index.html", "Semaine", "semaine"), ("mois/index.html", "Mois", "mois"), ("pays/FR.html", "Pays", "pays"),
            ("accelerations.html", "Accélérations", "accelerations"), ("flops.html", "Flops", "flops"), ("reseaux.html", "TikTok & Instagram", "reseaux"), ("analyses.html", "Analyses", "analyses"),
            ("archives/index.html", "Archives", "archives")]
    liens = "".join(f'<a href="{racine}{h}" class="{"actif" if c == actif else ""}">{t}</a>' for h, t, c in menu)
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Cache-Control" content="no-cache">
<title>{html.escape(titre)}</title>
<link rel="icon" type="image/png" href="{racine}favicon.png?v=2">
<link rel="apple-touch-icon" href="{racine}apple-touch-icon.png?v=2">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto:wght@900&amp;text=VyouPulse&amp;display=swap">
{'<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,700;12..96,800&family=Barlow:wght@400;500;600;700;800&display=swap">' if sombre else ""}
<link rel="stylesheet" href="{racine}style.css?v={VERSION_STYLE}">
</head>
<body{' class="page-pulse"' if sombre else ""}>
<header class="haut"><div class="dedans">
<a class="logo" href="{racine}index.html" aria-label="VyouPulse, accueil"><img src="{racine}{'logo-clair.png' if sombre else 'logo.png'}?v=2" alt="VyouPulse" width="181" height="36"></a>
<nav class="menu">{liens}</nav>
<span class="doux petit">Mis à jour le {date_fr(date_maj)} · nouveau relevé chaque matin, en général entre 7 h et 8 h (heure de Paris)</span>
</div></header>
<main>
{corps}
</main>
<footer><a href="{racine}chaines-suivies.html"><b>Chaînes suivies</b></a> · Données : API YouTube Data, relevées une fois par jour. Les vidéos viennent des listes "populaires" de YouTube
dans chaque pays et de la liste des chaînes suivies, filtrées par langue. Les vues sont des vues mondiales. "×N" compare les vues de la vidéo
à la moyenne de sa chaîne (vues totales divisées par le nombre de vidéos) : c'est une estimation. Drapeaux : Twemoji (licence CC-BY 4.0).</footer>
{SCRIPT}
</body>
</html>
"""


def badge_mouvement(m):
    """Le petit signe d'évolution depuis hier, discret."""
    if m == "":
        return '<div class="mvt egal"></div>'
    if m == "nouveau":
        return '<div class="mvt nouveau" title="nouvelle entrée dans le classement">nouveau</div>'
    if m == "retour":
        return '<div class="mvt nouveau" title="revient dans le classement">retour</div>'
    if m > 0:
        return f'<div class="mvt monte" title="{m} place{"s" if m > 1 else ""} gagnée{"s" if m > 1 else ""} depuis hier">▲ {m}</div>'
    if m < 0:
        return f'<div class="mvt descend" title="{-m} place{"s" if m < -1 else ""} perdue{"s" if m < -1 else ""} depuis hier">▼ {-m}</div>'
    return '<div class="mvt egal" title="même place qu\'hier">=</div>'


def signe(n):
    if n is None:
        return "-"
    return ("+" if n >= 0 else "") + court(n)


ENTETE = """<div class="rangee entete">
<div>Place</div><div>Évolution<br>depuis hier</div><div></div><div>Vidéo</div>
<div class="n">Vues au total<br>depuis la mise en ligne</div><div class="n">Vues gagnées<br>en 24 h</div>
<div class="n">Vues gagnées<br>en 7 jours ▼</div><div class="n">Par rapport à<br>la moyenne de la chaîne</div>
</div>"""


FORMATS = ["Vidéo longue", "Short", "Direct"]


# des couleurs douces et chaudes, une par rubrique (accueil et pages pays)
COULEURS_DOUCES = {
    "Humour et divertissement": "#f2a65a", "Jeux vidéo": "#9b8cf0", "Sport": "#5fbf9a", "Auto-moto-mécanique": "#e0795f",
    "Science-technologie-éducation": "#6aa8d8", "Documentaires de créateurs": "#b9946a", "Actualité et société": "#c9789b",
    "Vie pratique": "#d6b25a", "Médias": "#8fa1b8", "Clips et musique": "#ec7fa8", "Lives et streams": "#a07cc5",
    "Podcasts et interviews": "#7fb8a8", "Réactions": "#f08a6c", "Défis et expériences": "#e9a23b", "Cuisine": "#d98c5f",
    "Beauté et mode": "#e8a0b4", "Forme et bien-être": "#8cc084", "Enfants et famille": "#f5c25c", "Animaux": "#c4a07a",
    "Voyages": "#5fb3c4", "À classer": "#b0aab8", "Bande-annonce (exclue)": "#9a9aa5",
}


def couleur_douce(r):
    return COULEURS_DOUCES.get(r, "#b0aab8")


def couleur_rubrique(r):
    return f"var(--s{COULEURS_RUBRIQUES[r]})" if r in COULEURS_RUBRIQUES else "var(--s-autres)"


def texte_fois(l):
    m = l["mult"]
    if not m:
        return '<div class="r-fois"></div>'
    info = f'{m:.1f}'.replace(".", ",")
    if m >= SEUIL_ACCELERATION:
        return f'<div class="r-fois fort" title="{info} fois la moyenne de vues de sa chaîne">×{m:.0f}</div>'
    return f'<div class="r-fois" title="{info} fois la moyenne de vues de sa chaîne">×{info}</div>'


NOM_COURT_FORMAT = {"Vidéo longue": "Longue", "Short": "Short", "Direct": "Direct"}
def badge_fmt(fmt):
    """L'étiquette de couleur qui dit tout de suite si c'est une vidéo longue, un Short ou un direct."""
    if fmt not in NOM_COURT_FORMAT:
        return ""
    classe = {"Vidéo longue": "long", "Short": "short", "Direct": "direct"}[fmt]
    return f'<span class="etiquette fmt format-{classe}">{NOM_COURT_FORMAT[fmt]}</span>'


def rangee_classement(l, principal, nombre_barre, maxi, detail):
    """Une ligne du classement : place, évolution, vignette, titre, chiffre principal avec sa barre."""
    lien = lien_video(l["id"])
    largeur = max(2, int(100 * max(0, nombre_barre) / maxi)) if nombre_barre is not None else 0
    return f"""<div class="rangee" data-rubrique="{html.escape(l["rubrique"])}" data-format="{html.escape(l["format"])}">
<div class="rang">{l["rang"] or "-"}</div>
{badge_mouvement(l.get("mouvement", ""))}
<a class="vignette" href="{lien}" target="_blank" rel="noopener"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="112" height="63"></a>
<div class="r-texte"><a class="titre" href="{lien}" target="_blank" rel="noopener">{html.escape(l["titre"])}</a>
<div class="meta">{badge_fmt(l["format"])}<span class="point" style="background:{couleur_rubrique(l["rubrique"])}"></span>{html.escape(l["rubrique"])} · {html.escape(l["chaine"])}</div></div>
<div class="r-mesure"><b>{principal}</b><span class="r-barre"><span style="width:{largeur}%"></span></span><small>{detail}</small></div>
{texte_fois(l)}
</div>"""


FORMATS = ["Vidéo longue", "Short", "Direct"]
NOMS_FORMATS = {"Vidéo longue": "Vidéos longues", "Short": "Shorts", "Direct": "Directs"}
RUBRIQUES_VISIBLES = 8      # au-delà, les rubriques sont rangées derrière un bouton "+ N rubriques"


def liste(lignes, filtrable=False, visibles=None, mode="semaine"):
    """Le classement. mode = "semaine" (pages pays), "periode" (semaine/mois figés) ou "sortie" (meilleures sorties)."""
    def chiffre(l):
        if mode == "semaine":
            return l["gain_semaine"]
        if mode == "periode":
            return l["gain_periode"]
        return l["j7"][0] if l["j7"] else None

    def principal(l):
        if mode == "semaine":
            g = l["gain_semaine"]
            return ("≈" if l["semaine_estime"] else "") + signe(g) if g is not None else court(l["vues"])
        if mode == "periode":
            g = l["gain_periode"]
            return ("≈" if l["periode_estime"] else "") + signe(g) if g is not None else court(l["vues"])
        vues, age, definitif = l["j7"]
        return court(vues) + ("" if definitif else f' <span class="provisoire">à J+{age}</span>')

    def detail(l):
        if mode == "semaine":
            if l["gain_semaine"] is None:
                return "au total · pas encore de chiffre sur 7 jours"
            jour = (("≈" if l["jour_estime"] else "") + signe(l["gain_jour"]) + " en 24 h · ") if l["gain_jour"] is not None else ""
            return f'{jour}{court(l["vues"])} au total'
        if mode == "periode":
            if l["gain_periode"] is None:
                return "au total · pas de chiffre sur la période"
            j7 = f'{court(l["j7"][0])} à J+7 · ' if l["j7"] and l["j7"][2] else ""
            return f'{j7}{court(l["vues"])} au total'
        return f'sortie le {date_fr(l["publiee"])} · {court(l["vues"])} au total'

    titre_mesure = {"semaine": "Vues gagnées en 7 jours", "periode": "Vues gagnées sur la période",
                    "sortie": "Vues 7 jours après la sortie"}[mode]
    maxi = max((chiffre(l) or 0 for l in lignes), default=0) or 1
    entete = (f'<div class="rangee entete"><div>Place</div><div>{"Depuis hier" if mode == "semaine" else ""}</div><div></div><div>Vidéo</div>'
              f'<div class="r-mesure">{titre_mesure} ▼</div><div class="r-fois" title="vues de la vidéo comparées à la moyenne des vidéos de sa chaîne">vs chaîne</div></div>')
    attributs = f' data-filtrable="1" data-visibles="{visibles or 0}"' if filtrable else ""
    contenu = ('<div class="liste"' + attributs + ">" + entete
               + "".join(rangee_classement(l, principal(l), chiffre(l), maxi, detail(l)) for l in lignes) + "</div>")
    if not filtrable:
        return contenu
    compte = {}
    for l in lignes:
        compte[l["rubrique"]] = compte.get(l["rubrique"], 0) + 1
    ordre = sorted(compte, key=lambda r: (-compte[r], r))
    puces = [f'<button type="button" class="puce actif" data-filtre="">Toutes <span class="compte">{len(lignes)}</span></button>']
    for n, r in enumerate(ordre):
        extra = " puce-extra" if n >= RUBRIQUES_VISIBLES else ""
        puces.append(f'<button type="button" class="puce{extra}" data-filtre="{html.escape(r)}"{" hidden" if extra else ""}>'
                     f'<span class="point" style="background:{couleur_rubrique(r)}"></span>{html.escape(r)} <span class="compte">{compte[r]}</span></button>')
    if len(ordre) > RUBRIQUES_VISIBLES:
        puces.append(f'<button type="button" class="puce plus-rubriques">+ {len(ordre) - RUBRIQUES_VISIBLES} rubriques</button>')
    zone = '<div class="filtres-zone"><div class="puces filtres" data-type="rubrique"><span class="libelle-filtre">Rubrique</span>' + "".join(puces) + "</div>"
    compte_f = {f: sum(1 for l in lignes if l["format"] == f) for f in FORMATS}
    zone += ('<div class="puces filtres segment" data-type="format"><span class="libelle-filtre">Format</span><button type="button" class="puce actif" data-filtre="">Tous</button>'
             + "".join(f'<button type="button" class="puce" data-filtre="{html.escape(f)}">{NOMS_FORMATS[f]} <span class="compte">{compte_f[f]}</span></button>'
                       for f in FORMATS if compte_f[f]) + "</div></div>")
    contenu += '<p class="vide-bloc rien" hidden>Aucune vidéo avec ces filtres.</p>'
    plus = f'<p class="suite-liste"><button type="button" class="puce plus">Afficher les {len(lignes)} vidéos</button></p>' if visibles and len(lignes) > visibles else ""
    return '<div class="bloc">' + zone + contenu + plus + "</div>"


SCRIPT = """<script>
// les classements à onglets (podium + suite) : chaque carte gère ses propres onglets
document.querySelectorAll('[data-classement]').forEach(function (carte) {
  var boutons = carte.querySelectorAll('[data-cl-onglet]');
  boutons.forEach(function (b) {
    b.addEventListener('click', function () {
      boutons.forEach(function (x) { x.classList.toggle('actif', x === b); x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      carte.style.setProperty('--c', b.style.getPropertyValue('--c'));
      if (b.style.getPropertyValue('--e')) carte.style.setProperty('--e', b.style.getPropertyValue('--e'));
      if (carte.dataset.classement === 'formats') document.body.style.setProperty('--theme', b.style.getPropertyValue('--c'));
      carte.querySelectorAll('[data-cl-panneau]').forEach(function (p) { p.hidden = p.dataset.clPanneau !== b.dataset.clOnglet; });
    });
  });
});
function lireAdresse() { return new URLSearchParams(location.hash.slice(1)); }
// les onglets par pays : un clic montre le bon panneau ; l'adresse peut en choisir un (#pays=US)
document.querySelectorAll('[data-onglets]').forEach(function (zone) {
  var boutons = zone.querySelectorAll('[data-onglet]');
  function ouvrir(code) {
    var b = zone.querySelector('[data-onglet="' + code + '"]');
    if (!b) return;
    boutons.forEach(function (x) { x.classList.toggle('actif', x === b); });
    document.querySelectorAll('[data-panneau]').forEach(function (p) { p.hidden = p.dataset.panneau !== code; });
  }
  boutons.forEach(function (b) { b.addEventListener('click', function () { ouvrir(b.dataset.onglet); }); });
  function depuisAdresse() { var code = lireAdresse().get('pays'); if (code) ouvrir(code); }
  depuisAdresse();
  window.addEventListener('hashchange', depuisAdresse);
});
// les classements filtrables
var blocs = [];
document.querySelectorAll('.liste[data-filtrable]').forEach(function (liste) {
  var bloc = liste.closest('.bloc'), choix = {rubrique: '', format: ''}, tout = false;
  var max = parseInt(liste.dataset.visibles || '0', 10);
  var plus = bloc.querySelector('.plus'), plusRub = bloc.querySelector('.plus-rubriques');
  function maj() {
    var n = 0;
    liste.querySelectorAll('.rangee:not(.entete)').forEach(function (r) {
      var garde = (!choix.rubrique || r.dataset.rubrique === choix.rubrique) && (!choix.format || r.dataset.format === choix.format);
      if (garde) n++;
      r.hidden = !garde || (max && !tout && n > max);
      if (garde) r.querySelector('.rang').textContent = n;
    });
    if (plus) plus.hidden = tout || !max || n <= max;
    var rien = bloc.querySelector('.rien');
    if (rien) rien.hidden = n > 0;
  }
  function montrerRubriques() {
    bloc.querySelectorAll('.puce-extra').forEach(function (p) { p.hidden = false; });
    if (plusRub) plusRub.hidden = true;
  }
  function choisir(type, valeur) {
    var groupe = bloc.querySelector('.filtres[data-type="' + type + '"]');
    if (!groupe) return false;
    var cible = null;
    groupe.querySelectorAll('.puce[data-filtre]').forEach(function (p) { if (p.dataset.filtre === valeur) cible = p; });
    if (!cible) return false;
    groupe.querySelectorAll('.puce[data-filtre]').forEach(function (q) { q.classList.toggle('actif', q === cible); });
    if (cible.hidden) montrerRubriques();
    choix[type] = valeur;
    return true;
  }
  bloc.querySelectorAll('.filtres').forEach(function (groupe) {
    groupe.querySelectorAll('.puce[data-filtre]').forEach(function (p) {
      p.addEventListener('click', function () { choisir(groupe.dataset.type, p.dataset.filtre); maj(); });
    });
  });
  if (plus) plus.addEventListener('click', function () { tout = true; maj(); });
  if (plusRub) plusRub.addEventListener('click', montrerRubriques);
  function depuisAdresse() {
    var demande = lireAdresse(), change = false;
    if (!demande.has('rubrique') && !demande.has('format')) { maj(); return false; }
    // le filtre que l'adresse ne précise pas revient à "Toutes" / "Tous"
    ['rubrique', 'format'].forEach(function (type) {
      if (choisir(type, demande.has(type) ? demande.get(type) : '')) change = true;
    });
    maj();
    return change;
  }
  blocs.push({bloc: bloc, depuisAdresse: depuisAdresse});
});
// filtre demandé dans l'adresse (par exemple pays/FR.html#rubrique=Sport) : on filtre et on descend jusqu'au classement
function appliquerAdresse() {
  var premier = null;
  blocs.forEach(function (b) {
    if (b.depuisAdresse() && !premier && !b.bloc.closest('[hidden]')) premier = b.bloc;
  });
  if (premier) {
    var carte = premier.closest('.rapport-carte') || premier;
    setTimeout(function () { carte.scrollIntoView({behavior: 'smooth', block: 'start'}); }, 50);
  }
}
appliquerAdresse();
window.addEventListener('hashchange', appliquerAdresse);
// un lien de filtre recliqué alors que l'adresse n'a pas changé : on refiltre quand même
document.addEventListener('click', function (e) {
  var a = e.target.closest('a[href^="#"]');
  if (a && a.getAttribute('href').indexOf('=') > 0 && a.getAttribute('href') === location.hash) { e.preventDefault(); appliquerAdresse(); }
});
</script>"""


def rangee(l):
    lien = lien_video(l["id"])
    titre = html.escape(l["titre"])
    mult = f'<span class="fois">×{l["mult"]:.0f}</span>' if l["mult"] and l["mult"] >= SEUIL_ACCELERATION else (
        f'×{l["mult"]:.1f}'.replace(".", ",") if l["mult"] else "-")
    jour = ("≈" if l["jour_estime"] and l["gain_jour"] is not None else "") + signe(l["gain_jour"])
    semaine = ("≈" if l["semaine_estime"] and l["gain_semaine"] is not None else "") + signe(l["gain_semaine"])
    badge_format = f'<span class="etiquette format-{"short" if l["format"] == "Short" else "direct" if l["format"] == "Direct" else "long"}">{html.escape(l["format"])}</span>' if l["format"] in ("Short", "Direct") else ""
    return f"""<div class="rangee" data-rubrique="{html.escape(l["rubrique"])}" data-format="{html.escape(l["format"])}">
<div class="rang">{l["rang"] or "-"}</div>
{badge_mouvement(l["mouvement"])}
<a class="vignette" href="{lien}" target="_blank" rel="noopener"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="128" height="72"></a>
<div><a class="titre" href="{lien}" target="_blank" rel="noopener">{titre}</a>
<div class="meta">{html.escape(l["chaine"])} · mise en ligne le {date_fr(l["publiee"])}</div>
<div class="meta"><span class="etiquette">{html.escape(l["rubrique"])}</span>{badge_format}</div></div>
<div class="n"><b>{court(l["vues"])}</b><span class="lib"> au total</span></div>
<div class="n">{jour}<span class="lib"> en 24 h</span></div>
<div class="n"><b>{semaine}</b><span class="lib"> en 7 jours</span>{'<br><span class="petit">classée au total</span>' if l["gain_semaine"] is None else ""}</div>
<div class="n">{mult}<span class="lib"> sa moyenne</span></div>
</div>"""


EXPLICATION = """<details class="aide"><summary>Comment lire ce classement ?</summary>
<p><b>Notre classement n'est pas celui de YouTube.</b> On se sert de la liste "populaires" de YouTube seulement pour
<b>repérer</b> les vidéos. Chaque vidéo repérée est ensuite suivie pendant 30 jours, même si YouTube ne la montre plus,
et on classe tout par <b>vues gagnées sur les 7 derniers jours</b> : c'est la dynamique, pas le total.</p>
<p><b>Vues au total</b> : toutes les vues depuis la mise en ligne, dans le monde entier.<br>
<b>Vues gagnées en 24 h / en 7 jours</b> : la différence entre deux relevés. Le signe ≈ veut dire "estimé" : quand on n'a
pas encore de relevé assez ancien, on compte les jours disponibles, ou toutes les vues si la vidéo est sortie pendant la période.<br>
<b>Par rapport à la moyenne de la chaîne</b> : ×10 veut dire 10 fois plus de vues que la moyenne des vidéos de la chaîne
(estimation).<br>
<b>Vidéos sans chiffre de la semaine</b> : quand on ne connaît pas encore les vues gagnées d'une vidéo (vidéo sortie
il y a plus de 7 jours et repérée il y a moins d'une semaine), elle est placée après les autres, classée par vues au total.<br>
<b>Formats</b> : chaque vidéo porte une étiquette de couleur. <b>Longue</b> = vidéo de plus de 3 minutes ;
<b>Short</b> = vidéo de 3 minutes ou moins (estimation : YouTube ne dit pas officiellement si une vidéo est un Short) ;
<b>Direct</b> = vidéo diffusée en live (un stream), qui reste ensuite en rediffusion. Le bouton "Format" au-dessus du tableau garde un seul format.<br>
<b>Évolution depuis hier</b> : ▲ places gagnées, ▼ places perdues, NOUVEAU pour une vidéo qui entre dans notre classement.<br>
<b>Rubriques</b> : les boutons au-dessus du tableau gardent une seule famille (jeux vidéo, sport, clips...). La place affichée
devient alors la place dans cette famille. Le chiffre sur chaque bouton donne le nombre de vidéos. "Documentaires de créateurs"
reste vide pour l'instant : YouTube n'a pas de catégorie pour ça.</p>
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


DRAPEAUX = {"FR": "🇫🇷", "US": "🇺🇸", "GB": "🇬🇧", "BR": "🇧🇷", "IN": "🇮🇳"}


def puces_pays(racine, actif, prefixe="pays/", suffixe=""):
    return '<div class="puces">' + "".join(
        f'<a class="puce{" actif" if c == actif else ""}" href="{racine}{prefixe}{c}.html{suffixe}">{DRAPEAUX[c]} {html.escape(n)}</a>'
        for c, _, n in PAYS) + "</div>"


def onglets_pays(classe=""):
    """Des onglets (un par pays) qui affichent le bon panneau sans changer de page."""
    return f'<div class="puces {classe}" data-onglets>' + "".join(
        f'<button type="button" class="puce{" actif" if n == 0 else ""}" data-onglet="{c}">{DRAPEAUX[c]} {html.escape(nom)}</button>'
        for n, (c, _, nom) in enumerate(PAYS)) + "</div>"


def bandeau(surtitre, titre, texte, droite="", bas=""):
    """Le bandeau sombre en haut des pages, dans l'esprit de la page d'accueil."""
    return f"""<section class="page-hero">
<div class="ph-texte"><p class="surtitre">{surtitre}</p><h1>{titre}</h1><p class="hero-promesse">{texte}</p>{bas}</div>
{f'<div class="ph-droite">{droite}</div>' if droite else ""}
</section>"""


def chiffre_bandeau(valeur, libelle, detail=""):
    return f'<div class="ph-chiffre">{valeur}</div><div class="ph-libelle">{libelle}</div>{f"<div class=ph-detail>{detail}</div>" if detail else ""}'


SEUIL_FLOP = 0.2     # un flop fait au moins 5 fois moins de vues que la moyenne habituelle de sa chaîne
AGE_MIN_FLOP = 3     # jours en ligne avant de juger qu'une vidéo est un flop


def moyenne_chaine(dn, chaine_id):
    """La moyenne habituelle d'une chaîne : ses vues totales divisées par son nombre de vidéos."""
    ch = dn.chaines.get(chaine_id, {})
    try:
        return int(ch["vues_totales"]) / int(ch["nb_videos"])
    except (KeyError, ValueError, ZeroDivisionError):
        return None


NB_MIN_COMPARAISON = 5   # il faut au moins 5 vidéos du même format sur la chaîne pour comparer
_FORMATS_CHAINES = None


def formats_chaines():
    """La moyenne de chaque chaîne format par format (fichier rempli par moyennes_formats.py)."""
    global _FORMATS_CHAINES
    if _FORMATS_CHAINES is None:
        _FORMATS_CHAINES = {r["chaine_id"]: r for r in lire_csv(os.path.join(DOSSIER, "data", "chaines_formats.csv"))}
    return _FORMATS_CHAINES


def moyenne_meme_format(l):
    """La moyenne de vues des vidéos du même format sur la même chaîne : (moyenne, nombre de vidéos, mot)."""
    r = formats_chaines().get(l["chaine_id"])
    if not r:
        return None, 0, ""
    cle, nb, mot = ("moy_shorts", "nb_shorts", "Shorts") if l["format"] == "Short" else ("moy_longues", "nb_longues", "vidéos longues")
    try:
        return int(r[cle]), int(r[nb]), mot
    except (KeyError, ValueError):
        return None, 0, mot


def flops(dn, d, code, limite=None):
    """Les vidéos du pays qui font au moins 5 fois moins de vues que les vidéos DU MÊME FORMAT de leur chaîne
    (un Short comparé aux Shorts, une vidéo longue aux vidéos longues), en ligne depuis au moins 3 jours.
    Une seule vidéo par chaîne (la pire), de la plus forte déception à la moins forte."""
    borne = (date.fromisoformat(d) - timedelta(days=AGE_MIN_FLOP)).isoformat()
    candidats = []
    for l in dn.lignes(d, code):
        if l["rubrique"] == "Bande-annonce (exclue)" or l["format"] not in ("Short", "Vidéo longue"):
            continue
        if not l["publiee"][:10] or l["publiee"][:10] > borne or not l["vues"]:
            continue
        moy, nb, mot = moyenne_meme_format(l)
        if not moy or nb < NB_MIN_COMPARAISON:
            continue
        rapport = l["vues"] / moy
        if rapport <= SEUIL_FLOP:
            candidats.append(dict(l, rapport_format=rapport, moy_format=moy, nb_format=nb, mot_format=mot))
    candidats.sort(key=lambda l: l["rapport_format"])
    res, chaines = [], set()
    for l in candidats:
        if l["chaine_id"] in chaines:
            continue
        chaines.add(l["chaine_id"])
        res.append(l)
    return res[:limite] if limite else res


def bloc_flops(dn, items, vide="Aucun flop repéré aujourd'hui."):
    """Chaque flop : la vidéo, ses vues et la moyenne habituelle de son youtubeur, avec deux barres pour comparer."""
    if not items:
        return f'<p class="vide-bloc">{html.escape(vide)}</p>'
    lignes = []
    for l in items:
        moy = l["moy_format"]
        fois = (1 / l["rapport_format"]) if l["rapport_format"] else 0
        part = max(1, int(100 * l["vues"] / moy)) if moy else 1
        fois_txt = f"{fois:.0f} fois moins" if fois < 1000 else "plus de 1 000 fois moins"
        lignes.append(f"""<a class="flop" href="{lien_video(l["id"])}" target="_blank" rel="noopener">
<img src="{miniature(l["id"])}" alt="" loading="lazy" width="128" height="72">
<span class="flop-texte"><span class="flop-fois">{fois_txt}</span><span class="flop-titre">{html.escape(l["titre"])}</span>
<span class="flop-meta">{html.escape(l["chaine"])} · {html.escape(l["format"])} · en ligne depuis le {date_fr(l["publiee"])}</span>
<span class="flop-meta">comparée à la médiane de ses {l["nb_format"]} derniers {l["mot_format"]}</span>
<span class="flop-barres"><span class="flop-ligne"><span class="flop-nom">cette vidéo</span><span class="flop-piste"><span class="flop-barre video" style="width:{min(100, part)}%"></span></span><b>{court(l["vues"])}</b></span>
<span class="flop-ligne"><span class="flop-nom">ses {html.escape(l["mot_format"].split()[0].lower())}</span><span class="flop-piste"><span class="flop-barre habitude" style="width:100%"></span></span><b>{court(int(moy))}</b></span></span></span></a>""")
    return '<div class="flops">' + "".join(lignes) + "</div>"


def flops_cartes(items, vide="Aucun flop repéré aujourd'hui."):
    """Les flops en cartes : la miniature, le nombre de fois en moins en gros, et deux barres faciles à comparer."""
    if not items:
        return f'<p class="vide-bloc">{html.escape(vide)}</p>'
    cartes = []
    for l in items:
        moy = l["moy_format"]
        fois = (1 / l["rapport_format"]) if l["rapport_format"] else 0
        fois_txt = f"÷{fois:.0f}" if fois < 1000 else "÷1000+"
        part = max(2, min(100, int(100 * l["vues"] / moy))) if moy else 2
        mot = html.escape(l["mot_format"].split()[0].lower())
        cartes.append(f"""<a class="flc" href="{lien_video(l["id"])}" target="_blank" rel="noopener" title="Comparée à la médiane de ses {l["nb_format"]} derniers {html.escape(l["mot_format"])}">
<span class="flc-img"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="320" height="180"><span class="flc-fois">{fois_txt}</span></span>
<span class="flc-titre">{html.escape(l["titre"])}</span>
<span class="flc-meta">{badge_fmt(l["format"])}{html.escape(l["chaine"])}</span>
<span class="flc-barres">
<span class="flc-ligne"><span>Cette vidéo</span><b>{court(l["vues"])}</b></span><span class="flc-piste"><span class="flc-barre video" style="width:{part}%"></span></span>
<span class="flc-ligne"><span>Ses {mot} d'habitude</span><b>{court(int(moy))}</b></span><span class="flc-piste"><span class="flc-barre habitude" style="width:100%"></span></span>
</span></a>""")
    return '<div class="flcs">' + "".join(cartes) + "</div>"


def numeros_un(dn, d, racine, archive):
    """Le N°1 de la semaine dans chaque pays, en cartes côte à côte, du plus gros score au plus petit."""
    drapeaux = {"FR": "🇫🇷", "US": "🇺🇸", "GB": "🇬🇧", "BR": "🇧🇷", "IN": "🇮🇳"}
    n1 = []
    for code, nom_long, nom in PAYS:
        cl = [l for l in dn.lignes(d, code) if l["rubrique"] != "Bande-annonce (exclue)" and l["gain_semaine"] is not None]
        if cl:
            n1.append((code, nom, cl[0]))
    n1.sort(key=lambda x: -x[2]["gain_semaine"])
    maxi = max((l["gain_semaine"] for _, _, l in n1), default=0) or 1
    cartes = "".join(f"""<div class="n1">
<a class="n1-pays" href="{f"{code}.html" if archive else f"{racine}pays/{code}.html"}"><span class="n1-drapeau">{drapeaux[code]}</span>{html.escape(nom)}<span class="n1-fleche">→</span></a>
<a class="n1-video" href="{lien_video(l["id"])}" target="_blank" rel="noopener"><span class="n1-img"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="320" height="180"></span>
<span class="n1-gain">{("≈" if l["semaine_estime"] else "") + signe(l["gain_semaine"])}<small>vues en 7 j</small></span>
<span class="n1-piste"><span style="width:{max(3, int(100 * l["gain_semaine"] / maxi))}%"></span></span>
<span class="n1-titre">{html.escape(l["titre"])}</span><span class="n1-chaine">{badge_fmt(l["format"])}{html.escape(l["chaine"])}</span></a></div>""" for code, nom, l in n1)
    return f'<div class="n1s">{cartes}</div>'


def page_flops(dn, d):
    panneaux = []
    total = 0
    for numero, (code, nom_long, nom) in enumerate(PAYS):
        tous = flops(dn, d, code)
        total += len(tous)
        items = tous[:20]
        moitie = (len(items) + 1) // 2
        contenu = (f'<div class="duo"><div class="rapport-carte">{bloc_flops(dn, items[:moitie])}</div><div class="rapport-carte">{bloc_flops(dn, items[moitie:])}</div></div>'
                   if len(items) > 1 else f'<div class="rapport-carte">{bloc_flops(dn, items)}</div>')
        panneaux.append(f"""<section data-panneau="{code}"{"" if numero == 0 else " hidden"}>
<section class="bloc-titre"><h2>{DRAPEAUX[code]} {html.escape(nom)}</h2><p>{len(tous)} vidéo{"s" if len(tous) > 1 else ""} très en dessous des vidéos du même format de leur youtubeur, de la plus forte déception à la moins forte (une par chaîne)</p></section>
{contenu}
</section>""")
    corps = bandeau(f"Flops · {date_fr(d)}", "Les vidéos qui déçoivent",
                    f"Des vidéos qui font au moins {round(1 / SEUIL_FLOP)} fois moins de vues que les vidéos du même format de leur youtubeur (un Short comparé à ses Shorts, une vidéo longue à ses vidéos longues), "
                    f"alors qu'elles sont en ligne depuis au moins {AGE_MIN_FLOP} jours. Le miroir des pépites : comprendre ce qui ne prend pas.",
                    chiffre_bandeau(str(total), "flops repérés", "dans les 5 pays"))
    corps += f"""
{onglets_pays("onglets-page")}
{"".join(panneaux)}
<p class="doux petit">La comparaison se fait avec la médiane des 50 dernières vidéos de la chaîne, format par format, sans celles de moins de 7 jours ni les directs.
La médiane, c'est la vidéo du milieu quand on les range de la moins vue à la plus vue : un seul énorme succès ne fausse pas le niveau habituel.
Une chaîne qui a moins de {NB_MIN_COMPARAISON} vidéos du même format n'est pas jugée. Les analyses détaillées de certains flops sont sur la page <a href="analyses.html"><b>Analyses</b></a>.</p>"""
    ecrire("flops.html", gabarit("VyouPulse - Flops", corps, "", "flops", d))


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

def meteo(r, rang, total):
    """Petit pictogramme météo : d'après l'évolution si on la connaît, sinon d'après la place."""
    if r.get("evolution") is not None:
        e = r["evolution"]
        return ("☀️", "en hausse") if e > 0.10 else ("🌧️", "en baisse") if e < -0.10 else ("⛅", "stable")
    if r.get("moyenne") is None:
        return ("·", "pas de chiffre")
    tiers = max(1, total // 3)
    return ("☀️", "parmi les meilleures") if rang < tiers else ("⛅", "dans la moyenne") if rang < 2 * tiers else ("🌧️", "parmi les plus faibles")


def tableau_rubriques(stats, lien=None):
    """La météo des rubriques. Avec un lien, chaque ligne ouvre le classement filtré sur la rubrique."""
    lignes = sorted(stats.items(), key=lambda kv: (kv[1]["moyenne"] is not None, kv[1]["moyenne"] or 0), reverse=True)
    maxi = max((r["moyenne"] or 0 for _, r in lignes), default=0) or 1
    avec = [nom for nom, r in lignes if r["moyenne"] is not None]
    rangees = []
    for nom, r in lignes:
        icone, sens = meteo(r, avec.index(nom) if nom in avec else 0, len(avec))
        largeur = max(0, int(120 * (r["moyenne"] or 0) / maxi))
        evol = "-" if r["evolution"] is None else f'{"+" if r["evolution"] >= 0 else ""}{r["evolution"] * 100:.0f} %'
        if lien is not None:
            nom_html = f'<a class="lien-ligne" href="{lien}#rubrique={urllib.parse.quote(nom)}" title="Voir les vidéos {html.escape(nom)}">{html.escape(nom)}</a>'
            fleche = '<td class="fleche-ligne">→</td>'
        else:
            nom_html, fleche = html.escape(nom), ""
        rangees.append(f'<tr{" class=ligne-cliquable" if lien is not None else ""}><td title="{sens}">{icone}</td><td>{nom_html}</td><td class="n">{r["nb"]}</td>'
                       f'<td class="n"><span class="barre" style="width:{largeur}px" title="{nombre(int(r["moyenne"] or 0))} vues gagnées en moyenne"></span>{court(int(r["moyenne"])) if r["moyenne"] is not None else "-"}</td>'
                       f'<td class="n">{court(r["total"])}</td><td class="n">{evol}</td>{fleche}</tr>')
    return ('<div class="tableau-defile"><table class="stat-table meteo-table"><thead><tr><th>Météo</th><th>Rubrique</th><th class="n">Vidéos</th>'
            '<th class="n">Vues gagnées en 7 jours<br>en moyenne par vidéo ▼</th><th class="n">Vues gagnées<br>au total</th><th class="n">Évolution<br>sur 7 jours</th>'
            + ("<th></th>" if lien is not None else "") + "</tr></thead><tbody>"
            + "".join(rangees) + "</tbody></table></div>"
            '<p class="doux petit">La moyenne par vidéo est le vrai indicateur du meilleur retour : une rubrique avec beaucoup de vidéos gagne forcément plus au total. '
            + ("Clique sur une rubrique pour voir ses vidéos. " if lien is not None else "")
            + "L'évolution apparaîtra quand on aura 7 jours de relevés.</p>")


def indice_du_jour(dn, d):
    """L'aiguille du baromètre : les vues gagnées en 24 h aujourd'hui par les vidéos françaises suivies,
    comparées à la moyenne des jours précédents. Renvoie (rapport, total du jour, nombre de jours de comparaison)."""
    def total(jour):
        return sum(l["gain_jour"] for l in dn.lignes(jour, "FR") if l["gain_jour"] is not None and not l["jour_estime"])
    jours = [j for j in dn.dates if j <= d][-8:]
    if len(jours) < 2:
        return None, None, 0
    aujourdhui = total(d)
    avant = [total(j) for j in jours[1:-1]]
    avant = [t for t in avant if t > 0]
    if len(avant) < 2:
        return None, aujourdhui, len(avant)
    moyenne = sum(avant) / len(avant)
    return (aujourdhui / moyenne if moyenne else None), aujourdhui, len(avant)


def jauge(rapport):
    """Une jauge en demi-cercle : à gauche calme, au centre normal, à droite tempête."""
    import math
    if rapport is None:
        angle = 90
        etat, phrase = "En calibrage", "il faut encore quelques jours de relevés pour comparer"
    else:
        # 0,5 fois la normale = tout à gauche, 1 = au centre, 1,5 et plus = tout à droite
        position = max(0.0, min(1.0, (rapport - 0.5) / 1.0))
        angle = 180 - position * 180
        if rapport < 0.85:
            etat, phrase = "Temps calme", f"{rapport * 100:.0f} % de l'activité habituelle"
        elif rapport <= 1.15:
            etat, phrase = "Temps normal", f"{rapport * 100:.0f} % de l'activité habituelle"
        else:
            etat, phrase = "Tempête de vues", f"{rapport * 100:.0f} % de l'activité habituelle"
    rad = math.radians(angle)
    x, y = 120 + 88 * math.cos(rad), 120 - 88 * math.sin(rad)
    graduations = "".join(
        f'<line x1="{120 + 100 * math.cos(math.radians(a)):.1f}" y1="{120 - 100 * math.sin(math.radians(a)):.1f}" '
        f'x2="{120 + 110 * math.cos(math.radians(a)):.1f}" y2="{120 - 110 * math.sin(math.radians(a)):.1f}" stroke="currentColor" stroke-opacity=".35" stroke-width="2"/>'
        for a in range(0, 181, 15))
    svg = f"""<svg class="jauge" viewBox="0 0 240 140" role="img" aria-label="Baromètre du jour : {etat}">
<defs><linearGradient id="arc" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#60a5fa"/><stop offset=".5" stop-color="#ffb020"/><stop offset="1" stop-color="#ff4f4f"/></linearGradient></defs>
<path d="M20 120 A100 100 0 0 1 220 120" fill="none" stroke="url(#arc)" stroke-width="14" stroke-linecap="round"/>
{graduations}
<line x1="120" y1="120" x2="{x:.1f}" y2="{y:.1f}" stroke="currentColor" stroke-width="4" stroke-linecap="round"/>
<circle cx="120" cy="120" r="9" fill="currentColor"/>
<text x="18" y="138" font-size="11" fill="currentColor" fill-opacity=".6">calme</text>
<text x="222" y="138" font-size="11" fill="currentColor" fill-opacity=".6" text-anchor="end">tempête</text>
</svg>"""
    return svg, etat, phrase


def meilleure_sortie(dn, d):
    """La meilleure sortie de la semaine en cours en France, jugée à 7 jours (ou provisoirement)."""
    sem = semaines(dn)[-1]
    meilleure = None
    for v in dn.candidats_periode("FR", sem["debut"], sem["fin"]):
        info = dn.suivi.get(v, {})
        if not (sem["debut"] <= info.get("publiee_le", "")[:10] <= sem["fin"]):
            continue
        l = dn.ligne_periode(v, sem["debut"], sem["fin"])
        if l["format"] == "Short" or l["rubrique"] == "Bande-annonce (exclue)" or not l["j7"]:
            continue
        if meilleure is None or l["j7"][0] > meilleure["j7"][0]:
            meilleure = l
    return meilleure


COULEURS_RUBRIQUES = {
    "Humour et divertissement": 1, "Jeux vidéo": 2, "Sport": 3, "Clips et musique": 4,
    "Médias": 5, "Science-technologie-éducation": 6, "Actualité et société": 7,
}


def graphique_anneau(rub, total, lien_classement=""):
    """Le graphique en anneau des rubriques : 7 rubriques avec une couleur fixe, le reste en "Autres".
    Chaque part et chaque ligne de légende ouvre le classement filtré sur la rubrique."""
    if not total:
        return '<p class="vide-bloc">Pas encore de chiffres.</p>'
    parts = [(n, r) for n, r in rub if n in COULEURS_RUBRIQUES]
    autres_t = sum(r["total"] for n, r in rub if n not in COULEURS_RUBRIQUES)
    autres_nb = sum(r["nb"] for n, r in rub if n not in COULEURS_RUBRIQUES)
    tranches = [(n, r["total"], r["nb"], f"var(--s{COULEURS_RUBRIQUES[n]})") for n, r in parts]
    if autres_t:
        tranches.append(("Autres rubriques", autres_t, autres_nb, "var(--s-autres)"))
    import math
    rayon = 70
    tour = 2 * math.pi * rayon
    debut = 0.0
    arcs, legende = [], []
    for nom, valeur, nb, couleur in tranches:
        longueur = tour * valeur / total
        trait = max(0.0, longueur - 2)
        part = valeur / total * 100
        cible = lien_classement + "#rubrique=" + ("" if nom == "Autres rubriques" else urllib.parse.quote(nom))
        arcs.append(f'<a href="{cible}"><circle class="arc" r="{rayon}" cx="90" cy="90" fill="none" stroke="{couleur}" stroke-width="28" '
                    f'stroke-dasharray="{trait:.2f} {tour - trait:.2f}" stroke-dashoffset="{-debut:.2f}" transform="rotate(-90 90 90)">'
                    f'<title>{html.escape(nom)} : {part:.0f} % des vues gagnées ({nombre(valeur)} vues, {nb} vidéos). Cliquer pour voir le classement</title></circle></a>')
        debut += longueur
        moyenne = court(int(valeur / nb)) if nb else "-"
        legende.append(f'<li><a class="leg-lien" href="{cible}" title="Voir le classement {html.escape(nom)}"><span class="pastille-r" style="background:{couleur}"></span><span class="leg-nom">{html.escape(nom)}</span>'
                       f'<span class="leg-part">{part:.0f} %</span><span class="leg-moy">{moyenne} / vidéo</span><span class="leg-nb">{nb} vidéos</span><span class="leg-fleche">→</span></a></li>')
    return f"""<div class="anneau-zone">
<svg class="anneau" viewBox="0 0 180 180" role="img" aria-label="Répartition des vues gagnées par rubrique">{"".join(arcs)}
<text x="90" y="86" text-anchor="middle" class="anneau-valeur">{court(total)}</text>
<text x="90" y="104" text-anchor="middle" class="anneau-libelle">vues gagnées</text></svg>
<ul class="legende-anneau">{"".join(legende)}</ul></div>"""


def bloc_podium(top3, cle="gain_semaine", cle_estime="semaine_estime", suffixe="vues en 7 jours"):
    if not top3:
        return '<p class="vide-bloc">Pas encore de classement.</p>'
    ordre = [1, 0, 2] if len(top3) >= 3 else list(range(len(top3)))
    maxi = max((l[cle] or 0 for l in top3), default=0) or 1
    marches = []
    for i in ordre:
        if i >= len(top3):
            continue
        l = top3[i]
        g = l[cle]
        valeur = ("≈" if l[cle_estime] and g is not None else "") + (signe(g) if g is not None else court(l["vues"]))
        marches.append(f"""<a class="marche marche-{i + 1}" href="{lien_video(l["id"])}" target="_blank" rel="noopener">
<span class="marche-image"><img src="https://i.ytimg.com/vi/{html.escape(l["id"])}/hqdefault.jpg" alt="" loading="lazy"><span class="medaille">{i + 1}</span></span>
<span class="marche-titre">{html.escape(l["titre"])}</span>
<span class="marche-meta">{badge_fmt(l["format"])}{html.escape(l["chaine"])} · {html.escape(l["rubrique"])}</span>
<span class="marche-valeur">{valeur}<small> {suffixe}</small></span>
<span class="marche-socle" style="height:{40 + int(60 * max(0, g or 0) / maxi)}px"><span>{i + 1}</span></span></a>""")
    return f'<div class="podium">{"".join(marches)}</div>'


def barres_classement(items, valeur, format_valeur):
    maxi = max((valeur(l) for l in items), default=0) or 1
    lignes = []
    for i, l in enumerate(items, start=1):
        v = valeur(l)
        lignes.append(f"""<div class="bc-ligne" title="{html.escape(l["titre"])} : {nombre(v)}">
<span class="bc-rang">{i}</span>
<a class="bc-video" href="{lien_video(l["id"])}" target="_blank" rel="noopener"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="64" height="36">
<span class="bc-texte"><span class="bc-titre">{html.escape(l["titre"])}</span><span class="bc-piste"><span class="bc-barre" style="width:{max(2, int(100 * v / maxi))}%"></span></span></span></a>
<span class="bc-valeur">{format_valeur(v)}</span></div>""")
    return '<div class="barres-classement">' + "".join(lignes) + "</div>"


def bloc_pepites(dn, items, vide="Aucune vidéo française ne dépasse 3 fois la moyenne de sa chaîne aujourd'hui."):
    if not items:
        return f'<p class="vide-bloc">{html.escape(vide)}</p>'
    import math
    cartes = []
    for l in items:
        ch = dn.chaines.get(l["chaine_id"], {})
        try:
            moyenne = int(ch["vues_totales"]) / int(ch["nb_videos"])
        except (KeyError, ValueError, ZeroDivisionError):
            moyenne = 0
        echelle = min(100, int(100 * math.log10(max(l["mult"], 1)) / 3))  # échelle logarithmique jusqu'à ×1000
        cartes.append(f"""<a class="pepite" href="{lien_video(l["id"])}" target="_blank" rel="noopener">
<img src="{miniature(l["id"])}" alt="" loading="lazy" width="128" height="72">
<span class="pepite-texte"><span class="pepite-fois">×{l["mult"]:.0f}</span><span class="pepite-titre">{html.escape(l["titre"])}</span>
<span class="pepite-meta">{html.escape(l["chaine"])} · {court(l["vues"])} vues, pour {court(int(moyenne))} d'habitude</span>
<span class="pepite-piste" title="échelle logarithmique : ×1, ×10, ×100, ×1000"><span style="width:{echelle}%"></span></span></span></a>""")
    return '<div class="pepites">' + "".join(cartes) + "</div>"


def total_24h(dn, jour, code="FR"):
    """Les vraies vues gagnées en 24 h (sans estimation) par les vidéos suivies d'un pays."""
    return sum(l["gain_jour"] for l in dn.lignes(jour, code) if l["gain_jour"] is not None and not l["jour_estime"])


def evolution_txt(actuel, avant):
    if not actuel or not avant:
        return '<span class="kpi-delta neutre">comparaison dès demain</span>'
    e = (actuel - avant) / avant * 100
    classe = "hausse" if e > 0 else "baisse" if e < 0 else "neutre"
    fleche = "▲" if e > 0 else "▼" if e < 0 else "="
    return f'<span class="kpi-delta {classe}">{fleche} {abs(e):.0f} % vs la veille</span>'


def podiums_formats(lignes, cle="gain_semaine", cle_estime="semaine_estime", suffixe="vues en 7 jours"):
    """Un podium pour chaque format (longues, Shorts, directs), pour ne pas comparer un Short de 30 secondes à une vidéo d'une heure."""
    blocs = []
    for f in FORMATS:
        du_format = [l for l in lignes if l["format"] == f]
        if du_format:
            blocs.append(f'<div><h3 class="podium-format">{badge_fmt(f)}Podium des {NOMS_FORMATS[f].lower()}</h3>'
                         + bloc_podium(du_format[:3], cle, cle_estime, suffixe) + "</div>")
    return '<div class="podiums">' + "".join(blocs) + "</div>" if blocs else '<p class="vide-bloc">Pas encore de classement.</p>'


EXPLICATION_DIRECT = """<p class="info-direct"><b>C'est quoi, un direct ?</b> Une vidéo diffusée en live sur YouTube (un stream : partie de jeu,
émission, concert, événement...), qui reste ensuite visible en rediffusion. Elle peut durer plusieurs heures et la plupart de ses vues
arrivent pendant le live ou juste après. C'est pour ça qu'on la classe à part : elle ne se compare ni à un Short, ni à une vidéo montée.</p>"""


def bloc_directs(lignes, lien):
    """L'espace des directs : l'explication et le top des directs (seulement s'il y en a)."""
    directs = [l for l in lignes if l["format"] == "Direct"]
    if not directs:
        return ""
    return (f'<section class="bloc-titre"><h2>Les directs</h2><p>{len(directs)} direct{"s" if len(directs) > 1 else ""} suivi{"s" if len(directs) > 1 else ""} : les lives YouTube, classés à part</p></section>'
            + EXPLICATION_DIRECT + tableau_top(directs, "Top 10 des directs", "Vues gagnées sur 7 jours", lien))


def podiums_rubriques(lignes, lien_classement="#", maxi=9):
    """Un petit podium (top 3) pour chaque rubrique, rangées de celle qui fait le plus de vues à celle qui en fait le moins."""
    par_rub = {}
    for l in lignes:
        if l["rubrique"] != "Bande-annonce (exclue)" and l["gain_semaine"] is not None:
            par_rub.setdefault(l["rubrique"], []).append(l)
    ordre = sorted((r for r in par_rub if len(par_rub[r]) >= 3), key=lambda r: -sum(max(0, x["gain_semaine"]) for x in par_rub[r]))[:maxi]
    cartes = []
    for r in ordre:
        top = sorted(par_rub[r], key=lambda x: x["gain_semaine"], reverse=True)[:3]
        lignes_html = "".join(f"""<a class="mp-ligne" href="{lien_video(x["id"])}" target="_blank" rel="noopener"><span class="mp-med m{i}">{i}</span><img src="{miniature(x["id"])}" alt="" loading="lazy" width="64" height="36">
<span class="mp-texte"><b>{html.escape(x["titre"])}</b><small>{badge_fmt(x["format"])}{html.escape(x["chaine"])} · {("≈" if x["semaine_estime"] else "") + signe(x["gain_semaine"])}</small></span></a>""" for i, x in enumerate(top, start=1))
        cartes.append(f'<div class="mini-podium"><a class="mp-titre" href="{lien_classement}#rubrique={html.escape(r)}"><span class="point" style="background:{couleur_rubrique(r)}"></span>{html.escape(r)}</a>{lignes_html}</div>')
    return '<div class="mini-podiums">' + "".join(cartes) + "</div>" if cartes else ""


def tdb_express(dn, d, code, lignes, lien_tdb, lien_classement):
    """Un petit tableau de bord pour la page d'accueil : l'activité des 7 derniers jours, les formats, les rubriques."""
    # 1. l'activité : vraies vues gagnées en 24 h, relevé après relevé
    jours, j = [], d
    while j and len(jours) < 7:
        jours.insert(0, j); j = dn.veille(j)
    vals = [(x, total_24h(dn, x, code)) for x in jours if dn.veille(x)]
    if vals:
        vmax = max(v for _, v in vals) or 1
        barres = "".join(f'<span class="{"dernier" if k == len(vals) - 1 else ""}" style="height:{max(4, int(100 * v / vmax))}%" title="{date_fr(x)} : {nombre(v)} vues gagnées"></span>' for k, (x, v) in enumerate(vals))
        noms_j = "".join(f"<span>{['lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.', 'dim.'][date.fromisoformat(x).weekday()]}</span>" for x, _ in vals)
        moy = sum(v for _, v in vals) / len(vals)
        ecart = (vals[-1][1] - moy) / moy * 100 if moy else 0
        activite = (f'<div class="tdbx-chiffre">{court(vals[-1][1])}</div><p class="doux petit">vues gagnées en 24 h · {"+" if ecart >= 0 else "-"}{abs(ecart):.0f} % par rapport à la moyenne des {len(vals)} derniers jours</p>'
                    f'<div class="histo">{barres}</div><div class="histo-jours">{noms_j}</div>')
    else:
        activite = '<p class="doux">Le graphique apparaît dès le 2e jour de relevé.</p>'
    # 2. les formats
    st = dn.stats_formats(d, code)
    total = sum(v["total"] for f, v in st.items() if f in FORMATS) or 1
    couleurs = {"Vidéo longue": "#f0a04b", "Short": "#e8789f", "Direct": "#7b93dc"}
    fmt = "".join(f'<div class="fmt-ligne">{badge_fmt(f)}<span class="fmt-piste"><span style="width:{max(2, int(100 * st[f]["total"] / total))}%;background:{couleurs[f]}"></span></span><b>{100 * st[f]["total"] / total:.0f} %</b></div>'
                  for f in FORMATS if f in st and st[f]["total"] > 0)
    moy = {f: st[f]["total"] / st[f]["avec"] for f in FORMATS if f in st and st[f]["avec"]}
    phrase_fmt = ""
    if "Short" in moy and "Vidéo longue" in moy and moy["Vidéo longue"]:
        phrase_fmt = f'<p class="doux petit">En moyenne, un Short gagne {court(int(moy["Short"]))} vues et une vidéo longue {court(int(moy["Vidéo longue"]))}.</p>'
    # 3. les rubriques
    sr = {r: v for r, v in dn.stats_rubriques(d, code).items() if r != "Bande-annonce (exclue)" and v["total"] > 0}
    tot_r = sum(v["total"] for v in sr.values()) or 1
    top_r = sorted(sr, key=lambda r: -sr[r]["total"])[:5]
    rub = "".join(f'<a class="rub-ligne" href="{lien_classement}#rubrique={html.escape(r)}"><span class="rub-nom"><b><span class="point" style="background:{couleur_douce(r)}"></span>{html.escape(r)}</b>'
                  f'<span class="fmt-piste"><span style="width:{max(2, int(100 * sr[r]["total"] / sr[top_r[0]]["total"]))}%;background:{couleur_douce(r)}"></span></span></span><b>{100 * sr[r]["total"] / tot_r:.0f} %</b></a>' for r in top_r)
    return f"""<div class="tdbx">
<div class="rapport-carte"><div class="rc-entete"><div><h3>L'activité des derniers jours</h3><p>Les vues gagnées chaque jour par les vidéos suivies</p></div></div>{activite}</div>
<div class="rapport-carte"><div class="rc-entete"><div><h3>Qui fait les vues ?</h3><p>Part de chaque format dans les vues gagnées en 7 jours</p></div></div><div class="fmt-lignes">{fmt}</div>{phrase_fmt}</div>
<div class="rapport-carte"><div class="rc-entete"><div><h3>Les rubriques qui rapportent</h3><p>Part des vues gagnées en 7 jours, les 5 premières</p></div></div><div class="rub-lignes">{rub}</div>
<a class="tdbx-lien" href="{lien_tdb}">Ouvrir le tableau de bord complet →</a></div>
</div>"""


ICONE_FORMAT = {
    # vidéo longue : un écran 16/9 ; Short : un écran vertical 9/16 ; direct : la ligne de pouls du logo ; tous : les deux écrans
    "Vidéo longue": '<svg viewBox="0 0 34 22" aria-hidden="true"><rect x="1.5" y="1.5" width="31" height="19" fill="none" stroke="currentColor" stroke-width="3"/><path d="M14 7l7 4-7 4z" fill="currentColor"/></svg>',
    "Short": '<svg viewBox="0 0 34 22" aria-hidden="true"><rect x="11" y="1.5" width="12" height="19" fill="none" stroke="currentColor" stroke-width="3"/><path d="M15 8l5 3-5 3z" fill="currentColor"/></svg>',
    "Direct": '<svg viewBox="0 0 34 22" aria-hidden="true"><path d="M1 12h8l3-8 5 15 4-11 2 4h10" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="miter"/></svg>',
    "Tous": '<svg viewBox="0 0 34 22" aria-hidden="true"><rect x="1.5" y="5.5" width="18" height="11" fill="none" stroke="currentColor" stroke-width="3"/><rect x="23" y="1.5" width="9" height="19" fill="none" stroke="currentColor" stroke-width="3"/></svg>',
}
ICONE_RUBRIQUE = {
    "Humour et divertissement": "😂", "Jeux vidéo": "🎮", "Sport": "⚽", "Auto-moto-mécanique": "🏎️",
    "Science-technologie-éducation": "🔬", "Documentaires de créateurs": "🎥", "Actualité et société": "📰",
    "Vie pratique": "🛠️", "Médias": "📺", "Clips et musique": "🎵", "Lives et streams": "📡",
    "Podcasts et interviews": "🎙️", "Réactions": "😮", "Défis et expériences": "🎯", "Cuisine": "🍳",
    "Beauté et mode": "💄", "Forme et bien-être": "💪", "Enfants et famille": "🧸", "Animaux": "🐾",
    "Voyages": "✈️", "À classer": "📁", "Bande-annonce (exclue)": "🎞️",
}
COULEUR_FORMAT = {"Vidéo longue": "#f0a04b", "Short": "#e8789f", "Direct": "#7b93dc", "Tous": "#b08ad6"}
ENCRE_FORMAT = {"Vidéo longue": "#1a1d2e", "Short": "#1a1d2e", "Direct": "#1a1d2e", "Tous": "#1a1d2e"}


def podium_et_suite(lignes, couleur, n=10, lien=""):
    """Le podium (le 1er en grand, le 2e et le 3e à côté) et, juste dessous, la suite du classement (4e à 10e)."""
    lignes = [l for l in lignes if l["gain_semaine"] is not None][:n]
    if not lignes:
        return '<p class="doux">Pas encore assez de chiffres pour ce classement.</p>'
    def valeur(l):
        return ("≈" if l["semaine_estime"] else "") + signe(l["gain_semaine"])
    def marche(l, place):
        return f"""<a class="pod pod-{place}" href="{lien_video(l["id"])}" target="_blank" rel="noopener">
<span class="pod-img"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="480" height="270"></span>
<span class="pod-rang">{place}</span>
<span class="pod-corps"><span class="pod-gain">{valeur(l)}</span><span class="pod-unite">vues gagnées en 7 jours</span>
<span class="pod-titre">{html.escape(l["titre"])}</span><span class="pod-meta">{badge_fmt(l["format"])}{html.escape(l["chaine"])}</span></span></a>"""
    podium = '<div class="pods">' + "".join(marche(l, k) for k, l in enumerate(lignes[:3], start=1)) + "</div>"
    maxi = max(1, lignes[0]["gain_semaine"])
    suite = "".join(f"""<li><a href="{lien_video(l["id"])}" target="_blank" rel="noopener"><span class="suite-rang">{k}</span>
<img src="{miniature(l["id"])}" alt="" loading="lazy" width="96" height="54">
<span class="suite-texte"><b>{html.escape(l["titre"])}</b><small>{badge_fmt(l["format"])}{html.escape(l["chaine"])}<span class="suite-rub">{html.escape(l["rubrique"])}</span></small></span>
<span class="suite-valeur">{valeur(l)}<span class="suite-piste"><span style="width:{max(3, int(100 * max(0, l["gain_semaine"]) / maxi))}%"></span></span></span></a></li>"""
                    for k, l in enumerate(lignes[3:], start=4))
    pied = f'<a class="clt-tout" href="{lien}">Voir tout le classement</a>' if lien else ""
    return podium + (f'<ol class="suite">{suite}</ol>' if suite else "") + pied


def bloc_classement(cle, titre, sous_titre, onglets, tuiles=False):
    """Une bande avec des choix ; chaque choix montre son podium et la suite du classement.
    Formats : la bande entière prend la couleur du format choisi.
    Rubriques : chaque choix porte une barre qui montre la part des vues de la rubrique.
    onglets : liste de (identifiant, libellé, nombre, couleur, encre ou part, contenu html)."""
    if tuiles:
        boutons = "".join(f'<button type="button" class="clt-rub{" actif" if k == 0 else ""}" style="--c:{c}" data-cl-onglet="{i}" aria-pressed="{"true" if k == 0 else "false"}">'
                          f'<span class="clt-rub-nom">{html.escape(nom)}</span><span class="clt-rub-part">{part:.0f} %</span>'
                          f'<span class="clt-rub-barre"><span style="width:{max(2, part * 100 / max(1, onglets[0][4])):.0f}%"></span></span></button>'
                          for k, (i, nom, nb, c, part, _) in enumerate(onglets))
        barre = f'<div class="clt-rubs">{boutons}</div>'
        style = f"--c:{onglets[0][3]}"
    else:
        boutons = "".join(f'<button type="button" class="clt-fmt{" actif" if k == 0 else ""}" style="--c:{c};--e:{e}" data-cl-onglet="{i}" aria-pressed="{"true" if k == 0 else "false"}">'
                          f'{ICONE_FORMAT[{"Video-longue": "Vidéo longue", "Short": "Short", "Direct": "Direct", "tous": "Tous"}[i]]}<span class="clt-fmt-nom">{html.escape(nom)}</span><span class="clt-fmt-nb">{nb}</span></button>'
                          for k, (i, nom, nb, c, e, _) in enumerate(onglets))
        barre = f'<div class="clt-fmts">{boutons}</div>'
        style = f"--c:{onglets[0][3]};--e:{onglets[0][4]}"
    panneaux = "".join(f'<div class="clt-panneau" data-cl-panneau="{i}"{"" if k == 0 else " hidden"}>{contenu}</div>'
                       for k, (i, _, _, c, _, contenu) in enumerate(onglets))
    return f"""<section class="clt clt-{cle}" style="{style}" data-classement="{cle}">
<div class="clt-tete"><h2>{titre}</h2><p>{sous_titre}</p></div>
{barre}
{panneaux}</section>"""


def classements_semaine(lignes, lien_classement):
    """Les deux grands classements : par format (avec « Tous formats ») et par rubrique."""
    lien_f = {"Vidéo longue": "#format=Vid%C3%A9o%20longue", "Short": "#format=Short", "Direct": "#format=Direct"}
    onglets = []
    for f, nom in (("Vidéo longue", "Vidéos longues"), ("Short", "Shorts"), ("Direct", "Directs")):
        du_format = [l for l in lignes if l["format"] == f]
        if not du_format:
            continue
        contenu = podium_et_suite(du_format, COULEUR_FORMAT[f], lien=lien_classement + lien_f[f])
        if f == "Direct":
            contenu = f'<p class="clt-explique">{EXPLICATION_DIRECT}</p>' + contenu
        onglets.append((f.replace(" ", "-").replace("é", "e"), nom, len(du_format), COULEUR_FORMAT[f], ENCRE_FORMAT[f], contenu))
    onglets.append(("tous", "Tous formats", len(lignes), COULEUR_FORMAT["Tous"], ENCRE_FORMAT["Tous"], podium_et_suite(lignes, COULEUR_FORMAT["Tous"], lien=lien_classement + "#classement")))
    formats = bloc_classement("formats", "Le classement de la semaine",
                              "Les vidéos qui ont gagné le plus de vues en 7 jours, format par format : on ne compare pas un Short de 30 secondes à une vidéo d'une heure.", onglets)
    par_rub = {}
    for l in lignes:
        if l["gain_semaine"] is not None:
            par_rub.setdefault(l["rubrique"], []).append(l)
    ordre = sorted((r for r in par_rub if len(par_rub[r]) >= 3), key=lambda r: -sum(max(0, x["gain_semaine"]) for x in par_rub[r]))
    total_r = sum(max(0, x["gain_semaine"]) for r in par_rub for x in par_rub[r]) or 1
    onglets_r = [(f"r{k}", r, len(par_rub[r]), couleur_douce(r), 100 * sum(max(0, x["gain_semaine"]) for x in par_rub[r]) / total_r,
                  podium_et_suite(par_rub[r], couleur_douce(r), lien=f"{lien_classement}#rubrique={html.escape(r)}"))
                 for k, r in enumerate(ordre)]
    rubriques = bloc_classement("rubriques", "Le classement par rubrique",
                                "Choisis une famille de vidéos pour voir son podium et son top 10 sur 7 jours. La barre de chaque rubrique montre sa part des vues gagnées.", onglets_r, tuiles=True) if onglets_r else ""
    return formats + rubriques


def tableau_top(lignes, titre, sous_titre, lien, n=10):
    maxi = max((l["gain_semaine"] or 0 for l in lignes[:n]), default=0) or 1
    rangs = []
    for i, l in enumerate(lignes[:n], start=1):
        g = l["gain_semaine"]
        largeur = max(2, int(100 * max(0, g or 0) / maxi))
        valeur = ("≈" if l["semaine_estime"] and g is not None else "") + (signe(g) if g is not None else court(l["vues"]))
        rangs.append(f"""<li class="rt-ligne">
<span class="rt-rang">{i}</span>
<a class="rt-vignette" href="{lien_video(l["id"])}" target="_blank" rel="noopener"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="96" height="54"></a>
<span class="rt-texte"><a class="rt-titre" href="{lien_video(l["id"])}" target="_blank" rel="noopener">{html.escape(l["titre"])}</a><span class="rt-meta">{badge_fmt(l["format"])}{html.escape(l["chaine"])} · {html.escape(l["rubrique"])}</span>
<span class="rt-barre"><span style="width:{largeur}%"></span></span></span>
<span class="rt-valeur">{valeur}</span></li>""")
    vide = '<p class="doux">Pas encore de vidéos.</p>' if not rangs else ""
    return f"""<div class="rapport-carte">
<div class="rc-entete"><div><h3>{titre}</h3><p>{sous_titre}</p></div><a class="rc-lien" href="{lien}">Tout voir →</a></div>
<ol class="rt-liste">{"".join(rangs)}</ol>{vide}</div>"""


def liste_entrees(items):
    """Les nouvelles entrées : une liste compacte avec la place d'entrée."""
    rangs = []
    for l in items:
        rangs.append(f"""<li class="rt-ligne">
<span class="rt-rang">{l["rang"]}</span>
<a class="rt-vignette" href="{lien_video(l["id"])}" target="_blank" rel="noopener"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="96" height="54"></a>
<span class="rt-texte"><a class="rt-titre" href="{lien_video(l["id"])}" target="_blank" rel="noopener">{html.escape(l["titre"])}</a><span class="rt-meta">{html.escape(l["chaine"])} · {html.escape(l["rubrique"])}</span></span>
<span class="rt-valeur">{court(l["vues"])}<small class="rt-sous">vues</small></span></li>""")
    return f'<ol class="rt-liste">{"".join(rangs)}</ol>'


def kpi(valeur, libelle, delta, lien=""):
    balise = f'a class="kpi kpi-lien" href="{lien}"' if lien else 'div class="kpi"'
    fin = "a" if lien else "div"
    return f'<{balise}><div class="kpi-libelle">{libelle}</div><div class="kpi-valeur">{valeur}</div>{delta}</{fin}>'


def page_accueil(dn, d, racine="", sortie="index.html", titre_page="Aujourd'hui", archive=False):
    lignes = dn.lignes(d, "FR")
    sans_ba = [l for l in lignes if l["rubrique"] != "Bande-annonce (exclue)"]
    longues = [l for l in sans_ba if l["format"] == "Vidéo longue"]
    shorts = [l for l in sans_ba if l["format"] == "Short"]
    nb_directs = sum(1 for l in sans_ba if l["format"] == "Direct")
    lien_pays = "FR.html" if archive else f"{racine}pays/FR.html"
    rapport, total_jour, _ = indice_du_jour(dn, d)
    svg, etat, phrase = jauge(rapport)

    # --- indicateurs clés
    veille = dn.veille(d)
    total_veille = total_24h(dn, veille) if veille and dn.veille(veille) else None
    nouvelles = sum(1 for l in lignes if l["mouvement"] == "nouveau")
    nouvelles_veille = sum(1 for l in dn.lignes(veille, "FR") if l["mouvement"] == "nouveau") if veille and dn.veille(veille) else None
    connues = [l for l in sans_ba if l["gain_semaine"] is not None]
    total_sem = sum(l["gain_semaine"] for l in connues)
    part_shorts = sum(l["gain_semaine"] for l in connues if l["format"] == "Short") / total_sem * 100 if total_sem else 0
    jour_reel = [l for l in sans_ba if l["gain_jour"] is not None and not l["jour_estime"]]
    fusee = max(jour_reel, key=lambda l: l["gain_jour"]) if jour_reel else None

    def kpi(valeur, libelle, delta):
        return f'<div class="kpi"><div class="kpi-libelle">{libelle}</div><div class="kpi-valeur">{valeur}</div>{delta}</div>'
    kpis = "".join([
        kpi(court(total_jour) if total_jour else "-", "Vues gagnées en 24 h", evolution_txt(total_jour, total_veille)),
        kpi(str(len(lignes)), "Vidéos françaises suivies", f'<span class="kpi-delta neutre">{len(longues)} longues · {len(shorts)} Shorts{f" · {nb_directs} directs" if nb_directs else ""}</span>'),
        kpi(str(nouvelles) if veille else "-", "Nouvelles entrées en 24 h", evolution_txt(nouvelles, nouvelles_veille) if veille else '<span class="kpi-delta neutre">dès le 2e jour</span>'),
        kpi(f"{part_shorts:.0f} %", "Part des Shorts dans les vues gagnées", f'<span class="kpi-delta neutre">sur 7 jours</span>'),
        kpi(f"+{court(fusee['gain_jour'])}" if fusee else "-", "Plus forte hausse en 24 h",
            f'<span class="kpi-delta neutre">{html.escape(fusee["chaine"])}</span>' if fusee else ""),
    ])

    # --- répartition par rubrique (part des vues gagnées sur 7 jours) : graphique en anneau
    par_rub = {}
    for l in connues:
        r = par_rub.setdefault(l["rubrique"], {"total": 0, "nb": 0})
        r["total"] += max(0, l["gain_semaine"])
        r["nb"] += 1
    rub = sorted(par_rub.items(), key=lambda kv: kv[1]["total"], reverse=True)
    anneau = graphique_anneau(rub, total_sem, lien_pays)

    # --- le message clé
    messages = []
    if longues[:10]:
        compte = {}
        for l in longues[:10]:
            compte[l["rubrique"]] = compte.get(l["rubrique"], 0) + 1
        r_dom, nb_dom = max(compte.items(), key=lambda kv: kv[1])
        messages.append(f"<b>{html.escape(r_dom)}</b> place {nb_dom} vidéos dans le Top 10 de la semaine")
    if rub:
        messages.append(f"<b>{html.escape(rub[0][0])}</b> pèse {rub[0][1]['total'] / total_sem * 100:.0f} % des vues gagnées")
    if total_sem:
        messages.append(f"les Shorts font <b>{part_shorts:.0f} %</b> des vues gagnées")
    message = (" · ".join(messages[:1]) + ("." if messages else "")) if messages else ""
    sous_message = " · ".join(messages[1:]) + "." if len(messages) > 1 else ""
    if sous_message.startswith("les "):
        sous_message = "Les " + sous_message[4:]

    # --- podium de la semaine (tous formats, sans les bandes-annonces)
    podium = bloc_podium(sans_ba[:3])

    # --- les plus fortes hausses en 24 h : barres horizontales
    hausses = sorted(jour_reel, key=lambda l: l["gain_jour"], reverse=True)[:8]
    hausses_html = barres_classement(hausses, lambda l: l["gain_jour"], lambda v: "+" + court(v)) if hausses else \
        '<p class="vide-bloc">Les vraies hausses en 24 h apparaissent dès le 2e jour de relevé.</p>'

    # --- les pépites : vidéos qui écrasent la moyenne de leur chaîne
    pepites = bloc_pepites(dn, accelerations(dn, d, ["FR"], 4))
    flops_fr = flops(dn, d, "FR")
    flops_html = flops_cartes(flops_fr[:4], "Aucune vidéo française très en dessous de sa moyenne aujourd'hui.")

    # --- les entrées du jour
    entrees = sorted([l for l in sans_ba if l["mouvement"] == "nouveau"], key=lambda l: l["rang"] or 9999)[:5]
    entrees_html = "".join(f"""<a class="entree" href="{lien_video(l["id"])}" target="_blank" rel="noopener">
<span class="entree-image"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="320" height="180"><span class="badge-nouveau">Entrée à la {l["rang"]}{"re" if l["rang"] == 1 else "e"} place</span></span>
<span class="entree-titre">{html.escape(l["titre"])}</span><span class="entree-meta">{html.escape(l["chaine"])} · {court(l["vues"])} vues</span></a>""" for l in entrees) \
        if veille and entrees else '<p class="vide-bloc">Les entrées du jour apparaissent dès le 2e jour de relevé.</p>'

    # --- le N°1 de chaque pays : barres de comparaison
    drapeaux = {"FR": "🇫🇷", "US": "🇺🇸", "GB": "🇬🇧", "BR": "🇧🇷", "IN": "🇮🇳"}
    n1 = []
    for code, nom_long, nom in PAYS:
        cl = [l for l in dn.lignes(d, code) if l["rubrique"] != "Bande-annonce (exclue)" and l["gain_semaine"] is not None]
        if cl:
            n1.append((code, nom, cl[0]))
    maxi_p = max((l["gain_semaine"] for _, _, l in n1), default=0) or 1
    monde = "".join(f"""<div class="pays-ligne" title="{html.escape(nom)} : {nombre(l["gain_semaine"])} vues gagnées en 7 jours">
<a class="pays-nom" href="{f"{code}.html" if archive else f"{racine}pays/{code}.html"}"><span class="drapeau">{drapeaux[code]}</span>{html.escape(nom)}</a>
<a class="pays-video" href="{lien_video(l["id"])}" target="_blank" rel="noopener"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="96" height="54"><span>{html.escape(l["titre"])}<small>{html.escape(l["chaine"])}</small></span></a>
<span class="pays-piste"><span class="pays-barre" style="width:{max(2, int(100 * l["gain_semaine"] / maxi_p))}%"></span></span>
<span class="pays-valeur">{("≈" if l["semaine_estime"] else "") + signe(l["gain_semaine"])}</span></div>""" for code, nom, l in n1)

    # --- accès, chacun avec un chiffre
    sem = semaines(dn)[-1]
    jours_restants = (date.fromisoformat(sem["fin"]) - date.fromisoformat(d)).days
    nb_acc = len(accelerations(dn, d, ["FR"], 999))
    entrees_nav = [] if archive else [
        ("semaine/index.html", f"S{sem['cle'][-2:]}", "Classement de la semaine",
         f"définitif dans {jours_restants} jour{'s' if jours_restants > 1 else ''}" if jours_restants > 0 else "définitif ce soir"),
        ("mois/index.html", ["Janv.", "Févr.", "Mars", "Avril", "Mai", "Juin", "Juil.", "Août", "Sept.", "Oct.", "Nov.", "Déc."][int(d[5:7]) - 1], "Classement du mois", "les vidéos qui ont le plus gagné ce mois-ci"),
        ("tableau-de-bord.html", "5", "Tableau de bord", "pays comparés rubrique par rubrique"),
        ("accelerations.html", str(nb_acc), "Accélérations", "vidéos françaises à 3 fois leur moyenne ou plus"),
    ]
    nav = "".join(f'<a class="nav-carte" href="{racine}{h}"><span class="nav-chiffre">{html.escape(c)}</span><span class="nav-titre">{t}</span><span class="nav-texte">{html.escape(x)}</span></a>'
                  for h, c, t, x in entrees_nav)

    corps = f"""<div class="sombre">
<section class="accueil-hero">
<div class="hero-texte">
<p class="surtitre">Rapport du {date_fr(d)} · France</p>
<h1>{message or "Ce qui monte vraiment sur YouTube, mesuré chaque jour."}</h1>
<p class="hero-promesse">{sous_message} Chaque matin, on relève les vues de {len(lignes)} vidéos françaises et on classe celles qui en gagnent le plus : la dynamique, pas le total.</p>
</div>
<div class="hero-jauge">{svg}<div class="jauge-etat">{etat}</div><div class="jauge-phrase">{phrase}</div></div>
</section>

<section class="kpis">{kpis}</section>

{classements_semaine(sans_ba, lien_pays)}

<section class="bloc-titre"><h2>Le tableau de bord en un coup d'œil</h2><p>Les grandes tendances du moment, en France</p></section>
{tdb_express(dn, d, "FR", sans_ba, racine + "tableau-de-bord.html", lien_pays)}

<section class="duo">
<div class="rapport-carte"><div class="rc-entete"><div><h3>Les fusées des dernières 24 h</h3><p>Les plus fortes hausses réelles depuis le relevé d'hier</p></div></div>{hausses_html}</div>
<div class="rapport-carte"><div class="rc-entete"><div><h3>Les pépites</h3><p>Des vidéos qui écrasent la moyenne habituelle de leur chaîne</p></div><a class="rc-lien" href="{racine}accelerations.html">Toutes →</a></div>{pepites}</div>
</section>

<section class="rapport-carte carte-flops"><div class="rc-entete"><div><h3>Les flops</h3><p>Des vidéos qui font au moins 5 fois moins de vues que d'habitude chez leur youtubeur (comparées aux vidéos du même format)</p></div>{"" if archive else f'<a class="rc-lien" href="{racine}flops.html">Tous ({len(flops_fr)}) →</a>'}</div>{flops_html}</section>

<section class="rapport-carte carte-monde"><div class="rc-entete"><div><h3>Le N°1 de la semaine dans chaque pays</h3><p>La vidéo qui a gagné le plus de vues en 7 jours dans chaque pays, dans sa langue. Rangés du plus gros score au plus petit</p></div></div>{numeros_un(dn, d, racine, archive)}</section>

{f'<section class="nav-cartes">{nav}</section>' if nav else ""}
<p class="doux petit">≈ : estimé, la vidéo vient d'entrer dans le suivi. Les comparaisons deviennent fiables après 7 jours de relevés.</p>
</div>"""
    ecrire(sortie, gabarit(f"VyouPulse - {titre_page}", corps, racine, "accueil", d, sombre=True))


def page_pays(dn, d, code, racine, sortie, archive=False):
    nom_long = dict((c, l) for c, l, _ in PAYS)[code]
    nom = dict((c, n) for c, _, n in PAYS)[code]
    lignes = dn.lignes(d, code)
    sans_ba = [l for l in lignes if l["rubrique"] != "Bande-annonce (exclue)"]
    shorts = [l for l in sans_ba if l["format"] == "Short"]
    longues = [l for l in sans_ba if l["format"] == "Vidéo longue"]
    connues = [l for l in sans_ba if l["gain_semaine"] is not None]
    total_sem = sum(max(0, l["gain_semaine"]) for l in connues)
    estime = any(l["semaine_estime"] for l in connues)
    langue = "français" if code == "FR" else LANGUE_PAR_PAYS[code]["nom"]
    veille = dn.veille(d)

    # --- indicateurs clés du pays
    total_jour = total_24h(dn, d, code) if veille else None
    total_veille = total_24h(dn, veille, code) if veille and dn.veille(veille) else None
    nouvelles = [l for l in lignes if l["mouvement"] == "nouveau"]
    part_shorts = sum(max(0, l["gain_semaine"]) for l in connues if l["format"] == "Short") / total_sem * 100 if total_sem else 0
    acc = accelerations(dn, d, [code], 1)
    lien_acc = "" if archive else f"{racine}accelerations.html#pays={code}"
    kpis = "".join([
        kpi(court(total_jour) if total_jour else "-", "Vues gagnées en 24 h", evolution_txt(total_jour, total_veille)),
        kpi(str(len(lignes)), f"Vidéos en {langue} suivies", f'<span class="kpi-delta neutre">{len(longues)} longues · {len(shorts)} Shorts</span>', "#classement"),
        kpi(str(len(nouvelles)) if veille else "-", "Nouvelles entrées en 24 h",
            '<span class="kpi-delta neutre">voir la liste ↓</span>' if veille and nouvelles else '<span class="kpi-delta neutre">dès le 2e jour</span>',
            "#nouvelles" if veille and nouvelles else ""),
        kpi(f"{part_shorts:.0f} %", "Part des Shorts dans les vues gagnées", '<span class="kpi-delta neutre">voir les Shorts ↓</span>', "#format=Short"),
        kpi(f'×{acc[0]["mult"]:.0f}' if acc else "-", "Plus forte accélération",
            f'<span class="kpi-delta neutre">{html.escape(acc[0]["chaine"])}</span>' if acc else '<span class="kpi-delta neutre">aucune aujourd\'hui</span>', lien_acc if acc else ""),
    ])

    # --- répartition par rubrique
    par_rub = {}
    for l in connues:
        r = par_rub.setdefault(l["rubrique"], {"total": 0, "nb": 0})
        r["total"] += max(0, l["gain_semaine"])
        r["nb"] += 1
    rub = sorted(par_rub.items(), key=lambda kv: kv[1]["total"], reverse=True)

    # --- fusées des dernières 24 h
    jour_reel = [l for l in sans_ba if l["gain_jour"] is not None and not l["jour_estime"]]
    hausses = sorted(jour_reel, key=lambda l: l["gain_jour"], reverse=True)[:8]
    hausses_html = barres_classement(hausses, lambda l: l["gain_jour"], lambda v: "+" + court(v)) if hausses else \
        '<p class="vide-bloc">Les vraies hausses en 24 h apparaissent dès le 2e jour de relevé.</p>'
    entrees = sorted([l for l in sans_ba if l["mouvement"] == "nouveau"], key=lambda l: l["rang"] or 9999)[:8]
    entrees_html = liste_entrees(entrees) if veille and entrees else \
        '<p class="vide-bloc">Les nouvelles entrées apparaissent dès le 2e jour de relevé.</p>'

    message = f"{len(lignes)} vidéos en {langue}, classées par vues gagnées sur les 7 derniers jours."
    if rub:
        message += f" <b>{html.escape(rub[0][0])}</b> fait {rub[0][1]['total'] / total_sem * 100:.0f} % des vues gagnées."
    pays_liens = puces_pays("", code, "") if archive else puces_pays(racine, code)
    corps = bandeau(f"Classement de la semaine · {date_fr(d)}", f"{DRAPEAUX[code]} {html.escape(nom)}", message,
                    chiffre_bandeau(("≈" if estime else "") + court(total_sem), "vues gagnées en 7 jours",
                                    f"par les {len(connues)} vidéos qui ont un chiffre"), pays_liens)
    if veille is None:
        corps += '<p class="info">Premier jour de relevé : pour l\'instant, les vues gagnées sont estimées (≈) à partir de la date de mise en ligne. Les montées, descentes et nouvelles entrées apparaîtront dès le prochain relevé.</p>'
    corps += f"""<div class="sombre">
<section class="kpis">{kpis}</section>

{classements_semaine(sans_ba, "")}

<section class="rapport-carte" id="classement">
<div class="rc-entete"><div><h3>Le classement complet</h3><p>Choisis une rubrique ou un format : la place devient la place dans cette famille</p></div></div>
{liste(lignes, filtrable=True, visibles=TOP)}
{EXPLICATION}
</section>

<div class="rapport-carte"><div class="rc-entete"><div><h3>Où se font les vues</h3><p>Part de chaque rubrique dans les vues gagnées sur 7 jours. Clique pour filtrer</p></div></div>{graphique_anneau(rub, total_sem, "")}</div>

<section class="rapport-carte">
<div class="rc-entete"><div><h3>La météo des rubriques</h3><p>Quelle famille de vidéos rapporte le plus de vues en ce moment, en moyenne par vidéo</p></div></div>
{tableau_rubriques(dn.stats_rubriques(d, code), "")}
</section>

<section class="duo">
<div class="rapport-carte"><div class="rc-entete"><div><h3>Les fusées des dernières 24 h</h3><p>Les plus fortes hausses réelles depuis le relevé d'hier</p></div></div>{hausses_html}</div>
<div class="rapport-carte" id="nouvelles"><div class="rc-entete"><div><h3>Les nouvelles entrées</h3><p>Entrées dans notre classement depuis hier, avec leur place</p></div></div>{entrees_html}</div>
</section>
<p class="doux petit">≈ : estimé, la vidéo vient d'entrer dans le suivi. Les comparaisons deviennent fiables après 7 jours de relevés.</p>
</div>"""
    ecrire(sortie, gabarit(f"VyouPulse - {nom}", corps, racine, "pays", d, sombre=True))


def sparkline(points, largeur=160, hauteur=40):
    """Petite courbe SVG des vues jour après jour."""
    if len(points) < 2:
        return '<span class="doux petit">courbe dès 2 jours de relevés</span>'
    valeurs = [v for _, v in points]
    mini, maxi = min(valeurs), max(valeurs)
    etendue = (maxi - mini) or 1
    pas = (largeur - 8) / (len(points) - 1)
    coords = [(4 + i * pas, hauteur - 4 - (v - mini) / etendue * (hauteur - 8)) for i, v in enumerate(valeurs)]
    chemin = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    titres = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="transparent"><title>{date_fr(j)} : {nombre(v)} vues</title></circle>'
                     for (x, y), (j, v) in zip(coords, points))
    x, y = coords[-1]
    return (f'<svg class="spark" viewBox="0 0 {largeur} {hauteur}" width="{largeur}" height="{hauteur}" role="img" aria-label="Évolution des vues">'
            f'<polyline points="{chemin}" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="currentColor"/>{titres}</svg>')


def tuile(valeur, libelle, detail="", lien=""):
    balise = f'a class="tuile tuile-lien" href="{lien}"' if lien else 'div class="tuile"'
    fin = "a" if lien else "div"
    return f'<{balise}><div class="valeur">{valeur}</div><div class="libelle">{libelle}</div>{f"<div class=detail>{detail}</div>" if detail else ""}</{fin}>'


def page_tableau_de_bord(dn, d):
    onglets = onglets_pays("onglets-tdb")
    panneaux = []
    for numero, (code, nom_long, nom) in enumerate(PAYS):
        page = f"pays/{code}.html"
        lignes = dn.lignes(d, code)
        connues = [l for l in lignes if l["gain_semaine"] is not None]
        total = sum(l["gain_semaine"] for l in connues)
        nouvelles = sum(1 for l in lignes if l["mouvement"] == "nouveau")
        acc = accelerations(dn, d, [code], 1)
        formats = dn.stats_formats(d, code)
        sh, lo = formats.get("Short", {"nb": 0, "avec": 0, "total": 0}), formats.get("Vidéo longue", {"nb": 0, "avec": 0, "total": 0})
        part_shorts = sh["total"] / total * 100 if total else 0
        estime = any(l["semaine_estime"] for l in connues)
        tuiles = (tuile(("≈" if estime else "") + court(total), "vues gagnées en 7 jours", f"par les {len(connues)} vidéos qui ont un chiffre", f"{page}#classement")
                  + tuile(str(len(lignes)), "vidéos suivies", "voir le classement →", f"{page}#classement")
                  + tuile(str(nouvelles) if dn.veille(d) else "-", "nouvelles entrées en 24 h", "voir les entrées →" if dn.veille(d) else "dès le 2e jour de relevé", f"{page}#nouvelles" if dn.veille(d) else "")
                  + tuile(f'×{acc[0]["mult"]:.0f}' if acc else "-", "plus forte accélération", html.escape(acc[0]["chaine"]) if acc else "", f"accelerations.html#pays={code}" if acc else "")
                  + tuile(f"{part_shorts:.0f} %", "des vues gagnées par des Shorts", f'{sh["nb"]} Shorts suivis · voir →', f"{page}#format=Short"))
        # fusées : plus fortes vues gagnées en 24 h (vraies), sinon sur 7 jours
        jour_reel = [l for l in lignes if l["gain_jour"] is not None and not l["jour_estime"]]
        if jour_reel:
            fusees = sorted(jour_reel, key=lambda l: l["gain_jour"], reverse=True)[:8]
            titre_fusees, cle_f, sous_f = "Les fusées des dernières 24 h", "gain_jour", "Les plus fortes hausses réelles depuis le relevé d'hier"
        else:
            fusees = connues[:8]
            titre_fusees, cle_f, sous_f = "Les fusées de la semaine", "gain_semaine", "Les plus fortes hausses sur 7 jours"
        fusees_html = barres_classement(fusees, lambda l: l[cle_f], lambda v: "+" + court(v)) if fusees else '<p class="doux">Pas encore de chiffres.</p>'
        # Shorts contre vidéos longues
        moy_sh = sh["total"] / sh["avec"] if sh["avec"] else 0
        moy_lo = lo["total"] / lo["avec"] if lo["avec"] else 0
        part_lo = 100 - part_shorts if total else 0
        duel = f"""<div class="duel">
<a class="tuile tuile-lien" href="{page}#format=Vid%C3%A9o%20longue"><div class="valeur">{court(int(moy_lo))}</div><div class="libelle">vues gagnées en moyenne par vidéo longue</div><div class="detail">{lo["nb"]} vidéos longues · voir →</div></a>
<a class="tuile tuile-lien" href="{page}#format=Short"><div class="valeur">{court(int(moy_sh))}</div><div class="libelle">vues gagnées en moyenne par Short</div><div class="detail">{sh["nb"]} Shorts · voir →</div></a>
</div>
<div class="partage" role="img" aria-label="Part des vues gagnées : vidéos longues {part_lo:.0f} %, Shorts {part_shorts:.0f} %">
<span class="seg-long" style="flex:{max(part_lo, 0.5):.1f}" title="Vidéos longues : {part_lo:.0f} % des vues gagnées"></span><span class="seg-short" style="flex:{max(part_shorts, 0.5):.1f}" title="Shorts : {part_shorts:.0f} % des vues gagnées"></span></div>
<div class="legende"><span><i class="pastille long"></i>Vidéos longues {part_lo:.0f} %</span><span><i class="pastille short"></i>Shorts {part_shorts:.0f} %</span></div>"""
        # courbes du top 5
        courbes = "".join(f'<div class="ligne-courbe"><span class="rang-mini">{n}</span><a href="{lien_video(l["id"])}" target="_blank" rel="noopener" class="titre-mini">{html.escape(l["titre"])}</a>{sparkline(dn.courbe(l["id"]))}<span class="doux petit">{court(l["vues"])} vues</span></div>'
                          for n, l in enumerate(lignes[:5], start=1))
        panneaux.append(f"""<section data-panneau="{code}"{"" if numero == 0 else " hidden"}>
<div class="tuiles">{tuiles}</div>
<div class="grille-tdb">
<div class="panneau-tdb large"><div class="tdb-entete"><h2>La météo des rubriques {html.escape(nom_long)}</h2><a class="tdb-lien" href="{page}#classement">Classement complet →</a></div>{tableau_rubriques(dn.stats_rubriques(d, code), page)}</div>
<div class="panneau-tdb"><div class="tdb-entete"><h2>{titre_fusees}</h2><a class="tdb-lien" href="{page}#classement">Tout voir →</a></div><p class="doux petit">{sous_f}</p>{fusees_html}</div>
<div class="panneau-tdb"><div class="tdb-entete"><h2>Shorts contre vidéos longues</h2></div>{duel}
<div class="tdb-entete"><h2>Les courbes du Top 5</h2><a class="tdb-lien" href="{page}#classement">Top complet →</a></div>{courbes}</div>
</div>
<p class="tdb-suite"><a class="tdb-bouton" href="{page}">Ouvrir la page {html.escape(nom_long)} →</a></p>
</section>""")
    # comparaison des pays : moyenne des vues gagnées par vidéo, rubrique par rubrique
    stats_pays = {code: dn.stats_rubriques(d, code) for code, _, _ in PAYS}
    rubriques = [r for r in RUBRIQUES + RUBRIQUES_EXCLUES + ["À classer"] if any(r in st for st in stats_pays.values())]
    maxi = max((st[r]["moyenne"] or 0 for st in stats_pays.values() for r in st), default=0) or 1
    lignes_cmp = []
    for r in rubriques:
        cases = []
        for code, _, nom in PAYS:
            st = stats_pays[code].get(r)
            if not st or st["moyenne"] is None:
                cases.append('<td class="n case vide-case">-</td>')
                continue
            intensite = 8 + int(72 * (max(st["moyenne"], 0) / maxi) ** 0.5)
            cases.append(f'<td class="n case" style="--i:{intensite}%"><a href="pays/{code}.html#rubrique={urllib.parse.quote(r)}" title="{html.escape(r)} · {html.escape(nom)} : {nombre(int(st["moyenne"]))} vues gagnées en moyenne, {st["nb"]} vidéos. Cliquer pour voir les vidéos">{court(int(st["moyenne"]))}</a></td>')
        lignes_cmp.append(f"<tr><td>{html.escape(r)}</td>{''.join(cases)}</tr>")
    comparaison = ('<div class="tableau-defile"><table class="stat-table carte-chaleur"><thead><tr><th>Rubrique</th>'
                   + "".join(f'<th class="n"><a href="pays/{c}.html">{DRAPEAUX[c]} {html.escape(n)}</a></th>' for c, _, n in PAYS) + "</tr></thead><tbody>" + "".join(lignes_cmp)
                   + '</tbody></table></div><p class="doux petit">Chaque case : vues gagnées en 7 jours, en moyenne par vidéo. Plus la case est foncée, plus la rubrique rapporte dans ce pays. '
                   "Clique sur une case pour voir les vidéos de cette rubrique dans ce pays.</p>")
    corps = f"""<div class="tdb">
<div class="entete-tdb"><div><p class="surtitre">VyouPulse</p><h1>Tableau de bord</h1>
<p class="doux">Le {date_fr(d)} · ce qui monte, ce qui rapporte, et où. Tous les chiffres sont des vues gagnées, pas des totaux. Tout est cliquable.</p></div></div>
{onglets}
{"".join(panneaux)}
<div class="panneau-tdb"><h2>Comparaison des 5 pays</h2>{comparaison}</div>
</div>"""
    ecrire("tableau-de-bord.html", gabarit("VyouPulse - Tableau de bord", corps, "", "tdb", d))


ENTETE_PERIODE = """<div class="rangee entete periode">
<div>Place</div><div></div><div>Vidéo</div>
<div class="n">Vues au total<br>en fin de période</div><div class="n">Vues gagnées<br>sur la période ▼</div>
<div class="n">Vues 7 jours<br>après la sortie</div><div class="n">Par rapport à<br>la moyenne de la chaîne</div>
</div>"""

ENTETE_SORTIES = """<div class="rangee entete periode">
<div>Place</div><div></div><div>Vidéo</div>
<div class="n">Mise en ligne</div><div class="n">Vues 7 jours<br>après la sortie ▼</div>
<div class="n">Vues au total<br>aujourd'hui</div><div class="n">Par rapport à<br>la moyenne de la chaîne</div>
</div>"""


def texte_j7(j7):
    if not j7:
        return "-"
    vues, age, definitif = j7
    return court(vues) if definitif else f'{court(vues)}<br><span class="petit">à J+{age}</span>'


def texte_mult(l):
    if l["mult"] and l["mult"] >= SEUIL_ACCELERATION:
        return f'<span class="fois">×{l["mult"]:.0f}</span>'
    return f'×{l["mult"]:.1f}'.replace(".", ",") if l["mult"] else "-"


def debut_rangee(l):
    lien = lien_video(l["id"])
    badge_format = f'<span class="etiquette format-{"short" if l["format"] == "Short" else "direct"}">{html.escape(l["format"])}</span>' if l["format"] in ("Short", "Direct") else ""
    return f"""<div class="rangee periode" data-rubrique="{html.escape(l["rubrique"])}" data-format="{html.escape(l["format"])}">
<div class="rang">{l["rang"]}</div>
<a class="vignette" href="{lien}" target="_blank" rel="noopener"><img src="{miniature(l["id"])}" alt="" loading="lazy" width="128" height="72"></a>
<div><a class="titre" href="{lien}" target="_blank" rel="noopener">{html.escape(l["titre"])}</a>
<div class="meta">{html.escape(l["chaine"])} · mise en ligne le {date_fr(l["publiee"])}</div>
<div class="meta"><span class="etiquette">{html.escape(l["rubrique"])}</span>{badge_format}</div></div>"""


def rangee_periode(l):
    gain = ("≈" if l["periode_estime"] and l["gain_periode"] is not None else "") + signe(l["gain_periode"])
    return debut_rangee(l) + f"""
<div class="n"><b>{court(l["vues"])}</b><span class="lib"> au total</span></div>
<div class="n"><b>{gain}</b><span class="lib"> sur la période</span>{'<br><span class="petit">classée au total</span>' if l["gain_periode"] is None else ""}</div>
<div class="n">{texte_j7(l["j7"])}<span class="lib"> 7 jours après la sortie</span></div>
<div class="n">{texte_mult(l)}<span class="lib"> sa moyenne</span></div>
</div>"""


def rangee_sortie(l):
    return debut_rangee(l) + f"""
<div class="n">{date_fr(l["publiee"])}</div>
<div class="n"><b>{texte_j7(l["j7"])}</b><span class="lib"> 7 jours après la sortie</span></div>
<div class="n">{court(l["vues"])}<span class="lib"> au total</span></div>
<div class="n">{texte_mult(l)}<span class="lib"> sa moyenne</span></div>
</div>"""


MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
           "septembre", "octobre", "novembre", "décembre"]


def jour_mois(d):
    return f"{d.day} {MOIS_FR[d.month - 1]}"


def semaines(dn):
    """Toutes les semaines (lundi au dimanche) couvertes par les relevés."""
    vus = []
    for j in dn.dates:
        d = date.fromisoformat(j)
        lundi = d - timedelta(days=d.weekday())
        if lundi not in vus:
            vus.append(lundi)
    res = []
    for lundi in vus:
        dimanche = lundi + timedelta(days=6)
        annee, num, _ = lundi.isocalendar()
        res.append({"cle": f"{annee}-S{num:02d}", "debut": lundi.isoformat(), "fin": dimanche.isoformat(),
                    "titre": f"Semaine {num} · du {jour_mois(lundi)} au {jour_mois(dimanche)} {dimanche.year}",
                    "court": f"S{num} · {lundi.day:02d}/{lundi.month:02d}"})
    return res


def mois_couverts(dn):
    res = []
    for j in dn.dates:
        cle = j[:7]
        if any(m["cle"] == cle for m in res):
            continue
        a, m = int(cle[:4]), int(cle[5:])
        premier = date(a, m, 1)
        dernier = (date(a + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
        res.append({"cle": cle, "debut": premier.isoformat(), "fin": dernier.isoformat(),
                    "titre": f"{MOIS_FR[m - 1].capitalize()} {a}", "court": f"{MOIS_FR[m - 1][:4]}. {a}"})
    return res


def page_periode(dn, periode, type_periode, toutes):
    """Une page de classement figé (semaine ou mois), avec un onglet par pays."""
    dossier = "semaine" if type_periode == "semaine" else "mois"
    chemin = os.path.join(DOSSIER_SITE, dossier, periode["cle"] + ".html")
    dernier = dn.dates[-1]
    complet = dernier > periode["fin"]
    fin_sorties = (date.fromisoformat(periode["fin"]) + timedelta(days=9)).isoformat()
    definitif = dernier > fin_sorties
    if definitif and os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            if 'data-statut="definitif"' in f.read():
                return False
    nom_periode = "de la semaine" if type_periode == "semaine" else "du mois"
    if complet:
        statut = '<span class="statut fini">Classement définitif</span>'
    else:
        statut = f'<span class="statut encours">En cours · mis à jour le {date_fr(dernier)}</span>'
    panneaux = []
    total_fr = None
    for numero, (code, nom_long, nom) in enumerate(PAYS):
        ids = dn.candidats_periode(code, periode["debut"], periode["fin"])
        lignes = [dn.ligne_periode(v, periode["debut"], periode["fin"]) for v in ids]
        lignes.sort(key=lambda l: (l["gain_periode"] is not None, l["gain_periode"] or 0, l["vues"] or 0), reverse=True)
        for n, l in enumerate(lignes, start=1):
            l["rang"] = n
        if code == "FR":
            total_fr = sum(max(0, l["gain_periode"]) for l in lignes if l["gain_periode"] is not None)
        sorties = [dict(l) for l in lignes if periode["debut"] <= l["publiee"][:10] <= periode["fin"] and l["j7"]]
        sorties.sort(key=lambda l: l["j7"][0], reverse=True)
        for n, l in enumerate(sorties, start=1):
            l["rang"] = n
        attente = sum(1 for l in sorties if not l["j7"][2])
        note_sorties = (f'{attente} vidéo{"s" if attente > 1 else ""} n’{"ont" if attente > 1 else "a"} pas encore 7 jours : '
                        f'leur chiffre est provisoire (indiqué "à J+n"). Classement des sorties définitif le {date_fr(fin_sorties)}.') if attente else "Toutes les vidéos ont passé leurs 7 premiers jours : ce classement est définitif."
        langue = "français" if code == "FR" else LANGUE_PAR_PAYS[code]["nom"]
        podium = [l for l in lignes if l["rubrique"] != "Bande-annonce (exclue)"][:3]
        panneaux.append(f"""<section data-panneau="{code}"{"" if numero == 0 else " hidden"}>
<section class="bloc-titre"><h2>Les podiums {nom_periode} · {DRAPEAUX[code]} {html.escape(nom)}</h2><p>Un podium par format : les vidéos en {langue} qui ont gagné le plus de vues du {date_fr(periode["debut"])} au {date_fr(periode["fin"])}</p></section>
{podiums_formats([l for l in lignes if l["rubrique"] != "Bande-annonce (exclue)"], "gain_periode", "periode_estime", "vues sur la période")}
<section class="bloc-titre"><h2>Le podium global {nom_periode}</h2><p>Les 3 vidéos en {langue}, tous formats confondus</p></section>
{bloc_podium(podium, "gain_periode", "periode_estime", "vues sur la période")}
<section class="rapport-carte">
<div class="rc-entete"><div><h3>Le classement {nom_periode}</h3><p>Vues gagnées pendant la période. Choisis une rubrique ou un format</p></div></div>
{liste(lignes, filtrable=True, visibles=50, mode="periode") if lignes else '<p class="vide-bloc">Pas encore de vidéos pour ce pays.</p>'}
</section>
<section class="rapport-carte">
<div class="rc-entete"><div><h3>Les meilleures sorties {nom_periode}</h3><p>Seulement les vidéos <b>sorties {nom_periode}</b>, comparées à âge égal : leurs vues 7 jours après la sortie</p></div></div>
<p class="doux petit">{note_sorties}</p>
{liste(sorties, filtrable=True, visibles=20, mode="sortie") if sorties else '<p class="vide-bloc">Aucune sortie de cette période n’a été repérée assez tôt pour connaître ses 7 premiers jours.</p>'}
</section>
</section>""")
    autres = "".join(
        f'<a class="puce{" actif" if p["cle"] == periode["cle"] else ""}" href="{p["cle"]}.html">{html.escape(p["court"])}</a>' for p in reversed(toutes))
    aide = f"""<details class="aide"><summary>Comment marche ce classement ?</summary>
<p><b>Un classement figé</b> : il couvre une période fixe ({"du lundi au dimanche" if type_periode == "semaine" else "du 1er au dernier jour du mois"}).
Pendant la période, il est "en cours" et bouge chaque jour. Une fois la période finie, il devient définitif et ne change plus : on peut le citer et le partager.</p>
<p><b>Vues gagnées sur la période</b> : la différence entre le dernier relevé de la période et le relevé juste avant.
Pour une vidéo sortie pendant la période, ce sont toutes ses vues. Le signe ≈ veut dire "estimé" (pas de relevé avant la période).</p>
<p><b>Les meilleures sorties</b> : seules les vidéos sorties pendant la période, comparées sur leurs 7 premiers jours.
C'est le classement le plus juste pour dire "la meilleure vidéo de la {"semaine" if type_periode == "semaine" else "période"}".</p>
</details>"""
    corps = bandeau(f"Classement {nom_periode}", html.escape(periode["titre"]),
                    f'{statut} Les vidéos qui ont gagné le plus de vues pendant la période, pays par pays.',
                    chiffre_bandeau(court(total_fr) if total_fr else "-", "vues gagnées en France", "pendant la période") if total_fr else "",
                    f'<div class="puces">{autres}</div>')
    corps += f"""
{onglets_pays("onglets-page")}
{"".join(panneaux)}
{aide}"""
    contenu = gabarit(f"VyouPulse - {periode['titre']}", corps, "../", dossier, dernier)
    if definitif:
        contenu = contenu.replace("<main>", '<main data-statut="definitif">', 1)
    ecrire(f"{dossier}/{periode['cle']}.html", contenu)
    return True


def pages_periodes(dn):
    for type_periode, liste_p in (("semaine", semaines(dn)), ("mois", mois_couverts(dn))):
        dossier = "semaine" if type_periode == "semaine" else "mois"
        # les périodes plus anciennes, déjà figées, restent dans la liste
        existants = [os.path.basename(f)[:-5] for f in glob.glob(os.path.join(DOSSIER_SITE, dossier, "*.html"))
                     if not f.endswith("index.html")]
        connus = {p["cle"] for p in liste_p}
        anciens = [{"cle": c, "court": c, "titre": c} for c in sorted(existants) if c not in connus]
        toutes = anciens + liste_p
        for p in liste_p:
            page_periode(dn, p, type_periode, toutes)
        # index = la période la plus récente
        dernier = os.path.join(DOSSIER_SITE, dossier, liste_p[-1]["cle"] + ".html")
        with open(dernier, encoding="utf-8") as f:
            contenu = f.read()
        contenu = re.sub(r'href="(\d{4}-(?:S\d{2}|\d{2}))\.html"', r'href="\1.html"', contenu)
        ecrire(f"{dossier}/index.html", contenu)


def page_reseaux(d):
    """La page TikTok et Instagram : l'état de chaque plateforme, les comptes suivis
    et, dès que les clés sont là, le classement des vidéos qui gagnent le plus de vues."""
    etats = {e["plateforme"]: e for e in lire_csv(os.path.join(DOSSIER, "data", "reseaux_etat.csv"))}
    comptes = lire_csv(os.path.join(DOSSIER, "data", "comptes_reseaux.csv"))
    releves = []
    for chemin in sorted(glob.glob(os.path.join(DOSSIER, "data", "reseaux", "*.csv"))):
        releves.extend(lire_csv(chemin))
    # vues de chaque vidéo, jour par jour
    histoire = {}
    infos = {}
    for r in releves:
        cle = (r["plateforme"], r["video_id"])
        try:
            histoire.setdefault(cle, {})[r["date"]] = int(r["vues"])
        except (ValueError, KeyError):
            continue
        infos[cle] = r
    panneaux = []
    total_comptes = 0
    for numero, plateforme in enumerate(["TikTok", "Instagram"]):
        e = etats.get(plateforme, {})
        etat = e.get("etat") or "en attente d'accès"
        liste_comptes = [c for c in comptes if c.get("plateforme", "").strip().lower() == plateforme.lower()]
        total_comptes += len(liste_comptes)
        lignes = []
        for (pf, vid), jours in histoire.items():
            if pf != plateforme or not jours:
                continue
            dernier_jour = max(jours)
            vues = jours[dernier_jour]
            avant = [j for j in jours if j < dernier_jour]
            veille = max(avant) if avant else None
            gain_24 = vues - jours[veille] if veille else None
            limite = (date.fromisoformat(dernier_jour) - timedelta(days=7)).isoformat()
            anciens = [j for j in jours if limite <= j < dernier_jour]
            info = infos[(pf, vid)]
            if anciens:
                gain_7, estime = vues - jours[min(anciens)], False
            elif info.get("publiee_le", "") >= limite:
                gain_7, estime = vues, True
            else:
                gain_7, estime = None, False
            lignes.append({"info": info, "vues": vues, "gain_24": gain_24, "gain_7": gain_7, "estime": estime})
        lignes.sort(key=lambda l: (l["gain_7"] is not None, l["gain_7"] or 0, l["vues"]), reverse=True)
        maxi = max((l["gain_7"] or 0 for l in lignes[:20]), default=0) or 1
        rangs = []
        for i, l in enumerate(lignes[:20], start=1):
            info = l["info"]
            valeur = ("≈" if l["estime"] else "") + (signe(l["gain_7"]) if l["gain_7"] is not None else court(l["vues"]))
            sous = (signe(l["gain_24"]) + " en 24 h · " if l["gain_24"] is not None else "") + court(l["vues"]) + " au total"
            texte = html.escape(info.get("texte") or "(sans texte)")
            rangs.append(f"""<li class="rt-ligne rs-ligne"><span class="rt-rang">{i}</span>
<span class="rt-texte"><a class="rt-titre" href="{html.escape(info.get("lien", ""))}" target="_blank" rel="noopener">{texte}</a>
<span class="rt-meta">@{html.escape(info.get("identifiant", ""))} · publiée le {date_fr(info.get("publiee_le", ""))} · {sous}</span>
<span class="rt-barre"><span style="width:{max(2, int(100 * max(0, l["gain_7"] or 0) / maxi))}%"></span></span></span>
<span class="rt-valeur">{valeur}<small class="rt-sous">en 7 jours</small></span></li>""")
        if rangs:
            classement = f'<ol class="rt-liste">{"".join(rangs)}</ol>'
        elif etat == "en attente d'accès":
            classement = (f'<p class="vide-bloc">En attente des clés {plateforme}. Le programme est prêt : dès que les clés seront dans le coffre-fort de GitHub, '
                          "le premier relevé remplira ce classement le lendemain matin. Les vues gagnées apparaissent à partir du 2e relevé.</p>")
        elif etat == "erreur":
            classement = f'<p class="vide-bloc">Le dernier relevé {plateforme} a échoué : {html.escape(e.get("detail", ""))}</p>'
        else:
            classement = f'<p class="vide-bloc">Pas encore de vidéos {plateforme} relevées.</p>'
        lignes_comptes = "".join(
            f'<tr><td>{html.escape(c.get("nom", ""))}</td><td>@{html.escape(c.get("identifiant", "").lstrip("@"))}</td><td>{html.escape(c.get("pays", ""))}</td>'
            f'<td>{html.escape(c.get("rubrique", ""))}</td><td class="n">{court(int(c["abonnes"])) if (c.get("abonnes") or "").isdigit() else "-"}</td>'
            f'<td>{html.escape(c.get("statut") or "en attente d\u2019accès")}</td></tr>' for c in liste_comptes)
        tableau_comptes = ('<div class="tableau-defile"><table class="stat-table"><thead><tr><th>Nom</th><th>Compte</th><th>Pays</th><th>Rubrique</th>'
                           f'<th class="n">Abonnés</th><th>Statut</th></tr></thead><tbody>{lignes_comptes}</tbody></table></div>') if liste_comptes else \
            f'<p class="vide-bloc">Aucun compte {plateforme} dans la liste pour l\u2019instant.</p>'
        classe_etat = "fini" if etat == "actif" else "encours"
        panneaux.append(f"""<section data-panneau="{plateforme}"{"" if numero == 0 else " hidden"}>
<section class="kpis kpis-3">
{kpi(f'<span class="statut {classe_etat}">{html.escape(etat)}</span>', "État du relevé", f'<span class="kpi-delta neutre">{html.escape(e.get("detail") or "les clés ne sont pas encore dans le coffre-fort de GitHub")}</span>')}
{kpi(str(len(liste_comptes)), "Comptes suivis", '<span class="kpi-delta neutre">liste : data/comptes_reseaux.csv</span>')}
{kpi(str(len(lignes)) if lignes else "-", "Vidéos relevées", f'<span class="kpi-delta neutre">{"dernier relevé le " + date_fr(e["maj_le"]) if e.get("maj_le") else "aucun relevé"}</span>')}
</section>
<section class="rapport-carte"><div class="rc-entete"><div><h3>Les vidéos {plateforme} qui gagnent le plus de vues</h3><p>Vues gagnées sur 7 jours, puis en 24 h</p></div></div>{classement}</section>
<section class="rapport-carte"><div class="rc-entete"><div><h3>Les comptes {plateforme} suivis</h3><p>La liste se remplit dans le fichier data/comptes_reseaux.csv</p></div></div>{tableau_comptes}</section>
</section>""")
    onglets = '<div class="puces onglets-page" data-onglets>' + "".join(
        f'<button type="button" class="puce{" actif" if n == 0 else ""}" data-onglet="{p}">{p}</button>' for n, p in enumerate(["TikTok", "Instagram"])) + "</div>"
    corps = bandeau("TikTok & Instagram", "Les tendances au-delà de YouTube",
                    "Le relevé TikTok et Instagram est prêt et attend ses clés. Dès qu'elles seront dans le coffre-fort de GitHub, "
                    "les vidéos des comptes suivis seront relevées chaque matin et classées par vues gagnées, comme pour YouTube.",
                    chiffre_bandeau(str(total_comptes), "comptes suivis", "TikTok et Instagram"))
    corps += f"""
{onglets}
{"".join(panneaux)}
<details class="aide"><summary>Comment ajouter des comptes et les clés ?</summary>
<p><b>Les comptes</b> : sur GitHub, ouvre le fichier <b>data/comptes_reseaux.csv</b> et ajoute une ligne par compte :
<code>plateforme,nom,identifiant,pays,rubrique</code>, par exemple <code>Instagram,Squeezie,squeezie,FR,Humour et divertissement</code>.
Les colonnes statut, abonnes et verifie_le se remplissent toutes seules.</p>
<p><b>Les clés</b> : dans GitHub, Settings, puis Secrets and variables, puis Actions. Instagram : <code>INSTAGRAM_TOKEN</code> et <code>INSTAGRAM_USER_ID</code>.
TikTok : <code>TIKTOK_CLIENT_KEY</code> et <code>TIKTOK_CLIENT_SECRET</code>.</p>
<p><b>Limites connues</b> : Instagram ne donne les chiffres que des comptes professionnels (Créateur ou Entreprise), et ses vues comptent aussi la publicité.
TikTok prévient que ses chiffres peuvent avoir plusieurs jours de retard.</p>
</details>"""
    ecrire("reseaux.html", gabarit("VyouPulse - TikTok & Instagram", corps, "", "reseaux", d))


def fiche_analyse(f):
    """Une fiche d'analyse Gemini, lisible et prête à servir de base pour une vidéo."""
    marche = f.get("cas") == "marche"
    lien = lien_video(f["video_id"])
    badge = '<span class="an-badge an-oui">Ça marche</span>' if marche else '<span class="an-badge an-non">Ça marche moins bien</span>'
    if marche:
        chiffre = f'{signe(f["gain_semaine"])} vues en 7 jours' if f.get("gain_semaine") is not None else f'{court(f.get("vues") or 0)} vues'
        chiffre += f' · n°{f["rang"]} en France' if f.get("rang") else ""
    else:
        chiffre = f'{court(f.get("vues") or 0)} vues · {str(round(f["mult"], 2)).replace(".", ",")} fois la moyenne de sa chaîne' if f.get("mult") is not None else ""
    duree_txt = ""
    if f.get("duree_s"):
        dsec = int(f["duree_s"])
        h, m = divmod(dsec // 60, 60)
        duree_txt = f'<div class="an-duree">Durée : {f"{h} h {m:02d} min" if h else f"{m} min {dsec % 60:02d} s"}'
        duree_txt += f' · <b>{html.escape(f["vue"])}</b>' if f.get("vue") else ""
        duree_txt += "</div>"
    entete = f"""<div class="an-entete"><a href="{lien}" target="_blank" rel="noopener"><img src="{miniature(f["video_id"])}" alt="" loading="lazy" width="200" height="112"></a>
<div>{badge}<a class="an-titre" href="{lien}" target="_blank" rel="noopener">{html.escape(f.get("titre", ""))}</a>
<div class="doux petit">{html.escape(f.get("chaine", ""))} · {html.escape(f.get("rubrique", ""))} · {html.escape(f.get("format", ""))}</div>
<div class="an-chiffre">{chiffre}</div>{duree_txt}</div></div>"""
    if f.get("erreur"):
        return f'<article class="rapport-carte an-fiche">{entete}<p class="vide-bloc">Analyse impossible : {html.escape(f["erreur"])}</p></article>'
    def bloc(titre, cle):
        return f'<div class="an-bloc"><h4>{titre}</h4><p>{html.escape(str(f.get(cle)))}</p></div>' if f.get(cle) else ""
    lecons = f.get("a_retenir") or []
    if isinstance(lecons, str):
        lecons = [lecons]
    lecons_html = "".join(f"<li>{html.escape(str(x))}</li>" for x in lecons)
    incertitudes = f'<p class="doux petit">À vérifier : {html.escape(str(f["incertitudes"]))}</p>' if f.get("incertitudes") else ""
    tranches = f.get("tranches") or []
    def ms(x):
        h, reste = divmod(int(x), 3600)
        return f"{h} h {reste // 60:02d}" if h else f"{reste // 60} min"
    tranches_html = ("".join(
        f'<div class="an-tranche"><h4>{ms(t["debut"])} à {ms(t["fin"])}</h4><p>{html.escape(str(t.get("resume") or ""))}</p>'
        + (f'<p class="an-plus">+ {html.escape(str(t["ce_qui_marche"]))}</p>' if t.get("ce_qui_marche") else "")
        + (f'<p class="an-moins">− {html.escape(str(t["ce_qui_marche_moins"]))}</p>' if t.get("ce_qui_marche_moins") else "")
        + "</div>" for t in tranches))
    tranches_html = f'<details class="an-script"><summary>L\u2019analyse tranche par tranche ({len(tranches)} tranches de 10 minutes)</summary><div class="an-tranches">{tranches_html}</div></details>' if tranches else ""
    lecons_bloc = f'<div class="an-lecons"><h4>À retenir</h4><ul>{lecons_html}</ul></div>' if lecons_html else ""
    script = f'<details class="an-script"><summary>Texte de 60 secondes pour une vidéo VyouPulse</summary><p>{html.escape(str(f["script_60s"]))}</p></details>' if f.get("script_60s") else ""
    return f"""<article class="rapport-carte an-fiche">{entete}
{f'<p class="an-partielle">⚠ {html.escape(f["partielle"])}</p>' if f.get("partielle") else ""}
<p class="an-resume">{html.escape(str(f.get("resume") or ""))}</p>
<div class="an-explication"><h4>{"Pourquoi ça marche" if marche else "Pourquoi ça marche moins bien"}</h4><p>{html.escape(str(f.get("explication") or "-"))}</p></div>
<div class="an-grille">{bloc("Les 5 premières secondes", "accroche")}{bloc("Format et rythme", "format_rythme")}{bloc("Sujet et émotion", "sujet_emotion")}{bloc("Titre et promesse", "titre_promesse")}</div>
{lecons_bloc}
{script}
{tranches_html}
{incertitudes}
<p class="doux petit">Analyse générée par l'IA Gemini ({html.escape(f.get("modele", ""))}) le {date_fr(f.get("date", ""))}. À relire avant publication : une IA peut se tromper.</p>
</article>"""


def page_analyses(d):
    dossier = os.path.join(DOSSIER, "data", "analyses")
    etat = {}
    if os.path.exists(os.path.join(dossier, "etat.json")):
        with open(os.path.join(dossier, "etat.json"), encoding="utf-8") as f:
            etat = json.load(f)
    jours = sorted(glob.glob(os.path.join(dossier, "????-??-??.json")), reverse=True)
    sections = []
    for n, chemin in enumerate(jours[:7]):
        with open(chemin, encoding="utf-8") as f:
            contenu = json.load(f)
        fiches = contenu.get("fiches", [])
        marchent = [x for x in fiches if x.get("cas") == "marche"]
        marchent_pas = [x for x in fiches if x.get("cas") != "marche"]
        corps_jour = ""
        if marchent:
            corps_jour += '<section class="bloc-titre"><h2>Les vidéos qui marchent</h2><p>Le podium France du jour, analysé</p></section>' + "".join(fiche_analyse(x) for x in marchent)
        if marchent_pas:
            corps_jour += ('<section class="bloc-titre"><h2>Les vidéos qui marchent moins bien</h2><p>Des vidéos qui font beaucoup moins de vues que la moyenne de leur chaîne, '
                           'en ligne depuis au moins 3 jours</p></section>' + "".join(fiche_analyse(x) for x in marchent_pas))
        if n == 0:
            sections.append(corps_jour)
        else:
            sections.append(f'<details class="aide"><summary>Analyses du {date_fr(contenu.get("date", ""))}</summary>{corps_jour}</details>')
    if not jours:
        if not etat or etat.get("etat") == "en attente de la clé":
            sections.append('<p class="vide-bloc">En attente de la clé Gemini. Le programme est prêt : dès que la clé GEMINI_API_KEY sera dans le coffre-fort de GitHub, '
                            "les 3 vidéos qui marchent et les 3 qui marchent moins bien seront analysées chaque matin, et les fiches apparaîtront ici.</p>")
        else:
            sections.append(f'<p class="vide-bloc">Pas encore d’analyse : {html.escape(etat.get("detail", ""))}</p>')
    classe = "fini" if etat.get("etat") == "actif" else "encours"
    corps = bandeau("Analyses · " + date_fr(d), "Pourquoi ça marche, pourquoi ça ne marche pas",
                    "Chaque matin, l'IA Gemini regarde les vidéos du podium France et des vidéos qui déçoivent, puis rédige une fiche : l'accroche, le rythme, "
                    "le sujet, la promesse du titre, les leçons à retenir et un texte de 60 secondes pour une vidéo VyouPulse.",
                    f'<span class="statut {classe}">{html.escape(etat.get("etat") or "en attente de la clé")}</span><div class="ph-detail">{html.escape(etat.get("detail") or "")}</div>')
    corps += "".join(sections)
    ecrire("analyses.html", gabarit("VyouPulse - Analyses", corps, "", "analyses", d))


def page_chaines_suivies(d):
    """La page de contrôle des chaînes incontournables : on y voit si chaque chaîne a bien été
    retrouvée, si elle publie encore, et quand elle a sorti sa dernière vidéo."""
    chaines = lire_csv(os.path.join(DOSSIER, "data", "chaines_suivies.csv"))
    if not chaines:
        return
    def ordre(c):
        st = c.get("statut", "")
        return (0 if st == "active" else 1 if st.startswith("inactive") else 2, c.get("nom", ""))
    lignes = []
    for c in sorted(chaines, key=ordre):
        st = c.get("statut") or "en attente"
        classe = "fini" if st == "active" else "encours"
        trouvee = (f'<a href="https://www.youtube.com/channel/{html.escape(c["chaine_id"])}" target="_blank" rel="noopener">{html.escape(c.get("titre_youtube") or c["chaine_id"])}</a>'
                   if c.get("chaine_id") else '<span class="doux">pas encore retrouvée</span>')
        try:
            abonnes = court(int(c.get("abonnes") or ""))
        except ValueError:
            abonnes = "-"
        lignes.append(f'<tr><td>{html.escape(c.get("nom", ""))}</td><td>{trouvee}</td><td class="n">{abonnes}</td>'
                      f'<td class="n">{date_fr(c.get("derniere_video", ""))}</td><td><span class="statut {classe}">{html.escape(st)}</span></td></tr>')
    actives = sum(1 for c in chaines if c.get("statut") == "active")
    corps = f"""<h1>Chaînes suivies</h1>
<p class="doux">{len(chaines)} chaînes incontournables, dont {actives} actives. Le programme regarde chaque jour leurs dernières vidéos :
une chaîne qui publie rarement est repérée dès le lendemain de sa sortie. Les autres vidéos viennent des listes "populaires" de YouTube.</p>
<details class="aide"><summary>Comment ajouter ou retirer une chaîne ?</summary>
<p>Sur GitHub, ouvre le fichier <b>data/chaines_suivies.csv</b> et ajoute une ligne avec le nom de la chaîne et le pays (par exemple <code>Squeezie,FR</code>).
Le programme la retrouve tout seul le lendemain. Si la chaîne trouvée n'est pas la bonne, colle son identifiant (il commence par UC) dans la colonne chaine_id.</p>
<p>Une chaîne "inactive" (aucune vidéo depuis plus de 90 jours) ne fausse pas le classement : elle n'apporte simplement aucune vidéo. On peut la garder pour ne pas rater son retour.</p>
</details>
<div class="tableau-defile"><table class="stat-table"><thead><tr><th>Nom demandé</th><th>Chaîne trouvée sur YouTube</th><th class="n">Abonnés</th><th class="n">Dernière vidéo</th><th>Statut</th></tr></thead>
<tbody>{"".join(lignes)}</tbody></table></div>"""
    ecrire("chaines-suivies.html", gabarit("VyouPulse - Chaînes suivies", corps, "", "chaines", d))


def page_accelerations(dn, d):
    panneaux = []
    total = 0
    for numero, (code, nom_long, nom) in enumerate(PAYS):
        acc = accelerations(dn, d, [code], 20)
        total += len(accelerations(dn, d, [code], 999))
        moitie = (len(acc) + 1) // 2
        vide = f"Aucune vidéo ne dépasse {SEUIL_ACCELERATION} fois la moyenne de sa chaîne ce jour-là."
        contenu = (f'<div class="duo"><div class="rapport-carte">{bloc_pepites(dn, acc[:moitie])}</div><div class="rapport-carte">{bloc_pepites(dn, acc[moitie:])}</div></div>'
                   if len(acc) > 1 else f'<div class="rapport-carte">{bloc_pepites(dn, acc, vide)}</div>')
        panneaux.append(f"""<section data-panneau="{code}"{"" if numero == 0 else " hidden"}>
<section class="bloc-titre"><h2>{DRAPEAUX[code]} {html.escape(nom)}</h2><p>Les vidéos qui écrasent la moyenne habituelle de leur chaîne, de la plus forte à la moins forte</p></section>
{contenu}
<p class="tdb-suite"><a class="rc-lien" href="pays/{code}.html#classement">Voir le classement complet {html.escape(nom_long)} →</a></p>
</section>""")
    corps = bandeau(f"Accélérations · {date_fr(d)}", "Les pépites du jour",
                    f"Les vidéos qui font au moins {SEUIL_ACCELERATION} fois la moyenne de vues de leur chaîne. C'est souvent là qu'un petit créateur perce.",
                    chiffre_bandeau(str(total), "vidéos accélèrent", "dans les 5 pays"))
    corps += f"""
{onglets_pays("onglets-page")}
{"".join(panneaux)}
<p class="doux petit">"×N" compare les vues de la vidéo à la moyenne de sa chaîne (vues totales divisées par le nombre de vidéos) : c'est une estimation. La barre est en échelle logarithmique : ×1, ×10, ×100, ×1000.</p>"""
    ecrire("accelerations.html", gabarit("VyouPulse - Accélérations", corps, "", "accelerations", d))


def pages_archives(dn):
    """Fabrique les archives des 2 derniers jours (et des jours qui n'en ont pas encore).
    Les archives plus anciennes, déjà fabriquées, ne sont plus touchées."""
    dossier = os.path.join(DOSSIER_SITE, "archives")
    existants = {n for n in os.listdir(dossier)} if os.path.isdir(dossier) else set()
    for d in dn.dates:
        if d in dn.dates[-2:] or d not in existants:
            racine = "../../"
            page_accueil(dn, d, racine, f"archives/{d}/index.html", f"Archives du {date_fr(d)}", archive=True)
            for code, _, _ in PAYS:
                page_pays(dn, d, code, racine, f"archives/{d}/{code}.html", archive=True)
    toutes = sorted({n for n in os.listdir(dossier) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", n)} | set(dn.dates), reverse=True)
    blocs = []
    for d in toutes:
        liens = "".join(f'<a class="puce" href="{d}/{c}.html">{DRAPEAUX[c]} {n}</a>' for c, _, n in PAYS)
        blocs.append(f'<div class="rapport-carte jour-carte"><a class="jour-titre" href="{d}/index.html">{date_fr(d)} →</a><p class="doux petit">Le rapport du jour, puis le classement de chaque pays</p><div class="puces">{liens}</div></div>')
    corps = bandeau("Archives", "Chaque jour relevé, gardé", "Le rapport et le classement de chaque pays, tels qu'ils étaient ce jour-là. Rien n'est effacé.",
                    chiffre_bandeau(str(len(toutes)), f"jour{'s' if len(toutes) > 1 else ''} archivé{'s' if len(toutes) > 1 else ''}"))
    corps += '<div class="jours">' + "".join(blocs) + "</div>"
    ecrire("archives/index.html", gabarit("VyouPulse - Archives", corps, "../", "archives", dn.dates[-1]))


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
    page_flops(dn, d)
    page_tableau_de_bord(dn, d)
    pages_periodes(dn)
    page_chaines_suivies(d)
    page_reseaux(d)
    page_analyses(d)
    pages_archives(dn)
    print(f"Site fabriqué pour le {d} : {len(PAYS)} pays, {len(dn.dates)} jour(s) d'archives")


if __name__ == "__main__":
    main()
