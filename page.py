"""
Baromètre YouTube - fabrication de la page web

Ce programme lit les chiffres rangés dans data/ et fabrique une page web lisible
(docs/index.html) : un vrai tableau avec les titres, les chaînes, les vues
et un lien vers chaque vidéo. GitHub Pages publie ensuite cette page sur internet.
"""

import csv
import html
import os
from datetime import date, timedelta

DOSSIER = os.path.dirname(os.path.abspath(__file__))
FICHIER_SUIVI = os.path.join(DOSSIER, "data", "suivi.csv")
FICHIER_VUES = os.path.join(DOSSIER, "data", "vues.csv")
FICHIER_PAGE = os.path.join(DOSSIER, "docs", "index.html")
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


def main():
    suivi = {l["video_id"]: l for l in lire_csv(FICHIER_SUIVI)}
    releves = lire_csv(FICHIER_VUES)
    if not releves:
        print("Pas encore de chiffres, pas de page.")
        return

    # historique[video][date] = vues
    historique = {}
    for l in releves:
        historique.setdefault(l["video_id"], {})[l["date"]] = int(l["vues"])
    jours = sorted({l["date"] for l in releves})
    dernier_jour = jours[-1]
    veille = (date.fromisoformat(dernier_jour) - timedelta(days=1)).isoformat()
    debut_semaine = (date.fromisoformat(dernier_jour) - timedelta(days=JOURS_SEMAINE)).isoformat()
    semaine_complete = jours[0] <= debut_semaine

    toutes = []
    for video_id, par_jour in historique.items():
        if dernier_jour not in par_jour:
            continue
        vues = par_jour[dernier_jour]
        gain_jour = vues - par_jour[veille] if veille in par_jour else None
        # gain sur 7 jours : depuis le premier relevé de la fenêtre
        dates_fenetre = [d for d in sorted(par_jour) if d >= debut_semaine and d < dernier_jour]
        gain_semaine = vues - par_jour[dates_fenetre[0]] if dates_fenetre else None
        partiel = bool(dates_fenetre) and dates_fenetre[0] > debut_semaine
        info = suivi.get(video_id, {})
        toutes.append({
            "id": video_id,
            "titre": info.get("titre", video_id),
            "chaine": info.get("chaine", ""),
            "chaine_id": info.get("chaine_id", ""),
            "publiee": info.get("publiee_le", ""),
            "vues": vues,
            "gain_jour": gain_jour,
            "gain_semaine": gain_semaine,
            "partiel": partiel,
            "pays": (info.get("pays_listes") or "FR").split(),
            "francophone": info.get("francophone", ""),
            "langue": (info.get("langue") or "").lower(),
            "pays_chaine": (info.get("pays_chaine") or "").upper(),
            "rubrique": rubrique_de(info.get("categorie_yt", ""), info.get("titre", ""), info.get("chaine", "")),
        })

    if semaine_complete:
        message = "Le classement couvre une semaine complète."
    else:
        manque = (date.fromisoformat(jours[0]) + timedelta(days=JOURS_SEMAINE) - date.fromisoformat(dernier_jour)).days
        message = (f"Le suivi a commencé le {date_fr(jours[0])}. "
                   f"Encore {manque} jour{'s' if manque > 1 else ''} avant le premier vrai Top 10 de la semaine.")

    boutons = []
    sections = []
    for numero, (code, nom, etiquette) in enumerate(PAYS):
        lignes = [l for l in toutes if code in l["pays"]]
        gardees = [l for l in lignes if dans_la_langue(l, code)]
        ecartees = len(lignes) - len(gardees)
        lignes = gardees
        if any(l["gain_semaine"] is not None for l in lignes):
            lignes.sort(key=lambda l: (l["gain_semaine"] is not None, l["gain_semaine"] or 0), reverse=True)
            critere = "vues gagnées sur les 7 derniers jours"
        else:
            lignes.sort(key=lambda l: l["vues"], reverse=True)
            critere = "vues totales (les vues gagnées apparaîtront dès demain)"
        if code == "FR":
            titre_section = "Vidéos francophones populaires en France"
            detail = f"{len(lignes)} vidéos ({ecartees} non francophones écartées)"
        else:
            langue_nom = LANGUE_PAR_PAYS[code]["nom"]
            titre_section = f"Vidéos en {langue_nom} populaires {nom}"
            detail = f"{len(lignes)} vidéos ({ecartees} dans d'autres langues écartées)"

        rangées = []
        for rang, l in enumerate(lignes, start=1):
            lien_video = f"https://www.youtube.com/watch?v={html.escape(l['id'])}"
            lien_chaine = f"https://www.youtube.com/channel/{html.escape(l['chaine_id'])}" if l["chaine_id"] else lien_video
            semaine = nombre(l["gain_semaine"]) + (" *" if l["partiel"] else "")
            classe = ' class="top"' if rang <= 10 else ""
            rangées.append(
                f"<tr{classe}>"
                f"<td class=\"rang\">{rang}</td>"
                f"<td><a href=\"{lien_video}\" target=\"_blank\" rel=\"noopener\">{html.escape(l['titre'])}</a></td>"
                f"<td><a href=\"{lien_chaine}\" target=\"_blank\" rel=\"noopener\">{html.escape(l['chaine'])}</a></td>"
                f"<td><span class=\"rubrique\">{html.escape(l['rubrique'])}</span></td>"
                f"<td>{date_fr(l['publiee'])}</td>"
                f"<td class=\"n\">{nombre(l['vues'])}</td>"
                f"<td class=\"n\">{nombre(l['gain_jour'])}</td>"
                f"<td class=\"n\">{semaine}</td>"
                "</tr>"
            )
        if not rangées:
            rangées.append('<tr><td colspan="8" class="vide">Pas encore de vidéos pour ce pays : elles arriveront au prochain relevé.</td></tr>')
        actif = numero == 0
        boutons.append(
            f'<button type="button" class="onglet" data-pays="{code}" aria-selected="{"true" if actif else "false"}">{html.escape(etiquette)}</button>')
        sections.append(f"""<section id="pays-{code}" class="pays"{"" if actif else " hidden"}>
<p class="sous">{titre_section} · {detail} · classées par {critere}</p>
<div class="tableau">
<table>
<thead><tr><th>#</th><th>Vidéo</th><th>Chaîne</th><th>Rubrique</th><th>Mise en ligne</th><th class="n">Vues totales</th><th class="n">Gagnées en 1 jour</th><th class="n">Gagnées en 7 jours</th></tr></thead>
<tbody>
{chr(10).join(rangées)}
</tbody>
</table>
</div>
</section>""")

    page = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Cache-Control" content="no-cache">
