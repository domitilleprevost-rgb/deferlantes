#!/usr/bin/env python3
"""
Generateur de fausses donnees de navigation + choix de voiles.

Donne une date de debut et une date de fin (max 20 jours) ; le script produit
une mesure toutes les 30 minutes avec :
  - wind_speed_kt   : force du vent (noeuds)
  - wind_angle_deg  : angle du vent / TWA (0 = pile dans le nez, 180 = vent arriere)
  - sail            : voile d'avant (FRO, GNK, A2, A2.5, A4, A6)
  - staysail        : foc / trinquette (J1, J2, J3)
  - mainsail        : grande voile (Haute, Ris 1, Ris 2, Ris 3)
  - ballasts        : remplissage des ballasts (n Au vent / n Sous le vent)
  - bastaque        : tension de bastaque (Config 0 a 3)
  - safrans         : safrans (All down / One up)
  - matossage       : empilage du materiel (Avant/Bench x au vent/sous le vent)

Les voiles sont choisies via des tables de crossover, avec un peu d'aleatoire
dans les zones de recouvrement (FRO/GNK, A2/A2.5, J1/J2, J2/J3, ris voisins).

Usage :
    python generer_voiles.py 2026-06-01 2026-06-10
    python generer_voiles.py 2026-06-01 2026-06-10 --out data.csv --seed 42
"""
import argparse
import sys
import numpy as np
import pandas as pd

MAX_JOURS = 20
PAS = "30min"


# --------------------------------------------------------------------------
# 1. Generation du vent (force + angle) : marche aleatoire avec retour a la moyenne
# --------------------------------------------------------------------------
def generer_vent(n, rng):
    """Cree une serie coherente de force et d'angle du vent."""
    # --- Force du vent : processus a retour a la moyenne + "systemes meteo" ---
    moyenne = rng.uniform(10, 18)            # vent moyen de la periode
    wind = np.empty(n)
    w = rng.uniform(8, 15)
    for i in range(n):
        # retour vers la moyenne + bruit
        w += 0.05 * (moyenne - w) + rng.normal(0, 1.0)
        # de temps en temps, un coup de vent ou une accalmie
        if rng.random() < 0.01:
            w += rng.normal(0, 6)
        wind[i] = w
    wind = np.clip(wind, 3, 45).round(1)

    # --- Angle du vent (TWA) : marche aleatoire bornee 0-180 ---
    angle = np.empty(n)
    a = rng.uniform(40, 140)
    for i in range(n):
        a += rng.normal(0, 4)
        # tendance douce a revenir vers des allures "utiles"
        if a < 0 or a > 180:
            a = float(np.clip(a, 0, 180))
        angle[i] = a
    angle = np.clip(angle, 0, 180).round(0).astype(int)

    return wind, angle


# --------------------------------------------------------------------------
# 2. Choix des voiles (tables de crossover + recouvrements probabilistes)
# --------------------------------------------------------------------------
def _choice(rng, d):
    return rng.choice(list(d), p=list(d.values()))


WIND_EDGES = [0, 10, 15, 22, 32, 999]
ANGLE_EDGES = [0, 55, 75, 100, 130, 181]
ANGLE_LABELS = ["0-55", "55-75", "75-100", "100-130", "130-180"]

# Voile d'avant : chaque case = distribution sur les voiles compatibles
CROSS_VOILE = {
    "0-55":    [{"FRO": 1.0}, {"FRO": .8, "GNK": .2}, {"FRO": .6, "GNK": .4}, {"GNK": 1.0}, {"GNK": 1.0}],
    "55-75":   [{"FRO": .7, "GNK": .3}, {"FRO": .5, "GNK": .5}, {"GNK": .8, "FRO": .2}, {"GNK": 1.0}, {"GNK": 1.0}],
    "75-100":  [{"GNK": 1.0}, {"GNK": 1.0}, {"GNK": 1.0}, {"GNK": 1.0}, {"A4": 1.0}],
    "100-130": [{"A2": 1.0}, {"A2": .6, "A2.5": .4}, {"A2.5": .7, "A2": .3}, {"A4": 1.0}, {"A6": 1.0}],
    "130-180": [{"A2": 1.0}, {"A2": .6, "A2.5": .4}, {"A2.5": .7, "A2": .3}, {"A4": 1.0}, {"A6": 1.0}],
}


def choisir_voile(twa, tws, rng):
    wi = min(max(np.digitize([tws], WIND_EDGES)[0] - 1, 0), 4)
    ai = min(max(np.digitize([twa], ANGLE_EDGES)[0] - 1, 0), 4)
    return _choice(rng, CROSS_VOILE[ANGLE_LABELS[ai]][wi])


def choisir_staysail(twa, tws, rng):
    if tws < 13:
        return "J1" if twa > 50 else "J2"
    if tws < 17:                       # recouvrement J1/J2
        return _choice(rng, {"J1": .5, "J2": .5}) if twa > 50 else "J2"
    if tws < 23:
        return "J2"
    if tws < 27:                       # recouvrement J2/J3
        return _choice(rng, {"J2": .5, "J3": .5})
    return "J3"


def choisir_gv(twa, tws, rng, w=2):
    s1, s2, s3 = (16, 23, 30) if twa < 90 else (20, 27, 34)
    if tws < s1 - w: return "Haute"
    if tws < s1 + w: return _choice(rng, {"Haute": .5, "Ris 1": .5})
    if tws < s2 - w: return "Ris 1"
    if tws < s2 + w: return _choice(rng, {"Ris 1": .5, "Ris 2": .5})
    if tws < s3 - w: return "Ris 2"
    if tws < s3 + w: return _choice(rng, {"Ris 2": .5, "Ris 3": .5})
    return "Ris 3"


