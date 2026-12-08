#python3
"""
    File: src/menukeys/gtk_menu.py
    Paquet menukeys — accès GTK de la barre de menus, par ctypes (GroovyboxIt,
    Phase 9 étapes 1b1-2b1 ; déplacé de src/ui/ en 2b3, docs/DESIGN.md
    § Phase 9 étape 2a, avenant 2b2). AUTONOME : wx et ctypes seulement.
    - set_accel_text(item, accel) : raccourci AFFICHÉ dans l'élément de menu
      (GtkAccelLabel) et transmis à Orca (ATK), sans raccourci GTK enregistré :
      le clavier de l'appli reste seul à déclencher les commandes ;
    - add_mnemonic(menubar, letter, item) : lettre d'un menu dont le titre ne
      la contient pas (Fenêtres → Alt+W) ;
    - activate_mnemonic(menubar, letter) : ouvre le menu de la lettre comme
      Alt+lettre ; deux menus de même lettre → GTK alterne de lui-même ;
    - on_menu_alt_letter : Alt+lettre dans un menu ouvert, lettre seule en
      mode barre, Échap (retour au titre, remontée d'un sous-menu) ;
    - deselect, selected : mode barre (menu ouvert sans élément sélectionné,
      Phase 9 étape 9b1) ;
    - AltState, watch_alt : Alt seul (appuyé puis relâché sans autre touche) ;
    - bar_items(menubar), menu_items(bar_item) : éléments GTK, dans l'ordre ;
    - set_dimmed(item) : élément affiché en gris mais toujours sélectionnable
      et lu par le lecteur d'écran (GroovyboxIt, Phase 9 étape 3f3 : GTK
      saute au clavier les éléments désactivés, Orca ne les lit jamais).
    Hors de GTK, ou si GTK est introuvable : rien (fonctions sans effet).
    Date: Sat, 21/11/2026
    Author: Coolbrother
"""
import ctypes

import wx

from .keys import gtk_accel

_gtk = None          # (libgtk-3, libglib-2.0) chargées, False si indisponibles

GDK_MOD1_MASK = 1 << 3          # Alt


def _lib():
    global _gtk
    if _gtk is None:
        try:
            g = ctypes.CDLL("libgtk-3.so.0")
            gl = ctypes.CDLL("libglib-2.0.so.0")
            V = ctypes.c_void_p
            for name, res, args in (
                    ("gtk_container_get_children", V, [V]),
                    ("gtk_menu_item_get_submenu", V, [V]),
                    ("gtk_menu_item_get_label", ctypes.c_char_p, [V]),
                    ("gtk_bin_get_child", V, [V]),
                    ("gtk_widget_get_name", ctypes.c_char_p, [V]),
                    ("gtk_widget_get_toplevel", V, [V]),
                    ("gtk_accelerator_parse", None,
                     [ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint),
                      ctypes.POINTER(ctypes.c_int)]),
                    ("gtk_accel_label_set_accel", None, [V, ctypes.c_uint, ctypes.c_int]),
                    ("gtk_accel_label_get_accel", None,
                     [V, ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_int)]),
                    ("gtk_window_add_mnemonic", None, [V, ctypes.c_uint, V]),
                    ("gtk_window_mnemonic_activate", ctypes.c_int,
                     [V, ctypes.c_uint, ctypes.c_int]),
                    ("gtk_widget_get_mapped", ctypes.c_int, [V]),
                    ("gtk_widget_set_sensitive", None, [V, ctypes.c_int]),
                    ("gtk_widget_get_sensitive", ctypes.c_int, [V]),
                    ("gtk_widget_mnemonic_activate", ctypes.c_int, [V, ctypes.c_int]),
                    ("gtk_menu_shell_deactivate", None, [V]),
                    ("gtk_menu_shell_deselect", None, [V]),
                    ("gtk_menu_shell_select_first", None, [V, ctypes.c_int]),
                    ("gtk_menu_shell_select_item", None, [V, V]),
                    ("gtk_widget_get_visible", ctypes.c_int, [V]),
                    ("gtk_menu_shell_get_selected_item", V, [V])):
                fn = getattr(g, name)
                fn.restype, fn.argtypes = res, args
            gl.g_list_length.restype = ctypes.c_uint
            gl.g_list_length.argtypes = [V]
            gl.g_list_nth_data.restype = V
            gl.g_list_nth_data.argtypes = [V, ctypes.c_uint]
            gl.g_list_free.argtypes = [V]
            _gtk = (g, gl)
        except (OSError, AttributeError):
            _gtk = False
    return _gtk


