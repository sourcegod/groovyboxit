# Accessibilité — GroovyboxIt

GroovyboxIt est conçu pour être utilisé sans voir l'écran, au clavier,
avec le lecteur d'écran **Orca** (GNOME, AT-SPI) sous Linux, wxPython 4
sur GTK 3. 
Ce fichier rassemble les astuces et les recettes trouvées au fil des étapes : 
ce qu'Orca lit ou ne lit pas, et comment écrire un
widget, une liste ou un dialogue pour qu'il soit lu. 
Le détail de chaque trouvaille (constat, essais, commits) 
est dans `docs/DESIGN.md`, aux sections citées.

Règles de travail :
- l'utilisateur juge à l'oreille : 
  chaque fonction est essayée par lui, avec Orca, avant d'être committée ; 
  une simulation (écran virtuel, tests) ne remplace pas son essai ;
- une même règle dans toutes les listes et tous les dialogues vaut
  mieux qu'un réglage fin par endroit : 
  l'utilisateur la retrouve partout (§ Clôture de l'étape 25) ;

- en cas de doute sur ce que lit Orca, vérifier dans GTK (§ 9) 
  avant de supposer.

Rassemblé à la Phase 9 étape 26h1 (2026-12-21), depuis la section
« Astuces d'accessibilité » de `docs/SPECS.md` et les recettes du DESIGN.

---

## 1. Listes (`wx.ListBox`)

### 1.1 Mettre à jour un libellé : `SetString`, jamais `Set`

Utiliser `SetString(i, label)` plutôt que `Set([...])` pour changer les
libellés d'une liste déjà construite.

- `Set([...])` détruit et recrée tous les objets ATK : Orca perd le
  contexte, aucune annonce.
- `SetString(i, label)` change le texte sur place : AT-SPI émet
  `NAME_CHANGE` sur l'objet gardé, Orca annonce aussitôt le nouveau
  libellé de la ligne sélectionnée.

```python
# À éviter (casse AT-SPI) :
self._track_list.Set([self._label(i) for i in range(n)])
self._track_list.SetSelection(sel)

# À privilégier :
for i in range(self._track_list.GetCount()):
    self._track_list.SetString(i, self._label(i))
```

Vaut pour toute `wx.ListBox` ou `wx.CheckListBox` mise à jour en cours
de route (pistes, patterns, songs…). Découvert au Shift+Espace de la
liste des pistes.

### 1.2 Liste navigable : laisser GTK gérer Haut / Bas

Si un crochet de touches de la fenêtre (`EVT_CHAR_HOOK`) prend Haut / Bas
pour une liste qui a le focus et répercute le changement par un
`SetSelection(idx)` du programme — même suivi d'un `SetString(idx,
label)` pour forcer un `NAME_CHANGE` — **Orca n'annonce rien**. Rien ne
remplace la vraie navigation de GTK.

Quand cette liste a le focus, ne pas consommer Haut / Bas : `evt.Skip()`.
GTK déplace la sélection et envoie `wx.EVT_LISTBOX` à la liste ; c'est ce
gestionnaire-là qui fait le travail (jouer un son, changer l'état,
annoncer), pas le crochet de touches.

```python
# Dans le crochet de touches de la fenêtre :
if key in (wx.WXK_UP, wx.WXK_DOWN):
    if self._ma_liste.HasFocus():
        evt.Skip()          # GTK navigue et envoie EVT_LISTBOX
    else:
        ...                 # comportement propre aux autres widgets
    return

