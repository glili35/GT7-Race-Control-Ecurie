# Historique

## Prochaine version (en cours)

- Corrige la fiche pilote dont la dernière ligne (statut de stratégie) était
  coupée à la taille de fenêtre par défaut ; la fiche est plus compacte et la
  ligne de statut reste visible même quand la place manque.
- Le compteur de voitures connectées en bas de fenêtre n'est plus masqué.
- **Mises à jour automatiques** : le logiciel installé cherche les nouvelles
  versions au démarrage puis toutes les 30 minutes, les télécharge et les
  vérifie en arrière-plan, puis s'installe silencieusement et redémarre après
  un compte à rebours de 20 s. Jamais pendant une capture ou une réception :
  l'installation attend leur arrêt, ou se fait à la fermeture. Option
  désactivable dans l'onglet Mises à jour.
- **Courses à durée fixe (endurance)** : ligne « Course » dans le poste
  ingénieur. Le chrono démarre au passage du tour 1 (ou à la main) et se
  recale sur le temps affiché par GT7. Le plan carburant de chaque voiture
  compte les tours jusqu'au drapeau à partir de son rythme réel.
- **Plan d'arrêt** sur chaque fiche, en tours ou en durée : carburant suffisant
  jusqu'à l'arrivée, ou dernier tour avant l'arrêt, carburant à ajouter et
  nombre d'arrêts. Reste une estimation qui ne décide jamais d'un arrêt.
- **Onglet Tours et écarts** : historique de chaque pilote, meilleur tour,
  moyenne et régularité sur 5 tours (tours d'arrêt exclus), écart en secondes
  ou en tours entre les voitures de l'équipe, export CSV.
- **Ingénieur vocal** (Équipe et affichage), inspiré des ingénieurs de course
  radio : en mode Pilote, temps de chaque tour, meilleur tour, carburant
  restant et appel au stand ; en mode Ingénieur, évènements importants des
  quatre voitures et temps restant. Synthèse vocale intégrée à Windows.
- Le logiciel Windows s'ouvre maximisé.
- Les fiches affichent l'écart à la voiture de tête et la moyenne au tour.
- Ajoute **Réduire les réglages** dans le poste ingénieur : une fois la séance
  configurée, le mur des stands récupère toute la hauteur de l'écran.

## 0.9.0 Test

- Embarque les repères de virage documentés avec le logiciel : ils s'affichent
  aussi sur les circuits téléchargés dans une version précédente, sans
  réinstaller leurs bordures.
- Étend les annotations disponibles à 162 repères sur 12 tracés. Les jeux
  partiels restent identifiés ; aucun numéro automatique n'est ajouté.
- Ajoute des lignes de piste ordonnées hors ligne et les utilise pour la carte
  et les suggestions de circuit lorsque les bordures ne sont pas installées.
- Met à jour le catalogue des bordures téléchargeables à 32 tracés.
- Conserve le choix manuel lorsqu'une géométrie correspond à plusieurs
  variantes ; les repères de virage restent propres à chaque configuration.
- Conserve le profil du canal Test et la mise à jour depuis la version 0.8.1.

## 0.8.1 Test

- Corrige le refus erroné « L'installateur a changé pendant sa vérification »
  sous Windows, tout en conservant les contrôles de taille, d'empreinte et de
  remplacement du fichier avant son lancement.
- Propose un nouveau téléchargement lorsqu'un fichier est absent ou invalide,
  au lieu de réessayer son installation en boucle.
- Depuis 0.7 ou 0.8, installer manuellement 0.8.1 une seule fois : le défaut se
  trouve dans l'ancien lanceur, qui ne peut pas appliquer lui-même ce correctif.
  Les mises à jour suivantes pourront ensuite utiliser le bouton du logiciel.
- Conserve le profil, les réglages, les circuits et les sessions du canal Test.

## 0.8.0 Test

- Ajoute un relais optionnel : pilote et ingénieur ouvrent chacun une connexion
  sortante, avec mesures chiffrées de bout en bout et accès distincts par voiture.
- Permet de vérifier ce parcours sur un seul PC avec la vraie PS5 en choisissant
  **Relais local** dans l'essai complet. Aucun hébergement n'est fourni automatiquement.
- Gère les reconnexions, les invitations révoquées et les mesures expirées sans
  présenter un simple maintien de connexion comme une nouvelle donnée PS5.
- Distingue pause, chargement et hors piste dans le mur des stands ; masque les
  mesures hors piste et suspend l'apprentissage de consommation pendant la pause.
- Détecte aussi les ravitaillements progressifs et date chaque ligne CSV à la
  réception du paquet plutôt qu'à son écriture sur disque.
- Conserve le profil du canal Test. L'installation depuis le bouton
  **Mises à jour** de 0.7 peut subir le faux refus Windows corrigé dans 0.8.1.

## 0.7.0 Test

- Ajoute les mises à jour depuis le logiciel : recherche, présentation de la
  nouvelle version, téléchargement puis assistant d'installation Windows.
- Conserve les réglages, invitations, circuits et sessions du canal Test.
- Bloque l'installation tant qu'une capture, une réception ou la fermeture
  d'un fichier de session sont encore en cours.
- Permet d'annuler le téléchargement et conserve l'application ouverte en cas d'erreur.
- Publie les installateurs Test vérifiés avec un lien de téléchargement public,
  sans compte GitHub nécessaire pour les utilisateurs.

## 0.6.0 Test

- Ajoute un essai complet sur un seul PC avec la vraie PS5 : capture locale,
  transmission HTTPS puis affichage ingénieur, sans injection simulée.
- Vérifie une invitation avant la capture, sans rafraîchir la flotte.
- Installe en une opération les tracés disponibles et signale les échecs séparément.
- Propose un circuit parmi les tracés installés après plusieurs positions ;
  les variantes ambiguës restent à choisir.
- Préserve les réglages et le profil du canal Test 0.5.
- Corrige l'inversion gauche-droite du tracé et des marqueurs par un miroir
  horizontal activé par défaut, réglable dans Équipe et affichage.
- Affiche les numéros de virage à partir des annotations des circuits :
  19 à Spa, 11 à Monza et d'autres tracés disposant de coordonnées.
- Réserve le port UDP à une seule capture et fiabilise la découverte automatique
  sans changer le protocole ni le décodeur de la réception déjà validée.

## 0.5.0 Test

- Relie la capture GT7 existante à un poste ingénieur de quatre voitures.
- Ajoute un transport HTTPS avec invitations par voiture et certificat épinglé.
- Remplace le prototype d'affichage par un mur des stands, un mode pilote et
  une démonstration clairement identifiée.
- Corrige le champ carburant de la flotte et sépare les stratégies par voiture.
- Ajoute un enregistrement CSV asynchrone, sans décimation des paquets reçus.
- Fiabilise la bibliothèque de circuits et les données périmées après perte de signal.
- Conserve l'interface V4 et isole l'installation de test de l'installation historique.
- Vérifie les démarrages de l'application portable et installée dans le CI Windows.

Validation matérielle et connexion entre domiciles restent à effectuer avec l'équipe.

Réception locale PS5 confirmée par l'utilisateur : compteur de paquets en hausse
et données visibles dans l'interface 0.5.0. La réception entre domiciles n'a pas
encore été validée avec l'équipe.