def available():
    return "__WXGTK__" in wx.PlatformInfo and bool(_lib())


def _children(container):
    g, gl = _lib()
    lst = g.gtk_container_get_children(container)
    try:
        return [gl.g_list_nth_data(lst, i) for i in range(gl.g_list_length(lst))]
    finally:
        gl.g_list_free(lst)


def bar_items(menubar):
    """GtkMenuItem des menus d'une vraie wx.MenuBar, dans l'ordre ; [] sinon."""
    if not available() or not isinstance(menubar, wx.MenuBar):
        return []
    widget = menubar.GetGtkWidget()
    return _children(int(widget)) if widget else []


def menu_items(bar_item):
    """GtkMenuItem (séparateurs compris) du menu d'un élément de barre."""
    g, _gl = _lib()
    sub = g.gtk_menu_item_get_submenu(bar_item)
    return _children(sub) if sub else []


def label(item):
    """Libellé GTK d'un élément, sans le soulignement de la lettre."""
    g, _gl = _lib()
    text = g.gtk_menu_item_get_label(item)
    return (text or b"").decode("utf-8").replace("_", "")


def set_accel_text(item, accel):
    """Affiche accel dans l'élément GTK item, sans l'enregistrer ; False si
    GTK ne le comprend pas."""
    g, _gl = _lib()
    child = g.gtk_bin_get_child(item)
    if not child or g.gtk_widget_get_name(child) != b"GtkAccelLabel":
        return False
    key, mods = ctypes.c_uint(), ctypes.c_int()
    g.gtk_accelerator_parse(gtk_accel(accel).encode(), ctypes.byref(key), ctypes.byref(mods))
    if not key.value:
        return False
    g.gtk_accel_label_set_accel(child, key.value, mods.value)
    return True


def set_dimmed(item, dimmed=True):
    """Élément GTK item en gris (son libellé rendu insensible : la couleur
    vient du thème), l'élément lui-même restant sensible — donc
    sélectionnable au clavier et lu par le lecteur d'écran."""
    g, _gl = _lib()
    child = g.gtk_bin_get_child(item)
    if not child:
        return False
    g.gtk_widget_set_sensitive(child, 0 if dimmed else 1)
    return True


def is_dimmed(item):
    """(libellé gris, élément sensible) : pour les tests."""
    g, _gl = _lib()
    child = g.gtk_bin_get_child(item)
    return (bool(child) and not g.gtk_widget_get_sensitive(child),
            bool(g.gtk_widget_get_sensitive(item)))


def accel_text(item):
    """(touche, modificateurs) affichés par l'élément : pour les tests."""
    g, _gl = _lib()
    child = g.gtk_bin_get_child(item)
    if not child or g.gtk_widget_get_name(child) != b"GtkAccelLabel":
        return 0, 0
    key, mods = ctypes.c_uint(), ctypes.c_int()
    g.gtk_accel_label_get_accel(child, ctypes.byref(key), ctypes.byref(mods))
    return key.value, mods.value


def _toplevel(menubar):
    g, _gl = _lib()
    return g.gtk_widget_get_toplevel(int(menubar.GetGtkWidget()))


def add_mnemonic(menubar, letter, item):
    """Alt+letter ouvre aussi le menu item (lettre absente de son titre)."""
    if not available():
        return
    g, _gl = _lib()
    g.gtk_window_add_mnemonic(_toplevel(menubar), ord(letter.lower()), item)


def activate_mnemonic(menubar, letter):
    """Ouvre le menu de Alt+letter (alternance de GTK si la lettre est
    partagée) ; True si un menu l'a prise."""
    if not available() or not isinstance(menubar, wx.MenuBar):
        return False
    g, _gl = _lib()
    return bool(g.gtk_window_mnemonic_activate(_toplevel(menubar),
                                               ord(letter.lower()), GDK_MOD1_MASK))


