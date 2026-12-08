#python3
"""
    File: tests/test_menukeys.py
    Paquet autonome menukeys (Phase 9 étape 2c1, docs/DESIGN.md § Phase 9
    étape 2a, avenant 2b2) :
    - autonomie (aucun import de l'appli) ; title_letter ; keys ;
    - AltState : Alt seul, autre touche, AltGr, Ctrl+Alt, relâchement sans
      appui, perte du focus (Alt+Tab), Alt droit, répétition ;
    - MenuKeys sans GTK : lettres (titres, letters, taken), handle_key,
      Alt seul selon la fenêtre (active, inactive, détruite) ;
    - fenêtre de démonstration affichée (gui, sous Xvfb) : raccourcis
      affichés mais non déclenchés par GTK, Alt seul ouvre et referme,
      Alt+F4, AltGr, Alt+Tab, fenêtre inactive : rien ; Alt+lettre et
      alternance menu ouvert, Alt+W, lettre prise, F10, Échap de sous-menu,
      clavier et menus de la démonstration.
    Les touches ne passent jamais par le vrai clavier : envoyées aux
    fenêtres et menus GTK par gtk_widget_event.
    Date: Sun, 22/11/2026
    Author: Coolbrother
"""
import ast
import ctypes
import os
import time

import pytest
import wx

import menukeys
from gtk_keys import call_between_menus, send_real_key
from menukeys import gtk_menu, keys
from menukeys.gtk_menu import (AltState, GDK_FOCUS_CHANGE, GDK_KEY_PRESS,
                               GDK_KEY_RELEASE, GDK_MOD1_MASK, GDK_CONTROL_MASK,
                               GDK_SHIFT_MASK)

# Vrais menus GTK : à part au niveau Avancé, seuls et en série (Phase 9 étape 6g4)
pytestmark = pytest.mark.gtk_menus

PKG = os.path.join(os.path.dirname(__file__), "..", "src", "menukeys")
ALT_L, ALT_R, ALTGR, F4, ESC = 0xffe9, 0xffea, 0xfe03, 0xffc1, 0xff1b


# ----------------------------------------------------------------------
# Autonomie, lettres des titres, raccourcis écrits
# ----------------------------------------------------------------------

def test_package_imports_nothing_from_the_app():
    allowed = {"wx", "ctypes"}
    for name in sorted(os.listdir(PKG)):
        if not name.endswith(".py"):
            continue
        tree = ast.parse(open(os.path.join(PKG, name), encoding="utf-8").read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root in allowed | {"menukeys"}, (name, alias.name)
            elif isinstance(node, ast.ImportFrom):
                assert node.level > 0 or node.module.split(".")[0] in allowed | {"menukeys"}, \
                    (name, node.module)


def test_package_exports():
    for name in ("enable", "MenuKeys", "key_event", "accel_of", "gtk_accel", "title_letter"):
        assert hasattr(menukeys, name), name


@pytest.mark.parametrize("label, letter", [
    ("&Fichier", "F"), ("Pis&te", "T"), ("Optio&ns", "N"), ("Fenêtres", None),
    ("R&&D", None), ("R&&&D", "D"), ("Fin&", None), ("&aide", "A"), ("", None),
])
def test_title_letter(label, letter):
    assert menukeys.title_letter(label) == letter


@pytest.mark.parametrize("accel", ["Ctrl+S", "Ctrl+Shift+S", "Alt+F4", "F10", "G", "Alt+4"])
def test_keys_round_trip(accel):
    assert keys.accel_of(keys.key_event(accel)) == accel


def test_keys_gtk_syntax():
    assert keys.gtk_accel("Ctrl+Shift+S") == "<Control><Shift>s"
    assert keys.gtk_accel("PageDown") == "Page_Down"
    assert keys.gtk_accel("Espace") == "space"
    assert gtk_menu.gtk_accel is keys.gtk_accel                 # même fonction


# --- Touches nommées (GroovyboxIt, Phase 9 étapes 3b1 et 3b3) ------------

@pytest.mark.parametrize("accel, code, uni, gtk", [
    ("Haut", wx.WXK_UP, 0, "Up"), ("Ctrl+Bas", wx.WXK_DOWN, 0, "<Control>Down"),
    ("Alt+Gauche", wx.WXK_LEFT, 0, "<Alt>Left"), ("Droite", wx.WXK_RIGHT, 0, "Right"),
    ("Suppr", wx.WXK_DELETE, 127, "Delete"), ("Shift+Suppr", wx.WXK_DELETE, 127, "<Shift>Delete"),
    ("Début", wx.WXK_HOME, 0, "Home"), ("Alt+Fin", wx.WXK_END, 0, "<Alt>End"),
    ("Ctrl+Retour arrière", wx.WXK_BACK, 8, "<Control>BackSpace"),
    ("Num 0", wx.WXK_NUMPAD0, 0, "KP_0"), ("Ctrl+Num 8", wx.WXK_NUMPAD8, 0, "<Control>KP_8"),
    ("(", ord("("), ord("("), "parenleft"), (")", ord(")"), ord(")"), "parenright"),
])
def test_named_keys(accel, code, uni, gtk):
    evt = keys.key_event(accel)
    assert (evt.GetKeyCode(), evt.GetUnicodeKey()) == (code, uni)
    assert keys.gtk_accel(accel) == gtk
    if accel not in ("(", ")"):                    # accel_of : lettres, chiffres, nommées
        assert keys.accel_of(evt) == accel


@pytest.mark.parametrize("accel, mods, key", [
    ("Ctrl++", ["Ctrl"], "+"), ("+", [], "+"), ("Ctrl+Shift++", ["Ctrl", "Shift"], "+"),
    ("Ctrl+-", ["Ctrl"], "-"), ("-", [], "-"), ("Ctrl+Shift+S", ["Ctrl", "Shift"], "S"),
    ("F10", [], "F10"), ("Ctrl+Retour arrière", ["Ctrl"], "Retour arrière"),
])
def test_split_accel(accel, mods, key):
    """Touche « + » elle-même (GroovyboxIt, Phase 9 étape 6d2)."""
    assert keys.split_accel(accel) == (mods, key)


@pytest.mark.parametrize("accel, gtk", [
    ("Ctrl++", "<Control>plus"), ("Ctrl+-", "<Control>minus"), ("+", "plus"),
])
def test_plus_and_minus_keys(accel, gtk):
    """Ctrl++ / Ctrl+- affichés dans le menu Traitement > Audio (6d2)."""
    evt = keys.key_event(accel)
    char = accel[-1]
    assert (evt.GetKeyCode(), evt.GetUnicodeKey()) == (ord(char), ord(char))
    assert evt.ControlDown() == accel.startswith("Ctrl")
    assert keys.gtk_accel(accel) == gtk
    assert keys.accel_of(evt) == accel


def test_gtk_parses_every_named_key():
    """Chaque nom donne un raccourci que GTK sait afficher (keyval non nul)."""
    if not gtk_menu.available():
        pytest.skip("GTK seulement")
    g, _gl = gtk_menu._lib()
    g.gtk_accelerator_parse.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint),
                                        ctypes.POINTER(ctypes.c_int)]
    for name in list(keys._GTK_KEYS) + ["Ctrl+S", "F10"]:
        key, mods = ctypes.c_uint(), ctypes.c_int()
        g.gtk_accelerator_parse(keys.gtk_accel(name).encode(), ctypes.byref(key),
                                ctypes.byref(mods))
        assert key.value, name


