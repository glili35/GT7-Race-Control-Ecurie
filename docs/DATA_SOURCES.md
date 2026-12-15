# Données des circuits et des virages

Les fichiers embarqués proviennent du dépôt communautaire
[GT7 Datalogger Track Data](https://github.com/jbhoorasingh/gt7-datalogger-track-data),
au commit immuable
[`ffbf2410122f6098a283bb7c5f338252bd739dcf`](https://github.com/jbhoorasingh/gt7-datalogger-track-data/tree/ffbf2410122f6098a283bb7c5f338252bd739dcf).
Ils ne sont pas un plan officiel publié par Polyphony Digital ou par les circuits.

## Catalogue et annotations

`circuits_gt7/index.json` conserve les 132 configurations du catalogue source,
dont 90 disposent d'un relevé de bordures téléchargeable. Le fichier n'a pas été
réinterprété : son SHA256 est
`1e20af9f5309b80e49752b57f5ee709d65642ee76b275aebdbc6c2f8190d959e`.

`corners.json` associe les annotations à l'identifiant exact de chaque
configuration. Il contient les 898 ancres réellement publiées pour 69 tracés.
Chaque jeu conserve son URL de bundle à ce commit. Les numéros, noms et
coordonnées X/Z sont recopiés sans inventer les virages absents. Les
63 configurations sans annotation sont déclarées `missing`, ce qui empêche
de reprendre silencieusement une numérotation d'une autre variante ou d'un
ancien cache. Aucun numéro n'est transféré automatiquement à une variante inverse :
une variante inverse n'a des numéros que si la source en publie pour elle.

50 jeux ont autant d'ancres que le nombre de virages déclaré par le catalogue
(par exemple Lago Maggiore Full Course, Monza, Daytona, Mount Panorama,
Sardegna Road Track A ou Suzuka East). Le statut `documented` signifie que ces
repères sont présents dans la source et traçables. Il ne certifie pas une
numérotation officielle.

Les 19 autres jeux portent le statut `partial`, avec une note explicite :

| Configuration | Ancres publiées | Virages du catalogue |
| --- | ---: | ---: |
| Autodrome Lago Maggiore - East End | 9 | 8 |
| Autodrome Lago Maggiore - Centre | 7 | 8 |
| Brands Hatch Grand Prix Circuit | 13 | 9 |
| BB Raceway | 4 | 5 |
| Circuit Gilles-Villeneuve | 16 | 14 |
| Circuit de Sainte-Croix - C (Reverse) | 27 | 24 |
| Circuit de Spa-Francorchamps | 19 | 21 |
| Colorado Springs - Lake | 17 | 15 |
| Colorado Springs - Lake (Reverse) | 17 | 15 |
| Eiger Nordwand | 15 | 11 |
| Eiger Nordwand (Reverse) | 15 | 11 |
| Goodwood Motor Circuit | 9 | 7 |
| Michelin Raceway Road Atlanta | 13 | 12 |
| SUGO International Racing Course | 14 | 13 |
| Suzuka Circuit | 19 | 20 |
| Tsukuba Circuit | 12 | 8 |
| Watkins Glen Long Course | 15 | 11 |
| Watkins Glen Short Course | 11 | 7 |
| Yas Marina Circuit | 17 | 16 |

Le nombre du catalogue ne permet pas à lui seul de compléter, supprimer ou
renuméroter les annotations : la numérotation de la source est conservée. Tous
les points restent ceux de la source ; la rotation et le miroir appliqués à
l'affichage ne modifient pas ces coordonnées.

Le générateur refuse toute ancre située à plus de 50 m des bordures de sa
propre configuration. Ce contrôle détecte notamment une erreur de coordonnées ;
il ne certifie ni le numéro officiel ni l'exhaustivité des virages.

Dans le logiciel, l'onglet pilote indique le virage dont la voiture locale est
la plus proche, uniquement à moins de 90 m d'un repère documenté.

## Lignes de référence

`track_paths.json` fournit des lignes ordonnées en coordonnées GT7, issues de
[`signatures.json`](https://github.com/jbhoorasingh/gt7-datalogger-track-data/blob/ffbf2410122f6098a283bb7c5f338252bd739dcf/signatures.json).
Les relevés `edges` étant non ordonnés, ils ne servent pas à reconstruire ces
polylignes. Une ligne de référence n'indique ni la largeur de la piste ni ses
bordures.

Le filtre embarqué retient **114 configurations**, dont 38 variantes inverses
explicitement liées par la source. Une variante inverse reçoit les mêmes
coordonnées dans l'ordre opposé, avec son identifiant propre et un
`reverse_of_id` explicite. Ce lien ne donne aucun numéro de virage et ne prouve
pas à lui seul le sens réellement parcouru par un pilote.

Les empreintes signalées par la source (longueur différente du catalogue,
absence de ligne ordonnée exploitable) sont exclues du pack de lignes, avec leurs
variantes inverses. Le générateur refuse aussi tout saut adjacent supérieur à
100 m, pour ne pas dessiner un raccord sans relevé. Une ligne dont les extrémités
sont éloignées reste ouverte : son dernier point n'est pas relié artificiellement
au premier.
Une bordure réellement relevée et installée reste utilisable indépendamment de
ce filtre des lignes de référence.

Les 114 lignes et les 90 relevés de bordures couvrent ensemble 126
configurations distinctes. Les données ne constituent donc pas une couverture
intégrale de toutes les cartes ni de tous les virages de GT7.

## Complément de numérotation (plans publiés)

`corners_supplement.json` ajoute des numéros de virage pour six configurations
que la bibliothèque communautaire ne numérote pas. Il n'est utilisé que si
l'overlay principal n'a aucun repère pour l'identifiant GT7 concerné ; un
fichier illisible est ignoré sans toucher au reste du catalogue.

Méthode : le plan SVG publié est recalé sur la ligne de référence GT7 par une
similitude (rotation, échelle, symétrie éventuelle) aux moindres carrés. Chaque
numéro est ensuite projeté sur le point de la ligne GT7 le plus proche, puis
contrôlé à l'œil sur une superposition avec des repères tous les 100 m. Seuls
la position du numéro sur le tour et le nom du virage sont conservés ; aucun
tracé du plan n'est embarqué. `alignment_error_m` donne l'écart moyen du
recalage. Les numéros restent ceux du circuit réel, pas une numérotation
officielle de Polyphony Digital.

| Configuration | Plan (Wikimedia Commons) | Auteur | Licence | Écart |
|---|---|---|---|---|
| Fuji International Speedway | [Circuit_Fuji.svg](https://commons.wikimedia.org/wiki/File:Circuit_Fuji.svg) | Rumbin | Domaine public | 4,6 m |
| WeatherTech Raceway Laguna Seca | [Laguna_Seca.svg](https://commons.wikimedia.org/wiki/File:Laguna_Seca.svg) | Will Pittenger | CC BY-SA 3.0 | 3,8 m |
| Red Bull Ring | [Spielberg_bare_map_numbers_contextless_2021_corner_names.svg](https://commons.wikimedia.org/wiki/File:Spielberg_bare_map_numbers_contextless_2021_corner_names.svg) | HumanBodyPiloter5 | CC BY-SA 4.0 | 5,5 m |
| Nürburgring GP | [Nürburgring_-_Grand-Prix-Strecke.svg](https://commons.wikimedia.org/wiki/File:N%C3%BCrburgring_-_Grand-Prix-Strecke.svg) | Will Pittenger | Domaine public | 8,6 m |
| Monza sans chicane | [Monza_track_map.svg](https://commons.wikimedia.org/wiki/File:Monza_track_map.svg) | Will Pittenger | CC BY-SA 3.0 | 4,2 m |
| Barcelona-Catalunya GP | [Formula1_Circuit_Catalunya_2021.svg](https://commons.wikimedia.org/wiki/File:Formula1_Circuit_Catalunya_2021.svg) | GabrielStella | CC BY-SA 3.0 | 4,8 m |

Particularités : Laguna Seca garde les repères 8 et 8a du Corkscrew ; le
Nürburgring GP est numéroté de 1 à 15 comme le plan du circuit (le catalogue
annonce 17) ; Monza sans chicane commence au virage 3 ; l'épingle 10 de
Barcelone est plus serrée dans GT7 que sur le plan 2021.

## Secteurs

Le paquet de télémétrie GT7 ne contient **aucun numéro ni temps de secteur**.
Le manuel officiel de GT7 confirme que le jeu affiche les meilleurs temps par
secteur et un temps optimal (« OPT. ») dans l'ATH, l'écran multifonction et les
données de pilotage du contre-la-montre
([manuel GT7 : course](https://www.gran-turismo.com/us/gt7/manual/race/02)) ;
le nombre de secteurs dépend du circuit (2 sur la capture officielle de
BB Raceway). Polyphony Digital ne publie pas la position de ces limites.

`sectors.json` est donc généré par `scripts/build_sector_data.py` à partir des
limites saisies à la main dans les bundles de la même source communautaire
(CC0) : 90 configurations ont une ligne d'arrivée, 61 ont des limites de
secteur. Elles sont marquées « bibliothèque communautaire, à vérifier » ; elles
peuvent différer du jeu (la bibliothèque donne 3 secteurs à BB Raceway).

`sectors_ingame.json` contient les secteurs **relevés dans GT7**, produits par
`scripts/build_ingame_sectors.py` à partir de deux dépôts indépendants :

- [eincode/gt7-telemetry-server](https://github.com/eincode/gt7-telemetry-server)
  au commit `973912d7a35f92cbdf4416c797f9cf287849b542` (27 tracés) ;
- [Nikhil-1421/gt7-endurance-dashboard](https://github.com/Nikhil-1421/gt7-endurance-dashboard)
  au commit `5c1da2b10e4d07de09cf26df50d909302e2f9cea` (34 tracés).

Dans les deux cas, l'auteur a roulé un tour par tracé en notant les temps de
secteur affichés par le jeu, puis placé chaque limite là où se trouvait la
voiture à ce temps. **56 configurations** ont ainsi leurs limites exactes. Sur
les cinq tracés relevés par les deux dépôts, les limites concordent à moins de
5 m ; le générateur refuse tout écart supérieur à 15 m. Toutes les limites
tombent à moins de 11 m des lignes GT7 embarquées.

Le second dépôt publie aussi le **nombre de secteurs affichés par GT7** pour
chaque tracé qui n'en compte pas trois (tableau fourni à son auteur, corrigé
par ses propres sessions dans le jeu) : 7 au Mans, 12 sur la Nordschleife, 15
sur les deux Nürburgring Endurance, 16 sur Nürburgring 24h, 6 à Sainte-Croix A
et C, 2 sur les petits tracés de Lago Maggiore… Un relevé en jeu prime sur ce
tableau (SUGO : 4 secteurs relevés, absent du tableau). Le nombre est connu pour
96 configurations.

Seuls ces faits mesurés sont repris (nombre de secteurs, position des limites,
départ du tour). Aucun code des dépôts n'est exécuté : le tableau est lu comme
un littéral. Ces dépôts ne publient pas de licence ; leurs fichiers ne sont pas
redistribués.

Ordre de priorité dans le logiciel :

1. **Calage sur GT7** : l'utilisateur saisit les temps de secteur lus dans le
   jeu pour un tour ; les limites sont placées sur la trajectoire enregistrée de
   ce tour (la somme doit correspondre au temps du tour à 0,5 s près). Le
   calage est enregistré par circuit.
2. **Secteurs relevés en jeu** (`sectors_ingame.json`) : 56 configurations.
3. Limites de la bibliothèque communautaire, si leur nombre ne contredit pas
   celui du jeu.
4. Nombre de secteurs du jeu connu (30 configurations, dont Le Mans) : secteurs
   de longueur égale, signalés comme approchés. La fenêtre de calage indique ce
   nombre et refuse une saisie incomplète.
5. À défaut, trois tiers de tour, signalés comme tels.

Chronométrage : une limite est le plan perpendiculaire au déplacement passant
par son point (rayon 35 m). Le passage est interpolé entre deux paquets, sur
l'horloge des paquets GT7 (60 par seconde), et le dernier secteur est ajusté
sur le temps de tour officiel de GT7.

## Numérotation dérivée ou calculée

`corners_derived.json` numérote les **49 configurations** restantes qui ont une
ligne GT7 (ou le même tracé qu'une configuration numérotée). Il est produit sans
réseau par `scripts/build_derived_corners.py` et n'est lu qu'en dernier
recours : il ne remplace jamais un repère relevé. Le logiciel affiche
« repris d'un autre tracé du circuit » ou « numérotation calculée sur le tracé
GT7 » sous la carte.

Méthodes, de la plus sûre à la moins sûre :

- `reverse` (22) : sens inverse d'une configuration numérotée ; mêmes virages
  physiques, renumérotés dans le sens de roulage depuis la ligne d'arrivée.
- `alias` (2) : Spa 24h reprend Spa-Francorchamps, la Nordschleife Tourist
  reprend la Nordschleife (même boucle).
- `transfer` (4) : virages repris des autres configurations numérotées du même
  circuit, là où la ligne GT7 passe dessus (Lago Maggiore Est et Ouest, Brands
  Hatch Indy, Barcelone sans chicane).
- `mixed` (15) et `geometry` (6) : virages manquants détectés sur la courbure de
  la ligne GT7 (zones de même sens, fusion des enchaînements, les plus marquées
  d'abord), jusqu'au nombre de virages annoncé par GT7 au maximum. Un virage
  trop peu marqué sur la ligne n'est pas ajouté : certains tracés restent sous ce
  nombre (Autumn Ring : 28 virages détectés pour 42 annoncés).

Contrôle sur les configurations déjà relevées (on masque leurs repères et on les
régénère) : le sens inverse retrouve 91 % des virages et donne le même numéro à
78 % d'entre eux ; la détection géométrique seule retrouve environ 64 % des
virages, mais un virage manqué décale les numéros suivants. Ces numérotations
sont donc des repères pratiques, pas des relevés. Les noms ne sont repris que
s'ils viennent d'un relevé ; Brands Hatch Indy reçoit les noms publics de ses
cinq virages.

Au total, 124 des 132 configurations ont des numéros de virage. Les huit
autres n'ont ni ligne GT7 ni tracé identique dans les données : Barcelone
National et Rallycross, Fuji court, Northern Isle, Nürburgring Endurance,
Endurance II et Sprint, Red Bull Ring court.

Secteurs : une configuration sans ligne d'arrivée relevée utilise le premier
point de sa ligne GT7 (un tour relevé commence sur la ligne d'arrivée), ce qui
donne au moins des tiers de tour à 120 configurations.

## Licences et reconstruction

Les bordures, le catalogue et les annotations de virages de cette source sont
placés sous CC0 1.0. La notice originale complète est embarquée dans
`circuits_gt7/LICENSE-CC0.txt`.

Les lignes de référence utilisent les captures de
[`zetetos/gt-telemetry`](https://github.com/zetetos/gt-telemetry), sous licence MIT,
copyright 2024 vwhitteron. Cette provenance concerne **toutes** les lignes, y
compris celles dont le champ `provenance` est `survey` : le générateur source
emprunte leur ordre aux captures du dossier `vendor/`. Le texte MIT original est
conservé intégralement dans `circuits_gt7/LICENSE-MIT-reference-laps.txt` et doit
accompagner ces données lors de leur redistribution.

Le script local `scripts/build_circuit_data.py` reconstruit les fichiers sans
accès réseau. Le dossier source doit contenir l'index, les signatures, les
bundles `tracks/`, `LICENSE` et `vendor/gt-telemetry-LICENSE` de ce commit :

```sh
python scripts/build_circuit_data.py --source-dir SOURCE_LOCALE --output-dir circuits_gt7 --revision ffbf2410122f6098a283bb7c5f338252bd739dcf
```

Le script conserve les identifiants exacts, refuse les coordonnées invalides,
les doublons et les ancres éloignées de leurs bordures, applique les exclusions
de qualité et recopie les notices. Les
fichiers téléchargés dans le profil d'un utilisateur ne sont jamais une entrée
de cette reconstruction.
