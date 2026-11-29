# ENSIM Trade Center : côté trader

Projet 2 du cours de Business Intelligence (ENSIM, 5e année).
Auteur : **Franck Nana Talom** (trader `franck`).

**Tableau de bord en ligne :** https://jaures-business-intelligence.github.io/ensim-trader/

Ce dépôt contient mon algorithme de trading pour le marché simulé *ENSIM Trade Center*, son automatisation, et le tableau de bord qui me sert à suivre et juger mes décisions.

---

## 1. Le principe

Le marché propose trois produits, **A**, **B** et **C**. À chaque tick (environ toutes les 5 heures), l'organisateur lit mon fichier `decision.json` :

```json
{ "A": -0.855, "B": -0.454, "C": 1.0, "updated_at": "2026-11-29T19:32:49Z" }
```

Chaque valeur est comprise entre −1 et +1 : **+1 = acheter 100 unités**, **−1 = vendre 100 unités**, **0 = ne rien faire**.

Mon dépôt calcule ce fichier automatiquement à partir de l'historique des prix :

```
market.json (organisateur)  ──►  scripts/algorithm.py  ──►  decision.json  ──►  le marché exécute
holdings.json (mes avoirs)  ──┘          │
                                         └──►  docs/data/decision_log.csv  ──►  tableau de bord
holdings des 3 traders de référence ──►  scripts/log_baselines.py  ──►  docs/data/baselines_log.csv
```

---

## 2. Ce que j'ai observé dans les prix

Analyse des 376 premiers ticks (`scripts/explore.py`) :

| Produit | Forme | Indices |
|---|---|---|
| **A** | cycle régulier, sans tendance | oscille entre ≈ 4,3 et ≈ 5,7 autour de 5,0 ; cycle d'environ 50 ticks |
| **B** | tendance à la hausse + vagues | de 8,37 à 12,44 ; volatilité la plus faible (1,5 % par tick) |
| **C** | baisse lente + cycle rapide | de 2,97 à 1,29 ; volatilité la plus forte (4,5 % par tick) |

Le sujet indique que les prix sont construits avec une **tendance** et un **cycle**. Chaque produit a sa propre dose des deux, c'est pourquoi j'utilise des réglages différents par produit.

---

## 3. Ma stratégie : le retour vers la moyenne

Pour chaque produit, je mesure à quel point le prix actuel s'écarte de sa moyenne récente :

```
z = (prix actuel − moyenne des n derniers prix) / écart-type des n derniers prix
signal = − z / k + biais        (borné entre −1 et +1)
```

- **z négatif** : le prix est anormalement bas, je parie qu'il remonte → j'achète.
- **z positif** : le prix est anormalement haut, je parie qu'il redescend → je vends.
- **k** règle la sensibilité (petit k = ordres plus forts).
- **biais** ajoute une légère envie d'acheter (utile pour un produit qui monte).

### Réglages retenus

| Produit | Fenêtre n | k | Biais | Profil | Raison |
|---|---|---|---|---|---|
| A | 50 | 1 | 0 | prudent | la fenêtre correspond à la durée du cycle (≈ 50 ticks) |
| B | 75 | 3 | 0,1 | prudent | une fenêtre longue suit la tendance ; le biais évite de vendre pendant la hausse |
| C | 25 | 1 | 0 | agressif | cycle plus rapide ; j'accepte plus de risque pour viser plus de gain |

### Protections (garde-fous)

- Je garde toujours **50 d'argent en réserve** : un achat trop gros est réduit, pas annulé.
- Je ne vends **jamais plus d'unités que je n'en possède**.
- Si l'historique est trop court pour la fenêtre, le signal vaut 0.

---

## 4. Comment j'ai choisi : tests sur le passé (backtest)

J'ai rejoué l'historique tick par tick : à chaque pas, la règle ne voit que les prix passés. Les données sont coupées en deux :

- **ticks 0 à 249** : je choisis les réglages ;
- **ticks 250 à 375** : je vérifie, sans rien changer.

Une règle n'est retenue que si elle bat « ne rien faire » **dans les deux blocs**.

### Premier test : trois familles de règles (`scripts/backtest.py`)

Gain par rapport à « ne rien faire » (choix / vérification) :

| Produit | Cycle (n = 25) | Tendance (n = 10) | Mélange |
|---|---|---|---|
| A | **+5 205 / +2 598** | −2 155 / −899 | +859 / +485 |
| B | −2 636 / −2 931 | −250 / −161 | +19 / −968 |
| C | **+2 331 / +1 195** | −2 010 / −1 647 | −1 145 / −567 |

La règle de **tendance perd sur les trois produits**. Mon idée de départ était de suivre la tendance de C, parce que ses variations successives sont très corrélées (+0,85). Le test a montré que c'était une erreur : cette corrélation dit seulement que la courbe est lisse, et un cycle est lisse aussi. Sur 10 ticks, la règle de tendance suit des morceaux de cycle qui se retournent.

### Deuxième test : 52 réglages comparés (`scripts/grid.py`)

Fenêtres de 10 à 100, k de 1 à 3, biais de 0 à 0,2, plus des règles de tendance à longue fenêtre. Résultats des réglages retenus :

| Produit | Réglage | Gain (choix) | Gain (vérif.) | Pire chute (vérif.) | Pire chute sans rien faire |
|---|---|---|---|---|---|
| A | n = 50, k = 1 | +7 773 | +4 733 | 5,7 % | 23,9 % |
| B | n = 75, k = 3, biais 0,1 | +2 229 | +1 481 | 2,7 % | 16,9 % |
| C | n = 25, k = 1 | +4 962 | +2 113 | 27,7 % | 39,1 % |