# ----------------------------------------------------------------------
# AltState : Alt seul (A1-A4)
# ----------------------------------------------------------------------

def _feed(state, *events):
    """Événements (type, touche, modificateurs) ; rend les déclenchements."""
    return [state.feed(*e) for e in events]


def test_alt_alone_fires_on_release():
    st = AltState()
    assert _feed(st, (GDK_KEY_PRESS, ALT_L, 0), (GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK)) \
        == [False, True]
    assert not st.armed


def test_right_alt_too():
    assert _feed(AltState(), (GDK_KEY_PRESS, ALT_R, 0), (GDK_KEY_RELEASE, ALT_R, 0))[-1]


def test_autorepeat_of_alt_stays_armed():
    st = AltState()
    assert _feed(st, (GDK_KEY_PRESS, ALT_L, 0), (GDK_KEY_PRESS, ALT_L, GDK_MOD1_MASK),
                 (GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK))[-1]


def test_other_key_while_alt_held_disarms():
    st = AltState()
    out = _feed(st, (GDK_KEY_PRESS, ALT_L, 0), (GDK_KEY_PRESS, ord("x"), GDK_MOD1_MASK),
                (GDK_KEY_RELEASE, ord("x"), GDK_MOD1_MASK),
                (GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK))
    assert out == [False] * 4


def test_altgr_is_not_alt():
    assert _feed(AltState(), (GDK_KEY_PRESS, ALTGR, 0), (GDK_KEY_RELEASE, ALTGR, 0)) \
        == [False, False]


def test_ctrl_alt_does_not_arm():
    assert not _feed(AltState(), (GDK_KEY_PRESS, ALT_L, GDK_CONTROL_MASK),
                     (GDK_KEY_RELEASE, ALT_L, GDK_CONTROL_MASK | GDK_MOD1_MASK))[-1]


def test_release_without_press_does_nothing():
    """Retour par Alt+Tab : le relâchement arrive sans l'appui (A4)."""
    assert not AltState().feed(GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK)


def test_focus_lost_while_alt_held_disarms():
    """Alt+Tab : Tab va au gestionnaire de fenêtres, la fenêtre perd le
    focus ; au retour, le relâchement d'Alt ne doit rien ouvrir (A4)."""
    st = AltState()
    out = _feed(st, (GDK_KEY_PRESS, ALT_L, 0), (GDK_FOCUS_CHANGE,),
                (GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK))
    assert out == [False, False, False]


def test_new_alt_after_a_disarm_arms_again():
    st = AltState()
    _feed(st, (GDK_KEY_PRESS, ALT_L, 0), (GDK_KEY_PRESS, ord("x"), GDK_MOD1_MASK),
          (GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK))
    assert _feed(st, (GDK_KEY_PRESS, ALT_L, 0), (GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK))[-1]


# ----------------------------------------------------------------------
# MenuKeys sans GTK : lettres, handle_key, Alt seul selon la fenêtre
# ----------------------------------------------------------------------

class _Bar:
    def __init__(self, labels):
        self.labels = labels

    def GetMenuCount(self):
        return len(self.labels)

    def GetMenuLabel(self, i):
        return self.labels[i]


class _Frame:
    def __init__(self, labels=("&Fichier", "&Edition", "&Affichage", "Fenêtre", "&Aide")):
        self.bar = _Bar(list(labels))
        self.active, self.deleting = True, False

    def GetMenuBar(self):
        return self.bar

    def IsActive(self):
        return self.active

    def IsBeingDeleted(self):
        return self.deleting

    def __bool__(self):
        return True


@pytest.fixture
def no_gtk(monkeypatch):
    monkeypatch.setattr(gtk_menu, "available", lambda: False)


def test_letters_from_titles_extra_and_taken(no_gtk):
    frame = _Frame()
    mk = menukeys.enable(frame, letters={3: "w"}, taken="e")
    assert frame._menukeys is mk
    assert mk.letters == {"F", "A", "W"}                       # E prise, W ajoutée


def test_extra_letter_can_be_taken(no_gtk):
    mk = menukeys.enable(_Frame(), letters={3: "W"}, taken=("W",))
    assert "W" not in mk.letters


def test_open_menu_alternates_itself(no_gtk, monkeypatch):
    """Essai de GroovyboxIt 3b1 : l'alternance est calculée par le paquet
    (menu suivant de celui qui est ouvert) et chaque menu ouvert comme par
    F10 (open_item), jamais par l'alternance de GTK."""
    frame = _Frame(("&Fichier", "&Affichage", "E&ffets", "&Aide", "Fenêtre"))
    mk = menukeys.enable(frame, letters={4: "A"})
    opened, now = [], []
    monkeypatch.setattr(gtk_menu, "open_item", lambda bar, i: opened.append(i) or True)
    monkeypatch.setattr(gtk_menu, "activate_mnemonic", lambda *a: pytest.fail("GTK"))
    monkeypatch.setattr(mk, "open_menus", lambda: now)
    for expected in ([], [1], [3], [4], [2]):
        now[:] = expected
        assert mk.open_menu("a")
    assert opened == [1, 3, 4, 1, 1]          # fermée → 1 ; 1 → 3 ; 3 → 4 ; 4 → 1 ; autre → 1
    opened.clear()
    now[:] = [0]
    assert mk.open_menu("F") and opened == [2]           # Fichier ouvert : Effets


def test_open_menu_refuses_other_letters(no_gtk):
    mk = menukeys.enable(_Frame(), taken="E")
    assert mk.open_menu("x") is False and mk.open_menu("e") is False
    assert mk.open_menu("") is False


@pytest.fixture
def spied(no_gtk, monkeypatch):
    mk = menukeys.enable(_Frame(), letters={3: "W"})
    seen = []
    monkeypatch.setattr(mk, "open_menu", lambda l: seen.append(l) or True)
    monkeypatch.setattr(mk, "open_first", lambda: seen.append("first") or True)
    monkeypatch.setattr(mk, "close", lambda: seen.append("close"))
    return mk, seen


def test_handle_key_alt_letter_and_f10(spied):
    mk, seen = spied
    assert mk.handle_key(keys.key_event("Alt+A"))
    assert mk.handle_key(keys.key_event("F10"))
    assert seen == ["a", "first"]


@pytest.mark.parametrize("accel", ["Ctrl+Alt+F", "Alt+Shift+F", "Alt+4", "Ctrl+F10",
                                   "Shift+F10", "F", "Ctrl+S", "Espace"])
def test_handle_key_leaves_other_keys(spied, accel):
    mk, seen = spied
    assert not mk.handle_key(keys.key_event(accel))
    assert seen == []


def test_alt_alone_opens_only_an_active_window(spied):
    mk, seen = spied
    mk._alt_alone()
    mk.frame.active = False
    mk._alt_alone()
    mk.frame.active, mk.frame.deleting = True, True
    mk._alt_alone()
    assert seen == ["first"]


def test_alt_alone_in_a_menu_closes(spied):
    mk, seen = spied
    mk._alt_alone_in_menu()
    mk.frame.deleting = True
    mk._alt_alone_in_menu()
    assert seen == ["close"]


