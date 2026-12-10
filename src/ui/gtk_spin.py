#python3
"""
    File: gtk_spin.py
    Tous les champs numériques (wx.SpinCtrl, wx.SpinCtrlDouble) dans le sens
    d'une liste : Bas augmente, Haut diminue (Bas = suivant) ; PageDown
    augmente, PageUp diminue ; Début = borne inférieure, Fin = borne
    supérieure (Phase 9 étapes 19b1 et 19e1, docs/DESIGN.md § Phase 9
    étape 19a S1 et avenant 19d1 S6).

    Sous GTK 3, les touches d'un GtkSpinButton ne dépendent pas de son
    orientation : Haut = step-up, Bas = step-down, Page_Up = page-up,
    Page_Down = page-down. Une feuille de style, installée une fois pour
    l'écran au démarrage de l'appli, les redéfinit (@binding-set +
    -gtk-key-bindings) pour tous les nœuds CSS « spinbutton » : tous les
    champs, de toutes les fenêtres et de tous les dialogues, présents et
    futurs. Ailleurs que sous GTK, ou si GTK est introuvable : sans effet.
    Date: Wed, 09/12/2026
    Author: Coolbrother
"""

import ctypes

import wx

CSS = b"""
@binding-set GbxSpinInvert {
  bind "Up"           { "change-value" (step-down) };
  bind "KP_Up"        { "change-value" (step-down) };
  bind "Down"         { "change-value" (step-up) };
  bind "KP_Down"      { "change-value" (step-up) };
  bind "Page_Up"      { "change-value" (page-down) };
  bind "KP_Page_Up"   { "change-value" (page-down) };
  bind "Page_Down"    { "change-value" (page-up) };
  bind "KP_Page_Down" { "change-value" (page-up) };
  bind "Home"         { "change-value" (start) };
  bind "KP_Home"      { "change-value" (start) };
  bind "End"          { "change-value" (end) };
  bind "KP_End"       { "change-value" (end) };
}
spinbutton { -gtk-key-bindings: GbxSpinInvert; }
"""

_PRIORITY_USER = 800        # GTK_STYLE_PROVIDER_PRIORITY_USER

_gtk = None                 # libgtk-3 chargée, False si indisponible
_provider = None            # feuille de style installée pour l'écran


def _lib():
    global _gtk
    if _gtk is None:
        try:
            lib = ctypes.CDLL("libgtk-3.so.0")
            V = ctypes.c_void_p
            lib.gtk_css_provider_new.restype = V
            lib.gtk_css_provider_load_from_data.argtypes = [V, ctypes.c_char_p,
                                                            ctypes.c_ssize_t, V]
            lib.gtk_css_provider_load_from_data.restype = ctypes.c_int
            lib.gtk_style_context_add_provider_for_screen.argtypes = [V, V, ctypes.c_uint]
            lib.gtk_style_context_remove_provider_for_screen.argtypes = [V, V]
            lib.gdk_screen_get_default.restype = V
            _gtk = lib
        except (OSError, AttributeError):
            _gtk = False
    return _gtk


def install():
    """Installe une fois la feuille de style pour l'écran (après wx.App,
    avant la première fenêtre) ; True si elle est en place."""
    global _provider
    if _provider is not None:
        return True
    if "wxGTK" not in wx.PlatformInfo:
        return False
    lib = _lib()
    if not lib:
        return False
    screen = lib.gdk_screen_get_default()
    prov = lib.gtk_css_provider_new()
    if not screen or not prov or not lib.gtk_css_provider_load_from_data(prov, CSS, -1, None):
        return False
    lib.gtk_style_context_add_provider_for_screen(screen, prov, _PRIORITY_USER)
    _provider = prov
    return True


def uninstall():
    """Retire la feuille de style (tests : sens GTK d'origine)."""
    global _provider
    if _provider is None:
        return
    lib = _lib()
    screen = lib.gdk_screen_get_default() if lib else None
    if screen:
        lib.gtk_style_context_remove_provider_for_screen(screen, _provider)
    _provider = None


def installed():
    """Vrai si la feuille de style est en place."""
    return _provider is not None
