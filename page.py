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

    lignes = []
    ecartees = 0
    for video_id, par_jour in historique.items():
        if dernier_jour not in par_jour:
            continue
        if suivi.get(video_id, {}).get("francophone") == "non":
            ecartees += 1
            continue
        vues = par_jour[dernier_jour]
        gain_jour = vues - par_jour[veille] if veille in par_jour else None
        # gain sur 7 jours : depuis le premier relevé de la fenêtre
        dates_fenetre = [d for d in sorted(par_jour) if d >= debut_semaine and d < dernier_jour]
        gain_semaine = vues - par_jour[dates_fenetre[0]] if dates_fenetre else None
        partiel = bool(dates_fenetre) and dates_fenetre[0] > debut_semaine
        info = suivi.get(video_id, {})
        lignes.append({
            "id": video_id,
            "titre": info.get("titre", video_id),
            "chaine": info.get("chaine", ""),
            "chaine_id": info.get("chaine_id", ""),
            "publiee": info.get("publiee_le", ""),
            "vues": vues,
            "gain_jour": gain_jour,
            "gain_semaine": gain_semaine,
            "partiel": partiel,
        })

    # Classement : par vues gagnées sur la semaine s'il y en a, sinon par vues totales
    if any(l["gain_semaine"] is not None for l in lignes):
        lignes.sort(key=lambda l: (l["gain_semaine"] is not None, l["gain_semaine"] or 0), reverse=True)
        critere = "vues gagnées sur les 7 derniers jours"
    else:
        lignes.sort(key=lambda l: l["vues"], reverse=True)
        critere = "vues totales (les vues gagnées apparaîtront dès demain)"

    if semaine_complete:
        message = "Le classement couvre une semaine complète."
    else:
        manque = (date.fromisoformat(jours[0]) + timedelta(days=JOURS_SEMAINE) - date.fromisoformat(dernier_jour)).days
        message = (f"Le suivi a commencé le {date_fr(jours[0])}. "
                   f"Encore {manque} jour{'s' if manque > 1 else ''} avant le premier vrai Top 10 de la semaine.")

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
            f"<td>{date_fr(l['publiee'])}</td>"
            f"<td class=\"n\">{nombre(l['vues'])}</td>"
            f"<td class=\"n\">{nombre(l['gain_jour'])}</td>"
            f"<td class=\"n\">{semaine}</td>"
            "</tr>"
        )

    page = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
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
table {{ width:100%; border-collapse:collapse; min-width:720px; }}
th, td {{ padding:8px 10px; border-bottom:1px solid var(--ligne); text-align:left; vertical-align:top; }}
th {{ font-size:13px; color:var(--doux); font-weight:600; position:sticky; top:0; background:var(--fond); }}
td.n, th.n {{ text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums; }}
td.rang {{ color:var(--doux); width:40px; }}
tr.top td {{ background:var(--top); }}
tr.top td.rang {{ color:var(--accent); font-weight:700; }}
a {{ color:inherit; text-decoration:none; }}
a:hover {{ text-decoration:underline; }}
.note {{ color:var(--doux); font-size:13px; margin-top:16px; }}
</style>
</head>
<body>
<main>
<h1>Baromètre <span>YouTube</span></h1>
<p class="sous">Vidéos francophones populaires en France, mis à jour le {date_fr(dernier_jour)} · {len(lignes)} vidéos suivies ({ecartees} non francophones écartées) · classées par {critere}</p>
<p class="info">{message}</p>
<div class="tableau">
<table>
<thead><tr><th>#</th><th>Vidéo</th><th>Chaîne</th><th>Mise en ligne</th><th class="n">Vues totales</th><th class="n">Gagnées en 1 jour</th><th class="n">Gagnées en 7 jours</th></tr></thead>
<tbody>
{chr(10).join(rangées)}
</tbody>
</table>
</div>
<p class="note">* La vidéo est entrée dans le suivi en cours de semaine : ses vues gagnées ne comptent qu'à partir de ce jour-là.<br>
Données : API YouTube Data. Les 10 premières lignes sont surlignées.</p>
</main>
</body>
</html>
"""
    os.makedirs(os.path.dirname(FICHIER_PAGE), exist_ok=True)
    with open(FICHIER_PAGE, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Page fabriquée : {len(lignes)} vidéos")


if __name__ == "__main__":
    main()
