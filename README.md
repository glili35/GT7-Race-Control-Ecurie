# GT7 Race Control Écurie — 0.18.0 Test

Un mur des stands pour suivre **quatre pilotes GT7** en même temps, chacun avec
sa PlayStation et son PC Windows : télémétrie en direct, stratégie carburant
(courses au nombre de tours ou à durée fixe), historique des tours, écarts
entre les voitures et toutes les informations moteur et châssis de GT7. La même application propose un mode
pilote, un mur des stands et une démonstration clairement identifiée.

![Aperçu de l'interface avec quatre voitures et un circuit fictifs](docs/images/demo.png)

## Installer sur Windows

1. Télécharger [l'installateur Windows 0.18.0 Test](https://github.com/glili35/GT7-Race-Control-Ecurie/releases/download/test-v0.18.0/GT7-Race-Control-Ecurie-Setup-0.18.0-test.exe).
2. Le lancer (Windows peut avertir que l'installateur n'est pas signé :
   **Informations complémentaires** puis **Exécuter quand même**).
3. Ouvrir **GT7 Race Control Écurie (Test)** depuis le menu Démarrer.

Python et les bibliothèques sont inclus : aucune installation séparée n'est
nécessaire. L'installation se fait dans le profil de l'utilisateur, sans droits
administrateur. L'archive `Portable` de la
[publication Test](https://github.com/glili35/GT7-Race-Control-Ecurie/releases/tag/test-v0.18.0)
permet aussi un lancement sans installation (extraire tout le ZIP).

Depuis 0.10, la mise à jour est automatique. Depuis 0.8.1 ou 0.9, le bouton
**Mises à jour** installe la nouvelle version. Depuis 0.7 ou 0.8, l'installer
une fois manuellement avec le lien ci-dessus.

## Mises à jour automatiques

À partir de 0.10, le logiciel installé se met à jour tout seul :

1. Il cherche une nouvelle version au démarrage, puis toutes les 30 minutes.
2. Il la télécharge et vérifie sa taille et son empreinte en arrière-plan.
3. Si aucune capture ni réception n'est en cours, un bandeau annonce
   l'installation dans 20 secondes : **Installer maintenant** ou **À la fermeture**.
   L'installation est silencieuse, puis le logiciel redémarre.
4. **Jamais pendant une course** : si une capture ou une réception est active,
   l'installation attend leur arrêt, ou se fait à la fermeture du logiciel.

L'option peut être désactivée dans l'onglet **Mises à jour**, qui permet
toujours une recherche manuelle. Les sessions, circuits, invitations et
réglages sont conservés. Une nouvelle version n'est publiée qu'après les tests
automatiques, la construction et l'installation vérifiée sur Windows.

## Nouveautés de 0.18

- **Messages sur les fiches voiture** : chaque fiche du poste ingénieur montre
  le dernier message envoyé à cette voiture et s'il a été reçu (« reçu ✓ »).
- **Poste pilote simplifié** : seulement la connexion à la PS5 et au poste
  ingénieur, sans carte.

## Nouveautés de 0.17

- **Panneau Carburant** (**Poste ingénieur**) : niveau de chaque voiture sur une
  jauge graduée en tours restants, repère du carburant pour finir,
  consommation moyenne, du dernier tour et du tour en cours, autonomie, plan
  d'arrivée et histogramme des derniers tours.

## Nouveautés de 0.16

- **Panneaux déplaçables** dans **Poste ingénieur** : glisser le titre d'un
  panneau (carte, voiture, message, classement, événements) pour le déplacer,
  le poser contre un autre ou les empiler en onglets ; double-clic pour le
  détacher dans une fenêtre, par exemple sur un second écran. Le menu
  **Panneaux** les affiche ou les masque, **Verrouiller la disposition** évite
  une fausse manœuvre en course, **Disposition par défaut** remet tout en place.
  La disposition est retrouvée au prochain lancement.
- **Interface redessinée** : compte-tours en diodes, rapport et position en
  grand, jauge de carburant, classement de l'écurie et derniers événements.

## Nouveautés de 0.15

- **Messages au pilote** : depuis le poste ingénieur, boutons rapides (BOX,
  POUSSE, TRAFIC…) ou message libre, pour une voiture ou toutes. Le message
  s'affiche en grand chez le pilote et l'ingénieur voit « reçu ✓ ». Chiffré
  comme la télémétrie, en connexion directe comme par le relais.
- **Arrêts au stand et relais** (onglet **Séance**) : arrêt reconnu quand le
  carburant remonte voiture immobile, durée, carburant ajouté, pneus changés
  (probable), temps perdu, et historique des relais de chaque pilote.
- **Fil des événements** (onglet **Séance**) : tête-à-queue, sortie de piste,
  blocage de roue, patinage, arrêts et meilleurs tours, enregistrés dans un
  fichier `evenements_….csv` du dossier des sessions.
- **Analyse virage par virage** (onglet **Virages**) : vitesses d'entrée, mini
  et de sortie, point de freinage, comparés entre pilotes.
- **Rapport de fin de course** : page HTML autonome (graphique des tours,
  relais, consommation, secteurs, virages, événements), créée par un bouton et
  automatiquement à l'arrêt de la réception ou à la fermeture.
- **Application mobile (Android, iPhone, iPad) pour un pilote sans PC** : voir
  [Pilote sur téléphone ou tablette](#pilote-sur-téléphone-ou-tablette).
- Pour les têtes-à-queue, les pilotes doivent aussi passer en 0.15 (la vitesse
  de rotation de la voiture est maintenant transmise). Les versions 0.14 et
  0.15 restent compatibles entre elles.

## Pilote sur téléphone ou tablette

Un pilote sans ordinateur peut utiliser l'application **Race Control Pilote**
(Android, iPhone ou iPad) à la place du logiciel PC :

1. L'ingénieur copie l'invitation de sa voiture (comme pour un pilote PC) et
   l'envoie au pilote.
2. Le pilote colle l'invitation dans l'application, touche **Vérifier la
   liaison**, puis **Démarrer la transmission**.
3. Le téléphone doit être sur le **même Wi-Fi que la PS5** ; l'adresse de la
   console est trouvée automatiquement sur Android, saisie à la main sur iPhone.

Les messages de l'ingénieur s'affichent en grand (vibration, sans son). Sur
Android, la transmission continue écran éteint ; sur iPhone, l'appli doit rester
ouverte (l'écran reste allumé). Distribution par le Play Store (test interne) et
TestFlight, avec mises à jour automatiques : [docs/PLAY_STORE.md](docs/PLAY_STORE.md),
[docs/APP_STORE.md](docs/APP_STORE.md).

## Nouveautés de 0.14

- **Interface entièrement refaite avec Qt** : plus moderne et plus fluide,
  carte lissée, fiches voiture plus lisibles. Rien ne change dans le
  fonctionnement ni dans les réglages.

## Nouveautés de 0.13

- **Secteurs identiques au jeu sur 56 circuits**, avec le vrai nombre de
  secteurs de chaque tracé (relevés à partir des temps de secteur de GT7).
- **Bon nombre de secteurs sur 30 autres**, dont Le Mans (7) et la Nordschleife
  (12), avec des limites approchées : le bouton **Caler sur les secteurs GT7…**
  les rend exactes en une saisie.

## Nouveautés de 0.12

- **Temps par secteur** dans l'onglet Tours et écarts (secteur en cours, écart
  en direct, meilleurs secteurs, tour optimal) et dans l'onglet pilote.
- GT7 ne transmet pas ses secteurs dans la télémétrie : le logiciel utilise les
  limites de la bibliothèque communautaire et propose **Caler sur les secteurs
  GT7…** : saisis les temps de secteur affichés par le jeu pour un tour et les
  limites sont placées exactement au bon endroit.
- **Cartes façon plan officiel** : couleurs par secteur, limites S2/S3, ligne
  d'arrivée et sens de course, numéros de virage à l'extérieur des courbes.
- **Six circuits numérotés en plus** (Fuji, Laguna Seca, Red Bull Ring,
  Nürburgring GP, Monza sans chicane, Barcelona-Catalunya), avec noms des
  virages. Provenance détaillée dans [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
- **Tous les circuits qui ont une carte sont numérotés** (124 configurations sur 132) :
  sens inverses et variantes reprennent les virages relevés, les autres sont
  calculés sur le tracé GT7, et la carte le signale.

## Nouveautés de 0.11

- **Onglet Télémétrie GT7** : toutes les informations envoyées par le jeu pour
  les quatre voitures, côte à côte (moteur, aides au pilotage, pneus, châssis,
  course). Les fiches affichent aussi eau, huile, turbo et aides actives.
- Pour recevoir ces données, les postes pilotes doivent être en 0.11. Un pilote
  0.11 reste compatible avec un ingénieur 0.10 en connexion directe (données de
  base seulement) ; avec le relais, tous les postes doivent être en 0.11.
- **Carte pilote avec numéros de virage** : l'onglet Poste pilote affiche le
  circuit numéroté, la voiture du pilote et le virage où elle se trouve.
- **898 repères de virage sur 69 tracés** (contre 162 sur 12) et 114 cartes
  disponibles hors ligne.

## Nouveautés de 0.10

- **Courses à durée fixe** : ligne **Course** du poste ingénieur. Choisir
  « Durée fixe » et la durée en minutes. Le chrono démarre au passage du
  tour 1 (ou avec le bouton) et peut être recalé sur le temps affiché par GT7.
- **Plan d'arrêt** sur chaque fiche : carburant suffisant jusqu'à l'arrivée,
  ou dernier tour avant l'arrêt, carburant à ajouter et nombre d'arrêts.
- **Onglet Tours et écarts** : temps de chaque tour, meilleur tour, moyenne et
  régularité, écart entre les voitures de l'équipe, export CSV.
- Fiches plus lisibles et bouton **Réduire les réglages** pour donner tout
  l'écran au mur des stands pendant la course.

Le bouton **Démonstration** présente quatre voitures fictives et une carte fictive,
sans connexion PS5, transmission réseau ni enregistrement de session.
Un bandeau indique ce mode en permanence.

## Premier essai avec une PS5

1. Sur le PC pilote, ouvrir **Poste pilote**.
2. Renseigner l'IPv4 de la PS5, sur le même réseau que le PC. Un champ vide
   active la recherche par diffusion UDP locale ; celle-ci dépend du réseau.
3. Laisser l'invitation vide pour commencer par un essai local.
4. Cocher l'enregistrement CSV, puis **Connecter la PS5**.
5. Dans GT7, rouler sur la piste. Le compteur doit augmenter et les données
   apparaître dans **Poste ingénieur**, qui sert aussi d'aperçu local.
6. Arrêter la connexion pour fermer le CSV. **Ouvrir le dossier des sessions**
   donne accès aux données enregistrées.

Autoriser l'application dans le pare-feu Windows sur le réseau privé si Windows
le demande. GT7 utilise UDP 33739 vers la PS5 et UDP 33740 en réception sur le PC.
Fermer les autres logiciels qui utilisent ces ports pendant l'essai.
L'état PS5 indique la réception de données valides ; l'état de transmission
indique séparément si le poste ingénieur reçoit les données.

## Vérifier toute la chaîne avec un seul PC

1. Ouvrir **Poste pilote** et renseigner l'IP de la PS5 comme pour l'essai précédent.
2. Arrêter une éventuelle connexion ou la démonstration.
3. Choisir **Direct** ou **Relais local**, puis cliquer **Démarrer l'essai complet** et rouler dans GT7.
4. Vérifier que le statut affiche **Chaîne locale complète en direct**, puis
   retrouver la voiture dans **Poste ingénieur**.

L'application ouvre une réception chiffrée accessible uniquement sur ce PC et
crée son invitation automatiquement. Les données de la vraie PS5 traversent
le transport choisi avant d'alimenter le mur des stands : l'affichage ingénieur
ne reçoit pas de copie directe de la capture. Aucune donnée fictive n'est injectée.
L'invitation saisie pour l'équipe reste inchangée et les CSV gardent la fréquence
locale complète. Le bouton **Arrêter l'essai complet** ferme les deux côtés.

**Direct** vérifie le transport HTTPS existant. **Relais local** démarre un
relais temporaire sur la boucle locale : pilote et ingénieur s'y connectent
séparément en WebSocket, avec chiffrement de bout en bout des mesures. Le relais
ne reçoit pas les clés. Ses accès temporaires sont supprimés à l'arrêt ; les CSV
restent dans le dossier des sessions. Aucun hébergement distant n'est nécessaire
pour cet essai.

Cet essai vérifie la chaîne sur un seul ordinateur. Il ne valide pas l'accès
depuis un autre domicile, le routeur ou le pare-feu d'un autre PC.

## Connecter l'ingénieur et les quatre pilotes

En mode **Connexion directe**, sur le poste ingénieur :

1. Renseigner une **adresse joignable par les pilotes** et le port, 8765 par défaut.
2. Cliquer **Ouvrir la réception**.
3. Choisir la voiture 1, puis **Copier l'invitation** et la transmettre au pilote 1.
4. Refaire l'opération avec les voitures 2, 3 et 4. Chaque invitation donne accès
   uniquement à sa voiture. **Renouveler l'accès** révoque son ancienne invitation.
5. Dans **Équipe et affichage**, nommer les pilotes. Sélectionner le circuit
   de la séance et télécharger son tracé s'il est disponible.

Sur chaque poste pilote, coller son invitation dans **Poste pilote**, renseigner
l'adresse locale de sa propre PS5, puis connecter. Le numéro distant vient de
l'invitation ; le sélecteur de voiture ne concerne que l'aperçu local.

Le bouton **Vérifier l'invitation** contrôle l'adresse, le certificat et l'accès
avant même le roulage. Il distingue invitation invalide/révoquée, certificat
différent et ingénieur injoignable, sans créer de fausse voiture connectée.
Les deux postes doivent utiliser 0.6 ou ultérieure pour cette vérification ; le transport
de télémétrie existant reste compatible avec 0.5.

**Depuis plusieurs domiciles**, l'adresse de l'ingénieur doit être accessible
depuis Internet. Une adresse privée `192.168.*`, `10.*` ou `172.16–31.*` ne suffit
pas à elle seule. Une solution consiste à utiliser une adresse publique/DNS et
une redirection TCP du port choisi vers le PC ingénieur, avec le pare-feu adapté.
Avec un accès Internet sous CGNAT, il faut un relais hébergé ou un réseau privé
configuré séparément. Cette version ne provisionne aucun relais ni abonnement
et ne modifie pas le routeur automatiquement.

### Utiliser un relais hébergé

Cette option permet aux deux côtés d'établir une connexion sortante ; le PC
ingénieur n'a alors pas besoin d'une redirection de port entrant. Elle exige
un relais effectivement déployé et une adresse WSS avec certificat reconnu.
La version 0.8 fournit le serveur et les clients, sans hébergement préconfiguré.
Voir [la configuration du serveur](docs/RELAIS.md).

1. Dans **Poste ingénieur**, choisir **Relais hébergé**.
2. Renseigner son adresse et le code d'accès ingénieur fourni par l'administrateur,
   puis **Connecter le relais**. Le profil local conserve ensuite l'accès à sa salle.
3. Copier une invitation distincte pour chacune des quatre voitures.
4. Chaque pilote colle son invitation et connecte sa propre PS5 comme en mode direct.

Les deux postes doivent utiliser 0.8 ou ultérieure pour le relais. Les mesures
sont chiffrées de bout en bout avec une clé différente par voiture ; le relais
ne conserve que les accès et ne stocke pas d'historique de télémétrie.
**Renouveler l'accès** révoque l'invitation de la voiture choisie et crée une
nouvelle clé. Le bouton de vérification contrôle l'accès sans envoyer de mesure.

En mode direct, les quatre flux voyagent en HTTPS. L'invitation contient l'empreinte du certificat
de l'ingénieur, vérifiée avant l'envoi du jeton d'accès. Les invitations et les
clés restent dans le profil local : ne pas les publier dans un ticket GitHub.

## Fonctions de cette version

- Mur des stands de quatre voitures, carte commune et numéros colorés.
- Disposition adaptée : à deux voitures, une de chaque côté ; à quatre, deux
  de chaque côté. Les voitures dont le signal est perdu restent identifiées.
- Vitesse, rapport, accélérateur vert, frein rouge, carburant en pourcentage,
  quatre températures de pneus, chronos, tour et position.
- Consommation moyenne et autonomie **indépendantes par voiture**, exprimées en
  pourcentage du réservoir. Premier tour partiel, ravitaillements et ruptures de
  séance sont exclus des estimations. Leur caractère provisoire est affiché.
- Réception locale et CSV à la fréquence des paquets, environ 60 Hz selon GT7.
  Transmission à l'ingénieur plafonnée à 10 Hz, sans bloquer la capture locale.
- Détection de perte de signal et masquage des mesures périmées.
- États distincts pour le roulage, la pause, le chargement et le retour hors piste.
  Chargement et hors piste masquent les mesures et les positions ; la pause
  suspend l'apprentissage de consommation. Le statut de connexion reste séparé.
- Prise en compte des ravitaillements progressifs et horodatage CSV à la réception,
  même lorsque l'écriture disque est retardée.
- Catalogue embarqué de 132 configurations, dont 90 avec données de bordures
  téléchargeables ; bouton **Tracés détaillés (90)** pour les installer ensemble.
  Les caches valides sont conservés et chaque échec est signalé séparément.
- Lignes de piste ordonnées disponibles hors ligne pour 114 configurations.
  Elles permettent d'afficher une carte dès la sélection, sans téléchargement
  des bordures. Le statut de la carte précise le type de géométrie utilisé.
- Proposition du circuit à partir des coordonnées réelles, parmi les cartes
  embarquées et les bordures installées. Les variantes géométriquement identiques
  restent à choisir manuellement.
- Noms des pilotes, rotation de carte et miroir horizontal enregistrables.
  Le miroir est activé par défaut pour corriger le sens du tracé GT7 ; le même
  changement s'applique aux voitures, sans modifier leurs coordonnées réelles.
- Numéros de virage issus des annotations documentées de la bibliothèque :
  898 repères sur 69 tracés, notamment 19 à Spa et 11 à Monza. Le bouton
  **Virages** sur la carte permet de les masquer. Les jeux dont la complétude
  reste à confirmer sont signalés comme partiels. Aucun numéro n'est déduit
  automatiquement et les variantes inversées n'héritent pas des numéros de l'aller.
- Accès à l'ancienne interface V4, conservée pour comparaison.

Les points de bordure ne sont pas reliés arbitrairement : les fichiers de la
bibliothèque ne garantissent pas leur ordre. Les lignes de piste embarquées,
en revanche, possèdent un ordre de capture et sont dessinées comme des lignes.
Les quatre pilotes doivent rouler sur le circuit sélectionné.

Les points d'ancrage des numéros subissent le même miroir et la même rotation
que le tracé et les voitures. Les pastilles sont décalées légèrement pour rester
lisibles et reliées à leur position par un trait.

![Spa : tracé en miroir et 19 virages annotés depuis les données du circuit](docs/images/spa-map.png)

Pour obtenir une proposition, cocher **Reconnaître le circuit**, puis parcourir
plusieurs virages. Les bordures téléchargées complètent les lignes embarquées.
La reconnaissance reste locale,
attend plusieurs positions espacées et n'invente pas les circuits absents.
Choisir la configuration proposée puis **Appliquer** ; en cas d'ambiguïté,
sélectionner la variante voulue dans la liste. Il n'y a pas de changement
automatique de carte sur une simple position.

Les couleurs des pneus sont indicatives. La stratégie carburant estime les
besoins des courses au nombre de tours et à durée fixe ; elle ne décide pas d'un
arrêt. Pour une course à durée fixe, le tour en cours à l'expiration du temps
est compté en entier, à partir du rythme réel de chaque voiture (tours d'arrêt
exclus). GT7 ne transmettant pas le temps restant, le chrono est saisi et peut
être recalé par l'ingénieur. Le déplacement libre des widgets et une
publication stable restent à faire.

## Données et configuration

La nouvelle application stocke son profil dans
`%APPDATA%\GT7-Race-Control-Ecurie-Test` sous Windows. On y trouve les préférences,
les sessions CSV, les circuits téléchargés et l'identité de réception.
Le code source ne contient ni sessions personnelles ni adresse PS5 prédéfinie.
`GT7RC_DATA_DIR` permet de choisir un autre profil, notamment pour les tests.

L'ancienne interface V4 conserve son propre comportement de configuration.

## Développement

Python 3.12 et Qt for Python (PySide6) sont utilisés pour le développement et la
compilation. Les tests d'interface tournent sans écran (plateforme Qt « offscreen »).

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m unittest discover -s tests -v
.\.venv\Scripts\python racecontrol_app.py
# Aperçu sans PS5 :
.\.venv\Scripts\python racecontrol_app.py --demo
```

Application Android (`mobile/`, JDK 17 et SDK Android 36) :

```bash
cd mobile
./gradlew :core:test :core:installDist      # cœur Kotlin (sans SDK Android)
python ../scripts/check_mobile_interop.py   # contre le vrai poste ingénieur et le relais
./gradlew :app:lintRelease :app:testDebugUnitTest :app:assembleDebug
```

Application iOS (`ios/`, macOS et Xcode) : `swift test` dans
`ios/RaceControlCore`, puis `xcodegen generate` dans `ios/App`.

`python scripts/mobile_vectors.py` régénère les vecteurs de test Kotlin à
partir du code PC ; le CI vérifie qu'ils sont à jour.

Pour construire sous Windows : `./build_windows.ps1`, puis compiler `installer.iss`
avec Inno Setup 6. Le workflow GitHub effectue ces étapes automatiquement.

Les tests couvrent protocole, décodeur, stratégies, cache de circuits, cycle de
capture/CSV, transport TLS, reconnaissance et une chaîne UDP chiffrée → quatre
clients HTTPS → flotte ingénieur. Le contrôleur d'essai sur un seul PC est aussi
testé avec des sockets TLS réels. Ces tests utilisent des paquets synthétiques : **ce ne sont pas des
essais avec quatre PS5 réelles ni une validation Internet**.

La chaîne Windows vérifie aussi que l'EXE portable et l'EXE installé ouvrent
réellement l'interface et produisent un rapport de démarrage. La compilation
seule ne suffit pas à valider le logiciel en course.

Les tests des mises à jour couvrent notamment les fichiers altérés, les versions
antérieures, l'annulation, les sessions en cours et le lancement de l'installateur.
Après les contrôles Windows, le CI publie une préversion immuable sur le commit
testé puis utilise le vrai client, sans authentification, pour télécharger et
vérifier l'installateur public. Il n'exécute pas cet installateur une deuxième fois.

Pour publier une évolution, augmenter le numéro de version et les noms de fichiers
dans le packaging, faire valider la branche puis l'intégrer à `main`. La publication
est réservée aux poussées sur `main` après les contrôles. Une version déjà publiée
n'est jamais écrasée : son tag et ses fichiers doivent rester identiques.

Les 132 entrées du catalogue ne signifient pas une couverture géométrique ou
une numérotation complète du jeu. Les tracés sans données fiables restent
indisponibles ; les circuits sans annotations restent sans numéros. Les jeux
de virages sont associés à une configuration précise et leur provenance est
conservée. Les différences entre le décompte du catalogue et les annotations
ne sont pas corrigées en ajoutant des virages supposés.

Sources et licences des données : [détail des ressources](docs/DATA_SOURCES.md).
Le catalogue, les bordures et leurs annotations proviennent de
[GT7 Datalogger Track Data](https://github.com/jbhoorasingh/gt7-datalogger-track-data),
en CC0 1.0. Les lignes de référence issues de `zetetos/gt-telemetry` conservent
leur notice MIT embarquée. Le jeu et les marques appartiennent à leurs
propriétaires respectifs.