def open_item(menubar, index):
    """Ouvre le menu n° index de la barre, comme sa lettre, premier élément
    sélectionné."""
    items = bar_items(menubar)
    if not 0 <= index < len(items):
        return False
    g, _gl = _lib()
    return bool(g.gtk_widget_mnemonic_activate(items[index], 0))


def deselect(menubar, index):
    """Mode barre (Phase 9 étape 9b1) : le menu n° index, ouvert, sans élément
    sélectionné ; le titre reste sélectionné dans la barre et le menu garde
    le clavier (Gauche / Droite, Bas, Haut, Entrée : GTK)."""
    items = bar_items(menubar)
    if not 0 <= index < len(items):
        return False
    g, _gl = _lib()
    sub = g.gtk_menu_item_get_submenu(items[index])
    if not sub or not g.gtk_widget_get_mapped(sub):
        return False
    g.gtk_menu_shell_deselect(sub)
    return True


def selected(menubar, index):
    """Libellé de l'élément sélectionné dans le menu n° index, ou None (mode
    barre, menu fermé)."""
    items = bar_items(menubar)
    if not 0 <= index < len(items):
        return None
    g, _gl = _lib()
    sub = g.gtk_menu_item_get_submenu(items[index])
    item = g.gtk_menu_shell_get_selected_item(sub) if sub else None
    return label(item) if item else None


# Rappel GTK « key-press-event » : gboolean (*)(GtkWidget*, GdkEventKey*, gpointer)
_KEY_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
GDK_SHIFT_MASK, GDK_CONTROL_MASK = 1 << 0, 1 << 2


class _GdkEventKey(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("window", ctypes.c_void_p),
                ("send_event", ctypes.c_int8), ("time", ctypes.c_uint32),
                ("state", ctypes.c_uint), ("keyval", ctypes.c_uint)]


GDK_KEY_ESCAPE = 0xff1b
GTK_MENU_DIR_PARENT = 0


def _letter(keyval):
    """Lettre d'un keyval GDK (Latin-1 : le keyval est le code du caractère),
    ou None."""
    if 0x41 <= keyval <= 0xff and chr(keyval).isalpha():
        return chr(keyval)
    return None


GDK_KEY_LEFT, GDK_KEY_RIGHT, GDK_KEY_KP_LEFT, GDK_KEY_KP_RIGHT = 0xff51, 0xff53, 0xff96, 0xff98
GDK_KEY_UP, GDK_KEY_DOWN, GDK_KEY_KP_UP, GDK_KEY_KP_DOWN = 0xff52, 0xff54, 0xff97, 0xff99
GDK_KEY_RETURN, GDK_KEY_KP_ENTER, GDK_KEY_F10 = 0xff0d, 0xff8d, 0xffc7


def is_modifier_key(keyval):
    """Shift, Ctrl, Verr. Maj, Meta, Alt, Super, Hyper, AltGr, Verr. Num :
    jamais de bip en mode barre."""
    return 0xffe1 <= keyval <= 0xffee or 0xfe01 <= keyval <= 0xfe0f or keyval == 0xff7f


def _select_last(menu):
    """Sélectionne le dernier élément sélectionnable du menu (Haut en mode
    barre ; « move-selected » sans élément sélectionné plantait GTK, essai
    de 9b1)."""
    g, _gl = _lib()
    for item in reversed(_children(menu)):
        if g.gtk_widget_get_visible(item) and g.gtk_widget_get_sensitive(item) \
                and g.gtk_widget_get_name(item) != b"GtkSeparatorMenuItem":
            g.gtk_menu_shell_select_item(menu, item)
            return True
    return False


