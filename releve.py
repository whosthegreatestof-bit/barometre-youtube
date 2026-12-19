"""
Baromètre YouTube - relevé quotidien

Ce programme fait 4 choses, une fois par jour :
1. Il récupère les vidéos populaires du moment dans 5 pays (France, États-Unis,
   Royaume-Uni, Brésil, Inde) : la liste générale (200 vidéos) et une liste par
   catégorie YouTube (sport, conseils et style, science, actualités... 50 vidéos chacune).
   Pour chaque vidéo, il note aussi sa durée (pour repérer les Shorts), si c'est un direct,
   et si elle est déclarée "conçue pour les enfants"
2. Il note chaque nouvelle vidéo dans le carnet de suivi (data/suivi.csv),
   et il décide si elle est francophone (langue déclarée, sinon pays de la chaîne,
   sinon petits mots français dans le titre)
3. Il relève le nombre de vues de toutes les vidéos suivies depuis moins de 30 jours
4. Il range les chiffres du jour dans data/vues/AAAA-MM.csv (un fichier par mois)

La clé YouTube n'est jamais écrite ici : elle est lue dans le coffre-fort de GitHub
(le secret YOUTUBE_API_KEY), et elle n'est jamais affichée.
"""

import csv
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

# les pays dont on relève la liste des vidéos populaires
PAYS = ["FR", "US", "GB", "BR", "IN"]
NB_PAGES_MAX = 4            # 4 pages de 50 = 200 vidéos pour la liste générale

# Les catégories YouTube dont on relève aussi la liste "populaires" (50 vidéos chacune).
# Certaines n'existent pas dans tous les pays : le programme passe alors simplement à la suivante.
CATEGORIES = {
    "17": "Sport", "26": "Conseils et style", "28": "Science et technologie", "27": "Éducation",
    "25": "Actualités et politique", "2": "Auto et véhicules", "22": "Vlogs et personnalités",
    "23": "Humour", "24": "Divertissement", "15": "Animaux", "19": "Voyages et événements",
    "10": "Musique", "1": "Film et animation", "20": "Jeux vidéo",
}
JOURS_DE_SUIVI = 30         # on arrête de suivre une vidéo 30 jours après l'avoir repérée

DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FICHIER_SUIVI = os.path.join(DOSSIER, "suivi.csv")
FICHIER_VUES_ANCIEN = os.path.join(DOSSIER, "vues.csv")


def fichier_vues(jour):
    return os.path.join(DOSSIER, "vues", jour[:7] + ".csv")

COLONNES_SUIVI = ["video_id", "titre", "chaine", "chaine_id", "publiee_le", "reperee_le",
                  "langue", "pays_chaine", "francophone", "raison", "pays_listes", "categorie_yt", "duree_s", "direct", "enfants"]

# Pays où le français est une langue officielle ou très parlée
PAYS_FRANCOPHONES = {
    "FR", "BE", "CH", "LU", "MC", "CA", "RE", "GP", "MQ", "GF", "YT", "NC", "PF", "PM", "WF",
    "SN", "CI", "CM", "CD", "CG", "GA", "MA", "DZ", "TN", "ML", "BF", "NE", "GN", "BJ", "TG",
    "MG", "HT", "TD", "CF", "BI", "RW", "DJ", "KM", "MU", "SC", "MR", "VU",
}

# Petits mots très fréquents en français, rares dans les autres langues
MOTS_FRANCAIS = {
    "le", "la", "les", "des", "du", "de", "et", "je", "j'ai", "tu", "il", "on", "nous", "vous",
    "est", "c'est", "pour", "avec", "dans", "sur", "mais", "pas", "une", "un", "qui", "que",
    "au", "aux", "ce", "ça", "mon", "ma", "mes", "nos", "notre", "votre", "chez", "très",
    "tous", "toutes", "plus", "moi", "toi", "fait", "faire", "quand", "comment", "pourquoi",
    "jour", "jours", "vie", "bande-annonce", "clip", "officiel", "officielle", "épisode",
}

ADRESSE_CHAINES = "https://www.googleapis.com/youtube/v3/channels"
COLONNES_VUES = ["date", "video_id", "vues"]
FICHIER_CLASSEMENTS_ANCIEN = os.path.join(DOSSIER, "classements.csv")
COLONNES_CLASSEMENTS = ["date", "pays", "liste", "rang", "video_id"]


def fichier_classements(jour):
    return os.path.join(DOSSIER, "classements", jour[:7] + ".csv")