# --------------------------------------------------------------------------
# 2 bis. Autres configurations de reglage
# --------------------------------------------------------------------------
def choisir_ballasts(twa, tws, rng):
    """Ballasts : cote au vent au pres/reaching, sous le vent au portant ;
    niveau croissant avec la force du vent. Recouvrements autour de 110 deg
    (cote) et de 18 / 28 kt (niveau)."""
    if twa < 100:
        cote = "Au vent"
    elif twa < 120:
        cote = _choice(rng, {"Au vent": .5, "Sous le vent": .5})
    else:
        cote = "Sous le vent"
    if tws < 16:
        niveau = 1
    elif tws < 20:
        niveau = _choice(rng, {1: .5, 2: .5})
    elif tws < 26:
        niveau = 2
    elif tws < 30:
        niveau = _choice(rng, {2: .5, 3: .5})
    else:
        niveau = 3
    return f"{niveau} {cote}"


def choisir_bastaque(tws, rng, w=2):
    """Tension de bastaque : plus de vent -> config plus tendue.
    Bande de recouvrement de +/-w kt autour de chaque seuil (12, 20, 30)."""
    if tws < 12 - w: return "Config 0"
    if tws < 12 + w: return _choice(rng, {"Config 0": .5, "Config 1": .5})
    if tws < 20 - w: return "Config 1"
    if tws < 20 + w: return _choice(rng, {"Config 1": .5, "Config 2": .5})
    if tws < 30 - w: return "Config 2"
    if tws < 30 + w: return _choice(rng, {"Config 2": .5, "Config 3": .5})
    return "Config 3"


def choisir_safrans(twa, rng):
    """Au pres les deux safrans dedans ; en ouvrant l'angle on releve
    le safran au vent. Recouvrement entre 60 et 80 deg."""
    if twa < 60:
        return "All down"
    if twa < 80:
        return _choice(rng, {"All down": .5, "One up": .5})
    return "One up"


def choisir_matossage(twa, tws, rng):
    """Empilage : avant au petit temps / bench (arriere) dans la brise ;
    au vent au pres-reaching, sous le vent au portant. Recouvrements autour
    de 18 kt (avant/bench) et de 110 deg (cote)."""
    if tws < 16:
        avant_arriere = "Avant"
    elif tws < 20:
        avant_arriere = _choice(rng, {"Avant": .5, "Bench": .5})
    else:
        avant_arriere = "Bench"
    if twa < 100:
        cote = "au vent"
    elif twa < 120:
        cote = _choice(rng, {"au vent": .5, "sous le vent": .5})
    else:
        cote = "sous le vent"
    return f"{avant_arriere} {cote}"


# --------------------------------------------------------------------------
# 3. Assemblage
# --------------------------------------------------------------------------
def generer_dataset(debut, fin, seed=None):
    debut = pd.Timestamp(debut)
    fin = pd.Timestamp(fin)
    if fin <= debut:
        raise ValueError("La date de fin doit etre posterieure a la date de debut.")
    duree_jours = (fin - debut).total_seconds() / 86400
    if duree_jours > MAX_JOURS:
        raise ValueError(f"Periode trop longue ({duree_jours:.1f} j) : maximum {MAX_JOURS} jours.")

    rng = np.random.default_rng(seed)
    idx = pd.date_range(debut, fin, freq=PAS)
    n = len(idx)

    wind, angle = generer_vent(n, rng)
    df = pd.DataFrame({"datetime": idx, "wind_speed_kt": wind, "wind_angle_deg": angle})
    df["sail"]     = df.apply(lambda r: choisir_voile(r.wind_angle_deg, r.wind_speed_kt, rng), axis=1)
    df["staysail"] = df.apply(lambda r: choisir_staysail(r.wind_angle_deg, r.wind_speed_kt, rng), axis=1)
    df["mainsail"] = df.apply(lambda r: choisir_gv(r.wind_angle_deg, r.wind_speed_kt, rng), axis=1)
    df["ballasts"]  = df.apply(lambda r: choisir_ballasts(r.wind_angle_deg, r.wind_speed_kt, rng), axis=1)
    df["bastaque"]  = df.apply(lambda r: choisir_bastaque(r.wind_speed_kt, rng), axis=1)
    df["safrans"]   = df.apply(lambda r: choisir_safrans(r.wind_angle_deg, rng), axis=1)
    df["matossage"] = df.apply(lambda r: choisir_matossage(r.wind_angle_deg, r.wind_speed_kt, rng), axis=1)
    return df


def main():
    p = argparse.ArgumentParser(description="Genere de fausses donnees de vent + choix de voiles (pas de 30 min).")
    p.add_argument("debut", help="Date de debut (ex: 2026-06-01 ou '2026-06-01 08:00')")
    p.add_argument("fin", help="Date de fin (max 20 jours apres le debut)")
    p.add_argument("--out", default="voile_dataset.csv", help="Fichier CSV de sortie")
    p.add_argument("--seed", type=int, default=None, help="Graine aleatoire (pour reproduire)")
    args = p.parse_args()

    try:
        df = generer_dataset(args.debut, args.fin, seed=args.seed)
    except ValueError as e:
        print(f"Erreur : {e}", file=sys.stderr)
        sys.exit(1)

    df.to_csv(args.out, index=False)
    print(f"{len(df)} lignes ecrites dans {args.out} "
          f"({df.datetime.iloc[0]} -> {df.datetime.iloc[-1]})")


if __name__ == "__main__":
    main()
