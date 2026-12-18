"""
Baromètre YouTube - relevé quotidien

Ce programme fait 4 choses, une fois par jour :
1. Il récupère les 200 vidéos populaires du moment en France (4 pages de 50)
2. Il note chaque nouvelle vidéo dans le carnet de suivi (data/suivi.csv)
3. Il relève le nombre de vues de toutes les vidéos suivies depuis moins de 30 jours
4. Il range les chiffres du jour dans data/vues.csv, avec la date

La clé YouTube n'est jamais écrite ici : elle est lue dans le coffre-fort de GitHub
(le secret YOUTUBE_API_KEY), et elle n'est jamais affichée.
"""

import csv
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

PAYS = "FR"                 # le pays de la liste des vidéos populaires
NB_PAGES_MAX = 4            # 4 pages de 50 = 200 vidéos
JOURS_DE_SUIVI = 30         # on arrête de suivre une vidéo 30 jours après l'avoir repérée

DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FICHIER_SUIVI = os.path.join(DOSSIER, "suivi.csv")
FICHIER_VUES = os.path.join(DOSSIER, "vues.csv")

COLONNES_SUIVI = ["video_id", "titre", "chaine", "chaine_id", "publiee_le", "reperee_le"]
COLONNES_VUES = ["date", "video_id", "vues"]

ADRESSE_API = "https://www.googleapis.com/youtube/v3/videos"


def demander_a_youtube(parametres, cle):
    """Pose une question au guichet de YouTube et renvoie la réponse.
    En cas d'erreur, on affiche le message de YouTube, mais jamais l'adresse,
    parce que l'adresse contient la clé."""
    parametres = dict(parametres, key=cle)
    adresse = ADRESSE_API + "?" + urllib.parse.urlencode(parametres)
    try:
        with urllib.request.urlopen(adresse, timeout=30) as reponse:
            return json.load(reponse)
    except urllib.error.HTTPError as erreur:
        texte = erreur.read().decode("utf-8", "replace")
        sys.exit(f"YouTube a répondu par une erreur {erreur.code} : {texte}")
    except urllib.error.URLError as erreur:
        sys.exit(f"Impossible de joindre YouTube : {erreur.reason}")


def lire_csv(chemin):
    if not os.path.exists(chemin):
        return []
    with open(chemin, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ecrire_csv(chemin, colonnes, lignes):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        ecrivain = csv.DictWriter(f, fieldnames=colonnes)
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def recuperer_populaires(cle):
    """Étape 1 : les vidéos populaires du moment, page après page."""
    videos = []
    marque_page = None
    for _ in range(NB_PAGES_MAX):
        parametres = {
            "part": "snippet,statistics",
            "chart": "mostPopular",
            "regionCode": PAYS,
            "maxResults": 50,
            "fields": "nextPageToken,items(id,snippet(title,channelTitle,channelId,publishedAt),statistics/viewCount)",
        }
        if marque_page:
            parametres["pageToken"] = marque_page
        reponse = demander_a_youtube(parametres, cle)
        videos.extend(reponse.get("items", []))
        marque_page = reponse.get("nextPageToken")
        if not marque_page:
            break
    return videos


def relever_vues(ids, cle):
    """Étape 3 : le nombre de vues de chaque vidéo, par paquets de 50."""
    vues = {}
    for debut in range(0, len(ids), 50):
        paquet = ids[debut:debut + 50]
        reponse = demander_a_youtube({
            "part": "statistics",
            "id": ",".join(paquet),
            "fields": "items(id,statistics/viewCount)",
        }, cle)
        for item in reponse.get("items", []):
            nombre = item.get("statistics", {}).get("viewCount")
            if nombre is not None:
                vues[item["id"]] = nombre
    return vues


def main():
    cle = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not cle:
        sys.exit("La clé YOUTUBE_API_KEY est introuvable dans le coffre-fort.")

    aujourdhui = date.today()
    aujourdhui_texte = aujourdhui.isoformat()

    # Étape 1
    populaires = recuperer_populaires(cle)
    print(f"Vidéos populaires récupérées : {len(populaires)}")

    # Étape 2
    suivi = lire_csv(FICHIER_SUIVI)
    deja_suivies = {ligne["video_id"] for ligne in suivi}
    nouvelles = 0
    vues_du_jour = {}
    for video in populaires:
        snippet = video.get("snippet", {})
        nombre = video.get("statistics", {}).get("viewCount")
        if nombre is not None:
            vues_du_jour[video["id"]] = nombre
        if video["id"] not in deja_suivies:
            suivi.append({
                "video_id": video["id"],
                "titre": snippet.get("title", ""),
                "chaine": snippet.get("channelTitle", ""),
                "chaine_id": snippet.get("channelId", ""),
                "publiee_le": snippet.get("publishedAt", ""),
                "reperee_le": aujourdhui_texte,
            })
            deja_suivies.add(video["id"])
            nouvelles += 1
    ecrire_csv(FICHIER_SUIVI, COLONNES_SUIVI, suivi)
    print(f"Nouvelles vidéos ajoutées au carnet : {nouvelles}")

    # Étape 3 : toutes les vidéos repérées depuis moins de 30 jours
    limite = (aujourdhui - timedelta(days=JOURS_DE_SUIVI)).isoformat()
    a_suivre = [l["video_id"] for l in suivi if l["reperee_le"] > limite]
    manquantes = [v for v in a_suivre if v not in vues_du_jour]
    vues_du_jour.update(relever_vues(manquantes, cle))
    print(f"Vidéos suivies aujourd'hui : {len(a_suivre)}")

    # Étape 4 : on remplace les chiffres d'aujourd'hui si le programme tourne deux fois
    anciennes = [l for l in lire_csv(FICHIER_VUES) if l["date"] != aujourdhui_texte]
    du_jour = [{"date": aujourdhui_texte, "video_id": v, "vues": vues_du_jour[v]}
               for v in a_suivre if v in vues_du_jour]
    ecrire_csv(FICHIER_VUES, COLONNES_VUES, anciennes + du_jour)
    print(f"Relevés enregistrés pour le {aujourdhui_texte} : {len(du_jour)}")


if __name__ == "__main__":
    main()