FICHIER_CHAINES = os.path.join(DOSSIER, "chaines.csv")
COLONNES_CHAINES = ["chaine_id", "vues_totales", "nb_videos", "abonnes", "maj_le"]

ADRESSE_API = "https://www.googleapis.com/youtube/v3/videos"
ADRESSE_RECHERCHE = "https://www.googleapis.com/youtube/v3/search"
ADRESSE_PLAYLIST = "https://www.googleapis.com/youtube/v3/playlistItems"

# Les chaînes incontournables : un fichier simple, modifiable directement sur GitHub.
# Il suffit d'ajouter une ligne avec le nom de la chaîne (ou son identifiant @nom) et le pays ;
# le programme la retrouve tout seul.
FICHIER_CHAINES_SUIVIES = os.path.join(DOSSIER, "chaines_suivies.csv")
COLONNES_CHAINES_SUIVIES = ["nom", "pays", "chaine_id", "titre_youtube", "playlist_videos", "abonnes",
                            "derniere_video", "statut", "verifiee_le"]
RECHERCHES_MAX_PAR_JOUR = 50   # une recherche coûte 100 points : on en limite le nombre
JOURS_INACTIVE = 90            # sans vidéo depuis 90 jours, la chaîne est signalée "inactive"


class ErreurYouTube(Exception):
    pass


def demander_a_youtube(parametres, cle, guichet=ADRESSE_API):
    """Pose une question au guichet de YouTube et renvoie la réponse.
    En cas d'erreur, on garde le message de YouTube, mais jamais l'adresse,
    parce que l'adresse contient la clé."""
    parametres = dict(parametres, key=cle)
    adresse = guichet + "?" + urllib.parse.urlencode(parametres)
    try:
        with urllib.request.urlopen(adresse, timeout=30) as reponse:
            return json.load(reponse)
    except urllib.error.HTTPError as erreur:
        texte = erreur.read().decode("utf-8", "replace")
        raise ErreurYouTube(f"YouTube a répondu par une erreur {erreur.code} : {texte[:500]}")
    except urllib.error.URLError as erreur:
        raise ErreurYouTube(f"Impossible de joindre YouTube : {erreur.reason}")


def duree_en_secondes(texte):
    """PT1H2M3S devient 3723. Renvoie "" si la durée est inconnue."""
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", texte or "")
    if not m or not texte:
        return ""
    j, h, mi, se = (int(x or 0) for x in m.groups())
    return str(((j * 24 + h) * 60 + mi) * 60 + se)


def infos_format(item):
    """Durée, direct et enfants à partir d'une réponse de YouTube."""
    snippet = item.get("snippet", {})
    direct = "oui" if item.get("liveStreamingDetails") or snippet.get("liveBroadcastContent") in ("live", "upcoming") else "non"
    enfants = item.get("status", {}).get("madeForKids")
    return {
        "duree_s": duree_en_secondes(item.get("contentDetails", {}).get("duration", "")),
        "direct": direct,
        "enfants": "" if enfants is None else ("oui" if enfants else "non"),
    }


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


def recuperer_populaires(cle, pays, categorie=None, pages=NB_PAGES_MAX):
    """Étape 1 : les vidéos populaires du moment dans un pays (et une catégorie), page après page."""
    videos = []
    marque_page = None
    for _ in range(pages):
        parametres = {
            "part": "snippet,statistics,contentDetails,status,liveStreamingDetails",
            "chart": "mostPopular",
            "regionCode": pays,
            "maxResults": 50,
            "fields": "nextPageToken,items(id,snippet(title,channelTitle,channelId,publishedAt,defaultLanguage,defaultAudioLanguage,categoryId,liveBroadcastContent),statistics/viewCount,contentDetails/duration,status/madeForKids,liveStreamingDetails/actualStartTime)",
        }
        if categorie:
            parametres["videoCategoryId"] = categorie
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


