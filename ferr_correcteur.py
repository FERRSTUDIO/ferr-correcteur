"""Ferr Correcteur : corriger, reformuler, simplifier, traduire le texte sélectionné.

Alt+C correction · Alt+R reformulation · Alt+S simplification · Alt+T traduction · Alt+W consigne libre.
Le texte part sur votre abonnement Claude (Claude Code) ou ChatGPT (Codex), ou sur Ollama en local.
"""

from __future__ import annotations

import ctypes
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import requests
import win32clipboard
import win32con

from consignes import construire
from notif_verre import NotifVerre

FIGE = getattr(sys, "frozen", False)  # True dans le .exe distribué
DOSSIER = Path(sys.executable).resolve().parent if FIGE else Path(__file__).resolve().parent
NOM = "Ferr Correcteur"
FICHIER_CONFIG = DOSSIER / "config.json"
FICHIER_JOURNAL = DOSSIER / "journal.txt"
FICHIER_HISTORIQUE = DOSSIER / "historique.json"

CONFIG_DEFAUT = {
    "ollama_url": "http://localhost:11434",
    "modele": "gemma3:12b",
    "garder_en_memoire": "2h",
    "langue_1": "français",
    "langue_2": "anglais",
    "variante_anglais": "américain",
    "ton_reformulation": "professionnel et direct",
    "raccourcis": {
        "correction": "C",
        "reformulation": "R",
        "simplification": "S",
        "traduction": "T",
        "consigne": "W",
    },
    # abonnement = Claude Code, sinon Codex, puis Ollama s'ils échouent
    # claude = Claude Code seulement · codex = Codex seulement · local = Ollama seulement
    "mode": "abonnement",
    "modele_abonnement": "sonnet",
    "modele_codex": "",
}

LIBELLES = {
    "correction": "Correction",
    "reformulation": "Reformulation",
    "simplification": "Simplification",
    "traduction": "Traduction",
    "consigne": "Consigne",
}

FAIT = {
    "correction": "Corrigé",
    "reformulation": "Reformulé",
    "simplification": "Simplifié",
    "traduction": "Traduit",
    "consigne": "Fait",
}

# ---------------------------------------------------------------- config / journal


def charger_config() -> dict:
    config = json.loads(json.dumps(CONFIG_DEFAUT))
    if FICHIER_CONFIG.exists():
        try:
            lu = json.loads(FICHIER_CONFIG.read_text(encoding="utf-8-sig"))
            raccourcis = {**config["raccourcis"], **lu.get("raccourcis", {})}
            config.update(lu)
            config["raccourcis"] = raccourcis
        except (OSError, json.JSONDecodeError) as e:
            journal(f"config illisible, valeurs par défaut : {e}")
    else:
        FICHIER_CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    return config


_verrou_journal = threading.Lock()


def journal(message: str) -> None:
    ligne = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}\n"
    with _verrou_journal:
        try:
            with FICHIER_JOURNAL.open("a", encoding="utf-8") as f:
                f.write(ligne)
        except OSError:
            pass


def ajouter_historique(outil: str, avant: str, apres: str) -> None:
    try:
        historique = json.loads(FICHIER_HISTORIQUE.read_text(encoding="utf-8")) if FICHIER_HISTORIQUE.exists() else []
    except (OSError, json.JSONDecodeError):
        historique = []
    historique.insert(0, {"date": datetime.now().isoformat(timespec="seconds"), "outil": outil, "avant": avant, "apres": apres})
    FICHIER_HISTORIQUE.write_text(json.dumps(historique[:500], ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- Windows

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

MOD_ALT, MOD_NOREPEAT = 0x0001, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN = 0x11, 0x10, 0x12, 0x5B, 0x5C
VK_FIN, VK_DROITE = 0x23, 0x27
VK_MASQUE = 0xE8  # touche non attribuée : empêche Windows d'ouvrir la barre de menus au relâchement d'Alt

user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]


def touche(vk: int, relacher: bool = False) -> None:
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP if relacher else 0, 0)


