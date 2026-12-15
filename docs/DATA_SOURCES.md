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
