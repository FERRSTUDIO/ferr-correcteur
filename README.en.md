# Ferr Correcteur

[Français](README.md) · **English**

Proofreads, rewords, simplifies or translates the selected text, in any Windows app, with a keyboard shortcut. Free.

| Shortcut | Action |
|---|---|
| Alt+C | Proofreading (spelling, grammar, punctuation) |
| Alt+R | Rewording |
| Alt+S | Simplifying |
| Alt+T | Translation French ↔ English |
| Alt+W | Free instruction (with nothing selected: writes at the cursor) |

With nothing selected, Alt+C/R/S/T takes the whole field the cursor is in (up to 12,000 characters).
The result replaces the text only if the original window is still in front. Otherwise, it stays in the clipboard.

## Requirements

- Windows 10 or 11, Python 3.11+

One of these three:

- **Claude Code** signed in to your claude.ai account (Pro or Max plan). No API key. About 2 seconds per correction.
- **Codex** signed in to your ChatGPT account (Plus or Pro plan): `npm install -g @openai/codex` then `codex login`. No API key. About 4 seconds.
- **Ollama** running locally (`ollama pull gemma3:12b`), no account, slower.

By default, it uses Claude Code if installed, otherwise Codex, and falls back to Ollama if your plan doesn't respond (expired sign-in, quota reached).

## Install

```powershell
git clone https://github.com/FERRSTUDIO/ferr-correcteur
cd ferr-correcteur
pip install -r requirements.txt
pythonw ferr_correcteur.py
```

An icon appears in the taskbar (right-click: Ouvrir le dossier = open folder, Quitter = quit).
On first launch, `config.json` is created next to the program.

To start it with Windows: put a shortcut to `pythonw ferr_correcteur.py` in `shell:startup`.

## Settings (`config.json`)

| Key | Role |
|---|---|
| `mode` | `abonnement` (Claude Code, otherwise Codex, then Ollama), `claude`, `codex` or `local` (Ollama only) |
| `modele_abonnement` | Claude model: `sonnet` by default |
| `modele_codex` | Codex model: empty = Codex's default |
| `modele`, `ollama_url` | Ollama model and address |
| `langue_1`, `langue_2`, `variante_anglais` | translation languages, e.g. `"English"`, `"German"`, `"British"` |
| `ton_reformulation` | rewording tone, e.g. `"friendly and short"` |
| `raccourcis` | letter of each shortcut (with Alt) |
| `selection_auto`, `selection_auto_max` | take the whole field when nothing is selected, and its limit |

The on-screen notifications are in French.
If something goes wrong: `journal.txt` in the folder.

## Privacy

Your text goes to Claude or ChatGPT through your own account, or stays on your PC with Ollama. Nothing goes through a third-party server.
Recent corrections are kept in `historique.json`, locally.

## License

MIT, Ferr Studio.
