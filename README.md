# Race Control Écurie — 0.21.0 Test

Un mur des stands pour suivre **quatre pilotes GT7** en même temps, chacun avec
sa PlayStation : télémétrie en direct, carburant et autonomie, arrêts et relais,
tours, secteurs, écarts, analyse virage par virage, messages au pilote et
rapport de fin de course. Le même logiciel sert de **poste ingénieur** et de
**poste pilote** ; un pilote sans ordinateur peut utiliser l'application mobile.

![Aperçu de l'interface avec quatre voitures et un circuit fictifs](docs/images/demo.png)

Historique détaillé des versions : [CHANGELOG.md](CHANGELOG.md).

## Installer sur Windows

1. Télécharger [l'installateur Windows 0.21.0 Test](https://github.com/glili35/GT7-Race-Control-Ecurie/releases/download/test-v0.21.0/GT7-Race-Control-Ecurie-Setup-0.21.0-test.exe).
2. Le lancer (Windows peut avertir que l'installateur n'est pas signé :
   **Informations complémentaires** puis **Exécuter quand même**).
3. Ouvrir **Race Control Écurie** depuis le menu Démarrer : au premier
   lancement, un **guide** demande ton rôle (ingénieur, pilote ou
   démonstration) et explique les étapes. Il reste accessible par le bouton **Guide**.

Python et les bibliothèques sont inclus, sans droits administrateur. L'archive
`Portable` de la [publication Test](https://github.com/glili35/GT7-Race-Control-Ecurie/releases/tag/test-v0.21.0)
permet un lancement sans installation (extraire tout le ZIP).

**Deux canaux de mise à jour**, au choix dans l'onglet **Mises à jour** :
**Stable** (versions déjà éprouvées en course, conseillé aux pilotes) ou
**Test** (chaque nouveauté dès qu'elle a passé les contrôles). Une version
stable est une copie exacte d'une version Test, jamais reconstruite.

**Mises à jour automatiques** (depuis 0.10) : recherche au démarrage puis toutes
les 30 minutes, téléchargement vérifié, installation silencieuse annoncée
20 secondes à l'avance, **jamais pendant une capture ou une réception**.
Désactivable dans l'onglet **Mises à jour** ; sessions, circuits, invitations et
réglages sont conservés.

## Premier essai avec une PS5 (poste pilote)

1. Ouvrir **Poste pilote**, renseigner l'IPv4 de la PS5 (vide : recherche sur le
   réseau local) et laisser l'invitation vide pour un essai local.
2. **Connecter la PS5** et rouler dans GT7 : la pastille d'état passe au vert,
   les données apparaissent dans **Poste ingénieur**.
3. Arrêter la connexion pour fermer le CSV ; **Ouvrir le dossier des sessions**
   donne accès aux données.

Autoriser l'application dans le pare-feu Windows (réseau privé) si demandé.
GT7 utilise UDP 33739 vers la PS5 et UDP 33740 en réception sur le PC.

**Essai complet sur un seul PC** : dans **Poste pilote**, choisir **Direct** ou
**Relais local** puis **Démarrer l'essai complet**. Les vraies données PS5
traversent la liaison chiffrée avant d'arriver au mur des stands. Cet essai ne
valide pas l'accès depuis un autre domicile.

## Connecter l'ingénieur et les quatre pilotes

**Connexion directe**, sur le poste ingénieur :

1. Renseigner une **adresse joignable par les pilotes** et le port (8765), puis
   **Ouvrir la réception**.
2. Pour chaque voiture, **Copier l'invitation** et l'envoyer à son pilote. Chaque
   invitation ne donne accès qu'à sa voiture ; **Renouveler l'accès** la révoque.
3. Dans **Équipe**, nommer les pilotes ; choisir le circuit de la séance.

Chaque pilote colle son invitation dans **Poste pilote**, renseigne sa PS5 et
connecte. **Vérifier l'invitation** contrôle l'adresse, le certificat et l'accès
avant le roulage.

**Pilotes chez eux, sans frais : Tailscale.** Bouton **Pilotes à distance…**
du poste ingénieur. Chacun installe [Tailscale](https://tailscale.com/download)
(gratuit pour un usage personnel, aussi sur Android et iPhone), l'ingénieur
partage son PC avec chaque pilote depuis la console Tailscale, puis
**Utiliser l'adresse Tailscale** met son adresse `100.x.y.z` dans les
invitations. Aucun port à ouvrir, fonctionne aussi sous CGNAT ou en 4G/5G ; la
liaison reste chiffrée et le certificat de l'ingénieur vérifié comme d'habitude.

Sans Tailscale, l'adresse de l'ingénieur doit être joignable depuis
Internet (adresse publique ou DNS et redirection TCP du port). Autre solution,
un **relais hébergé** : les deux côtés s'y connectent en sortant, les
mesures restent chiffrées de bout en bout avec une clé par voiture. Voir
[la configuration du relais](docs/RELAIS.md).

Les invitations et les clés restent dans le profil local : ne pas les publier.

## Pilote sur téléphone ou tablette

L'application **Race Control Pilote** (Android, iPhone, iPad) remplace le PC
pilote : coller l'invitation, **Vérifier la liaison**, puis **Démarrer la
transmission**, sur le même Wi-Fi que la PS5. Distribution :
[docs/PLAY_STORE.md](docs/PLAY_STORE.md), [docs/APP_STORE.md](docs/APP_STORE.md).

## Mur des stands en bref

- Panneaux déplaçables (voitures, carte, carburant, messages, classement,
  événements) : glisser un titre pour déplacer, double-clic pour détacher,
  **Verrouiller la disposition** pendant la course. Disposition et taille de
  fenêtre sont retenues.
- Fiche par voiture : vitesse, rapport, régime, pédales, carburant, pneus, tour,
  position, chronos et dernier message envoyé avec son état de remise.
- Carburant : consommation par tour, autonomie et plan d'arrêt, en pourcentage
  du réservoir (tours d'arrêt et premier tour exclus). Courses au nombre de tours
  ou à durée fixe (chrono saisi et recalable : GT7 ne transmet pas le temps restant).
- Onglets **Tours**, **Séance** (arrêts, relais, événements, rapport),
  **Virages** et **Télémétrie** ; la pastille « ? » de chaque tableau explique
  ses calculs.
- 132 configurations de circuits, cartes hors ligne pour 114, numéros de virage
  sur 69 tracés, reconnaissance du circuit à partir des positions.

Arrêts, temps perdu, incidents et couleurs des pneus sont **déduits** de la
télémétrie : ils restent indicatifs.

## En cas de problème

Onglet **Diagnostic** → **Exporter un diagnostic** : une archive est créée sur
le PC (journal, version, système, réglages), **sans** invitation, clé, code
d'accès ni adresse de connexion. Joins-la à ta demande d'aide.

## Données et configuration

Le profil est dans `%APPDATA%\GT7-Race-Control-Ecurie-Test` (préférences,
sessions CSV, rapports, circuits téléchargés, identité de réception).
`GT7RC_DATA_DIR` permet d'en choisir un autre, notamment pour les tests.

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

Les tests utilisent des paquets synthétiques : **ce ne sont pas des essais avec
quatre PS5 réelles ni une validation Internet**. Une version publiée n'est
jamais écrasée ; la publication est réservée à `main` après tous les contrôles.

## Licence

Race Control Écurie est un logiciel **propriétaire** : utilisation gratuite,
mais copie, revente et modification interdites sans accord (voir
[LICENSE.txt](LICENSE.txt) et [les composants tiers](THIRD_PARTY_NOTICES.txt)).
Confidentialité : [docs/CONFIDENTIALITE.md](docs/CONFIDENTIALITE.md). Outil
indépendant, non affilié à Sony Interactive Entertainment ni à Polyphony Digital.

Publier une version stable : onglet **Actions** de GitHub → **Promouvoir en
version stable** → indiquer une version Test déjà éprouvée. Signer
l'application : [docs/SIGNATURE.md](docs/SIGNATURE.md).

Sources et licences des données : [détail des ressources](docs/DATA_SOURCES.md).
Le catalogue, les bordures et leurs annotations proviennent de
[GT7 Datalogger Track Data](https://github.com/jbhoorasingh/gt7-datalogger-track-data),
en CC0 1.0. Les lignes de référence issues de `zetetos/gt-telemetry` conservent
leur notice MIT embarquée. Le jeu et les marques appartiennent à leurs
propriétaires respectifs.