# La vraie logique vit dans la liste elle-même :
self._ma_liste.Bind(wx.EVT_LISTBOX, self._on_ma_liste)
```

Un `SetSelection()` du programme reste nécessaire pour un raccourci sans
rapport avec la navigation dans cette liste (raccourci global utilisable
sans le focus) : l'accompagner alors du vrai curseur (§ 1.3) et
annoncer soi-même le résultat sur la ligne d'état.

Repère : `_track_list` (`mw_tracks.py`) a toujours suivi cette règle ;
la comparaison avec elle a trouvé le bug du clavier virtuel de l'éditeur
MIDI (Phase 6 étape 7f). Autres applications : `_vk_lb`, `_event_lb` en
mode Tous les événements (Ctrl+2, liste plate, pas à pas). Le mode Notes
(Ctrl+1) du même `_event_lb` reste un cas de `SetSelection()` : Haut /
Bas y restent dans l'accord courant, Gauche / Droite changent de groupe.

### 1.3 Le vrai curseur GTK : `select_with_cursor`

Sous wxGTK 3.2, `SetSelection(idx)` sélectionne la ligne **sans y mettre
le curseur du GtkTreeView** : les flèches repartent de l'ancienne ligne,
et Orca ne lit pas la nouvelle. `ui/gtk_listbox.py`,
`select_with_cursor(listbox, idx)`, passe par `gtk_tree_view_set_cursor`
(ctypes) ; elle ne prend pas le focus et n'émet aucun événement wx.
`cursor_row(listbox)` sert aux tests. Trouvé en Phase 8 étape 5d2
(changement de slot : canal 10 sélectionné, curseur resté sur le 1).

### 1.4 Recette d'une liste lue à chaque frappe (§ Avenant 24d4)

Validée sur le navigateur de medias, la liste des pistes, la liste de
l'éditeur MIDI (25b2) et la liste des canaux des propriétés de la piste
(26b2) :

a. **Pendant le défilement, rien d'autre ne bouge à l'écran** : ni autre
   liste (`select_with_cursor` sur une autre ListBox vole Orca : il lit
   la 1re ligne puis se tait), ni gros rafraîchissement (grille, ligne
   d'état, liste rechargée). Le travail lourd suit après un délai sans
   mouvement (`wx.CallLater`, 250 à 300 ms : `TRACK_FOLLOW_MS`,
   `CHANNEL_FOLLOW_MS`) ; il est fait tout de suite avant toute autre
   touche, à la perte du focus (`EVT_KILL_FOCUS`), à tout autre réglage
   et à la fermeture (`EndModal`, `Destroy` arrête le délai).
b. **L'état logique change tout de suite** (piste courante, canal
   choisi), pour que les touches suivantes visent la bonne ligne.
c. **Quand le programme déplace lui-même le curseur** (touche
   consommée) : refaire d'abord les libellés, puis `select_with_cursor`.
d. **Une liste hors focus ne reçoit que `SetSelection`** ; son curseur
   GTK est posé quand elle reçoit le focus (`EVT_SET_FOCUS` →
   `select_with_cursor` sur la ligne sélectionnée). Toute liste d'un
   dialogue (filtre, Insérer un événement, Série de contrôleurs) a ce
   gestionnaire de focus.

### 1.5 Liste refaite sous le focus : curseur posé après un court délai

Quand le contenu d'une liste qui a le focus est entièrement refait
(`Set()`), Orca ne lit rien : le focus n'a pas bougé. Poser le curseur
(`select_with_cursor`) tout de suite ne suffit pas, la liste n'est pas
encore prête : il faut le poser **après un court délai**,
`wx.CallLater(200, …)`, sans rien faire si la fenêtre est fermée ou si
l'état a changé entre-temps. Cas : Ctrl+1 / Ctrl+2 de l'éditeur MIDI
(`_switch_view_mode`, `_show_mode_cursor`, `MODE_CURSOR_MS`) ; Orca lit
la ligne courante de la nouvelle liste sans attendre une flèche (Phase 9
étape 26b4).

### 1.6 Entrée sur une liste

Sur GTK, Entrée sur une liste qui a le focus est prise par le widget
natif (signal « row-activated ») avant `EVT_CHAR_HOOK` et
`EVT_KEY_DOWN`. Elle arrive comme `EVT_LISTBOX_DCLICK` (Entrée et
double-clic) ; cet événement n'a pas `AltDown()` : tester les
modificateurs par `wx.GetKeyState(wx.WXK_ALT)` (ou `WXK_CONTROL`,
`WXK_SHIFT`). Dans un dialogue, `EVT_LISTBOX_DCLICK` → Ok : Entrée valide
aussi depuis une liste.

### 1.7 Chaque ligne porte son sens

Orca ne lit jamais le titre d'une ListBox en défilant : chaque ligne
doit se suffire (« Canal 1 », « 7 - Channel Volume », « Piste MIDI »,
« Canal de chaque piste »). Une ListBox seulement pour des valeurs
nommées ; un nombre libre va dans un SpinCtrl (§ 2).

### 1.8 Sélection par Shift+flèches (§ Avenant 25b4)

Modèle de l'utilisateur (« comme l'explorateur sous NVDA »), dans toutes
les listes : la 1re frappe, ou un changement de sens, agit sur la ligne
du curseur sans bouger (sélection, ou désélection si elle l'était) ;
dans le même sens, le curseur avance et applique le même choix.
Shift+Espace bascule la ligne ; bip aux bornes ; relâcher Shift ne
termine pas la suite ; marque « * » ; pas de bip de sélection sur
Shift+flèches. Le modèle à ancre (plage départ..curseur) ne permet pas
de défaire en repassant.

---

## 2. Champs numériques (`wx.SpinCtrl`)

### 2.1 Seul widget annoncé à chaque changement

`wx.SpinCtrl` est le seul widget wxPython / GTK annoncé par Orca à chaque
changement de valeur, même par le programme. À préférer pour tout
paramètre numérique (BPM, volume, pan, valeurs d'une série…).
Page précédente / Page suivante : de 10 en 10, annoncé aussi.

Son nom ne vient pas de `SetName()` mais du libellé relié (§ 3) : sans
lui, Orca dit seulement « Bouton de réglage ».

### 2.2 Sens : Bas augmente, comme une liste (Phase 9 étape 19)

Pour l'utilisateur, le bon sens est celui d'une liste : **Bas augmente,
Haut diminue**, Page suivante +10, Page précédente −10, Début / Fin =
bornes. `ui/gtk_spin.py` installe au démarrage (`src/main.py`) une feuille
de style GTK (`@binding-set` sur le nœud CSS `spinbutton`) : tous les
SpinCtrl, présents et futurs, sans rien appeler. Nos propres touches qui
changent une valeur suivent le même sens (Ctrl+Bas / Alt+Bas = +, Droite
= + pour le pan).

---

## 3. Libellé d'un champ

### 3.1 Créé juste avant son champ, et suivi par l'ordre de Tab (Phase 9 étape 26b4)

wxGTK relie chaque `wx.StaticText` au champ qui le **suit** dans la liste
des enfants (l'ordre de Tab) : c'est ce lien (« mnemonic widget » de
GTK) qu'Orca lit comme nom du champ — « Vélocité, bouton de réglage,
100 ». `SetName()` ne suffit pas.

- Créer chaque libellé **juste avant** son champ. À éviter :
  `bar_lbl, beat_lbl, tick_lbl` puis les trois `SpinCtrl` — « Tick »
  était relié au champ Bar, Beat et Bar à rien (dialogues d'édition
  jusqu'à 26b4). Même trouvaille plus tôt, sur les quatre SpinCtrl de
  l'onglet Audio des Préférences (Phase 8 étape 10d1, helper
  `_labeled`).
- Un ordre de Tab changé par `MoveAfterInTabOrder` **emmène les
  libellés** : sinon chaque champ part sans le sien. `_tab_order(*widgets)`
  (`ui/midi_editor_dialogs.py`) le fait : il note le `StaticText` qui
  précède chaque champ, ordonne les champs, puis replace chaque libellé
  juste avant le sien (`MoveBeforeInTabOrder`). Plus simple encore :
  créer les champs dans l'ordre de Tab voulu (Série de contrôleurs).
- Un helper `_named(name, make)` crée le libellé « Nom : » puis le champ,
  et garde le lien dans `self._labels` (Insérer un événement, Série de
  contrôleurs) : les tests vérifient chaque paire.

### 3.2 Disposition

Libellé **à gauche** du champ, sur la même ligne (filtre d'événements,
Insérer un événement, Série de contrôleurs) ; une liste garde son libellé
**au-dessus**. Un libellé au-dessus d'un SpinCtrl, avec un autre widget
avant lui, laissait Orca dire « Bouton de réglage » (essai de 26b4) : la
cause était le lien rompu (§ 3.1), la disposition à gauche est gardée
comme modèle.

---

## 4. Dialogues

### 4.1 Pas de crochet de touches sur un dialogue à boutons

Un `wx.Dialog` avec `EVT_CHAR_HOOK` sur le dialogue lui-même (par
exemple pour des lettres sur ses boutons — `SaveConfirmDialog`,
Oui / Non / Annuler) **empêche Entrée d'activer le bouton qui a le
focus**, même avec `evt.Skip()` pour les autres touches : sur GTK, le
crochet prend la touche avant le bouton (ou le bouton par défaut de
`SetDefault()`), et `Skip()` ne rend pas ce chemin de façon sûre.

- Règle : pas de crochet sur le dialogue ; un crochet **par champ** pour
  ses touches propres (Ctrl+P = lecture, dans Insérer des mesures vides
  et Série de contrôleurs) ; Entrée dans un champ = bouton par défaut
  (Ok), Échap = Annuler (natif).
- Si un crochet sur le dialogue est inévitable, gérer Entrée
  (`WXK_RETURN`, `WXK_NUMPAD_ENTER`) soi-même : bouton qui a le focus
  (`wx.Window.FindFocus()`), sinon l'action par défaut ; et faire passer
  clic et raccourcis par une seule méthode `_end(id)` avec un drapeau
  `self._answered`, pour qu'un double événement n'écrase pas la réponse.

```python
if key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
    focus = wx.Window.FindFocus()
    for btn in (self._yes_btn, self._no_btn, self._cancel_btn):
        if focus is btn:
            self._end(btn.GetId())
            return
    self._end(wx.ID_YES)   # aucun bouton : action par défaut
    return
