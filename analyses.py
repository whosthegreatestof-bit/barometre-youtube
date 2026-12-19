"""
VyouPulse - analyse automatique des vidéos par l'IA Gemini (prête, en attente de la clé)

Chaque matin, après le relevé :
1. On prend les 3 vidéos du podium France (celles qui marchent)
2. On prend 3 vidéos françaises qui marchent mal : elles font beaucoup moins de vues que
   la moyenne de leur chaîne, alors qu'elles sont en ligne depuis au moins 3 jours
3. Pour chacune, on donne à Gemini le lien YouTube (Gemini regarde la vidéo chez Google,
   on ne télécharge rien) et nos chiffres, avec toujours la même grille d'analyse
4. Les fiches sont rangées dans data/analyses/AAAA-MM-JJ.json, et le site les publie

La clé Gemini est lue dans le coffre-fort de GitHub (secret GEMINI_API_KEY), jamais écrite ici.
Sans clé, le programme note "en attente de la clé" et s'arrête.

ATTENTION : écrit d'après la documentation de Google, jamais testé avec une vraie clé.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta

import page   # on réutilise la lecture des données et les calculs du site

DOSSIER_ANALYSES = os.path.join(page.DOSSIER, "data", "analyses")
FICHIER_ETAT = os.path.join(DOSSIER_ANALYSES, "etat.json")

# Des noms "latest" qui suivent toujours le dernier modèle de Google (un nom fixe finit par être retiré) :
# le Flash d'abord, le Flash-Lite en secours s'il est surchargé
MODELES = ["gemini-flash-latest", "gemini-flash-lite-latest"]
NB_QUI_MARCHENT = 3
NB_QUI_MARCHENT_PAS = 3
# La vidéo est analysée en entier. Si Gemini refuse (vidéo trop longue pour la limite gratuite),
# on recommence avec le début et la fin seulement, et la fiche est marquée "analyse partielle"
SECONDES_DEBUT = 600         # les 10 premières minutes
SECONDES_FIN = 300           # les 5 dernières minutes
DUREE_MINI_PARTIELLE = 900   # en dessous de 15 minutes, début + fin = toute la vidéo : pas de version partielle
PAUSE_ENTRE_VIDEOS = 20      # secondes, pour rester sous la limite gratuite par minute
ESSAIS_PAR_MODELE = 3        # si Gemini est surchargé, on réessaie 3 fois avant de changer de modèle
ATTENTE_SI_SURCHARGE = 30    # secondes d'attente avant un nouvel essai (puis 60)

GRILLE = """Tu es analyste pour VyouPulse, un observatoire indépendant des tendances sur YouTube.
Regarde cette vidéo et explique, en français simple et concret, {question}
Base-toi uniquement sur ce que tu vois et entends dans la vidéo, et sur les chiffres ci-dessous.
Si tu n'es pas sûr d'un point, dis-le plutôt que de l'inventer. Reste respectueux envers le créateur.
Nous sommes le {aujourdhui} : les dates ci-dessous sont réelles, ne les commente pas.

Chiffres VyouPulse :
{chiffres}

Réponds en JSON avec exactement ces clés :
- "resume" : de quoi parle la vidéo, en 2 phrases
- "accroche" : ce qui se passe dans les 5 premières secondes et pourquoi ça retient (ou pas) le spectateur
- "format_rythme" : durée, format, rythme du montage, musique, sous-titres
- "sujet_emotion" : le sujet et l'émotion visée (rire, surprise, peur, émerveillement, colère...)
- "titre_promesse" : ce que le titre promet et si la vidéo tient cette promesse
- "explication" : pourquoi cette vidéo {verbe}, en 3 à 5 phrases
- "a_retenir" : une liste de 3 leçons courtes qu'un créateur peut appliquer
- "script_60s" : un texte de 60 secondes environ, à la première personne, pour une vidéo VyouPulse qui explique ce cas au public
- "incertitudes" : ce que tu n'as pas pu vérifier (ou une chaîne vide)"""

CLES = ["resume", "accroche", "format_rythme", "sujet_emotion", "titre_promesse",
        "explication", "a_retenir", "script_60s", "incertitudes"]


