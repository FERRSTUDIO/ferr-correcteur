# Ferr Correcteur

**Français** · [English](README.en.md)

Corrige, reformule, simplifie ou traduit le texte sélectionné, dans n'importe quelle application Windows, avec un raccourci clavier. Gratuit.

| Raccourci | Action |
|---|---|
| Alt+C | Correction (orthographe, grammaire, ponctuation) |
| Alt+R | Reformulation |
| Alt+S | Simplification |
| Alt+T | Traduction français ↔ anglais |
| Alt+W | Consigne libre (sans sélection : écrit au curseur) |

Sans sélection, Alt+C/R/S/T prend tout le champ où se trouve le curseur (jusqu'à 12 000 caractères).
Le résultat remplace le texte seulement si la fenêtre d'origine est encore au premier plan. Sinon, il reste dans le presse-papier.

## Ce qu'il faut

- Windows 10 ou 11, Python 3.11+

Un des trois, au choix :

- **Claude Code** connecté à votre compte claude.ai (abonnement Pro ou Max). Sans clé API. Environ 2 secondes par correction.
- **Codex** connecté à votre compte ChatGPT (abonnement Plus ou Pro) : `npm install -g @openai/codex` puis `codex login`. Sans clé API. Environ 4 secondes.
- **Ollama** en local (`ollama pull gemma3:12b`), sans compte, plus lent.

Par défaut, il prend Claude Code s'il est installé, sinon Codex, et Ollama en secours si l'abonnement ne répond pas (connexion expirée, quota atteint).

## Installer

```powershell
git clone https://github.com/FERRSTUDIO/ferr-correcteur
cd ferr-correcteur
pip install -r requirements.txt
pythonw ferr_correcteur.py
```

Une icône apparaît dans la barre des tâches (clic droit : Ouvrir le dossier, Quitter).
Au premier lancement, `config.json` est créé à côté du programme.

Pour le lancer au démarrage de Windows : un raccourci vers `pythonw ferr_correcteur.py` dans `shell:startup`.

## Réglages (`config.json`)

| Clé | Rôle |
|---|---|
| `mode` | `abonnement` (Claude Code, sinon Codex, puis Ollama), `claude`, `codex` ou `local` (Ollama seulement) |
| `modele_abonnement` | modèle Claude : `sonnet` par défaut |
| `modele_codex` | modèle Codex : vide = celui par défaut de Codex |
| `modele`, `ollama_url` | modèle et adresse d'Ollama |
| `langue_1`, `langue_2`, `variante_anglais` | langues de la traduction |
| `ton_reformulation` | ton de la reformulation |
| `raccourcis` | lettre de chaque raccourci (avec Alt) |
| `selection_auto`, `selection_auto_max` | prendre tout le champ sans sélection, et sa limite |

En cas de souci : `journal.txt` dans le dossier.

## Confidentialité

Le texte part vers Claude ou ChatGPT par votre propre compte, ou reste sur votre PC avec Ollama. Rien ne passe par un serveur tiers.
Les dernières corrections sont gardées dans `historique.json`, en local.

## Licence

MIT, Ferr Studio.