def langue_de(snippet):
    """La langue déclarée par le créateur, si elle existe (ex : "fr", "en-US")."""
    return (snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage") or "").lower()


def titre_en_francais(titre):
    mots = titre.lower().replace("’", "'").split()
    mots = [m.strip(".,!?:;()[]\"«»|-#") for m in mots]
    return any(m in MOTS_FRANCAIS for m in mots)


def classer(langue, pays, titre):
    """Décide si une vidéo est francophone. Renvoie ("oui" ou "non", la raison)."""
    if langue:
        if langue.startswith("fr"):
            return "oui", "langue déclarée : " + langue
        return "non", "langue déclarée : " + langue
    if pays:
        if pays in PAYS_FRANCOPHONES:
            return "oui", "pays de la chaîne : " + pays
        return "non", "pays de la chaîne : " + pays
    if titre_en_francais(titre):
        return "oui", "titre en français"
    if any(c in titre.lower() for c in "éèêàùçœ"):
        return "oui", "accents français dans le titre"
    return "non", "aucun indice de français"


def pays_des_chaines(ids_chaines, cle):
    """Le pays déclaré par chaque chaîne, par paquets de 50."""
    pays = {}
    ids_chaines = sorted(set(i for i in ids_chaines if i))
    for debut in range(0, len(ids_chaines), 50):
        reponse = demander_a_youtube({
            "part": "snippet",
            "id": ",".join(ids_chaines[debut:debut + 50]),
            "fields": "items(id,snippet/country)",
        }, cle, ADRESSE_CHAINES)
        for item in reponse.get("items", []):
            pays[item["id"]] = item.get("snippet", {}).get("country", "").upper()
    return pays


def stats_des_chaines(ids_chaines, cle):
    """Vues totales, nombre de vidéos et abonnés de chaque chaîne, par paquets de 50."""
    stats = {}
    ids_chaines = sorted(set(i for i in ids_chaines if i))
    for debut in range(0, len(ids_chaines), 50):
        reponse = demander_a_youtube({
            "part": "statistics",
            "id": ",".join(ids_chaines[debut:debut + 50]),
            "fields": "items(id,statistics(viewCount,videoCount,subscriberCount))",
        }, cle, ADRESSE_CHAINES)
        for item in reponse.get("items", []):
            st = item.get("statistics", {})
            stats[item["id"]] = (st.get("viewCount", ""), st.get("videoCount", ""), st.get("subscriberCount", ""))
    return stats


def completer_langues(suivi, langues_connues, categories_connues, cle):
    """Remplit langue, pays, francophone et catégorie YouTube pour les vidéos du carnet qui n'en ont pas."""
    for l in suivi:
        if not l.get("categorie_yt") and l["video_id"] in categories_connues:
            l["categorie_yt"] = categories_connues[l["video_id"]]
    a_classer = [l for l in suivi if not l.get("francophone")]
    sans_categorie = [l for l in suivi if not l.get("categorie_yt")]
    if not a_classer and not sans_categorie:
        return
    # langue et catégorie des vidéos qu'on ne connaît pas encore (anciennes lignes du carnet)
    inconnues = sorted({l["video_id"] for l in a_classer if l["video_id"] not in langues_connues}
                       | {l["video_id"] for l in sans_categorie})
    for debut in range(0, len(inconnues), 50):
        reponse = demander_a_youtube({
            "part": "snippet",
            "id": ",".join(inconnues[debut:debut + 50]),
            "fields": "items(id,snippet(defaultLanguage,defaultAudioLanguage,categoryId))",
        }, cle)
        for item in reponse.get("items", []):
            snippet = item.get("snippet", {})
            langues_connues.setdefault(item["id"], langue_de(snippet))
            categories_connues[item["id"]] = snippet.get("categoryId", "")
    for l in sans_categorie:
        l["categorie_yt"] = categories_connues.get(l["video_id"], "")
    # pays des chaînes, seulement quand la langue n'est pas déclarée
    sans_langue = [l["chaine_id"] for l in a_classer if not langues_connues.get(l["video_id"])]
    pays = pays_des_chaines(sans_langue, cle)
    for l in a_classer:
        langue = langues_connues.get(l["video_id"], "")
        pays_chaine = pays.get(l["chaine_id"], "") if not langue else ""
        l["langue"] = langue
        l["pays_chaine"] = pays_chaine
        l["francophone"], l["raison"] = classer(langue, pays_chaine, l["titre"])


def suivre_chaines(cle, aujourdhui):
    """Les chaînes incontournables : on les retrouve sur YouTube (une seule fois), puis on regarde
    chaque jour leurs dernières vidéos. Peu importe qu'une chaîne publie souvent ou rarement :
    sa nouvelle vidéo est repérée dès le lendemain de sa sortie.
    Renvoie les paires (pays, vidéo) des vidéos sorties depuis moins de 30 jours."""
    chaines = lire_csv(FICHIER_CHAINES_SUIVIES)
    if not chaines:
        return []
    # 1. retrouver les chaînes qui n'ont pas encore d'identifiant (recherche par nom)
    recherches = 0
    for c in chaines:
        if c.get("chaine_id") or recherches >= RECHERCHES_MAX_PAR_JOUR:
            continue
        if c["nom"].startswith("@"):
            # un identifiant de chaîne (@nom) : on la retrouve directement, pour 1 point seulement
            try:
                reponse = demander_a_youtube({"part": "snippet", "forHandle": c["nom"],
                                              "fields": "items(id,snippet/title)"}, cle, ADRESSE_CHAINES)
            except ErreurYouTube as erreur:
                print(f"  Chaîne introuvable pour {c['nom']} : {erreur}")
                continue
            items = reponse.get("items", [])
            if items:
                c["chaine_id"] = items[0]["id"]
                c["titre_youtube"] = items[0]["snippet"]["title"]
            else:
                c["statut"] = "introuvable"
            continue
        recherches += 1
        try:
            reponse = demander_a_youtube({"part": "snippet", "type": "channel", "q": c["nom"], "maxResults": 1,
                                          "regionCode": c.get("pays") or "FR", "relevanceLanguage": "fr",
                                          "fields": "items(snippet(channelId,channelTitle))"}, cle, ADRESSE_RECHERCHE)
        except ErreurYouTube as erreur:
            print(f"  Recherche impossible pour {c['nom']} : {erreur}")
            continue
        items = reponse.get("items", [])
        if items:
            c["chaine_id"] = items[0]["snippet"]["channelId"]
            c["titre_youtube"] = items[0]["snippet"]["channelTitle"]
        else:
            c["statut"] = "introuvable"
    # 2. récupérer la liste des vidéos et les chiffres de chaque chaîne (1 point pour 50 chaînes)
    ids = [c["chaine_id"] for c in chaines if c.get("chaine_id")]
    infos = {}
    for debut in range(0, len(ids), 50):
        reponse = demander_a_youtube({"part": "snippet,contentDetails,statistics", "id": ",".join(ids[debut:debut + 50]),
                                      "fields": "items(id,snippet/title,contentDetails/relatedPlaylists/uploads,statistics/subscriberCount)"},
                                     cle, ADRESSE_CHAINES)
        for item in reponse.get("items", []):
            infos[item["id"]] = item
    # 3. les dernières vidéos de chaque chaîne (1 point par chaîne)
    limite = (aujourdhui - timedelta(days=JOURS_DE_SUIVI)).isoformat()
    nouvelles_ids = {}
    for c in chaines:
        item = infos.get(c.get("chaine_id", ""))
        if not item:
            if c.get("chaine_id"):
                c["statut"] = "introuvable"
            continue
        c["titre_youtube"] = item.get("snippet", {}).get("title", c.get("titre_youtube", ""))
        c["playlist_videos"] = item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
        c["abonnes"] = item.get("statistics", {}).get("subscriberCount", "")
        c["verifiee_le"] = aujourdhui.isoformat()
        if not c["playlist_videos"]:
            continue
        try:
            reponse = demander_a_youtube({"part": "contentDetails", "playlistId": c["playlist_videos"], "maxResults": 10,
                                          "fields": "items(contentDetails(videoId,videoPublishedAt))"}, cle, ADRESSE_PLAYLIST)
        except ErreurYouTube:
            c["statut"] = "liste de vidéos inaccessible"
            continue
        dates = []
        for v in reponse.get("items", []):
            cd = v.get("contentDetails", {})
            publiee = cd.get("videoPublishedAt", "")[:10]
            if publiee:
                dates.append(publiee)
            if publiee and publiee > limite:
                nouvelles_ids[cd["videoId"]] = c.get("pays") or "FR"
        if dates:
            c["derniere_video"] = max(dates)
            jours = (aujourdhui - date.fromisoformat(c["derniere_video"])).days
            c["statut"] = "active" if jours <= JOURS_INACTIVE else f"inactive depuis {jours} jours"
        else:
            c["statut"] = "aucune vidéo"
    ecrire_csv(FICHIER_CHAINES_SUIVIES, COLONNES_CHAINES_SUIVIES, chaines)
    # 4. les informations complètes des vidéos récentes (1 point pour 50 vidéos)
    resultat = []
    liste_ids = list(nouvelles_ids)
    for debut in range(0, len(liste_ids), 50):
        reponse = demander_a_youtube({
            "part": "snippet,statistics,contentDetails,status,liveStreamingDetails",
            "id": ",".join(liste_ids[debut:debut + 50]),
            "fields": "items(id,snippet(title,channelTitle,channelId,publishedAt,defaultLanguage,defaultAudioLanguage,categoryId,liveBroadcastContent),statistics/viewCount,contentDetails/duration,status/madeForKids,liveStreamingDetails/actualStartTime)",
        }, cle)
        for item in reponse.get("items", []):
            resultat.append((nouvelles_ids[item["id"]], item))
    actives = sum(1 for c in chaines if c.get("statut") == "active")
    print(f"Chaînes suivies : {len(chaines)} ({actives} actives), {len(resultat)} vidéos récentes")
    return resultat


def completer_formats(suivi, formats_connus, cle):
    """Remplit durée, direct et enfants pour les vidéos du carnet qui n'en ont pas."""
    for l in suivi:
        if not l.get("duree_s") and l["video_id"] in formats_connus:
            l.update(formats_connus[l["video_id"]])
    manquants = [l["video_id"] for l in suivi if not l.get("duree_s") and not l.get("direct")]
    trouves = {}
    for debut in range(0, len(manquants), 50):
        reponse = demander_a_youtube({
            "part": "snippet,contentDetails,status,liveStreamingDetails",
            "id": ",".join(manquants[debut:debut + 50]),
            "fields": "items(id,snippet/liveBroadcastContent,contentDetails/duration,status/madeForKids,liveStreamingDetails/actualStartTime)",
        }, cle)
        for item in reponse.get("items", []):
            trouves[item["id"]] = infos_format(item)
    for l in suivi:
        if l["video_id"] in trouves:
            l.update(trouves[l["video_id"]])


def migrer_anciens_fichiers():
    """Range l'ancien gros fichier des vues et des places en un fichier par mois."""
    if os.path.exists(FICHIER_VUES_ANCIEN):
        par_mois = {}
        for l in lire_csv(FICHIER_VUES_ANCIEN):
            par_mois.setdefault(l["date"][:7], []).append(l)
        for mois, lignes in par_mois.items():
            chemin = fichier_vues(mois)
            deja = lire_csv(chemin)
            ecrire_csv(chemin, COLONNES_VUES, deja + lignes)
        os.remove(FICHIER_VUES_ANCIEN)
    if os.path.exists(FICHIER_CLASSEMENTS_ANCIEN):
        par_mois = {}
        for l in lire_csv(FICHIER_CLASSEMENTS_ANCIEN):
            l["liste"] = "generale"
            par_mois.setdefault(l["date"][:7], []).append(l)
        for mois, lignes in par_mois.items():
            chemin = fichier_classements(mois)
            deja = lire_csv(chemin)
            ecrire_csv(chemin, COLONNES_CLASSEMENTS, deja + lignes)
        os.remove(FICHIER_CLASSEMENTS_ANCIEN)


def main():
    try:
        travail()
    except ErreurYouTube as erreur:
        sys.exit(str(erreur))


def travail():
    cle = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not cle:
        sys.exit("La clé YOUTUBE_API_KEY est introuvable dans le coffre-fort.")

    aujourdhui = date.today()
    aujourdhui_texte = aujourdhui.isoformat()

    migrer_anciens_fichiers()

    # Étape 1 : la liste générale et les listes par catégorie de chaque pays
    populaires = []   # paires (pays, vidéo)
    classements_du_jour = []

    def noter(pays, nom_liste, liste):
        populaires.extend((pays, video) for video in liste)
        vus = set()
        for video in liste:
            if video["id"] in vus:
                continue
            vus.add(video["id"])
            classements_du_jour.append({"date": aujourdhui_texte, "pays": pays, "liste": nom_liste,
                                        "rang": len(vus), "video_id": video["id"]})

    for pays in PAYS:
        liste = recuperer_populaires(cle, pays)
        print(f"Vidéos populaires récupérées ({pays}, liste générale) : {len(liste)}")
        noter(pays, "generale", liste)
        for code_cat, nom_cat in CATEGORIES.items():
            try:
                liste = recuperer_populaires(cle, pays, code_cat, pages=1)
            except ErreurYouTube:
                print(f"  {pays} - {nom_cat} : pas de liste disponible")
                continue
            print(f"  {pays} - {nom_cat} : {len(liste)}")
            noter(pays, "cat" + code_cat, liste)
    # Les chaînes incontournables, quelle que soit leur fréquence de publication
    par_pays = {}
    for pays, video in suivre_chaines(cle, aujourdhui):
        par_pays.setdefault(pays, []).append(video)
    for pays, videos in par_pays.items():
        noter(pays, "chaine", videos)
    chemin = fichier_classements(aujourdhui_texte)
    anciens = [l for l in lire_csv(chemin) if l["date"] != aujourdhui_texte]
    ecrire_csv(chemin, COLONNES_CLASSEMENTS, anciens + classements_du_jour)

    # Statistiques des chaînes présentes aujourd'hui (pour repérer les accélérations)
    chaines_du_jour = {video.get("snippet", {}).get("channelId", "") for _, video in populaires}
    stats = stats_des_chaines(chaines_du_jour, cle)
    chaines = {l["chaine_id"]: l for l in lire_csv(FICHIER_CHAINES)}
    for chaine_id, (vues_c, nb_c, abonnes_c) in stats.items():
        chaines[chaine_id] = {"chaine_id": chaine_id, "vues_totales": vues_c, "nb_videos": nb_c,
                              "abonnes": abonnes_c, "maj_le": aujourdhui_texte}
    ecrire_csv(FICHIER_CHAINES, COLONNES_CHAINES, list(chaines.values()))
    print(f"Chaînes mises à jour : {len(stats)}")

    # Étape 2
    suivi = lire_csv(FICHIER_SUIVI)
    par_id = {}
    for ligne in suivi:
        # les lignes d'avant l'ajout des pays venaient toutes de la liste France
        if not ligne.get("pays_listes"):
            ligne["pays_listes"] = "FR"
        par_id[ligne["video_id"]] = ligne
    deja_suivies = set(par_id)
    nouvelles = 0
    vues_du_jour = {}
    langues_connues = {}
    categories_connues = {}
    formats_connus = {}
    for pays, video in populaires:
        if video["id"] in par_id:
            listes = par_id[video["id"]]["pays_listes"].split()
            if pays not in listes:
                par_id[video["id"]]["pays_listes"] = " ".join(listes + [pays])
        snippet = video.get("snippet", {})
        nombre = video.get("statistics", {}).get("viewCount")
        if nombre is not None:
            vues_du_jour[video["id"]] = nombre
        langues_connues[video["id"]] = langue_de(snippet)
        categories_connues[video["id"]] = snippet.get("categoryId", "")
        formats_connus[video["id"]] = infos_format(video)
        if video["id"] not in deja_suivies:
            suivi.append({
                "video_id": video["id"],
                "titre": snippet.get("title", ""),
                "chaine": snippet.get("channelTitle", ""),
                "chaine_id": snippet.get("channelId", ""),
                "publiee_le": snippet.get("publishedAt", ""),
                "reperee_le": aujourdhui_texte,
                "pays_listes": pays,
            })
            par_id[video["id"]] = suivi[-1]
            deja_suivies.add(video["id"])
            nouvelles += 1
    completer_langues(suivi, langues_connues, categories_connues, cle)
    completer_formats(suivi, formats_connus, cle)
    ecrire_csv(FICHIER_SUIVI, COLONNES_SUIVI, suivi)
    print(f"Nouvelles vidéos ajoutées au carnet : {nouvelles}")
    print(f"Vidéos francophones dans le carnet : {sum(1 for l in suivi if l['francophone'] == 'oui')} sur {len(suivi)}")

    # Étape 3 : toutes les vidéos repérées depuis moins de 30 jours
    limite = (aujourdhui - timedelta(days=JOURS_DE_SUIVI)).isoformat()
    a_suivre = [l["video_id"] for l in suivi if l["reperee_le"] > limite]
    manquantes = [v for v in a_suivre if v not in vues_du_jour]
    vues_du_jour.update(relever_vues(manquantes, cle))
    print(f"Vidéos suivies aujourd'hui : {len(a_suivre)}")

    # Étape 4 : on remplace les chiffres d'aujourd'hui si le programme tourne deux fois
    chemin = fichier_vues(aujourdhui_texte)
    anciennes = [l for l in lire_csv(chemin) if l["date"] != aujourdhui_texte]
    du_jour = [{"date": aujourdhui_texte, "video_id": v, "vues": vues_du_jour[v]}
               for v in a_suivre if v in vues_du_jour]
    ecrire_csv(chemin, COLONNES_VUES, anciennes + du_jour)
    print(f"Relevés enregistrés pour le {aujourdhui_texte} : {len(du_jour)}")


if __name__ == "__main__":
    main()