def combinaison(*vks: int) -> None:
    for vk in vks:
        touche(vk)
        time.sleep(0.01)
    for vk in reversed(vks):
        touche(vk, relacher=True)
        time.sleep(0.01)


def touche_enfoncee(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def attendre_modificateurs_relaches(delai: float = 2.0) -> None:
    fin = time.time() + delai
    while time.time() < fin:
        if not any(touche_enfoncee(vk) for vk in (VK_MENU, VK_CONTROL, VK_SHIFT, VK_LWIN, VK_RWIN)):
            return
        time.sleep(0.01)


def mettre_au_premier_plan(hwnd) -> None:
    if not hwnd:
        return
    devant = user32.GetForegroundWindow()
    fil_devant = user32.GetWindowThreadProcessId(devant, None)
    fil_moi = kernel32.GetCurrentThreadId()
    if fil_devant and fil_devant != fil_moi:
        user32.AttachThreadInput(fil_moi, fil_devant, True)
        user32.SetForegroundWindow(hwnd)
        user32.AttachThreadInput(fil_moi, fil_devant, False)
    else:
        user32.SetForegroundWindow(hwnd)


# ---------------------------------------------------------------- presse-papier


def _ouvrir_presse_papier() -> None:
    for _ in range(40):
        try:
            win32clipboard.OpenClipboard()
            return
        except win32clipboard.error:
            time.sleep(0.025)
    raise RuntimeError("presse-papier occupé")


def lire_presse_papier() -> str | None:
    _ouvrir_presse_papier()
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        return None
    finally:
        win32clipboard.CloseClipboard()


def ecrire_presse_papier(texte: str | None) -> None:
    _ouvrir_presse_papier()
    try:
        win32clipboard.EmptyClipboard()
        if texte is not None:
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, texte)
    finally:
        win32clipboard.CloseClipboard()


def copier_selection() -> str | None:
    attendre_modificateurs_relaches()
    sequence = user32.GetClipboardSequenceNumber()
    combinaison(VK_CONTROL, ord("C"))
    fin = time.time() + 0.8
    while time.time() < fin:
        if user32.GetClipboardSequenceNumber() != sequence:
            time.sleep(0.03)
            try:
                return lire_presse_papier()
            except RuntimeError:
                return None
        time.sleep(0.015)
    return None


def selectionner_champ() -> str | None:
    """Sans selection : prend tout le contenu du champ ou se trouve le curseur (Ctrl+A)."""
    attendre_modificateurs_relaches()
    combinaison(VK_CONTROL, ord("A"))
    time.sleep(0.05)
    return copier_selection()


def replier_selection() -> None:
    """Annule une selection automatique non utilisee, sans modifier le texte."""
    combinaison(VK_DROITE)


def coller(texte: str, ancien: str | None) -> None:
    ecrire_presse_papier(texte)
    time.sleep(0.04)
    combinaison(VK_CONTROL, ord("V"))
    time.sleep(0.35)
    try:
        ecrire_presse_papier(ancien)
    except RuntimeError:
        pass


# ---------------------------------------------------------------- modèle

NUM_CTX = 8192  # identique partout, sinon Ollama recharge le modèle à chaque appel

class ErreurService(Exception):
    """Message lisible à montrer tel quel (service indisponible)."""


def appeler_ollama(config: dict, systeme: str, paires: list[tuple[str, str]], utilisateur: str) -> str:
    messages = [{"role": "system", "content": systeme}]
    for avant, apres in paires:
        messages.append({"role": "user", "content": f"<texte>\n{avant}\n</texte>"})
        messages.append({"role": "assistant", "content": apres})
    messages.append({"role": "user", "content": utilisateur})
    reponse = requests.post(
        f"{config['ollama_url']}/api/chat",
        json={
            "model": config["modele"],
            "messages": messages,
            "stream": False,
            "keep_alive": config["garder_en_memoire"],
            "options": {"temperature": 0.2, "num_ctx": NUM_CTX},
        },
        timeout=180,
    )
    reponse.raise_for_status()
    return reponse.json()["message"]["content"]


SANS_PREAMBULE = (
    "Never explain, never add a preface or a note: your whole answer is pasted as-is in place of the text."
)


