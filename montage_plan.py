"""
VyouPulse - préparation d'un montage commenté (lancé à la main, pas chaque matin)

1. Gemini regarde la vidéo source EN ENTIER, tranche de 10 minutes par tranche, et repère dans chaque tranche
   les meilleurs moments à la seconde près (et les moments faibles qui méritent d'être montrés)
2. Gemini regarde les 7 premières secondes de la vidéo modèle et explique le principe de son ouverture
3. Gemini choisit les séquences pour un montage d'environ 10 minutes, écrit l'ouverture (même principe)
   et le texte que Jérémy lira sur chaque séquence, avec un ton oral et détendu
Résultat : data/montage/<id de la vidéo>.json

Les vidéos sont regardées par Gemini à partir de leur lien YouTube : rien n'est téléchargé ici.
Les réglages viennent des variables VIDEO_SOURCE et VIDEO_MODELE (identifiants YouTube).
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import analyses
import page

SOURCE = os.environ.get("VIDEO_SOURCE", "GWBrQegfVd8").strip()
MODELE = os.environ.get("VIDEO_MODELE", "3kZYnZX5Yog").strip()
DUREE_MONTAGE = 600   # 10 minutes environ
TON = ("TON : écris comme un pote qui s'y connaît. Décontracté, bienveillant, parfois sympa ou drôle sans en faire trop. "
       "Phrases courtes, mots de tous les jours, à l'oral. Pas de tournures littéraires ni de mots savants.")


def objet(x):
    """Gemini répond parfois par une liste au lieu d'un objet : on prend le premier objet."""
    if isinstance(x, list):
        x = next((e for e in x if isinstance(e, dict)), {})
    return x if isinstance(x, dict) else {}


def secondes_ok(x, maxi):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if 0 <= x <= maxi else None


