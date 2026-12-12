#python3
"""
    File: src/mediabrowser/gtk_cursor.py
    Curseur clavier d'une wx.ListBox sous GTK (Phase 9 étape 21b1) : copie
    autonome de ui/gtk_listbox.py de GroovyboxIt (Phase 8 étape 5d2), pour
    que le paquet n'importe rien de l'appli.

    Sous wxGTK (3.2), ListBox.SetSelection sélectionne la ligne sans y
    placer le curseur du GtkTreeView : les flèches repartent de l'ancienne
    ligne. gtk_tree_view_set_cursor place le curseur, sans prendre le focus
    ni émettre d'événement wx. Ailleurs que sous GTK, ou GTK introuvable :
    SetSelection seul.
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import ctypes

import wx

_gtk = None          # libgtk-3 chargée, False si indisponible


def _lib():
    global _gtk
    if _gtk is None:
        try:
            lib = ctypes.CDLL("libgtk-3.so.0")
            lib.gtk_bin_get_child.restype = ctypes.c_void_p
            lib.gtk_bin_get_child.argtypes = [ctypes.c_void_p]
            lib.gtk_widget_get_name.restype = ctypes.c_char_p
            lib.gtk_widget_get_name.argtypes = [ctypes.c_void_p]
            lib.gtk_tree_path_new_from_string.restype = ctypes.c_void_p
            lib.gtk_tree_path_new_from_string.argtypes = [ctypes.c_char_p]
            lib.gtk_tree_path_free.argtypes = [ctypes.c_void_p]
            lib.gtk_tree_view_set_cursor.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                                     ctypes.c_void_p, ctypes.c_int]
            _gtk = lib
        except (OSError, AttributeError):
            _gtk = False
    return _gtk


def _tree_view(listbox):
    lib = _lib()
    # une vraie wx.ListBox seulement : un objet factice donnerait à GTK une
    # adresse invalide (segfault)
    if not lib or "__WXGTK__" not in wx.PlatformInfo or not isinstance(listbox, wx.ListBox):
        return None
    widget = listbox.GetGtkWidget()
    if not widget:
        return None
    child = lib.gtk_bin_get_child(int(widget))
    if not child or lib.gtk_widget_get_name(child) != b"GtkTreeView":
        return None
    return child


def select_with_cursor(listbox, idx):
    """Sélectionne la ligne idx de listbox et y place le curseur clavier."""
    listbox.SetSelection(idx)
    if not isinstance(listbox, wx.ListBox) or not 0 <= idx < listbox.GetCount():
        return
    tree = _tree_view(listbox)
    if tree is None:
        return
    lib = _lib()
    path = lib.gtk_tree_path_new_from_string(str(idx).encode())
    try:
        lib.gtk_tree_view_set_cursor(tree, path, None, 0)
    finally:
        lib.gtk_tree_path_free(path)
