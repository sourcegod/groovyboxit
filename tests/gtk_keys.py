#python3
"""
    File: tests/gtk_keys.py
    Touches GDK envoyées à un widget GTK (menu, fenêtre) comme par le vrai
    clavier : keyval, modificateurs, CODE MATÉRIEL et clavier du siège.
    Sans le code matériel et le clavier, GTK ignore ses raccourcis de menu
    (flèches, Entrée) : les touches ne font rien (Phase 9 étape 9c1, essais
    du mode barre de menukeys). Partagé par test_menukeys.py et
    test_menu_bar.py.
    Date: Mon, 30/11/2026
    Author: Coolbrother
"""
import ctypes

from menukeys import gtk_menu

V = ctypes.c_void_p


class _FullKey(ctypes.Structure):
    """GdkEventKey jusqu'au code matériel et au groupe."""
    _fields_ = [("type", ctypes.c_int), ("window", V),
                ("send_event", ctypes.c_int8), ("time", ctypes.c_uint32),
                ("state", ctypes.c_uint), ("keyval", ctypes.c_uint),
                ("length", ctypes.c_int), ("string", ctypes.c_char_p),
                ("hardware_keycode", ctypes.c_uint16), ("group", ctypes.c_uint8)]


class _KeymapKey(ctypes.Structure):
    _fields_ = [("keycode", ctypes.c_uint), ("group", ctypes.c_int), ("level", ctypes.c_int)]


_libs = None


def _load():
    global _libs
    if _libs is None:
        g, _gl = gtk_menu._lib()
        g.gtk_widget_get_window.restype = V
        g.gtk_widget_get_window.argtypes = [V]
        g.gtk_widget_event.restype = ctypes.c_int
        g.gtk_widget_event.argtypes = [V, V]
        gdk = ctypes.CDLL("libgdk-3.so.0")
        gdk.gdk_event_new.restype = V
        gdk.gdk_event_new.argtypes = [ctypes.c_int]
        gdk.gdk_event_free.argtypes = [V]
        gdk.gdk_event_set_device.argtypes = [V, V]
        gdk.gdk_keymap_get_default.restype = V
        gdk.gdk_keymap_get_entries_for_keyval.argtypes = [
            V, ctypes.c_uint, ctypes.POINTER(ctypes.POINTER(_KeymapKey)),
            ctypes.POINTER(ctypes.c_int)]
        gdk.gdk_display_get_default.restype = V
        gdk.gdk_display_get_default_seat.restype = V
        gdk.gdk_display_get_default_seat.argtypes = [V]
        gdk.gdk_seat_get_keyboard.restype = V
        gdk.gdk_seat_get_keyboard.argtypes = [V]
        gobj = ctypes.CDLL("libgobject-2.0.so.0")
        gobj.g_object_ref.restype = V
        gobj.g_object_ref.argtypes = [V]
        _libs = (g, gdk, gobj)
    return _libs


def send_real_key(widget, etype, keyval, state=0):
    """Appui (GDK_KEY_PRESS) ou relâchement envoyé au widget GTK ; rend ce
    qu'ont répondu ses rappels (1 : touche prise)."""
    g, gdk, gobj = _load()
    event = gdk.gdk_event_new(etype)
    ev = ctypes.cast(event, ctypes.POINTER(_FullKey)).contents
    ev.keyval, ev.state = keyval, state
    entries, n = ctypes.POINTER(_KeymapKey)(), ctypes.c_int()
    gdk.gdk_keymap_get_entries_for_keyval(gdk.gdk_keymap_get_default(), keyval,
                                          ctypes.byref(entries), ctypes.byref(n))
    if n.value:
        ev.hardware_keycode = entries[0].keycode
    ev.window = gobj.g_object_ref(g.gtk_widget_get_window(widget))
    seat = gdk.gdk_display_get_default_seat(gdk.gdk_display_get_default())
    gdk.gdk_event_set_device(event, gdk.gdk_seat_get_keyboard(seat))
    try:
        return g.gtk_widget_event(widget, event)
    finally:
        gdk.gdk_event_free(event)                     # rend aussi la fenêtre


_VOID_CB = ctypes.CFUNCTYPE(None, V, V)
_gobj_unmap = None


class call_between_menus:
    """Appelle fn() quand l'un des menus GTK widgets se ferme (signal
    « unmap », après le gestionnaire de classe : le menu n'est déjà plus
    affiché et le suivant pas encore) — l'instant, entre deux menus, où une
    entrée du pointeur sur la barre appelait pointer_blocked (Phase 9 étape
    17c1, docs/DESIGN.md § 17a ; le pointeur de l'écran virtuel, dans un
    coin, n'en produit pas). Gestionnaire de contexte : rappels retirés à
    la sortie."""

    def __init__(self, widgets, fn):
        self.widgets, self.fn, self.ids, self.calls = list(widgets), fn, [], 0

    def __enter__(self):
        global _gobj_unmap
        if _gobj_unmap is None:
            lib = ctypes.CDLL("libgobject-2.0.so.0")
            lib.g_signal_connect_data.restype = ctypes.c_ulong
            lib.g_signal_connect_data.argtypes = [V, ctypes.c_char_p, _VOID_CB, V, V,
                                                  ctypes.c_int]
            lib.g_signal_handler_disconnect.argtypes = [V, ctypes.c_ulong]
            _gobj_unmap = lib

        def _cb(_widget, _data):
            self.calls += 1
            self.fn()
        self.cb = _VOID_CB(_cb)
        self.ids = [(w, _gobj_unmap.g_signal_connect_data(w, b"unmap", self.cb, None, None, 0))
                    for w in self.widgets]
        return self

    def __exit__(self, *exc):
        for w, i in self.ids:
            _gobj_unmap.g_signal_handler_disconnect(w, i)
        self.ids = []
        return False
