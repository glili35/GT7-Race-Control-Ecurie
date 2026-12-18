# Historique

## 0.21.0 Test

- **Pilotes à distance, sans frais** : nouveau bouton « Pilotes à distance… »
  dans le bloc CONNEXION. Il explique comment relier l'ingénieur et ses
  pilotes avec Tailscale (réseau privé gratuit pour un usage personnel),
  repère l'adresse Tailscale de ce PC et la met dans les invitations en un
  clic. Aucun port à ouvrir sur la box, y compris sous CGNAT ou en 4G/5G ;
  la liaison reste chiffrée et le certificat de l'ingénieur vérifié.
- Poste pilote : si l'ingénieur est injoignable par une adresse Tailscale,
  la vérification de l'invitation dit quoi faire (lancer Tailscale, accepter
  le partage, ou vérifier la réception de l'ingénieur).
- Guide de démarrage et README mis à jour.

## 0.20.3 Test

- **Pastilles « ? »** : l'explication s'affiche dès le survol, et aussi au
  clic (un second clic la referme), y compris dans un panneau détaché ou
  quand la fenêtre du logiciel n'est pas au premier plan. Windows ne montrait
  auparavant rien dans ces cas.
- Publication Stable : le contrôle final du workflow de promotion ne bute
  plus sur la limite anonyme de l'API GitHub.

## 0.20.2 Test

- **Icône du Bureau** : l'installateur demande à Windows de rafraîchir son
  cache d'icônes en fin d'installation, et les raccourcis désignent
  explicitement l'icône du logiciel. Le raccourci du Bureau prend ainsi le
  drapeau à damier sans attendre un redémarrage.
- Première version proposée sur le canal **Stable**.

## 0.20.1 Test

- **Icône du logiciel** : le drapeau à damier de l'en-tête remplace l'icône
  générique de Python sur le raccourci du Bureau, le menu Démarrer, la barre
  des tâches, les fenêtres et l'installateur (toutes les tailles Windows,
  de 16 à 256 pixels).

## 0.20.0 Test

Préparation de la version finale :

- **Nouveau nom : Race Control Écurie** (fenêtre, menu Démarrer, installateur,
  rapport). Les anciens raccourcis « GT7 Race Control Écurie (Test) » sont
  remplacés ; réglages, sessions et circuits sont conservés.
- **Canal Stable** en plus du canal Test, au choix dans l'onglet « Mises à
  jour ». Une version stable est la copie exacte, sans reconstruction, d'une
  version Test déjà éprouvée (workflow « Promouvoir en version stable »).
- **Guide de démarrage** au premier lancement : ingénieur, pilote ou
  démonstration, en cinq étapes ; bouton « Guide » dans l'en-tête.
- **Exporter un diagnostic** (onglet Diagnostic) : archive locale avec journal,
  version, système et réglages, sans invitation, clé, code d'accès ni adresse.
- **Licence propriétaire** (LICENSE.txt), notices des composants tiers,
  politique de confidentialité étendue au logiciel PC ; la licence s'affiche
  dans l'installateur.
- **Signature de code prête dans le CI** (Azure Artifact Signing) : elle
  s'active dès que les secrets sont enregistrés (docs/SIGNATURE.md).

## 0.19.0 Test

Peaufinage, sans nouvelle fonction majeure :

- **Relais en cours figé** à la dernière mesure reçue : une voiture qui
  n'émet plus ne voit plus la durée de son relais grimper pendant des heures.
- **Temps perdu inconnu affiché « — »** (au lieu de « 0.0 s ») quand aucun tour
  lent n'a pu être mesuré autour de l'arrêt ; « … » tant que le calcul attend.
- **Explications dans des pastilles « ? »** au survol, à côté du titre de
  chaque tableau (Tours, Séance, Virages, Télémétrie, carte) : les pages
  gagnent de la place.
