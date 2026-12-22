# Accès API : Facebook, Instagram et X

Démarches à faire avant de coder l'étape de publication. Vérifié en décembre 2026 : les conditions changent souvent, surtout chez X, donc revérifie les prix sur les pages officielles au moment de t'inscrire.

Rappel sécurité : chaque token ou clé obtenu ci-dessous va **uniquement dans le fichier `.env`**, jamais dans une conversation, un commit ou une capture d'écran.

> **Décembre 2026 : Facebook et Instagram sont abandonnés, seul X est utilisé.** La partie 1 est gardée pour mémoire, elle ne s'applique plus.

---

## Partie 1 : Meta (Facebook + Instagram)

Une seule app Meta débloque les deux plateformes. Commence par là : c'est la démarche la plus longue.

### Étape 1 : préparer les comptes

1. **Créer la page Facebook** du projet (si elle n'existe pas) depuis ton compte Facebook personnel : Menu, Pages, Créer une page. Tu en seras l'administrateur.
2. **Passer le compte Instagram en compte professionnel (gratuit)** : dans l'app Instagram, ton profil, menu ☰, Paramètres et activité, Type de compte et outils, Passer à un compte professionnel. Choisis une catégorie (par exemple « Site d'actualités et de médias »), puis **Entreprise** (Business) plutôt que Créateur : c'est le type le mieux supporté par l'API. Les coordonnées demandées sont facultatives. Un compte professionnel est forcément public. Ne pas confondre avec Meta Verified (badge payant), inutile ici.
3. **Relier le compte Instagram à la page Facebook** : depuis la page Facebook, Paramètres, Comptes liés (ou « Instagram »), Connecter le compte. Sans ce lien, l'API Instagram ne verra pas le compte.