<title>Baromètre YouTube</title>
<style>
:root {{ --fond:#ffffff; --texte:#1a1a1a; --doux:#666; --ligne:#e5e5e5; --accent:#d4202c; --top:#fff4f4; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --fond:#141414; --texte:#eeeeee; --doux:#9a9a9a; --ligne:#2c2c2c; --accent:#ff5a5f; --top:#2a1717; }}
}}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--fond); color:var(--texte); font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }}
main {{ max-width:1100px; margin:0 auto; padding:24px 16px 48px; }}
h1 {{ margin:0 0 4px; font-size:28px; }}
h1 span {{ color:var(--accent); }}
.sous {{ color:var(--doux); margin:0 0 20px; }}
.info {{ border-left:3px solid var(--accent); padding:8px 12px; margin:0 0 20px; background:var(--top); }}
.tableau {{ overflow-x:auto; }}
table {{ width:100%; border-collapse:collapse; min-width:860px; }}
th, td {{ padding:8px 10px; border-bottom:1px solid var(--ligne); text-align:left; vertical-align:top; }}
th {{ font-size:13px; color:var(--doux); font-weight:600; position:sticky; top:0; background:var(--fond); }}
td.n, th.n {{ text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums; }}
td.rang {{ color:var(--doux); width:40px; }}
tr.top td {{ background:var(--top); }}
tr.top td.rang {{ color:var(--accent); font-weight:700; }}
a {{ color:inherit; text-decoration:none; }}
a:hover {{ text-decoration:underline; }}
.note {{ color:var(--doux); font-size:13px; margin-top:16px; }}
.maj {{ color:var(--doux); margin:0 0 16px; }}
.onglets {{ display:flex; flex-wrap:wrap; gap:8px; margin:0 0 16px; }}
.onglet {{ font:inherit; padding:8px 14px; border-radius:999px; border:1px solid var(--ligne); background:var(--fond); color:var(--texte); cursor:pointer; }}
.onglet[aria-selected="true"] {{ background:var(--accent); border-color:var(--accent); color:#fff; font-weight:600; }}
.rubrique {{ display:inline-block; font-size:12px; padding:2px 8px; border-radius:999px; border:1px solid var(--ligne); white-space:nowrap; }}
td.vide {{ color:var(--doux); text-align:center; padding:24px; }}
</style>
</head>
<body>
<main>
<h1>Baromètre <span>YouTube</span></h1>
<p class="maj">Mis à jour le {date_fr(dernier_jour)}</p>
<nav class="onglets" role="tablist">{"".join(boutons)}</nav>
<p class="info">{message}</p>
{chr(10).join(sections)}
<p class="note">* La vidéo est entrée dans le suivi en cours de semaine : ses vues gagnées ne comptent qu'à partir de ce jour-là.<br>
Données : API YouTube Data. Les 10 premières lignes sont surlignées.</p>
</main>
<script>
(function () {{
  var boutons = document.querySelectorAll(".onglet");
  function montrer(code) {{
    var trouve = false;
    boutons.forEach(function (b) {{ if (b.dataset.pays === code) trouve = true; }});
    if (!trouve) return;
    boutons.forEach(function (b) {{ b.setAttribute("aria-selected", b.dataset.pays === code ? "true" : "false"); }});
    document.querySelectorAll(".pays").forEach(function (s) {{ s.hidden = s.id !== "pays-" + code; }});
  }}
  boutons.forEach(function (b) {{
    b.addEventListener("click", function () {{ montrer(b.dataset.pays); history.replaceState(null, "", "#" + b.dataset.pays); }});
  }});
  if (location.hash) montrer(location.hash.slice(1).toUpperCase());
}})();
</script>
</body>
</html>
"""
    os.makedirs(os.path.dirname(FICHIER_PAGE), exist_ok=True)
    with open(FICHIER_PAGE, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Page fabriquée : {len(toutes)} vidéos, {len(PAYS)} pays")


if __name__ == "__main__":
    main()