def on_menu_alt_letter(parent_item, handler, keep, escape_to_parent=False,
                       bar=None, top_menu=None):
    """Dans le menu ouvert de parent_item, Alt+lettre appelle handler(lettre) ;
    s'il rend True, la touche est prise (sinon GTK la traite). Le rappel est
    gardé sur keep (la fenêtre), sinon Python le libérerait.

    Menu de la barre, `bar` donné (l'objet MenuKeys : bar_letter, bar_move,
    close ; Phase 9 étape 9b1, docs/DESIGN.md § 9a) :
    - en mode barre (aucun élément sélectionné), TOUTES les touches sont
      prises ici : GTK passe les touches d'un menu sans élément sélectionné
      à la barre, dont wx fait un EVT_CHAR_HOOK de la fenêtre (essai de 9b1
      dans l'appli : les flèches jouaient les pads, Échap allait à la
      fenêtre). Lettre seule → bar.bar_letter ; Gauche / Droite →
      bar.bar_move(-1 / +1) ; Bas, Entrée → premier élément ; Haut → dernier ;
      Échap, F10 → bar.close() ; toute autre touche (lettre sans menu,
      chiffre, Tab, Ctrl+…) → bar.bell(), sauf les modificateurs seuls ;
    - un élément sélectionné : Échap revient au mode barre (W3).
    Mode barre = menu ouvert sur son titre au CLAVIER (bar.bar_item, Phase 9
    étape 12h2) : un élément sélectionné par le pointeur de la souris (GTK
    sélectionne l'élément sous le pointeur quand le menu s'ouvre dessous)
    n'en fait pas sortir ; seuls Bas, Haut et Entrée y entrent.
    Sous-menu (escape_to_parent) : Échap remonte au menu du dessus, comme
    Gauche, si l'on y est entré ; sinon (sous-menu ouvert par GTK seul)
    retour au mode barre dans top_menu, le menu de la barre du dessus."""
    if not available():
        return
    g, _gl = _lib()
    sub = g.gtk_menu_item_get_submenu(parent_item)
    if not sub:
        return

    def _alt_letter(ev):
        if not ev.state & GDK_MOD1_MASK or ev.state & (GDK_CONTROL_MASK | GDK_SHIFT_MASK):
            return None
        if not 0x61 <= ev.keyval <= 0x7a and not 0x41 <= ev.keyval <= 0x5a:
            return None
        return chr(ev.keyval)

    def _bar_mode_key(ev, mods):
        """Touche en mode barre ; toujours prise (1)."""
        kv = ev.keyval
        if is_modifier_key(kv):
            return 1
        alt_letter = _alt_letter(ev)
        if alt_letter:
            if not handler(alt_letter):
                bar.bell()
            return 1
        if ev.state & (GDK_MOD1_MASK | GDK_CONTROL_MASK):
            bar.bell()
            return 1
        if kv in (GDK_KEY_ESCAPE, GDK_KEY_F10) and not mods:
            bar.close()
        elif kv in (GDK_KEY_DOWN, GDK_KEY_KP_DOWN, GDK_KEY_RETURN, GDK_KEY_KP_ENTER):
            bar.bar_item = None                      # entré au clavier
            g.gtk_menu_shell_select_first(sub, 1)
        elif kv in (GDK_KEY_UP, GDK_KEY_KP_UP):
            bar.bar_item = None
            _select_last(sub)
        elif kv in (GDK_KEY_LEFT, GDK_KEY_KP_LEFT, GDK_KEY_RIGHT, GDK_KEY_KP_RIGHT):
            bar.bar_move(-1 if kv in (GDK_KEY_LEFT, GDK_KEY_KP_LEFT) else 1)
        else:
            letter = _letter(kv)
            if letter:
                bar.bar_letter(letter)
            else:
                bar.bell()
        return 1

    def _cb(_widget, event, _data):
        try:
            ev = ctypes.cast(event, ctypes.POINTER(_GdkEventKey)).contents
            mods = ev.state & (GDK_MOD1_MASK | GDK_CONTROL_MASK | GDK_SHIFT_MASK)
            mapped = g.gtk_widget_get_mapped(sub)
            entered = mapped and bool(g.gtk_menu_shell_get_selected_item(sub))
            if bar is not None and mapped and (
                    not entered or getattr(bar, "bar_item", None) == parent_item):
                return _bar_mode_key(ev, mods)       # (un élément sous le pointeur : 12h2)
            if ev.keyval == GDK_KEY_ESCAPE and not mods and mapped:
                if escape_to_parent:
                    # Entré dans le sous-menu : remonter. Pas entré : GTK l'a
                    # ouvert de lui-même (élément Audio, Réglages sélectionné)
                    # et lui envoie les touches ; remonter le rouvrait aussitôt
                    # (essais de 1b1) → retour au titre par le menu du dessus
                    if entered:
                        _gobject().g_signal_emit_by_name(sub, b"move-current",
                                                         GTK_MENU_DIR_PARENT)
                        return 1
                    if top_menu:
                        g.gtk_menu_shell_deselect(top_menu)
                        return 1
                    return 0
                if entered:                         # retour au titre (W3)
                    g.gtk_menu_shell_deselect(sub)
                    if bar is not None:
                        bar.bar_item = parent_item   # de nouveau en mode barre (12h2)
                    return 1
                return 0
            letter = _alt_letter(ev)
            return 1 if letter and handler(letter) else 0
        except Exception:               # jamais d'exception à travers GTK
            return 0

    cb = _KEY_CB(_cb)
    if not hasattr(keep, "_gtk_menu_callbacks"):
        keep._gtk_menu_callbacks = []
    keep._gtk_menu_callbacks.append(cb)
    _gobject().g_signal_connect_data(sub, b"key-press-event", cb, None, None, 0)


