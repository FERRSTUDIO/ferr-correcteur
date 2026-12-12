"""Notification en verre dépoli pour Windows : pilule translucide, flou de ce qu'il y a derrière, icône animée.

Fenêtre « layered » remplie par UpdateLayeredWindow : alpha par pixel, coins et ombre lissés,
jamais de focus volé, clics qui passent au travers.
"""

from __future__ import annotations

import ctypes
import math
import time
import tkinter as tk
from ctypes import wintypes

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageGrab

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x00080000, 0x00000020
WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST = 0x08000000, 0x00000080, 0x00000008
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
HWND_TOPMOST = wintypes.HWND(-1)
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010
ULW_ALPHA, AC_SRC_OVER, AC_SRC_ALPHA = 0x02, 0x00, 0x01
MONITOR_DEFAULTTONEAREST = 2


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE),
    wintypes.HDC, ctypes.POINTER(wintypes.POINT), wintypes.COLORREF, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD]
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateDIBSection.argtypes = [wintypes.HDC, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]

WS_POPUP = 0x80000000
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON), ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR), ("hIconSm", wintypes.HICON)]


user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                   wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

_procedure = WNDPROC(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l))  # gardée en vie


def creer_fenetre_native():
    """Fenêtre popup layered, créée dans le fil Tk : sa boucle de messages la sert aussi."""
    instance = kernel32.GetModuleHandleW(None)
    classe = WNDCLASSEXW(cbSize=ctypes.sizeof(WNDCLASSEXW), lpfnWndProc=_procedure, hInstance=instance,
                         lpszClassName="FerrCorrecteurNotifVerre")
    user32.RegisterClassExW(ctypes.byref(classe))  # échoue sans gravité si déjà enregistrée
    hwnd = user32.CreateWindowExW(WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
                                  | WS_EX_TOPMOST, "FerrCorrecteurNotifVerre", "Ferr Correcteur", WS_POPUP,
                                  0, 0, 1, 1, None, None, instance, None)
    if not hwnd:
        raise OSError(f"CreateWindowExW : erreur {ctypes.get_last_error()}")
    return hwnd


# ---------------------------------------------------------------- dessin

VERT, AMBRE = (48, 209, 88), (255, 159, 10)
POLICE = r"C:\Windows\Fonts\seguisb.ttf"
SUR = 4  # suréchantillonnage des formes


def facteur_echelle() -> float:
    try:
        return user32.GetDpiForSystem() / 96
    except AttributeError:
        return 1.0


def ease_out_cubic(t: float) -> float:
    return 1 - (1 - min(max(t, 0), 1)) ** 3


def ease_out_back(t: float) -> float:
    t = min(max(t, 0), 1)
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