def test_without_gtk_nothing_breaks(no_gtk):
    mk = menukeys.enable(_Frame())
    assert mk.open_menus() == []
    assert mk.open_menu("f") is False                         # GTK absent


# ----------------------------------------------------------------------
# Fenêtre de démonstration affichée (GTK, Xvfb)
# ----------------------------------------------------------------------

def _pump(n=10):
    """Vide d'abord les CallAfter (une barre ne s'ouvre pas pendant un
    wx.SafeYield, qui désactive les fenêtres), puis les événements GTK."""
    wx.GetApp().ProcessPendingEvents()
    for _ in range(n):
        wx.SafeYield()


def _lib():
    g, _gl = gtk_menu._lib()
    V = ctypes.c_void_p
    g.gtk_widget_get_window.restype = V
    g.gtk_widget_get_window.argtypes = [V]
    g.gtk_widget_event.restype = ctypes.c_int
    g.gtk_widget_event.argtypes = [V, V]
    g.gtk_menu_shell_select_item.argtypes = [V, V]
    g.gtk_menu_shell_select_first.argtypes = [V, ctypes.c_int]
    g.gtk_widget_get_mapped.restype = ctypes.c_int
    g.gtk_accel_groups_activate.restype = ctypes.c_int
    g.gtk_accel_groups_activate.argtypes = [V, ctypes.c_uint, ctypes.c_int]
    return g


def _send(widget, etype, keyval=0, state=0):
    """Événement GDK (appui, relâchement, focus) envoyé au widget GTK."""
    g = _lib()
    gdk = ctypes.CDLL("libgdk-3.so.0")
    gdk.gdk_event_new.restype = ctypes.c_void_p
    gdk.gdk_event_new.argtypes = [ctypes.c_int]
    gdk.gdk_event_free.argtypes = [ctypes.c_void_p]
    gobj = ctypes.CDLL("libgobject-2.0.so.0")
    gobj.g_object_ref.restype = ctypes.c_void_p
    gobj.g_object_ref.argtypes = [ctypes.c_void_p]
    event = gdk.gdk_event_new(etype)
    ev = ctypes.cast(event, ctypes.POINTER(gtk_menu._GdkEventKey)).contents
    if etype in (GDK_KEY_PRESS, GDK_KEY_RELEASE):
        ev.keyval, ev.state = keyval, state
    ev.window = gobj.g_object_ref(g.gtk_widget_get_window(widget))
    try:
        return g.gtk_widget_event(widget, event)
    finally:
        gdk.gdk_event_free(event)


def _alt_alone(widget):
    _send(widget, GDK_KEY_PRESS, ALT_L)
    _send(widget, GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK)
    _pump()


@pytest.fixture(scope="module")
def demo_frame():
    if not gtk_menu.available():
        pytest.skip("GTK seulement")
    from menukeys.__main__ import DemoFrame
    frame = DemoFrame()
    frame.Show()
    _pump(20)
    yield frame
    frame.keys.close()
    frame.Destroy()
    _pump(5)


@pytest.fixture
def demo(demo_frame, monkeypatch):
    """La démonstration, barre fermée, tenue pour active (Xvfb n'a pas de
    gestionnaire de fenêtres)."""
    monkeypatch.setattr(demo_frame, "IsActive", lambda: True)
    demo_frame.keys.close()
    demo_frame.keys.alt_state.armed = False
    _pump(5)
    yield demo_frame
    demo_frame.keys.close()
    _pump(5)


def _menu_of(frame, index):
    return gtk_menu.submenu(gtk_menu.bar_items(frame.GetMenuBar())[index])


TITLES = ["Fichier", "Edition", "Affichage", "Outils", "Fenêtre", "Aide"]


def _open_reglages(frame):
    """Outils, puis son sous-menu Réglages ouvert (GTK l'ouvre après un
    court délai) ; rend le GtkMenu de Réglages."""
    frame.keys.open_menu("o")
    _pump()
    outils = gtk_menu.bar_items(frame.GetMenuBar())[TITLES.index("Outils")]
    reglages = gtk_menu.menu_items(outils)[0]
    _lib().gtk_menu_shell_select_item(gtk_menu.submenu(outils), reglages)
    sub = gtk_menu.submenu(reglages)
    t0 = time.time()
    while not _lib().gtk_widget_get_mapped(sub) and time.time() - t0 < 2:
        time.sleep(0.01)
        _pump(1)
    assert _lib().gtk_widget_get_mapped(sub)
    return sub


@pytest.mark.gui
def test_demo_bar_and_letters(demo):
    bar = demo.GetMenuBar()
    assert [gtk_menu.label(i) for i in gtk_menu.bar_items(bar)] == TITLES
    assert demo.keys.letters == {"F", "E", "A", "O", "W"}
    assert demo._menukeys is demo.keys


@pytest.mark.gui
def test_demo_shortcuts_shown_not_triggered_by_gtk(demo):
    items = gtk_menu.menu_items(gtk_menu.bar_items(demo.GetMenuBar())[0])
    labels = [gtk_menu.label(i) for i in items]
    save = items[labels.index("Enregistrer")]
    assert gtk_menu.accel_text(save) == (ord("s"), GDK_CONTROL_MASK)
    top = gtk_menu.toplevel(demo.GetMenuBar())
    demo.SetStatusText("")
    assert not _lib().gtk_accel_groups_activate(top, ord("s"), GDK_CONTROL_MASK)
    _pump()
    assert demo.GetStatusBar().GetStatusText() == ""


@pytest.mark.gui
def test_alt_alone_opens_then_closes(demo):
    top = gtk_menu.toplevel(demo.GetMenuBar())
    _alt_alone(top)
    assert demo.keys.open_menus() == [0]
    _alt_alone(_menu_of(demo, 0))                            # menu ouvert : referme
    assert demo.keys.open_menus() == []


@pytest.mark.gui
def test_alt_alone_closes_from_a_submenu_too(demo):
    _alt_alone(_open_reglages(demo))
    assert demo.keys.open_menus() == []


@pytest.mark.gui
@pytest.mark.parametrize("keyval", [F4, ord("4")])
def test_alt_with_another_key_opens_nothing(demo, keyval):
    top = gtk_menu.toplevel(demo.GetMenuBar())
    _send(top, GDK_KEY_PRESS, ALT_L)
    _send(top, GDK_KEY_PRESS, keyval, GDK_MOD1_MASK)
    _send(top, GDK_KEY_RELEASE, keyval, GDK_MOD1_MASK)
    _send(top, GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK)
    _pump()
    assert demo.keys.open_menus() == []


@pytest.mark.gui
def test_altgr_opens_nothing(demo):
    top = gtk_menu.toplevel(demo.GetMenuBar())
    _send(top, GDK_KEY_PRESS, ALTGR)
    _send(top, GDK_KEY_RELEASE, ALTGR)
    _pump()
    assert demo.keys.open_menus() == []


@pytest.mark.gui
def test_back_by_alt_tab_opens_nothing(demo):
    top = gtk_menu.toplevel(demo.GetMenuBar())
    _send(top, GDK_KEY_PRESS, ALT_L)
    _send(top, GDK_FOCUS_CHANGE)                              # Alt+Tab : focus perdu
    _send(top, GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK)        # au retour
    _pump()
    assert demo.keys.open_menus() == []
    _send(top, GDK_KEY_RELEASE, ALT_L, GDK_MOD1_MASK)        # relâchement seul
    _pump()
    assert demo.keys.open_menus() == []


