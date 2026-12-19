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
# La vidéo est TOUJOURS regardée en entier. Une vidéo de plus de 10 minutes est découpée en tranches de 10 minutes
# (chaque tranche tient largement dans la limite gratuite par minute). Gemini analyse chaque tranche
# (ce qui marche, ce qui marche moins), puis il rédige la synthèse à partir de toutes les tranches. Si un seul morceau échoue, pas de fiche du tout :
# on ne publie jamais une analyse faite sur une partie de la vidéo.
SECONDES_PAR_MORCEAU = 600   # tranches de 10 minutes
TRANCHES_EN_MEME_TEMPS = 3   # Gemini met environ 2 minutes par tranche : on en envoie 3 à la fois (3 x 10 min reste sous la limite gratuite)
PAUSE_ENTRE_VIDEOS = 65      # secondes entre deux vidéos
METHODE = "tranches-10min-ton-oral"       # les fiches faites avant cette méthode sont refaites
ESSAIS_PAR_MODELE = 3        # si Gemini est surchargé, on réessaie 3 fois avant de changer de modèle
ATTENTE_SI_SURCHARGE = 30    # secondes d'attente avant un nouvel essai (puis 60)

GRILLE = """Tu es analyste pour VyouPulse, un observatoire indépendant des tendances sur YouTube.
Regarde cette vidéo et explique {question}

TON À RESPECTER (très important) : écris comme un pote qui s'y connaît et qui parle à des gens curieux.
Décontracté, bienveillant, parfois sympa ou drôle, mais sans en faire trop. Phrases courtes, mots de tous les jours,
comme à l'oral. Pas de tournures littéraires ni de mots savants ("cinématographique", "immersif", "dynamique narrative"...) :
dis "on se croirait dans un film" plutôt que "une esthétique cinématographique". Jamais méchant avec le créateur.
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
- "script_60s" : un texte de 60 secondes environ, à la première personne, à lire face caméra pour une vidéo VyouPulse qui explique ce cas, avec le même ton oral et détendu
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
    if l.get("moy_format"):
        morceaux.append(f"- Médiane des vues des {l['nb_format']} derniers {l['mot_format']} de la chaîne (niveau habituel) : {l['moy_format']} "
                        f"(cette vidéo en fait {1 / l['rapport_format']:.0f} fois moins)")
    elif moyenne:
        morceaux.append(f"- Moyenne de vues de toutes les vidéos de la chaîne : {moyenne} (cette vidéo en fait {l['mult']:.1f} fois)")
    if l.get("rang"):
        morceaux.append(f"- Place dans le classement France VyouPulse : {l['rang']}")
    return "\n".join(morceaux)


def demander_a_gemini(cle, consigne, lien=None, morceau=None):
    """Envoie la consigne à Gemini, avec la vidéo (entière, ou le morceau (début, fin) en secondes) ou sans vidéo.
    Renvoie (réponse JSON, modèle utilisé)."""
    parties = []
    if lien:
        partie = {"fileData": {"fileUri": lien}}
        if morceau:
            partie["videoMetadata"] = {"startOffset": f"{morceau[0]}s", "endOffset": f"{morceau[1]}s"}
        parties.append(partie)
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
            return json.loads(texte), modele
        except (KeyError, IndexError, ValueError):
            raise ErreurGemini("Réponse de Gemini illisible : " + json.dumps(resultat)[:300])
    raise derniere_erreur or ErreurGemini("Aucun modèle Gemini disponible")


def mmss(secondes):
    return f"{secondes // 60}:{secondes % 60:02d}"


def duree_lisible(secondes):
    h, m = divmod(secondes // 60, 60)
    return f"{h} h {m:02d} min" if h else f"{m} min {secondes % 60:02d} s"


def analyser_video(cle, l, consigne, duree):
    """Toute la vidéo : d'un coup si elle dure 10 minutes ou moins, sinon tranche par tranche puis synthèse.
    Renvoie (fiche, modèle, comment la vidéo a été regardée, analyses des tranches)."""
    lien = page.lien_video(l["id"])
    if duree <= SECONDES_PAR_MORCEAU:
        reponse, modele = demander_a_gemini(cle, consigne, lien)
        return reponse, modele, "Vidéo regardée en entier, d'un seul tenant", []
    bornes = list(range(0, duree, SECONDES_PAR_MORCEAU))

    def une_tranche(i, debut):
        fin = min(duree, debut + SECONDES_PAR_MORCEAU)
        consigne_morceau = (f"Tu regardes le morceau {i} sur {len(bornes)} (de {mmss(debut)} à {mmss(fin)}) de la vidéo YouTube "
                            f"\"{l['titre']}\" de {l['chaine']}, qui dure {duree_lisible(duree)} en tout.\n"
                            "Analyse cette tranche de façon précise. N'invente rien. Écris à l'oral, décontracté et bienveillant, phrases courtes, "
                            "pas de mots savants ni de tournures littéraires. Réponds en JSON avec ces clés :\n"
                            "- \"resume\" : ce qui se passe dans cette tranche, avec les temps forts et leur minute (3 à 5 phrases)\n"
                            "- \"ce_qui_marche\" : ce qui retient le spectateur dans cette tranche (rythme, humour, émotion, surprise, musique...)\n"
                            "- \"ce_qui_marche_moins\" : ce qui pourrait le faire décrocher (longueurs, répétitions, moments creux...), ou une chaîne vide")
        reponse, _ = demander_a_gemini(cle, consigne_morceau, lien, (debut, fin))
        print(f"  tranche {i}/{len(bornes)} analysée")
        return {"debut": debut, "fin": fin, "resume": reponse.get("resume", ""),
                "ce_qui_marche": reponse.get("ce_qui_marche", ""), "ce_qui_marche_moins": reponse.get("ce_qui_marche_moins", "")}

    # plusieurs tranches à la fois ; si une seule échoue, l'erreur remonte et la fiche n'est pas publiée
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=TRANCHES_EN_MEME_TEMPS) as equipe:
        tranches = list(equipe.map(lambda x: une_tranche(*x), enumerate(bornes, start=1)))
    notes = [f"Tranche {i} ({mmss(t['debut'])} à {mmss(t['fin'])}) :\n- Ce qui se passe : {t['resume']}\n"
             f"- Ce qui marche : {t['ce_qui_marche']}\n- Ce qui marche moins : {t['ce_qui_marche_moins']}"
             for i, t in enumerate(tranches, start=1)]
    time.sleep(5)
    consigne_finale = (consigne + f"\n\nLa vidéo dure {duree_lisible(duree)}. Tu l'as regardée EN ENTIER, en {len(bornes)} tranches de 10 minutes. "
                       "Voici ton analyse, tranche par tranche. Rédige la synthèse à partir de TOUTE la vidéo, pas seulement du début : "
                       "dis ce qui a marché et ce qui a moins marché sur l'ensemble, et à quels moments :\n\n"
                       + "\n\n".join(notes))
    reponse, modele = demander_a_gemini(cle, consigne_finale)
    return reponse, modele, f"Vidéo regardée en entier, en {len(bornes)} tranches de 10 minutes", tranches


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
    # une vidéo déjà analysée aujourd'hui, en entier, n'est pas renvoyée (les anciennes fiches sont refaites)
    deja = {f["video_id"]: f for f in lire_json(chemin, {}).get("fiches", [])
            if not f.get("erreur") and f.get("methode") == METHODE}
    fiches = []
    erreurs = 0
    premier_envoi = True
    for l in choisir_videos(dn, d):
        if l["id"] in deja:
            fiches.append(deja[l["id"]])
            continue
        if not premier_envoi:
            time.sleep(PAUSE_ENTRE_VIDEOS)
        premier_envoi = False
        marche = l["cas"] == "marche"
        consigne = GRILLE.format(
            question="pourquoi elle fait partie des vidéos qui gagnent le plus de vues en France cette semaine." if marche
            else f"pourquoi elle fait beaucoup moins de vues que les autres {l.get('mot_format', 'vidéos')} de sa chaîne.",
            verbe="marche" if marche else "marche moins bien que d'habitude",
            chiffres=texte_chiffres(dn, l), aujourdhui=d)
        try:
            duree = int(dn.suivi.get(l["id"], {}).get("duree_s") or 0)
        except ValueError:
            duree = 0
        fiche = {"video_id": l["id"], "cas": l["cas"], "titre": l["titre"], "chaine": l["chaine"],
                 "rubrique": l["rubrique"], "format": l["format"], "vues": l["vues"], "gain_semaine": l["gain_semaine"],
                 "mult": l["mult"], "rang": l.get("rang"), "date": d, "duree_s": duree, "methode": METHODE,
                 "moy_format": l.get("moy_format"), "nb_format": l.get("nb_format"), "mot_format": l.get("mot_format"),
                 "rapport_format": l.get("rapport_format")}
        if not duree:
            fiche["erreur"] = "Durée de la vidéo inconnue : impossible de garantir qu'elle sera regardée en entier"
            erreurs += 1
            fiches.append(fiche)
            continue
        try:
            reponse, modele, vue, tranches = analyser_video(cle, l, consigne, duree)
            fiche.update({k: reponse.get(k, "") for k in CLES})
            fiche["modele"] = modele
            fiche["vue"] = vue
            fiche["tranches"] = tranches
            print(f"Analyse faite ({vue}) : {l['titre'][:60]}")
        except ErreurGemini as erreur:
            fiche["erreur"] = f"Analyse non publiée : la vidéo n'a pas pu être regardée en entier. {erreur}"
            erreurs += 1
            print(f"Analyse impossible ({l['titre'][:40]}) : {erreur}")
        fiches.append(fiche)
        ecrire_json(chemin, {"date": d, "fiches": fiches})   # enregistré tout de suite : rien n'est perdu si le relevé est coupé
    ecrire_json(chemin, {"date": d, "fiches": fiches})
    etat = "actif" if erreurs < len(fiches) else "erreur"
    ecrire_json(FICHIER_ETAT, {"etat": etat, "detail": f"{len(fiches) - erreurs} analyses réussies (vidéos regardées en entier), {erreurs} en erreur", "maj_le": d})
    if erreurs == len(fiches) and fiches:
        sys.exit("Toutes les analyses ont échoué.")


if __name__ == "__main__":
    main()
