"""
VyouPulse - relevé TikTok et Instagram (prêt, en attente des clés)

Ce programme est séparé du relevé YouTube : s'il a un problème, YouTube continue de tourner.

Ce qu'il fait, une fois par jour :
1. Il lit la liste des comptes à suivre (data/comptes_reseaux.csv)
2. Pour chaque plateforme, il regarde si les clés sont dans le coffre-fort de GitHub :
   - Instagram : les secrets INSTAGRAM_TOKEN et INSTAGRAM_USER_ID
   - TikTok    : les secrets TIKTOK_CLIENT_KEY et TIKTOK_CLIENT_SECRET
   Sans clés, il note "en attente d'accès" et ne fait rien d'autre
3. Avec les clés, il relève les vues des dernières vidéos de chaque compte
   et les range dans data/reseaux/AAAA-MM.csv (un fichier par mois)
4. Il note l'état de chaque plateforme dans data/reseaux_etat.csv (pour le site)

Les clés ne sont jamais écrites ici, ni affichées.

ATTENTION : les parties Instagram et TikTok sont écrites d'après la documentation officielle,
mais elles n'ont jamais tourné avec de vraies clés. Le premier relevé servira de test.
"""

import csv
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
FICHIER_COMPTES = os.path.join(DOSSIER, "comptes_reseaux.csv")
COLONNES_COMPTES = ["plateforme", "nom", "identifiant", "pays", "rubrique", "statut", "abonnes", "verifie_le"]
FICHIER_ETAT = os.path.join(DOSSIER, "reseaux_etat.csv")
COLONNES_ETAT = ["plateforme", "etat", "detail", "comptes", "videos", "maj_le"]
COLONNES_VUES = ["date", "plateforme", "identifiant", "video_id", "lien", "texte", "publiee_le",
                 "vues", "likes", "commentaires", "partages"]

PLATEFORMES = ["TikTok", "Instagram"]

# Instagram : version de l'API de Meta. Meta retire les vieilles versions au bout d'environ 2 ans,
# il faudra donc monter ce numéro de temps en temps.
VERSION_GRAPH = "v23.0"
COMPTES_INSTAGRAM_PAR_JOUR = 150   # Meta limite le nombre de demandes par heure : on avance par tranches
PUBLICATIONS_PAR_COMPTE = 25

# TikTok : l'API Research donne au plus 30 jours par recherche et 100 vidéos par réponse
JOURS_TIKTOK = 7
NOMS_PAR_RECHERCHE_TIKTOK = 50
PAGES_MAX_TIKTOK = 20


class ErreurReseau(Exception):
    pass


def fichier_vues(jour):
    return os.path.join(DOSSIER, "reseaux", jour[:7] + ".csv")