@pytest.mark.gui
def test_inactive_window_opens_nothing(demo, monkeypatch):
    monkeypatch.setattr(demo, "IsActive", lambda: False)
    _alt_alone(gtk_menu.toplevel(demo.GetMenuBar()))
    assert demo.keys.open_menus() == []


@pytest.mark.gui
def test_alt_letter_alternates_in_an_open_menu(demo):
    demo.keys.open_menu("a")
    _pump()
    seq = [demo.keys.open_menus()]
    for _ in range(2):
        cur = demo.keys.open_menus()[0]
        assert _send(_menu_of(demo, cur), GDK_KEY_PRESS, ord("a"), GDK_MOD1_MASK)
        _pump()
        seq.append(demo.keys.open_menus())
    assert seq == [[2], [5], [2]]                             # Affichage, Aide, Affichage


def _selected_and_grab(frame, index):
    g = _lib()
    V = ctypes.c_void_p
    g.gtk_menu_shell_get_selected_item.restype = V
    g.gtk_menu_shell_get_selected_item.argtypes = [V]
    g.gtk_grab_get_current.restype = V
    sub = _menu_of(frame, index)
    item = g.gtk_menu_shell_get_selected_item(sub)
    return (gtk_menu.label(item) if item else None), g.gtk_grab_get_current() == sub


@pytest.mark.gui
def test_alternating_menu_stays_on_its_title_with_the_keyboard(demo):
    """Essai de GroovyboxIt 3b1 : l'alternance de GTK, menu ouvert,
    sélectionnait le titre suivant sans prendre le clavier (Orca « Piste
    menu », Bas partait dans la fenêtre) ; chaque menu doit prendre le
    clavier (grab). Depuis 9b1 (essai de l'utilisateur), Alt+lettre reste
    sur le titre : aucun élément sélectionné (mode barre)."""
    demo.keys.open_menu("a")
    _pump()
    seen = [_selected_and_grab(demo, 2)]
    for index in (5, 2, 5):
        cur = demo.keys.open_menus()[0]
        _send(_menu_of(demo, cur), GDK_KEY_PRESS, ord("a"), GDK_MOD1_MASK)
        _pump()
        assert demo.keys.open_menus() == [index]
        seen.append(_selected_and_grab(demo, index))
    assert seen == [(None, True)] * 4


def test_enable_keeps_the_dimmed_ids(no_gtk):
    mk = menukeys.enable(_Frame(), dimmed=[12, 13])
    assert mk.dimmed == {12, 13}


@pytest.mark.gui
def test_dimmed_item_grey_but_selectable():
    """GroovyboxIt 3f3 : GTK saute au clavier un élément désactivé (le
    lecteur d'écran ne le lit jamais) ; dimmed : libellé gris, élément
    sensible, que GTK sélectionne."""
    if not gtk_menu.available():
        pytest.skip("GTK seulement")
    frame = wx.Frame(None)
    bar, menu = wx.MenuBar(), wx.Menu()
    plain = menu.Append(wx.ID_ANY, "&Normal")
    dim = menu.Append(wx.ID_ANY, "&Gris (Indisponible)")
    off = menu.Append(wx.ID_ANY, "&Désactivé")
    off.Enable(False)
    bar.Append(menu, "&Menu")
    frame.SetMenuBar(bar)
    try:
        mk = menukeys.enable(frame, dimmed={dim.GetId()})
        frame.Show()
        _pump(10)
        items = gtk_menu.menu_items(gtk_menu.bar_items(bar)[0])
        assert [gtk_menu.is_dimmed(i) for i in items] == [
            (False, True), (True, True), (False, False)]
        g = _lib()
        V = ctypes.c_void_p
        g.gtk_menu_shell_get_selected_item.restype = V
        g.gtk_menu_shell_get_selected_item.argtypes = [V]
        mk.open_first()
        _pump()
        sub = gtk_menu.submenu(gtk_menu.bar_items(bar)[0])
        g.gtk_menu_shell_select_item(sub, items[1])
        assert g.gtk_menu_shell_get_selected_item(sub) == items[1]   # sélectionnable
        g.gtk_menu_shell_select_item(sub, items[2])
        assert g.gtk_menu_shell_get_selected_item(sub) != items[2]   # désactivé : non
        assert gtk_menu.set_dimmed(items[1], False) and gtk_menu.is_dimmed(items[1]) == (False, True)
        mk.close()
    finally:
        frame.Destroy()
        _pump(5)


@pytest.mark.gui
def test_letter_absent_from_title_and_f10(demo):
    assert demo.keys.handle_key(keys.key_event("Alt+W"))
    _pump()
    assert demo.keys.open_menus() == [TITLES.index("Fenêtre")]
    demo.keys.close()
    _pump()
    assert demo.keys.handle_key(keys.key_event("F10"))
    _pump()
    assert demo.keys.open_menus() == [0]


@pytest.mark.gui
def test_taken_letter_is_not_a_menu():
    if not gtk_menu.available():
        pytest.skip("GTK seulement")
    frame = wx.Frame(None)
    bar = wx.MenuBar()
    for title in ("&Fichier", "&Edition"):
        m = wx.Menu()
        m.Append(wx.ID_ANY, "x")
        bar.Append(m, title)
    frame.SetMenuBar(bar)
    try:
        mk = menukeys.enable(frame, taken="E")
        assert mk.letters == {"F"}
        assert not mk.handle_key(keys.key_event("Alt+E"))
    finally:
        frame.Destroy()


@pytest.fixture
def emitted(monkeypatch):
    calls = []
    monkeypatch.setattr(gtk_menu._gobject(), "g_signal_emit_by_name",
                        lambda obj, name, arg: calls.append((obj, name, arg)))
    return calls


@pytest.mark.gui
def test_escape_goes_up_only_from_an_entered_submenu(demo, emitted):
    sub = _open_reglages(demo)
    assert _send(sub, GDK_KEY_PRESS, ESC)                     # pas entré : retour au titre
    assert emitted == []
    outils = TITLES.index("Outils")
    assert demo.keys.open_menus() == [outils]
    assert gtk_menu.selected(demo.GetMenuBar(), outils) is None
    demo.keys.close()
    _pump()
    sub = _open_reglages(demo)
    _lib().gtk_menu_shell_select_first(sub, 0)               # entré
    assert _send(sub, GDK_KEY_PRESS, ESC)
    assert emitted == [(sub, b"move-current", gtk_menu.GTK_MENU_DIR_PARENT)]


@pytest.mark.gui
def test_demo_keyboard_and_menu_commands(demo, monkeypatch):
    monkeypatch.setattr(wx, "CallAfter", lambda fn, *a, **k: fn(*a, **k))
    demo.on_key(keys.key_event("Ctrl+S"))
    assert demo.GetStatusBar().GetStatusText() == "Enregistrer (clavier)"
    ids = {demo.GetMenuBar().FindItemById(i).GetItemLabelText(): i
           for i in [it.GetId() for m, _t in demo.GetMenuBar().GetMenus()
                     for it in m.GetMenuItems() if not it.IsSeparator()]}
    evt = wx.CommandEvent(wx.wxEVT_MENU, ids["Enregistrer"])
    evt.SetEventObject(demo)
    demo.ProcessEvent(evt)
    assert demo.GetStatusBar().GetStatusText() == "Enregistrer"


