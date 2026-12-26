=== Aide clavier — GroovyboxIt ===

--- Projet ---
Ctrl+N           Nouveau projet (noname_NNN.gvp, demande si modifié)
Ctrl+O           Ouvrir un projet (.gvp, .json ou tout fichier)
Ctrl+S           Enregistrer le projet
Ctrl+Shift+S     Enregistrer le projet sous... ; case « Créer un nouveau dossier pour
                 ce projet » (cochée par défaut : MonProjet/MonProjet.gvp) ; champ
                 « Chemin des fichiers audios » (défaut : Audios dans le dossier du
                 projet) et « Parcourir… » ; les prises audio y suivent, au nom du projet
Ctrl+Z           Annuler (une prise d'enregistrement s'annule d'un bloc) ; bip s'il
                 n'y a rien à annuler
Shift+Z          Refaire ; bip s'il n'y a rien à refaire
Ctrl+Shift+Z     Afficher l'historique des annulations (bip s'il est vide)
Alt+F4           Quitter (demande d'enregistrer si le projet est modifié) ; dans
                 l'éditeur MIDI et Songs, Alt+F4 ferme cette fenêtre seulement
                 (menu Fichier → Quitter : toute l'appli)
Note: Ctrl+N, Ctrl+O, Ctrl+S, Ctrl+Shift+S et le menu Fichier marchent aussi
      depuis l'éditeur MIDI et Songs ; la fenêtre d'origine reprend le focus
Alt+Shift+P      Préférences (depuis toutes les fenêtres) : onglets Général, Matériel
                 (pilote audio ; entrées et sorties audio et MIDI à cocher, Espace ;
                 sortie principale ; Tester : La 440 Hz / A4 d'une seconde, niveau
                 d'une entrée audio, prochaine note d'une entrée MIDI ; Détecter ;
                 Résultat du test), Audio, Midi, Traitement (fusion des clips, Inverser
                 chaque clip séparément, Normaliser avec un seul gain, format des
                 fichiers traités, raideur des fondus), Projet, Raccourcis, Divers ;
                 focus sur l'onglet :
                 Gauche / Droite = onglet voisin ; Ctrl+Tab / Ctrl+Shift+Tab =
                 onglet suivant / précédent depuis n'importe quel champ ;
                 Appliquer, Annuler, Ok (réglages écrits dans
                 ~/.config/groovyboxit/preferences.json)

--- Pattern ---
Ctrl+W           Enregistrer le pattern courant
Ctrl+Shift+W     Dupliquer le pattern courant vers un autre slot
Alt+Shift+E      Exporter en fichier MIDI (.mid), dossier EXPORTS : choix d'abord,
                 « Pattern courant » ou « Song courant » (dernier choix gardé)
Alt+Shift+W      Exporter en audio (.wav) : un dialogue, puis le nom du fichier.
                 Dialogue : Source (Pattern courant, Song courant, Sélection,
                 Boucle — les points de boucle du pattern, un passage, sans
                 rien régler ; boucle active sans points : le pattern entier ;
                 bip « Aucune boucle posée » si la boucle est désactivée et
                 sans points —,
                 Presse-papier ; ouvert sur la dernière utilisée) ;
                 « Exporter les pistes sélectionnées » (sinon toutes les pistes ;
                 pistes sélectionnées ou piste courante, appliquées à chaque pattern
                 d'un song ; grisée pour le presse-papier) ; « Tenir compte des
                 Mutes », « Tenir compte des Solos » (cochées : on exporte ce qu'on
                 entend ; décochées : pistes muettes ou hors solo exportées quand
                 même) ; Début et Fin de la sélection (mesure:temps:pas,
                 préremplis par les limiteurs, source Sélection seulement) ; fin
                 (boucle exacte ou + résonance) ; format 16, 24 ou 32 bits
                 flottant ; sortie : mix, pistes séparées ou mix + pistes, les
                 pistes dans un sous-dossier du nom du fichier (pistes
                 séparées seules : on donne le nom du dossier) ; « Pistes
                 séparées via le Master » (cochée par défaut, active avec les
                 pistes séparées) : chaque piste passe seule par la chaîne
                 d'effets du Master, comme dans Reaper ; décochée : pistes
                 sans elle (le mix passe toujours par la chaîne Master) ; Normaliser :
                 mesure Crête, RMS ou LUFS-I, niveau visé de -24 à 0 dB ; limiteur
                 à -0,3 dBFS toujours actif. Choix gardés pour la session.
                 Presse-papier = celui des pistes (éditeur MIDI : celui des notes)
Alt+Shift+I      Importer un fichier MIDI (.mid) dans le pattern courant (le remplace) ;
                 après le fichier, choix « Banque GM » ou « Rack 16 canaux » (dernier
                 choix gardé)
Ctrl+Shift+E     Insérer un événement sur la piste MIDI courante (aussi Insertion >
                 Insérer un événement…, fenêtre principale et éditeur MIDI) :
                 type d'événement (note, contrôleur CC, Pitch Bend, Program
                 Change), puis les champs du type, le canal et la position
                 (position courante proposée) ; un seul Undo
Alt+Shift+T      Tempos du pattern : insérer, modifier, supprimer, Tap Tempo, Click
                 (dialogue Tempo ; Entrée ou Espace sur « Tap Tempo » = une frappe)
< / >            Pattern précédent / suivant, quel que soit le focus (> = Shift+<) ;
                 bip si l'on est déjà au premier / au dernier
Ctrl+< / Ctrl+>  Premier pattern / dernier pattern utilisé (non vide) ; bip si l'on
                 y est déjà (aussi Pattern > Changer de pattern)
Ctrl+H           Doubler le pattern (duplique les mesures existantes)
Shift+H          Diviser le pattern par deux (garde la première moitié)
                 (Ctrl+F et Shift+F avant les effets en temps réel)

--- Quantisation ---
Menu Traitement > Midi > Générer un motif sur une ligne…
                 Choisir la ligne et la quantisation, et générer le motif
Ctrl+E           Appliquer la quantisation à la ligne courante
Shift+E          Décocher toute la ligne courante
Ctrl+Q           Quantiser le pattern depuis la grille courante (résolution déduite de la grille)
Shift+Q          Quantiser le pattern avec les derniers paramètres mémorisés (sans dialog)
Ctrl+Shift+Q     Choisir la quantisation et l'appliquer au pattern
                 Toutes les notes (grille, kit, synthé) sont quantisées de la même
                 façon, avec leur vélocité. « Enlever les doublons » (cochée par
                 défaut) : parmi les notes de même hauteur au même temps, la dernière
                 jouée reste. « Quantiser la vélocité » : toutes les notes prennent la
                 vélocité choisie dans la liste (100 par défaut)
Alt+Shift+Q      Quantisation à l'enregistrement (fenêtre principale, éditeur MIDI) :
                 case « Quantiser à l'enregistrement » (cochée par défaut), résolution
                 (Quantisation courante, Grille courante ou une valeur), force,
                 swing, fenêtre, direction, « Enlever les doublons » (cochée par défaut : la
                 nouvelle frappe remplace la note de même hauteur au même temps),
                 « Quantiser la vélocité » ; Ok mémorise, sans toucher aux notes
Overdub (R)      Sans « Enlever les doublons » à l'enregistrement (Alt+Shift+Q),
                 toutes les frappes sont gardées, même au même temps ; la
                 quantisation (Ctrl+Shift+Q) les enlève ensuite

--- Lecture ---
Espace / P       Play / Pause pattern (reprend depuis la position pausée)
Ctrl+Space       Aller au début et lancer la lecture immédiatement (Goto Start + Play)
                 Fonctionne aussi depuis l'éditeur MIDI et la fenêtre Songs
V                Stop All (sons + pattern + Rec + Erase + réinitialise la position)
C                Toggle métronome (click) ; voir aussi les clics des Options de
                 l'enregistrement (Ctrl+Shift+R)
Q                Activer / désactiver le mode Note Repeat
g                Transport : Aller au début du pattern (Goto Start)
Shift+G          Transport : Aller à la fin du pattern (Goto End)
l                Boucle On / Off (le pattern redémarre ou s'arrête en fin de cycle)
Ctrl+L           Poser le point de début de boucle à la position courante du playhead
Shift+L          Poser le point de fin de boucle à la position courante du playhead ;
                 la fin est EXCLUE, comme dans Sonar : quatre mesures vont de 1:1:1
                 à 5:1:1 (refusée au début de boucle ou avant)
Ctrl+Shift+L     Ouvrir le dialog de points de boucle (début, fin exclue — « Fin du
                 pattern » = la mesure suivante —, répétitions)
Alt+L            Réinitialiser les points de boucle (début et fin) à la longueur du pattern
Alt+Shift+F      Ouvrir l'éditeur MIDI (si besoin) puis le dialog de filtre d'événements
                 (Ctrl+Shift+F avant les effets en temps réel)
PageDown         Transport : +1 mesure
PageUp           Transport : −1 mesure
Ctrl+PageDown    Transport : +1 battement
Ctrl+PageUp      Transport : −1 battement
Shift+PageDown   Transport : +1 tick (pas)
Shift+PageUp     Transport : −1 tick (pas)
w                Transport : +1 seconde
b                Transport : −1 seconde
U                Afficher l'état du player et la position (Lecture|Pause|Arrêt, Pos: bar:beat:tick / total)
Ctrl+G           Aller à une position : boîte de dialogue, le champ bar:beat:tick
                 en premier (taper la position, puis Entrée), puis Unité et
                 Valeur ; la position est annoncée ; au-delà de la fin du
                 pattern permis (pour y coller)
Ctrl+Shift+G     Ouvrir la boîte de grille (résolution de navigation et quantisation)
Ctrl+F12         Panic : arrêt immédiat de tous les sons + Reset All Controllers
                 (Shift+F12, Ctrl+Shift+F12 : périphériques MIDI, voir --- MIDI ---)
                 (rarement utile : les Mute / Solo et les changements de son
                 coupent déjà les notes, et une note tenue au contrôleur
                 s'arrête toujours au relâchement)

--- Mute / Solo (Pads — focus grille) ---
X                Bascule le Mute du Pad courant
Shift+X          Démuter tous les Pads
S                Bascule le Solo du Pad courant
Shift+S          Désolo tous les Pads

--- Mute / Solo (Pistes — focus liste des pistes) ---
X                Bascule le Mute de la Piste sélectionnée
Shift+X          Démuter toutes les Pistes
S                Bascule le Solo de la Piste sélectionnée
Shift+S          Désolo toutes les Pistes
                 (menu Piste : les mêmes, sur la piste courante, quel que soit le focus)
F3               Mute exclusif On / Off (fenêtre principale, quel que soit le focus)
F4               Solo exclusif On / Off (fenêtre principale, quel que soit le focus)
F5               Réinitialiser tous les Mute et Solo de piste
F8               Monitoring de l'entrée audio On / Off (voir « Enregistrement »)
                 Chaque Mute / Solo de piste coupe d'abord toutes les notes en cours
                 (pédale relâchée ; Pitch Bend et modulation gardés) ; détails des
                 modes exclusifs dans « Pistes »

--- Volume / Pan par Pad ---
Alt+↓            Volume du Pad courant +5 (Bas augmente, comme les champs)
Alt+↑            Volume du Pad courant -5
Alt+←            Pan du Pad courant -10 (vers la gauche)
Alt+→            Pan du Pad courant +10 (vers la droite)
Shift+Retour arrière  Volume du Pad courant à 100 et Pan à 0 (hors de la liste
                      des pistes)

--- Enregistrement (mode R) ---
Ctrl+Shift+R     Options de l'enregistrement (aussi depuis l'éditeur MIDI et la
                 fenêtre Songs) : Mode (Overdub, Remplacer, Remplacer puis Overdub
                 (MPC)), Clic pendant la lecture, Décompte pendant la lecture
                 (Espace, Ctrl+Espace), Clic pendant l'enregistrement, Décompte
                 pendant l'enregistrement (Ctrl+R) ; décomptes : aucun, 1, 2, 4
                 ou 8 mesures ; Monitoring de l'entrée (F8). Gardées dans le
                 projet ; Ctrl+Z annule un changement. Espace pendant un
                 décompte l'annule.
F8               Monitoring de l'entrée audio On / Off (fenêtre principale) :
                 l'entrée de la piste audio courante s'entend à l'arrêt, en
                 lecture et pendant une prise, au volume et au pan de la piste ;
                 avec un micro et des haut-parleurs, attention au Larsen : F8
                 le coupe tout de suite
                 Mode MPC « Remplacer puis Overdub » : en boucle, le premier
                 passage remplace (la piste se tait), les suivants s'ajoutent
                 (annoncé « Rec (MPC) : Overdub ») ; MIDI et audio ; sans
                 boucle, comme Remplacer
R                Démarrer l'enregistrement dans le mode des Options (Overdub par
                 défaut ; démarre aussi la lecture)
R (2e appui)     Arrêter l'enregistrement (lecture continue)
Shift+R          Enregistrement en Remplacement : les notes existantes de la piste
                 sont effacées au fil du playback, sans être jouées (la piste se
                 tait), remplacées par les nouvelles frappes
Shift+R (2e)     Arrêter le mode Remplacement
Ctrl+R           Count-In : le décompte des Options (1 mesure par défaut), puis
                 Rec+Play démarre dans le mode des Options
NumPad 1-8       Jouer + enregistrer le pad dans le pattern
NumPad 9         Rejouer + enregistrer le dernier pad
Note: en mode Note Repeat actif, les répétitions sont aussi enregistrées
Note: R, Shift+R, Ctrl+R et E ouvrent une prise : Ctrl+Z l'annule d'un bloc ;
      une prise où rien n'a changé ne laisse pas d'annulation. Effacer sans
      rien jouer (Remplacement, Erase) compte comme une modification.
Note: sur une piste audio (Type de piste « Audio »), R, Shift+R et Ctrl+R
      enregistrent une prise audio sur l'entrée de la piste (vide : première
      entrée cochée dans l'onglet Matériel des Préférences, sinon l'entrée par
      défaut). Projet encore sans nom : son nom est demandé d'abord. La prise
      est un fichier WAV 24 bits dans le dossier des prises, posée à la
      position entendue (latence de sortie + « Compensation de latence en ms »
      de l'onglet Audio). Sans boucle, le pattern gagne une mesure à chaque fin
      atteinte. Ctrl+Z retire la prise (le fichier reste sur le disque).
      En boucle : R (Overdub) pose chaque passage comme un clip, joué dès le
      passage suivant et superposé aux précédents ; Shift+R (Remplacer) fait
      taire la piste dans la plage enregistrée et ne garde que le dernier
      passage (au Stop, la fin non enregistrée revient).
Note: une prise qui n'enregistre que du bruit (par exemple avec un casque
      branché sur une prise jack combinée) : cocher l'entrée « pipewire » ou
      « default » dans l'onglet Matériel des Préférences (Alt+Shift+P) ; ces
      entrées suivent l'entrée choisie par le système, une entrée matérielle
      ALSA (hw:) ne la suit pas.

--- Effacement en temps réel (mode E) ---
E                Activer / désactiver le mode Erase (désactive Rec si actif)
NumPad 1-8       Effacer l'événement le plus proche du temps d'appui
NumPad 9         Effacer l'événement le plus proche sur le dernier pad
V / NumPad 0     Sortir du mode Erase

--- Note Repeat (mode Q actif) ---
NumPad 1-8       Jouer le pad + lancer le repeat (re-presser pour stopper) ;
                 en mode Pad sur un instrument qui joue des notes, la note du
                 pad ; en mode Clavier, la note du clavier (synthé, ou Kit
                 transposé : dernier pad joué), aussi au contrôleur MIDI
1-8 (clavier)   Choisir le taux binaire : 1/1, 1/2, 1/4, 1/8, 1/16, 1/32, 1/64, 1/128
9 (clavier)      Basculer binaire ↔ ternaire
1-6 (ternaire)   Choisir le taux ternaire : 1/3, 1/6, 1/12, 1/24, 1/48, 1/96
Note: les taux sont des fractions de mesure (1/16 = double croche, quel que
      soit le nombre de pas). Les touches 1 à 9 sont sans effet sur le taux
      quand le focus est sur la liste des patterns ou de quantisation.

--- BPM / Volume Global / Pan Global ---
H                Tap Tempo : frapper au rythme pour définir le BPM (aussi Transport >
                 Métronome, avec Click, BPM +5 et BPM −5)
                 (4 frappes minimum = 1 mesure ; pause > 2 s repart de zéro)
( ou 5           BPM +5
)                BPM -5
                 Champ BPM, ( et ) : annulables (Ctrl+Z ; des pas rapprochés
                 de moins d'une seconde ne font qu'une entrée)
                 Champ BPM, H, ( et ) : tous les tempos du pattern changent
                 dans la même proportion ; le champ affiche le tempo en
                 vigueur à la position (et le suit pendant la lecture)
+                Volume +1
- ou 6           Volume -1
Ctrl++           Traitement audio +3 dB des clips visés (Traitement > Audio ;
                 aussi Ctrl+= ; pas le « + » du pavé, qui reste aux pads)
Ctrl+- ou Ctrl+6 Traitement audio −3 dB des clips visés (pas le « - » du pavé)
Shift+N          Traitement audio : Normaliser… (crête visée en dBFS)
Ctrl+↓           Volume Global +1 (0..200)
Ctrl+↑           Volume Global -1 (0..200)
                 (Bas augmente, Haut diminue, comme dans les champs)
                 100 = volume normal ; au-dessus, le mix est amplifié
                 (200 = +6 dB) et le limiteur d'écoute empêche la saturation ;
                 l'annonce donne le gain : « Volume Global: 150 (+3,5 dB) »
Ctrl+→           Pan Global +1 (-100..+100)
Ctrl+←           Pan Global -1 (-100..+100)
                 Le pan global est la balance du mix entier, comme le pan de
                 la piste Master de Reaper : il atténue un côté de tout ce
                 qui sort (après la chaîne Master), sans déplacer chaque
                 piste ; bips et métronome hors de la balance
Ctrl+Retour arrière   Volume et Pan Global aux valeurs des Préférences
                 (Retour arrière garde son rôle dans les champs BPM, Vol:, Pan:
                 et ceux des pads)
Champs BPM, Vol:, Pan: (et Vol / Pan des pads) : voir « Champs numériques »
                 ci-dessous ; → / ← dans le champ Pan: : +1 / −1 ; hors des
                 champs, PageUp / PageDown et Début / Fin gardent la
                 navigation dans le pattern, et avec Ctrl ou Maj aussi dans
                 les champs

--- Champs numériques (toutes les fenêtres et tous les dialogues) ---
↓ / ↑            +1 / −1 (un pas) : Bas augmente, Haut diminue, comme dans
                 une liste (Bas = suivant)
PageDown / PageUp   +10 / −10 (dix pas)
Début / Fin      borne inférieure / supérieure du champ

--- Grille (navigation) ---
Flèches          Déplacer le curseur
Entrée           Cocher / décocher la cellule + jouer la ligne courante
                 La grille joue l'instrument de la piste courante, comme la
                 lecture (synthé, banque, SFZ, kit), même si la piste est muette
Shift+Entrée     Décocher la cellule + jouer la ligne courante
Tab / Shift+Tab  Passer au widget suivant / précédent

--- NumPad ---
NumPad 1-8       Jouer pad 1-8 (ou 9-16 selon ShiftPad)
NumPad 9         Rejouer le dernier pad
NumPad Entrée    Jouer le pad courant (depuis n'importe quel widget)
NumPad 0         Stop All
NumPad +         ShiftPad vers pads 9-16
NumPad -         ShiftPad vers pads 1-8

--- Mode Keyboard (Ctrl+2 pour activer, Ctrl+1 pour revenir en Pad) ---
Ctrl+1           Passer en mode Pad
Ctrl+2           Passer en mode Keyboard
                 Mode choisi d'office en arrivant sur un slot : Clavier sur
                 une banque ou un Synth SFZ, Pad sur un kit (annonce
                 « — Mode Clavier » / « — Mode Pad ») ; Ctrl+1 / Ctrl+2 est
                 gardé tant qu'on reste sur le même slot
Alt+X            Ouvrir l'explorateur (Projects, Preset, Kit, Patch, Sound, Banque :
                 fichier SF2/SF3 et emplacement 1 à 4 du slot courant ; SFZ :
                 slot Synth SFZ, voir ci-dessous ; Media : insérer un media,
                 voir ci-dessous)

  -- Insérer un media (Insertion > Insérer un media…, ou Alt+X puis Media) --
                 Fichiers audio (WAV, FLAC, OGG, MP3, AIFF…) ou MIDI insérés à
                 la position courante (lecture arrêtée d'abord) ; un seul
                 Ctrl+Z annule tout ; ensuite, la position est à la fin du
                 media (comme Reaper : plusieurs medias à la suite sans se
                 replacer), annoncée ; Ctrl+Z la ramène au point
                 d'insertion, Shift+Z à la fin du media. Le navigateur s'ouvre dans le dernier
                 dossier de la session :
  Entrée         Sur un dossier : l'ouvre ; sur un media : insertion sur la
                 piste courante (media d'un autre type que la piste : sur de
                 nouvelles pistes après elle)
  Retour arrière Dossier parent
  Shift+Espace   Sélectionner / désélectionner la ligne (dossier ou fichier,
                 « * » devant) ; Ctrl+A : tout ; Ctrl+Shift+A : rien ; seuls
                 les medias sélectionnés sont insérés (sinon celui du curseur)
  Alt+I          Bouton Insérer : sur de nouvelles pistes après la piste
                 courante (audio : une piste ; MIDI : une par piste du fichier)
  Alt+U          Case « Un media par piste » : cochée, chaque media sur sa
                 piste, tous à la position ; décochée, bout à bout sur une
                 même piste (une chaîne par type)
  Alt+O          Bouton Ok : comme Entrée
  Shift+Bas/Haut Sélection : la 1re frappe, ou un changement de sens, agit
                 sur la ligne du curseur sans bouger (la sélectionne, ou la
                 désélectionne si elle l'était) ; dans le même sens, le
                 curseur avance et fait de même sur chaque ligne atteinte
                 (sans bip ; Shift+Espace garde le sien)
  Lettre, chiffre  Recherche dans la liste : ligne suivante qui commence par
                 ce caractère (sans casse) ; frappé vite (moins d'une
                 seconde), allonge le début cherché ; rien : bip
  F5             Relire la liste (« Liste relue : N élément(s) »)
  Alt+R          Trier par : Nom, Taille, Date, Extension, en ordre croissant
                 ou décroissant ; dossiers toujours en tête ; par Taille,
                 taille totale des dossiers et taille affichée sur chaque
                 ligne (« Drums/ (5,2 Go) »)
  Alt+N          Nom du fichier : Entrée y va. Nom d'un dossier, « .. » ou
                 chemin (« / », « ~ », relatif au dossier courant) : l'ouvre ;
                 nom ou début de nom d'un fichier : curseur dessus ; motif
                 avec * ? [ ] (comme « *.wav ») : sélectionne les lignes
                 qui correspondent ; trouvé : retour à la liste ; rien :
                 bip, « Aucun fichier : … »
  Pré-écoute (par la sortie de l'appli ; fichiers MIDI joués par la
  soundfont GM des Préférences), depuis tous les champs :
  Espace         Lecture / Pause du media au curseur (liste, Trier par,
                 Type de fichiers, ligne d'état ; ailleurs : Ctrl+Espace)
  Ctrl+Espace    Lecture depuis le début
  Ctrl+P         Lecture / Arrêt (l'arrêt ramène au début)
                 Sur un dossier ou un fichier non media, Espace et Ctrl+P
                 agissent sur le media qui joue (pour couper le son et mieux
                 entendre le lecteur d'écran)
  Droite/Gauche  Avancer / reculer de 1 s ; avec Ctrl : 5 s (pas dans la
                 ligne d'état)
  < / >          Media précédent / suivant (parmi les sélectionnés, sinon
                 parmi les medias de la liste)
  ( / )          Tempo d'un fichier MIDI : +5 / −5 BPM
  Ctrl+B         Case « Lecture automatique » : dans l'état retenu (lecture
                 ou pause), le media atteint par le curseur est joué
  Ctrl+L         Case « Boucler »
  Alt+V          Volume de la pré-écoute (−40 à +12 dB)
  Alt+E          Ligne « État : » (« Play: 0:05 / 0:11 », ou le résultat de
                 la dernière commande de fichiers)
                 Lecture automatique, Boucler, Volume, Trier par et Type de
                 fichiers sont gardés d'une fois à l'autre ; la lecture du
                 pattern est arrêtée à l'ouverture
  Commandes de fichiers, sur la liste (sélection, sinon la ligne du
  curseur, dossiers compris) :
  Ctrl+C / Ctrl+X  Copier / couper ; Ctrl+V : coller dans le dossier
                 courant ; nom déjà pris : dialogue Nom déjà pris, message
                 lu par Orca — Remplacer (Fusionner pour un dossier),
                 Garder les deux (copie « voix_2.wav »), Ignorer, Annuler,
                 case « Pour tous les suivants » ; copie dans le même
                 dossier : demandée aussi, sans Remplacer
  Suppr          Mettre à la corbeille (confirmation, Oui par défaut ; disque
                 sans corbeille, comme /tmp : refusé)
  Shift+Suppr    Supprimer définitivement (confirmation, Non par défaut)
  F2             Renommer (vide ou avec « / » : refusé ; nom déjà pris :
                 dialogue Nom déjà pris, Garder les deux — nom
                 « voix_2.wav » — ou Annuler)
  Alt+T          Type de fichiers : Medias, Audio, puis chaque format audio
                 (AIFF, FLAC, MP3, OGG, WAV, avec leurs extensions), MIDI,
                 Tous les fichiers (*.*). MP3 lu par libsndfile 1.1.0 et plus
                 (proposé seulement si la version installée le lit) ; un
                 fichier qu'elle ne lit pas (M4A, AAC, WMA…) est refusé,
                 « fichier illisible »
                 Fichier audio : copié en WAV dans le dossier des fichiers
                 audios du projet (Audios). Fichier MIDI : un dialogue résume
                 le fichier, case « Insérer aussi le tempo du fichier » (sur
                 la durée du media, puis le tempo d'origine) ; sur la piste
                 courante, son canal, volume et pan du fichier ignorés. Le
                 pattern s'allonge jusqu'à la fin du media. Refus : ligne
                 Master, enregistrement, piste courante gelée, trop de pistes

  -- Insérer des mesures vides (Insertion > Insérer des mesures vides…) --
                 Comme « Insert Time/Measures » de Sonar : sur les pistes
                 sélectionnées (sinon la piste courante), tout ce qui est au
                 point d'insertion ou après est décalé vers la droite ; une
                 note qui traverse le point est raccourcie jusqu'à lui, un
                 clip audio est coupé en deux ; la place libérée reste
                 silencieuse ; le pattern s'allonge en mesures entières ; un
                 seul Ctrl+Z annule tout. Aussi depuis l'éditeur MIDI
                 (menu Insertion) : sur la piste de l'éditeur seule, annonce
                 dans l'éditeur. Dialogue, dans l'ordre de Tab :
  Alt+P          Position d'insertion : Position courante, Début / Fin du
                 pattern, Limiteur gauche / droit, Début / Fin de boucle,
                 Personnalisé
  Alt+I          Position (bar:beat:tick) : à taper (« 3 », « 3:2 »,
                 « 3:2:1 ») ; la liste passe sur Personnalisé
  Alt+N          Nombre : 1, 2, 3, 4, 6, 8, 12, 16, 24, 32, Personnalisé
  Alt+M          Nombre à insérer : un entier de 1 ou plus
  Alt+U          Unités : Mesures, Battements, Ticks (pas de la grille),
                 Secondes, Frames (30 par seconde) ; Secondes et Frames
                 sont arrondies au tick, au tempo du point d'insertion
  Alt+É          Case « Événements des pistes » (cochée)
  Alt+B          Case « Décaler la boucle et les limiteurs » (décochée)
  Alt+T          Case « Décaler les tempos » (décochée)
  Entrée         Ok (aussi depuis une liste) ; Échap : Annuler ; Ctrl+P :
                 lecture. Refus : ligne Master, enregistrement, piste gelée,
                 plus de 999 mesures, rien de coché

  -- Série de contrôleurs (Insertion > Série de contrôleurs…) --
                 Comme « Insert Series of Controllers » de Sonar : une suite
                 de valeurs qui va de la valeur de départ à celle d'arrivée
                 entre le début et la fin (fondu au CC 7, panoramique au
                 CC 10, glissé de Pitch Bend, changements d'instrument).
                 Sur les pistes sélectionnées (sinon la piste courante),
                 pistes audio laissées de côté ; les événements du même
                 type et même contrôleur entre le début et la fin sont
                 remplacés (Program Change et CC 0 / 32 : du même canal
                 seulement) ; un seul Ctrl+Z annule tout. Aussi
                 depuis l'éditeur MIDI (menu Insertion) : sur la piste de
                 l'éditeur seule (visible en Tous les événements, Ctrl+2).
                 Dialogue, dans l'ordre de Tab :
  Type           Contrôleur (CC), Pitch Bend, Program Change
  Contrôleur     Numéro et nom du contrôleur, « 7 - Channel Volume » (grisé
                 pour le Pitch Bend et le Program Change)
  Canal          Canal de chaque piste (défaut : chaque piste sélectionnée
                 garde le sien), puis Canal 1 à 16 (le même pour toutes).
                 Les CC et le Pitch Bend sonnent toujours sur le canal de
                 la piste ; le canal compte pour le Program Change et les
                 CC 0 / 32 d'une piste Banque (la piste passe sur ce canal)
  Valeur de départ, Valeur d'arrivée   0 à 127 (Contrôleur, Program
                 Change), −8192 à 8191 (Pitch Bend) ; départ plus haut que
                 l'arrivée : série décroissante (fondu de sortie)
  Palier         Écart de valeur entre deux événements (défaut 1) : de 0 à
                 127 au palier 10, 0, 10, 20… 120, puis 127 à la fin
  Début, Fin     Position courante, Fin de la mesure courante, Début / Fin
                 du pattern, Limiteur gauche / droit, Début / Fin de
                 boucle, Personnalisé ; par défaut les limiteurs, sinon de
                 la position courante à la fin de sa mesure ; chacun suivi
                 de son champ (bar:beat:tick) à taper
  Courbe         Linéaire, Exponentielle (lente puis rapide), Logarithmique
                 (rapide puis lente)
  Entrée         Ok (aussi depuis une liste) ; Échap : Annuler ; Ctrl+P :
                 lecture. Réglages gardés pour la session, par type.
                 Première valeur exactement au début, dernière exactement à
                 la fin, au plus un événement par tick (480 par noire).
                 Program Change : une note qui sonne est coupée à chaque
                 changement ; sur un Synth SFZ chaque changement charge un
                 fichier (trous possibles si la série est serrée) ; une
                 série qui part de 1:1:1 remplace l'instrument de l'entête
                 de la piste. Refus : ligne Master, enregistrement, piste
                 gelée, piste audio seule, fin avant le début (le dialogue
                 reste ouvert)

  -- Slot Synth SFZ (Alt+X, élément SFZ) --
  Liste          Sources du dossier des instruments SFZ (clé sfz_dir de
                 config.json, par défaut /home/com/groovybox/media/sfz) :
                 banque Sforzando (.bank.xml), banque SFZ, dossier de
                 programmes (« 001-Piano » = programme 1), fichier .sfz seul ;
                 chaque ligne commence par son chemin (taper les premières
                 lettres pour y aller) ; Entrée ou double-clic = Ok
  Gain du slot   −24 à +12 dB : baisser une source trop forte (saturation)
  Fichier…       Choisir une source ailleurs (.sfz, .bank.xml, .sfzbank.json)
  Dossier…       Choisir un dossier de programmes ailleurs
  Nouvelle banque SFZ…   Composer sa propre banque (fichier .sfzbank.json),
                 par exemple des pianos de plusieurs bibliothèques
  Modifier la banque…    Modifier la banque SFZ sélectionnée dans la liste

  -- Composer une banque SFZ --
  Nom            Nom de la banque
  Programmes     Liste « numéro - nom — fichier » :
                 Suppr      retirer le programme
                 F2         renommer le programme
                 Alt+Haut / Alt+Bas   monter / descendre (échange le numéro
                            avec le programme voisin)
  Numéro         Numéro du programme sélectionné (0 à 127) ; un numéro déjà
                 pris est échangé avec l'autre programme
  Disponibles    Fichiers SFZ du dossier des instruments : Entrée ou
                 double-clic (ou Ajouter) ajoute au numéro libre suivant
  Parcourir…     Ajouter un fichier SFZ d'ailleurs
  Enregistrer    Choisir le fichier (proposé dans le dossier des instruments)
                 la première fois ; la banque est ensuite sélectionnée
                 Ok : le slot devient un Synth SFZ (Undo « SFZ slot NN ») ;
                 Ctrl+T pour l'assigner à la piste ; le Program Change de la
                 piste choisit le programme (comme une banque)

  -- Slot SYNTH (instrument mélodique) --
  NumPad 1-8     Jouer les 8 premières notes de la gamme courante ; au
                 départ NumPad 1 = do 2 (note 36), comme la touche la plus
                 grave du contrôleur MIDI
  NumPad 9       Rejouer la dernière note MIDI jouée
  NumPad +       Octave suivante (bloquant à C7) : le contrôleur MIDI suit
  NumPad -       Octave précédente (bloquant à C0) : le contrôleur MIDI suit
  NumPad /       Gamme précédente (bloquant en début de liste)
  NumPad *       Gamme suivante (bloquant en fin de liste)

  -- Slot KIT (batterie pitchée, style Maschine+) --
  NumPad 1-8     Pitcher le dernier pad joué (ou pad courant) sur les 8 notes
                 de la gamme ; root C4 = pitch original du son
  NumPad 9       Rejouer la dernière note MIDI pitchée
  NumPad +/-     Décaler l'octave (et donc la plage de pitch)
  NumPad / *     Changer de gamme

--- Patterns (focus liste des patterns) ---
Alt+Entrée       Ouvrir les propriétés du pattern sélectionné : nom, début, longueur,
                 tempo (tous les tempos en proportion), signature (temps par mesure,
                 valeur du temps), résolution, boucle, mode Rack 16 canaux (le canal
                 N d'une piste joue le slot N), action ; tempo et signature
                 s'entendent en direct, Annuler les rétablit
Double-clic      Ouvrir les propriétés du pattern (liste des patterns)
Ctrl+P           Lecture / Pause (depuis la boite de dialogue des propriétés)

--- Slots (liste des slots) ---
Haut / Bas       Parcourir les slots : nom annoncé, rien n'est chargé (la batterie
                 et le son du clavier restent ceux de la piste courante)
Entrée           Assigner le slot sélectionné à la piste courante et le charger
Double-clic      Assigner le slot sélectionné à la piste courante (≡ Ctrl+T)
Alt+X            Explorateur : charger un kit, un patch ou une banque dans le slot
                 sélectionné (sons chargés si c'est le slot de la piste courante)

--- Pistes (focus liste des pistes) ---
Ctrl+T / Entrée  Assigner le slot sélectionné dans la liste des slots à la piste
                 courante (un kit met la piste sur le canal MIDI 10 ; un autre slot
                 la ramène à son canal par défaut), avec Undo « Piste N → Slot_NN » ;
                 en mode Rack 16 canaux : passer la piste au canal du slot
                 (Undo « Piste N → canal M ») ; les notes de la piste sont
                 coupées avant
Ctrl+Entrée      Ouvrir la boîte de sélection de pistes + plage temporelle (bar:beat:tick)
Ctrl+Shift+T     Ajout de pistes, quel que soit le focus (menu Piste > Ajouter des
                 pistes…) : liste du type (« Piste MIDI », « Piste audio »), liste
                 du nombre (« 1 piste » à « 99 pistes », Bas = nombre suivant) ;
                 Entrée valide ; pistes insérées après la piste courante, la première
                 devient la piste courante ; pistes MIDI sur le canal 1 ; au-delà
                 du nombre maximum de pistes (Préférences, onglet Général, 99 par
                 défaut) : alerte, rien d'ajouté ; un point d'Undo
Suppr            Supprimer les pistes sélectionnées (ou la courante) : retirées de
                 la liste avec leurs réglages et leur contenu, sans confirmation
                 (Ctrl+Z les rétablit) ; la piste courante devient celle qui
                 suivait la dernière supprimée (sinon la précédente), la sélection
                 est vidée ; la dernière piste, ou toutes : alerte, rien de
                 supprimé ; impossible pendant l'enregistrement
Piste > Rendu / Gel des pistes (sans raccourci, comme Reaper) :
                 sur les pistes sélectionnées, sinon la courante, du pattern
                 courant ; rendu du pattern en boucle (les échos de la fin
                 reviennent au début), dans un fichier WAV float 32 du dossier
                 des prises ; Mutes, Solos, Master, volume et pan globaux
                 ignorés ; pistes laissées : vides, ou vers une sortie MIDI
                 externe ; un point d'Undo ; impossible pendant
                 l'enregistrement ; ligne Master : sans objet.
                 Pendant le rendu (stems, gel, une seule piste) : la lecture
                 est arrêtée d'abord ; un dialogue « Rendu en cours : 45 % »
                 bloque l'appli jusqu'à la fin ; Annuler (focus), Échap,
                 Espace ou Entrée : rien n'est changé, les fichiers
                 commencés sont supprimés ; le focus revient où il était
                 Limiteurs posés (i / o) : les stems et le rendu en une
                 seule piste ne rendent que la zone entre eux (limiteur droit
                 exclu ; limiteur absent : début ou fin du pattern), suivie
                 de la résonance des effets ; le clip est placé au début de
                 la zone ; annonce « … de 2:1:1 à 4:1:1 ». Le gel rend
                 toujours tout le pattern
  Rendu en pistes stems Mono / Stéréo (muter les originaux)
                 rendu post-fader (avec le volume et le pan de la piste) dans
                 une nouvelle piste audio juste après chacune, « nom (rendu) »,
                 à volume 100, pan 0, sans effet ; les originales sont mutées ;
                 Mono : moyenne des deux canaux
  Rendu en une seule piste…
                 les pistes sources mélangées dans une seule piste audio,
                 post-fader (effets, volume et pan de chacune), Mute et Solo
                 ignorés. Dialogue : Pistes sources (focus à l'ouverture ;
                 toutes les pistes qui ont un contenu, « * » devant les
                 sources, au départ la sélection ou la piste courante ;
                 Espace ajoute ou retire), Destination (une piste audio du
                 pattern, jamais une piste MIDI ni une source : son contenu
                 est remplacé, son nom, son volume, son pan et ses effets
                 restent ; ou « Nouvelle piste », à la fin, insérée juste
                 après la dernière source), Mode (stéréo ou mono), « Muter
                 les originales » (cochée). Pistes vides ou vers une sortie
                 MIDI externe laissées ; un point d'Undo
  Geler les pistes en Mono / Stéréo
                 rendu pré-fader (le son et les effets, sans le volume ni le
                 pan) : la piste devient, à sa place, une piste audio qui joue
                 ce rendu, « [Gelée] » ; son contenu (type, slot, canal,
                 effets, notes et clips) est mis de côté avec elle ; volume,
                 pan, Mute, Solo, nom (F2) restent réglables. Verrouillée :
                 enregistrer, coller, Ctrl+Suppr, Propriétés, effets (dont
                 Effets Pré-Fader), traitements audio, éditeur MIDI : bip,
                 « piste 3 gelée ». Moins de calcul pendant la lecture. Tempo
                 ou longueur du pattern changés ensuite : le rendu ne suit pas,
                 dégeler puis regeler
  Dégeler les pistes
                 le contenu mis de côté revient ; volume, pan, Mute, Solo et
                 nom restent ceux du moment ; le fichier du gel reste sur le
                 disque (Ctrl+Z revient au gel)
Alt+Entrée       Ouvrir les propriétés de la piste sélectionnée :
                 Type de piste (MIDI ou Audio ; une piste audio enregistre une entrée
                 audio, ses réglages MIDI sont grisés), Entrée audio (entrées cochées
                 dans les Préférences), Mute, Solo, Slot, Entrée MIDI (« Toutes les entrées » ou une entrée
                 cochée dans les Préférences : la piste ne reçoit que ce port),
                 Sortie MIDI (« Interne (son du slot) » ou une sortie externe cochée :
                 la piste y envoie ses notes, son son interne se tait ; port absent :
                 son interne, avec avertissement), Canal MIDI (1 à 16), Programme GM
                 du slot (instruments pour un synthé, kits GM2 pour un kit), Volume, Pan
                 Sur un slot Banque, en direct : Programme du canal (liste de la
                 soundfont), Banque MSB et LSB ; changer de canal fait entendre
                 l'instrument de ce canal ; note d'aperçu ; Ok écrit l'entête
                 de la piste (CC0, CC32, Program Change à 1.1.1)
                 Sur un slot Synth SFZ : de même, Programme du canal = liste
                 des programmes de sa source ; Banque MSB et LSB grisées
                 En mode Rack 16 canaux : le slot est le canal (choisir l'un
                 choisit l'autre) ; chaque canal dit le slot qu'il joue
                 Changer le slot, le canal, le programme ou la banque coupe d'abord
                 les notes de la piste ; changer Mute ou Solo coupe toutes les notes
Double-clic      Jouer le pad courant
Double-clic+Alt  Ouvrir les propriétés de la piste
X / Shift+X      Mute piste / Démuter toutes (toutes les notes coupées avant ;
                 X quitte le mode exclusif, Shift+X quitte le Mute exclusif)
S / Shift+S      Solo piste / Désolo toutes (toutes les notes coupées avant ;
                 S quitte le mode exclusif, Shift+S quitte le Solo exclusif)
F3               Mute exclusif On / Off : seule la piste courante est muette ;
                 Haut / Bas dans la liste des pistes y met la nouvelle piste
F4               Solo exclusif On / Off : seule la piste courante est en solo ;
                 Haut / Bas dans la liste des pistes y met la nouvelle piste
                 (F4 en Mute exclusif passe en Solo exclusif, et inversement ;
                 un second F3 / F4 quitte le mode et rétablit les Mute et Solo
                 d'avant son activation)
F5               Réinitialiser tous les Mute et Solo de piste et quitter le mode
                 exclusif (Shift+X et Shift+S à la fois)
Alt+↓ / Alt+↑   Volume piste +5 / −5 (0..100 ; Bas augmente, comme les champs)
Alt+← / Alt+→   Pan piste ±10 (-100..+100)
Shift+Retour arrière  Volume de la piste à 100 et Pan à 0 (depuis la liste des
                      pistes)
                 Volume et pan de piste, et pan global, s'entendent tout de
                 suite sur ce qui sonne déjà (clips, notes Wave et Kit, mix
                 entier pour le pan global), Ctrl+Z compris
Mixer > Effets Pré-Fader
                 Case à cocher (piste courante), mots de Reaper : cochée, la
                 chaîne d'effets de la piste vient avant son volume et son
                 pan (Pré-Fader : baisser le volume baisse aussi les échos en
                 cours ; une piste muette ou hors solo coupe aussi ses
                 échos) ; décochée, après (Post-Fader) ; pistes
                 sélectionnées, sinon la courante ; Ctrl+Z l'annule ;
                 « Effets piste 2 : Pré-Fader ». Pistes neuves en
                 Pré-Fader ; projets enregistrés avant la Phase 9 étape 13 :
                 en Post-Fader

  -- Sélection multi-pistes --
  Ctrl+A           Sélectionner toutes les pistes + limiteurs sur plage complète
  Ctrl+Shift+A     Désélectionner tout + réinitialiser les limiteurs
  Shift+Espace     Ajouter / retirer la piste courante de la sélection (bip à l'ajout)
                   Permet la sélection non-adjacente (ex. pistes 1, 3, 7)
  Shift+↑ / Shift+↓  Sélection : la 1re frappe, ou un changement de sens, agit
                   sur la piste du curseur sans bouger (la sélectionne, ou la
                   désélectionne si elle l'était) ; dans le même sens, le
                   curseur avance et fait de même sur chaque piste atteinte ;
                   la sélection d'avant est gardée
  ↑ / ↓           Naviguer entre les pistes (la sélection multi-pistes est préservée)

  -- Limiteurs temporels (in/out points) --
  i                Poser le limiteur gauche (In)  à la position courante du playhead
  o                Poser le limiteur droit  (Out) à la position courante du playhead ;
                   il est EXCLU, comme la fin de boucle : quatre mesures vont de 1:1:1
                   à 5:1:1 (refusé au limiteur gauche ou avant)
  Shift+I          Poser le limiteur gauche (In)  au début du pattern (step 0)
  Shift+O          Poser le limiteur droit  (Out) à la fin du pattern (9:1:1 pour 8 mesures)
                   Affichés dans la barre de statut en BBT + step
                   Ctrl+Entrée pré-remplit le dialog avec les limiteurs courants
                   Ctrl+A / Ctrl+Shift+A gèrent aussi les limiteurs
  Ctrl+Shift+I     Sélection des limiteurs (dialogue : sources Position courante,
                   début / fin du pattern, début / fin de boucle, Personnalisé ;
                   refus si le gauche est après le droit) ; aussi dans l'éditeur
                   Les limiteurs sont enregistrés dans le projet, et chaque
                   commande qui les change est annulable (Ctrl+Z)

  -- Navigation par les limiteurs --
  Début (Home)     Aller au limiteur gauche (ou début du pattern si non défini)
  Fin   (End)      Aller au limiteur droit, exclu (dernier step sans limiteur ou s'il
                   est à la fin du pattern)
  Shift+Début      Aller au début de la boucle (ou step 0 si non défini)
  Shift+Fin        Aller à la fin de la boucle, exclue (5:1:1 pour quatre mesures ;
                   dernier step si non définie)
  Alt+Début        Assigner la boucle aux limiteurs (annulable ; sans boucle : tout
                   le pattern)
  Alt+Fin          Assigner les limiteurs à la boucle (annulable ; limiteur absent :
                   début / fin du pattern) ; aussi Transport > Limiteurs
  Ctrl+Début       Aller au début absolu du pattern (step 0)
  Ctrl+Fin         Aller à la fin absolue du pattern (dernier step)

  -- Édition des pistes sélectionnées (menu Edition) --
                 La plage : entre les limiteurs (le limiteur droit exclu,
                 comme partout) ; sans limiteurs, tout le pattern ; un seul
                 limiteur : l'autre au début ou à la fin du pattern. Pistes :
                 la sélection, sinon la courante. Chaque commande annonce sa
                 plage (« Coupé avec silence : piste 1 de 2:1:1 à 3:1:1 ») ;
                 Ctrl+Z la rend. Refusées pendant la lecture et
                 l'enregistrement (rien n'est arrêté), sur une piste gelée et
                 sur la ligne Master
  Ctrl+C           Copier : ce qui commence dans la plage, la partie des clips
                   audio comprise dedans, l'entête de banque si la plage part
                   du début (permis sur une piste gelée et pendant la lecture)
  Ctrl+X           Couper avec silence : copie, puis efface la plage ; la place
                   reste silencieuse. Une note commencée avant s'arrête au
                   limiteur gauche ; un clip audio à cheval est coupé ;
                   l'entête de banque (1.1.1) reste
  Ctrl+D           Couper sans silence : comme Ctrl+X, puis la suite des pistes
                   visées recule de la longueur de la plage (les autres pistes,
                   les tempos, la boucle et la longueur du pattern ne bougent
                   pas) ; sans rien après la plage : comme Ctrl+X. Toutes les
                   pistes sélectionnées, ou une seule piste dans le pattern :
                   le pattern raccourcit de la longueur coupée (à la mesure
                   entière), et les tempos, la boucle et les limiteurs d'après
                   reculent aussi
  Ctrl+V           Coller à la position courante, au pas près : le début de la
                   plage copiée y arrive, chaque événement garde son écart ;
                   seule la longueur copiée est remplacée. Ensuite la position
                   est à la fin du collage, annoncée (plusieurs Ctrl+V à la
                   suite sans se déplacer) ; Ctrl+Z la ramène où elle était,
                   Shift+Z à la fin du collage (aussi pour Shift+V). Le presse-papier dure la session : il passe d'un
                   pattern à l'autre et d'un projet à l'autre (pas enregistré
                   dans le projet) ; un clip collé dans un autre projet y est
                   copié, dans son dossier des prises
  Shift+V          Coller par fusion (les événements existants sont conservés)
  Ctrl+Suppr       Effacer sans presse-papier : comme Ctrl+X, sans copier
  Shift+Suppr      Réinitialiser (vider) le pattern entier (annulable)
  Suppr            Supprimer la sélection : dans la liste des pistes, supprime
                   les pistes ; ailleurs, rien (pour effacer leur contenu :
                   Ctrl+Suppr)

--- Mode Ripple, auto-décalage (menu Options) ---
Ctrl+Shift+P     Mode Ripple (auto-décalage)… (aussi depuis l'éditeur MIDI) :
                 boutons radio Désactivé, Sur une piste, Sur toutes les pistes,
                 le mode du pattern coché, Haut / Bas cochent le voisin (bip aux
                 deux bouts) ; l'élément du menu Options dit le
                 mode (« Mode Ripple (auto-décalage) : Sur une piste… ») ; un mode par
                 pattern, gardé dans le projet, Désactivé par défaut ; Ctrl+Z
                 annule un changement ; Dupliquer le pattern le copie.
                 Sur une piste : la piste courante ; Sur toutes les pistes : les
                 pistes sélectionnées, sinon toutes. En Ripple :
                 - Ctrl+X et Ctrl+Suppr rebouchent le trou, comme Ctrl+D : la
                   suite recule de la longueur de la plage ;
                 - Ctrl+V pousse la suite de la longueur copiée exacte, puis
                   colle dans le trou (rien n'est remplacé) ; Sur une piste, la
                   première piste du presse-papier seule ; Shift+V reste une
                   fusion, sans décalage ;
                 - Ctrl+G et Page suivante vont au-delà de la fin du pattern :
                   Ctrl+V et Shift+V y collent, le pattern s'allonge jusqu'au
                   bout du collage (mesures vides entre les deux) ;
                 - Insérer un media sur la piste courante pousse la suite de la
                   longueur exacte du media ; un clip poussé, ou la 2e partie
                   d'un clip coupé à la position, n'est jamais coupé par la fin
                   du pattern, qui s'allonge jusqu'à la fin du clip ;
                 - quand toutes les pistes sont visées (aussi un pattern d'une
                   seule piste) : couper raccourcit le pattern de la longueur
                   coupée, arrondie à la mesure entière ; pousser l'allonge ;
                   les tempos, la boucle et les limiteurs d'après suivent ;
                   sinon, pousser n'allonge le pattern que si la suite en sort ;
                 - enregistrer (R, Shift+R, Ctrl+R) : au départ,
                   la suite des pistes visées (la piste courante toujours
                   comprise) est mise de côté, muette pendant la prise ; le
                   pattern s'allonge d'une mesure à chaque fin atteinte ; à
                   l'arrêt, la suite revient, poussée au pas près du départ à
                   l'arrêt (ou à la fin de ce qui a été posé, un clip audio
                   compris) ; rien d'enregistré : elle reste à sa place ; un
                   seul Ctrl+Z annule la prise et la poussée ; changer de
                   pattern pendant la prise l'arrête. Boucle On : elle passe
                   à Off le temps de la prise (« Ripple, prise sans boucle »),
                   puis revient à On à l'arrêt ; le Mode MPC y devient un
                   simple Remplacer.
                 Chaque annonce commence par « Ripple, »

--- Effets en temps réel (menu Effets, fenêtre principale) ---
                 Chaque piste du pattern a sa chaîne d'effets en série
                 (sauvegardée dans le projet), entendue sur tout ce qu'elle
                 joue : clips audio, Kit, Wave, banque FluidSynth ou SFZ, et
                 son entrée monitorée (F8) ; l'export audio et ses pistes
                 séparées les font entendre aussi. Le volume et le pan de la piste
                 agissent avant les effets. Deux pistes de banque sur le même
                 canal MIDI : la chaîne de la première s'applique au canal
                 (Paramètres des effets le dit). Effets : Amplifier, Simple
                 Delay, Distortion, Chorus.
Effets > Audio   Ajouter l'effet choisi à la fin de la chaîne de la piste
                 courante (Ctrl+Z l'annule) ; Effets > Midi : à venir
Ctrl+Shift+F     Ajouter un effet… : liste des effets disponibles (Ajouter : bouton,
                 Entrée ou double-clic), liste des effets de la piste (Supprimer :
                 bouton ou Suppr ; Paramètres… : bouton ou Entrée, ouvre
                 Paramètres des effets sur l'effet choisi) ; chaque
                 ajout ou suppression s'entend tout de suite, « Dernière action »
                 le dit ; Ok garde (un Ctrl+Z par opération), Annuler ou Échap
                 remet la chaîne de l'ouverture
Ctrl+F           Paramètres des effets… : liste des effets de la piste, liste
                 des paramètres de l'effet choisi (« Temps : 350 ms »), Valeur
                 (champ à flèches, aux bornes et au pas du paramètre ; type de
                 Distortion : liste déroulante), Valeur en texte (saisie +
                 Entrée) ; chaque changement s'entend tout de suite. Dans le
                 dialogue : Ctrl+B Bypass de l'effet choisi, F9 Bypass de toute
                 la chaîne, Ctrl+P ou F2 lecture / arrêt du pattern (pour jouer
                 par-dessus), Ctrl+L case Boucle du pattern, F3 / F4 Mute / Solo
                 exclusifs, F5 Mute et Solo réinitialisés ; « État » donne le
                 résultat. Ok garde (un seul Ctrl+Z), Annuler ou Échap rétablit
                 tout comme à l'ouverture : paramètres, Bypass de l'effet et de
                 la chaîne, boucle, Mute / Solo ; la lecture s'arrête si elle
                 joue (aussi à l'Annuler d'Ajouter un effet…)
Effets > Appliquer les effets
                 Graver les effets dans les clips des pistes audio
                 sélectionnées, sinon de la piste courante, entre les
                 limiteurs s'ils sont posés : nouveau fichier par clip, échos
                 de la fin ajoutés (5 s au plus) ; la chaîne est ensuite
                 retirée ; un seul Ctrl+Z défait le tout. Pistes MIDI ou de
                 synthé : à faire avec Geler les pistes (à venir)
                 (en tête du menu Effets)
Effets > Activer / retirer les effets
                 Appliquer / retirer la chaîne des pistes sélectionnées, sinon
                 de la piste courante, sans rien graver (Ctrl+Z l'annule) ;
                 case à cocher : cochée si la piste courante a des effets et
                 que sa chaîne est appliquée ; pistes sans effet laissées de
                 côté, bip s'il n'y en a aucune
F9               Bypass de la chaîne des pistes sélectionnées, sinon de la
                 piste courante : « Chaîne piste 2 : bypass » / « : active » ;
                 gardé dans le projet, sans point d'Undo ; case à cocher du
                 menu Effets
Ctrl+F9          Bypass des effets : chacun des effets de la chaîne des mêmes
                 pistes passe en bypass, ou tous redeviennent actifs s'ils
                 l'étaient tous sur la piste courante (« Effets piste 2 : tous
                 en bypass » / « : tous actifs ») ; Bypass de la chaîne
                 inchangé ; gardé dans le projet, sans point d'Undo ; case à
                 cocher du menu Effets ; bip sans effet

--- Piste Master ---
Ctrl+F8          Afficher / cacher la piste Master (menu Affichage, case à
                 cocher) : une ligne après la dernière piste, « Master -
                 Volume 100 - Pan 0 », « [Effets] » si sa chaîne a des
                 effets, « [Bypass] » si elle est contournée ; gardé dans le
                 projet, sans point d'Undo. La Master ne joue rien : c'est
                 le mix de toutes les pistes, comme dans Reaper
Sur la ligne Master
                 Alt+Haut / Alt+Bas : volume global ±5 ; Alt+Gauche /
                 Alt+Droite : pan global ±10 (balance du mix) ; Shift+Retour
                 arrière : volume 100, pan 0 ; Ctrl+Shift+F, Ctrl+F, F9,
                 Ctrl+F9 et le menu Effets : chaîne Master, entendue avant le
                 volume global ; menus Mixer : volume et pan globaux.
                 Touches propres aux pistes (F2, F3, F4, F8, X, S, Suppr,
                 Entrée, Alt+Entrée, Shift+Espace, Shift+Haut / Bas, R,
                 Shift+R, Ctrl+R, Appliquer les effets, Effets Pré-Fader) :
                 bip, « Master : sans objet ». Les pads et le contrôleur
                 jouent sur la dernière vraie piste choisie

--- MIDI ---
Shift+F12        Connecter / déconnecter les entrées MIDI cochées dans les Préférences
                 (Alt+Shift+P, onglet Matériel) ; toutes les fenêtres
Ctrl+Shift+F12   Réinitialiser les périphériques MIDI : relire les ports et rouvrir
                 les entrées et sorties cochées (après un débranchement) ; toutes
                 les fenêtres
Contrôleur       Une note tenue s'arrête au relâchement là où elle a été jouée, même
                 après un changement de piste, de slot, de canal ou de programme :
                 on peut tenir une note, changer de piste et en jouer une autre
                 (accord sur plusieurs canaux) ; un Program Change reçu coupe d'abord
                 les notes de la piste courante

--- Éditeur MIDI (Alt+4) ---
Alt+4            Ouvrir l'éditeur MIDI (rouvre dans le dernier mode utilisé)
Échap            Fermer la fenêtre
Alt+Shift+E      Exporter en MIDI (.mid) le pattern ou le song courant, comme la fenêtre principale
Alt+Shift+W      Exporter en audio (.wav), même dialogue que la fenêtre principale
                 (source Presse-papier = celui des notes de l'éditeur)
Alt+Shift+I      Importer un fichier MIDI (.mid) dans le pattern courant, comme la fenêtre principale
Alt+Shift+T      Dialogue Tempo, comme la fenêtre principale

  -- Modes d'affichage --
  Ctrl+1         Afficher les notes de la piste courante seulement (mode sauvegardé)
  Ctrl+2         Afficher tous les événements MIDI du pattern (mode sauvegardé)
                 Ctrl+1 / Ctrl+2 effacent la sélection ; les limiteurs restent.
                 La liste montre tout le pattern, quels que soient les
                 limiteurs ; la sélection ne les déplace pas
  Ctrl+H         Afficher seulement la plage des limiteurs (case du menu
                 Affichage, gardée jusqu'à la fermeture de l'appli) : la
                 liste ne montre que ce qui commence entre les limiteurs, le
                 droit exclu (sans limiteurs : tout le pattern) ; elle suit
                 les limiteurs posés ensuite (après i, o, Shift+I, Shift+O,
                 le curseur garde sa ligne, sinon la plus proche) ; Ctrl+H à
                 nouveau : tout le pattern. Dans la fenêtre principale, Ctrl+H reste Doubler

  -- Navigation dans la liste --
  ←/→            Aller et jouer la note ou groupe temporel précédent / suivant
  ↑/↓            Naviguer entre les notes d'un accord (groupe simultané)
  Début (Home)   Aller au premier événement de la liste filtrée
  Fin   (End)    Aller au dernier événement de la liste filtrée
  Ctrl+Début     Réinitialiser les limiteurs et aller au premier événement
  Ctrl+Fin       Réinitialiser les limiteurs et aller au dernier événement

  -- Sélection --
  Ctrl+A         Sélectionner tous les événements affichés
  Ctrl+Shift+A   Désélectionner tout
  Shift+← / →    Étendre la sélection de groupe en groupe (mode Notes ; joue le groupe)
  Shift+↑ / ↓    Étendre la sélection de note en note dans l'accord (mode Notes),
                 d'événement en événement (mode Tous les événements)
                 La 1re frappe, ou un changement de sens, agit sur la ligne
                 du curseur sans bouger : la sélectionne, ou la désélectionne
                 si elle l'était ; dans le même sens, le curseur avance et
                 fait de même sur chaque ligne atteinte (ex. Shift+Bas sur
                 les lignes 2, 3, 4, puis Shift+Haut désélectionne la 4,
                 puis la 3…) ; la sélection d'avant est gardée ; une flèche
                 sans Shift recommence. Bip aux bornes de chaque liste.
  Shift+Espace   Ajouter / retirer la ligne du curseur de la sélection
                 (sélection non adjacente, comme la liste des pistes)
  Alt+Shift+F    Ouvrir le dialog de filtre d'événements (type, canal — Tous les
                 canaux ou 1 à 16 —, note, vélocité, pitch bend, numéros de CC
                 en listes avec leurs noms, valeur de CC, programmes en listes
                 de 0 à 127 avec leurs noms GM, position ; Pitch Bend, CC et
                 Program Change en mode Tous les événements (Ctrl+2) ;
                 Appliquer/Annuler/Ok/Ajouter/Supprimer/Réinitialiser la sélection/
                 Effacer le filtre — le dernier état est mémorisé en session)
                 Canaux (1 à 16) et programmes (numéro réel, 0 à 127)
                 affichés comme dans les propriétés de la piste, dans la
                 liste et les dialogues

  -- Édition --
  Ctrl+Q         Quantiser le pattern depuis la grille courante (sans dialog)
  Shift+Q        Quantiser le pattern avec les derniers paramètres mémorisés (sans dialog)
  Ctrl+Shift+Q   Ouvrir le dialog de quantisation (résolution, force, swing, fenêtre)
  Entrée         Éditer la note sélectionnée (dialog : pitch, position, longueur, velocity ;
                 note de grille d'une piste à notes : 128 notes, convertie en note
                 enregistrée si la hauteur sort des notes de la grille) ;
                 un CC ou un Program Change : valeur, position, canal (1 à 16) — un
                 Program Change à 1.1.1 d'une piste Banque lui donne son canal ;
                 une ligne Tempo : position, BPM et portée (le plus récent, tous à
                 cette valeur, tous proportionnellement)
  Suppr / Ret.   Supprimer les lignes sélectionnées (Shift+Espace, même séparées),
                 sinon la ligne du curseur seule (une ligne Tempo : ce
                 changement ; le tempo de départ ne se supprime pas)
                 Copier, couper, coller : les lignes sélectionnées (notes,
                 CC, Program Change, Pitch Bend ; pas les lignes Tempo) ;
                 sans sélection, la plage des limiteurs (le droit exclu ;
                 sans limiteurs, tout le pattern) des pistes de l'éditeur
                 (mode Notes : la courante ; mode Tous : les sélectionnées).
                 Refusés pendant la lecture et l'enregistrement (rien n'est
                 arrêté), sur une piste gelée (sauf Ctrl+C) ou audio ; chaque
                 commande annonce ce qu'elle a fait ; Ctrl+Z la rend
  Ctrl+C         Copier
  Ctrl+X         Couper avec silence : copie, puis efface ; rien ne bouge
  Ctrl+D         Couper sans silence : comme Ctrl+X, puis la suite des pistes
                 recule de la longueur de la plage ; avec une sélection, la
                 plage va du premier au dernier pas sélectionné, refusé si un
                 événement non sélectionné y commence ; toutes les pistes du
                 pattern visées (ou une seule piste) : le pattern raccourcit
  Ctrl+Shift+P   Mode Ripple du pattern (voir la fenêtre principale) : en
                 Ripple, Ctrl+X, Ctrl+Suppr et Suppr (lignes sélectionnées,
                 sinon la ligne du curseur) rebouchent la plage, comme Ctrl+D,
                 sur les pistes du mode ; Ctrl+V pousse la suite de la
                 longueur copiée
  Ctrl+Suppr     Effacer sans presse-papier : comme Ctrl+X, sans copier
  Ctrl+V         Coller au pas de la ligne du curseur : remplace ce qui
                 commence dans la plage d'arrivée (la longueur copiée) ; une
                 copie de la fenêtre principale, au pas de la ligne aussi ;
                 ensuite le curseur va sur la première ligne qui commence à
                 la fin du collage ou après (en Ripple : la suite poussée,
                 pour enchaîner les Ctrl+V), sinon sur la dernière
  Shift+V        Coller par fusion : rien n'est retiré
  Ctrl+Z         Annuler (Undo)
  Shift+Z        Refaire (Redo)
  Ctrl+Shift+Z   Afficher l'historique des annulations
  D              Dupliquer l'événement/accord courant (empilé à la même position ;
                 pad adjacent pour GRID) + avancer le playhead d'une valeur de grille
  Shift+D        Dupliquer sans avancer le playhead
  Ctrl+I         Insérer une note (instrument de la piste courante) à la position du
                 playhead + avancer le playhead d'une valeur de grille
  Ctrl+U         Insérer une note sans avancer le playhead (Alt+I ouvre le menu
                 Insertion, comme dans la fenêtre principale)
  Ctrl+Shift+N   Ouvrir le dialog d'insertion (note, durée, vélocité)
  Ctrl+Shift+E   Insérer un événement (note, CC, Pitch Bend, Program Change) ; le
                 curseur va sur le nouvel événement
  A              Insérer une note entre l'événement courant et le suivant (au pas
                 médian entre les deux), curseur sur la nouvelle note
  R              Rafraîchir la liste des événements (utile si le pattern a été modifié
                 depuis la fenêtre principale pendant que l'éditeur est ouvert)
  S / Shift+S    Solo piste(s) sélectionnée(s) / Désolo toutes
  X / Shift+X    Mute piste(s) sélectionnée(s) / Démuter toutes
                 (toutes les notes coupées avant ; S et X quittent le Mute / Solo
                 exclusif de la fenêtre principale)

  -- Limiteurs temporels --
  i              Poser le limiteur gauche (In) à la position courante du playhead
  o              Poser le limiteur droit (Out, exclu) à la position courante du playhead
  Shift+I        Poser le limiteur gauche au début du pattern (step 0)
  Shift+O        Poser le limiteur droit à la fin du pattern
  Ctrl+Shift+I   Sélection des limiteurs (même dialogue que la fenêtre principale)

  -- Édition numpad (événement ou accord sélectionné ; aussi Traitement >
     Midi > Note) --
  Num 1 / Num 3  Raccourcir / rallonger la durée (KIT/PATCH uniquement, pas GRID)
  Num 4 / Num 6  Reculer / avancer la position d'une valeur de grille
                 (étend le pattern si on dépasse la fin)
  Num 7 / Num 9  Vélocité -1 / +1 (bornée 1..127)
  Num 2 / Num 8  Pitch ±1 demi-ton (0..127 ; note de grille d'une piste à notes :
                 sur sa hauteur réelle, convertie en note enregistrée hors des notes
                 de la grille ; piste de kit : 0..num_pads-1)
  Ctrl+Num 2 / Ctrl+Num 8  Pitch ±1 octave (mêmes bornes)
  NumPad 0       Jouer, sans bouger, les notes sélectionnées, sinon l'accord du
                 curseur (arrivé par ←/→) ou sa note seule (arrivé par ↑/↓)
  NumPad 5       Afficher la position courante
  Ctrl+NumPad 5  Afficher la valeur de grille courante
  NumPad - / +   Diminuer / augmenter la valeur de grille courante

  -- Clavier virtuel (liste des 128 notes, « 36: C2 », 60 = C4) --
  ↑ / ↓          (focus sur le clavier virtuel) Note précédente/suivante, jouée et annoncée
  Entrée         (focus sur le clavier virtuel) Insérer la note avec la boîte
                 d'insertion (comme Ctrl+Shift+N) : durée et vélocité modifiables,
                 gardées pour les insertions suivantes
  Ctrl+Entrée    (focus sur le clavier virtuel) Insérer la note sans avancer (Ctrl+U)
  Shift+Entrée   (focus sur le clavier virtuel) Insérer la note puis avancer (Ctrl+I)
  Alt+NumPad 2/8 Note du clavier virtuel ±1 demi-ton (raccourci global, quel
                 que soit le focus) ; sert de source par défaut pour Ctrl+I/Ctrl+U

  Noms des notes : une seule convention, 60 = C4, numéro compté à partir de 0
  (« 36: C2 ») dans la liste, le clavier virtuel, le filtre et les boîtes de
  notes ; une note de grille d'une piste à notes montre aussi son pad
  (« 36: C2  Pad 8 »), un pad de kit son nom (« Pad 2: Snare »)

  -- Transport (partagé avec la fenêtre principale) --
  Espace / P       Play / Pause pattern
  Ctrl+Space       Aller au début et lancer la lecture immédiatement (Goto Start + Play)
  V                Stop All
  g                Aller au début du pattern (Goto Start)
  Shift+G          Aller à la fin du pattern (Goto End)
  w                Avancer de 1 seconde
  b                Reculer de 1 seconde
  PageDown         +1 mesure
  PageUp           -1 mesure
  Ctrl+PageDown    +1 battement
  Ctrl+PageUp      -1 battement
  Shift+PageDown   +1 tick (pas)
  Shift+PageUp     -1 tick (pas)
  l                Boucle On / Off
  Shift+L          Poser le point de fin de boucle (exclue) à la position courante
  U                Afficher l'état du player et la position courante
  Ctrl+G           Aller à une position (dialog bar:beat:tick)
  Ctrl+Shift+G     Ouvrir la boîte de grille
  Ctrl+F12         Panic : arrêt immédiat de tous les sons + Reset All Controllers

--- Fenêtre Songs (Alt+5) ---
Alt+5            Ouvrir la fenêtre Songs
Espace / P       Play / Pause du song courant
g                Aller au début du song (Goto Start)
Shift+G          Aller à la fin du song (Goto End)
Ctrl+W           Enregistrer le projet (avec le song courant)
Ctrl+Shift+W     Enregistrer le projet sous... (avec le song courant)
Alt+Shift+E      Exporter le song courant en fichier MIDI (.mid), dossier EXPORTS (sans choix)
Alt+Shift+W      Exporter en audio (.wav) : le dialogue de la fenêtre principale,
                 ouvert sur la source Song courant, puis le nom du fichier (fin
                 proposée : boucle exacte si le song boucle, sinon song + résonance)
Échap            Fermer la fenêtre Songs
Note: les raccourcis de transport (PageUp/Down, w, b, Ctrl+G, Ctrl+Shift+G…)
      fonctionnent aussi depuis la fenêtre Songs

  -- Liste Patterns disponibles (focus) --
  Entrée / Double-clic             Ajouter le pattern à la séquence du song
  Ctrl+Entrée / Ctrl+Double-clic   Insérer le pattern avant la position courante dans la séquence

  -- Séquence (focus) --
  Ctrl+Entrée           Insérer le pattern (Patterns disponibles) avant la position courante
  Suppr / Retour arr.   Supprimer l'entrée sélectionnée
  Alt+↑                 Monter l'entrée sélectionnée
  Alt+↓                 Descendre l'entrée sélectionnée

--- Aide ---
F1               Afficher cette aide
F10 / Alt seul   Activer la barre de menus comme sous Windows : menu Fichier
                 ouvert, sur son titre, sans élément sélectionné (Alt seul :
                 appuyé puis relâché sans autre touche, pas AltGr). Sur un
                 titre : une lettre seule ouvre son menu (lettres ci-dessous),
                 Gauche / Droite : menu voisin, Bas / Entrée : premier élément,
                 Haut : dernier élément, toute autre touche : bip ; une fois
                 dans le menu, les lettres sont celles des éléments.
                 Échap : d'un élément, retour au titre ; d'un sous-menu,
                 remonter d'un niveau ; sur le titre, fermer la barre ;
                 F10 ou Alt seul, barre active : la fermer ; les raccourcis
                 sont affichés dans les éléments
                 Case à cocher d'un menu (Effets, Mixer) : Espace la coche
                 ou la décoche sans rien appliquer, Entrée valide (une seule
                 fois, un seul Ctrl+Z) ; Entrée seule coche et valide d'un
                 coup ; Échap, Alt seul ou un autre menu : la case reprend
                 son état, rien n'est appliqué
Alt+lettre       Ouvrir un menu, sur son titre : F Fichier / Effets, E Edition,
                 T Transport / Piste, G Aller à, I Insertion, P Pattern,
                 A Affichage / Aide, R Traitement, M Mixer, O Outils,
                 N Options, W Fenêtres ; une lettre partagée alterne, même
                 menu ouvert ; les commandes Alt+lettre (Alt+X, Alt+L…)
                 gardent la priorité
                 Les éléments des menus Edition (Supprimer, Sélection), Piste
                 (précédente / suivante), Pattern et Mixer agissent sur la piste
                 ou le pattern courant quel que soit le focus
                 Dialogues sans raccourci : Mixer > Régler… (volume, pan),
                 Pattern > Choisir un pattern…, Redimensionner le pattern…,
                 Transport > Métronome > Régler le tempo… (( et ) : ±5, H :
                 Tap Tempo, case Click ; entendu en direct, tous les tempos
                 changent en proportion ; Annuler rétablit)
                 Traitement > Audio (fenêtre principale) : Gain…, +3 dB
                 (Ctrl++), −3 dB (Ctrl+-), Normaliser… (Shift+N), Fondu /
                 Enveloppe…, Inverser, sur les clips des pistes audio
                 sélectionnées (sinon la piste courante), entre les limiteurs
                 s'ils sont posés ; nouveau fichier par clip, Ctrl+Z revient
                 à l'ancien. Dans les dialogues : Ctrl+P ou F2 préécouter /
                 arrêter (tout le pattern, sur sa boucle comme la lecture),
                 Ctrl+B Bypass (original),
                 F3 pistes visées muettes, F4 pistes visées en solo, Ctrl+L
                 ou case « Boucle du pattern » (montre l'état de la boucle),
                 F5 Mutes / Solos du pattern retirés (avec Undo, préécoute
                 relancée) ; Ok applique ; Annuler ou Échap défait la boucle
                 et F5 du dialogue et arrête la lecture ; derniers réglages
                 gardés pendant la session
F3 / F4          Mute exclusif / Solo exclusif (voir « Pistes »)
F5               Réinitialiser tous les Mute et Solo de piste
F8               Monitoring de l'entrée audio On / Off
F8 avec Ctrl     Afficher / cacher la piste Master (voir « Piste Master »)
F9               Bypass de la chaîne des pistes visées (voir « Effets en temps réel »)
Ctrl+F9          Bypass des effets de la chaîne des pistes visées (idem)
F2               Renommer l'élément courant :
                   focus liste des pistes  → renommer la piste
                   focus ailleurs          → renommer le pattern courant
                   fenêtre Songs           → renommer le song courant