# ----------------------------------------------------------------------
# Alt seul (Phase 9 étape 2b1, docs/DESIGN.md § Phase 9 étape 2a)
# ----------------------------------------------------------------------

ALT_KEYS = (0xffe9, 0xffea)     # Alt_L, Alt_R ; AltGr (ISO_Level3_Shift, 0xfe03) exclu (A2)
GDK_KEY_PRESS, GDK_KEY_RELEASE, GDK_FOCUS_CHANGE = 8, 9, 12


class AltState:
    """Alt « armé » : appuyé seul, sans autre touche depuis (A1, à la manière
    de Firefox). Partagé par une fenêtre et ses menus."""

    def __init__(self):
        self.armed = False

    def feed(self, etype, keyval=0, state=0):
        """Un événement GDK ; True au relâchement d'un Alt armé (Alt seul)."""
        if etype == GDK_KEY_PRESS:
            # toute autre touche désarme (Alt+X, Alt+F4…) ; Ctrl+Alt, Shift+Alt
            # ne s'arment pas
            self.armed = keyval in ALT_KEYS and not state & (GDK_CONTROL_MASK | GDK_SHIFT_MASK)
            return False
        if etype == GDK_KEY_RELEASE and keyval in ALT_KEYS:
            fired, self.armed = self.armed, False
            return fired
        if etype == GDK_FOCUS_CHANGE:
            # Alt+Tab : la fenêtre perd le focus, Tab ne lui arrive pas ; au
            # retour, le relâchement d'Alt ne doit rien ouvrir (A4)
            self.armed = False
        return False


class _GdkEventAny(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int)]


def watch_alt(widget, alt_state, on_alone, keep):
    """Suit Alt sur widget (fenêtre de premier niveau ou menu) par le signal
    GTK « event », émis AVANT « key-press-event » : la fenêtre (wx) ou le
    rappel des lettres de menu peuvent prendre une touche, le suivi la voit
    quand même. Ne prend jamais la touche. on_alone() au relâchement d'un Alt
    seul."""
    if not available() or not widget:
        return

    def _cb(_widget, event, _data):
        try:
            etype = ctypes.cast(event, ctypes.POINTER(_GdkEventAny)).contents.type
            if etype in (GDK_KEY_PRESS, GDK_KEY_RELEASE):
                ev = ctypes.cast(event, ctypes.POINTER(_GdkEventKey)).contents
                if alt_state.feed(etype, ev.keyval, ev.state):
                    on_alone()
            elif etype == GDK_FOCUS_CHANGE:
                alt_state.feed(etype)
        except Exception:               # jamais d'exception à travers GTK
            pass
        return 0

    cb = _KEY_CB(_cb)
    if not hasattr(keep, "_gtk_menu_callbacks"):
        keep._gtk_menu_callbacks = []
    keep._gtk_menu_callbacks.append(cb)
    _gobject().g_signal_connect_data(widget, b"event", cb, None, None, 0)