# ----------------------------------------------------------------------
# Mode barre (Phase 9 étape 9c1, tests de 9b1, docs/DESIGN.md § 9a) :
# touches avec leur code matériel et le clavier du siège (gtk_keys) — sans
# eux, GTK ignore ses raccourcis de menu (flèches, Entrée)
# ----------------------------------------------------------------------

LEFT, UP, RIGHT, DOWN = 0xff51, 0xff52, 0xff53, 0xff54
RETURN, KP_ENTER, F10, TAB, SHIFT_L = 0xff0d, 0xff8d, 0xffc7, 0xff09, 0xffe1
KP_LEFT, KP_RIGHT, KP_UP, KP_DOWN = 0xff96, 0xff98, 0xff97, 0xff99


def _key(frame, keyval, state=0):
    """Appui et relâchement envoyés au menu ouvert (qui a le clavier), ou à
    la fenêtre ; rend ce que le rappel de l'appui a répondu."""
    opened = frame.keys.open_menus()
    widget = _menu_of(frame, opened[0]) if opened else gtk_menu.toplevel(frame.GetMenuBar())
    taken = send_real_key(widget, GDK_KEY_PRESS, keyval, state)
    send_real_key(widget, GDK_KEY_RELEASE, keyval, state)
    _pump()
    return taken


def _where(frame):
    """(menu ouvert, élément sélectionné, le menu a le clavier) ; None fermé."""
    opened = frame.keys.open_menus()
    if not opened:
        return None
    label, grab = _selected_and_grab(frame, opened[0])
    return TITLES[opened[0]], label, grab


@pytest.fixture
def bar(demo, monkeypatch):
    """La démonstration en mode barre (Alt seul) ; bips comptés ; touches
    arrivées au clavier de la fenêtre (EVT_CHAR_HOOK) relevées."""
    bells, hooked = [], []
    monkeypatch.setattr(demo.keys, "bell", lambda: bells.append(1))

    def spy(evt):
        hooked.append(evt.GetKeyCode())
        evt.Skip()
    demo.Bind(wx.EVT_CHAR_HOOK, spy)
    _alt_alone(gtk_menu.toplevel(demo.GetMenuBar()))
    demo.bells, demo.hooked = bells, hooked
    yield demo
    demo.Unbind(wx.EVT_CHAR_HOOK, handler=spy)


@pytest.mark.gui
def test_alt_alone_opens_the_bar_mode(bar):
    assert _where(bar) == ("Fichier", None, True)


@pytest.mark.gui
def test_f10_opens_the_bar_mode(demo):
    assert demo.keys.handle_key(keys.key_event("F10"))
    _pump()
    assert _where(demo) == ("Fichier", None, True)


@pytest.mark.gui
def test_alt_letter_menu_closed_stays_on_the_title(demo):
    assert demo.keys.handle_key(keys.key_event("Alt+E"))
    _pump()
    assert _where(demo) == ("Edition", None, True)


@pytest.mark.gui
@pytest.mark.parametrize("letter, state, title", [
    (ord("e"), 0, "Edition"), (ord("E"), GDK_SHIFT_MASK, "Edition"),
    (ord("o"), 0, "Outils"),
    (ord("w"), 0, "Fenêtre"),                 # lettre absente du titre (letters)
])
def test_plain_letter_opens_its_menu_on_the_title(bar, letter, state, title):
    assert _key(bar, letter, state)
    assert _where(bar) == (title, None, True)
    assert bar.bells == [] and bar.hooked == []


@pytest.mark.gui
def test_shared_plain_letter_alternates_in_bar_mode(bar):
    seen = []
    for _ in range(3):
        _key(bar, ord("a"))
        seen.append(_where(bar))
    assert seen == [("Affichage", None, True), ("Aide", None, True), ("Affichage", None, True)]


@pytest.mark.gui
def test_alt_letter_in_bar_mode(bar):
    assert _key(bar, ord("e"), GDK_MOD1_MASK)
    assert _where(bar) == ("Edition", None, True)


@pytest.mark.gui
@pytest.mark.parametrize("keyval, state", [
    (ord("q"), 0), (ord("z"), 0), (ord("1"), 0), (TAB, 0), (0xff50, 0),   # Origine
    (ord("q"), GDK_MOD1_MASK),                # Alt+lettre sans menu
    (ord("s"), GDK_CONTROL_MASK),             # Ctrl+S : raccourci non déclenché
    (F4, 0),
])
def test_other_keys_beep_and_change_nothing(bar, keyval, state):
    bar.SetStatusText("")
    assert _key(bar, keyval, state)
    assert bar.bells == [1]
    assert _where(bar) == ("Fichier", None, True)
    assert bar.hooked == []
    assert not bar.GetStatusBar().GetStatusText()          # pas d'« Enregistrer (clavier) »


@pytest.mark.gui
@pytest.mark.parametrize("keyval", [SHIFT_L, 0xffe3, ALTGR, 0xff7f])   # Shift, Ctrl, AltGr, Verr. Num
def test_lone_modifiers_do_not_beep(bar, keyval):
    assert _key(bar, keyval)
    assert bar.bells == []
    assert _where(bar) == ("Fichier", None, True)


@pytest.mark.gui
def test_left_right_change_menu_in_bar_mode(bar):
    seen = []
    for keyval in (RIGHT, RIGHT, LEFT, LEFT, LEFT, KP_RIGHT, KP_LEFT):
        assert _key(bar, keyval)
        seen.append(_where(bar)[:2])
    assert seen == [("Edition", None), ("Affichage", None), ("Edition", None),
                    ("Fichier", None), ("Aide", None),        # en boucle
                    ("Fichier", None), ("Aide", None)]
    assert bar.hooked == []


@pytest.mark.gui
def test_left_right_after_a_letter(bar):
    """Menu ouvert alors qu'un autre l'était : GTK passait ses touches à la
    barre puis à la fenêtre (essai de 9b1 : les pads jouaient)."""
    _key(bar, ord("e"))
    _key(bar, RIGHT)
    assert _where(bar) == ("Affichage", None, True)
    _key(bar, DOWN)
    assert _where(bar) == ("Affichage", "Grille", True)
    assert bar.hooked == []


@pytest.mark.gui
@pytest.mark.parametrize("keyval", [DOWN, KP_DOWN, RETURN, KP_ENTER])
def test_down_and_enter_select_the_first_item(bar, keyval):
    _key(bar, ord("e"))
    assert _key(bar, keyval)
    assert _where(bar) == ("Edition", "Annuler", True)
    _key(bar, DOWN)                                          # puis GTK
    assert _where(bar) == ("Edition", "Refaire", True)
    assert bar.hooked == []


@pytest.mark.gui
@pytest.mark.parametrize("keyval", [UP, KP_UP])
def test_up_selects_the_last_item(bar, keyval):
    assert _key(bar, keyval)
    assert _where(bar) == ("Fichier", "Quitter", True)       # séparateur sauté
    bar.keys.close()
    _pump()
    _alt_alone(gtk_menu.toplevel(bar.GetMenuBar()))
    _key(bar, ord("e"))
    _key(bar, keyval)                                         # « move-selected » plantait GTK
    assert _where(bar) == ("Edition", "Refaire", True)


