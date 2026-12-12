# Ferr Correcteur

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
- **Claude Code** connecté à votre compte claude.ai (abonnement Pro ou Max) : c'est lui qui corrige, sans clé API. Environ 2 secondes par correction.
- Ou, à défaut, **Ollama** en local (`ollama pull gemma3:12b`), plus lent.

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
| `mode` | `abonnement` (Claude Code, puis Ollama s'il échoue) ou `local` (Ollama seulement) |
| `modele_abonnement` | modèle Claude : `sonnet` par défaut |
| `modele`, `ollama_url` | modèle et adresse d'Ollama |
| `langue_1`, `langue_2`, `variante_anglais` | langues de la traduction |
| `ton_reformulation` | ton de la reformulation |
| `raccourcis` | lettre de chaque raccourci (avec Alt) |
| `selection_auto`, `selection_auto_max` | prendre tout le champ sans sélection, et sa limite |

En cas de souci : `journal.txt` dans le dossier.

## Confidentialité

Le texte part vers Claude par votre propre compte, ou reste sur votre PC avec Ollama. Rien ne passe par un serveur tiers.
Les dernières corrections sont gardées dans `historique.json`, en local.

## Licence

MIT, Ferr Studio.