Pour B, le premier test (fenêtre de 25) perdait ; avec une fenêtre longue et un petit biais d'achat, plusieurs réglages voisins gagnent dans les deux blocs. Je préfère un réglage au milieu d'une zone stable plutôt que le meilleur chiffre isolé.

Pour C, j'ai choisi la version agressive : n = 10 donnait +1 829 avec 11,0 % de chute, n = 25 donne +2 113 avec 27,7 %. J'accepte environ 16 % de gain en plus pour un risque 2,5 fois plus grand, en connaissance de cause.

---

## 5. Automatisation

Le workflow `.github/workflows/auto_decide.yml` tourne **toutes les 30 minutes** (et à la demande) :

1. installe Python 3.12 et `requests` ;
2. lance `scripts/algorithm.py` : calcule les signaux, écrit `decision.json` et ajoute une ligne par produit au journal des décisions (une seule fois par tick du marché) ;
3. lance `scripts/log_baselines.py` : note ma valeur totale et celle des trois traders de référence ;
4. commit et pousse les trois fichiers.

Le marché ne lit mon fichier qu'à chaque tick ; tourner plus souvent garantit simplement que la décision est toujours à jour.

---

## 6. Le tableau de bord (`docs/index.html`)

Il répond à trois questions, à chaque tick :

| Question | Indicateurs |
|---|---|
| **Est-ce que je bats les traders de référence ?** | valeur totale dans le temps contre `random_trader`, `random_buyer`, `random_seller` ; écart et rang ; avance sur `random_trader` tick par tick |
| **Mon risque est-il trop élevé ?** | recul depuis mon dernier sommet, pire chute et volatilité de chaque trader, répartition de mon portefeuille |
| **Dois-je changer un réglage ?** | pour chaque produit : prix, moyenne, bande ±1 écart-type, z du moment et mes ordres réels |

Il contient aussi une lecture du jour (une jauge par produit), le **journal des 20 dernières décisions avec leur raison**, un résumé de la stratégie et un glossaire.

### Mes seuils de décision

- **Risque :** à partir de **15 % de chute** depuis un sommet, j'examine ma stratégie. Ce seuil est au-dessus des chutes mesurées dans mes tests pour A et B (5,7 % et 2,7 %), qui représentent l'essentiel de la valeur de mon portefeuille, et proche de ce que « ne rien faire » subit dans le pire cas sur B (16,9 %).
- **Réglages :** je ne change un réglage que si j'ai au moins **10 ticks** enregistrés **et** que je suis resté sous `random_trader` sur chacun d'eux. Moins de ticks, c'est surtout du hasard.

La période de rendu (environ 7 ticks) est trop courte pour déclencher cette deuxième règle : mes réglages restent donc ceux choisis par le backtest. C'est voulu.

---

## 7. Structure du dépôt

```
decision.json                     décision lue par le marché
scripts/
  algorithm.py                    signal, garde-fous, journal des décisions
  log_baselines.py                suivi de ma valeur et des 3 traders de référence
  explore.py                      analyse descriptive des prix
  backtest.py                     premier backtest (cycle / tendance / mélange)
  grid.py                         comparaison de 52 réglages
docs/
  index.html                      tableau de bord (GitHub Pages)
  data/decision_log.csv           journal des décisions (écrit par le workflow)
  data/baselines_log.csv          valeur totale de chaque trader par tick
.github/workflows/auto_decide.yml automatisation
```

### Lancer en local

```
pip install requests
python scripts/algorithm.py       # recalcule decision.json
python scripts/explore.py         # statistiques des prix
python scripts/backtest.py        # premier backtest
python scripts/grid.py            # comparaison des réglages
```

Attention : lancer `algorithm.py` en local réécrit `decision.json`. Ce fichier ne déclenche des ordres qu'une fois poussé sur GitHub.

---

## 8. Limites

- **Backtest simplifié :** pas de frais, mes ordres ne font pas bouger les prix, chaque produit est testé seul avec 1 000 d'argent et 1 000 unités. Les gains réels seront probablement plus faibles.
- **Risque de chance :** 52 réglages ont été comparés ; plus on en teste, plus l'un peut réussir par hasard. La vérification sur des ticks non utilisés limite ce risque, sans l'annuler.
- **Bloc de vérification court :** 126 ticks, issus du même passé.
- **Historique de performance court :** mes journaux commencent au tick 394 ; avant, seuls les prix sont connus.
- **C, version agressive :** au moment du lancement, C était sous son ancien minimum ; la règle achète tant qu'il reste bas par rapport à sa moyenne récente.

---

## 9. Difficultés rencontrées

- **Réseau de l'école :** le script du sujet désactive le proxy (`proxies=None`), ce qui bloquait la connexion sur le réseau de l'ENSIM. J'ai retiré cet argument : `requests` utilise alors les réglages réseau du système, et cela fonctionne aussi sur GitHub Actions.
- **Nom du dossier de mes avoirs :** l'adresse du sujet contenait `[YOUR_NAME]` ; mon dossier chez l'organisateur est `franck`.
- **Hypothèse corrigée par les tests :** la règle de tendance que j'envisageais pour C perdait en réalité ; c'est le backtest qui m'a fait changer d'avis.
- **Workflow :** une première version exécutait l'algorithme deux fois par passage ; je l'ai nettoyée.
- **Historique des avoirs :** les fichiers de l'organisateur ne donnent que l'état actuel. J'ai donc ajouté des journaux (`decision_log.csv`, `baselines_log.csv`) pour pouvoir tracer la performance et le risque dans le temps.