- **Réglages en trois blocs** : Connexion, Circuit, Course.
- **Petits écrans** : onglets aux noms plus courts (Tours, Télémétrie, Équipe) ;
  sous 900 pixels de haut, les réglages se replient d'eux-mêmes dès qu'une
  voiture transmet (une fois ; « Afficher les réglages » les rouvre).
- **États de connexion lisibles** : une pastille colorée dans l'en-tête de
  l'ingénieur (réception fermée, en attente des pilotes, réception ouverte,
  relais en reconnexion, accès refusé) et sur le poste pilote (recherche de la
  PS5, PS5 introuvable, reconnexion PS5, invitation refusée, ingénieur
  injoignable, transmis à l'ingénieur).
- **Fenêtre retenue** : taille, position et écran sont repris au lancement
  (replacée sur un écran disponible si l'écran a disparu).
- Finitions : pastille de niveau du carburant écartée du repère « besoin »,
  damier du logo agrandi, noms par défaut « Pilote 1 »… au lieu de « PILOTE 1 ».
- CI : les envois Play Store et TestFlight sont ignorés immédiatement sans
  secrets, sans attendre de machine macOS.
- README raccourci ; l'historique des versions reste dans ce fichier.

## 0.18.0 Test

- **Messages sur la fiche de chaque voiture** : le poste ingénieur affiche, en
  haut de la fiche de la voiture concernée, le dernier message envoyé, son
  heure et son état (en attente, envoi…, reçu ✓, non reçu ✗). Un message à
  toutes les voitures apparaît sur les quatre fiches, chacune avec son propre
  accusé de réception.
- **Poste pilote simplifié** : il sert uniquement à relier la PS5 au poste
  ingénieur. La carte, le choix du circuit et l'indication du virage en cours
  sont retirés de cet onglet ; la carte reste sur le poste ingénieur. Le choix
  « Voiture sans invitation (essai local) » remplace « Voiture dans l'aperçu
  local ».

## 0.17.0 Test

- **Panneau Carburant** dans le tableau de bord, sous la carte par défaut :
  pour chaque voiture qui transmet, une jauge du réservoir graduée en tours
  d'autonomie avec le repère du carburant nécessaire pour finir, la
  consommation moyenne, celle du dernier tour (rouge au-dessus de la moyenne,
  vert en dessous) et du tour en cours, l'autonomie, le plan d'arrivée (marge
  ou carburant à ajouter et tour limite) et l'histogramme des dix derniers
  tours complets. Valeurs en % du réservoir, comme les envoie GT7.
- Le panneau ne prend que la hauteur utile ; la place restante revient à la
  carte. La disposition des panneaux repart de la disposition par défaut une
  fois, pour y faire apparaître le carburant.

## 0.16.0 Test

- **Tableau de bord en panneaux déplaçables** (onglet **Poste ingénieur**) :
  carte, quatre voitures, message au pilote, classement de l'écurie et derniers
  événements. On déplace un panneau en glissant son titre, on le pose contre un
  autre ou on les empile en onglets, et un double-clic le détache dans sa
  propre fenêtre (second écran). Menu **Panneaux** pour afficher ou masquer,
  **Verrouiller la disposition** pendant la course, **Disposition par défaut**
  pour repartir de zéro. La disposition et l'état des réglages (réduits ou non)
  sont enregistrés avec les préférences.
- Les panneaux des voitures s'affichent seuls quand une voiture transmet ; un
  panneau fermé reste fermé jusqu'à ce qu'on le rouvre.
- **Nouveaux panneaux** : classement de l'écurie (position GT7, tour, dernier et
  meilleur temps, écart, meilleur tour de l'équipe en violet) et derniers
  événements de la séance.
- **Interface redessinée** : emblème et en-tête avec pastille des voitures en
  direct, fiches voiture avec compte-tours en diodes (zone de passage annoncée
  par GT7), rapport engagé en grand, position, jauge de carburant avec le repère
  du carburant nécessaire pour finir. Une fiche trop basse retire d'abord le
  secondaire (moteur, pédales, compte-tours) pour garder les temps et l'alerte.

## 0.15.0 Test

- **Messages ingénieur → pilote** : boutons rapides et message libre, pour une
  voiture ou toutes ; bandeau bien visible côté pilote, accusé de réception
  côté ingénieur. En connexion directe, les messages repartent dans la réponse
  HTTPS de la télémétrie ; par le relais, ils sont chiffrés de bout en bout
  (AES-GCM, clé dérivée par voiture) et ne sont transmis qu'aux pilotes qui les
  annoncent. Un pilote ou un ingénieur 0.14 continue de fonctionner sans eux.
- **Arrêts au stand et relais** détectés : voiture immobile dont le carburant
  remonte (pneus changés déduits du refroidissement), durée, carburant ajouté,
  temps perdu estimé sur les tours autour de l'arrêt, relais avec tours,
  meilleur tour, moyenne et carburant utilisé. Nouvel onglet **Séance**.
- **Fil des événements par séance** : tête-à-queue (vitesse de lacet), sortie
  de piste (écart à la trajectoire du circuit), blocage de roue, patinage,
  arrêts, meilleurs tours ; filtre par type et enregistrement CSV.
- **Analyse virage par virage** : vitesse d'entrée, mini, de sortie et début du
  freinage pour chaque virage numéroté, dernier passage et meilleur de la
  séance, meilleur pilote en vert. Nouvel onglet **Virages**.
- **Rapport de fin de course** HTML autonome (aucune ressource externe),
  enregistré dans le dossier des sessions, aussi à l'arrêt de la réception et à
  la fermeture.
- La vitesse angulaire GT7 est décodée et transmise à l'ingénieur.
- **Application Android du pilote** (`mobile/`) pour un pilote sans PC : le
  téléphone ou la tablette reçoit la PS5 sur le Wi-Fi et transmet à
  l'ingénieur, en direct ou par le relais, avec les messages en grand.
  Transmission écran éteint (service de premier plan), aucune donnée
  enregistrée. Cœur Kotlin vérifié contre le code PC (vecteurs identiques au
  bit près) et contre le vrai poste ingénieur et le vrai relais. Distribution
  prévue par le Play Store (test interne), voir `docs/PLAY_STORE.md`.
- **Application iPhone et iPad du pilote** (`ios/`, Swift) : mêmes fonctions,
  appli ouverte pendant la course (contrainte iOS), adresse IP de la PS5 à
  saisir. Cœur testé sur les mêmes vecteurs et contre le vrai poste ingénieur ;
  envoi TestFlight par le CI, voir `docs/APP_STORE.md`.

## 0.14.0 Test

- **Nouvelle interface Qt** : l'application passe de Tkinter à Qt (PySide6).
  Thème sombre unifié, coins arrondis, fiches voiture plus lisibles (pastille
  de statut, barres d'accélérateur et de frein arrondies, pneus sur une
  silhouette de voiture), onglets épurés et tableaux alternés.
- **Carte lissée et plus fluide** : tracé, secteurs et numéros de virage sont
  dessinés avec anticrénelage et mis en cache ; seules les voitures sont
  redessinées à chaque rafraîchissement.
- Les fonctions, réglages, fichiers et invitations sont inchangés : le profil
  existant est repris tel quel.
- L'ancienne interface V4 (Tk) s'ouvre désormais dans une fenêtre séparée ; le
  mur des stands réapparaît à sa fermeture.

## 0.13.0 Test

- **Secteurs identiques à GT7 sur 56 circuits** : limites relevées dans le jeu
  à partir des temps de secteur affichés par GT7, par deux projets
  indépendants qui concordent à moins de 5 m là où ils se recoupent. Le nombre
  de secteurs est celui du jeu : 2 à BB Raceway, 4 à Suzuka, SUGO, Bathurst ou
  Watkins Glen, 5 à Brands Hatch GP, Daytona et Tokyo Est, 6 à Special Stage
  Route X, 7 à Kyoto Yamagiwa+Miyabi…
- **Bon nombre de secteurs sur 30 autres circuits** (7 au Mans, 12 sur la
  Nordschleife, 16 sur Nürburgring 24h…) : limites approchées en attendant un
  calage, et la fenêtre **Caler sur les secteurs GT7…** indique combien de
  temps saisir.
- La bibliothèque communautaire n'est plus utilisée quand elle contredit le
  nombre de secteurs du jeu.

## 0.12.0 Test

- **Temps par secteur** : nouveau tableau « TEMPS PAR SECTEUR » dans l'onglet
  Tours et écarts (secteur en cours, écart en direct, dernier tour, meilleurs
  secteurs, tour optimal) et export CSV par secteur. L'onglet pilote affiche le
  secteur en cours et l'écart au meilleur secteur.
- GT7 ne transmet pas les secteurs : limites issues de la bibliothèque
  communautaire (61 circuits), ou tiers du tour à défaut. Le bouton **Caler
  sur les secteurs GT7…** place les limites exactement à partir des temps de
  secteur affichés par le jeu.
- **Cartes façon plan de circuit** : tracé coloré par secteur, limites S2/S3,
  damier et flèche du sens de course, légende, numéros de virage placés à
  l'extérieur des courbes et entourés de la couleur de leur secteur.
- **Numéros de virage pour six circuits de plus** : Fuji, Laguna Seca (avec
  le 8a du Corkscrew), Red Bull Ring, Nürburgring GP, Monza sans chicane et
  Barcelona-Catalunya, avec les noms des virages, recalés sur des plans
  publiés sur Wikimedia Commons.
- **Tous les circuits avec une carte sont numérotés** : 49 configurations de
  plus (895 virages), dont tous les sens inverses, Autumn Ring, Kyoto, Le Mans,
  la Nordschleife, Nürburgring 24h, Autopolis, Brands Hatch Indy, Sardaigne,
  Dragon Trail Seaside et Tokyo. La carte indique si la numérotation est reprise
  d'un autre tracé du circuit ou calculée sur le tracé GT7.
- Temps par secteur disponibles sur 120 configurations (tiers du tour à défaut
  de limites relevées).

## 0.11.0 Test

- **Toutes les informations de Gran Turismo 7 au mur des stands** : nouvel
  onglet **Télémétrie GT7** avec, pour chaque voiture, régime et témoin de
  passage de rapport, rapport conseillé, turbo, pression et température
  d'huile, température d'eau, embrayage, TCS et ASM actifs, rupteur, frein à
  main, phares, vitesse max calculée, hauteur des suspensions et de caisse,
  glissement des roues, heure dans la course, rapports de boîte.
- Chaque fiche affiche une ligne moteur : eau, huile, turbo et aides actives.
- Le décodeur lit les champs du paquet GT7 qui étaient ignorés. Une valeur
  invalide dans ces nouveaux champs n'entraîne jamais le rejet du paquet.
- Compatibilité : face à un poste ingénieur 0.10 en connexion directe, le
  pilote 0.11 transmet automatiquement les données de base. Avec le relais,
  pilotes et ingénieur doivent être en 0.11. Les versions suivantes ignorent
  les champs qu'elles ne connaissent pas, pour rester compatibles.
- **Carte avec numéros de virage dans l'onglet pilote** : le pilote voit le
  circuit, les numéros de virage, sa voiture mise en avant et le virage où il
  se trouve (« VIRAGE 5 · Les Combes »). Le choix du circuit est partagé avec
  le poste ingénieur.
- **Beaucoup plus de circuits numérotés** : 898 repères de virage sur 69 tracés
  (contre 162 sur 12), 90 relevés de bordures téléchargeables (contre 32) et
  114 cartes disponibles hors ligne (contre 104), sur un catalogue de 132
  configurations. Données mises à jour depuis la bibliothèque communautaire.

## 0.10.0 Test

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