def ignore_pointer(widget, blocked, keep):
    """Entrées et mouvements du pointeur sur widget (la barre, un menu)
    ignorés tant que blocked() est vrai (Phase 9 étape 12h2) : GTK suit le
    pointeur dès que la barre est active — un pointeur immobile au-dessus
    d'un menu rouvrait ce menu et y sélectionnait un élément, en plein mode
    barre au clavier. Un rappel de signal passe avant le gestionnaire de
    classe de GtkMenuShell ; 1 arrête l'événement."""
    if not available() or not widget:
        return

    def _cb(_widget, _event, _data):
        try:
            return 1 if blocked() else 0
        except Exception:               # jamais d'exception à travers GTK
            return 0
    cb = _KEY_CB(_cb)
    if not hasattr(keep, "_gtk_menu_callbacks"):
        keep._gtk_menu_callbacks = []
    keep._gtk_menu_callbacks.append(cb)
    for signal in (b"enter-notify-event", b"motion-notify-event"):
        _gobject().g_signal_connect_data(widget, signal, cb, None, None, 0)


_VOID_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)
_gobj_void = None


def on_deactivate(widget, callback, keep):
    """callback() quand la barre (GtkMenuShell) widget se referme vraiment :
    signal « deactivate », émis à la fin de sa prise du clavier (Échap, élément
    choisi, clic ailleurs) ; jamais entre deux menus, quand l'un se ferme et
    que le suivant n'est pas encore ouvert (Phase 9 étape 17)."""
    global _gobj_void
    if not available() or not widget:
        return

    def _cb(_widget, _data):
        try:
            callback()
        except Exception:               # jamais d'exception à travers GTK
            pass
    cb = _VOID_CB(_cb)
    if not hasattr(keep, "_gtk_menu_callbacks"):
        keep._gtk_menu_callbacks = []
    keep._gtk_menu_callbacks.append(cb)
    if _gobj_void is None:              # autre instance : autres argtypes
        lib = ctypes.CDLL("libgobject-2.0.so.0")
        lib.g_signal_connect_data.restype = ctypes.c_ulong
        lib.g_signal_connect_data.argtypes = [ctypes.c_void_p, ctypes.c_char_p, _VOID_CB,
                                              ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
        _gobj_void = lib
    _gobj_void.g_signal_connect_data(widget, b"deactivate", cb, None, None, 0)


def menubar_widget(menubar):
    """GtkMenuBar d'une vraie wx.MenuBar, ou None."""
    if not available() or not isinstance(menubar, wx.MenuBar):
        return None
    widget = menubar.GetGtkWidget()
    return int(widget) if widget else None


def toplevel(menubar):
    """GtkWindow de la fenêtre qui porte la barre, ou None."""
    if not available() or not isinstance(menubar, wx.MenuBar):
        return None
    return _toplevel(menubar)


def submenu(item):
    """GtkMenu d'un élément de barre ou de menu, ou None."""
    if not available():
        return None
    g, _gl = _lib()
    return g.gtk_menu_item_get_submenu(item)


_gobj = None


def _gobject():
    global _gobj
    if _gobj is None:
        lib = ctypes.CDLL("libgobject-2.0.so.0")
        lib.g_signal_connect_data.restype = ctypes.c_ulong
        lib.g_signal_connect_data.argtypes = [ctypes.c_void_p, ctypes.c_char_p, _KEY_CB,
                                              ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
        lib.g_signal_emit_by_name.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        _gobj = lib
    return _gobj


def open_menus(menubar):
    """Indices des menus ouverts : pour les tests."""
    g, _gl = _lib()
    return [i for i, it in enumerate(bar_items(menubar))
            if g.gtk_widget_get_mapped(g.gtk_menu_item_get_submenu(it))]


def close(menubar):
    """Referme la barre (tests)."""
    if available() and isinstance(menubar, wx.MenuBar):
        g, _gl = _lib()
        g.gtk_menu_shell_deactivate(int(menubar.GetGtkWidget()))