def consignes_cli(systeme: str, paires: list[tuple[str, str]]) -> str:
    exemples = "\n\n".join(f"Example input:\n<texte>\n{a}\n</texte>\nExample output:\n{b}" for a, b in paires)
    return "\n\n".join(x for x in (systeme, exemples, SANS_PREAMBULE) if x)


def appeler_claude(config: dict, systeme: str, paires: list[tuple[str, str]], utilisateur: str) -> str:
    """Claude Code en ligne de commande, sur l'abonnement claude.ai (pas de clé API).

    Sans réglages, outils ni MCP, il démarre en ~2 s au lieu de ~30 s.
    """
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("claude introuvable")
    consignes = consignes_cli(systeme, paires)
    r = subprocess.run(
        [exe, "-p", "--output-format", "json", "--model", config.get("modele_abonnement", "sonnet"),
         "--tools", "", "--setting-sources", "", "--no-session-persistence", "--system-prompt", consignes],
        input=utilisateur, capture_output=True, text=True, check=False, encoding="utf-8", timeout=60,
        cwd=os.environ.get("TEMP") or None, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        donnees = json.loads(r.stdout)
    except ValueError as e:
        raise RuntimeError(f"claude : sortie illisible ({(r.stderr or r.stdout)[-200:]!r})") from e
    if donnees.get("is_error") or not donnees.get("result"):
        raise RuntimeError(f"claude : {str(donnees.get('result'))[:200]}")
    return donnees["result"]


def appeler_codex(config: dict, systeme: str, paires: list[tuple[str, str]], utilisateur: str) -> str:
    """Codex en ligne de commande, sur l'abonnement ChatGPT (pas de clé API). ~4 s.

    Sans réglages ni règles de l'utilisateur, en lecture seule, sans session gardée.
    """
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError("codex introuvable")
    consigne = consignes_cli(systeme, paires) + "\n\n" + utilisateur
    modele = config.get("modele_codex") or ""
    with tempfile.TemporaryDirectory(prefix="ferr-correcteur-") as dossier:
        sortie = Path(dossier) / "reponse.txt"
        r = subprocess.run(
            [exe, "exec", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
             "-s", "read-only", "-c", "model_reasoning_effort=low", "--color", "never",
             *(["-m", modele] if modele else []), "-o", str(sortie), "-"],
            input=consigne, capture_output=True, text=True, check=False, encoding="utf-8", timeout=90,
            cwd=dossier, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        resultat = sortie.read_text(encoding="utf-8").strip() if sortie.exists() else ""
    if r.returncode != 0 or not resultat:
        raise RuntimeError(f"codex : {(r.stderr or r.stdout or '').strip()[-200:]}")
    return resultat


SERVICES = {"claude": appeler_claude, "codex": appeler_codex}
ORDRE = {"abonnement": ["claude", "codex"], "claude": ["claude"], "codex": ["codex"], "local": []}


def generer(config: dict, outil: str, texte: str | None, consigne: str) -> str:
    systeme, paires, utilisateur = construire(outil, config, texte, consigne)
    ordre = ORDRE.get(config.get("mode", "abonnement"), ORDRE["abonnement"])
    erreurs = []
    for nom in ordre:
        try:
            return SERVICES[nom](config, systeme, paires, utilisateur)
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            # pas installé, connexion expirée, quota atteint… : le suivant prend le relais
            journal(f"{nom} indisponible ({e})")
            erreurs.append(nom.capitalize())
    try:
        return appeler_ollama(config, systeme, paires, utilisateur)
    except requests.ConnectionError as e:
        if not erreurs:
            raise
        raise ErreurService(f"{' et '.join(erreurs)} indisponible (installation, connexion ou quota) et Ollama absent") from e


NUMERO = re.compile(r"^(\s*)(\d+)([.)])")


def remettre_numeros(texte: str, original: str) -> str:
    """Le modèle renumérote parfois une liste (1, 3, 4 -> 1, 2, 3) : on remet ceux d'origine."""
    lignes_res = texte.replace("\r\n", "\n").split("\n")
    lignes_ori = original.replace("\r\n", "\n").split("\n")
    if len(lignes_res) != len(lignes_ori):
        return texte
    for i, (res, ori) in enumerate(zip(lignes_res, lignes_ori)):
        m_ori, m_res = NUMERO.match(ori), NUMERO.match(res)
        if m_ori and m_res:
            lignes_res[i] = m_ori.group(0) + res[m_res.end() :]
    return "\n".join(lignes_res)


def nettoyer(resultat: str, original: str) -> str:
    texte = resultat.strip()
    texte = re.sub(r"^```[a-zA-Z]*\n|\n?```$", "", texte).strip()
    texte = re.sub(r"^<texte>\s*|\s*</texte>$", "", texte).strip()
    coeur = original.strip()
    for g1, g2 in (('"', '"'), ("«", "»"), ("“", "”")):
        if texte.startswith(g1) and texte.endswith(g2) and not (coeur.startswith(g1) and coeur.endswith(g2)):
            texte = texte[len(g1) : -len(g2)].strip()
    texte = remettre_numeros(texte, coeur)
    debut = original[: len(original) - len(original.lstrip())]
    fin = original[len(original.rstrip()) :]
    texte = texte.replace("\r\n", "\n")
    if "\r\n" in original:
        texte = texte.replace("\n", "\r\n")
    return debut + texte + fin


def prechauffer(config: dict) -> None:
    if config.get("mode", "abonnement") != "local":
        return
    try:
        requests.post(
            f"{config['ollama_url']}/api/generate",
            json={"model": config["modele"], "keep_alive": config["garder_en_memoire"], "options": {"num_ctx": NUM_CTX}},
            timeout=180,
        ).raise_for_status()
        journal(f"modèle chargé : {config['modele']}")
    except requests.RequestException as e:
        journal(f"préchauffage impossible : {e}")


# ---------------------------------------------------------------- interface


class Interface:
    def __init__(self) -> None:
        self.racine = tk.Tk()
        self.racine.withdraw()
        self.file: queue.Queue = queue.Queue()
        self.notif = NotifVerre(self.racine)
        self.racine.after(40, self._traiter_file)

    # appelé depuis n'importe quel fil
    # etat : "attente" (rond qui tourne), "ok" (coche verte), "neutre" (coche grise), "alerte" (point ambre)
    def montrer(self, texte: str, duree: float | None = None, etat: str = "attente", fenetre=None) -> None:
        self.file.put(("bulle", texte, duree, etat, fenetre))

    def demander_consigne(self) -> str | None:
        evenement = threading.Event()
        boite: dict = {}
        self.file.put(("consigne", evenement, boite))
        evenement.wait()
        return boite.get("valeur")

    def _traiter_file(self) -> None:
        try:
            while True:
                element = self.file.get_nowait()
                if element[0] == "bulle":
                    _, texte, duree, etat, fenetre = element
                    try:
                        self.notif.montrer(texte, etat, duree, fenetre)
                    except Exception as e:  # noqa: BLE001 - une notif ratée ne doit pas tuer l'outil
                        journal(f"notification impossible : {type(e).__name__} {e}")
                elif element[0] == "consigne":
                    self._fenetre_consigne(element[1], element[2])
                elif element[0] == "quitter":
                    self.racine.destroy()
                    return
        except queue.Empty:
            pass
        self.racine.after(40, self._traiter_file)

    def _fenetre_consigne(self, evenement: threading.Event, boite: dict) -> None:
        fenetre = tk.Toplevel(self.racine)
        fenetre.title("Consigne")
        fenetre.resizable(False, False)
        fenetre.attributes("-topmost", True)
        fenetre.configure(bg="#111111")
        champ = tk.Entry(
            fenetre, width=56, font=("Segoe UI", 12), bg="#111111", fg="#ffffff",
            insertbackground="#ffffff", relief="flat", highlightthickness=0,
        )
        champ.pack(padx=16, pady=12)
        fenetre.update_idletasks()
        largeur, hauteur = fenetre.winfo_reqwidth(), fenetre.winfo_reqheight()
        x = (self.racine.winfo_screenwidth() - largeur) // 2
        y = int(self.racine.winfo_screenheight() * 0.35)
        fenetre.geometry(f"{largeur}x{hauteur}+{x}+{y}")

        def terminer(valeur: str | None) -> None:
            if evenement.is_set():
                return
            boite["valeur"] = valeur
            fenetre.destroy()
            evenement.set()

        champ.bind("<Return>", lambda _e: terminer(champ.get().strip() or None))
        champ.bind("<Escape>", lambda _e: terminer(None))
        fenetre.after(90_000, lambda: terminer(None))
        fenetre.update()
        hwnd = user32.GetParent(fenetre.winfo_id()) or fenetre.winfo_id()
        mettre_au_premier_plan(hwnd)
        fenetre.focus_force()
        champ.focus_set()
        journal(f"fenêtre consigne ouverte, au premier plan : {user32.GetForegroundWindow() == hwnd}")


# ---------------------------------------------------------------- traitement


class Correcteur:
    def __init__(self, config: dict, interface: Interface) -> None:
        self.config = config
        self.interface = interface
        self.travaux: queue.Queue = queue.Queue()
        self.occupe = threading.Event()

    def lancer(self, outil: str) -> None:
        if self.occupe.is_set():
            return
        self.occupe.set()
        self.travaux.put((outil, user32.GetForegroundWindow()))

    def boucle(self) -> None:
        while True:
            outil, fenetre = self.travaux.get()
            try:
                self._traiter(outil, fenetre)
            except ErreurService as e:
                journal(f"{outil} : {e}")
                self.interface.montrer(str(e), 3.5, "alerte")
            except Exception as e:  # noqa: BLE001 - un échec ne doit jamais tuer l'outil
                journal(f"{outil} : erreur {type(e).__name__} {e}")
                self.interface.montrer("Erreur, voir journal.txt", 3.5, "alerte")
            finally:
                self.occupe.clear()

    def _traiter(self, outil: str, fenetre) -> None:
        try:
            ancien = lire_presse_papier()
        except RuntimeError:
            ancien = None
        selection = copier_selection()
        if selection is not None and not selection.strip():
            selection = None
        journal(f"{outil} : raccourci reçu, sélection {len(selection) if selection else 0} caractères")

        consigne = ""
        if outil == "consigne":
            consigne = self.interface.demander_consigne() or ""
            journal(f"consigne : {consigne!r}")
            mettre_au_premier_plan(fenetre)
            time.sleep(0.12)
            if not consigne:
                self._restaurer(ancien)
                return
        elif selection is None:
            if not self.config.get("selection_auto", True):
                self._restaurer(ancien)
                self.interface.montrer("Sélectionne du texte d'abord", 2.2, "alerte", fenetre)
                return
            selection = selectionner_champ()
            if selection is not None and not selection.strip():
                selection = None
            limite = int(self.config.get("selection_auto_max", 12000))
            if selection is None:
                replier_selection()
                self._restaurer(ancien)
                self.interface.montrer("Rien à prendre ici", 2.2, "alerte", fenetre)
                journal(f"{outil} : sélection auto vide")
                return
            if len(selection) > limite:
                replier_selection()
                self._restaurer(ancien)
                self.interface.montrer("Champ trop long : sélectionne le passage", 3.0, "alerte", fenetre)
                journal(f"{outil} : sélection auto {len(selection)} caractères > {limite}, abandon")
                return
            journal(f"{outil} : sélection auto de {len(selection)} caractères")

        self.interface.montrer(f"{LIBELLES[outil]}…", fenetre=fenetre)
        debut = time.time()
        brut = generer(self.config, outil, selection, consigne)
        resultat = nettoyer(brut, selection or "")

        duree = time.time() - debut
        identique = selection is not None and resultat == selection
        if identique:
            self._restaurer(ancien)
            self.interface.montrer("Rien à corriger" if outil == "correction" else "Rien à changer", 1.6, "neutre")
            journal(f"{outil} : rien à changer ({duree:.1f} s)")
            return
        mettre_au_premier_plan(fenetre)
        time.sleep(0.05)
        attendre_modificateurs_relaches()
        if not fenetre or user32.GetForegroundWindow() != fenetre:
            # jamais coller ailleurs que dans la fenêtre d'origine
            self._restaurer(resultat)
            self.interface.montrer("Résultat copié : Ctrl+V pour le coller", 3.5, "alerte")
            journal(f"{outil} : fenêtre d'origine plus au premier plan, résultat laissé dans le presse-papier")
        else:
            coller(resultat, ancien)
            self.interface.montrer(FAIT[outil], 1.4, "ok")
        journal(f"{outil} : {len(selection or '')} → {len(resultat)} caractères en {duree:.1f} s")
        ajouter_historique(outil, selection or consigne, resultat)

    @staticmethod
    def _restaurer(ancien: str | None) -> None:
        try:
            ecrire_presse_papier(ancien)
        except RuntimeError:
            pass


def boucle_raccourcis(config: dict, correcteur: Correcteur, interface: Interface, fil_pret: dict) -> None:
    fil_pret["id"] = kernel32.GetCurrentThreadId()
    outils = {}
    pris = []
    for numero, (outil, lettre) in enumerate(config["raccourcis"].items(), start=1):
        vk = ord(lettre.upper())
        if user32.RegisterHotKey(None, numero, MOD_ALT | MOD_NOREPEAT, vk):
            outils[numero] = outil
        else:
            pris.append(f"Alt+{lettre.upper()}")
    if pris:
        journal(f"raccourcis déjà pris par une autre appli : {', '.join(pris)}")
        interface.montrer(f"Déjà pris : {', '.join(pris)}", 5, "alerte")
    else:
        journal("raccourcis actifs : " + ", ".join(f"Alt+{l.upper()}" for l in config["raccourcis"].values()))

    message = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if message.message == WM_HOTKEY and message.wParam in outils:
            combinaison(VK_MASQUE)  # Alt seul relâché ne doit pas ouvrir les menus de l'appli
            correcteur.lancer(outils[message.wParam])
    for numero in outils:
        user32.UnregisterHotKey(None, numero)


# ---------------------------------------------------------------- icône


def lancer_icone(interface: Interface, fil_raccourcis: dict) -> None:
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError:
        return

    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    dessin = ImageDraw.Draw(image)
    dessin.ellipse((2, 2, 62, 62), fill=(17, 17, 17, 255))
    dessin.arc((16, 16, 48, 48), start=45, end=315, fill=(255, 255, 255, 255), width=7)

    def quitter(icone, _element) -> None:
        icone.stop()
        if fil_raccourcis.get("id"):
            user32.PostThreadMessageW(fil_raccourcis["id"], WM_QUIT, 0, 0)
        interface.file.put(("quitter",))

    def ouvrir_dossier(_icone, _element) -> None:
        os.startfile(DOSSIER)

    icone = pystray.Icon(
        "ferr-correcteur",
        image,
        NOM,
        menu=pystray.Menu(
            pystray.MenuItem("Ouvrir le dossier", ouvrir_dossier),
            pystray.MenuItem("Quitter", quitter),
        ),
    )
    icone.run_detached()


# ---------------------------------------------------------------- démarrage


def main() -> None:
    mutex = kernel32.CreateMutexW(None, False, "ferr-correcteur-unique")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        sys.exit(0)
    _ = mutex
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except OSError:
        pass

    config = charger_config()
    interface = Interface()
    correcteur = Correcteur(config, interface)
    fil_raccourcis: dict = {}

    threading.Thread(target=correcteur.boucle, daemon=True).start()
    threading.Thread(target=boucle_raccourcis, args=(config, correcteur, interface, fil_raccourcis), daemon=True).start()
    threading.Thread(target=prechauffer, args=(config,), daemon=True).start()
    lancer_icone(interface, fil_raccourcis)
    journal("démarrage")
    interface.racine.mainloop()
    journal("arrêt")
    os._exit(0)


if __name__ == "__main__":
    main()