def main():
    cle = os.environ.get("GEMINI_API_KEY", "").strip()
    if not cle:
        sys.exit("La clé GEMINI_API_KEY est introuvable.")
    dn = page.Donnees()
    info = dn.suivi.get(SOURCE, {})
    try:
        duree = int(info.get("duree_s") or 0)
    except ValueError:
        duree = 0
    if not duree:
        sys.exit("Durée de la vidéo source inconnue : elle doit être suivie par VyouPulse.")
    titre, chaine = info.get("titre", SOURCE), info.get("chaine", "")
    lien = page.lien_video(SOURCE)

    # 1. les moments forts et faibles, tranche par tranche
    bornes = list(range(0, duree, analyses.SECONDES_PAR_MORCEAU))

    def une_tranche(debut):
        fin = min(duree, debut + analyses.SECONDES_PAR_MORCEAU)
        consigne = (f"Tu regardes la partie de {analyses.mmss(debut)} à {analyses.mmss(fin)} de la vidéo \"{titre}\" de {chaine}.\n"
                    "Repère les 3 à 5 MEILLEURS moments du contenu : ceux qui font rire, surprennent, font réagir les invités.\n"
                    "INTERDIT : toute publicité, placement de produit, partenariat ou 'collaboration commerciale' (marque, banque, carte, "
                    "code promo, QR code), les génériques et les annonces. Ce ne sont jamais des meilleurs moments.\n"
                    "Pour chaque moment, donne le début et la fin EN SECONDES DEPUIS LE DÉBUT DE CETTE PARTIE (entre 0 et "
                    f"{fin - debut}), chaque moment durant entre 20 et 80 secondes. N'invente rien.\n"
                    "Réponds en JSON : {\"moments\": [{\"debut\": nombre, \"fin\": nombre, \"ce_qui_se_passe\": texte court, \"pourquoi\": texte court}]}")
        reponse, _ = analyses.demander_a_gemini(cle, consigne, lien, (debut, fin))
        liste = reponse if isinstance(reponse, list) else objet(reponse).get("moments", [])
        moments = []
        for m in liste:
            if not isinstance(m, dict):
                continue
            a, b = secondes_ok(m.get("debut"), fin - debut), secondes_ok(m.get("fin"), fin - debut)
            if a is None or b is None or b <= a:
                continue
            moments.append(dict(m, debut=round(debut + a), fin=round(debut + b)))
        print(f"  partie {analyses.mmss(debut)} : {len(moments)} moments")
        return moments

    with ThreadPoolExecutor(max_workers=analyses.TRANCHES_EN_MEME_TEMPS) as equipe:
        tous = [m for liste in equipe.map(une_tranche, bornes) for m in liste]
    tous.sort(key=lambda m: m["debut"])

    # 1bis. chaque moment est revérifié sur son propre extrait (Gemini se trompe parfois de minute) :
    # on garde seulement ce qui n'est pas une pub et qui est vraiment un moment fort
    def verifier(m):
        consigne = ("Regarde cet extrait en entier. Réponds en JSON : {\"ce_qu_on_voit\": description précise et factuelle de ce qui se passe "
                    "et de ce qui se dit, \"publicite\": true si on voit une publicité, un placement de produit, une marque mise en avant, "
                    "un QR code ou la mention 'collaboration commerciale', sinon false, \"note\": de 1 à 10, à quel point c'est un moment fort "
                    "à montrer (drôle, surprenant, réactions spontanées), \"pourquoi\": une phrase}")
        try:
            v, _ = analyses.demander_a_gemini(cle, consigne, lien, (m["debut"], m["fin"]))
            v = objet(v)
        except analyses.ErreurGemini as erreur:
            print(f"  vérification impossible ({analyses.mmss(m['debut'])}) : {erreur}")
            return None
        try:
            note = float(v.get("note") or 0)
        except (TypeError, ValueError):
            note = 0
        garde = v.get("publicite") is not True and note >= 7
        print(f"  {analyses.mmss(m['debut'])} : note {note:.0f}, pub {v.get('publicite')} -> {'gardé' if garde else 'écarté'}")
        return dict(m, verif=v, note=note) if garde else None

    with ThreadPoolExecutor(max_workers=analyses.TRANCHES_EN_MEME_TEMPS) as equipe:
        verifies = [m for m in equipe.map(verifier, tous) if m]
    print(f"  {len(verifies)} moments gardés sur {len(tous)}")

    # 2. le principe de l'ouverture de la vidéo modèle
    consigne_ouverture = ("Regarde uniquement les 7 premières secondes de cette vidéo. Explique précisément comment elle accroche : "
                          "ce qu'on voit, ce qu'on entend, le texte à l'écran, le rythme des plans, la promesse faite au spectateur. "
                          "Puis résume le PRINCIPE réutilisable en une phrase. Réponds en JSON : "
                          "{\"description\": texte, \"plans\": [{\"seconde\": nombre, \"ce_qu_on_voit\": texte, \"ce_qu_on_entend\": texte}], \"principe\": texte}")
    ouverture_modele, _ = analyses.demander_a_gemini(cle, consigne_ouverture, page.lien_video(MODELE), (0, 7))
    ouverture_modele = objet(ouverture_modele)
    print("  ouverture du modèle analysée")

    # 3. le choix des séquences (seulement parmi les moments vérifiés) et les textes à lire
    numerotes = list(enumerate(verifies, start=1))
    liste_moments = "\n".join(f"- moment {n} : de {analyses.mmss(m['debut'])} à {analyses.mmss(m['fin'])} ({m['fin'] - m['debut']} s, note {m['note']:.0f}/10) : "
                              f"{m['verif'].get('ce_qu_on_voit', '')} / {m['verif'].get('pourquoi', '')}" for n, m in numerotes)
    consigne_finale = (f"Tu prépares un montage commenté d'environ {DUREE_MONTAGE // 60} minutes de la vidéo \"{titre}\" de {chaine} "
                       f"(durée {analyses.duree_lisible(duree)}), pour la chaîne VyouPulse qui explique ce qui marche sur YouTube.\n"
                       "Le présentateur, Jérémy, lit un commentaire sur chaque séquence pour que les gens voient la scène et comprennent "
                       "pourquoi ce moment est fort. Entre deux séquences, on fait un effet d'accéléré.\n\n"
                       f"Voici les meilleurs moments de TOUTE la vidéo, vérifiés un par un (avec la description exacte de chaque extrait) :\n{liste_moments}\n\n"
                       f"{TON}\n\n"
                       "Choisis 8 à 12 de ces moments, par leur numéro, en privilégiant les meilleures notes, pour un total d'environ "
                       f"{DUREE_MONTAGE - 60} secondes. Le commentaire doit parler de ce qu'on voit VRAIMENT dans l'extrait (sa description) "
                       "et dire pourquoi ça marche. Aucune pub.\n"
                       "Réponds en JSON : {\"sequences\": [{\"moment\": numéro, \"titre\": titre court et accrocheur (3 à 5 mots), "
                       "\"commentaire\": texte que Jérémy lit (2 à 4 phrases)}], \"ouverture_voix\": ce que Jérémy dit juste après l'intro (2 phrases), "
                       "\"conclusion\": ce que Jérémy dit à la fin (2 à 4 phrases)}")
    choix, modele = analyses.demander_a_gemini(cle, consigne_finale)
    choix = objet(choix)
    par_numero = dict(numerotes)
    sequences = []
    for s in choix.get("sequences", []):
        try:
            m = par_numero[int(s.get("moment"))]
        except (TypeError, ValueError, KeyError):
            continue
        if any(x["debut"] == m["debut"] for x in sequences):
            continue
        sequences.append({"debut": m["debut"], "fin": m["fin"], "type": "fort", "titre": s.get("titre", ""),
                          "commentaire": s.get("commentaire", ""), "ce_qu_on_voit": m["verif"].get("ce_qu_on_voit", ""), "note": m["note"]})
    sequences.sort(key=lambda x: x["debut"])
    plan = {"ouverture": {"voix": choix.get("ouverture_voix", "")}, "sequences": sequences, "conclusion": choix.get("conclusion", "")}
    resultat = {"video": SOURCE, "titre": titre, "chaine": chaine, "duree_s": duree, "modele_ouverture": MODELE,
                "ouverture_modele": ouverture_modele, "moments_reperes": tous, "moments_verifies": verifies, "plan": plan, "modele_ia": modele}
    chemin = os.path.join(page.DOSSIER, "data", "montage", f"{SOURCE}.json")
    analyses.ecrire_json(chemin, resultat)
    total = sum(s["fin"] - s["debut"] for s in sequences)
    print(f"Plan prêt : {len(sequences)} séquences, {total // 60} min {total % 60} s d'images, {len(tous)} moments repérés.")


if __name__ == "__main__":
    main()