class Rendu:
    """Toutes les dimensions en pixels physiques."""

    def __init__(self, echelle: float) -> None:
        self.s = echelle
        self.h = round(46 * echelle)
        self.marge = round(26 * echelle)
        self.pad_g = round(14 * echelle)
        self.pad_d = round(20 * echelle)
        self.icone = round(20 * echelle)
        self.ecart = round(10 * echelle)
        self.largeur_max = round(520 * echelle)
        self.police = ImageFont.truetype(POLICE, round(14.5 * echelle))

    def largeur_pour(self, texte: str) -> int:
        return min(self.largeur_max, self.pad_g + self.icone + self.ecart + self.mesurer(texte) + self.pad_d)

    def mesurer(self, texte: str) -> int:
        return math.ceil(self.police.getlength(texte))

    def tronquer(self, texte: str, place: int) -> str:
        if self.mesurer(texte) <= place:
            return texte
        while texte and self.mesurer(texte + "…") > place:
            texte = texte[:-1]
        return texte.rstrip() + "…"

    # -- calque fixe : ombre + verre + liseré + texte
    def calque(self, fond: Image.Image, sombre: bool, largeur: int, texte: str) -> Image.Image:
        W, H = fond.width, self.h + 2 * self.marge
        x0 = (W - largeur) // 2
        y0 = self.marge
        rayon = self.h / 2

        # masque de la pilule, lissé
        masque_g = Image.new("L", (W * SUR, H * SUR), 0)
        ImageDraw.Draw(masque_g).rounded_rectangle(
            (x0 * SUR, y0 * SUR, (x0 + largeur) * SUR - 1, (y0 + self.h) * SUR - 1), radius=rayon * SUR, fill=255)
        masque = masque_g.resize((W, H), Image.LANCZOS)

        # ombre douce, décalée vers le bas
        ombre_m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(ombre_m).rounded_rectangle(
            (x0 + 2 * self.s, y0 + 8 * self.s, x0 + largeur - 2 * self.s, y0 + self.h + 6 * self.s), radius=rayon, fill=255)
        ombre_m = ombre_m.filter(ImageFilter.GaussianBlur(13 * self.s))
        ombre = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ombre.putalpha(ombre_m.point(lambda v: v * (0.55 if sombre else 0.32)))

        # verre : fond flouté + voile
        verre = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        verre.paste(fond.crop((0, 0, W, H)).convert("RGBA"), (0, 0))
        voile = (24, 24, 28, 118) if sombre else (255, 255, 255, 150)
        verre = Image.alpha_composite(verre, Image.new("RGBA", (W, H), voile))

        # reflet : dégradé clair en haut
        reflet = np.zeros((H, W, 4), dtype=np.uint8)
        reflet[..., :3] = 255
        hauteurs = np.clip((np.arange(H) - y0) / self.h, 0, 1)
        reflet[..., 3] = ((1 - hauteurs) ** 2 * (34 if sombre else 60))[:, None].astype(np.uint8)
        verre = Image.alpha_composite(verre, Image.fromarray(reflet, "RGBA"))

        # grain très léger
        rng = np.random.default_rng(7)
        grain = rng.integers(0, 255, (H, W), dtype=np.uint8)
        g = np.zeros((H, W, 4), dtype=np.uint8)
        g[..., :3] = grain[..., None]
        g[..., 3] = 7
        verre = Image.alpha_composite(verre, Image.fromarray(g, "RGBA"))
        verre.putalpha(masque)

        # liseré lumineux, plus fort en haut
        lis_g = Image.new("L", (W * SUR, H * SUR), 0)
        ImageDraw.Draw(lis_g).rounded_rectangle(
            (x0 * SUR, y0 * SUR, (x0 + largeur) * SUR - 1, (y0 + self.h) * SUR - 1),
            radius=rayon * SUR, outline=255, width=max(SUR, round(1.2 * self.s * SUR)))
        lis_a = np.asarray(lis_g.resize((W, H), Image.LANCZOS), dtype=np.float32) / 255
        degrade = np.clip(1 - (np.arange(H) - y0) / self.h, 0.35, 1)[:, None]
        lis = np.zeros((H, W, 4), dtype=np.uint8)
        lis[..., :3] = 255
        lis[..., 3] = (lis_a * degrade * (95 if sombre else 210)).astype(np.uint8)

        image = Image.alpha_composite(ombre, verre)
        image = Image.alpha_composite(image, Image.fromarray(lis, "RGBA"))
        if not sombre:  # contour sombre très fin, pour décoller du fond clair
            cont_g = Image.new("L", (W * SUR, H * SUR), 0)
            ImageDraw.Draw(cont_g).rounded_rectangle(
                (x0 * SUR - SUR, y0 * SUR - SUR, (x0 + largeur) * SUR + SUR - 1, (y0 + self.h) * SUR + SUR - 1),
                radius=rayon * SUR + SUR, outline=255, width=SUR)
            cont = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            cont.putalpha(cont_g.resize((W, H), Image.LANCZOS).point(lambda v: v * 0.10))
            image = Image.alpha_composite(image, cont)

        # texte
        couleur = (255, 255, 255, 240) if sombre else (20, 20, 22, 235)
        place = largeur - self.pad_g - self.icone - self.ecart - self.pad_d
        texte = self.tronquer(texte, place)
        d = ImageDraw.Draw(image)
        tx = x0 + self.pad_g + self.icone + self.ecart
        ty = y0 + self.h / 2
        d.text((tx, ty), texte, font=self.police, fill=couleur, anchor="lm")
        return image

    def zone_icone(self, largeur: int, W: int) -> tuple[int, int]:
        x0 = (W - largeur) // 2
        return x0 + self.pad_g, self.marge + (self.h - self.icone) // 2

    # -- icône, dessinée à chaque image
    def icone_image(self, etat: str, sombre: bool, t: float) -> Image.Image:
        taille = self.icone * SUR
        img = Image.new("RGBA", (taille, taille), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        encre = (255, 255, 255) if sombre else (20, 20, 22)
        trait = round(2.1 * self.s * SUR)
        m = trait // 2 + SUR

        if etat == "attente":
            d.ellipse((m, m, taille - m, taille - m), outline=(*encre, 50), width=trait)
            debut = (t * 400) % 360
            balayage = 90 + 50 * math.sin(t * 4)
            d.arc((m, m, taille - m, taille - m), debut, debut + balayage, fill=(*encre, 235), width=trait)
            r = (taille - 2 * m) / 2
            cx = cy = taille / 2
            for angle in (debut, debut + balayage):  # bouts arrondis
                a = math.radians(angle)
                px, py = cx + (r - trait / 2 + 0.5) * math.cos(a), cy + (r - trait / 2 + 0.5) * math.sin(a)
                d.ellipse((px - trait / 2, py - trait / 2, px + trait / 2, py + trait / 2), fill=(*encre, 235))
        else:
            echelle = ease_out_back(t / 0.32)
            if etat == "ok":
                fond, signe = (*VERT, 255), (255, 255, 255, 255)
            elif etat == "alerte":
                fond, signe = (*AMBRE, 255), (255, 255, 255, 255)
            else:
                fond, signe = (*encre, 40), (*encre, 230)
            r = (taille / 2 - SUR) * echelle
            c = taille / 2
            d.ellipse((c - r, c - r, c + r, c + r), fill=fond)
            if echelle > 0.5:
                k = r / (taille / 2)
                tr = max(SUR, round(2.0 * self.s * SUR * k))
                if etat == "alerte":
                    d.line((c, c - r * 0.48, c, c + r * 0.12), fill=signe, width=tr)
                    d.ellipse((c - tr * 0.6, c + r * 0.36 - tr * 0.6, c + tr * 0.6, c + r * 0.36 + tr * 0.6), fill=signe)
                else:
                    trace = ease_out_cubic((t - 0.1) / 0.25)
                    p1 = (c - r * 0.42, c + r * 0.02)
                    p2 = (c - r * 0.1, c + r * 0.34)
                    p3 = (c + r * 0.46, c - r * 0.3)
                    if trace > 0:
                        seg1 = min(trace / 0.4, 1)
                        a = (p1[0] + (p2[0] - p1[0]) * seg1, p1[1] + (p2[1] - p1[1]) * seg1)
                        d.line((p1, a), fill=signe, width=tr, joint="curve")
                        if trace > 0.4:
                            seg2 = (trace - 0.4) / 0.6
                            b = (p2[0] + (p3[0] - p2[0]) * seg2, p2[1] + (p3[1] - p2[1]) * seg2)
                            d.line((p2, b), fill=signe, width=tr, joint="curve")
                        for p in (p1, a):
                            d.ellipse((p[0] - tr / 2, p[1] - tr / 2, p[0] + tr / 2, p[1] + tr / 2), fill=signe)
        return img.resize((self.icone, self.icone), Image.LANCZOS)


def preparer_fond(capture: Image.Image, echelle: float) -> tuple[Image.Image, bool]:
    flou = capture.convert("RGB").filter(ImageFilter.GaussianBlur(22 * echelle))
    flou = ImageEnhance.Color(flou).enhance(1.6)
    luminance = float(np.asarray(flou.convert("L"), dtype=np.float32).mean())
    sombre = luminance < 140
    flou = ImageEnhance.Brightness(flou).enhance(0.92 if sombre else 1.04)
    return flou, sombre


# ---------------------------------------------------------------- fenêtre


def premultiplier_bgra(image: Image.Image) -> bytes:
    a = np.asarray(image, dtype=np.uint16)
    alpha = a[..., 3:4]
    rgb = (a[..., :3] * alpha + 127) // 255
    return np.concatenate([rgb[..., ::-1], alpha], axis=2).astype(np.uint8).tobytes()


def afficher_layered(hwnd, image: Image.Image, x: int, y: int, opacite: int) -> None:
    w, h = image.size
    ecran = user32.GetDC(None)
    memoire = gdi32.CreateCompatibleDC(ecran)
    entete = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    bitmap = gdi32.CreateDIBSection(memoire, ctypes.byref(entete), 0, ctypes.byref(bits), None, 0)
    ancien = gdi32.SelectObject(memoire, bitmap)
    try:
        donnees = premultiplier_bgra(image)
        ctypes.memmove(bits, donnees, len(donnees))
        melange = BLENDFUNCTION(AC_SRC_OVER, 0, max(0, min(255, opacite)), AC_SRC_ALPHA)
        user32.UpdateLayeredWindow(hwnd, ecran, ctypes.byref(wintypes.POINT(x, y)), ctypes.byref(wintypes.SIZE(w, h)),
                                   memoire, ctypes.byref(wintypes.POINT(0, 0)), 0, ctypes.byref(melange), ULW_ALPHA)
    finally:
        gdi32.SelectObject(memoire, ancien)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memoire)
        user32.ReleaseDC(None, ecran)


