# Politique de confidentialité — Race Control Écurie et Race Control Pilote

*Dernière mise à jour : décembre 2026*

Race Control Pilote est une application gratuite, sans publicité ni compte
utilisateur, qui transmet la télémétrie de course d'une PlayStation 5 à
l'ingénieur d'une écurie amateur.

## Données traitées

- **Télémétrie de jeu** (vitesse, régime, carburant, pneus, position sur le
  circuit, temps au tour…) reçue de la console sur le réseau local. Elle est
  envoyée uniquement au poste ingénieur désigné par l'invitation que
  l'utilisateur colle dans l'application, directement ou par un relais choisi
  par l'ingénieur. Elle n'est pas enregistrée sur l'appareil.
- **Messages de l'ingénieur** : textes courts affichés à l'écran, non conservés.
- **Invitation et adresse IP de la console** : enregistrées dans le stockage
  privé de l'application, exclues des sauvegardes. Elles sont supprimées avec
  l'application ou effacées depuis l'écran de configuration.

## Ce que l'application ne fait pas

- Aucune donnée personnelle (nom, adresse e-mail, contacts, position GPS,
  identifiant publicitaire) n'est collectée.
- Aucune donnée n'est vendue ni partagée avec des tiers, ni envoyée au
  développeur.
- Aucun outil d'analyse ou de publicité n'est intégré.

## Sécurité

Les transmissions sont chiffrées : TLS avec certificat épinglé en connexion
directe, chiffrement de bout en bout AES-GCM par le relais (le relais ne peut
pas lire les mesures).

## Logiciel PC Race Control Écurie

- **Tout reste sur le PC** : préférences, noms des pilotes, sessions CSV,
  rapports de course, circuits téléchargés, invitations et clés de réception
  sont enregistrés dans le profil local (`%APPDATA%\GT7-Race-Control-Ecurie-Test`).
- **Entre les postes de l'équipe**, la télémétrie et les messages circulent
  chiffrés (TLS épinglé en direct, chiffrement de bout en bout par un relais),
  uniquement vers les postes désignés par les invitations.
- **Connexions sortantes vers GitHub**, sans compte ni identifiant : recherche
  des mises à jour (`api.github.com`), téléchargement de l'installateur
  (`github.com`) et des tracés détaillés de circuits (`raw.githubusercontent.com`).
  Comme tout site web, GitHub voit l'adresse IP du PC ; aucune autre donnée
  n'est envoyée. Les mises à jour automatiques se désactivent dans l'onglet
  « Mises à jour ».
- **Diagnostic** : le bouton « Exporter un diagnostic » crée une archive sur le
  PC, sans invitation, clé ni code d'accès. Elle n'est envoyée à personne : c'est
  l'utilisateur qui choisit de la transmettre.
- Désinstaller le logiciel ne supprime pas le profil ; il peut être effacé à la main.

## Contact

Cette politique couvre le logiciel PC et les applications Android et iOS.

Pour toute question, ouvre un ticket sur le dépôt GitHub du projet :
https://github.com/glili35/GT7-Race-Control-Ecurie/issues