def lire_csv(chemin):
    if not os.path.exists(chemin):
        return []
    with open(chemin, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ecrire_csv(chemin, colonnes, lignes):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        ecrivain = csv.DictWriter(f, fieldnames=colonnes, extrasaction="ignore")
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def demander(adresse, donnees=None, entetes=None, nom="la plateforme"):
    """Envoie une demande et renvoie la réponse. En cas d'erreur, on garde le message
    de la plateforme mais jamais l'adresse complète, qui peut contenir une clé."""
    corps = None
    if donnees is not None:
        corps = donnees if isinstance(donnees, bytes) else json.dumps(donnees).encode("utf-8")
    demande = urllib.request.Request(adresse, data=corps, headers=entetes or {})
    try:
        with urllib.request.urlopen(demande, timeout=60) as reponse:
            return json.load(reponse)
    except urllib.error.HTTPError as erreur:
        texte = erreur.read().decode("utf-8", "replace")
        raise ErreurReseau(f"{nom} a répondu par une erreur {erreur.code} : {texte[:300]}")
    except urllib.error.URLError as erreur:
        raise ErreurReseau(f"Impossible de joindre {nom} : {erreur.reason}")


# ---------- Instagram ----------

def relever_instagram(comptes, jeton, mon_id, aujourdhui):
    """Pour chaque compte professionnel suivi : ses abonnés et les vues de ses dernières publications
    (fonction officielle "Business Discovery" de Meta)."""
    # on commence par les comptes vérifiés il y a le plus longtemps
    comptes = sorted(comptes, key=lambda c: c.get("verifie_le") or "")[:COMPTES_INSTAGRAM_PAR_JOUR]
    lignes = []
    for c in comptes:
        nom = c["identifiant"].lstrip("@").strip()
        champs = (f"business_discovery.username({nom})"
                  f"{{followers_count,media_count,media.limit({PUBLICATIONS_PAR_COMPTE})"
                  "{id,caption,permalink,timestamp,media_type,media_product_type,view_count,like_count,comments_count}}")
        adresse = (f"https://graph.facebook.com/{VERSION_GRAPH}/{urllib.parse.quote(mon_id)}?"
                   + urllib.parse.urlencode({"fields": champs, "access_token": jeton}))
        try:
            reponse = demander(adresse, nom="Instagram")
        except ErreurReseau as erreur:
            c["statut"] = "erreur : vérifier l'identifiant (compte professionnel ?)"
            c["verifie_le"] = aujourdhui
            print(f"Instagram, {nom} : {erreur}")
            continue
        bd = reponse.get("business_discovery", {})
        c["abonnes"] = bd.get("followers_count", "")
        c["statut"] = "actif"
        c["verifie_le"] = aujourdhui
        for m in bd.get("media", {}).get("data", []):
            if m.get("view_count") is None:
                continue   # les photos n'ont pas de vues
            lignes.append({
                "date": aujourdhui, "plateforme": "Instagram", "identifiant": nom, "video_id": m.get("id", ""),
                "lien": m.get("permalink", ""), "texte": (m.get("caption") or "").replace("\n", " ")[:200],
                "publiee_le": (m.get("timestamp") or "")[:10], "vues": m.get("view_count", ""),
                "likes": m.get("like_count", ""), "commentaires": m.get("comments_count", ""), "partages": "",
            })
    return lignes


# ---------- TikTok ----------

def jeton_tiktok(cle, secret):
    """Demande un jeton d'accès à TikTok avec la clé et le secret de l'application."""
    donnees = urllib.parse.urlencode({"client_key": cle, "client_secret": secret,
                                      "grant_type": "client_credentials"}).encode("utf-8")
    reponse = demander("https://open.tiktokapis.com/v2/oauth/token/", donnees,
                       {"Content-Type": "application/x-www-form-urlencoded"}, nom="TikTok")
    if "access_token" not in reponse:
        raise ErreurReseau("TikTok n'a pas donné de jeton d'accès : " + str(reponse.get("error_description") or reponse.get("error") or "")[:200])
    return reponse["access_token"]


def relever_tiktok(comptes, cle, secret, aujourdhui):
    """Les vidéos des 7 derniers jours des comptes suivis, avec leurs vues (API Research de TikTok).
    Attention : TikTok prévient que ses chiffres peuvent avoir plusieurs jours de retard."""
    jeton = jeton_tiktok(cle, secret)
    fin = date.fromisoformat(aujourdhui)
    debut = fin - timedelta(days=JOURS_TIKTOK)
    champs = "id,create_time,username,video_description,view_count,like_count,comment_count,share_count"
    adresse = "https://open.tiktokapis.com/v2/research/video/query/?fields=" + champs
    noms = [c["identifiant"].lstrip("@").strip() for c in comptes]
    vus_par_nom = {n: 0 for n in noms}
    lignes = []
    for i in range(0, len(noms), NOMS_PAR_RECHERCHE_TIKTOK):
        paquet = noms[i:i + NOMS_PAR_RECHERCHE_TIKTOK]
        demande = {"query": {"and": [{"operation": "IN", "field_name": "username", "field_values": paquet}]},
                   "start_date": debut.strftime("%Y%m%d"), "end_date": fin.strftime("%Y%m%d"), "max_count": 100}
        for _ in range(PAGES_MAX_TIKTOK):
            reponse = demander(adresse, demande, {"Authorization": f"Bearer {jeton}", "Content-Type": "application/json"}, nom="TikTok")
            data = reponse.get("data", {})
            for v in data.get("videos", []):
                nom = v.get("username", "")
                vus_par_nom[nom] = vus_par_nom.get(nom, 0) + 1
                publiee = date.fromtimestamp(v["create_time"]).isoformat() if v.get("create_time") else ""
                lignes.append({
                    "date": aujourdhui, "plateforme": "TikTok", "identifiant": nom, "video_id": str(v.get("id", "")),
                    "lien": f"https://www.tiktok.com/@{nom}/video/{v.get('id', '')}",
                    "texte": (v.get("video_description") or "").replace("\n", " ")[:200], "publiee_le": publiee,
                    "vues": v.get("view_count", ""), "likes": v.get("like_count", ""),
                    "commentaires": v.get("comment_count", ""), "partages": v.get("share_count", ""),
                })
            if not data.get("has_more"):
                break
            demande["cursor"] = data.get("cursor")
            demande["search_id"] = data.get("search_id")
    for c in comptes:
        c["statut"] = "actif" if vus_par_nom.get(c["identifiant"].lstrip("@").strip()) else "aucune vidéo sur 7 jours"
        c["verifie_le"] = aujourdhui
    return lignes


# ---------- le programme ----------

def main():
    aujourdhui = date.today().isoformat()
    comptes = lire_csv(FICHIER_COMPTES)
    etats = []
    nouvelles = []
    secrets = {
        "Instagram": (os.environ.get("INSTAGRAM_TOKEN", "").strip(), os.environ.get("INSTAGRAM_USER_ID", "").strip()),
        "TikTok": (os.environ.get("TIKTOK_CLIENT_KEY", "").strip(), os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()),
    }
    for plateforme in PLATEFORMES:
        a_suivre = [c for c in comptes if c.get("plateforme", "").strip().lower() == plateforme.lower() and c.get("identifiant", "").strip()]
        premier, second = secrets[plateforme]
        etat = {"plateforme": plateforme, "comptes": len(a_suivre), "videos": 0, "maj_le": aujourdhui}
        if not premier or not second:
            etat.update(etat="en attente d'accès", detail="les clés ne sont pas encore dans le coffre-fort de GitHub")
            for c in a_suivre:
                c["statut"] = c.get("statut") or "en attente d'accès"
        elif not a_suivre:
            etat.update(etat="aucun compte", detail="la liste data/comptes_reseaux.csv ne contient aucun compte " + plateforme)
        else:
            try:
                if plateforme == "Instagram":
                    lignes = relever_instagram(a_suivre, premier, second, aujourdhui)
                else:
                    lignes = relever_tiktok(a_suivre, premier, second, aujourdhui)
                nouvelles.extend(lignes)
                etat.update(etat="actif", detail="relevé fait", videos=len(lignes))
            except ErreurReseau as erreur:
                etat.update(etat="erreur", detail=str(erreur)[:300])
        print(f"{plateforme} : {etat['etat']} ({etat['comptes']} comptes, {etat['videos']} vidéos)")
        etats.append(etat)

    if nouvelles:
        chemin = fichier_vues(aujourdhui)
        anciennes = [l for l in lire_csv(chemin) if l["date"] != aujourdhui
                     or l["plateforme"] not in {n["plateforme"] for n in nouvelles}]
        ecrire_csv(chemin, COLONNES_VUES, anciennes + nouvelles)
    if comptes:
        ecrire_csv(FICHIER_COMPTES, COLONNES_COMPTES, comptes)
    ecrire_csv(FICHIER_ETAT, COLONNES_ETAT, etats)


if __name__ == "__main__":
    main()
