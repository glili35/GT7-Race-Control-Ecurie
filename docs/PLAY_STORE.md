# Application Android du pilote : Play Store

L'application **Race Control Pilote** remplace le PC d'un pilote : le téléphone
ou la tablette reçoit la télémétrie de sa PS5 sur le Wi-Fi et la transmet à
l'ingénieur (connexion directe ou relais), avec les messages de l'ingénieur en
grand à l'écran. Elle reprend le numéro de version du logiciel PC.

Le nom « GT7 » n'apparaît pas dans le nom de l'application : c'est une marque
de Sony Interactive Entertainment, que la fiche Play Store ne doit pas utiliser
comme nom.

## Ce que fait déjà le CI

À chaque envoi sur GitHub, le job **Application Android pilote** :

1. vérifie que les vecteurs de test Kotlin correspondent au code du poste PC ;
2. teste le cœur Kotlin (décodage PS5, chiffrement du relais, messages) ;
3. lance le client Kotlin contre le **vrai** poste ingénieur et le **vrai**
   relais Python avec une fausse PS5 locale ;
4. passe le lint Android, rend les écrans (captures en artefact) et construit
   l'APK de test et le paquet Play Store (`.aab`).

Le job **Envoyer l'application pilote au Play Store** ne s'exécute que sur
`main`, et seulement quand les secrets ci-dessous existent. Il dépose alors le
paquet signé sur la piste de **test interne**. Ton ami reçoit ensuite chaque
mise à jour automatiquement par le Play Store.

## Étapes à faire une seule fois (toi)

Ces étapes demandent ton identité et un paiement : elles ne peuvent pas être
faites à ta place. Aucune clé ni aucun mot de passe ne doit passer dans une
conversation.

### 1. Compte développeur

1. Crée un compte sur la [Google Play Console](https://play.google.com/console)
   (25 $ une fois, vérification d'identité).
2. Crée l'application : nom « Race Control Pilote », application gratuite.

### 2. Clé d'envoi

Sur ton PC (Android Studio ou un JDK installé) :

```bash
keytool -genkeypair -v -keystore upload.jks -alias upload -keyalg RSA -keysize 4096 -validity 10000
```

Garde `upload.jks` et ses mots de passe dans ton gestionnaire de mots de passe.
Dans la Play Console, laisse **Play App Signing** activé : Google garde la clé
de signature finale, `upload.jks` sert seulement à prouver que l'envoi vient de
toi (elle peut être remplacée si tu la perds).

### 3. Premier envoi manuel

Google exige que le tout premier paquet soit déposé à la main :

1. Récupère `app-release.aab` dans l'artefact **Race-Control-Pilote-Android**
   d'une exécution du CI, puis signe-le avec ta clé :
   ```bash
   jarsigner -keystore upload.jks app-release.aab upload
   ```
   (ou ajoute d'abord les secrets de l'étape 4 : le CI produit alors un
   paquet déjà signé).
2. Play Console › Tester et publier › **Tests internes** › Créer une version,
   dépose le fichier, publie.
3. Onglet **Testeurs** : crée une liste avec l'adresse Gmail de ton ami et
   envoie-lui le lien d'inscription. Il installe ensuite l'appli depuis le
   Play Store.

Les tests internes (jusqu'à 100 personnes) ne passent pas par l'examen de
Google et suffisent pour ton écurie. Une publication **publique** demande en
plus, pour un nouveau compte personnel, un test fermé de 12 personnes pendant
14 jours.

### 4. Envois automatiques

1. Google Cloud Console : crée un **compte de service**, télécharge sa clé JSON.
2. Play Console › Utilisateurs et autorisations : invite l'adresse du compte de
   service avec le droit de publier sur les pistes de test.
3. GitHub › Settings › Secrets and variables › Actions, ajoute :

   | Secret | Contenu |
   | --- | --- |
   | `GT7RC_UPLOAD_KEYSTORE_BASE64` | `upload.jks` en base64 (`base64 -w0 upload.jks`) |
   | `GT7RC_UPLOAD_STORE_PASSWORD` | mot de passe du fichier |
   | `GT7RC_UPLOAD_KEY_ALIAS` | `upload` |
   | `GT7RC_UPLOAD_KEY_PASSWORD` | mot de passe de la clé |
   | `GT7RC_PLAY_SERVICE_ACCOUNT_JSON` | contenu du fichier JSON du compte de service |

Ensuite, chaque nouvelle version fusionnée sur `main` part sur la piste de test
interne. Le numéro de version Android vient de la version du logiciel
(0.15.0 → 1500) : une même version n'est envoyée qu'une fois.

## Fiche Play Store

- **Catégorie** : Sports (ou Outils).
- **Politique de confidentialité** : lien vers
  [`docs/CONFIDENTIALITE.md`](CONFIDENTIALITE.md) sur GitHub.
- **Sécurité des données** : aucune donnée personnelle collectée ni partagée
  avec des tiers ; les mesures de jeu vont uniquement à l'ingénieur choisi par
  l'utilisateur, chiffrées en transit ; aucune donnée conservée.
- **Service de premier plan « appareil connecté »** : la Play Console demande
  une justification et une courte vidéo. Texte proposé : « L'application reçoit
  en continu la télémétrie d'une console PlayStation 5 sur le réseau local
  (UDP) pendant une course et la retransmet à l'ingénieur de l'équipe ; la
  réception doit continuer écran éteint. L'utilisateur démarre et arrête la
  transmission lui-même. »
- **Captures d'écran** : artefact **Race-Control-Pilote-ecrans** du CI, ou
  captures prises sur le téléphone.

## Limites connues

- Le téléphone et la PS5 doivent être sur le même réseau Wi-Fi (la PS5 n'envoie
  sa télémétrie que sur le réseau local).
- Un seul appareil par PS5 : PC du pilote **ou** téléphone.
- Android 17 demandera l'autorisation « Réseau local » aux applications qui le
  ciblent ; elle est déjà déclarée.
- L'application n'a été vérifiée que par des tests automatiques et des rendus
  d'écran, pas encore sur un vrai téléphone avec une vraie PS5.