@pytest.mark.gui
def test_letters_are_the_items_once_inside(bar):
    _key(bar, DOWN)
    bar.SetStatusText("")
    _key(bar, ord("e"))                                       # Enregistrer
    assert _where(bar) is None
    assert bar.GetStatusBar().GetStatusText() == "Enregistrer"
    assert bar.bells == []


@pytest.mark.gui
def test_escape_goes_back_to_the_title_then_closes(bar):
    _key(bar, ord("e"))
    _key(bar, DOWN)
    assert _key(bar, ESC)
    assert _where(bar) == ("Edition", None, True)
    assert _key(bar, ESC)
    assert _where(bar) is None
    assert bar.hooked == []                                   # Échap jamais à la fenêtre


@pytest.mark.gui
def test_f10_in_bar_mode_closes(bar):
    _key(bar, RIGHT)
    assert _key(bar, F10)
    assert _where(bar) is None


@pytest.mark.gui
def test_alt_alone_in_bar_mode_closes(bar):
    _key(bar, ord("e"))
    _alt_alone(_menu_of(bar, TITLES.index("Edition")))
    assert _where(bar) is None


@pytest.mark.gui
def test_select_last_skips_disabled_and_separators():
    if not gtk_menu.available():
        pytest.skip("GTK seulement")
    frame = wx.Frame(None)
    bar, menu = wx.MenuBar(), wx.Menu()
    menu.Append(wx.ID_ANY, "&Un")
    menu.Append(wx.ID_ANY, "&Deux")
    menu.AppendSeparator()
    menu.Append(wx.ID_ANY, "&Trois").Enable(False)
    bar.Append(menu, "&Menu")
    frame.SetMenuBar(bar)
    try:
        mk = menukeys.enable(frame)
        frame.Show()
        _pump(10)
        mk.open_first()
        _pump()
        assert gtk_menu.selected(bar, 0) is None
        assert gtk_menu._select_last(gtk_menu.submenu(gtk_menu.bar_items(bar)[0]))
        assert gtk_menu.selected(bar, 0) == "Deux"
        mk.close()
    finally:
        frame.Destroy()
        _pump(5)


# ----------------------------------------------------------------------
# Mode barre sans GTK
# ----------------------------------------------------------------------

def test_is_modifier_key():
    for keyval in (0xffe1, 0xffe2, 0xffe3, 0xffe5, 0xffe9, 0xffea, 0xffeb, 0xffee,
                   0xfe03, 0xff7f):
        assert gtk_menu.is_modifier_key(keyval)
    for keyval in (ord("a"), ord("1"), TAB, ESC, RETURN, F10, LEFT, 0xffe0, 0xffef):
        assert not gtk_menu.is_modifier_key(keyval)


@pytest.mark.parametrize("keyval, letter", [
    (ord("a"), "a"), (ord("Z"), "Z"), (0xe9, "é"), (ord("1"), None), (0x20, None),
    (0xd7, None), (LEFT, None), (0x100, None)])
def test_letter_of_keyval(keyval, letter):
    assert gtk_menu._letter(keyval) == letter


def test_enable_bell_default_and_given(no_gtk):
    assert menukeys.enable(_Frame()).bell is wx.Bell
    beep = lambda: None                                       # noqa: E731
    assert menukeys.enable(_Frame(), bell=beep).bell is beep


@pytest.fixture
def opened(no_gtk, monkeypatch):
    """MenuKeys sans GTK ; ouvertures (indice, sélection) relevées."""
    mk = menukeys.enable(_Frame(), letters={3: "W"}, taken="E")
    calls, bells, now = [], [], []
    monkeypatch.setattr(gtk_menu, "open_item", lambda bar, i: calls.append(("open", i)) or True)
    monkeypatch.setattr(gtk_menu, "deselect", lambda bar, i: calls.append(("deselect", i)) or True)
    monkeypatch.setattr(mk, "open_menus", lambda: now)
    mk.bell = lambda: bells.append(1)
    return mk, calls, bells, now


def test_open_menu_and_open_first_in_bar_mode(opened):
    mk, calls, _bells, _now = opened
    assert mk.open_first() and mk.open_menu("f")
    assert calls == [("open", 0), ("deselect", 0), ("open", 0), ("deselect", 0)]
    calls.clear()
    assert mk.open_menu("w", select=True)
    assert calls == [("open", 3)]


def test_bar_letter(opened):
    mk, calls, bells, _now = opened
    assert mk.bar_letter("w") and calls == [("open", 3), ("deselect", 3)]
    calls.clear()
    for letter in ("q", "e"):                                 # sans menu, lettre prise
        assert mk.bar_letter(letter)
    assert calls == [] and bells == [1, 1]


def test_bar_move_wraps(opened):
    mk, calls, _bells, now = opened
    for current, step in ((0, 1), (0, -1), (4, 1), (2, -1)):
        now[:] = [current]
        assert mk.bar_move(step)
    assert [i for what, i in calls if what == "open"] == [1, 4, 0, 1]
    assert [i for what, i in calls if what == "deselect"] == [1, 4, 0, 1]
    now[:] = []
    calls.clear()
    assert mk.bar_move(1) is False and calls == []


# ----------------------------------------------------------------------
# Mode barre et pointeur de la souris (Phase 9 étape 12i1, tests de 12h2 ;
# docs/DESIGN.md § 12h2 : GTK suivait le pointeur immobile, rouvrait le
# menu dessous et y sélectionnait un élément, en plein mode barre)
# ----------------------------------------------------------------------

@pytest.fixture
def items(opened, monkeypatch):
    """opened, avec des éléments de barre factices (un par titre)."""
    fake = ["fichier", "edition", "affichage", "fenetre", "aide"]
    monkeypatch.setattr(gtk_menu, "bar_items", lambda bar: fake)
    return opened + (fake,)


def test_open_on_the_title_remembers_the_menu(items):
    mk, calls, _bells, _now, fake = items
    assert mk.bar_item is None and mk.keyboard is False
    mk.open_first()
    assert mk.bar_item == "fichier" and mk.keyboard
    mk.open_menu("w")
    assert mk.bar_item == "fenetre"
    mk.open_menu("f", select=True)                       # premier élément : plus sur le titre
    assert mk.bar_item is None and mk.keyboard


def test_open_failed_is_not_the_keyboard(items, monkeypatch):
    mk, _calls, _bells, _now, _fake = items
    monkeypatch.setattr(gtk_menu, "open_item", lambda bar, i: False)
    assert not mk.open_first()
    assert mk.keyboard is False and mk.bar_item is None


def test_bar_move_starts_from_the_keyboard_menu(items):
    """GTK a ouvert « aide » de lui-même (pointeur dessus) : Droite part du
    menu ouvert au clavier, pas de celui de GTK."""
    mk, calls, _bells, now, _fake = items
    mk.open_menu("f")                                    # Fichier (0), au clavier
    now[:] = [4]
    calls.clear()
    assert mk.bar_move(1)
    assert calls == [("open", 1), ("deselect", 1)] and mk.bar_item == "edition"
    now[:] = [3]
    assert mk.bar_move(-1)
    assert calls[-2:] == [("open", 0), ("deselect", 0)]  # d'Edition, pas de Fenêtre