```

Bug d'origine de `SaveConfirmDialog` (Phase 6 étape 11) : Entrée ne
validait aucun bouton.

### 4.2 Ordre des boutons : celui de GTK (Phase 9 étape 26f2)

Règle commune : l'ordre de `wx.StdDialogButtonSizer` sous GTK, **Annuler
puis Ok** (Ok en dernier, à droite) ; un bouton Appliquer, ou un bouton
d'action qui en tient lieu, passe avant : **Appliquer, Annuler, Ok**
(Préférences, filtre d'événements ; Insérer, Annuler, Ok dans le
navigateur des medias). Ok est le bouton par défaut, et Entrée le valide
depuis n'importe quel champ ; Échap = Annuler. Suivie par tous les
dialogues depuis la Phase 9 étape 27b1 :
- un `_tab_order` qui ordonne aussi les boutons les met dans cet ordre
  (`…, cancel_btn, ok_btn`) ;
- des boutons posés à la main (sans `StdDialogButtonSizer`) sont créés
  dans cet ordre ;
- dialogues à choix entre actions, inchangés : demande d'enregistrer
  (Non, Annuler, Oui : ordre de GTK), nom déjà pris du navigateur
  (Remplacer en premier, avec le focus).

Ce qui fixe l'ordre de Tab des boutons (mesuré en 27a1 et 27c1) :
- `StdDialogButtonSizer.Realize()` range les boutons dans l'ordre de GTK,
  quel que soit l'ordre de création. Exemple mesuré : Ok, Appliquer,
  Annuler créés dans cet ordre donnent Appliquer, Annuler, Ok.
- Sans `StdDialogButtonSizer`, l'ordre de Tab est l'ordre de création
  des boutons. 
  La position à l'écran suit l'ordre d'ajout dans le sizer :
  les deux doivent aller ensemble.
- Un `_tab_order(…)` ou un `MoveAfterInTabOrder` passe après tout cela :
  il refait l'ordre, boutons compris.
- Un Tab maison (liste `_tab_order_full` du filtre d'événements) doit
  suivre le même ordre que la rangée affichée.

### 4.3 Focus et refus

- Focus d'arrivée sur le **premier champ** de l'ordre de Tab (souvent un
  Type ou une liste de positions), pas sur une valeur (essai de 26b3).
- Refus d'une saisie : bip, message (`wx.MessageBox`), puis **focus sur
  le champ fautif** ; le dialogue reste ouvert (Insérer un événement,
  Série de contrôleurs).
- Champs grisés (`Enable(False)`) pour ce qui ne s'applique pas au choix
  courant : Tab les saute (filtre d'événements, Insérer un événement,
  Contrôleur de la Série de contrôleurs hors CC).
- Liste de valeurs connues suivie d'un champ à taper (positions de
  Insérer des mesures vides et de la Série de contrôleurs) : la liste
  remplit le champ, une frappe dans le champ remet la liste sur
  « Personnalisé ».

### 4.5 Dialogue de message : rôle ATK « alerte » (Phase 9 étape 27c2)

Sous wxGTK, un `wx.Dialog` se présente à ATK comme une simple fenêtre
(rôle « frame ») : 
à l'ouverture, Orca n'en lit que le titre, puis le
bouton qui a le focus. 
Pour un dialogue qui pose une question par un
message (« Le projet a été modifié. Enregistrer avant de quitter ? »),
c'est trompeur : on entend « Quitter, Oui bouton » sans la question.
Les messages natifs de GTK (`GtkMessageDialog`, `wx.MessageBox`) ont le
rôle « alert », et Orca lit alors le titre puis tout le texte.

Le rôle seul ne suffit pas pour nos dialogues : Orca dit « Alerte,
Quitter, Oui » sans lire le texte (essai de 27c2). 
Il faut aussi mettre le message **dans le nom accessible**, à la suite du titre : 
c'est ce qu'Orca lit comme titre, et le titre visible ne change pas.

Remède : 
`gtk_alert.as_alert(dialog, message)` (`src/ui/gtk_alert.py`,
copie autonome dans `src/mediabrowser/`), appelé dans le constructeur
après `Fit()` : 
rôle « alert » et nom ATK « Quitter : Le projet a été
modifié. Enregistrer avant de quitter ? » ; 
les deux tiennent quand le dialogue est affiché. 
Posé sur la demande d'enregistrer
(`SaveConfirmDialog`) et sur « Nom déjà pris » (`CollisionDialog`).
Vérifier sans Orca : 
`gtk_alert.role(dialog)` rend « alert »,
`gtk_alert.name(dialog)` le titre suivi du message.

Astuces trouvées en chemin (27c2, 27c3) :
- **Fausse piste d'abord** : on pouvait croire le message relié au
  bouton Oui (lien libellé → champ, § 3), donc lu comme son nom. Mesuré :
  il n'est relié à rien. Le vrai défaut était le rôle. Mesurer avant de
  corriger (§ 9).
- **Orca lit ce qu'il entend comme titre** : le nom accessible. Ce qu'on
  y met est lu à l'ouverture, en entier, avant le bouton qui a le focus.
  Les retours à la ligne du message deviennent des espaces
  (`gtk_alert.spoken()`), pour une seule phrase lue d'un trait.
- **Quand l'appeler** : dans le constructeur, une fois le titre posé et
  le message connu, après `Fit()`. GTK ne remet ni le rôle ni le nom
  quand le dialogue s'affiche ou se ré-affiche (mesuré).
- **Seulement sur un vrai `wx.Dialog`** : l'outil ne fait rien sur une
  autre fenêtre ou un faux objet. Donner à GTK une adresse qui n'est pas
  un widget le ferait planter.
- **Le focus garde son sens** : le message étant lu, le bouton par défaut
  peut rester Oui (ordre de GTK). Le repli « focus sur Non » n'a pas été
  nécessaire.
- **Ne proposer que des boutons utiles** : à la copie d'un fichier dans
  son propre dossier, Remplacer ne ferait rien (un fichier ne se remplace
  pas lui-même). Il n'est pas proposé. Le premier bouton proposé prend le
  focus et répond à Entrée. Au renommage (F2) : Garder les deux et
  Annuler seulement, sans la case « Pour tous ».
- **Message natif ou dialogue maison** : une question Oui / Non simple
  passe par `wx.MessageDialog` (rôle « alert » d'office, libellés par
  `SetYesNoLabels`). Un dialogue maison (touches O / N / A, plus de deux
  choix, case à cocher) reçoit `as_alert()`.
- **Après un dialogue sans effet** (Ignorer, Annuler), le curseur d'une
  liste revient sur la ligne où il était, jamais en haut : Orca la relit,
  et l'utilisateur sait où il en est.

### 4.4 Dialogue à onglets (Phase 8 étape 10d1)

Modèle : `ui/dialogs_preferences.py` (PreferencesDialog).

- `wx.Notebook` : GTK expose les onglets comme « onglets de page » ;
  Orca annonce leur nom sans travail de plus.
- Crochet de touches du dialogue : Ctrl+Tab / Ctrl+Shift+Tab →
  `SetSelection((sel ± 1) % n)` puis `book.SetFocus()` pour qu'Orca
  annonce l'onglet ; Gauche / Droite seulement si le focus est sur le
  Notebook ; tout le reste → `event.Skip()` (sinon Entrée et Échap
  cassent, § 4.1).
- Libellés créés juste avant leur champ (§ 3).

---

## 5. Ligne d'état : `wx.ListBox` à une ligne + `SetString`

`wx.TextCtrl(style=wx.TE_READONLY)` ne convient pas : `SetValue()`
n'émet aucun événement AT-SPI, Orca n'annonce rien sans déplacer le
focus. La ligne d'état est une `wx.ListBox` à une seule ligne, mise à
jour par `SetString(0, msg)` : `NAME_CHANGE` est émis aussitôt, Orca lit
le texte sans déplacement du focus. Quand elle a le focus, les flèches
sont absorbées par le KeyManager (`on_status_ctrl`).

```python
self._status_ctrl = wx.ListBox(panel, choices=["…"], style=wx.LB_SINGLE)