class ErreurGemini(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code   # le code d'erreur de Google (400, 503...), s'il y en a un


def ecrire_json(chemin, contenu):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(contenu, f, ensure_ascii=False, indent=1)


def lire_json(chemin, defaut):
    if not os.path.exists(chemin):
        return defaut
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def choisir_videos(dn, d):
    """Les 3 qui marchent (podium France) et les 3 qui marchent mal."""
    lignes = [l for l in dn.lignes(d, "FR") if l["rubrique"] != "Bande-annonce (exclue)"]
    marchent = [dict(l, cas="marche") for l in lignes[:NB_QUI_MARCHENT]]
    pris = {l["id"] for l in marchent}
    # les flops : la même liste que la page Flops du site (une vidéo par chaîne)
    marchent_pas = [dict(l, cas="marche pas") for l in page.flops(dn, d, "FR") if l["id"] not in pris][:NB_QUI_MARCHENT_PAS]
    return marchent + marchent_pas


def texte_chiffres(dn, l):
    ch = dn.chaines.get(l["chaine_id"], {})
    try:
        moyenne = int(int(ch["vues_totales"]) / int(ch["nb_videos"]))
    except (KeyError, ValueError, ZeroDivisionError):
        moyenne = None
    duree = dn.suivi.get(l["id"], {}).get("duree_s", "")
    morceaux = [
        f"- Titre : {l['titre']}",
        f"- Chaîne : {l['chaine']}",
        f"- Mise en ligne le : {l['publiee'][:10]}",
        f"- Rubrique VyouPulse : {l['rubrique']} · format : {l['format']}" + (f" · durée : {duree} secondes" if duree else ""),
        f"- Vues au total : {l['vues']}",
        f"- Vues gagnées en 7 jours : {l['gain_semaine'] if l['gain_semaine'] is not None else 'inconnu'}",
        f"- Vues gagnées en 24 h : {l['gain_jour'] if l['gain_jour'] is not None else 'inconnu'}",
    ]
    if moyenne:
        morceaux.append(f"- Moyenne de vues des vidéos de la chaîne : {moyenne} (cette vidéo en fait {l['mult']:.1f} fois)")
    if l.get("rang"):
        morceaux.append(f"- Place dans le classement France VyouPulse : {l['rang']}")
    return "\n".join(morceaux)


def demander_a_gemini(cle, lien, consigne, morceaux=None):
    """morceaux = None pour toute la vidéo, sinon une liste de (début, fin) en secondes."""
    if morceaux:
        parties = [{"fileData": {"fileUri": lien}, "videoMetadata": {"startOffset": f"{a}s", "endOffset": f"{b}s"}} for a, b in morceaux]
    else:
        parties = [{"fileData": {"fileUri": lien}}]
    corps = {
        "contents": [{"parts": parties + [{"text": consigne}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4,
                             "mediaResolution": "MEDIA_RESOLUTION_LOW"},
    }
    derniere_erreur = None
    for modele in MODELES:
        adresse = f"https://generativelanguage.googleapis.com/v1beta/models/{modele}:generateContent"
        demande = urllib.request.Request(adresse, data=json.dumps(corps).encode("utf-8"),
                                         headers={"Content-Type": "application/json", "x-goog-api-key": cle})
        resultat = None
        for essai in range(ESSAIS_PAR_MODELE):
            try:
                with urllib.request.urlopen(demande, timeout=900) as reponse:
                    resultat = json.load(reponse)
                break
            except urllib.error.HTTPError as erreur:
                texte = erreur.read().decode("utf-8", "replace")
                derniere_erreur = ErreurGemini(f"Gemini ({modele}) a répondu par une erreur {erreur.code} : {texte[:300]}", erreur.code)
                if erreur.code in (429, 500, 503) and essai + 1 < ESSAIS_PAR_MODELE:
                    time.sleep(ATTENTE_SI_SURCHARGE * (essai + 1))   # Gemini surchargé : on attend et on réessaie
                    continue
                if erreur.code in (404, 429, 500, 503):
                    break      # modèle introuvable ou toujours surchargé : on passe au modèle de secours
                raise derniere_erreur
            except urllib.error.URLError as erreur:
                raise ErreurGemini(f"Impossible de joindre Gemini : {erreur.reason}")
        if resultat is None:
            continue
        try:
            texte = resultat["candidates"][0]["content"]["parts"][0]["text"]
            fiche = json.loads(texte)
        except (KeyError, IndexError, ValueError):
            raise ErreurGemini("Réponse de Gemini illisible : " + json.dumps(resultat)[:300])
        fiche = {k: fiche.get(k, "") for k in CLES}
        fiche["modele"] = modele
        return fiche
    raise derniere_erreur or ErreurGemini("Aucun modèle Gemini disponible")


def main():
    dn = page.Donnees()
    if not dn.dates:
        print("Pas encore de relevé, pas d'analyse.")
        return
    d = dn.dates[-1]
    cle = os.environ.get("GEMINI_API_KEY", "").strip()
    if not cle:
        ecrire_json(FICHIER_ETAT, {"etat": "en attente de la clé", "detail": "la clé GEMINI_API_KEY n'est pas encore dans le coffre-fort de GitHub", "maj_le": d})
        print("Analyses : en attente de la clé Gemini.")
        return
    chemin = os.path.join(DOSSIER_ANALYSES, f"{d}.json")
    deja = {f["video_id"]: f for f in lire_json(chemin, {}).get("fiches", []) if not f.get("erreur")}
    fiches = []
    erreurs = 0
    partielles = 0
    for n, l in enumerate(choisir_videos(dn, d)):
        if l["id"] in deja:          # déjà analysée aujourd'hui : on ne repaie pas
            fiches.append(deja[l["id"]])
            continue
        if n and fiches:
            time.sleep(PAUSE_ENTRE_VIDEOS)
        marche = l["cas"] == "marche"
        consigne = GRILLE.format(
            question="pourquoi elle fait partie des vidéos qui gagnent le plus de vues en France cette semaine." if marche
            else "pourquoi elle fait beaucoup moins de vues que les autres vidéos de sa chaîne.",
            verbe="marche" if marche else "marche moins bien que d'habitude",
            chiffres=texte_chiffres(dn, l), aujourdhui=d)
        fiche = {"video_id": l["id"], "cas": l["cas"], "titre": l["titre"], "chaine": l["chaine"],
                 "rubrique": l["rubrique"], "format": l["format"], "vues": l["vues"], "gain_semaine": l["gain_semaine"],
                 "mult": l["mult"], "rang": l.get("rang"), "date": d}
        try:
            duree = int(dn.suivi.get(l["id"], {}).get("duree_s") or 0)
        except ValueError:
            duree = 0
        lien = page.lien_video(l["id"])
        try:
            fiche.update(demander_a_gemini(cle, lien, consigne))
            fiche["partielle"] = ""
            print(f"Analyse faite (vidéo entière) : {l['titre'][:60]}")
        except ErreurGemini as erreur:
            surcharge = erreur.code in (429, 500, 503)
            if not surcharge and duree > DUREE_MINI_PARTIELLE:
                # la vidéo entière n'est pas passée : on recommence avec le début et la fin
                morceaux = [(0, SECONDES_DEBUT), (duree - SECONDES_FIN, duree)]
                consigne_partielle = consigne + (f"\n\nATTENTION : tu ne vois que les {SECONDES_DEBUT // 60} premières minutes et les "
                                                 f"{SECONDES_FIN // 60} dernières minutes de la vidéo (elle dure {duree // 60} minutes). "
                                                 "Ne commente pas ce que tu n'as pas vu.")
                try:
                    fiche.update(demander_a_gemini(cle, lien, consigne_partielle, morceaux))
                    fiche["partielle"] = (f"Analyse partielle : seulement les {SECONDES_DEBUT // 60} premières et les {SECONDES_FIN // 60} dernières minutes "
                                          f"(vidéo de {duree // 60} min). La vidéo entière a été refusée : {str(erreur)[:120]}")
                    partielles += 1
                    print(f"Analyse PARTIELLE (début + fin) : {l['titre'][:60]}")
                except ErreurGemini as erreur2:
                    fiche["erreur"] = f"Vidéo entière refusée ({str(erreur)[:150]}), puis début + fin refusés ({str(erreur2)[:150]})"
                    erreurs += 1
                    print(f"Analyse impossible ({l['titre'][:40]}) : {erreur2}")
            else:
                fiche["erreur"] = str(erreur)
                erreurs += 1
                print(f"Analyse impossible ({l['titre'][:40]}) : {erreur}")
        fiches.append(fiche)
    ecrire_json(chemin, {"date": d, "fiches": fiches})
    etat = "actif" if erreurs < len(fiches) else "erreur"
    partielles_total = sum(1 for f in fiches if f.get("partielle") and not f.get("erreur"))
    detail = f"{len(fiches) - erreurs} analyses réussies" + (f" (dont {partielles_total} partielle{'s' if partielles_total > 1 else ''} : début + fin)" if partielles_total else "") + f", {erreurs} en erreur"
    ecrire_json(FICHIER_ETAT, {"etat": etat, "detail": detail, "maj_le": d})
    if erreurs == len(fiches) and fiches:
        sys.exit("Toutes les analyses ont échoué.")


if __name__ == "__main__":
    main()