def test_bar_move_without_a_keyboard_menu_uses_the_open_one(items):
    mk, calls, _bells, now, _fake = items
    now[:] = [2]
    assert mk.bar_move(1) and calls[0] == ("open", 3)


def test_pointer_blocked_until_the_bar_closes(items):
    """Phase 9 étape 17c1 (§ 17a A1-A2) : bloqué tant que la barre ouverte
    au clavier n'est pas refermée — aucun menu ouvert un instant (entre deux
    menus) ne le relâche plus ; la fermeture de la barre (deactivate) si."""
    mk, _calls, _bells, now, _fake = items
    assert not mk.pointer_blocked()                      # rien d'ouvert au clavier
    now[:] = [0]
    assert not mk.pointer_blocked()                      # ouvert à la souris
    mk.open_first()
    assert mk.pointer_blocked()
    now[:] = []                                          # entre deux menus
    assert mk.pointer_blocked() and mk.keyboard
    now[:] = [1]
    mk.bar_item = None                                   # entré au clavier (Bas)
    assert mk.pointer_blocked()
    now[:] = []
    mk._bar_closed()                                     # barre refermée (clic, élément choisi)
    assert not mk.pointer_blocked() and mk.keyboard is False and mk.bar_item is None
    now[:] = [0]
    assert not mk.pointer_blocked()                      # puis ouverte à la souris : libre


def test_close_forgets_the_keyboard(items, monkeypatch):
    mk, _calls, _bells, now, _fake = items
    monkeypatch.setattr(gtk_menu, "close", lambda bar: None)
    mk.open_first()
    now[:] = [0]
    mk.close()
    assert mk.keyboard is False and mk.bar_item is None and not mk.pointer_blocked()


def test_ignore_pointer_without_gtk_or_widget(no_gtk):
    gtk_menu.ignore_pointer(1234, lambda: True, keep=_Frame())          # sans GTK : rien
    assert gtk_menu.menubar_widget(_Bar(["&Fichier"])) is None


def _pointer_on(frame, index, dy=12):
    """Pointeur de l'écran posé dans le menu n° index ouvert (ou sur son
    titre si dy < 0), deux fois (entrée puis mouvement)."""
    g = _lib()
    V = ctypes.c_void_p
    gdk = ctypes.CDLL("libgdk-3.so.0")
    gdk.gdk_display_get_default.restype = V
    gdk.gdk_display_get_default_seat.restype = V
    gdk.gdk_display_get_default_seat.argtypes = [V]
    gdk.gdk_seat_get_pointer.restype = V
    gdk.gdk_seat_get_pointer.argtypes = [V]
    gdk.gdk_screen_get_default.restype = V
    gdk.gdk_device_warp.argtypes = [V, V, ctypes.c_int, ctypes.c_int]
    gdk.gdk_window_get_origin.argtypes = [V, ctypes.POINTER(ctypes.c_int),
                                          ctypes.POINTER(ctypes.c_int)]
    item = gtk_menu.bar_items(frame.GetMenuBar())[index]
    widget = item if dy < 0 else _menu_of(frame, index)
    g.gtk_widget_get_window.restype = V
    g.gtk_widget_get_window.argtypes = [V]
    ox, oy = ctypes.c_int(), ctypes.c_int()
    gdk.gdk_window_get_origin(g.gtk_widget_get_window(widget), ctypes.byref(ox), ctypes.byref(oy))
    if dy < 0:                                           # titre : sa place dans la barre
        alloc = (ctypes.c_int * 4)()
        g.gtk_widget_get_allocation.argtypes = [V, V]
        g.gtk_widget_get_allocation(item, alloc)
        x, y = ox.value + alloc[0] + 5, oy.value + alloc[1] + 5
    else:
        x, y = ox.value + 20, oy.value + dy
    seat = gdk.gdk_display_get_default_seat(gdk.gdk_display_get_default())
    for d in (0, 3):
        gdk.gdk_device_warp(gdk.gdk_seat_get_pointer(seat), gdk.gdk_screen_get_default(),
                            x, y + d)
        _pump(5)


@pytest.fixture
def pointer_home(demo):
    """Pointeur remis dans un coin, hors de la barre, après le test."""
    yield demo
    gdk = ctypes.CDLL("libgdk-3.so.0")
    V = ctypes.c_void_p
    gdk.gdk_display_get_default.restype = V
    gdk.gdk_display_get_default_seat.restype = V
    gdk.gdk_display_get_default_seat.argtypes = [V]
    gdk.gdk_seat_get_pointer.restype = V
    gdk.gdk_seat_get_pointer.argtypes = [V]
    gdk.gdk_screen_get_default.restype = V
    gdk.gdk_device_warp.argtypes = [V, V, ctypes.c_int, ctypes.c_int]
    seat = gdk.gdk_display_get_default_seat(gdk.gdk_display_get_default())
    gdk.gdk_device_warp(gdk.gdk_seat_get_pointer(seat), gdk.gdk_screen_get_default(), 0, 0)
    _pump(5)


@pytest.mark.gui
def test_pointer_over_a_menu_does_not_steal_the_bar_mode(bar, pointer_home):
    """Le pointeur, posé dans Affichage puis remis dessus après chaque
    touche, ne sélectionne rien et n'arrête pas Droite / Gauche."""
    _key(bar, RIGHT)
    _key(bar, RIGHT)
    _pointer_on(bar, 2)
    assert _where(bar) == ("Affichage", None, True)
    seen = []
    for keyval in (RIGHT, RIGHT, LEFT, LEFT, LEFT, LEFT):
        assert _key(bar, keyval)
        _pointer_on(bar, 2) if bar.keys.open_menus() == [2] else None
        seen.append(_where(bar)[:2])
    assert seen == [("Outils", None), ("Fenêtre", None), ("Outils", None),
                    ("Affichage", None), ("Edition", None), ("Fichier", None)]
    assert bar.bells == [] and bar.hooked == []


@pytest.mark.gui
def test_pointer_over_another_title_does_not_open_it(bar, pointer_home):
    _key(bar, ord("e"))
    _pointer_on(bar, 3, dy=-1)                            # sur le titre Outils
    assert _where(bar) == ("Edition", None, True)
    _key(bar, DOWN)
    assert _where(bar) == ("Edition", "Annuler", True)    # premier élément, pas celui du pointeur
    assert _key(bar, ESC)
    assert _where(bar) == ("Edition", None, True)
    assert bar.keys.bar_item == gtk_menu.bar_items(bar.GetMenuBar())[1]
    assert _key(bar, RIGHT)
    assert _where(bar) == ("Affichage", None, True)


@pytest.mark.gui
def test_pointer_free_again_once_closed(bar, pointer_home):
    assert bar.keys.pointer_blocked()
    _key(bar, ESC)
    assert _where(bar) is None
    assert not bar.keys.pointer_blocked() and bar.keys.keyboard is False


