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
                    "Repère les 2 à 4 meilleurs moments (ceux qui font rire, surprennent, accrochent) et 0 à 2 moments faibles "
                    "(longueur, moment creux) qu'il serait intéressant de montrer pour expliquer ce qui marche ou pas.\n"
                    "Pour chaque moment, donne le début et la fin EN SECONDES DEPUIS LE DÉBUT DE CETTE PARTIE (entre 0 et "
                    f"{fin - debut}), chaque moment durant entre 15 et 75 secondes. N'invente rien.\n"
                    "Réponds en JSON : {\"moments\": [{\"debut\": nombre, \"fin\": nombre, \"type\": \"fort\" ou \"faible\", "
                    "\"ce_qui_se_passe\": texte court, \"pourquoi\": texte court}]}")
        reponse, _ = analyses.demander_a_gemini(cle, consigne, lien, (debut, fin))
        moments = []
        for m in reponse.get("moments", []):
            a, b = secondes_ok(m.get("debut"), fin - debut), secondes_ok(m.get("fin"), fin - debut)
            if a is None or b is None or b <= a:
                continue
            moments.append(dict(m, debut=round(debut + a), fin=round(debut + b)))
        print(f"  partie {analyses.mmss(debut)} : {len(moments)} moments")
        return moments

    with ThreadPoolExecutor(max_workers=analyses.TRANCHES_EN_MEME_TEMPS) as equipe:
        tous = [m for liste in equipe.map(une_tranche, bornes) for m in liste]
    tous.sort(key=lambda m: m["debut"])

    # 2. le principe de l'ouverture de la vidéo modèle
    consigne_ouverture = ("Regarde uniquement les 7 premières secondes de cette vidéo. Explique précisément comment elle accroche : "
                          "ce qu'on voit, ce qu'on entend, le texte à l'écran, le rythme des plans, la promesse faite au spectateur. "
                          "Puis résume le PRINCIPE réutilisable en une phrase. Réponds en JSON : "
                          "{\"description\": texte, \"plans\": [{\"seconde\": nombre, \"ce_qu_on_voit\": texte, \"ce_qu_on_entend\": texte}], \"principe\": texte}")
    ouverture_modele, _ = analyses.demander_a_gemini(cle, consigne_ouverture, page.lien_video(MODELE), (0, 7))
    print("  ouverture du modèle analysée")

    # 3. le choix des séquences et les textes à lire
    liste_moments = "\n".join(f"- de {analyses.mmss(m['debut'])} à {analyses.mmss(m['fin'])} ({m['fin'] - m['debut']} s, {m.get('type')}) : "
                              f"{m.get('ce_qui_se_passe', '')} / {m.get('pourquoi', '')}" for m in tous)
    consigne_finale = (f"Tu prépares un montage commenté d'environ {DUREE_MONTAGE // 60} minutes de la vidéo \"{titre}\" de {chaine} "
                       f"(durée {analyses.duree_lisible(duree)}), pour la chaîne VyouPulse qui explique ce qui marche et ce qui ne marche pas sur YouTube.\n"
                       "Le présentateur, Jérémy, lit un commentaire sur chaque séquence pour que les gens voient la scène et comprennent "
                       "la force ou la faiblesse du moment. Entre deux séquences, on fait un effet d'accéléré.\n\n"
                       f"Voici les moments repérés dans TOUTE la vidéo :\n{liste_moments}\n\n"
                       f"Voici comment s'ouvre une vidéo modèle qui accroche très bien (7 premières secondes) :\n{json.dumps(ouverture_modele, ensure_ascii=False)}\n\n"
                       f"{TON}\n\n"
                       "Choisis 8 à 12 séquences parmi ces moments (tu peux raccourcir un moment, jamais l'allonger), dans l'ordre de la vidéo, "
                       f"pour un total d'environ {DUREE_MONTAGE - 60} secondes d'images. Mets surtout des moments forts, et 1 ou 2 moments faibles. "
                       "Écris une ouverture de 7 secondes qui applique le MÊME PRINCIPE que la vidéo modèle, avec les images de cette vidéo.\n"
                       "Réponds en JSON : {\"titre_montage\": texte, \"ouverture\": {\"principe\": texte, \"plans\": [{\"debut\": secondes dans la vidéo source, "
                       "\"fin\": secondes, \"texte_ecran\": texte court ou vide}], \"voix\": texte que Jérémy dit pendant l'ouverture}, "
                       "\"sequences\": [{\"debut\": secondes, \"fin\": secondes, \"type\": \"fort\" ou \"faible\", \"titre\": texte court, "
                       "\"commentaire\": texte que Jérémy lit (2 à 5 phrases)}], \"conclusion\": texte que Jérémy dit à la fin (3 à 5 phrases)}")
    plan, modele = analyses.demander_a_gemini(cle, consigne_finale)
    # garde-fous : les séquences doivent être dans la vidéo
    sequences = []
    for s in plan.get("sequences", []):
        a, b = secondes_ok(s.get("debut"), duree), secondes_ok(s.get("fin"), duree)
        if a is not None and b is not None and b > a:
            sequences.append(dict(s, debut=round(a), fin=round(b)))
    plan["sequences"] = sequences
    resultat = {"video": SOURCE, "titre": titre, "chaine": chaine, "duree_s": duree, "modele_ouverture": MODELE,
                "ouverture_modele": ouverture_modele, "moments_reperes": tous, "plan": plan, "modele_ia": modele}
    chemin = os.path.join(page.DOSSIER, "data", "montage", f"{SOURCE}.json")
    analyses.ecrire_json(chemin, resultat)
    total = sum(s["fin"] - s["debut"] for s in sequences)
    print(f"Plan prêt : {len(sequences)} séquences, {total // 60} min {total % 60} s d'images, {len(tous)} moments repérés.")


if __name__ == "__main__":
    main()
