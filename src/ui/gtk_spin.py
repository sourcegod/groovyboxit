#python3
"""
    File: gtk_spin.py
    Sens inversé des flèches d'un wx.SpinCtrl : Bas augmente, Haut diminue,
    comme une liste (Bas = suivant) ; PageDown augmente, PageUp diminue ;
    Début = borne inférieure, Fin = borne supérieure (Phase 9 étape 19b1,
    docs/DESIGN.md § Phase 9 étape 19a, S1 ; Début / Fin et les Page
    demandés à l'essai).

    Sous GTK 3, les touches d'un GtkSpinButton ne dépendent pas de son
    orientation : Haut = step-up, Bas = step-down, Page_Up = page-up,
    Page_Down = page-down. Une feuille de style, installée une fois pour
    l'écran, les redéfinit (@binding-set + -gtk-key-bindings) pour les
    widgets nommés INVERTED_NAME ; invert_spin nomme le widget.
    Ailleurs que sous GTK, ou si GTK est introuvable : sans effet.
    Date: Wed, 09/12/2026
    Author: Coolbrother
"""

import ctypes

import wx

INVERTED_NAME = b"gbx-spin-inverted"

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
#gbx-spin-inverted { -gtk-key-bindings: GbxSpinInvert; }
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
            lib.gdk_screen_get_default.restype = V
            lib.gtk_widget_set_name.argtypes = [V, ctypes.c_char_p]
            lib.gtk_widget_get_name.restype = ctypes.c_char_p
            lib.gtk_widget_get_name.argtypes = [V]
            _gtk = lib
        except (OSError, AttributeError):
            _gtk = False
    return _gtk


def _install(lib):
    """Installe une fois la feuille de style pour l'écran ; False si impossible."""
    global _provider
    if _provider is None:
        screen = lib.gdk_screen_get_default()
        prov = lib.gtk_css_provider_new()
        if not screen or not prov or not lib.gtk_css_provider_load_from_data(prov, CSS, -1, None):
            return False
        lib.gtk_style_context_add_provider_for_screen(screen, prov, _PRIORITY_USER)
        _provider = prov
    return True


def _widget(ctrl):
    try:
        return int(ctrl.GetGtkWidget()) or None
    except (AttributeError, NotImplementedError, TypeError):
        return None


def invert_spin(ctrl):
    """Bas augmente, Haut diminue (PageDown / PageUp de même) ; True si fait."""
    if "wxGTK" not in wx.PlatformInfo:
        return False
    lib = _lib()
    widget = _widget(ctrl)
    if not lib or widget is None or not _install(lib):
        return False
    lib.gtk_widget_set_name(ctypes.c_void_p(widget), INVERTED_NAME)
    return True


def is_inverted(ctrl):
    """Vrai si le widget GTK du champ porte le nom des champs inversés."""
    lib = _lib()
    widget = _widget(ctrl)
    if not lib or widget is None:
        return False
    return lib.gtk_widget_get_name(ctypes.c_void_p(widget)) == INVERTED_NAME
