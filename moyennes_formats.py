"""
VyouPulse - la moyenne habituelle de chaque youtubeur, format par format

Pour juger un flop, on compare un Short aux Shorts de la même chaîne, et une vidéo longue
aux vidéos longues de la même chaîne (et non plus à la moyenne de toute la chaîne, qui mélange tout).

Pour chaque chaîne qui a une vidéo "suspecte" (bien en dessous de sa moyenne générale),
on regarde ses 50 dernières vidéos sur YouTube :
- on laisse de côté celles mises en ligne il y a moins de 7 jours (elles n'ont pas fini de grandir)
  et les directs
- on calcule la MÉDIANE des vues de ses Shorts (3 minutes ou moins) et de ses vidéos longues :
  on range les vidéos de la moins vue à la plus vue et on prend celle du milieu. Contrairement à la moyenne,
  un seul énorme succès ne fausse pas le niveau habituel de la chaîne
  (les colonnes s'appellent encore "moy_..." pour ne pas casser les fichiers, mais elles contiennent la médiane)
Le résultat va dans data/chaines_formats.csv. Une chaîne n'est recalculée qu'une fois par semaine.

Coût : 2 points de quota YouTube par chaîne (sur 10 000 par jour).
"""

import csv
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

import page

FICHIER = os.path.join(page.DOSSIER, "data", "chaines_formats.csv")
COLONNES = ["chaine_id", "moy_shorts", "nb_shorts", "moy_longues", "nb_longues", "maj_le", "calcul"]
CALCUL = "mediane"   # les chaînes calculées autrement (ancienne moyenne) sont recalculées
SEUIL_SUSPECT = 0.5          # on regarde les chaînes dont une vidéo fait moins de la moitié de leur moyenne générale
AGE_MIN_VIDEO = 7            # jours : les vidéos plus récentes ne comptent pas dans la moyenne
RAFRAICHIR_APRES = 7         # jours avant de recalculer une chaîne
CHAINES_MAX_PAR_JOUR = 300   # 600 points de quota au plus


def demander(guichet, parametres, cle):
    adresse = f"https://www.googleapis.com/youtube/v3/{guichet}?" + urllib.parse.urlencode(dict(parametres, key=cle))
    try:
        with urllib.request.urlopen(adresse, timeout=30) as reponse:
            return json.load(reponse)
    except urllib.error.HTTPError as erreur:
        # on ne montre jamais l'adresse : elle contient la clé
        raise RuntimeError(f"YouTube a répondu par une erreur {erreur.code} : {erreur.read().decode('utf-8', 'replace')[:200]}")


def secondes(duree):
    import re
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", duree or "")
    if not m or not duree:
        return 0
    j, h, mi, s = (int(x or 0) for x in m.groups())
    return ((j * 24 + h) * 60 + mi) * 60 + s


def mediane(valeurs):
    v = sorted(valeurs)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) // 2


def moyennes_de(chaine_id, cle, aujourdhui):
    playlist = "UU" + chaine_id[2:]   # la liste "toutes les vidéos" d'une chaîne
    rep = demander("playlistItems", {"part": "contentDetails", "playlistId": playlist, "maxResults": 50}, cle)
    limite = (aujourdhui - timedelta(days=AGE_MIN_VIDEO)).isoformat()
    ids = [it["contentDetails"]["videoId"] for it in rep.get("items", [])
           if (it["contentDetails"].get("videoPublishedAt") or "")[:10] <= limite]
    shorts, longues = [], []
    if ids:
        rep = demander("videos", {"part": "statistics,contentDetails,liveStreamingDetails", "id": ",".join(ids)}, cle)
        for v in rep.get("items", []):
            if v.get("liveStreamingDetails"):
                continue
            try:
                vues = int(v.get("statistics", {}).get("viewCount"))
            except (TypeError, ValueError):
                continue
            s = secondes(v.get("contentDetails", {}).get("duration"))
            if 0 < s <= 180:
                shorts.append(vues)
            elif s > 180:
                longues.append(vues)
    return {"chaine_id": chaine_id,
            "moy_shorts": mediane(shorts) if shorts else "", "nb_shorts": len(shorts),
            "moy_longues": mediane(longues) if longues else "", "nb_longues": len(longues),
            "maj_le": aujourdhui.isoformat(), "calcul": CALCUL}


def main():
    cle = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not cle:
        sys.exit("La clé YOUTUBE_API_KEY est introuvable dans le coffre-fort.")
    dn = page.Donnees()
    if not dn.dates:
        return
    d = dn.dates[-1]
    aujourdhui = date.fromisoformat(d)
    # la France d'abord (c'est elle qu'on analyse), puis les autres pays ; dans chaque pays, les plus suspectes d'abord
    suspectes = []
    for code, _, _ in page.PAYS:
        lignes = sorted((l for l in dn.lignes(d, code) if l["mult"] is not None and l["mult"] < SEUIL_SUSPECT and l["chaine_id"]),
                        key=lambda l: l["mult"])
        for l in lignes:
            if l["chaine_id"] not in suspectes:
                suspectes.append(l["chaine_id"])
    connues = {}
    if os.path.exists(FICHIER):
        with open(FICHIER, newline="", encoding="utf-8") as f:
            connues = {r["chaine_id"]: r for r in csv.DictReader(f)}
    a_faire = [c for c in suspectes
               if c not in connues or connues[c].get("calcul") != CALCUL
               or connues[c].get("maj_le", "") < (aujourdhui - timedelta(days=RAFRAICHIR_APRES)).isoformat()]
    a_faire = a_faire[:CHAINES_MAX_PAR_JOUR]
    faites = 0
    for c in a_faire:
        try:
            connues[c] = moyennes_de(c, cle, aujourdhui)
            faites += 1
        except (RuntimeError, urllib.error.URLError, KeyError) as erreur:
            print(f"Chaîne {c} : {erreur}")
    os.makedirs(os.path.dirname(FICHIER), exist_ok=True)
    with open(FICHIER, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLONNES, extrasaction="ignore")
        w.writeheader()
        w.writerows(connues.values())
    print(f"Moyennes par format : {faites} chaînes calculées aujourd'hui, {len(connues)} connues en tout ({len(suspectes)} chaînes suspectes).")


if __name__ == "__main__":
    main()