4 bis. **Autorisation de publication de la page (PPA, Page Publishing Authorization).** Si Facebook demande cette vérification pour ta page (fréquent pour les pages qui parlent d'actualité ou de sujets sensibles), l'API refusera de publier sur Instagram tant qu'elle n'est pas faite. Meta conseille de la faire par précaution : dans les paramètres de la page, cherche « Autorisation de publication » et suis la procédure (vérification d'identité possible).

### Étape 2 : créer le compte développeur et l'app

4. Va sur **developers.facebook.com**, connecte-toi avec ton compte Facebook et accepte les conditions développeur (une vérification par SMS peut être demandée).
5. **Mes apps**, **Créer une app**. Choisis le cas d'usage qui permet de gérer une page et un compte Instagram professionnel (type **Business** selon l'interface du moment). Donne-lui un nom neutre (par exemple « Pipeline news énergie »).
6. Dans l'app, ajoute les produits **Facebook Login for Business** et **Instagram** (API Instagram avec connexion Facebook).

### Étape 3 : les permissions

7. Permissions nécessaires :
   - Facebook : `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`.
   - Instagram : `instagram_basic`, `instagram_content_publish`.
8. **Bonne nouvelle : pas d'App Review à attendre dans ton cas.** L'App Review (et la vérification d'entreprise) n'est obligatoire que pour publier sur des comptes qui ne t'appartiennent pas. Pour tes propres comptes, l'accès standard suffit, tant que ton compte Facebook a un **rôle sur l'app** (administrateur, ce qui est automatique puisque tu la crées). L'app peut rester en mode développement.

### Étape 4 : obtenir les identifiants

9. Ouvre l'**Explorateur de l'API Graph** (Outils, Graph API Explorer), sélectionne ton app, coche les permissions de l'étape 7, puis **Générer un token d'accès**. Accepte l'accès à ta page et à ton compte Instagram.
10. Ce token utilisateur dure environ une heure. Échange-le contre un **token longue durée** (environ 60 jours) avec l'outil **Débogueur de token d'accès**, bouton « Prolonger le token d'accès ».
11. Avec ce token longue durée, appelle `GET /me/accounts` dans l'Explorateur : la réponse donne l'**ID de ta page** et un **token de page**. Un token de page obtenu à partir d'un token utilisateur longue durée **n'expire pas**, c'est celui que le pipeline utilisera.
12. Appelle `GET /{id-de-la-page}?fields=instagram_business_account` : la réponse donne l'**ID du compte Instagram professionnel**.
13. Mets les valeurs dans ton `.env` (noms proposés, à confirmer quand on codera la publication) :
    ```
    META_PAGE_ID=
    META_PAGE_TOKEN=
    INSTAGRAM_ACCOUNT_ID=
    ```
14. Vérifie le token de page dans le Débogueur de token : il doit indiquer « Expire : jamais » et lister les permissions de l'étape 7.

### Contraintes à connaître pour le code

- **Instagram exige une image hébergée à une adresse publique** (déjà noté dans le PDF) : l'API ne prend pas de fichier envoyé directement, elle va chercher l'image à une URL. Il faudra donc héberger l'affiche (stockage objet, ou URL publique servie par Railway).
- **Instagram n'accepte que le JPEG** pour les images. L'affiche est aujourd'hui en PNG : Playwright sait capturer directement en JPEG, ce sera un changement d'une ligne.
- Publier sur Instagram se fait en deux appels : création d'un conteneur média (`/{ig-id}/media`), puis publication (`/{ig-id}/media_publish`).
- Limite de publications par l'API : 100 posts par période glissante de 24 h selon la page officielle (une autre section de la même page dit 50). Avec un post par jour, aucun souci. L'usage se consulte avec `GET /{ig-id}/content_publishing_limit`.
- Après la création du conteneur, Meta recommande de vérifier son état (`GET /{conteneur}?fields=status_code`, valeur attendue `FINISHED`) une fois par minute, pendant 5 minutes au plus, avant de publier.
- **Coût : l'API Graph de Meta est gratuite.** La page officielle ne mentionne aucun tarif ; Meta gagne de l'argent avec la publicité, pas avec l'accès à l'API de publication.

---

## Partie 2 : X (Twitter)

### Ce qui a changé

- **Il n'y a plus d'offre gratuite pour les nouveaux développeurs** (depuis février 2026). Les anciens abonnements Basic et Pro sont fermés aux nouvelles inscriptions.
- Le modèle est maintenant **à l'usage** : environ **0,015 $ par post**, et **0,20 $ si le post contient un lien**. Chiffres relevés sur plusieurs sites tiers concordants, à confirmer sur la console développeur de X au moment de t'inscrire.
- Coût pour un post par jour : environ **0,45 $ par mois sans lien**, environ **6 $ par mois avec un lien** vers l'article. Décision prise : **aucun lien dans les posts X**. Le lien vers l'article n'apparaît que dans la copie Telegram.

### Étapes

1. Va sur **developer.x.com** et connecte-toi **avec le compte X du projet** (celui qui publiera).
2. Crée un compte développeur, décris l'usage honnêtement (publication automatique d'une actu énergie par jour sur ton propre compte, sans collecte de données d'autres utilisateurs).
3. Ajoute un moyen de paiement et des crédits (pay-per-use). Fixe un **plafond de dépenses** bas si la console le permet (quelques dollars par mois suffisent).
4. Crée un **Projet** puis une **App** dans le portail.
5. **OAuth 1.0a n'existe plus pour les apps créées depuis le 1er décembre 2026** : la console l'indique (« OAuth 1.0a is not available for apps created on or after December 1, 2026 »). Le pipeline utilise donc **OAuth 2.0 en contexte utilisateur**. Les « Consumer Keys » (API Key / Secret) et « Access Token and Secret » ne servent pas.
6. Dans **User authentication settings** de l'app :
   - **App permissions** : **Read and write** ;
   - **Type of App** : **Web App, Automated App or Bot** (client confidentiel, qui a un Client Secret) ;
   - **Callback URI / Redirect URL** : `http://127.0.0.1:8765/callback`, à l'identique (c'est l'adresse où `scripts/autoriser_x.py` attend la réponse de X). Si la console refuse cette adresse, mets-en une autre et copie-la dans `X_REDIRECT_URI` du `.env` ;
   - **Website URL** : obligatoire, n'importe quelle page à toi (ton profil X, par exemple).
   Enregistre.
7. Dans **Keys and tokens**, section **OAuth 2.0 Client ID and Client Secret** : copie le **Client ID** dans `X_CLIENT_ID` et le **Client Secret** dans `X_CLIENT_SECRET` du `.env`. Le Client Secret ne s'affiche qu'une fois : régénère-le si tu ne l'as plus.
8. Dans ton terminal, sur ta machine (il faut un navigateur), lance :
   ```
   .venv/bin/python -m scripts.autoriser_x
   ```
   Le navigateur s'ouvre sur X : vérifie que c'est bien le compte du projet, puis **Autoriser**. Le script récupère la réponse tout seul, écrit le refresh token dans `X_REFRESH_TOKEN` du `.env` sans l'afficher, et liste les scopes accordés. Il en faut 5 : `tweet.read`, `tweet.write`, `users.read`, `media.write` (envoi de l'affiche), `offline.access` (sans lui, pas de refresh token).

### Comment le jeton est géré

- Le **jeton d'accès** OAuth 2.0 expire au bout de **2 heures** : il n'est donc pas dans le `.env`. À chaque passage, `pipeline/diffusion/jeton_x.py` le réutilise s'il est encore valide, sinon il en demande un nouveau avec le refresh token.
- Le **refresh token** change à chaque rafraîchissement et l'ancien devient invalide. Le nouveau est enregistré aussitôt dans la table `jetons_oauth` de Postgres, avant toute publication. Le `X_REFRESH_TOKEN` du `.env` ne sert que de **point de départ** : après le premier passage, c'est la base qui fait foi.
- **Nouvelle autorisation** (jeton révoqué, base vidée, scopes à changer) : relance `python -m scripts.autoriser_x`. Le script repère que `X_REFRESH_TOKEN` a changé et repart de lui.
- **Railway** : la base de Railway est différente de la base locale. Il faudra mettre dans les variables Railway un refresh token **jamais utilisé en local** (lancer `python -m scripts.autoriser_x` juste avant, sans lancer de publication en local ensuite), sinon il sera déjà invalide.
- Si le rafraîchissement échoue, une alerte Telegram part et rien n'est publié.

### Contraintes à connaître pour le code

- Un post avec image se fait en deux temps : envoi de l'image (`POST /2/media/upload`, scope `media.write`), puis création du post qui référence l'image.
- X accepte le PNG et le JPEG.

---

## Partie 3 : checklist finale

- [ ] Page Facebook créée, tu en es administrateur
- [ ] Compte Instagram en compte professionnel Entreprise, relié à la page
- [ ] App Meta créée, produits Facebook Login for Business et Instagram ajoutés
- [ ] Token de page qui n'expire jamais, avec les 5 permissions
- [ ] `META_PAGE_ID`, `META_PAGE_TOKEN`, `INSTAGRAM_ACCOUNT_ID` dans `.env`
- [ ] Compte développeur X créé avec le compte du projet, crédits ajoutés, plafond fixé
- [ ] App X en Read and write, type Web App / Bot, Callback URI `http://127.0.0.1:8765/callback`
- [ ] `X_CLIENT_ID` et `X_CLIENT_SECRET` (section OAuth 2.0) dans `.env`
- [ ] `scripts/autoriser_x.py` lancé : `X_REFRESH_TOKEN` rempli, 5 scopes accordés
- [x] Décision : pas de lien dans les posts X (0,015 $ par post au lieu de 0,20 $)
- [x] Décision : Facebook et Instagram abandonnés, X seulement

## Sources


- Meta, publication de contenu Instagram : https://developers.facebook.com/documentation/instagram-platform/content-publishing
- Guide publication Instagram 2026 : https://www.blotato.com/blog/instagram-posting-api
- Tarifs X 2026 : https://www.blotato.com/blog/twitter-api-pricing
- Tarifs X 2026 : https://postproxy.dev/blog/x-api-pricing-2026/
- Coût par post X : https://social-api.ai/blog/x-api-pricing-2026-pay-per-use
