#python3
"""
    File: src/ui/gtk_alert.py
    Rôle ATK « alerte » d'un dialogue de message (Phase 9 étape 27c2,
    demande de l'utilisateur : Orca ne lisait que le titre « Quitter » du
    dialogue « Le projet a été modifié » ; docs/DESIGN.md § Avenant 27c2).

    Sous wxGTK (3.2), un wx.Dialog se présente à ATK comme une simple
    fenêtre (rôle « frame », mesuré sous Xvfb en 27c2) : Orca n'en lit que
    le titre, pas le message. Les messages natifs de GTK (GtkMessageDialog)
    ont le rôle « alert » : Orca lit le titre puis tout le texte du
    dialogue avant le bouton qui a le focus. as_alert() donne ce rôle au
    dialogue (atk_object_set_role sur l'objet accessible de sa fenêtre
    GTK) ; il tient quand le dialogue est affiché. Ailleurs que sous GTK,
    ou GTK / ATK introuvables : rien (renvoie False).

    Essai de 27c2 : avec le seul rôle, Orca dit « Alerte, Quitter, Oui »
    sans lire le texte. as_alert(dialog, message) met donc aussi le message
    à la suite du titre dans le nom accessible (« Quitter : Le projet a été
    modifié. Enregistrer avant de quitter ? ») — ce qu'Orca lit comme titre ;
    le titre visible ne change pas.
    Date: Mon, 21/12/2026
    Author: Coolbrother
"""
import ctypes

import wx

_libs = None         # (libgtk-3, libatk-1.0) chargées, False si indisponibles


def _lib():
    global _libs
    if _libs is None:
        try:
            gtk = ctypes.CDLL("libgtk-3.so.0")
            atk = ctypes.CDLL("libatk-1.0.so.0")
            gtk.gtk_widget_get_toplevel.restype = ctypes.c_void_p
            gtk.gtk_widget_get_toplevel.argtypes = [ctypes.c_void_p]
            gtk.gtk_widget_get_accessible.restype = ctypes.c_void_p
            gtk.gtk_widget_get_accessible.argtypes = [ctypes.c_void_p]
            atk.atk_role_for_name.restype = ctypes.c_int
            atk.atk_role_for_name.argtypes = [ctypes.c_char_p]
            atk.atk_object_set_role.restype = None
            atk.atk_object_set_role.argtypes = [ctypes.c_void_p, ctypes.c_int]
            atk.atk_object_get_role.restype = ctypes.c_int
            atk.atk_object_get_role.argtypes = [ctypes.c_void_p]
            atk.atk_role_get_name.restype = ctypes.c_char_p
            atk.atk_role_get_name.argtypes = [ctypes.c_int]
            atk.atk_object_set_name.restype = None
            atk.atk_object_set_name.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
            atk.atk_object_get_name.restype = ctypes.c_char_p
            atk.atk_object_get_name.argtypes = [ctypes.c_void_p]
            _libs = (gtk, atk)
        except (OSError, AttributeError):
            _libs = False
    return _libs


def _accessible(dialog):
    """Objet ATK de la fenêtre GTK d'un vrai wx.Dialog, ou None."""
    libs = _lib()
    # Un vrai wx.Dialog seulement : une adresse factice ferait planter GTK
    if not libs or "__WXGTK__" not in wx.PlatformInfo or not isinstance(dialog, wx.Dialog):
        return None
    widget = dialog.GetGtkWidget()
    if not widget:
        return None
    gtk, _atk = libs
    top = gtk.gtk_widget_get_toplevel(int(widget))
    return gtk.gtk_widget_get_accessible(top) if top else None


def role(dialog):
    """Nom du rôle ATK du dialogue (« alert », « frame »…), ou None."""
    acc = _accessible(dialog)
    if not acc:
        return None
    return _lib()[1].atk_role_get_name(_lib()[1].atk_object_get_role(acc)).decode()


def name(dialog):
    """Nom accessible du dialogue (ce qu'Orca lit comme titre), ou None."""
    acc = _accessible(dialog)
    if not acc:
        return None
    raw = _lib()[1].atk_object_get_name(acc)
    return raw.decode() if raw is not None else None


def spoken(title, message):
    """« Titre : message » sur une ligne (retours à la ligne en espaces)."""
    text = " ".join(message.split())
    return f"{title} : {text}" if title else text


def as_alert(dialog, message=None):
    """Rôle ATK « alert » et, si message, nom accessible « titre : message »
    (Orca lit le message avec le titre). True si posé."""
    acc = _accessible(dialog)
    if not acc:
        return False
    atk = _lib()[1]
    atk.atk_object_set_role(acc, atk.atk_role_for_name(b"alert"))
    if message:
        atk.atk_object_set_name(acc, spoken(dialog.GetTitle(), message).encode())
    return True
