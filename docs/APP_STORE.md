# Application iPhone et iPad du pilote : App Store

L'application **Race Control Pilote** existe aussi sur iOS (`ios/`). Elle fait
la même chose que l'appli Android : réception de la PS5 sur le Wi-Fi,
transmission à l'ingénieur (directe ou relais), messages de l'ingénieur en
grand à l'écran avec une vibration.

## Différences avec Android, imposées par iOS

- **Appli ouverte pendant la course.** iOS suspend une application passée en
  arrière-plan : la transmission s'arrête alors après quelques secondes et
  reprend seule au retour dans l'appli. Pendant la transmission, l'écran reste
  allumé automatiquement. Pose le téléphone sur un support, appli ouverte.
- **Adresse IP de la PS5 à saisir.** La recherche automatique par diffusion
  sur le réseau demande une autorisation spéciale d'Apple (« multicast
  networking »), accordée sur demande. Sans elle, le pilote saisit l'adresse
  IP de la console (PS5 : Paramètres › Réseau › État de la connexion).
- **Autorisation « Réseau local ».** Au premier démarrage, iOS demande au
  pilote d'autoriser l'accès au réseau local : il faut accepter.

## Ce que fait déjà le CI (machines macOS de GitHub)

Le job **Application iOS pilote** :

1. teste le cœur Swift avec les mêmes vecteurs que le PC et Android ;
2. lance le client Swift contre le **vrai** poste ingénieur et le **vrai**
   relais Python, avec une fausse PS5 locale ;
3. génère le projet Xcode (XcodeGen) et construit l'application ;
4. l'installe et la lance dans un simulateur iPhone, et garde une capture
   d'écran (artefact **Race-Control-Pilote-iOS-ecrans**).

Le job **Envoyer l'application iOS sur TestFlight** ne s'exécute que sur
`main`, et seulement quand les secrets ci-dessous existent.

## Étapes à faire une seule fois (toi)

Elles demandent ton identité et un paiement : elles ne peuvent pas être faites
à ta place. Aucune clé ne doit passer dans une conversation.

### 1. Compte développeur Apple

1. Inscris-toi à l'[Apple Developer Program](https://developer.apple.com/programs/)
   (99 $ par an, identifiant Apple avec double authentification).
2. Note ton **Team ID** (Membership details, 10 caractères).

### 2. Créer l'application dans App Store Connect

1. Certificates, Identifiers & Profiles › Identifiers : crée l'identifiant
   `io.github.glili35.racecontrol.pilote`.
2. [App Store Connect](https://appstoreconnect.apple.com) › Apps › **+** :
   nom « Race Control Pilote », langue principale français, identifiant
   ci-dessus, SKU au choix (par exemple `race-control-pilote`).

### 3. Clé d'API pour les envois automatiques

App Store Connect › Utilisateurs et accès › Intégrations › **Clés d'API
App Store Connect** : crée une clé avec le rôle **Admin** (nécessaire pour que
Xcode crée lui-même le certificat de distribution). Télécharge le fichier
`AuthKey_XXXXXX.p8` (une seule fois possible), note le **Key ID** et
l'**Issuer ID**.

Dans GitHub › Settings › Secrets and variables › Actions, ajoute :

| Secret | Contenu |
| --- | --- |
| `GT7RC_ASC_KEY_P8_BASE64` | le fichier `.p8` en base64 (`base64 -i AuthKey_XXXXXX.p8`) |
| `GT7RC_ASC_KEY_ID` | Key ID |
| `GT7RC_ASC_ISSUER_ID` | Issuer ID |
| `GT7RC_APPLE_TEAM_ID` | Team ID |

Ensuite, chaque version fusionnée sur `main` est construite, signée et
envoyée sur **TestFlight**. Le numéro de version reprend celui du logiciel PC.

### 4. Inviter ton ami (TestFlight)

App Store Connect › ton app › **TestFlight** :

- **Test interne** (jusqu'à 100 membres de ton équipe App Store Connect) :
  disponible tout de suite après le traitement de la version.
- **Test externe** (lien public ou adresses e-mail) : une première vérification
  d'Apple (souvent moins d'un jour) est nécessaire. C'est le plus simple pour un
  ami : il installe l'app **TestFlight**, ouvre ton lien, puis reçoit chaque
  mise à jour automatiquement.

Une version TestFlight expire après 90 jours : chaque nouvelle version envoyée
par le CI la remplace.

### 5. Publication sur l'App Store (facultatif)

Pour une fiche publique : captures d'écran (iPhone 6,9" et iPad 13"),
description, catégorie **Sports**, politique de confidentialité
([`docs/CONFIDENTIALITE.md`](CONFIDENTIALITE.md)), confidentialité « aucune
donnée collectée », puis soumission à l'examen d'Apple. Le nom « GT7 » ne doit
pas apparaître dans le nom de l'app (marque de Sony Interactive Entertainment).

**Chiffrement à l'exportation** : l'application n'utilise que des algorithmes
standard (TLS, AES-GCM) pour protéger ses propres données, ce qui relève de
l'exemption ; `ITSAppUsesNonExemptEncryption` vaut donc `NO`. Confirme cette
réponse dans App Store Connect si la question est posée.

## Limites connues

- Vérifiée par les tests automatiques, l'essai contre le vrai poste ingénieur
  et un lancement dans le simulateur : **pas encore sur un vrai iPhone avec une
  vraie PS5**.
- Un seul appareil par PS5 (PC du pilote, téléphone Android **ou** iPhone).