def _show_status(self, msg):
    self._status_ctrl.SetString(0, msg)
```

Une annonce faite pendant le défilement d'une liste la fait taire
(§ 1.4) : différer l'annonce, pas le curseur (§ Clôture de l'étape 25).

---

## 6. Barre de menus (Phase 9 étapes 1 à 3, 9, 12h2 ; paquet `menukeys`)

- **Éléments indisponibles : ne pas les désactiver.** GTK 3 ne
  sélectionne jamais au clavier un élément désactivé : Orca ne le lit
  pas, et un menu dont tous les éléments sont grisés ne prend même pas
  le clavier (Gauche / Droite et Échap retombaient sur la fenêtre).
  L'élément reste sensible, son libellé dit « (Indisponible) », et seul
  son `GtkAccelLabel` est grisé (`menukeys.gtk_menu.set_dimmed`,
  `enable(..., dimmed=)`) (Phase 9 étape 3f3).
- **Raccourci affiché sans être enregistré dans GTK** :
  `gtk_accel_label_set_accel` sur le `GtkAccelLabel` ; Orca le lit
  (« Enregistrer sous… Ctrl+Maj+S »), mais seul le clavier de la fenêtre
  déclenche la commande (un raccourci wx « \tCtrl+S » se déclencherait
  aussi par GTK, jusque dans les champs de saisie).
- GTK ouvre de lui-même, sans y entrer, le sous-menu de l'élément
  sélectionné : un Échap pris pour « remonter » doit vérifier qu'un
  élément du sous-menu est sélectionné.
- **Lettre partagée, menu déjà ouvert** : l'alternance de GTK sélectionne
  le titre suivant **sans entrer dans son menu** (Orca dit « Piste
  menu », Bas part dans la fenêtre). Le paquet calcule l'alternance et
  ouvre chaque menu comme par F10 (`gtk_widget_mnemonic_activate` sur le
  titre : premier élément sélectionné, le menu prend le clavier). Donner
  des lettres distinctes dans un même menu.
- **Action d'un élément différée** (150 ms, `MENU_DELAY_MS`) : le menu
  refermé, GTK rend le focus à la fenêtre ; une action qui change
  beaucoup de lignes aussitôt empêchait Orca de lire ce retour.
- **Le pointeur de la souris vole le mode barre** (12h2) : GTK suit le
  pointeur immobile dès que la barre est active (Droite bloquée sur un
  menu, Orca y lit un élément). `gtk_menu.ignore_pointer` (barre et
  chaque menu, `MenuKeys.pointer_blocked`) ; le symptôme dépend de la
  place du pointeur, invisible sous écran virtuel.
- Mode barre comme sous Windows (Phase 9 étape 9) : F10, Alt seul,
  Alt+lettre ou lettre sélectionnent le titre seul, sans élément ;
  Droite / Gauche changent de menu ; Bas ou Entrée vont au premier
  élément, Haut au dernier.
- **Lettres soulignées des éléments : réglage d'Orca** (trouvé par
  l'utilisateur, Phase 9 étape 28e1). Par défaut, Orca lit le raccourci
  d'un élément de menu (« Ctrl+X »), pas sa lettre soulignée, même quand
  la lettre marche. Pour qu'il la lise : préférences d'Orca (touche
  Orca+Espace), onglet « Synthèse vocale », cocher la case « Lire les
  raccourcis des objets ». Rien à faire dans l'appli : la lettre est déjà
  donnée à GTK par le libellé (« Co&uper avec silence »).

---

## 7. Focus entre fenêtres

### 7.1 Retour après une boîte d'une autre fenêtre (Phase 9 étape 1d1)

Une boîte modale ouverte par la fenêtre principale (Ouvrir, Enregistrer
sous, demande d'enregistrer de Quitter) depuis l'éditeur MIDI ou Songs :
à sa fermeture, GTK et le gestionnaire de fenêtres **réactivent la
fenêtre parente**, la principale — après le retour de la boîte. Un
`Raise()` immédiat de la fenêtre d'origine est aussitôt défait : le focus
clavier, et Orca, restent sur la principale.

Rendre la main **en différé** (`menu_bar._back_to`) :

```python
wx.CallLater(200, win.Raise)    # pas de SetFocus : GTK rend le focus du dernier champ
```

Plus sûr encore : ouvrir la boîte sur la fenêtre d'origine elle-même
(`parent=` : Insérer des mesures vides, Insérer un événement et Série de
contrôleurs depuis l'éditeur MIDI) ; le focus y revient de lui-même, et
les annonces vont sur sa ligne d'état (`status=`).

---

## 8. Clavier

- **Jamais Shift+pavé numérique** : avec le Verrouillage numérique,
  Maj + une touche du pavé la fait basculer vers sa fonction de
  navigation (2 → Bas, 8 → Haut, 1 → Fin…) avant même l'appli : wx reçoit
  Shift+Bas, pas Shift+2. Ctrl et Alt ne sont pas concernés.
- Entrée sur une liste : § 1.6. Ctrl+P (lecture) dans les dialogues :
  par un crochet sur chaque champ (§ 4.1).

---

## 9. Vérifier sans Orca, et tests

- **Lien libellé → champ** : `gtk_label_get_mnemonic_widget()` par
  ctypes sur `int(label.GetGtkWidget())` ; le résultat doit être
  `int(champ.GetGtkWidget())`. Jamais `GetHandle()`, qui rend
  l'identifiant X de la fenêtre : erreur de segmentation. Helper de test
  `_links(dialog)` (`tests/test_event_filter_channels.py`), utilisé pour
  les dialogues d'édition, Insérer un événement et la Série de
  contrôleurs.
- **Curseur d'une liste** : `cursor_row(listbox)` (`ui/gtk_listbox.py`).
  Pas de `wx.Yield()` dans les tests de listes : en pleine suite, il
  traite des événements d'autres fichiers et Python plante à la sortie ;
  le signal GTK est synchrone.
- **Rôle et nom ATK d'un dialogue** (27c2) : `gtk_alert.role(dialog)` et
  `gtk_alert.name(dialog)`. Par ctypes : `gtk_widget_get_toplevel`, puis
  `gtk_widget_get_accessible`, puis `atk_object_get_role` +
  `atk_role_get_name`, et `atk_object_get_name`. Un `wx.Dialog` sans rien
  rend « frame » ; un message natif, « alert ». Tests :
  `tests/test_message_dialogs.py`, par le vrai chemin (Quitter, Nouveau
  projet, Ouvrir un projet : `ShowModal` remplacé, qui note rôle et nom).
- **Ordre des boutons** (27c1) : l'ordre des enfants
  (`dialog.GetChildren()`) est l'ordre de Tab de wx ; les positions
  (`GetPosition().x`) donnent l'ordre à l'écran. Tests :
  `tests/test_buttons_order.py`.
- **Focus à l'ouverture** : `Show()`, `wx.Yield()`, puis
  `wx.Window.FindFocus()` ; `Hide()` ensuite. Le bouton par défaut :
  `GetDefaultItem()`.
- `"__WXGTK__" in wx.PlatformInfo` pour sauter un test propre à GTK
  (`wx.PlatformInfo` est un tuple : pas `"gtk" in`).
- Tests qui envoient de vraies touches à un SpinCtrl : `gtk_spin.install()`
  puis `uninstall()` (la feuille de style vaut pour tout l'écran).
- Jamais de vraie boîte de message dans un test : `wx.MessageBox`
  remplacé par un faux (une boîte ouverte bloque la suite, même pendant
  les mutations).
- Délais (`wx.CallLater`) remplacés par un faux qui note délai et
  fonction, lancée à la main (`FakeCall`) ; dans un dialogue,
  `EndModal` se remplace sur l'objet ou la classe selon le cas.
