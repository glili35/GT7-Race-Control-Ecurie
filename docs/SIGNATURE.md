# Signer l'application Windows

Sans signature, Windows SmartScreen affiche « Windows a protégé votre
ordinateur » au premier lancement de l'installateur. Une signature de code
indique l'éditeur et fait disparaître l'avertissement, immédiatement ou après
quelques centaines de téléchargements selon le type de certificat.

Le CI est **prêt à signer** l'exécutable et l'installateur : la signature
s'active toute seule dès que les secrets ci-dessous existent. Sans eux, la
construction continue sans signature, comme aujourd'hui.

## Les options (état fin 2026)

| Option | Coût indicatif | Signature dans le CI | Conditions |
|---|---|---|---|
| **Azure Artifact Signing** (Microsoft) | ~10 $/mois | **Oui, déjà branchée** | Ouvert aux **organisations** de l'UE. Les **particuliers** hors États-Unis et Canada ne sont pas encore acceptés. |
| Certificat **OV** d'une autorité (Certum, Sectigo, SSL.com…) | ~100 à 400 €/an | Seulement si la clé est dans le cloud de l'autorité (ex. eSigner) : à adapter selon le fournisseur | Particulier ou entreprise, vérification d'identité. Depuis 2023 la clé est livrée sur une clé USB matérielle ou dans le cloud. |
| Pas de signature | 0 € | — | L'avertissement SmartScreen reste ; « Exécuter quand même » suffit. |

Les prix et conditions changent : vérifie-les avant d'acheter. Ce document ne
constitue pas un conseil juridique ou fiscal.

**Recommandation** : si tu crées une micro-entreprise pour vendre le logiciel,
demande d'abord au support Azure si elle est acceptée comme « organisation »
pour Artifact Signing (des entrepreneurs individuels européens l'ont obtenu,
mais Microsoft ne le garantit pas). C'est l'option la moins chère et la seule
déjà automatisée ici. Sinon, un certificat OV avec signature dans le cloud.

## Activer la signature Azure dans le CI

1. Dans le portail Azure : créer un compte **Artifact Signing**, faire valider
   l'identité de l'organisation, puis créer un **profil de certificat** « Public Trust ».
2. Créer une **inscription d'application** (App Registration) avec un secret
   client, et lui donner le rôle **Artifact Signing Certificate Profile Signer**
   sur le compte de signature.
3. Dans GitHub : **Settings → Secrets and variables → Actions → New repository
   secret**, ajouter (tu les saisis toi-même, ils ne doivent jamais passer par
   une conversation) :

   | Secret | Valeur |
   |---|---|
   | `GT7RC_AZURE_TENANT_ID` | identifiant du locataire (tenant) |
   | `GT7RC_AZURE_CLIENT_ID` | identifiant de l'application |
   | `GT7RC_AZURE_CLIENT_SECRET` | secret client de l'application |
   | `GT7RC_SIGNING_ENDPOINT` | adresse de la région, ex. `https://weu.codesigning.azure.net/` |
   | `GT7RC_SIGNING_ACCOUNT` | nom du compte Artifact Signing |
   | `GT7RC_SIGNING_PROFILE` | nom du profil de certificat |

4. La version suivante poussée sur `main` est signée : les étapes « Signer
   l'exécutable » et « Signer l'installateur » du job Windows passent au vert
   au lieu d'être ignorées. Les empreintes SHA256 publiées sont calculées après
   la signature.

Les versions déjà publiées ne sont pas modifiées : seule une nouvelle version
peut être signée, puis promue en version stable.