def test_ignore_pointer_stops_entries_and_motions(monkeypatch):
    """Les deux signaux arrêtés tant que blocked() est vrai, rendus à GTK
    sinon ; rappel gardé sur keep ; erreur de blocked : rendu à GTK."""
    connected = []

    class _GObject:
        def g_signal_connect_data(self, widget, signal, cb, *_a):
            connected.append((widget, signal, cb))
    monkeypatch.setattr(gtk_menu, "available", lambda: True)
    monkeypatch.setattr(gtk_menu, "_gobject", lambda: _GObject())
    state = {"on": True}

    def blocked():
        if state["on"] is None:
            raise RuntimeError("fenêtre détruite")
        return state["on"]
    keep = _Frame()
    gtk_menu.ignore_pointer(1234, blocked, keep=keep)
    assert [(w, s) for w, s, _cb in connected] == [
        (1234, b"enter-notify-event"), (1234, b"motion-notify-event")]
    cb = connected[0][2]
    assert keep._gtk_menu_callbacks == [cb] and connected[1][2] is cb
    assert cb(None, None, None) == 1
    state["on"] = False
    assert cb(None, None, None) == 0
    state["on"] = None
    assert cb(None, None, None) == 0
    connected.clear()
    gtk_menu.ignore_pointer(0, blocked, keep=keep)                     # pas de widget
    assert connected == []


@pytest.mark.gui
def test_bar_and_every_menu_ignore_the_pointer(monkeypatch):
    """enable branche ignore_pointer sur la barre et sur chaque menu (une
    petite fenêtre à part : la démonstration reste décorée une seule fois)."""
    if not gtk_menu.available():
        pytest.skip("GTK seulement")
    frame = wx.Frame(None, title="pointeur")
    mb = wx.MenuBar()
    for title in ("&Fichier", "&Edition"):
        menu = wx.Menu()
        menu.Append(wx.ID_ANY, "Un")
        mb.Append(menu, title)
    frame.SetMenuBar(mb)
    frame.Show()
    _pump(10)
    seen = []
    monkeypatch.setattr(gtk_menu, "ignore_pointer",
                        lambda widget, blocked, keep: seen.append((widget, blocked)))
    closed = []
    monkeypatch.setattr(gtk_menu, "on_deactivate",
                        lambda widget, callback, keep: closed.append((widget, callback, keep)))
    try:
        mk = menukeys.enable(frame)
        _pump(5)
        widgets = [w for w, _b in seen]
        assert widgets[0] == gtk_menu.menubar_widget(mb) and widgets[0]
        assert sorted(widgets[1:]) == sorted(gtk_menu.submenu(it) for it in gtk_menu.bar_items(mb))
        assert all(b == mk.pointer_blocked for _w, b in seen)
        # fermeture de la barre suivie sur la barre seule (Phase 9 étape 17c1)
        assert closed == [(gtk_menu.menubar_widget(mb), mk._bar_closed, frame)]
    finally:
        frame.Destroy()
        _pump(5)


@pytest.mark.gui
def test_item_selected_behind_the_keyboard_keeps_the_bar_mode(bar):
    """Filet de 12h2 : un élément sélectionné par GTK seul (pointeur) dans
    le menu ouvert sur son titre au clavier — les touches restent celles du
    mode barre ; Bas y entre pour de bon."""
    _key(bar, ord("e"))
    g = _lib()
    edition = _menu_of(bar, 1)
    g.gtk_menu_shell_select_item(edition, gtk_menu.menu_items(
        gtk_menu.bar_items(bar.GetMenuBar())[1])[1])
    _pump()
    assert _where(bar) == ("Edition", "Refaire", True)
    assert _key(bar, RIGHT)
    assert _where(bar) == ("Affichage", None, True)
    _key(bar, LEFT)
    g.gtk_menu_shell_select_item(_menu_of(bar, 1), gtk_menu.menu_items(
        gtk_menu.bar_items(bar.GetMenuBar())[1])[1])
    _pump()
    assert _key(bar, DOWN)
    assert _where(bar) == ("Edition", "Annuler", True) and bar.keys.bar_item is None
    _key(bar, DOWN)
    assert _where(bar) == ("Edition", "Refaire", True)                  # puis GTK
    assert bar.bells == [] and bar.hooked == []



# ----------------------------------------------------------------------
# Blocage du pointeur jusqu'à la fermeture de la barre (Phase 9 étape
# 17c1, tests de 17b1 ; docs/DESIGN.md § 17a : il tombait entre deux
# menus et, après Bas, n'était jamais repris — « Aller à » ouvert sous le
# pointeur y sélectionnait « Mesure précédente »)
# ----------------------------------------------------------------------

def test_on_deactivate_without_gtk_or_widget(no_gtk):
    keep = type("K", (), {})()
    gtk_menu.on_deactivate(None, lambda: None, keep)
    assert not hasattr(keep, "_gtk_menu_callbacks")


def test_on_deactivate_without_widget():
    if not gtk_menu.available():
        pytest.skip("GTK seulement")
    keep = type("K", (), {})()
    gtk_menu.on_deactivate(None, lambda: None, keep)
    assert not hasattr(keep, "_gtk_menu_callbacks")


def _menus(frame):
    return [_menu_of(frame, i) for i in range(len(TITLES))]


@pytest.mark.gui
def test_blocked_between_two_menus_after_down(bar):
    """Bas puis Droite / Gauche : GTK seul change de menu ; appelé à
    l'instant où l'ancien est fermé, pointer_blocked reste vrai."""
    _key(bar, ord("e"))
    _key(bar, DOWN)
    assert _where(bar) == ("Edition", "Annuler", True) and bar.keys.bar_item is None
    with call_between_menus(_menus(bar), bar.keys.pointer_blocked) as spy:
        seen = []
        for keyval in (RIGHT, RIGHT, LEFT, LEFT):
            _key(bar, keyval)
            seen.append(_where(bar)[0])
            assert bar.keys.keyboard and bar.keys.pointer_blocked()
    assert spy.calls >= 4
    assert seen == ["Affichage", "Outils", "Affichage", "Edition"]


@pytest.mark.gui
def test_blocked_between_two_menus_in_bar_mode(bar):
    with call_between_menus(_menus(bar), bar.keys.pointer_blocked) as spy:
        for keyval in (RIGHT, RIGHT, LEFT):
            _key(bar, keyval)
            assert bar.keys.keyboard and bar.keys.pointer_blocked()
    assert spy.calls >= 3 and _where(bar) == ("Edition", None, True)


@pytest.mark.gui
def test_released_when_the_bar_closes_by_gtk(bar):
    """La barre refermée par GTK seul (deactivate), sans close() :
    keyboard et bar_item oubliés, le pointeur est libre."""
    assert bar.keys.pointer_blocked() and bar.keys.bar_item is not None
    gtk_menu.close(bar.GetMenuBar())
    _pump()
    assert _where(bar) is None
    assert bar.keys.keyboard is False and bar.keys.bar_item is None
    assert not bar.keys.pointer_blocked()


@pytest.mark.gui
def test_released_when_an_item_is_chosen(bar, monkeypatch):
    chosen = []
    monkeypatch.setattr(bar, "ProcessCommand", lambda *a: chosen.append(a) or True,
                        raising=False)
    _key(bar, ord("e"))
    _key(bar, DOWN)
    assert bar.keys.pointer_blocked()
    _key(bar, RETURN)
    _pump()
    assert _where(bar) is None
    assert bar.keys.keyboard is False and not bar.keys.pointer_blocked()