def zone_travail(hwnd_cible) -> wintypes.RECT:
    if hwnd_cible:
        moniteur = user32.MonitorFromWindow(hwnd_cible, MONITOR_DEFAULTTONEAREST)
    else:
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        moniteur = user32.MonitorFromPoint(point, MONITOR_DEFAULTTONEAREST)
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(moniteur, ctypes.byref(info))
    return info.rcWork


class NotifVerre:
    """À appeler uniquement depuis le fil Tk."""

    DUREE_ENTREE, DUREE_SORTIE, DUREE_LARGEUR = 0.24, 0.18, 0.2

    def __init__(self, racine: tk.Tk) -> None:
        self.racine = racine
        self.rendu = Rendu(facteur_echelle())
        self.hwnd = creer_fenetre_native()  # une Toplevel Tk refuse UpdateLayeredWindow (erreur 87)
        self.visible = False
        self.fond: Image.Image | None = None
        self.sombre = True
        self.pos = (0, 0)
        self.texte, self.etat = "", "attente"
        self.largeur = self.largeur_depart = self.largeur_cible = 0
        self.t_largeur = self.t_etat = self.t_entree = 0.0
        self.t_sortie: float | None = None
        self.fin: float | None = None
        self._cache: tuple | None = None
        self._boucle = None

    def montrer(self, texte: str, etat: str = "attente", duree: float | None = None, hwnd_cible=None) -> None:
        maintenant = time.perf_counter()
        cible = self.rendu.largeur_pour(texte)
        if not self.visible or self.t_sortie is not None:
            self._capturer(hwnd_cible)
            self.largeur = self.largeur_depart = self.largeur_cible = cible
            self.t_entree = maintenant
            self.visible = True
        else:
            self.largeur_depart, self.largeur_cible = self.largeur, cible
        self.t_largeur = self.t_etat = maintenant
        self.t_sortie = None
        self.texte, self.etat = texte, etat
        self.fin = maintenant + duree if duree else None
        if self._boucle is None:
            self._image_suivante()

    def _capturer(self, hwnd_cible) -> None:
        user32.ShowWindow(self.hwnd, SW_HIDE)
        travail = zone_travail(hwnd_cible)
        r = self.rendu
        W = r.largeur_max + 2 * r.marge
        H = r.h + 2 * r.marge
        x = (travail.left + travail.right) // 2 - W // 2
        y = travail.bottom - H - round(28 * r.s) + r.marge
        bord = round(40 * r.s)  # capture plus large pour un flou propre sur les bords
        try:
            capture = ImageGrab.grab(bbox=(x - bord, y - bord, x + W + bord, y + H + bord), all_screens=True)
            flou, self.sombre = preparer_fond(capture, r.s)
            self.fond = flou.crop((bord, bord, bord + W, bord + H))
        except OSError:
            self.fond = Image.new("RGB", (W, H), (40, 40, 44))
            self.sombre = True
        self.pos = (x, y)
        self._cache = None

    def _image_suivante(self) -> None:
        self._boucle = None
        if not self.visible:
            return
        maintenant = time.perf_counter()
        if self.fin and maintenant >= self.fin and self.t_sortie is None:
            self.t_sortie = maintenant

        avance = ease_out_cubic((maintenant - self.t_largeur) / self.DUREE_LARGEUR)
        self.largeur = round(self.largeur_depart + (self.largeur_cible - self.largeur_depart) * avance)

        entree = ease_out_cubic((maintenant - self.t_entree) / self.DUREE_ENTREE)
        opacite, decalage = entree, (1 - entree) * 12 * self.rendu.s
        if self.t_sortie is not None:
            sortie = min((maintenant - self.t_sortie) / self.DUREE_SORTIE, 1)
            opacite *= 1 - sortie
            decalage += ease_out_cubic(sortie) * 6 * self.rendu.s
            if sortie >= 1:
                user32.ShowWindow(self.hwnd, SW_HIDE)
                self.visible = False
                self.t_sortie = None
                return

        cle = (self.largeur, self.texte, self.sombre)
        if not self._cache or self._cache[0] != cle:
            self._cache = (cle, self.rendu.calque(self.fond, self.sombre, self.largeur, self.texte))
        image = self._cache[1].copy()
        ix, iy = self.rendu.zone_icone(self.largeur, image.width)
        icone = self.rendu.icone_image(self.etat, self.sombre, maintenant - self.t_etat)
        image.alpha_composite(icone, (ix, iy))

        x, y = self.pos
        afficher_layered(self.hwnd, image, x, round(y + decalage), round(255 * opacite))
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

        anime = (self.etat == "attente" or self.t_sortie is not None or avance < 1 or entree < 1
                 or maintenant - self.t_etat < 0.5)
        delai = 16 if anime else 50
        self._boucle = self.racine.after(delai, self._image_suivante)


def apercu(fond: Image.Image, texte: str, etat: str, t: float = 1.0) -> Image.Image:
    """Image fixe de la notification sur un fond donné (pour vérifier le design)."""
    r = Rendu(1.0)
    W, H = r.largeur_max + 2 * r.marge, r.h + 2 * r.marge
    flou, sombre = preparer_fond(fond.resize((W, H)), 1.0)
    largeur = r.largeur_pour(texte)
    image = r.calque(flou, sombre, largeur, texte)
    ix, iy = r.zone_icone(largeur, W)
    image.alpha_composite(r.icone_image(etat, sombre, t), (ix, iy))
    sortie = fond.resize((W, H)).convert("RGBA")
    return Image.alpha_composite(sortie, image)
