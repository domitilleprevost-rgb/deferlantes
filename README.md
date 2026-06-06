# voile-generator

Générateur de fausses données de navigation et de configuration de voiles, pour la course au large. À partir d'une date de début et d'une date de fin, il simule le vent toutes les 30 minutes et choisit, pour chaque mesure, un jeu complet de réglages cohérents : voile d'avant, foc, grande voile, ballasts, bastaque, safrans et matossage.

Utile pour générer des jeux de données synthétiques (démo, prototypage de modèles de prédiction de voile, tests).

## Installation

```bash
git clone <url-du-repo>
cd voile-generator
pip install -r requirements.txt
```

## Utilisation

```bash
python generer_voiles.py <date_debut> <date_fin> [--out fichier.csv] [--seed N]
```

Exemples :

```bash
python generer_voiles.py 2026-07-01 2026-07-08
python generer_voiles.py 2026-07-01 2026-07-08 --out data.csv --seed 42
```

| Argument | Description |
|---|---|
| `date_debut`, `date_fin` | `YYYY-MM-DD` ou `YYYY-MM-DD HH:MM` |
| `--out` | fichier CSV de sortie (défaut `voile_dataset.csv`) |
| `--seed` | graine aléatoire pour reproduire un tirage |

**Garde-fous :** la date de fin doit être postérieure au début et la période ne peut pas dépasser **20 jours**.

Les fonctions sont aussi importables :

```python
from generer_voiles import generer_dataset
df = generer_dataset("2026-07-01", "2026-07-08", seed=42)
```

## Données produites

Un exemple de sortie (5 jours) est fourni dans [`examples/voile_dataset.csv`](examples/voile_dataset.csv).

| Colonne | Description | Valeurs |
|---|---|---|
| `datetime` | horodatage, pas de 30 min | |
| `wind_speed_kt` | force du vent (nœuds) | 3–45 |
| `wind_angle_deg` | angle du vent relatif au bateau (TWA) | 0 (nez) – 180 (arrière) |
| `sail` | voile d'avant | FRO, GNK, A2, A2.5, A4, A6 |
| `staysail` | foc / trinquette | J1, J2, J3 |
| `mainsail` | grande voile | Haute, Ris 1, Ris 2, Ris 3 |
| `ballasts` | remplissage des ballasts | `n Au vent` / `n Sous le vent` (n = 1–3) |
| `bastaque` | tension de bastaque | Config 0–3 |
| `safrans` | safrans | All down, One up |
| `matossage` | empilage du matériel | Avant/Bench × au vent/sous le vent |

## Comment ça marche

### Génération du vent

La direction *réelle* du vent (cap compas) et le cap du bateau ne sont pas modélisés : on simule directement le **TWA** (angle relatif), car c'est lui qui pilote les réglages.

- **Force** : processus à retour à la moyenne (moyenne de période ~10–18 kt) avec coups de vent / accalmies occasionnels, borné 3–45 kt.
- **Angle (TWA)** : marche aléatoire bornée 0–180° (pas d'amure bâbord/tribord).

Chaque exécution diffère ; `--seed` fige le tirage.

### Choix des réglages

Tout repose sur des **tables de crossover** (force × angle). Le principe : la force du vent pilote, l'angle choisit le *type* de voile d'avant et décale les seuils. Dans les zones où deux configurations sont compatibles, le choix est **probabiliste** (un peu de variabilité réaliste plutôt qu'un seuil net).

**Voile d'avant** — table TWA × vent :

| TWA \ vent | <10 | 10–15 | 15–22 | 22–32 | ≥32 |
|---|---|---|---|---|---|
| 0–55° | FRO | FRO 80 / GNK 20 | FRO 60 / GNK 40 | GNK | GNK |
| 55–75° | FRO 70 / GNK 30 | FRO 50 / GNK 50 | GNK 80 / FRO 20 | GNK | GNK |
| 75–100° | GNK | GNK | GNK | GNK | A4 |
| 100–130° | A2 | A2 60 / A2.5 40 | A2.5 70 / A2 30 | A4 | A6 |
| 130–180° | A2 | A2 60 / A2.5 40 | A2.5 70 / A2 30 | A4 | A6 |

**Foc (staysail)** — selon la force, J1 conditionné à TWA > 50° :
J1 (<13 kt), recouvrement J1/J2 (13–17), J2 (17–23), recouvrement J2/J3 (23–27), J3 (≥27).

**Grande voile** — seuils plus bas au près (16/23/30 kt) qu'au portant (20/27/34 kt), avec bandes de ±2 kt entre ris voisins.

**Ballasts** — côté au vent si TWA < 110° sinon sous le vent (recouvrement 100–120°) ; niveau 1/2/3 selon la force (seuils 18 et 28 kt, recouvrements ±2).

**Bastaque** — Config 0→3 selon la force (seuils 12/20/30 kt, recouvrements ±2).

**Safrans** — All down au près, One up en ouvrant l'angle (recouvrement 60–80°).

**Matossage** — Avant (<18 kt) / Bench (≥18 kt) × au vent (<110°) / sous le vent (≥110°), avec recouvrements sur les deux axes.

Une grille de crossover colorée de la voile d'avant est disponible dans [`docs/crossover_voile_avant.html`](docs/crossover_voile_avant.html).

## Limites connues

- Pas de direction vraie du vent (TWD) ni de cap bateau ; seul le TWA relatif est simulé.
- Pas d'amure (bâbord/tribord) : TWA borné 0–180°.
- Pas de modèle de mer, de courant, ni de transitions « manœuvre ».

## Licence

MIT — voir [LICENSE](LICENSE).
