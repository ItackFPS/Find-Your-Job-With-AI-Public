# Vision et objectifs

Ce document fixe le cap du projet. Quand une décision hésite, c'est lui qui tranche ;
quand il ne suffit plus, on le modifie d'abord, puis le code.

## But

Une application personnelle, faite pour une seule personne et son profil. Elle comprend
ce que cette personne cherche, s'ajuste quand sa carrière ou sa formation évolue, et
l'accompagne de bout en bout : trouver les offres qui lui correspondent, préparer chaque
candidature, la suivre, et repérer les réponses jusqu'à décrocher un poste.

Le dépôt public sert aussi de vitrine (portfolio) : le code et la présentation doivent
pouvoir être montrés en entretien.

## Règles produit

- **Le profil décide de tout.** L'application s'ajuste à ce que dit le profil, sans poser
  de questions et sans apprendre en cachette à partir des clics.
- **Filtres stricts.** Une offre qui demande explicitement plus que le profil (formation,
  expérience, zone géographique, type de contrat) est écartée.
- **Information absente : l'offre reste.** Une offre qui ne dit rien sur un critère n'est
  pas écartée pour ce critère. Mieux vaut trier une offre de trop que rater la bonne.
- **CV honnête.** Un CV adapté réordonne, reformule et met en avant ce qui est vrai. Il
  n'invente jamais une compétence, une expérience ou un diplôme, et ne reprend un mot-clé
  de l'offre que si le profil le justifie. La personne voit chaque changement.
- **Rien ne part tout seul.** L'application n'envoie jamais de candidature ni d'e-mail
  à la place de la personne.
- **Données privées.** Le profil et les données restent sur la machine
  (`config/profile.local.yaml`, `data/`), jamais sur GitHub.
- **Boîte mail (plus tard).** Lecture seule, traitement sur la machine, uniquement les
  e-mails des entreprises où une candidature a été envoyée ; jamais d'envoi ni de
  suppression.

## Feuille de route

| Phase | Objectif | Issues |
|---|---|---|
| 1. Base saine | Ménage, cette page, relecture des ADR, filtres stricts vérifiés une fois sur de vraies offres | #282 |
| 1 bis. Trier en 5 minutes | Voir les nouvelles offres, les lire à côté de la liste et finir le tri en quelques minutes ([conception](design/2026-12-23-triage-design.md)) | — |
| 2. L'application connaît la personne | Importer un CV pour remplir et mettre à jour le profil | #290 |
| 3. Postuler | Pour une offre choisie : CV adapté lisible par les ATS, lettre si besoin, e-mail type pour l'entreprise | #292 |
| 4. Suivre | Onglet des candidatures (envoyée, en attente, acceptée, refusée) et relance après 7 jours | — |
| 5. E-mails | Repérer les réponses dans la boîte mail, ranger les refus avec leur motif, statistiques | — |

Chaque phase doit être utile seule. On ne commence une phase qu'une fois la précédente
terminée.

La rédaction des CV, lettres et e-mails (phase 3) se fait d'abord avec un assistant de
code (Claude Code) qui lit l'offre et le profil, et écrit des fichiers locaux que la
personne relit et envoie elle-même. Un bouton dans l'application viendra éventuellement
plus tard.

## Ce que le projet ne fait pas

- Plusieurs utilisateurs, un service hébergé, ou un installateur pensé pour le grand
  public.
- D'autres pays que la France, ou des offres en anglais.
- Une réécriture de l'application : on améliore l'existant.
- Une IA payante dans le cloud intégrée à l'application. L'IA locale reste optionnelle
  et désactivée par défaut.
- Un apprentissage automatique caché à partir du comportement de la personne
  ([ADR 0034](adr/0034-remove-personal-learning.md)).

## Vocabulaire

Les termes du domaine sont définis dans le glossaire [`CONTEXT.md`](../CONTEXT.md).
