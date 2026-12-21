# Find Your Job With AI

Application personnelle de recherche d'emploi en France : elle trouve les offres qui
correspondent à un profil, puis aide à postuler et à suivre les candidatures. Le cap est
fixé dans [`docs/vision.md`](docs/vision.md).

## Langage

### Profil et critères

**Profil** :
Tout ce que la personne déclare sur elle-même et sur ce qu'elle cherche. C'est la seule
source de vérité : l'application s'ajuste au profil, jamais l'inverse.
_À éviter_ : compte, préférences, paramètres

**Critère éliminatoire** :
Une exigence du profil qu'une offre ne peut pas dépasser : formation, expérience, zone
géographique, type de contrat, langue de l'offre.
_À éviter_ : filtre souple, préférence

**Information absente** :
Une offre qui ne dit rien sur un critère éliminatoire. Elle n'est jamais écartée pour ce
critère.
_À éviter_ : offre douteuse, à vérifier

**Niveau de carrière visé** :
Le stade de carrière que la personne accepte : stage, alternance, jeune diplômé ou
débutant, junior, senior.
_À éviter_ : séniorité, niveau d'expérience

### Offres

**Offre** :
Une annonce d'emploi collectée depuis une source, publiée en France.
_À éviter_ : job, annonce, poste (pour l'annonce elle-même)

**Source** :
Un site ou un service d'où proviennent les offres.
_À éviter_ : board, scraper, collecteur (hors du code)

**Recherche** :
Une collecte d'offres lancée à la demande de la personne, suivie du tri et du
classement.
_À éviter_ : run, scan (hors du code)

**Offre écartée** :
Une offre qui dépasse au moins un critère éliminatoire. Elle n'apparaît pas dans la liste
des offres ; la recherche compte son motif.
_À éviter_ : offre supprimée, offre filtrée

**Score** :
La note qui classe les offres gardées, de la plus pertinente à la moins pertinente.
_À éviter_ : note de matching

### Candidatures

**Candidature** :
L'envoi d'un dossier pour une offre, ou pour un poste trouvé ailleurs que dans
l'application.
_À éviter_ : postulation, application

**Statut de candidature** :
L'étape où en est une candidature : à envoyer, envoyée, en attente, entretien, acceptée,
refusée, retirée.

**Relance** :
Un message envoyé à l'entreprise pour demander des nouvelles d'une candidature restée
sans réponse.

**CV adapté** :
Le CV de la personne réorganisé pour une offre précise, sans rien inventer.
_À éviter_ : CV généré, CV optimisé
