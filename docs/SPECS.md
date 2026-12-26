# Spécifications — GroovyboxIt

Application desktop Python permettant de jouer des sons via le pavé numérique, de séquencer des patterns et des songs.

**Note architecture** : prototype Python. Si le test est concluant, les parties nécessitant plus de performances (moteur audio, pitch shifting) seront réécrites en C/C++.

---

## État d'avancement

| Phase | Description | État |
|---|---|---|
| Phase 1 | Lecture directe (mode Drum basique) | ✓ |
| Phase 2 | Séquenceur, patterns, grille, BPM | ✓ |
| Phase 3 | MIDI, Keyboard/Synth, pitch shifting, presets, explorateur | ✓ |
| Phase 4 | SoundDeviceDriver, AudioSampler, Transport avancé, MIDI CC/Pitch Bend/Mod Wheel | ✓ |
| Phase 5 | Mode Song, UndoManager, ProjectManager, TrackEditor, LoopSelectDialog, cache disque, Tap Tempo | ✓ |
| Phase 6 | Éditeur MIDI (MidiEditorWindow), QuantizeDialog avancée, GridDialog | ✓ |
| Phase 7 | Standardisation TapeEvent, parser MIDI, CC/PGM/Bend dans `_tape`, découpage du player, 16 pistes et canal par piste, export MIDI (.mid), conversion GM des notes de kit, courbe de volume GM et réglages GM par slot, Undo du mixage (mute, solo, volume, pan), volume et pan globaux sauvegardés, Undo des boucles, point propre de l'Undo, slot Banque FluidSynth (SF2/SF3, modèle « orchestre » : le canal est l'instrument), import MIDI (.mid → pattern), carte de tempo (plusieurs tempos par pattern, à 0,01 BPM), signatures rythmiques (une par pattern : 3/4, 6/8…) | ✓ |
| Phase 8 | Jouer et produire : export audio WAV du pattern, de la sélection (pistes choisies ou toutes) ou du presse-papier (boucle exacte ou + résonance, limiteur, normalisation crête / RMS / LUFS-I) ; export d'un song en MIDI et en WAV ; pistes séparées (stems) ; pistes kit au canal 10 dans les données des patterns ; export du song depuis la fenêtre principale et l'éditeur MIDI ; mode Rack 16 canaux (le canal N d'une piste joue le slot N, par pattern) ; notes coupées avant un changement de son, relâchement là où la note a été jouée, Mute / Solo exclusifs (F3, F4) et F5 ; slot Synth SFZ joué par sfizz (banques de programmes SFZ : .bank.xml de Sforzando, dossiers, banques composées dans l'appli ; Program Change, gain par slot), appli entièrement fonctionnelle sans FluidSynth ni sfizz (--no-fluidsynth, --no-sfizz) ; fichiers audio rangés dans `src/audio/` ; limiteur du mix à l'écoute (sans latence ajoutée) et volume global jusqu'à 200 (+6 dB) ; mode Clavier d'office sur une banque ou un Synth SFZ, mode Pad sur un kit, pavé et contrôleur sur la même octave (NumPad 1 = touche la plus grave = do 2) ; dialogue des Préférences à onglets (Alt+Shift+P, `~/.config/groovyboxit/preferences.json` par-dessus `data/config.json` ; démarrage, Autoplay, Audio, Midi, dossiers des projets et des banques ; soundfonts et SFZ dans `banks/sf2` et `banks/sfz`) ; onglet Matériel (pilote, entrées et sorties audio et MIDI cochées, ouvertes ensemble au démarrage, sortie principale, Tester avec réécoute d'une entrée, Détecter, périphérique introuvable en boîte bloquante avec bip, raccourcis MIDI sur F12) et paquet autonome `src/devices/` ; entrée et sortie MIDI par piste (propriétés de piste : port externe coché ou son interne, notes traduites comme l'export, port absent → son interne avec avertissement ; jeu en direct filtré par l'entrée de la piste courante) ; overdub comme Sonar (toutes les frappes gardées), quantisation de toutes les notes (doublons, vélocité) et quantisation à l'enregistrement (Alt+Shift+Q) ; pistes audio (type de piste Audio par pattern, prises WAV 24 bits dans `Audios/`, clips = fenêtres sur leur fichier, lecture calée sur le tempo à vitesse réelle, enregistrement par R / Shift+R / Ctrl+R avec compensation de latence, Overdub en clips superposés et Remplacer sur la plage en boucle, noms de piste par F2) ; export audio en un seul dialogue (source pattern / song / sélection / presse-papier, pistes sélectionnées, Mutes et Solos pris en compte ou non) puis le nom du fichier ; Options de l'enregistrement (Ctrl+Shift+R : mode Overdub / Remplacer / MPC « Remplacer puis Overdub », clic et décompte pendant la lecture et l'enregistrement, gardées dans le projet), Remplacer qui fait taire la piste ; Undo de la boucle (L) ; tests en trois niveaux Basique / Intermédiaire / Avancé (marques slow, audio, gui ; tools/tests.sh ; en parallèle), export sfizz sans notes muettes ; volume et pan de piste et pan global en temps réel sur ce qui sonne (clips, notes Wave et Kit ; rampe anti-clic de 10 ms), pan global sur toutes les pistes, retour de boucle sans notes perdues sous charge ; remise du volume et du pan par Retour arrière (Ctrl : globaux aux Préférences ; Shift : piste ou pad courant ; Ctrl+0 et Alt+0 libérés) ; bips en onde carrée (module autonome `audio_beep` : montant pour les alertes et les questions, descendant avant le test de l'entrée) ; monitoring de l'entrée audio (F8, case des Options de l'enregistrement, gardée dans le projet : piste audio courante entendue à l'arrêt, en lecture et en prise ; latences affichées par Tester) ; tests bornés par la mémoire, fenêtres supprimées après chaque test, options standard de tools/tests.sh | en cours |
| Phase 9 | Interface : barre de menus commune aux trois fenêtres (15 menus dont Pattern et Mixer, éléments d'édition, de mixage et de l'éditeur MIDI, dialogues Régler…, Choisir un pattern, Redimensionner, Régler le tempo, Sélection des limiteurs ; limiteurs dans le projet et l'Undo ; fin de boucle et limiteur droit exclus comme dans Sonar ; raccourcis de changement de pattern ; Undo du BPM ; notes de grille éditables sur 128 notes ; écoute de la grille par l'instrument de la piste ; sous-menus, F10, Alt+lettre avec alternance des lettres partagées, Alt seul (ouvre et ferme), mode barre comme sous Windows (menu ouvert sur son titre, lettre seule, Gauche / Droite, Bas / Haut, Échap au titre, bip), raccourcis affichés et lus par Orca sans être déclenchés par GTK, éléments « (Indisponible) » selon la fenêtre, lus mais en gris, Fichier de partout, retour du focus après une boîte d'une autre fenêtre) ; paquet autonome menukeys ; tests sous écran virtuel, accessibilité coupée pour les tests ; menu Traitement > Audio (Gain…, +3 dB Ctrl++, −3 dB Ctrl+-, Normaliser… Shift+N, Fondu / Enveloppe…, Inverser : pistes audio visées, limiteurs, nouveau fichier WAV float 32 bits par clip, Undo ; traitement d'ensemble des clips gardés séparés ; préécoute dans les dialogues : Ctrl+P / F2 sur la boucle du pattern, Bypass Ctrl+B, F3 / F4, Ctrl+L et case Boucle du pattern, F5 ; Annuler défait la boucle et F5) et paquet autonome `src/process/` portable en C/C++ ; clips audio bornés à la fin de la boucle ; tests de menus GTK à part au niveau Avancé ; onglet Traitement des Préférences (fusion des clips avant Traitement, Inverser chaque clip séparément, Normaliser avec un seul gain, format des fichiers traités float 32 / 24 bits, raideur des fondus exponentiels ; mode rappelé dans le compte rendu et la préécoute) ; fichier `changeLog` (une entrée par étape, de la Phase 9 à la Phase 1) et `tools/check_changelog.py` ; effets en temps réel (paquet autonome `src/effects/` portable C/C++ avec effets externes, Amplifier, Simple Delay, Distortion, Chorus ; chaîne en série par piste du pattern, entendue au monitoring de l'entrée ; menu Effets, Ajouter un effet… Ctrl+Shift+F, Paramètres des effets… Ctrl+F, Appliquer les effets, Bypass F9 ; raccourcis déplacés : filtre Alt+Shift+F, Doubler Ctrl+H, Diviser Shift+H ; case Boucle et Annuler complet dans les dialogues des Traitements) ; insérer un media (Insertion > Insérer un media…, Explorateur > Media) : navigateur accessible du paquet autonome `src/mediabrowser/` (Entrée : piste courante, Insérer : nouvelles pistes, sélection Shift+Espace / Ctrl+A, Type de fichiers avec un filtre par format, MP3 compris, Un media par piste ou bout à bout), audio copié en WAV dans Audios, MIDI avec tempo du fichier au choix, pattern allongé, un Undo ; pré-écoute dans le navigateur (paquet autonome `src/mediapreview/` : lecture en streaming, MIDI par un FluidSynth embarqué, sur le Mixer de l'appli ; Lecture / Pause, sauts, media suivant, tempo MIDI, Lecture automatique, Boucler, Volume gardés) et commandes de fichiers (copier, couper, coller, corbeille, suppression définitive Shift+Suppr, F2) ; dans le navigateur, Trier par (Nom, Taille avec taille des dossiers, Date, Extension), champ Nom du fichier (chemins, motifs), F5, Espace Lecture / Pause, recherche par lettre, Shift+Haut / Bas, tri et type gardés ; Insertion > Insérer des mesures vides (comme Insert Time de Sonar : position, nombre, Mesures / Battements / Ticks / Secondes / Frames, pistes sélectionnées ou courante, notes et clips coupés, boucle, limiteurs et tempos décalés au choix, un Undo) ; aussi dans l'éditeur MIDI, sur la piste de l'éditeur ; listes des pistes, de l'éditeur MIDI et du navigateur lues par Orca à chaque frappe, bip aux bornes, même sélection Shift+flèches (1re frappe ou changement de sens sur la ligne du curseur, sélection ou retrait) et Shift+Espace, marque « * » ; filtre par canal et Série de contrôleurs, ordre des boutons de GTK partout et messages lus par Orca ; Couper avec silence (Ctrl+X) et Couper sans silence (Ctrl+D) sur la plage des limiteurs (le droit exclu), Effacer sans presse-papier, Coller qui remplace la plage copiée, refus pendant la lecture et l'enregistrement sans rien arrêter, plage annoncée, presse-papier de session copié / collé entre projets (clips copiés) ; dans l'éditeur MIDI : Couper avec / sans silence, Effacer, Copier, Coller qui remplace et Coller par fusion sur les lignes sélectionnées ou la plage des limiteurs, Afficher seulement la plage des limiteurs (Ctrl+H), Insérer sans avancer sur Ctrl+U et Alt+I au menu Insertion, noms des notes « 36: C2 » (60 = C4) et note jouée des notes de grille, Entrée / Ctrl+Entrée / Shift+Entrée du clavier virtuel, Numpad 0 qui joue sans bouger | en cours |

---

## Stack technique

| Rôle | Bibliothèque |
|---|---|
| GUI | `wxPython` |
| Audio (kit et synthé) | `sounddevice` + `numpy` (SoundDeviceDriver — seul driver utilisé par l'application) |
| Audio (ancien driver, optionnel) | `pygame.mixer` (PygameDriver) — non requis pour lancer l'application, plus testé depuis la Phase 8 étape 17c1 ; utilisé seulement par `tools/bench_latency.py` |
| Pitch shifting | `pyrubberband` (bindings Python de Rubber Band C++) |
| Lecture WAV | `soundfile` |
| Traitement audio | `numpy` |
| MIDI in/out | `rtmidi` (via `python-rtmidi`) |
| Fichiers MIDI (.mid) | `mido` — export du pattern (Phase 7 étape 10h1), import (Phase 7 étape 18b1) |
| Banques SF2/SF3 | `libfluidsynth` par ctypes (paquet Debian `libfluidsynth3`, Phase 7 étape 17) |
| Instruments SFZ | `libsfizz` par ctypes — pas dans Debian 13, compilée et installée dans `~/.local` : procédure dans `docs/sfizz_build.md` (Phase 8 étape 7) ; facultative, comme `libfluidsynth` |
| Effets (futur) | `pedalboard` (Spotify) |

---

## Structure du projet

```
groovyboxit/
├── changeLog             # Ce qui a changé, une entrée par étape, la plus récente en haut (Phase 9 étape 8)
├── main.py               # Point d'entrée
├── requirements.txt      # Dépendances (pip3 install -r requirements.txt --break-system-packages)
├── src/
│   ├── app_config.py     # data/config.json + preferences.json, chemins configurables
│   ├── bend_log.py       # Traces pitch bend dans bend_log.txt (si GROOVY_BEND_LOG=1)
│   ├── loop_manager.py   # LoopManager + LoopWindow : fenêtre de boucle pattern
│   ├── main.py           # Point d'entrée secondaire (importé par main.py racine)
│   ├── metronome.py      # Classe Metronome isolée
│   ├── note.py           # Utilitaires note MIDI
│   ├── pattern.py        # Données pattern : grille, _tape (TapeEvent G/K/P)
│   ├── project_manager.py # Chargement/sauvegarde .gvp (JSON)
│   ├── quantize_manager.py # QuantizeManager : quantisation grille/tape, double/halve
│   ├── record_modes.py   # Options de l'enregistrement : table des modes (extensible), options du projet (Phase 8 étape 16b1)
│   ├── rack.py           # Rack 16 slots + InstrumentType
│   ├── ripple.py         # Mode Ripple, auto-décalage (données, sans wx) : modes, targets, plan_cut / apply_cut (longueur, tempos, boucle, limiteurs), plan_push / apply_push, plages poussées par un collage (Phase 9 étape 30c1) ; suite mise de côté pendant une prise : rec_set_aside, rec_recorded, rec_restore, rec_length, rec_put_back (30e1)
│   ├── song.py           # Données Song : séquence ordonnée de patterns ; segments figés pour l'export (Phase 8 étape 2b1)
│   ├── tempo_map.py      # TempoMap : carte de tempo, pas ↔ secondes (Phase 7 étape 19)
│   ├── track_editor.py   # TrackEditor : sélection multi-pistes, limiteurs, clipboard
│   ├── track_effects.py  # Chaîne d'effets d'une piste (données) : défaut, normalize, sync_chain vers effects.Chain (Phase 9 étape 11d1)
│   ├── media_insert.py   # Insérer un media (données, sans wx) : plan_insert, apply_plan, merge_tempos (Phase 9 étape 21d1)
│   ├── time_insert.py    # Insérer des mesures vides (données, sans wx) : steps_for, plan_insert_time, apply_insert_time (Phase 9 étape 24b1)
│   ├── time_remove.py    # Couper avec / sans silence, effacer, copier une plage (données, sans wx) : range_of, plan_remove, apply_remove, clipboard_parts (Phase 9 étape 28c1)
│   ├── controller_series.py # Série de contrôleurs (données, sans wx) : series_points, plan_series, apply_series ; CC, Pitch Bend, Program Change, courbes (Phase 9 étape 26d1)
│   ├── track_freeze.py   # Gel des pistes (données) : contenu mis de côté, normalize, clips mis de côté repointés (Phase 9 étape 16d1)
│   ├── track_router.py   # Routage piste→slot→SynthEngine, dispatch audio
│   ├── undo_manager.py   # UndoManager : historique annulations/rétablissements
│   ├── voice_manager.py  # Volume, pan, mute, solo, durée par pad
│   ├── audio/            # Audio (Phase 8 étape 8) : pilotes, mixage, sons, moteurs, export WAV
│   │   ├── track_audio_clips.py # TrackAudioMixin : lecture des clips audio des pistes audio (Phase 8 étape 14d1)
│   │   ├── audio_preview.py  # Préécoute des traitements : StemPlayer, stems alignés joués par le pilote, gains en direct (Phase 9 étape 6f1)
│   │   ├── audio_process.py  # Traitements des clips : portée (limiteurs, pas → échantillons), nouveau fichier WAV float 32 bits (Phase 9 étape 6d1)
│   │   ├── audio_takes.py    # Prises audio : dossier Audios, noms, WAV 24 bits, copie à Enregistrer sous (Phase 8 étape 14b1)
│   │   ├── audio_beep.py     # Bips en dents de scie, module autonome : ALERT (alertes, questions), CONFIRM (Phase 8 étape 20b1)
│   │   ├── input_monitor.py  # InputMonitor : entrée rejouée dans le mix (tampon circulaire, gain de piste) (Phase 8 étape 20d1)
│   │   ├── audio_recorder.py # AudioRecorder : prise audio (flux d'entrée, datation, WAV 24 bits), placement compensé (Phase 8 étape 14f1)
│   │   ├── audio_export.py   # Export audio WAV : rendu hors temps réel, limiteur, LUFS-I (Phase 8 étape 1) ; song et stems (étape 2)
│   │   ├── render_job.py     # Rendu en tâche de fond : RenderJob (fil, avancement, annulation), sans wx, portable C/C++ (Phase 9 étape 20d1)
│   │   ├── audio_sampler.py  # AudioSampler : boucle, crossfade, ADSR, pitch shifting
│   │   ├── audio_tools.py    # Détection de points de bouclage (AudioTools)
│   │   ├── pygame_driver.py  # PygameDriver : ancien backend pygame.mixer, gardé pour plus tard, hors des tests (Phase 8 étape 17)
│   │   ├── sfz_sources.py    # Sources de programmes SFZ (.sfz, .bank.xml, dossier, .sfzbank.json), liste, composition (Phase 8 étape 7)
│   │   ├── sound_cache.py    # Cache disque sons pré-calculés (.npz sha256)
│   │   ├── sound_device_driver.py # Mixer (mélange sans carte son) et SoundDeviceDriver (Mixer + PortAudio)
│   │   ├── mixer_buses.py    # Bus du Mixer : un par piste, chaîne d'effets, sortie (bus de groupe), sources par bus et par canal MIDI (Phase 9 étape 12b1)
│   │   ├── sound_manager.py  # Lecture WAV : kits, note_map, pad_sound
│   │   ├── synth_engine.py   # Moteur synthé : chargement patch, pitch shifting, cache
│   │   └── engines/          # Moteurs de banque (Phase 7 étape 17) et SFZ (Phase 8 étape 7)
│   │       ├── bank_engine.py      # BankEngine : interface (emplacements, canaux, rendu)
│   │       ├── fluidsynth_engine.py # FluidSynthEngine : FluidSynth par ctypes (SF2/SF3), une paire stéréo par canal (12b1) ; démonstration --bus
│   │       └── sfizz_engine.py      # SfzEngine : sfizz par ctypes (SFZ), une instance par canal, rendue au bus de son canal (12b1)
│   ├── devices/          # Paquet AUTONOME (sans import de l'appli) : périphériques audio / MIDI (Phase 8 étape 11)
│   │   ├── __init__.py
│   │   ├── __main__.py   # python3 -m devices : liste, --tone, --input, --note, --listen
│   │   ├── audio_device.py # Pilotes et périphériques PortAudio par nom, La 440 Hz, crête d'une entrée
│   │   └── midi_device.py  # Ports MIDI par nom, plusieurs entrées ensemble, sorties, A4, prochaine note
│   ├── menukeys/         # Paquet AUTONOME (wx + ctypes, sans import de l'appli) : clavier d'une barre de menus GTK3 (Phase 9 étape 2b3)
│   │   ├── __init__.py   # enable(frame, accels, letters, taken, dimmed, bell) → MenuKeys : mode barre (Alt seul, F10, Alt+lettre, lettre seule), alternance, Échap
│   │   ├── __main__.py   # python3 -m menukeys : fenêtre de démonstration
│   │   ├── gtk_menu.py   # Accès GTK par ctypes : raccourcis affichés sans être enregistrés, lettres, rappels des menus, Alt seul
│   │   └── keys.py       # key_event, accel_of, gtk_accel (« Ctrl+Shift+S »)
│   ├── mediabrowser/     # Paquet AUTONOME (wx + ctypes, sans import de l'appli) : navigateur de medias accessible (Phase 9 étape 21b1)
│   │   ├── __init__.py   # MediaBrowserDialog, listing exporté
│   │   ├── __main__.py   # python3 -m mediabrowser [dossier] [--soundfont f.sf2] [--device n] : démonstration avec la pré-écoute de mediapreview, Ok / Annuler, réglages dans ~/.config/mediabrowser/settings.json (22f1)
│   │   ├── dialog.py     # MediaBrowserDialog : Entrée / Retour arrière, Shift+Espace / Ctrl+A / Ctrl+Shift+A, Type de fichiers, bouton d'action, case ; filtre par format audio (MP3 si libsndfile le lit, 21f2) ; dossiers « Drums/ », bouton Ok, pré-écoute (previewer=) dans tous les champs : Ctrl+Espace, Ctrl+P, Shift+W, Droite / Gauche ±1 s, Ctrl+Droite / Gauche ±5 s, < / >, ( / ) tempo MIDI, Lecture automatique Ctrl+B selon l'état retenu, Boucler Ctrl+L, Volume en liste, ligne d'état « Play: 0:05 / 0:11 » (22f1)
│   │   ├── filecmds.py   # Commandes de fichiers de la liste (mixin) : Ctrl+C / X / V, Suppr corbeille, Shift+Suppr définitif, F2 (22h1)
│   │   ├── filedialogs.py # Dialogues Nom déjà pris et Renommer, confirmations (22h1)
│   │   ├── fileops.py    # Opérations de fichiers sans wx (portable C/C++) : copier / déplacer avec question au nom pris et fusion, corbeille (send2trash s'il est installé, sinon règle freedesktop sous Linux), supprimer, renommer, presse-papier interne (22h1)
│   │   ├── gtk_cursor.py # Curseur clavier d'une ListBox GTK (copie autonome de ui/gtk_listbox)
│   │   └── listing.py    # Contenu d'un dossier sans wx (portable C/C++) : dossiers puis medias, tri naturel, Tous les fichiers ; AUDIO_FORMATS, without (21f2)
│   ├── mediapreview/     # Paquet AUTONOME (numpy, soundfile, mido, libfluidsynth, sounddevice ; sans wx ni import de l'appli, orienté C/C++) : pré-écoute de medias en streaming (Phase 9 étape 22b1)
│   │   ├── __init__.py   # Preview, SoundDeviceOutput, AudioStream, StreamReader exportés
│   │   ├── __main__.py   # python3 -m mediapreview fichier [--device n] [--loop] [--soundfont f.sf2] : démonstration en terminal
│   │   ├── core.py       # Preview : transport (lecture, pause, arrêt, saut ±5 s, boucle), render / mix_into, rééchantillonnage linéaire ; fichiers MIDI par MidiSource (22d1)
│   │   ├── fluidsynth.py # Liaison ctypes minimale de libfluidsynth 2 / 3 : Synth sans pilote (write_float), soundfont chargée une fois, find_soundfont (22d1)
│   │   ├── midi_source.py # MidiSource : fichier MIDI en événements datés, son fabriqué bloc par bloc, saut avec état des canaux rejoué, queue d'une seconde, boucle (22d1)
│   │   ├── output.py     # SoundDeviceOutput : seule sortie qui ouvre un flux, périphérique au choix (Sortie Matériel plus tard)
│   │   └── stream.py     # AudioStream : streaming par blocs dans une réserve préallouée, un fil de lecture pour tous les flux, head, fenêtre start / length (réutilisable par l'appli)
│   ├── effects/          # Paquet AUTONOME (numpy seul, portable C/C++) : effets en temps réel, chaîne en série par piste (Phase 9 étape 11b1)
│   │   ├── __init__.py   # EffectType (open / process / set_param / reset / close), register (effets externes), registre, Chain (bypass, fondus)
│   │   ├── __main__.py   # python3 -m effects entree.wav sortie.wav EFFET[:p=v,…] … (bloc par bloc, WAV float 32 bits), --list, --tail
│   │   ├── _dsp.py       # dB, rampe de gain, passe-bas à un pôle (forme close par morceaux)
│   │   ├── _params.py    # Vérification des paramètres (format de src/process/)
│   │   ├── amplifier.py  # Amplifier : gain en dB (−60..+24), lissé
│   │   ├── chorus.py     # Chorus : retard modulé par un LFO (90° entre canaux), interpolation linéaire
│   │   ├── delay.py      # Simple Delay : ligne circulaire de 2 s, réinjection, mélange
│   │   └── distortion.py # Distortion : saturation douce (tanh) / dure, tonalité, niveau, mélange
│   ├── process/          # Paquet AUTONOME (numpy seul, portable C/C++) : traitements audio du menu Traitement > Audio (Phase 9 étape 6b1)
│   │   ├── __init__.py   # Registre : names, get, label_of, params_of, defaults, check_params, run
│   │   ├── __main__.py   # python3 -m process TRAITEMENT entree.wav sortie.wav --PARAM V (WAV float 32 bits), --list
│   │   ├── fade.py       # Fondu / Enveloppe : Fade In / Out linéaire, exponentiel, exponentiel inverse
│   │   ├── gain.py       # Gain en dB (−60..+24), éléments +3 dB / −3 dB (PRESETS)
│   │   ├── normalize.py  # Normaliser : crête visée en dBFS (−0,1 par défaut)
│   │   └── reverse.py    # Inverser
│   ├── midi/             # MIDI (Phase 7 étape 3, export en Phase 7 étape 10, import en Phase 7 étape 18)
│   │   ├── midi_constants.py # Noms CC, GM, kits GM2 ; guess_gm_program
│   │   ├── midi_editor.py    # MidiEditor : logique événements MIDI (lecture, édition)
│   │   ├── midi_export.py    # Export du pattern ou d'un song en fichier .mid (mido, SMF type 1)
│   │   ├── midi_import.py    # Import d'un fichier .mid en pattern (Phase 7 étape 18b1)
│   │   ├── midi_manager.py   # Connexion ports MIDI in/out
│   │   ├── midi_parser.py    # Décodage des messages MIDI temps réel
│   │   └── track_midi_out.py # TrackMidiOutMixin : sortie MIDI externe des pistes (Phase 8 étape 12b1)
│   ├── player/           # Séquenceur DrumPlayer (Phase 7 étape 8)
│   │   ├── drum_player.py  # DrumPlayer : état (__init__), propriétés, délégations quantisation
│   │   ├── dp_transport.py # Mixin : thread, play/stop/pause, song, click, BPM
│   │   ├── dp_position.py  # Mixin : position du playhead, statut, déplacements
│   │   ├── dp_playback.py  # Mixin : boucle de lecture _run_thread et ses 3 étapes
│   │   ├── dp_live.py      # Mixin : jeu live des pads, Note Repeat, volume, pan
│   │   ├── dp_recording.py # Mixin : enregistrement (record_*), positions de capture
│   │   ├── dp_erase.py     # Mixin : mode Erase
│   │   └── tape_events.py  # Événements de _tape et jeu, partagés par la lecture et l'export audio (Phase 8 étape 1d1)
│   └── ui/
│       ├── dialogs.py          # Boîtes de dialogue (explorateur)
│       ├── dialogs_bank.py     # BankSlotDialog : fichier et emplacement d'un slot Banque
│       ├── dialogs_sfz.py      # SfzSlotDialog (source et gain d'un slot Synth SFZ), SfzBankDialog (composer une banque SFZ)
│       ├── dialogs_properties.py # Boîtes de propriétés (Pad, Track, Pattern, GridDialog)
│       ├── dialogs_audio_process.py # Dialogue d'un traitement audio : champs tirés de la description, Ctrl+P préécoute, Ctrl+B Bypass, F3 / F4 (Phase 9 étape 6f1)
│       ├── dialogs_effects.py # AddEffectDialog : « Ajouter un effet… » (Ctrl+Shift+F), effets disponibles / de la piste, Ajouter, Supprimer, Paramètres…, history() pour l'Undo (Phase 9 étape 11f1) ; EffectParamsDialog : « Paramètres des effets… » (Ctrl+F), valeur, bypass, lecture, boucle, Mute / Solo (11h1)
│       ├── dialogs_menu.py     # Dialogues des menus : Régler…, Choisir un pattern, Redimensionner, Régler le tempo (Phase 9 étape 3d1)
│       ├── dialogs_preferences.py # PreferencesDialog : Préférences à onglets (Alt+Shift+P)
│       ├── prefs_hardware.py   # HardwarePage : onglet Matériel (pilote, entrées et sorties audio / MIDI)
│       ├── dialogs_simple.py   # Boîtes simples (GenRow, Save, Rename…)
│       ├── ui_beep.py          # Bip des boîtes d'alerte et de question depuis toute fenêtre (Phase 8 étape 20b1)
│       ├── dialogs_tempo.py    # TempoDialog (Alt+Shift+T) et TempoEditDialog
│       ├── dialogs_insert_time.py # Dialogue Insérer des mesures vides (positions, nombre, unités, cases Décaler ; Phase 9 étape 24d1)
│       ├── dialogs_insert_event.py # Dialogue Insérer un événement (type, champs du type, canal, position ; Phase 9 étape 26b4)
│       ├── dialogs_media.py    # MidiInsertDialog : insertion de fichiers MIDI, case « Insérer aussi le tempo du fichier » (Phase 9 étape 21f1)
│       ├── dialogs_temporal.py # Boîtes temporelles (LoopSelectDialog, GotoDialog, QuantizeDialog)
│       ├── gtk_listbox.py      # select_with_cursor : sélection d'une ListBox qui place aussi le curseur clavier GTK (Phase 8 étape 5d2)
│       ├── gtk_spin.py         # install : tous les champs numériques à Bas = augmente, Haut = diminue (feuille de style GTK, Phase 9 étapes 19b1, 19e1)
│       ├── menu_bar.py         # Barre de menus : description unique MENUS, construction par fenêtre, éléments « (Indisponible) », actions (Phase 9 étape 1b1)
│       ├── key_handler_alt.py  # Raccourcis Alt+*
│       ├── key_handler_chars.py # Raccourcis caractères (H, R, E, Q…)
│       ├── key_handler_ctrl.py # Raccourcis Ctrl+*
│       ├── key_handler_navigation.py # Navigation (flèches, Home/End, PgUp/Dn)
│       ├── key_handler_numpad.py # Pavé numérique
│       ├── key_manager.py      # Gestion clavier (dispatch vers mixins)
│       ├── key_transport.py    # Raccourcis transport partagés (Play, Stop, Goto…)
│       ├── main_window.py      # Fenêtre principale (mixins)
│       ├── midi_editor_window.py # Fenêtre Éditeur MIDI (Alt+4)
│       ├── midi_handler_window.py # Logique MIDI (séparée de MainWindow)
│       ├── mw_devices.py       # Mixin MainWindow : périphériques MIDI (démarrage, F12, tests), HardwareAccess
│       ├── mw_add_tracks.py    # Mixin MainWindow : ajout (Ctrl+Shift+T) et suppression (Suppr) de pistes, Undo, état de la fenêtre décalé (Phase 9 étape 15d1)
│       ├── mw_media.py         # Mixin MainWindow : Insertion > Insérer un media… (navigateur mediabrowser, copie WAV, dialogue MIDI, Undo ; Phase 9 étape 21f1 ; pré-écoute mediapreview sur le Mixer, réglages gardés, 22j1 ; tri et type de fichiers gardés, 23h1)
│       ├── mw_edit_range.py    # Mixin MainWindow : Copier, Couper avec / sans silence, Effacer sans presse-papier, Coller sur la plage des limiteurs (refus, Undo, annonces, clips entre projets ; Phase 9 étape 28d1)
│       ├── mw_insert_time.py   # Mixin MainWindow : Insertion > Insérer des mesures vides… (time_insert, limiteurs, un Undo, annonce ; Phase 9 étape 24d1)
│       ├── mw_insert_event.py  # Mixin MainWindow : Insertion > Insérer un événement… (fenêtre principale et éditeur MIDI ; Phase 9 étape 26b4)
│       ├── mw_freeze.py        # Mixin MainWindow : Piste > Rendu / Gel des pistes (stems, gel, dégel, rendu en une seule piste : 18d1), verrou des pistes gelées (Phase 9 étape 16f1)
│       ├── mw_audio_monitor.py # Mixin MainWindow : monitoring de l'entrée audio, F8 (Phase 8 étape 20d1)
│       ├── mw_effects.py # Mixin MainWindow : menu Effets (Appliquer, Audio, cases Activer / Bypass F9 / Ctrl+F9), chaîne de la piste monitorée (Phase 9 étape 11d1)
│       ├── mw_audio_process.py # Mixin MainWindow : menu Traitement > Audio (pistes visées, limiteurs, Undo ; éléments directs 6d1, dialogues et préécoute AudioPreview 6f1)
│       ├── mw_audio_rec.py     # Mixin MainWindow : enregistrement d'une prise audio sur la piste audio courante (Phase 8 étape 14f1)
│       ├── mw_record_options.py # Mixin MainWindow : Options de l'enregistrement, Ctrl+Shift+R (Phase 8 étape 16b1)
│       ├── mw_limiters.py      # Mixin MainWindow : limiteurs dans le projet et l'Undo, dialogue Ctrl+Shift+I (Phase 9 étape 3g4)
│       ├── mw_menu_actions.py  # Mixin MainWindow : éléments de menus par méthode, quel que soit le focus (Phase 9 étape 3b1)
│       ├── mw_midi_editor.py   # Mixin MainWindow : ouverture éditeur MIDI
│       ├── mw_pads.py          # Mixin MainWindow : pads et grille
│       ├── mw_patterns.py      # Mixin MainWindow : gestion patterns
│       ├── mw_project.py       # Mixin MainWindow : projet (sauvegarde, chargement)
│       ├── mw_songs.py         # Mixin MainWindow : fenêtre Songs
│       ├── mw_tempo.py         # Mixin MainWindow : tempos du pattern (dialogue, Undo)
│       ├── mw_tracks.py        # Mixin MainWindow : pistes et dispatch
│       └── song_window.py      # Fenêtre Songs (Alt+5)
├── data/
│   ├── config.json       # Chemins configurables (voir §Configuration)
│   ├── kits/             # Fichiers kit JSON (ex. tr_707.json)
│   ├── presets/          # Presets JSON (ex. preset_01.json)  [ancien format]
│   └── PROJECTS/         # Projets .gvp (ex. project_01.gvp)
├── media/                # Sons drum par défaut (1.wav … 16.wav) + métronome
├── pytest.ini            # Configuration de pytest : testpaths, marques slow / audio / gui (Phase 8 étape 17b1)
├── tools/
│   ├── bench_latency.py      # Comparaison latence PygameDriver vs SoundDeviceDriver
│   ├── check_changelog.py    # Vérifie que changeLog a une entrée par tag d'étape, dans l'ordre, qui nomme son tag (Phase 9 étapes 8h1, 10c1)
│   ├── check_specs_tests.py  # Vérifie que SPECS.md liste tous les tests/test_*.py
│   ├── tests.sh              # Tests en trois niveaux : -b, -i, -a (--basic, --intermediate, --advanced) (Phase 8 étape 17b1, options 20e2)
│   ├── diag_loop.py          # Diagnostic points de bouclage
│   ├── extract_gm_drums.py   # Script extraction drums GM depuis FluidSynth
│   ├── extract_instruments_sf2.py # Exporteur général d'instruments SF2
│   ├── extract_organ_sf2.py  # Extraction samples orgue depuis SF2
│   ├── find_loop_points.py   # Détection points de bouclage
│   └── sfizz_probe.py        # Essai de libsfizz par ctypes (Phase 8 étape 7a1)
├── docs/
│   ├── accessibility_orca_gtk.md  # Astuces et recettes d'accessibilité (Orca, GTK) (Phase 9 étapes 26h1, 27d1)
│   ├── sfizz_build.md    # Compiler et installer libsfizz, de A à Z
│   └── shortcuts.md      # Liste des raccourcis clavier
└── tests/
    ├── test_add_remove_tracks.py
    ├── test_add_tracks_window.py
    ├── test_all.sh
    ├── conftest.py
    ├── gtk_keys.py       # touches GDK avec code matériel et clavier ; call_between_menus (menus GTK : test_menukeys, test_menu_bar)
    ├── test_app_config.py
    ├── test_app_launch.py
    ├── test_apply_effects.py
    ├── test_audio_export.py
    ├── test_audio_export_ui.py
    ├── test_audio_beep.py
    ├── test_audio_clips_playback.py
    ├── test_audio_device.py
    ├── test_audio_preview.py
    ├── test_audio_process.py
    ├── test_audio_loop_recording.py
    ├── test_audio_recording.py
    ├── test_audio_tracks_data.py
    ├── test_audio_sampler.py
    ├── test_auto_input_mode.py
    ├── test_bank_dialogs.py
    ├── test_bank_slot.py
    ├── test_bend_log.py
    ├── test_buttons_order.py
    ├── test_cc_event_edit_dialog.py
    ├── test_check_changelog.py
    ├── test_check_specs_tests.py
    ├── test_controller_series.py
    ├── test_controller_series_window.py
    ├── test_edit_range_window.py
    ├── test_effects.py
    ├── test_engine_options.py
    ├── test_event_clipboard.py
    ├── test_midi_editor_cut_window.py
    ├── test_midi_editor_note_names.py
    ├── test_midi_editor_pitch_order.py
    ├── test_midi_editor_range_only.py
    ├── test_event_filter_dialog.py
    ├── test_event_filter_channels.py
    ├── test_exclusive_mute_solo.py
    ├── test_explorer_actions.py
    ├── test_export_effects.py
    ├── test_explorer_dialog.py
    ├── test_fluidsynth_engine.py
    ├── test_gm_program.py
    ├── test_gm_slot_export.py
    ├── test_grid_notes_128.py
    ├── test_input_monitor.py
    ├── test_insert_time_window.py
    ├── test_insert_event.py
    ├── test_isolated_projects.py
    ├── test_key_manager.py
    ├── test_kit_channel_migration.py
    ├── test_live_limiter.py
    ├── test_live_volume_pan.py
    ├── test_live_take.py
    ├── test_limiters.py
    ├── test_load_project_cache.py
    ├── test_loop_points_pattern.py
    ├── test_loop_end_excluded.py
    ├── test_loop_points_player.py
    ├── test_loop_select_dialog.py
    ├── test_loop_undo.py
    ├── test_master_mix.py
    ├── test_master_stage.py
    ├── test_master_export.py
    ├── test_master_track.py
    ├── test_menu_bar.py
    ├── test_menu_items.py
    ├── test_menukeys.py
    ├── test_mediabrowser.py
    ├── test_mediabrowser_files.py
    ├── test_mediabrowser_keys.py
    ├── test_mediabrowser_name.py
    ├── test_mediabrowser_preview.py
    ├── test_mediabrowser_sort.py
    ├── test_media_browse_prefs_app.py
    ├── test_media_insert.py
    ├── test_media_insert_window.py
    ├── test_media_preview_app.py
    ├── test_mediapreview.py
    ├── test_mediapreview_midi.py
    ├── test_message_dialogs.py
    ├── test_mixer_buses.py
    ├── test_midi_device.py
    ├── test_midi_constants.py
    ├── test_midi_editor.py
    ├── test_midi_editor_filter.py
    ├── test_midi_editor_lists.py
    ├── test_midi_editor_window.py
    ├── test_midi_export.py
    ├── test_midi_export_mix.py
    ├── test_midi_export_ui.py
    ├── test_midi_import.py
    ├── test_midi_import_ui.py
    ├── test_midi_handler_window.py
    ├── test_midi_manager.py
    ├── test_midi_parser.py
    ├── test_midi_virtual_keyboard.py
    ├── test_mix_undo.py
    ├── test_mixer.py
    ├── test_multitrack.py
    ├── test_mute_groups.py
    ├── test_note_cuts.py
    ├── test_overdub_recording.py
    ├── test_pad_properties_dialog.py
    ├── test_pattern.py
    ├── test_pattern_grid_api.py
    ├── test_pattern_properties_bug.py
    ├── test_pattern_properties_dialog.py
    ├── test_pattern_serialization.py
    ├── test_playback_loop.py
    ├── test_playback_rewind.py
    ├── test_post_fader.py
    ├── test_preferences.py
    ├── test_preferences_dialog.py
    ├── test_preferences_effects.py
    ├── test_prefs_hardware.py
    ├── test_process.py
    ├── test_quantize.py
    ├── test_quantize_notes.py
    ├── test_rack_mode.py
    ├── test_rack_mode_ui.py
    ├── test_record_mpc.py
    ├── test_record_options.py
    ├── test_rename.py
    ├── test_render_background.py
    ├── test_render_copy.py
    ├── test_render_job.py
    ├── test_render_single_track.py
    ├── test_render_single_window.py
    ├── test_render_zone.py
    ├── test_ripple.py
    ├── test_ripple_window.py
    ├── test_save_confirm_dialog.py
    ├── test_sfizz_engine.py
    ├── test_sfz_dialogs.py
    ├── test_sfz_slot.py
    ├── test_sfz_sources.py
    ├── test_sixteen_tracks.py
    ├── test_song.py
    ├── test_song_export_ui.py
    ├── test_song_segments.py
    ├── test_song_serialization.py
    ├── test_sound_cache.py
    ├── test_sound_device_driver.py
    ├── test_signature.py
    ├── test_signature_ui.py
    ├── test_sound_manager.py
    ├── test_step_duration.py
    ├── test_synth_engine.py
    ├── test_synth_utils.py
    ├── test_tap_tempo.py
    ├── test_tape.py
    ├── test_tempo_dialog.py
    ├── test_tempo_map.py
    ├── test_tempo_playback.py
    ├── test_time_insert.py
    ├── test_time_remove.py
    ├── test_track_buses.py
    ├── test_track_channels.py
    ├── test_track_channel_follow.py
    ├── test_track_list_nav.py
    ├── test_track_midi_out.py
    ├── test_track_midi_ports.py
    ├── test_track_editor.py
    ├── test_track_effects.py
    ├── test_freeze_window.py
    ├── test_gtk_spin.py
    ├── test_track_freeze.py
    ├── test_track_properties_dialog.py
    ├── test_track_router.py
    ├── test_track_select_dialog.py
    ├── test_transport.py
    ├── test_undo_clean_point.py
    ├── test_undo_manager.py
    ├── test_variable_tracks.py
    └── test_voice_manager.py
```

---

## Configuration (`data/config.json`) et Préférences

**Deux fichiers** (Phase 8 étape 10) : `data/config.json` (suivi par
git) donne les **valeurs par défaut** et n'est jamais écrit par l'appli ;
`~/.config/groovyboxit/preferences.json` (variable `GROOVYBOXIT_PREFS`
pour un autre fichier ; les tests la pointent vers un fichier temporaire)
garde les **réglages de l'utilisateur**, écrits par le dialogue des
Préférences, et l'emporte clé par clé. Une valeur égale à sa valeur par
défaut est retirée du fichier ; les clés inconnues sont gardées ; un
fichier illisible est ignoré à la lecture et gardé en `.bak` à
l'écriture ; écriture par fichier temporaire et renommage.

### Dialogue des Préférences (Alt+Shift+P)

Depuis la fenêtre principale, l'éditeur MIDI et la fenêtre Songs.
Onglets **Général**, **Matériel**, **Audio**, **Midi**, **Traitement**
(Phase 9 étape 7d1), **Projet**, **Raccourcis** et **Divers** (plus tard). Focus sur l'onglet :
Gauche / Droite = onglet voisin ; Ctrl+Tab / Ctrl+Shift+Tab = onglet
suivant / précédent depuis n'importe quel champ (en boucle, focus remis
sur l'onglet). Ok / Annuler / Appliquer : seuls les réglages changés
sont écrits. Bouton **« Valeurs par défaut »** au bas des onglets
réglables : les champs de l'onglet seul reviennent aux valeurs de
`config.json`, sans rien appliquer.

| Onglet | Réglage | Clé | Effet |
|---|---|---|---|
| Général | Au démarrage : Ouvrir le dernier projet / Nouveau projet | `startup` (`"last"` / `"new"`) ; `last_project` retenu par Ctrl+O, l'Explorateur, Ctrl+S, Ctrl+Shift+S | au lancement ; dernier projet introuvable → `project_01.gvp` |
| Général | Autoplay de la grille et des pads | `autoplay` | immédiat |
| Général | Autoplay de l'Explorateur | `explorer_autoplay` | gardé ; l'audition est à construire |
| Matériel | Pilote audio (ALSA, OSS…) | `audio_hostapi` (vide = pilote de la sortie par défaut) | immédiat |
| Matériel | Entrées audio (cases) | `audio_inputs` | entrées proposées aux pistes audio ; la première sert si la piste n'en a pas (étape 14) |
| Matériel | Sorties audio (cases), Sortie principale | `audio_outputs`, `audio_main_output` | immédiat : le mix passe par la sortie principale (flux rouvert) |
| Matériel | Entrées MIDI (cases) | `midi_inputs` | immédiat ; ouvertes ensemble au démarrage |
| Matériel | Sorties MIDI (cases) | `midi_outputs` (défaut : « Synthé FluidSynth ») | immédiat ; envoi des pistes à l'étape 12 |
| Audio | Limiteur à l'écoute | `live_limiter` | immédiat |
| Audio | Moteur FluidSynth, Moteur sfizz | `fluidsynth`, `sfizz` | au prochain lancement (annoncé) |
| Audio | Gains FluidSynth et sfizz (en dixièmes) | `fluidsynth_gain`, `sfizz_gain` | immédiat |
| Audio | Volume et pan globaux d'un nouveau projet | `master_volume`, `master_pan` | prochain nouveau projet |
| Audio | Compensation de latence en ms (enregistrement audio) | `audio_latency_ms` (−1000..1000, défaut 0) | prochaine prise : ajoutée à la latence de sortie du flux |
| Midi | Sélection de banque (GS / MMA) | `midi_bank_select` | au prochain lancement (annoncé) |
| Traitement | Fusionner les clips avant Traitement | `process_merge_clips` (défaut false) | au prochain traitement ou Ctrl+P (Phase 9 étape 7f1) |
| Traitement | Inverser chaque clip séparément | `process_reverse_separately` (défaut false : le passage retourné comme un tout) | au prochain traitement ou Ctrl+P |
| Traitement | Normaliser avec un seul gain pour tous les clips | `process_normalize_one_gain` (défaut false : chaque clip à la crête visée) | au prochain traitement ou Ctrl+P |
| Traitement | Format des fichiers traités : WAV float 32 bits / WAV 24 bits | `process_file_format` (`"float"` défaut / `"pcm24"`) | au prochain traitement ou Ctrl+P |
| Traitement | Raideur des fondus exponentiels (1 à 10) | `process_fade_curve` (défaut 5) | au prochain traitement ou Ctrl+P |
| Projet | Projets de l'appli (démos) | `app_projects_dir` (défaut `<racine>/projects`) | immédiat |
| Projet | Projets de l'utilisateur | `projects_dir` | immédiat |
| Projet | Banques de l'appli | `app_banks_dir` (défaut `<racine>/banks` : `KITS`, `PATCHS`, `SAMPLES`, `sf2`, `sfz`) | immédiat |
| Projet | Banques de l'utilisateur | `user_banks_dir` (défaut : parent du dossier des projets, `/home/com/groovybox`) | immédiat |

**Dossiers des banques de l'utilisateur** : sous `user_banks_dir`,
`KITS`, `PATCHS`, `SAMPLES` (clés `kits_dir`, `patches_dir`,
`samples_dir` absentes) et `banks/sf2`, `banks/sfz` (défauts de
`soundfonts_dir` et `sfz_dir`). Tant que `banks/sf2` ou `banks/sfz`
manque, l'ancien dossier sert (`/usr/share/sounds/sf2`, `media/sfz`).
**Explorateur** : dossier de l'utilisateur s'il existe, sinon celui de
l'appli, sinon le dossier personnel.

**Fichiers déplacés** : à l'ouverture d'un projet, une soundfont ou une
source SFZ absolue rangée sous un ancien dossier passe au même chemin
dans le nouveau dossier dès que le fichier s'y trouve (même si l'original
du système existe encore) ; un fichier introuvable est cherché par son nom.
Le projet garde le nouveau chemin à son prochain enregistrement.

### Onglet Matériel et périphériques (Phase 8 étape 11)

- **Listes à cases à cocher** (Espace), chacune précédée de
  « **(Aucun)** » (coché quand rien d'autre ne l'est ; le cocher décoche
  tout) : les périphériques cochés sont **ouverts au démarrage** et
  proposés aux pistes (étape 12). Un périphérique coché mais débranché
  reste listé (« — absent ») et coché. Greffons ALSA (`lavrate`,
  `speex`, `upmix`…) et clients rtmidi masqués. Périphériques retrouvés
  **par nom** ; un port MIDI ALSA dont l'adresse finale (« 20:0 ») a
  changé au rebranchement est retrouvé quand même.
- **Sortie principale** : les sorties cochées, ou « Défaut du pilote »
  quand aucune ne l'est.
- **Tester** (ligne sous le curseur, cochée ou non) : sortie audio = La
  440 Hz d'une seconde ; entrée audio = **bip de confirmation** (Phase 8
  étape 20b1 ; attendu jusqu'au bout, pour ne pas être capté), puis 3
  secondes d'écoute, diagnostic avec la **latence d'entrée** annoncée
  (basse à haute) et une estimation de la latence du **monitoring**
  (entrée basse + sortie de l'appli + amorce de 256 échantillons ; Phase 8
  étape 20d1) ; la sortie affiche sa **latence de sortie** ;
  (« silence », « signal bloqué à pleine échelle », « signal présent —
  niveau moyen, crête ») et **réécoute** de ce qui a été capté ; sortie
  MIDI = A4 d'une seconde (« Synthé FluidSynth » : un FluidSynth à part,
  soundfont par défaut) ; entrée MIDI = prochaine note reçue en 5
  secondes. **Détecter** relit les périphériques (audio : flux arrêté le
  temps de relire PortAudio). Résultat dans le champ « Résultat du test »,
  **sans déplacer le focus**.
- **Périphérique introuvable** (au démarrage, Shift+F12,
  Ctrl+Shift+F12, Appliquer) : **boîte bloquante** « Périphérique
  introuvable » avec un bouton Ok, le nom du périphérique et le bip
  d'alerte (joué par l'appli) ; aussi dans la barre d'état.
- **Bips** (Phase 8 étape 20b1, module autonome `audio/audio_beep.py`) :
  deux notes en onde carrée (880 et 1 319 Hz, 0,12 s chacune ; crête 0,15,
  même niveau moyen que les dents de scie à 0,25, possibles par le
  module), jouées
  par la sortie de l'appli (`wx.Bell()` en repli) ; **montant** pour les
  alertes et les questions (périphérique introuvable, prise audio refusée,
  tempo invalide, export audio invalide, « Remplacer ? », « Enregistrer
  avant de… ? »), **descendant** pour une confirmation (départ du test de
  l'entrée audio). Les `wx.Bell()` des butées de navigation restent.
- **Raccourcis MIDI sur F12** (toutes les fenêtres) : **Ctrl+F12** Panic,
  **Shift+F12** connecter / déconnecter les entrées MIDI cochées,
  **Ctrl+Shift+F12** réinitialiser les périphériques MIDI (relire et
  tout rouvrir). La liste « MIDI: » de la fenêtre principale, Alt+M et
  Alt+Shift+M sont retirés.
- **Paquet autonome `src/devices/`** (`audio_device`, `midi_device`,
  aucun import de l'appli, réutilisable ailleurs) ; **`python3 -m
  devices`** (depuis `src/`) liste les pilotes, périphériques et ports ;
  `--tone`, `--input`, `--note`, `--listen` pour les essayer.

### Entrée et sortie MIDI des pistes (Phase 8 étape 12)

- **Propriétés de piste (Alt+Entrée)** : listes « **Entrée MIDI** »
  (« Toutes les entrées », puis les entrées cochées dans l'onglet
  Matériel) et « **Sortie MIDI** » (« Interne (son du slot) », puis les
  sorties externes cochées), entre Slot et Canal ; effet immédiat, Ok
  garde, Annuler remet ; un port qui n'est plus coché reste listé
  (« — absent »).
- **Réglage par pattern**, comme le canal (clés `track_midi_ins` /
  `track_midi_outs` du `.gvp`, noms de ports, "" = « Toutes » /
  « Interne » ; anciens projets : "").
- **Sortie externe** : la piste envoie ses événements au port, sur son
  canal, et son son interne se tait — notes de grille traduites comme à
  l'export (kit → note GM du son du pad, synthé → gamme du clavier,
  banque ou SFZ au canal 10 → 36 + pad), notes KIT / PATCH, CC, Pitch
  Bend, Program Change, volume et pan en CC7 / CC10 ; au départ de la
  lecture : banque, programme, volume, pan ; Stop, Mute / Solo,
  changement de son, Panic : All Notes Off sur les canaux utilisés.
- **Port absent** (débranché, plus coché) : la piste joue le son interne
  de son slot, avec un avertissement une fois par port et par session
  (boîte « Périphérique introuvable » avec bip, barre d'état).
- **Jeu en direct** : la piste courante reçoit une note si son entrée est
  « Toutes les entrées » ou le port d'où vient la note (adresse ALSA
  changée tolérée) ; les Note Off passent toujours.
- **Export** : le fichier MIDI ne garde pas de port ; le rendu WAV joue
  les pistes externes avec leur son interne.

### Pistes audio (Phase 8 étape 14)

- **Type de piste** (propriétés de piste, Alt+Entrée, en tête avec le
  focus) : MIDI (défaut) ou Audio, **par pattern** (clés `track_kinds`,
  `track_audio_ins` du `.gvp`) ; « **Entrée audio** » : entrées cochées
  dans l'onglet Matériel (vide : la première cochée, sinon l'entrée par
  défaut) ; réglages MIDI grisés pour une piste audio. Libellé
  « Track_08 - Audio 1 » (rang parmi les pistes audio).
- **Noms de piste** (F2) : par pattern (clé `track_names`), à part du nom
  des pads ; Undo.
- **Prises** : WAV 24 bits, mono ou stéréo selon l'entrée, dans `Audios/`
  à côté du `.gvp` (ou « Chemin des fichiers audios », clé `audio_dir`),
  nommées `projet_pattern01_piste03_take_001.wav` ; Enregistrer sous :
  « Créer un nouveau dossier pour ce projet » (cochée), prises recopiées.
  Un projet `noname_NNN` jamais enregistré demande son nom à la première
  prise (Annuler = pas de prise).
- **Clip** (`ETYPE_AUDIO`) : `time` (pas de départ), `payload` =
  `file` (relatif au `.gvp`), `gain`, `start` et `length` (fenêtre sur le
  fichier, en échantillons du fichier ; absents = fichier entier). Joué à
  **vitesse réelle**, volume / pan / Mute / Solo de la piste, commencé au
  bon endroit quand la lecture part du milieu, repris après Mute / Solo /
  F5 (rappels toutes les 0,25 s), coupé à un saut de position, au Stop, à
  l'Undo ; rendu par l'export WAV et les stems.
- **Enregistrement** (R / Shift+R / Ctrl+R sur une piste audio) : flux
  d'entrée ouvert avant la lecture ; position = heure de capture de la
  carte − latence de sortie − compensation manuelle ; ce qui précède le
  début effectif est sauté par `start`. Sans boucle, le pattern gagne une
  mesure à chaque fin atteinte (gardées au Stop si la prise les occupe).
  **En boucle** : chaque passage devient un clip 0,3 s avant le retour,
  joué dès le passage suivant (depuis la mémoire tant que le fichier est
  ouvert) — **Overdub** (R) : passages superposés ; **Remplacer**
  (Shift+R) : silence dans la plage enregistrée dès le départ, chaque
  passage découpe sa plage dans les clips plus anciens, au Stop seul le
  dernier passage reste et la fin non enregistrée revient. Espace arrête
  l'enregistrement. Une prise = un Undo (le fichier reste sur le disque).
- **Prise qui n'enregistre que du bruit** (casque branché sur une prise
  jack combinée, essai de l'utilisateur) : cocher l'entrée « pipewire »
  ou « default » dans l'onglet Matériel — elles suivent l'entrée choisie
  par le système ; une entrée matérielle ALSA (`hw:`) ne la suit pas.

### Clés de `data/config.json`

```json
{
  "patches_dir":  "/chemin/vers/PATCHS",
  "samples_dir":  "/chemin/vers/SAMPLES",
  "kits_dir":     "/chemin/vers/KITS",
  "presets_dir":  "/chemin/vers/PRESETS",
  "media_lst":    ["/chemin/son1.wav", "/chemin/son2.wav"],
  "click1":       "/chemin/click_downbeat.wav",
  "click2":       "/chemin/click_beat.wav",
  "sound_cache_dir": "/chemin/cache_npz",
  "exports_dir":  "/chemin/vers/EXPORTS",
  "master_volume": 100,
  "live_limiter":  true,
  "master_pan":    0,
  "soundfonts_dir":   "/home/com/groovybox/banks/sf2",
  "gm_soundfont":     "FluidR3_GM.sf2",
  "midi_bank_select": "gs",
  "fluidsynth_gain":  0.4,
  "sfz_dir":          "/home/com/groovybox/banks/sfz",
  "sfizz_gain":       1.5,
  "fluidsynth":       true,
  "sfizz":            true
}
```

Slot Banque (Phase 7 étape 17) : `soundfonts_dir` (dossier ouvert par
« Parcourir… », défaut `banks/sf2` sous `user_banks_dir` depuis la Phase 8
étape 10, `/usr/share/sounds/sf2` avant), `gm_soundfont` (fichier
proposé pour un emplacement vide, absolu ou relatif à `soundfonts_dir`,
défaut `FluidR3_GM.sf2`), `midi_bank_select` (`"gs"` : le MSB seul choisit
la banque ; `"mma"` : banque = MSB × 128 + LSB), `fluidsynth_gain` (0.0 à
10.0, défaut 0.4 : sans écrêtage sur un orchestre GM importé, Phase 7 étape
18d4 ; 1.0 avant).

Slot Synth SFZ (Phase 8 étape 7) : `sfz_dir` (dossier des instruments SFZ,
parcouru par le dialogue du slot ; absolu ou relatif à la racine ; défaut
`banks/sfz` sous `user_banks_dir` depuis la Phase 8 étape 10, soit
`/home/com/groovybox/banks/sfz` ; `media/sfz` avant), `sfizz_gain` (gain du rendu de sfizz,
0.0 à 10.0, défaut 1.5 : un peu plus fort que FluidR3 à 0.4, plus clair à
l'écoute).

**Moteurs facultatifs** (Phase 8 étape 7) : FluidSynth et sfizz dépendent
de bibliothèques compilées ; l'appli se lance et reste entièrement
fonctionnelle sans elles. Clés `"fluidsynth"` et `"sfizz"` (défaut
`true` ; seul `false` coupe un moteur), et options de lancement
`--no-fluidsynth` et `--no-sfizz` de `main.py` (`python3 main.py --help`),
qui priment le temps d'un lancement. Moteur coupé ou bibliothèque absente :
les slots Banque ou Synth SFZ sont gardés intacts dans le Rack, le `.gvp`
et l'Undo, mais muets ; la barre d'état le dit au démarrage (« sfizz
désactivé (--no-sfizz) : slots Synth SFZ muets »), et à chaque choix d'un
tel slot (Explorateur, Ctrl+T) ; kits, synthés WAV, séquenceur, MIDI et
exports marchent ; les tests qui en dépendent sont sautés.

`master_volume` (0..200 depuis la Phase 8 étape 8, défaut 100) et `master_pan` (−100..100, défaut 0) sont le volume et le pan globaux **par défaut** (Phase 7 étape 15d1) : ils servent au lancement, à Ctrl+N, et à l'ouverture d'un ancien projet qui n'a pas sa clé `master`. Un projet garde ensuite ses propres valeurs. Une valeur hors bornes est bornée ; une valeur invalide donne le défaut. L'appli n'écrit jamais `config.json` : les réglages de l'utilisateur vont dans `preferences.json` (dialogue des Préférences, Phase 8 étape 10).

`exports_dir` (export MIDI, Alt+Shift+E ; premier dossier proposé par l'import, Alt+Shift+I) vaut par défaut le dossier `EXPORTS`
voisin du dossier des projets (`/home/com/groovybox/EXPORTS`).

Chaque clé est facultative : si absente ou vide, le chemin correspondant prend son défaut (`KITS`, `PATCHS`, `SAMPLES` sous `user_banks_dir` depuis la Phase 8 étape 10 ; `presets/`, `media/` relatifs à la racine du projet).

Chargement via `AppConfig(base_dir, prefs_path=None)` au démarrage (`MainWindow._cfg`).

---

## Rack d'instruments

Le Rack est **global et partagé par tous les patterns**. Il contient 16 slots.

### Types d'instrument (`InstrumentType`)

| Constante | Valeur | Description |
|---|---|---|
| `KIT` | `"kit"` | 16 WAVs indépendants, mappés par note MIDI |
| `SYNTH` | `"synth"` | Patch multi-samples + pitch shifting |
| `LOOP` | `"loop"` | WAV synchronisé BPM (prévu) |
| `AUDIO` | `"audio"` | WAV one-shot libre (prévu) |
| `MIDI_FILE` | `"midi_file"` | Fichier MIDI .mid (prévu) |
| `MIDI_PORT` | `"midi_port"` | Port MIDI externe (prévu) |
| `BANK` | `"bank"` | Banque de sons SF2/SF3 jouée par FluidSynth (Phase 7 étape 17) |
| `SFZ` | `"sfz"` | Synth SFZ : banque de programmes SFZ jouée par sfizz (Phase 8 étape 7) |

*Implémentés et opérationnels : KIT, SYNTH, BANK et SFZ.*

### Structure d'un slot

```
Slot
  ├── index   : int (0–15)
  ├── type    : InstrumentType.* (ou None si vide)
  ├── name    : str  (ex. "TR-707", "Piano")
  └── config  : dict
        KIT   → { "kit": "/chemin/vers/kit.json" }
        SYNTH → { "patch": "/chemin/vers/dossier_patch" }
        BANK  → { "bank_slot": 0..3 }  emplacement de banque ; le slot porte
                le nom du fichier ; l'instrument appartient au canal
                (voir « Banques de sons »)
        SFZ   → { "sfz_source": chemin, "sfz_gain_db": -24..12 }  source de
                programmes (.sfz, .bank.xml, dossier, .sfzbank.json),
                relative à sfz_dir si elle s'y trouve, absolue sinon ; gain
                du slot en dB ; "sfz_file" (essais de 7d1) est lu comme
                sfz_source ; le programme appartient au canal (voir
                « Instruments SFZ »)
        + "gm_program" (0..127, facultatif) : instrument GM (synthé, Synth
          SFZ) ou kit GM2 (kit) écrit en Program Change à l'export ; absent →
          déduit du nom du slot (guess_gm_program). Réglable dans les
          propriétés de piste. Un Program Change de la piste l'emporte.
        + "gm_transpose" (-24..+24, facultatif, synthé seulement) : demi-tons
          ajoutés aux notes du synthé à l'export (ex. DrawbarOrgan +24, le
          preset FluidR3 sonnant deux octaves sous la note écrite)
        + "gm_gain_db" (-40..0, facultatif, tout slot non vide) : atténuation
          des CC7 de la piste à l'export, pour compenser la normalisation
          des échantillons de l'appli
        Les trois réglages GM ne touchent que l'export ; ils sont réglables
        dans les propriétés de piste et partagés par les pistes du slot.
```

### Sérialisation Rack

`Rack.to_dict()` / `Rack.from_dict(data)` — inclus dans le preset JSON sous la clé `"rack"`.
Le Rack porte aussi `bank_files` : le fichier de chacun des 4 emplacements de
banque (chemin ou `null`), absent des projets d'avant la Phase 7 étape 17
(emplacements vides).

---

## Banques de sons (type BANK, FluidSynth)

Phase 7 étape 17 (docs/DESIGN.md § 17a1, 17e3). Principe : retrouver les
habitudes d'un séquenceur comme Sonar devant un module General MIDI.

- **Moteur** : `FluidSynthEngine` (FluidSynth par ctypes, une seule
  instance, 16 canaux), rendu ajouté au mixage du pilote audio avant le
  volume global ; muet si `libfluidsynth` est absente. Lit SF2 et SF3
  (pas le SFZ).
- **4 emplacements** : un fichier chargé une seule fois, partagé par les
  slots Banque qui le désignent ; dialogue **« Banque »** de l'Explorateur
  (Alt+X) pour le slot courant (emplacement, fichier).
- **Le canal est l'instrument** : chacun des 16 canaux a un programme et
  une banque (MSB / LSB), entendus par toutes les pistes de ce canal ;
  sans Program Change : programme 0, banque 0. **Canal 10 = batterie**
  (banque 128 de la soundfont, MSB et LSB sans effet).
- **Programme et banque sont des événements de la piste** : CC0 (MSB),
  CC32 (LSB) et Program Change de `_tape`. L'**entête** d'une piste = ces
  trois événements à 1.1.1. Un Program Change porte un canal : la piste
  passe sur ce canal (changer d'instrument en cours de morceau) ; CC0 et
  CC32 vont à leur propre canal.
- **Poursuite** : au démarrage de la lecture, à chaque saut de position,
  au changement de pattern, à l'avance du song et après Undo, chaque
  canal retrouve le dernier programme et la dernière banque rencontrés
  avant la position, chaque piste le canal de son dernier Program Change.
- **Contrôleur** : un Program Change ou un Bank Select reçu hors
  enregistrement ne change que le son ; la relance de la lecture rejoue
  la piste. Enregistrés, ils sont remis au canal de la piste.
- **Propriétés de piste (Alt+Entrée)** sur une banque, en direct : liste
  « Programme du canal N » (128 programmes, noms lus dans la soundfont,
  « (vide) »), Banque MSB et LSB ; changer de canal fait entendre
  l'instrument de ce canal ; chaque changement réécrit l'entête de la
  piste (et des autres pistes du canal qui en ont un), joue une note
  d'aperçu (do central, grosse caisse au canal 10) et survit au
  bouclage ; Annuler remet les pistes d'origine.
- **Notes** : grille → gamme du pattern (36 + pad au canal 10) ; KIT et
  PATCH telles quelles ; volume et pan de piste → CC7 et CC10 du canal,
  pan global ajouté.
- **Deux pistes d'un même canal sur deux emplacements** : avertissement,
  la dernière l'emporte.
- **Pédale, Pitch Bend, modulation** (Phase 7 étape 18d3, comme Sonar) :
  la pédale (CC64) d'une piste ne tient que son canal, même piste muette
  (sur un synthé WAV, elle reste globale) ; à l'arrêt, à la pause et en
  fin de lecture, pédale, Pitch Bend et modulation sont remis à zéro sur
  les 16 canaux (« Zero Controllers When Play Stops ») ; la poursuite
  reprend aussi la dernière pédale, le dernier Pitch Bend et la dernière
  modulation de chaque canal avant la position, sinon zéro (« MIDI Event
  Chase on Play »).
- **Événements simultanés** rejoués dans l'ordre de la piste (Phase 7
  étape 18d3) : un Reset All Controllers (CC121) suivi d'une pédale
  enfoncée laisse la pédale enfoncée.

---

## Instruments SFZ (type SFZ, sfizz)

Phase 8 étape 7 (docs/DESIGN.md § 7a1, 7a2, 7a3 et avancement). Un slot
**Synth SFZ** est une **banque de programmes SFZ**, jouée par sfizz
(bibliothèque C/C++ libre, liée par ctypes ; compilation :
`docs/sfizz_build.md`). Il se comporte comme un slot Banque : **le canal
est l'instrument**.

- **Sources** (`src/audio/sfz_sources.py`) : le programme N est le N-ième `.sfz`
  de la source :
  - un fichier **`.sfz`** seul : un programme ;
  - un **`.bank.xml` de Sforzando** (`AriaBank`) : les `AriaProgram` dans
    l'ordre, leurs `<Define>` passés à sfizz (bibliothèques prévues pour
    Sforzando, comme celles de Karoryfer) ;
  - un **dossier** : ses `.sfz` qui sont des programmes (pas les
    fragments inclus par d'autres, ni ceux dont un `#include` manque),
    numérotés par le préfixe de leur nom (« 001-Acoustic Grand Piano » =
    programme 1 ; une numérotation qui part de 000 est suivie), les autres
    aux numéros libres par ordre alphabétique ; 128 au plus ;
  - une **banque SFZ** (`.sfzbank.json`) composée dans l'appli :
    `{"name", "programs": [{"program", "name", "path"}]}`, chemins relatifs
    au fichier quand ils partagent un dossier.
  Un programme réduit à une sinusoïde (`<region> sample=*sine`, programmes
  factices de la banque GM Discord, en cours d'écriture) est signalé
  « (Dummy) ».
- **Choix d'une source** : Alt+X, élément **« SFZ »** : liste des sources
  de `sfz_dir` (chemin d'abord : « Discord-SFZ-GM-Bank/Discord GM/Melodic
  — dossier, 128 programmes »), **gain du slot** (−24 à +12 dB : baisser
  une source trop forte), Fichier…, Dossier…, **Nouvelle banque SFZ…** /
  **Modifier la banque…** (composer sa banque : programmes, numéro,
  monter / descendre, renommer, retirer, Enregistrer). Undo « SFZ slot
  NN ». Une source modifiée depuis sa lecture est relue (empreinte : date
  et taille ; à chaque synchronisation, et en rechoisissant la même source :
  « Slot 12: SFZ Essai relu, 2 programmes »).
- **Programme du canal** : Program Change de la piste (entête à 1.1.1
  compris), poursuite (chase) comme une banque ; Alt+Entrée : liste des
  programmes de la source, en direct avec note d'aperçu (jouée quand le
  programme est chargé), MSB / LSB grisés ; nom de piste = programme, sans
  son préfixe numérique (« Acoustic Grand Piano »).
- **Moteur** (`src/audio/engines/sfizz_engine.py`, interface `BankEngine`) : une
  instance sfizz par canal et par programme ; les programmes que les
  Program Change du pattern demanderont sont **préparés** à la poursuite
  (bascule sans silence en lecture) ; une instance remplacée **finit ses
  notes** (fin de note, pédale et coupures lui parviennent) ; une note
  jouée pendant le chargement d'un programme attend sa mise en place ; un
  canal sans piste SFZ rend sa mémoire. sfizz n'est appelé que depuis le
  callback audio (file d'événements) ; chargement en arrière-plan.
- **Niveau** : `sfizz_gain` (config.json) pour tout le moteur, gain du
  slot pour une source ; volume et pan de piste en CC7 / CC10 du canal.
- **Exports** : WAV, copie hors temps réel de sfizz ; MIDI, une piste SFZ
  s'exporte comme une piste Banque (Program Change tels quels, grille au
  canal 10 en 36 + pad), avec le programme GM de son slot en tête.
- **Mode Rack 16 canaux** : le canal N joue le slot SFZ N ; un canal au
  slot vide se replie sur une banque, jamais sur un SFZ.

---

## Mode Rack 16 canaux

Phase 8 étape 5 (docs/DESIGN.md § Phase 8 étape 5a, M1-M18). But : jouer
un fichier `.mid` sur 16 canaux avec **les sons du Rack** (synthés WAV,
kits, banques), comme un module dont les 16 slots seraient les 16 canaux.

- **Par pattern** : case « Mode Rack 16 canaux (canal N → slot N) » des
  propriétés du pattern (Alt+Entrée sur la liste des patterns), sauvée
  dans le `.gvp` (`"rack_mode"`, absent = mode normal). Undo « Mode Rack
  pattern 03 : activé / désactivé ». Un song peut mêler les deux modes.
- **Le canal N joue le slot N** : toute piste joue le slot dont le numéro
  est son **canal courant** (celui de son dernier Program Change, sinon
  son canal), quel que soit son propre slot, qui reste dans les données :
  décocher le mode le lui rend. Lecture, poursuite, export WAV et jeu
  direct suivent cette règle.
- **Slot vide** : le canal joue le **premier slot Banque** du Rack, avec
  l'instrument GM du canal ; sans slot Banque, il est muet (message au
  chargement du pattern).
- **Program Change** : il fait passer la piste sur son canal, donc sur
  son slot (O3), et devient l'instrument GM du canal ; il ne s'entend que
  si ce slot est une banque (repli compris). Sur un synthé WAV ou un kit,
  le son ne change pas. **Pas de pont `program % 16`** dans ce mode.
- **Entrée MIDI, comme Sonar** : le contrôleur joue la **piste courante**
  avec le son de son canal ; l'enregistrement va sur elle, au canal de la
  piste ; le canal émis par le contrôleur ne choisit pas le son. Changer
  de piste change le son du clavier.
- **Un seul kit à la fois** : au chargement du pattern, le kit du slot 10
  (s'il est joué), sinon celui du premier canal joué sur un kit, est
  chargé **sans renommer les pads** (ils tiennent les noms des pistes) ;
  un autre slot kit joué est signalé au statut.
- **Note PATCH sur un kit** (les deux modes) : jouée par le son du kit
  dont la note GM est cette note (`SoundManager.kit_note_of_gm`, inverse
  de `gm_note_map`), sinon la note telle quelle ; one-shot. C'est ainsi
  que sonne la batterie d'un `.mid` importé.
- **Libellé de piste** : « Track_01 (Basse) - Canal 4 → Slot_04 Piano
  WAV », « … → Slot_04 vide → banque GM (Slot_06 FluidR3) - Fingered
  Bass », « … → Slot_04 vide, muet ».
- **Ctrl+T** passe la piste au canal du slot choisi (son entête est
  réécrit sur ce canal), avec Undo « Piste 2 → canal 3 ».
- **Propriétés de piste** : le slot choisi est le canal (choisir l'un
  choisit l'autre) ; chaque canal dit ce qu'il joue (« Canal 3 — Slot_03
  Piano WAV ») ; programme, banque et réglages GM sont ceux du slot que
  joue le canal.
- **Import** (Alt+Shift+I) : choix « Banque GM » ou « Rack 16 canaux » ;
  voir « Import MIDI ». **Export MIDI** : voir « Export MIDI ».
- Code : `TrackRouter.rack_mode`, slot effectif `_slot_idx_of` /
  `rack_slot_idx(canal)`, `fallback_bank_idx`, `rack_report`,
  `ensure_rack_synths` (`src/track_router.py`) ; `Pattern._rack_mode` ;
  `_apply_rack_kit` / `_rack_kit_messages` (`ui/mw_pads.py`) ;
  `_set_rack_mode` (`ui/mw_patterns.py`) ; `_rack_channel_desc`,
  `_assign_rack_channel`, `_follow_track_slot` (`ui/mw_tracks.py`).
- Pas encore : plusieurs kits joués ensemble (chantier 128 pads).

---

## Kits (type KIT)

### Fichier kit JSON

```json
{
  "name": "TR-707",
  "pads": [
    { "pad": 1, "note": 35, "filename": "/chemin/35_BassDrum2.wav", "label": "Kick 2", "mute_group": 0 },
    { "pad": 2, "note": 36, "filename": "/chemin/36_BassDrum1.wav", "label": "Kick 1", "mute_group": 0 },
    { "pad": 5, "note": 46, "filename": "/chemin/46_HiHatOpen.wav", "label": "HH Open", "mute_group": 1 },
    { "pad": 6, "note": 42, "filename": "/chemin/42_HiHatClosed.wav", "label": "HH Closed", "mute_group": 1 },
    ...
    { "pad": 15, "note": 49, "filename": "/chemin/49_CowBell.wav", "label": "Cowbell", "gm_note": 56 },
    { "pad": 16, "filename": "", "label": "---" }
  ]
}
```

- `base_note` (facultatif, défaut 36) : note du pad 1 pour `shift_kit` et
  pour un pad sans `note`
- `gm` (facultatif, au niveau du kit) : `true` si le kit est déjà rangé
  selon la table de batterie GM ; ses notes sont alors exportées telles
  quelles (`data/kits/gm.json`)
- `note` : note MIDI du son dans le kit (pas forcément la note GM),
  utilisée pour le mapping MIDI et le pitch
- `gm_note` (facultatif, 35–81) : note GM écrite à l'export MIDI ;
  prioritaire sur `gm` et sur la note devinée d'après `label`
- `filename` : chemin absolu ou relatif au JSON
- `label` : nom affiché dans la liste des pads
- `mute_group` : groupe de mute exclusif (0 = aucun, ≥1 = groupe partagé). Au sein d'un même groupe, jouer un son coupe les voix actives du même groupe (comportement hihat open/closed TR-style)

### SoundManager — API Kit

| Méthode | Description |
|---|---|
| `load_kit(json_path)` | Charge le kit, construit `drum_sounds[16]`, `note_map`, `pad_notes` et `gm_note_map` |
| `load_pad_sound(pad_idx, wav_path)` | Remplace un son individuel dans `drum_sounds` |
| `load_sounds()` | Charge les sons par défaut depuis `media/` |
| `play_sound(index, vol, pan)` | Joue `drum_sounds[index]` |
| `play_note(midi_note, vol, pan)` | Joue via `note_map[midi_note]` |
| `shift_kit(delta)` | Décale `kit_offset` de ±8 (plage : 0 — max notes du kit) |
| `set_pad_mute_group(pad_idx, group)` | Définit le mute_group d'un pad (synchronisé avec VoiceManager) |

- `drum_sounds` : liste de 16 `pygame.Sound`, reconstruite à partir de `note_map` + `kit_base` + `kit_offset`
- `note_map` : `{midi_note: pygame.Sound}` — tous les sons du kit avec champ `"note"`
- `mute_groups` : liste de 16 entiers (0 = aucun groupe)
- `pad_notes` : note de kit du son de chaque pad (`note` de l'entrée du
  pad, ou `kit_base + kit_offset + i` après `shift_kit`) — Phase 7 étape 11
- `gm_note_map` : `{note du kit: note GM}` pour l'export MIDI, par ordre de
  priorité : `gm_note`, `"gm": true` (identité), note devinée d'après
  `label` (`midi_constants.guess_gm_drum_note`) ; une note sans
  correspondance est absente

---

## Patches (type SYNTH)

### Structure d'un patch

Un patch = un répertoire contenant `patch.json` et des fichiers WAV :

```
/PATCHS/Piano/
  ├── patch.json
  ├── 01_C1.wav
  ├── 02_C2.wav
  └── ...
```

### Fichier `patch.json`

```json
{
  "name": "Piano",
  "loop": false,
  "loop_start": null,
  "loop_end": null,
  "samples": [
    { "file": "01_C1.wav", "root": "C1" },
    { "file": "02_C2.wav", "root": "C2" }
  ]
}
```

- `root` : note racine du sample (`"C3"`, `"A4"`, etc.)
- `loop` : `true` → boucle en sustain (orgue, cordes) ; `false` → one-shot (piano, percussions)
- `loop_start` / `loop_end` : secondes (par sample ou au niveau racine). Calculés automatiquement par `find_loop_points.py`
- Rétrocompatibilité : `"sounds"` accepté comme alias de `"samples"`, `"rootnote"` comme alias de `"root"`

### SynthEngine — comportement

- Chargement du patch → lecture de chaque WAV avec `soundfile`
- `precompute(notes)` : pré-calcule les notes MIDI demandées via `pyrubberband` et les met en cache comme `pygame.Sound`
- `play(midi_note, vol, pan, duration_ms)` : lecture depuis le cache (latence nulle)
- Cache : `{(midi_note, duration_ms): pygame.Sound}`
- Pré-calcul en arrière-plan (`threading.Thread`)
- `load_single_sample(wav_path, root_midi)` : charge un seul sample (mode Kit pitché)

---

## Backends audio

### SoundDeviceDriver (driver par défaut)

Moteur audio polyphonique bas niveau, remplace pygame.mixer pour la lecture des sons one-shot et pitchés. Utilise `sounddevice` + `numpy` en streaming.

- `play(data, samplerate, vol, pan)` : lecture d'un tableau numpy (stéréo ou mono)
- Polyphonie illimitée : toutes les voix actives sont mixées dans un callback audio
- Latence faible : pas de conversion pygame.Sound, lecture directe du PCM numpy
- Depuis la Phase 8 étape 1b1, le mélange est dans `Mixer` (même module) :
  `mix(out)` remplit un tampon float32 (frames, 2), volume global
  appliqué, sans écrêtage, sans carte son (export audio hors temps réel).
  `SoundDeviceDriver(Mixer)` y ajoute le flux PortAudio ; son callback fait
  `mix`, puis passe le mix au **limiteur d'écoute**, puis écrête à ±1 par
  sécurité (Phase 8 étape 8)
- **Limiteur du mix à l'écoute** (`src/audio/live_limiter.py`,
  `LiveLimiter`, Phase 8 étape 8) : brickwall **sans anticipation**
  (aucune latence ajoutée), seuil −0,3 dBFS comme l'export, même gain sur
  les deux canaux, attaque immédiate sur l'échantillon de la crête, retour
  exponentiel de 50 ms ; aucun échantillon ne dépasse le seuil ; quelques
  dizaines de µs par bloc. Clé `"live_limiter": false` de `config.json`
  pour revenir à l'écrêtage seul (à régler plus tard dans les préférences,
  catégorie Audio). Le `Mixer` de l'export n'est pas limité ici : l'export
  WAV a son propre limiteur, à anticipation, à l'écriture.
- Prototype : tout le moteur audio (sons, Mixer, driver, callback, moteurs,
  rendu de l'export) sera réécrit en C/C++

### PygameDriver (backend alternatif)

Wrapper `pygame.mixer` conservé pour compatibilité et benchmarks. Injecté dans `SoundManager` au démarrage si explicitement demandé.

### AudioSampler

Classe d'échantillonnage complète pour les instruments nécessitant boucle et ADSR (orgue, cordes…).

```
AudioSampler
  ├── data            np.ndarray (PCM stéréo float32)
  ├── samplerate      int
  ├── mode            PlayMode.ONE_SHOT | LOOP | PING_PONG
  ├── loop_start      float (secondes)
  ├── loop_end        float (secondes)
  ├── crossfade_ms    float
  └── adsr            (attack_ms, decay_ms, sustain_lvl, release_ms)
```

Méthodes principales :

| Méthode | Description |
|---|---|
| `from_file(wav_path)` | Chargement WAV, lecture chunk `smpl` si présent |
| `set_mode(mode)` | ONE_SHOT / LOOP / PING_PONG |
| `set_loop(start, end, crossfade_ms)` | Définit les points de bouclage et cross-fade |
| `set_adsr(attack, decay, sustain, release)` | Enveloppe ADSR en ms + niveau sustain |
| `pitch_shift(n_steps)` | Décalage en demi-tons (Rubber Band / WSOLA / phase vocoder) |
| `render(duration_ms)` | Produit le tableau PCM final (avec ADSR, boucle, crossfade) |
| `snap_to_zero_crossing(pos)` | Alignement sur le passage à zéro le plus proche |

- Lit le chunk `smpl` des fichiers WAV (loop points embarqués, ex. sortie FluidSynth)
- Cross-fade FluidSynth-style aux points de bouclage
- Trois algorithmes de pitch shifting : Rubber Band (C++), WSOLA, phase vocoder

### Cache disque (`sound_cache.py`)

Cache persistant des sons pré-calculés pour éviter de recalculer le pitch shifting à chaque démarrage.

- Clé : hash SHA-256 du chemin WAV + mtime + paramètres (n_steps, duration_ms, loop_start, loop_end)
- Format : fichier `.npz` (numpy compressé) par clé
- `init(cache_dir)` : initialisation avec le répertoire configuré dans `AppConfig.sound_cache_dir`
- `load(key)` / `save_async(key, data, loop_start, loop_end)` : lecture/écriture
- Éviction automatique si le cache dépasse la taille limite

---

## Gammes disponibles

Définies dans `synth_engine.SCALES`, accessible via `SCALE_NAMES` :

| Clé | Nom affiché | Intervalles |
|---|---|---|
| `chromatic` | Chromatique | 0 1 2 3 4 5 6 7 8 9 10 11 |
| `major` | Majeur | 0 2 4 5 7 9 11 |
| `minor_nat` | Mineur naturel | 0 2 3 5 7 8 10 |
| `minor_harm_1` | Mineur harmonique | 0 2 3 5 7 8 11 |
| `pentatonic_major` | Penta majeur | 0 2 4 7 9 |
| `pentatonic_minor` | Penta mineur | 0 3 5 7 10 |

`scale_midi_notes(scale, root_midi, count)` → liste de `count` notes MIDI.

---

## Modes de jeu

### Mode choisi d'office (Phase 8 étape 9)

À chaque changement du slot joué (navigation des pistes, Ctrl+T, mode
Rack, propriétés de piste, Explorateur sur le slot joué, Undo, ouverture
d'un projet, import MIDI), `MainWindow._apply_auto_input_mode()` choisit le
mode :
- slot **Banque** ou **Synth SFZ** → mode Keyboard (rien à pré-calculer),
  y compris une batterie au canal 10 ;
- slot **Kit** → mode Pad ;
- synthé WAV ou slot vide → mode inchangé (le pré-calcul reste au choix de
  l'utilisateur, Ctrl+2).

Un choix manuel (Ctrl+1 / Ctrl+2) est gardé tant que le slot joué ne
change pas (clé `(slot, type)`) ; rien pendant l'enregistrement ou le
décompte. Annonce : « — Mode Clavier » ou « — Mode Pad » ajouté au message
de l'action (« Piste 3 — Discord GM — Melodic — Mode Clavier »). Le mode
reste de session (pas dans le `.gvp`).

### Mode Pad (Ctrl+1)

- NumPad 1–8 / 9–16 déclenche le son du kit chargé sur la piste courante
- NumPad+ : passer aux pads 9–16 / NumPad- : revenir aux pads 1–8
- Mode MIDI : chaque note entrante est mappée directement sur un pad via `note_map`

### Mode Keyboard (Ctrl+2)

Deux comportements selon le type du slot courant :

**Slot SYNTH** :
- NumPad 1–8 joue les 8 premières notes de la gamme courante (pré-calculées)
- NumPad+ : octave suivante / NumPad- : octave précédente
- NumPad/ : gamme précédente / NumPad* : gamme suivante
- Clavier MIDI : 25 notes de gamme (`kb_notes`), précalculées
- NumPad joue sur 16 notes (`kb_notes_input`), transposables indépendamment
- Référence commune (Phase 8 étape 9b2, `MainWindow.KB_INPUT_BASE = 36`) :
  au départ NumPad 1 = do 2 (36) = touche la plus grave du contrôleur, comme
  le pad 1 d'un kit ; le contrôleur est transposé de (octave d'entrée − 36),
  donc NumPad+/- déplacent ensemble le pavé et le contrôleur
- Racine de lecture (`_kb_play_root`, d'où `kb_notes` : case de grille d'une
  note jouée) = celle du pattern joué (`_set_kb_play_root`) ; un nouveau
  pattern est à 36, un pattern d'avant la Phase 8 étape 9b2 garde 48

**Slot KIT** (batterie pitchée, style Maschine+) :
- Le dernier pad joué est pitché sur les notes de la gamme
- NumPad 1–8 joue le pad source pitché sur 8 notes de la gamme
- Root C4 = pitch original du son
- NumPad+/- décale l'octave, NumPad/* change de gamme

### TrackRouter — routage audio multi-piste

```
TrackRouter
  ├── _track_slots[16]    slot assigné à chaque piste (défaut : slot 0)
  ├── _track_channels[16] canal MIDI de chaque piste (0..15, export MIDI)
  ├── _track_cur_channels[16] canal courant d'une piste Banque, ou de toute piste en mode Rack (dernier Program Change)
  ├── rack_mode           pattern courant en mode Rack 16 canaux : la piste joue le slot de son canal (Phase 8 étape 5)
  ├── _chan_prog/_msb/_lsb[16] instrument de chaque canal (slot Banque)
  ├── bank_engine         moteur de banque (FluidSynthEngine ou None)
  ├── _slot_synths        {slot_idx: SynthEngine} — un moteur par slot SYNTH commis
  ├── _synth              moteur de preview interactive (slot courant)
  ├── _kit_synth          moteur dédié au mode Keyboard/KIT pitché
  ├── kb_notes[25]        notes MIDI de gamme pour le clavier MIDI
  └── kb_notes_input[16]  notes MIDI de gamme pour le Numpad (transposables)
```

`on_play(track, pad, vol, pan, dur)` :
- Slot KIT → `sound_manager.play_sound(pad_idx)`
- Slot SYNTH → `_slot_synths[slot_idx].play(kb_notes[pad_idx])`
- Slot BANK → note au moteur de banque sur le canal courant de la piste
  (`chase(tape, pos)` rétablit instruments et canaux, voir « Banques de sons »)

---

## Patterns

### Structure

```
Pattern
  ├── _name          str
  ├── _bpm           float (tempo de départ, à 0,01 près)
  ├── _tempo_changes [(position en pas, bpm)]  changements de tempo (Phase 7 étape 19)
  ├── _num_bars      int (1–999)
  ├── _num_steps     int (pas par mesure = résolution × num / den ; en 4/4 : 16, 32, 64, 128)
  ├── _num_beats     int (numérateur de la signature, 1..16 — Phase 7 étape 20)
  ├── _denumerator   int (dénominateur : 2, 4, 8, 16 — valeur du temps)
  ├── _start_bar     int (première mesure jouée)
  ├── _looping       bool
  ├── _loop_start    int | None (step de début de boucle ; None = début du pattern)
  ├── _loop_end      int | None (step de fin de boucle ; None = fin du pattern)
  ├── _loop_count    int (répétitions : 0 = infini)
  ├── _track_slots   [int × 16]  slot assigné à chaque piste
  ├── _track_mutes   [bool × 16]
  ├── _track_solos   [bool × 16]
  ├── _track_volumes [int × 16]  0..100
  ├── _track_pans    [int × 16]  -100..+100
  ├── _track_channels [int × 16] canal MIDI 0..15 (piste N → canal N ; kit → 10)
  ├── _voices        [dict × 16] volume, pan, mute, solo, durée par pad
  └── _tape          {(track, bar, step): [TapeEvent]}  capture unifiée
```

- 99 patterns disponibles (Pattern 01–99)
- 16 pistes par pattern (une par canal MIDI ; les presets à 8 pistes sont complétés au chargement, Phase 7 étape 10d1)
- 16 pads par piste
- Pas : vélocité 0 (inactif) ou 1–127 (actif avec vélocité)

### TapeEvent — capture MIDI unifiée

```python
TapeEvent(etype, dur=0, channel=0, payload={...}, time=pas)   # + id unique
```

| `etype` | Source | `payload` |
|---|---|---|
| `ETYPE_GRID` | Grille | `{"pad", "vel"}` |
| `ETYPE_KIT` | Kit MIDI | `{"note", "vel"}` — note MIDI brute (indépendante du kit_offset) |
| `ETYPE_PATCH` | Patch SYNTH | `{"note", "vel"}` — note MIDI absolue + durée réelle (`dur`) |
| `ETYPE_CC` | Control Change | `{"cc_num", "value"}` |
| `ETYPE_PGM` | Program Change | `{"program"}` |
| `ETYPE_BEND` | Pitch Bend | `{"value"}` -8192..+8191 |

Toutes les sources sont stockées dans `_tape[track] = [TapeEvent, …]` (liste
plate par piste, `time` en pas cumulés ; flottant non quantifié pour CC et
Pitch Bend). La grille (`ETYPE_GRID`) remplace l'ancien `_curpattern` comme
structure canonique. Une note PATCH ne porte plus de bend (Phase 7 étape 7) :
voir Pitch Bend temps réel.

### Quantisation

Valeurs disponibles (`Pattern.QUANT_STEPS`) :
`[1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128]`

Résolutions de grille (`Pattern.GRID_RESOLUTIONS`) :

| Label | Type | Description |
|---|---|---|
| 4 mes. | bars | 4 mesures par snap |
| 3 mes. | bars | 3 mesures par snap |
| 2 mes. | bars | 2 mesures par snap |
| 1 mes. | snaps | 1 mesure = 1 division |
| 1/2 … 1/128 | snaps | Division de mesure |

Résolution par défaut : 1/16 (index 10). Modifiable via GridDialog (Ctrl+Shift+G).

---

## QuantizeManager — quantisation avancée

`apply_quant_to_pattern(quant_idx, force_idx, swing_idx, window_idx, quant_starts, quant_durations, direction_idx, remove_duplicates, velocity)`

**Toutes les notes de la piste courante** — grille (GRID), kit (KIT),
synthé (PATCH) — sont quantisées **de la même façon, à partir de leurs
événements** (Phase 8 étape 13) : temps, durée, vélocité et canal gardés ;
CC, Pitch Bend et Program Change ne sont jamais touchés.

| Paramètre | Valeurs | Description |
|---|---|---|
| `quant_idx` | index dans QUANT_STEPS | Division cible |
| `force_idx` | 0..4 → 0/25/50/75/100 % | Attraction vers la grille |
| `swing_idx` | 0..4 → 0/25/50/75/100 % | Décalage des temps impairs (swing) |
| `window_idx` | 0..4 → 0/25/50/75/100 % | Fenêtre de capture (0% = tout, 100% = demi-division) |
| `quant_starts` | bool | Aligner les débuts de notes |
| `quant_durations` | bool | Aligner les durées (notes qui en ont une) |
| `direction_idx` | 0/1/2 | 0=Proche, 1=Précédente, 2=Suivante |
| `remove_duplicates` | bool (dialogue : cochée par défaut) | « Enlever les doublons » : parmi les notes de même type, même hauteur (pad pour la grille), même canal et même temps, la dernière jouée reste |
| `velocity` | None ou 1..127 | « Quantiser la vélocité » : toutes les notes prennent cette vélocité (liste 127…10, 100 par défaut ; case décochée par défaut) |

- La grille intègre le swing : les temps impairs sont décalés de `swing_pct × step_size/2`
- La fenêtre de capture définit la zone où une note est attirée (au-delà = ignorée)
- La direction détermine si la note est snapée sur le point de grille le plus proche, le précédent ou le suivant
- Hors de la fenêtre, une note reste où elle est, posée sur le pas le plus proche
- Réglages retenus (`DrumPlayer.quant_kwargs()`) pour le dialogue, Ctrl+Q, Shift+Q, l'éditeur MIDI, et gardés par l'Undo

Raccourcis :
- `Ctrl+Q` : quantiser le pattern depuis les paramètres de la grille courante (sans dialog)
- `Shift+Q` : quantiser avec les derniers paramètres mémorisés (sans dialog)
- `Ctrl+Shift+Q` : ouvrir QuantizeDialog
- `Alt+Shift+Q` : quantisation **à l'enregistrement** (voir Enregistrement)

---

## LoopManager — fenêtre de boucle pattern

Gère la répétition d'une sous-section du pattern pendant la lecture :

```
LoopWindow
  ├── start   int  (step absolu de début)
  ├── end     int  (step absolu de fin, exclu)
  └── count   int  (répétitions restantes ; 0 = infini)
```

- `_loop_start` / `_loop_end` : définis via LoopSelectDialog (Ctrl+Shift+L) ou raccourcis (Ctrl+L / Shift+L)
- `Alt+L` : réinitialise (supprime les points de boucle)
- `Shift+Début` / `Shift+Fin` : naviguer au début/fin de la boucle

---

## Vélocité MIDI en entrée (Vel Level)

5 niveaux de quantification de la vélocité entrante :

| Niveau | Comportement |
|---|---|
| Full Level | Toutes les notes à 127 |
| 4 Levels | Paliers de 32 (4 valeurs) |
| 8 Levels | Paliers de 16 (8 valeurs) |
| 16 Levels | Paliers de 8 (16 valeurs) |
| No Level | Vélocité brute (pas de quantification) |

### Courbe de volume (Phase 7 étape 12b1)

Le facteur de volume d'une note (vélocité × volume du pad × volume de
piste, borné à 0..1) est élevé au carré juste avant le driver
(`midi_constants.gm_gain`, dans `SoundManager.play_sound`, `play_note` et
`SynthEngine.play`) : c'est la courbe d'un lecteur GM (`40·log10`), de
sorte qu'un fichier exporté sonne avec le même équilibre. Une case de
grille garde son échelle /100 (vélocité 100 = maximum). Le métronome et le
volume général ne sont pas concernés.

---

## Note Repeat

- Touche `Q` : activer/désactiver le mode Note Repeat
- En mode actif, appuyer sur un pad déclenche le son en répétition au taux choisi
- Touches 1–8 (clavier) : taux binaires (1/1 à 1/128)
- Touche 9 : basculer binaire ↔ ternaire
- Touches 1–6 (ternaire) : 1/3 à 1/96
- Les répétitions peuvent être enregistrées dans le pattern (si Rec actif)

---

## Enregistrement

### Options de l'enregistrement (Ctrl+Shift+R, Phase 8 étape 16)
- Dialogue « Options de l'enregistrement », depuis la fenêtre principale,
  l'éditeur MIDI et la fenêtre Songs (focus sur le mode, Entrée valide) :
  1. **Mode** : « Overdub » (défaut), « Remplacer », « Remplacer puis
     Overdub (MPC) » ;
  2. **Clic pendant la lecture** (décochée) : Play démarre le métronome,
     Pause / Stop l'arrêtent ;
  3. **Décompte pendant la lecture** (aucun par défaut) : Espace / P et
     Ctrl+Espace font d'abord un décompte, puis la lecture seule ;
  4. **Clic pendant l'enregistrement** (cochée) : Rec démarre le métronome
     (il s'arrête au Stop s'il ne tournait pas avant) ; décochée, ni Rec ni
     la fin du décompte de Ctrl+R ne le laissent tourner ;
  5. **Décompte pendant l'enregistrement** (1 mesure) : celui de Ctrl+R ;
  6. **Monitoring de l'entrée (F8)** (décochée) : voir ci-dessous.

  Décomptes : aucun, 1, 2, 4 ou 8 mesures. Espace pendant un décompte
  l'annule.
- **Modes extensibles** : un mode = un identifiant (`overdub`, `replace`,
  `mpc`) décrit par une ligne de la table `record_modes.MODES`, d'où la
  liste du dialogue est construite ; un identifiant inconnu → Overdub.
  D'autres modes viendront : Punch In/Out, Automation, Live Looper.
- **R et Ctrl+R suivent le mode** (annonce « Rec : … », « Replace Rec :
  … », « Rec (MPC) : … ») ; **Shift+R** reste un Remplacer simple.
- **Gardées dans le projet** : clé `record_options` du `.gvp` (`mode`,
  `click_play`, `count_in_play`, `click_record`, `count_in`, `monitor`) ;
  absente ou Ctrl+N → les défauts (le comportement d'avant) ; changer les
  options est un point d'Undo.

### Notes de grille sur 128 notes (Phase 9 étape 5b1)
- Éditeur MIDI, piste qui joue des notes (synthé, banque, SFZ) : Éditer
  l'événement… propose 128 notes pour une note de grille (la note jouée
  présélectionnée) ; Num 2 / 8 et Ctrl+Num 2 / 8 la décalent sur sa hauteur
  réelle. Elle reste une note de grille si un pad joue la nouvelle hauteur,
  sinon elle devient une note PATCH (comme une note enregistrée : même
  position, vélocité, canal, durée du pad) et quitte la grille 16×16.
  Pistes de kit : inchangées (16 pads).
- Écoute de la grille de la fenêtre principale (Phase 9 étape 5b3) : Haut /
  Bas, Entrée, Entrée du pavé jouent la rangée comme le lecteur sur la
  piste courante (`TrackRouter.on_play`, audition : même muette) ; le jeu
  direct (pavé, liste des pads) suit toujours le mode d'entrée.

### Traitements audio : paquet `src/process/` (Phase 9 étape 6b1)
- Paquet autonome, portable en C/C++ : chaque traitement (`gain`,
  `normalize`, `fade`, `reverse`) n'importe que numpy et expose `NAME`,
  `LABEL`, `PARAMS` (description en données : nom, libellé, type `float`
  / `int` / `choice`, min, max, pas, défaut, unité, choix et libellés) et
  une fonction pure `process(data, samplerate, params)` ; `data` = float32
  (échantillons, canaux), jamais modifié sur place ; signature C dans la
  docstring. Pas d'écrêtage (résultats en float).
- `process.run(nom, data, sr, params)` complète et vérifie les paramètres
  (`check_params` : défauts, bornes, choix ; ValueError sinon).
- Gain : −60 à +24 dB ; +3 dB / −3 dB = `gain.PRESETS`. Normaliser : crête
  visée −0,1 dBFS par défaut (−60..0), silence rendu tel quel. Fondu : sur
  toute la longueur, Fade In de 0 à 1, Fade Out de 1 à 0 ; linéaire,
  exponentiel (départ lent), exponentiel inverse (départ rapide), raideur
  `curve` 1 à 10 (défaut 5 ; Phase 9 étape 7b1 : paramètre marqué
  `"dialog": False`, réglé par les Préférences, absent du dialogue ;
  `process.dialog_params` donne les paramètres que le dialogue montre).
- Ligne de commande (depuis `src/`) : `python3 -m process --list` ;
  `python3 -m process gain a.wav b.wav --db 3` → WAV float 32 bits ;
  `--curve 8` pour la raideur d'un fondu.
- **Menu Traitement > Audio** (fenêtre principale, Phase 9 étape 6d1) :
  +3 dB (Ctrl++), −3 dB (Ctrl+-), Inverser agissent directement ; « + » et
  « - » du clavier principal (6d2) ; Ctrl+« + » / « - » du pavé reste aux
  pads (6d3). Portée : pistes
  sélectionnées, sinon la piste courante ; pistes MIDI ignorées (type de
  piste lu dans le routeur, qui fait foi en direct) ; avec les
  deux limiteurs, seulement le passage entre eux (limiteur droit exclu,
  pas → secondes par la carte de tempo, comme à la lecture ; un clip à
  cheval n'est traité que sur sa partie couverte), sans limiteurs les clips
  entiers. Aucun clip dans la portée : bip d'alerte et « Aucun clip audio
  à traiter ». Refusé pendant une prise audio.
- **Dialogues** (Phase 9 étape 6f1) : Gain… (−60 à +24 dB, au dixième),
  Normaliser… (Shift+N ; crête visée −60 à 0 dBFS, −0,1 par défaut), Fondu
  / Enveloppe… (liste des 6 types en tête) ; construits à partir de la
  description des paramètres ; derniers réglages gardés pendant la
  session ; aucun clip dans la portée : bip, dialogue non ouvert. Ok
  applique (« Traitement : Gain +3,0 dB », « Normaliser −0,1 dBFS »,
  « Fade Out exponentiel »), Annuler ou Échap : rien.
- **Préécoute** dans chaque dialogue : Ctrl+P ou F2 lance ou arrête. Comme
  la lecture : pattern en boucle → sa boucle (points de boucle, sinon tout
  le pattern), répétée jusqu'à l'arrêt ; sinon le passage traité
  (limiteurs, sinon du début du premier clip visé à la fin du dernier),
  joué une fois. Rendue avec tout le pattern (Mutes / Solos du pattern, clips commencés
  avant le passage pris en cours de route) en trois stems joués ensemble
  par la sortie principale : autres pistes, pistes visées d'origine,
  pistes visées traitées. Ctrl+B (case Bypass), F3 (pistes visées
  muettes), F4 (pistes visées en solo ; F3 / F4 exclusifs) changent leurs
  gains en direct, sans saut, le focus restant en place. Ctrl+L : boucle
  du pattern On / Off ; F5 : Mutes / Solos du pattern retirés (comme dans
  la fenêtre principale, avec Undo, gardés même si l'on annule le
  dialogue) ; la préécoute est relancée si elle jouait. Un réglage changé est pris au Ctrl+P
  suivant ; la lecture du pattern s'arrête ; rien n'est changé dans le
  pattern ni dans l'Undo ; la préécoute calcule exactement ce qu'Ok
  applique.
- **Traitement d'ensemble** (essai de 6f1) : les parties de clips visées
  sont traitées comme un seul signal, les clips restant séparés. Passage
  commun à toutes les pistes visées (limiteurs, sinon du début du premier
  clip visé à la fin du dernier) ; Fondu : un seul fondu sur le passage,
  chaque clip en reçoit sa part ; Inverser : le passage retourné
  comme un tout (contenus retournés, positions en miroir ; les restes
  d'un clip à cheval sur un limiteur restent en place) ; Gain : inchangé ;
  Normaliser : clip par clip, tous les clips visés au même niveau.
- **Réglages de l'onglet Traitement des Préférences** (Phase 9 étape
  7f1), lus au moment du traitement ou du Ctrl+P, rappelés dans le compte
  rendu et le champ Préécoute (« clips fusionnés », « chaque clip
  inversé », « un seul gain ») :
  - **Fusionner les clips avant Traitement** : pour chaque piste visée,
    les parties couvertes sont mixées en un seul clip, chacune à sa place
    (superpositions additionnées, gain de chaque clip appliqué, silence
    dans les trous, fréquence de la première partie, stéréo si une partie
    l'est), du début de la première partie à la fin de la dernière ; le
    clip fusionné (gain 1, une prise par piste) est ensuite traité ; un
    clip entièrement couvert disparaît, les restes d'un clip à cheval sur
    un limiteur restent en place sur l'ancien fichier ;
  - **Inverser chaque clip séparément** : chaque clip retourné sur
    lui-même, à sa place ;
  - **Normaliser avec un seul gain pour tous les clips** : crête de
    l'ensemble des parties visées, toutes pistes, un seul gain (écarts de
    niveau gardés) ;
  - **Format des fichiers traités** : WAV float 32 bits ou WAV 24 bits
    (écrêtage au-dessus de 0 dBFS, préécoute comprise) ;
  - **Raideur des fondus exponentiels** : paramètre `curve` du fondu.
- Chaque clip traité pointe sur un **nouveau fichier** (prise suivante de
  sa piste, WAV float 32 bits, sa fenêtre seule : start 0, même longueur,
  même pas de départ et même gain) ; le fichier d'origine n'est jamais
  modifié. Un traitement = un point d'Undo (« Traitement : +3 dB ») ;
  Ctrl+Z remet l'ancien fichier dans chaque clip. Compte rendu : « +3 dB :
  2 clips traités » (et les fichiers introuvables).

### Effets en temps réel : paquet `src/effects/` (Phase 9 étape 11b1)
- Paquet autonome, portable en C/C++ (numpy seul) : chaque effet
  (`amplifier`, `delay`, `distortion`, `chorus`) expose `NAME`, `LABEL`,
  `KIND` (`audio` ; `midi` plus tard), `PARAMS` (même description que
  `src/process/`) et cinq fonctions, comme une interface C : `open(sr,
  canaux, params) -> état` (toute la mémoire), `process(état, inp, out)`
  (blocs float32 (trames, canaux), sur place permis), `set_param(état,
  nom, valeur)` (pris au bloc suivant, gains lissés), `reset(état)`,
  `close(état)` ; signature C dans les docstrings.
- `EffectType` regroupe ces fonctions ; `effects.register(EffectType(…))`
  ajoute un effet externe (fonctions passées en paramètres : bibliothèque
  C, LADSPA / LV2, VST plus tard) ; registre `names(kind)`, `get`,
  `label_of`, `params_of`, `defaults`, `check_params`.
- `Chain(sr, canaux)` : effets en série ; `insert` (fondu d'entrée de
  10 ms), `remove`, `load` / `describe` (sauvegarde : nom, paramètres,
  bypass), `set_param`, `set_effect_bypass` (un effet), `set_bypass` (toute
  la chaîne), fondus de 10 ms, `reset`, `close`, `missing` (effets
  inconnus gardés mais muets) ; `process(bloc)` sur place.
- Amplifier : gain −60..+24 dB. Simple Delay : temps 1..2000 ms (350),
  réinjection 0..95 % (35), mélange 0..100 % (30). Distortion : douce /
  dure, gain d'entrée 0..40 dB (12), tonalité 500..20000 Hz (8000), niveau
  −40..+6 dB (−6), mélange (100). Chorus : vitesse 0,05..5 Hz (0,8),
  profondeur 0..10 ms (3), retard de base 5..30 ms (12), mélange (50).
- Ligne de commande (depuis `src/`) : `python3 -m effects --list` ;
  `python3 -m effects a.wav b.wav delay:time_ms=300 chorus --tail 1`.
- **Dans l'appli** (Phase 9 étape 11d1) : une chaîne par piste du pattern
  (`track_effects.py` : `{"effects": [{name, params, bypass}…], "active",
  "bypass"}`), clé `track_effects` du `.gvp` (absente : pistes sans effet),
  en direct dans `TrackRouter._track_effects`, recopiée dans le pattern
  comme les autres réglages de piste (Undo, duplication). La chaîne de la
  piste courante s'entend au monitoring de l'entrée (F8) : `InputMonitor.
  set_chain`, avant le gain de la piste, traitée à chaque bloc (queues
  quand l'entrée se tait) ; `track_effects.sync_chain` la met au niveau
  sans rouvrir les effets restés en place ; autre piste : chaîne neuve.
- **Bus par piste** (Phase 9 étape 12b1, `src/audio/mixer_buses.py`,
  mixin du `Mixer`) : `set_bus(id, chain, output)` (sortie : mix général
  ou un autre bus ; boucle d'envois refusée), `remove_bus` ; voix
  `play(…, bus=id)` / `set_voice_bus` (bus absent : mix général) ;
  `add_bus_source(id, fn)` (fn(tampon)) ; moteurs à sorties par canal :
  `add_channel_source(fn)` (fn(mix, outs), outs : 16 tampons ou None) et
  `set_channel_bus(canal, id)`. À chaque bloc : tampons des bus à zéro,
  voix et sources, puis chaque bus après ceux qui lui envoient — chaîne
  (si audible), ajout à sa sortie. FluidSynth : `synth.audio-channels` /
  `audio-groups` = 16, `fluid_synth_process` (une paire par canal, qui
  ajoute) ; sfizz : l'instance du canal (et celles en extinction) rendue
  au tampon du canal ; `render(out, outs=None)` sans outs : tout dans out
  (comme avant). Coût mesuré : 16 bus avec Delay et Chorus + FluidSynth,
  2,7 ms par bloc de 512 (budget 11,6 ms) ; 16 bus sans chaîne, 0,1 ms.
  Démonstration : `python3 -m audio.engines.fluidsynth_engine --bus`.
- **Bus des pistes dans l'appli** (Phase 9 étape 12d1) : seize bus au
  pilote, un par piste, chacun avec la chaîne de sa piste
  (`EffectsMixin._sync_effects_chain` : une chaîne par piste, gardée tant
  que le taux du pilote ne change pas, mise au niveau à chaque changement
  et à chaque rafraîchissement du monitoring ; description refusée
  annoncée une fois). Voix des clips, du Kit et de la Wave lancées dans
  `Mixer.voice_bus(piste)` (contexte propre au fil, `TrackRouter._on_bus`) ;
  FluidSynth et sfizz branchés par `add_channel_source`, chaque canal au
  bus de la première piste de banque qui le joue
  (`TrackRouter.channel_owner`, `channel_tracks`) ; « Paramètres des
  effets… » signale un canal partagé ; entrée monitorée rendue dans le bus
  de sa piste (`_monitor_route`), plus de chaîne sur l'`InputMonitor`.
  Jeu en direct (pads au pavé, contrôleur MIDI, clavier virtuel, Note
  Repeat, auditions) : voix sans bus ni contexte → `Mixer.live_bus`, le
  bus de la piste courante (posé par `_sync_effects_chain` et `_play`) ;
  métronome : `voice_bus(MASTER)`, mix général, jamais d'effets.
  Volume et pan avant les effets (Pré-Fader).
- **Appliquer les effets** (Phase 9 étape 12h1, `audio_process.render_effects`,
  `effects_changes`, `EffectsMixin._menu_apply_effects`) : chaîne des
  pistes audio visées gravée dans leurs clips, portée des Traitements
  (limiteurs, fichiers introuvables, format des Préférences), gain du clip
  appliqué avant la chaîne (nouveau clip au gain 1), mono → stéréo, queue
  ajoutée à la suite (−60 dBFS, 5 s au plus, le clip s'allonge) ; un seul
  point d'Undo ; chaîne ensuite retirée ; pistes MIDI ou de synthé : bip,
  « à faire avec Geler les pistes ». « Activer / retirer les effets »
  (`_menu_toggle_effects`) reprend l'ancien rôle d'« Appliquer ».
- **Export avec les effets** (Phase 9 étape 12f1) : le rendu hors temps
  réel (`audio_export._Session.sync_buses`) a les mêmes bus et chaînes que
  l'écoute — pattern, song (effets de chaque pattern à sa frontière),
  stems, préécoute des Traitements ; Bypass de la chaîne et chaînes retirées : fichier
  identique au rendu sans effet. Fin « résonance » : jusqu'au dernier écho
  au-dessus de −80 dBFS, 30 s au plus (`EffectType.memory`, `Chain.memory` :
  silence à attendre avant de croire les échos finis) ; fin « boucle » :
  échos repliés dans la boucle. `END_CUT` : longueur exacte (préécoute).
- **Menu Effets** (fenêtre principale) : Appliquer les effets en tête
  (Phase 9 étape 12i3) ; Audio > Amplifier, Simple Delay,
  Distortion, Chorus (ajout à la fin de la chaîne de la piste courante,
  Undo ; la remarque « entendu seulement sur l'entrée monitorée pour
  l'instant » des pistes non audio a disparu en 12d1) ; Midi > « Aucun effet MIDI pour l'instant » (indisponible) ;
  Ajouter un effet… (Ctrl+Shift+F, Phase 9 étape 11f1 : `AddEffectDialog`,
  effets disponibles et Ajouter — bouton, Entrée, double-clic —, effets de
  la piste, Supprimer — bouton, Suppr —, Paramètres… — bouton, Entrée —,
  « Dernière action » ; chaque ajout ou suppression entendu tout de suite ;
  Ok : un point d'Undo par opération dans l'ordre, Annuler : chaîne de
  l'ouverture ; Paramètres… ouvre le dialogue des paramètres, son Ok compte
  pour une opération) ; Paramètres des effets… (Ctrl+F, Phase 9 étape 11h1 :
  `EffectParamsDialog`, effets de la piste, paramètres « Temps : 350 ms »,
  Valeur — SpinCtrlDouble aux bornes, au pas et au nom du paramètre, liste
  déroulante pour un choix —, Valeur en texte — Entrée, arrondie au pas,
  refusée hors bornes avec un bip —, entendu tout de suite ; Ctrl+B bypass
  de l'effet, F9 de la chaîne, Ctrl+P / F2 lecture du pattern, Ctrl+L
  case « Boucle du pattern » (état de la boucle), F3 / F4 Mute / Solo exclusifs, F5 réinitialisés, « État » ; Ok :
  un seul point d'Undo, Annuler : ouverture rétablie — paramètres, Bypass
  de l'effet et de la chaîne, boucle, Mute / Solo (points d'Undo des
  actions retirés) — et lecture arrêtée si elle joue (avenant 11h2, aussi à
  l'Annuler d'Ajouter un effet… ; dialogues des Traitements : case Boucle
  du pattern, Annuler défait la boucle et F5) ; les points d'Undo des
  actions gardent la chaîne d'avant le dialogue ; `effects.check_value`) ; Activer / retirer les effets (chaîne appliquée / retirée des
  pistes sélectionnées, sinon de la courante, Undo) ; Bypass de la chaîne
  (F9 : mêmes pistes, annoncé, sauvegardé, sans point d'Undo) ; Bypass des
  effets (Ctrl+F9, Phase 9 étape 12i3 : chacun des effets de la chaîne en
  bypass, ou tous actifs s'ils l'étaient tous sur la piste courante ;
  Bypass de la chaîne inchangé ; comme F9, sans point d'Undo ; bip sans
  effet). Ces trois éléments sont des cases à cocher (`Item.check`,
  `menu_bar.refresh_checks`) à l'état de la piste courante, remises à
  l'ouverture d'un menu et après chaque changement (`_sync_effects_chain`).
- **Volume Pré-Fader / Post-Fader** (Phase 9 étape 13d1, `TrackRouter`
  `_track_post_fader`, `post_fader`, `voice_volume` / `voice_pan` /
  `voice_master_pan`, `bus_fader`, `sync_bus_gains`, `set_post_fader` ;
  clé `track_post_fader` du `.gvp`) : par piste ; Post-Fader — voix,
  CC7 / CC10 du canal (si la piste du bus du canal l'est) et entrée
  monitorée au neutre, volume (linéaire pour une piste audio, courbe GM
  sinon) et pan de piste (sans le pan global depuis la Phase 9 étape
  14b1) sur l'étage de volume de son bus
  (`Mixer.set_bus_gain`), 0 si la piste est muette ou hors solo (queues
  coupées) ; Pré-Fader : comme avant. Pistes neuves en Post-Fader, clé
  absente (projets d'avant) : Pré-Fader. Mixer > « Effets Pré-Fader »
  (Phase 9 étape 16b1 : mots de Reaper, cochée = volume Post-Fader
  ci-dessus, la chaîne avant le volume) : case à cocher, pistes visées,
  Undo. Export (pattern, song, stems, préécoute) :
  bus et étage de volume réglés sans rampe (`_Session.sync_buses`). Raccourcis
  déplacés : filtre des événements Alt+Shift+F, Doubler Ctrl+H, Diviser
  Shift+H.

### Boucle : fin exclue (Phase 9 étape 4b1)
- **Fin de boucle EXCLUE**, comme dans Sonar : quatre mesures vont de
  1:1:1 à 5:1:1 (`Pattern._loop_end` = premier pas hors de la boucle,
  None = fin du pattern) ; le lecteur garde sa fenêtre incluse, seule
  `LoopManager.compute_window` convertit.
- Shift+L pose la fin à la position (refusée au début de boucle ou avant,
  bip d'alerte) ; Points de boucle : « Fin du pattern » = la mesure
  suivante, Ok refusé si la fin n'est pas après le début ; Shift+Fin va à
  la fin exclue ; limiteurs ↔ boucle : fin = limiteur droit + 1.
- Projets : `.gvp` version 2 ; un projet version 1 (fin incluse) reçoit fin
  + 1 à la lecture (`ProjectManager.migrate`), même boucle entendue.
- **Limiteur droit exclu** lui aussi (Phase 9 étape 4d1) : o le pose à la
  position (refusé au limiteur gauche ou avant), Shift+O à la fin du
  pattern (mesure suivante), Fin y va ; annonces, titres d'Undo, dialogues
  (Sélection des limiteurs, Ctrl+Entrée, export audio de la sélection) en
  position exclue. En interne, `_lim_right` reste le dernier pas inclus
  (le code des plages traitait déjà [gauche, droit + 1)) ; la clé
  `limiters` du `.gvp` est inchangée.
- **Clips audio bornés à la fin de la boucle** (Phase 9 étape 6g2) :
  pattern en boucle, un clip qui dépasse la fin de la boucle s'arrête net
  au retour, à l'échantillon près, au lieu de sonner par-dessus le passage
  suivant (comme la préécoute des traitements) ; aussi quand la lecture
  reprend au milieu du clip. Sans boucle, et à l'export : inchangé.

### Barre de menus (F10, Phase 9 étape 1)
- **Même barre** dans la fenêtre principale, l'éditeur MIDI (Alt+4) et la
  fenêtre Songs (Alt+5), d'une description unique (`src/ui/menu_bar.py`) :
  Fichier, Edition, Transport, Aller à, Insertion, Piste, Pattern,
  Affichage, Traitement (sous-menus Audio et Midi), Effets, Mixer, Outils,
  Options, Fenêtres (1 - Fenêtre principale, 2 - Éditeur MIDI, 3 - Songs),
  Aide. Elle se remplira au fil des chantiers, pour ne plus devoir donner
  un raccourci à chaque nouvelle fonction.
- **Éléments d'édition et de mixage** (Phase 9 étape 3) : Edition (couper,
  copier, coller, coller par fusion, supprimer, supprimer avec
  presse-papier, effacer sans presse-papier, tout sélectionner / tout
  désélectionner, sous-menu Sélection), limiteurs dans Transport et Aller
  à, piste précédente / suivante, menu Pattern (changer de pattern,
  propriétés, enregistrer, dupliquer, sous-menu Redimensionner), menu
  Mixer (sous-menus Volume et Pan, global et piste, aux pas des
  raccourcis ; valeurs normales). Les éléments dont la touche ne marche
  que sur une liste (Suppr, Shift+Espace, Ctrl+Entrée, Alt+flèches,
  Shift+Retour arrière, Haut / Bas) agissent par méthode, quel que soit le
  focus. Suppr et Shift+Suppr sont annulables. Ctrl+P (pattern de
  démonstration) et Shift+P (pattern aléatoire) sont retirés. Dialogues des
  menus (`ui/dialogs_menu.py`, Phase 9 étape 3d1) : Régler… le volume ou
  le pan (global, piste), Choisir un pattern…, Redimensionner le
  pattern… (mesures, résolution), Régler le tempo… (premier tempo, ( ) et
  H, bouton Tap Tempo, case Click, résultat en lecture seule ; entendu en
  direct, tous les tempos en proportion) ; un point d'Undo chacun, rien si rien ne change.
  Éléments de l'éditeur MIDI (Phase 9 étape 3f1) : Insertion (insérer une
  note Ctrl+I, sans avancer Ctrl+U (Alt+I avant 29d1), avec dialogue Ctrl+Shift+N (3g4), entre deux
  A, dupliquer D, sans avancer Shift+D), Edition > Éditer l'événement…
  (Entrée), Affichage > Rafraîchir (R), Traitement > Midi > Note (Num 1 /
  3, 4 / 6, 7 / 9, 2 / 8, Ctrl+Num 2 / 8) ; les limiteurs de Transport
  aussi actifs dans l'éditeur.
  Changement de pattern (Phase 9 étape 4c6) : < / > pattern précédent /
  suivant, Ctrl+< premier, Ctrl+> dernier pattern non vide, bip aux bouts ;
  fenêtre principale seulement.
  Limiteurs (Phase 9 étape 3g4) : enregistrés dans le projet (clé
  `limiters` du `.gvp`, `ui/mw_limiters.py`), capturés par l'Undo, une
  entrée par commande (i, o, Shift+I, Shift+O, Alt+Début, Ctrl+A /
  Ctrl+Shift+A, Ctrl+Entrée, Ctrl+Début / Fin de l'éditeur) ; dialogue
  Sélection des limiteurs, Ctrl+Shift+I dans la fenêtre principale et
  l'éditeur (Points de boucle généralisés, `LimiterSelectDialog`).
- **Ouverture** : F10 (menu Fichier) ; Alt+lettre : F Fichier / Effets,
  E Edition, T Transport / Piste, G Aller à, I Insertion, P Pattern,
  A Affichage / Aide, R Traitement, M Mixer, O Outils, N Options,
  W Fenêtres. Une lettre partagée
  **alterne** entre ses menus, même menu ouvert (GTK alterne de lui-même ;
  menu ouvert, un rappel GTK sur chaque menu). Gauche / Droite : menu
  voisin ; Haut / Bas : élément ; Échap remonte d'un sous-menu où l'on est
  entré, sinon ferme la barre. **Alt seul** (Phase 9 étape 2, comme sous
  Windows et dans Firefox) : appuyé puis relâché sans autre touche, il
  ouvre Fichier ; menu ouvert, il referme la barre ; AltGr, Alt+lettre,
  Ctrl+Alt, un retour par Alt+Tab ne font rien.
- **Mode barre** (Phase 9 étape 9, comme la barre de Windows) : F10, Alt
  seul et Alt+lettre ouvrent leur menu **sur son titre**, sans élément
  sélectionné (Orca : « Fichier, Menu 1/6 »). Sur un titre : une **lettre
  seule** ouvre son menu, toujours sur son titre (lettre partagée :
  alternance) ; Gauche / Droite : menu voisin, en boucle ; Bas / Entrée :
  premier élément ; Haut : dernier ; Échap, F10, Alt seul : fermer la
  barre ; toute autre touche (lettre sans menu, chiffre, Tab, Ctrl+…) :
  bip système, sauf les modificateurs seuls. Dans un menu, Échap revient au
  titre ; d'un sous-menu non entré aussi. Toutes les touches du mode barre
  sont prises par menukeys : GTK passait celles d'un menu sans élément
  sélectionné à la barre, et wx au clavier de la fenêtre (les flèches
  jouaient les pads).
- **Paquet autonome `src/menukeys/`** (Phase 9 étape 2b3) : tout le
  clavier de la barre (raccourcis affichés sans être enregistrés, Alt
  seul, F10, Alt+lettre et alternance, lettres absentes des titres, Échap
  de sous-menu) pour toute appli wxPython sous GTK3, en un appel :
  `menukeys.enable(frame, accels, letters, taken)`, puis
  `handle_key(evt)` dans le clavier de la fenêtre ; démonstration :
  `python3 -m menukeys` (depuis `src/`). GroovyboxIt ne garde dans
  `ui/menu_bar.py` que ce qui lui est propre.
- **Priorité des commandes** : une commande Alt+lettre de la fenêtre passe
  avant les menus (Alt+X, Alt+L de la principale) ; dans l'éditeur MIDI,
  « insérer sans avancer » est sur Ctrl+U depuis la Phase 9 étape 29d1 (Alt+I
  avant, et Insertion n'y avait pas de lettre) : Alt+I y ouvre le menu
  Insertion, comme dans la fenêtre principale.
- **Raccourcis affichés** dans les éléments (« Enregistrer sous…
  Ctrl+Maj+S »), lus par Orca, mais jamais déclenchés par GTK : le clavier
  de la fenêtre reste seul à les déclencher (pas de double déclenchement,
  rien dans les champs de saisie). Un élément **rejoue son raccourci** par
  le vrai chemin du clavier de sa fenêtre ; sans effet à cet endroit, il
  l'annonce (« Grille… : sans effet ici ») ; une action qui dépend du focus
  a ses éléments explicites (Renommer la piste, le pattern, le song).
- **Éléments « (Indisponible) »** là où ils n'ont pas d'objet (Phase 9
  étape 3f3) : affichés en gris, mais sélectionnables et lus par le
  lecteur d'écran (« Notes (Indisponible) Ctrl+1 ») ; choisis, ils
  annoncent « … : indisponible dans cette fenêtre » sans rien faire. On
  repère ainsi les commandes d'une fenêtre à l'autre. (Jusqu'à 3f1 :
  éléments grisés, sautés par GTK, et « Aucune commande dans cette
  fenêtre » dans un menu tout grisé.)
- **Fichier de partout** : Nouveau projet, Ouvrir, Enregistrer,
  Enregistrer sous (menu et Ctrl+N / O / S / Shift+S) depuis l'éditeur
  MIDI et Songs, joués par la fenêtre principale ; la fenêtre d'origine
  reprend ensuite le focus. Quitter ferme l'appli de partout ; Alt+F4 dans
  l'éditeur ou Songs ne ferme que cette fenêtre.

### Monitoring de l'entrée audio (F8, Phase 8 étape 20)
- **Case « Monitoring de l'entrée (F8) »** des Options de l'enregistrement,
  **décochée** par défaut, gardée dans le projet (aucune donnée dans les
  patterns) ; **F8** la bascule depuis la fenêtre principale, quel que soit
  le focus, avec un point d'Undo et l'annonce « Monitoring de l'entrée
  activé (piste 3 — <entrée>) », « … activé (piste courante non audio) »
  ou « … désactivé ».
- Case cochée : l'entrée de la **piste courante**, si c'est une piste
  audio, s'entend **à l'arrêt, pendant la lecture et pendant une prise**
  (décompte compris), au **volume** et au **pan** de la piste (+ pan
  global), muette si la piste l'est (Mute, hors Solo) ; pendant la
  lecture, les clips de la piste s'entendent aussi. Changer de piste
  change l'entrée écoutée ; une piste MIDI n'écoute rien. Pas
  d'armement : R enregistre toujours sur la piste courante.
- **Un seul flux d'entrée** : pendant une prise, l'enregistrement relaie
  ce qu'il capte. Entrée refusée → bip d'alerte et barre d'état (pas
  redemandée avant un changement de piste ou d'entrée).
- Latence : bloc d'entrée de 256 échantillons, retard gardé sous trois
  blocs du mix ; la mise à jour suit la piste, le volume, le pan, le Mute
  en 100 ms au plus.
- **Larsen** : avec un micro et des haut-parleurs, le monitoring peut
  siffler — F8 le coupe tout de suite.

### Mode Overdub (R)
- Ajoute les nouvelles notes sans effacer les existantes
- Démarre aussi la lecture si elle n'est pas active
- Même traitement pour toutes les notes, d'où qu'elles viennent (grille,
  pads, Note Repeat, kit, contrôleur, synthé) — Phase 8 étape 13
- Sans « Enlever les doublons » à l'enregistrement, toutes les frappes
  sont gardées, même au même temps (comme Sonar) ; la case de grille
  montre la vélocité de la dernière ; la quantisation enlève ensuite les
  doublons

### Quantisation à l'enregistrement (Alt+Shift+Q)
- Dialogue « Quantisation à l'enregistrement » (fenêtre principale,
  éditeur MIDI) : case « Quantiser à l'enregistrement » (cochée par
  défaut), résolution (Quantisation courante — la liste de la fenêtre —, Grille
  courante, ou une valeur), force, swing, fenêtre, direction, « Enlever
  les doublons » (cochée par défaut), « Quantiser la vélocité » et sa
  liste ; Ok mémorise sans toucher aux notes (Undo)
- Chaque frappe : position quantisée par ces réglages
  (`QuantizeManager.snap_position`), vélocité quantisée si cochée ;
  doublons cochés → la frappe **remplace** la note de même hauteur, même
  canal, même temps, avec sa vélocité ; case de tête décochée → position
  jouée, frappes toutes gardées

### Mode Remplacement (Shift+R, ou R en mode Remplacer)
- Efface les notes de la piste courante (grille, KIT, PATCH) au fil du
  playback, **sans les jouer** : la piste se tait dans la plage remplacée
  (Phase 8 étape 16b1), remplacées par les nouvelles frappes ; en boucle,
  chaque passage remplace le précédent. Piste audio : voir Pistes audio

### Mode MPC « Remplacer puis Overdub » (Phase 8 étape 16d1)
- En boucle, le **premier passage remplace** (la piste se tait), les
  **suivants s'ajoutent** (annoncé « Rec (MPC) : Overdub ») ; la fin du
  décompte n'est pas un passage ; sans boucle, comme Remplacer
- Piste MIDI : les notes jouées au premier passage restent et sont
  rejouées ensuite ; piste audio : le premier passage remplace la plage
  puis est rejoué, les suivants deviennent des clips superposés (au Stop :
  « N passages (le premier remplace) »)

### Count-In (Ctrl+R)
- Le décompte des Options (1 mesure par défaut), puis Rec+Play démarre
  automatiquement, dans le mode des Options
- La première frappe pendant le Count-In est capturée sur le premier temps
- Démarre depuis la position courante du playhead

### Mode Erase (E)
- NumPad 1–8 : efface l'événement le plus proche du temps d'appui sur ce pad
- Pendant un enregistrement : E le quitte (métronome lancé par lui
  coupé) ; ressortir d'Erase reprend l'enregistrement **et relance le
  métronome** qui tournait (Phase 8 étape 13b2)
- Fonctionne en temps réel pendant la lecture
- Prend en charge la plage de notes MIDI tenues (effacement par plage)

### Prise et Undo (Phase 7 étape 10d2)
- R, Shift+R, Ctrl+R et l'activation d'Erase ouvrent une prise : un point
  d'Undo est posé avant, le projet est marqué modifié
- À l'arrêt, si `_tape` n'a pas changé, ce point est retiré et l'état
  « modifié » rétabli ; sinon Ctrl+Z annule toute la prise d'un coup
- Effacer sans rien jouer (Remplacement, Erase) compte comme une modification

---

## Transport avancé

Le transport est partagé entre la fenêtre principale, l'éditeur MIDI (Alt+4) et la fenêtre Songs (Alt+5).

### Modes lecture

| Touche | Action |
|---|---|
| Espace / P | Play / Pause (reprend depuis la position pausée) |
| Ctrl+Space | Goto Start + Play immédiat |
| V | Stop All (sons + pattern + Rec + Erase + reset position) |
| g | Goto Start |
| Shift+G | Goto End |
| l | Toggle boucle On/Off |
| U | Afficher l'état (Lecture/Pause/Arrêt) et la position (bar:beat:tick) |

### Navigation temporelle

| Touche | Déplacement |
|---|---|
| PageDown / PageUp | ±1 mesure |
| Ctrl+PageDown / Up | ±1 battement |
| Shift+PageDown / Up | ±1 tick (pas) |
| w / b | ±1 seconde |
| Ctrl+G | Boîte de dialogue Aller à (Unité + Valeur, affiche bar:beat:tick) |

### Position et unités

- Position interne en **ticks absolus** (offset flottant)
- `move_by_ticks/beats/bars/seconds` : déplacements relatifs avec clamp
- `navigate_bar` : snap sur la mesure la plus proche (fenêtre 100 ms, style DAW)
- Affichage : `bar:beat:tick / total` dans la barre de statut

### Panic (Ctrl+F12)

Arrêt immédiat de tous les sons + envoi CC#120 (All Sounds Off) + CC#121 (Reset All Controllers).

### Notes coupées et notes tenues (Phase 8 étape 6)

docs/DESIGN.md § Phase 8 étape 6a (N1-N3, N7-N9), 6b2.

- **Avant un Mute ou un Solo de piste** (X, Shift+X, S, Shift+S de la
  fenêtre principale et de l'éditeur MIDI, cases des propriétés de piste,
  F3, F4, F5 et la navigation en mode exclusif), en lecture comme à
  l'arrêt : **toutes les notes** de tous les moteurs sont coupées
  (`TrackRouter.cut_all_notes` : synthés, préécoute, kit, banque sur ses
  16 canaux).
- **Avant un changement de slot, de canal, de programme ou de banque**
  fait par l'utilisateur (propriétés de piste, Ctrl+T, Entrée ou
  double-clic sur un slot, Program Change reçu du contrôleur) : **les notes
  de la piste** (`cut_track_notes` : son canal courant sur une banque,
  `BankEngine.channel_sounds_off` ; le moteur de son slot sur un synthé ;
  la préécoute). Les pistes du même canal ou du même moteur perdent aussi
  leurs notes en cours.
- Un Program Change **rejoué par le pattern** ne coupe rien.
- Une coupure ne touche que les notes : All Sounds Off et pédale
  relâchée ; Pitch Bend et modulation sont gardés (contrairement au Panic).
- **Note tenue au contrôleur** : son relâchement va là où elle a été
  jouée (`MidiHandler._live_held`, `BankPreview._held` : moteur, canal et
  note retenus), même si la piste, le slot ou le canal ont changé
  entre-temps. On peut ainsi jouer un accord dont chaque note est sur un
  canal différent (une note, changer de piste, une autre…).

### MIDI CC supportés

| CC | Nom | Comportement |
|---|---|---|
| #1 | Mod Wheel | LFO vibrato : profondeur max ±2 demi-tons sur le pitch |
| #7 | Volume | Volume pad ou piste selon le focus |
| #10 | Pan | Pan pad ou piste selon le focus |
| #64 | Sustain Pedal | Sustain/release différé des notes actives |
| #120 | All Sounds Off | Arrêt immédiat de toutes les voix |
| #121 | Reset All Controllers | Réinitialisation (Mod, Sustain…) |
| #123 | All Notes Off | Arrêt propre de toutes les voix |

Depuis la Phase 7 étape 4, **tout** CC reçu (y compris ceux sans effet câblé)
est capturé pendant Rec dans `_tape` (etype `ETYPE_CC`, payload
`{"cc_num", "value"}`), affichable/filtrable/éditable dans la liste Ctrl+2 de
l'éditeur MIDI, en temps flottant non quantifié (Phase 7 étape 5b — un
contrôleur continu ne se tasse pas sur la grille). À la lecture, un CC
capturé rejoue le même effet que sa réception live, appliqué à la piste
d'origine de l'événement (`TrackRouter.on_cc_tape`) — CC#64/120/121/123
restent globaux. CC#1 (Mod Wheel) n'a plus qu'une seule copie, dans `_tape` :
la structure historique dédiée `_mod_tape` a été supprimée (Phase 7 étape 5h).

### Program Change

Capturé dans `_tape` (etype `ETYPE_PGM`, payload `{"program"}`). En mode
normal, sur un synthé WAV ou un kit, effet **provisoire**, live et à la
lecture : réassigne le slot du Rack de la piste (`assign_slot(track,
program % 16)`). Sur une piste **Banque** (Phase 7 étape 17) ou **Synth
SFZ** (Phase 8 étape 7), le Program Change change l'instrument de son
canal, où passe la piste ; voir « Banques de sons » et « Instruments SFZ ». Dans un pattern en **mode Rack 16 canaux** (Phase 8
étape 5), pas de pont : la piste passe sur le canal du Program Change,
donc sur son slot ; voir « Mode Rack 16 canaux ». Reçu du contrôleur, il
coupe d'abord les notes de la piste courante (Phase 8 étape 6 ; voir
« Notes coupées et notes tenues ») ; rejoué par le pattern, il ne coupe
rien.

### Pitch Bend temps réel

- `phase_incr` flottant dans le driver audio pour un pitch bend sans artefact
- Automation : enregistrement de la trajectoire complète pendant Rec, relecture exacte
- Capturé dans `_tape` (etype `ETYPE_BEND`, payload `{"value"}` -8192..+8191,
  canal MIDI d'origine), en temps flottant non quantifié comme les CC
  (Phase 7 étape 6). Relecture via `TrackRouter.on_bend_tape`. La structure
  historique dédiée `_bend_tape` a été supprimée (Phase 7 étape 6h1) ; un
  ancien `.gvp` qui en contient est converti à l'ouverture (canal 0).
- Suit le copier/couper/coller de piste et l'effacement par limiteurs comme
  les autres événements de `_tape`.
- Capturé même si aucun synthé n'est prêt sur la piste courante (comme les
  CC) ; statut « Pitch Bend: +N » (valeur brute) dans ce cas, en demi-tons
  sinon (Phase 7 étape 7d1).
- Le bend est un **état de canal**, comme en MIDI : une note PATCH ne porte
  plus de bend (Phase 7 étape 7f1) et joue avec l'état courant du moteur.
  Une molette tenue au note-on pendant Rec pose un point `ETYPE_BEND` au
  temps de la note si l'état de la piste y diffère (bend tenu avant
  d'armer l'enregistrement conservé, sans doublon). À temps égal, le bend
  est rejoué avant la note. Conséquence : deux notes qui se chevauchent
  partagent le même bend.
- Ancien champ `bend` par note (presets sauvés avant la Phase 7 étape 7h1) :
  converti à l'ouverture en points `ETYPE_BEND` selon la même règle, puis
  retiré des notes.

### Mod Wheel CC#1 — LFO vibrato

- Profondeur maximale configurable : ±2 demi-tons
- Automation : capturée dans `_tape` comme n'importe quel CC générique
  (Phase 7 étape 5h, `_mod_tape` supprimé), relecture via
  `TrackRouter.on_cc_tape` → `on_mod_tape`, synchronisée

---

## Volume et Pan

### Global
- Volume global : 0..200 (Ctrl+↑/↓, `+`/`-`, champ « Vol: » ; Ctrl+Retour arrière → volume et pan globaux des Préférences, Phase 8 étape 19) : volume maître du pilote audio, appliqué à tout le mixage ; 100 = gain ×1, 200 = ×2 (+6 dB, Phase 8 étape 8) : on baisse les instruments, on remonte le mix, le limiteur d'écoute rattrape les crêtes. Au-dessus de 100, l'annonce donne le gain : « Volume Global: 150 (+3,5 dB) »
- Pan global : -100..+100 (Ctrl+←/→, champ « Pan: » ; Ctrl+Retour arrière → valeur des Préférences, avec le volume, Phase 8 étape 19 ; Ctrl+0 retiré) : balance du mix entier sur l'étage Master du Mixer (`Mixer.set_master_pan`, Phase 9 étape 14b1, § 14a M6, comme le pan de la piste Master de Reaper) — mix → chaîne Master (`set_master_chain`) → balance (`pan_gains`, rampe de 10 ms, sans rampe à l'export) → volume global → limiteur ; voix du bus MASTER (bips, sons de test, métronome) ajoutées après la balance. Avant : décalage ajouté au pan de chaque piste (notes de grille, notes KIT / PATCH, clips, CC10 des canaux Banque / Synth SFZ, Phase 8 étape 18b1 ; bus en Post-Fader, 13d1) ; un projet au pan global non nul sonne autrement (pistes non déplacées, un côté du mix atténué). Pads joués en direct (`_mix_pan`) : pan du pad seul
- Une valeur par projet, sauvegardée dans la clé `master` du `.gvp` ; défauts dans `data/config.json` (`master_volume`, `master_pan`), appliqués au pilote dès le lancement (Phase 7 étape 15d1)

### Par pad (Voice Manager)
- Volume : 0..100 (Alt+↑/↓)
- Pan : -100..+100 (Alt+←/→ ; Alt+0 retiré, Phase 8 étape 19)
- Shift+Retour arrière hors de la liste des pistes : volume 100 et pan 0 du pad courant (Phase 8 étape 19)
- Mute / Solo (X, S)
- Durée en ms (configurable via PadPropertiesDialog)

### Par piste (TrackRouter)
- Volume : 0..100 (Alt+↑/↓ depuis la liste des pistes)
- Pan : -100..+100 (Alt+←/→)
- Shift+Retour arrière depuis la liste des pistes : volume 100 et pan 0 de la piste courante (Phase 8 étape 19 ; Alt+Retour arrière est pris par Orca)
- Retour arrière avec modificateur ne fait rien dans un champ de saisie
  (BPM, Vol:, Pan:, champs des pads), où il efface
- Mute (X) / Solo (S) par piste ; F5 les retire tous
- **Mute / Solo exclusifs** (Phase 8 étape 6, F3 / F4) : seule la piste
  courante est muette (ou en solo), les autres Mute (ou Solo) retirés ;
  Haut / Bas dans la liste des pistes y met la nouvelle piste. Les
  drapeaux Mute / Solo sont vraiment écrits (`.gvp`, Undo, export). Undo à
  l'activation, puis groupé pendant la navigation (moins d'une seconde).
  F4 en Mute exclusif passe en Solo exclusif, et inversement ; un second
  F3 / F4 quitte le mode et rétablit les Mute / Solo d'avant son
  activation (avec Undo). X / S quittent le mode (leur bascule
  s'applique) ; Shift+X quitte le Mute exclusif, Shift+S le Solo
  exclusif ; F5 quitte tout. Refusé pendant l'enregistrement ; quitté par
  Ctrl+N et Ctrl+O. État du mode : `MainWindow._exclusive`,
  `_exclusive_saved` (`ui/mw_tracks.py`).
- Appliqués en facteur multiplicatif lors du dispatch audio
- **En temps réel** (Phase 8 étape 18, docs/DESIGN.md § 18a) : un
  changement de volume ou de pan de la piste, ou du pan global, s'entend
  tout de suite sur ce qui sonne déjà — clips audio, notes Wave et Kit
  (registre des voix de `audio/track_live_mix.py`, même formule qu'au
  départ de la note, courbe GM comprise) ; pistes Banque / Synth SFZ par
  CC7 / CC10, ports MIDI externes par leurs CC. Rampe de 10 ms dans le
  Mixer (`Mixer.set_voice_gain`, gain courant → gain visé) : pas de clic.
  Ctrl+Z, changement de pattern et enchaînement du song recalculent aussi
  les voix en cours. Hors champ : l'export (réglages fixes du rendu),
  l'automation du volume / pan, les réglages de pad pendant qu'une note
  sonne. Les notes KIT / PATCH d'un kit ont désormais le pan de leur piste.
- Canal MIDI : Alt+Entrée sur la piste (propriétés), liste Canal ; piste N →
  canal N par défaut, un slot kit assigné met la piste sur le canal 10

---

## BPM, Tap Tempo et carte de tempo

- Plage : 1–600 BPM, à 0,01 près (Phase 7 étape 19d3)
- **Carte de tempo** (Phase 7 étape 19, docs/DESIGN.md § 19a1, § 19d2) :
  un tempo de départ (`_bpm`) et des changements instantanés
  (`_tempo_changes`, position en pas, éventuellement fractionnaire). Un
  changement égal au tempo qui le précède est retiré (comme Sonar). Pas de
  rampes. Sauvée dans le `.gvp` (`"tempo_changes"`, absente = tempo unique)
  et dans l'Undo ; suit la copie, le redimensionnement, le doublement (la
  seconde moitié repart du tempo de départ) et la division du pattern ;
  vidée par « Nouveau pattern », gardée par Shift+Suppr.
- **Le player suit la carte** (`TempoMap`, pas ↔ secondes par morceaux) :
  lecture, boucle, position, pause, enregistrement, effacement, métronome,
  décompte (au tempo de la position de reprise), Note Repeat, dialogue
  Aller à en secondes, temps affiché. Un changement de tempo en lecture
  garde la position musicale. En mode song, chaque pattern a sa carte.
- **Champ BPM, Tap Tempo (H), `(` ou `5` (+5), `)` (−5)** : **tous les
  tempos changent dans la même proportion**, celle qui amène le tempo en
  vigueur à la position à la nouvelle valeur (pour ralentir tout un morceau
  et l'étudier). Le champ (SpinCtrl entier) affiche le tempo en vigueur à
  la position, arrondi : après un déplacement à l'arrêt, à l'arrêt de la
  lecture, et pendant la lecture à chaque changement franchi (lu par le
  lecteur d'écran). Tap Tempo pose un Undo ; le champ et ±5 non.
- **Tap Tempo (H)** : 4 frappes minimum pour émettre le BPM ; pause > 2 s repart de zéro
- **Dialogue Tempo (Alt+Shift+T, fenêtre principale et éditeur MIDI)** :
  liste « 1:1:1, 92 BPM, départ », « 21:2:1, 70 BPM »… ; Insérer (à la
  position courante, modifiable), Modifier, Supprimer (pas le départ),
  **Tap Tempo**, case **Click (métronome)**, Fermer ; Entrée = Modifier,
  Suppr = Supprimer, Échap = Fermer. Tap Tempo (Phase 7 étape 19i1) :
  Entrée ou Espace = une frappe, mécanique de H ; le tempo sélectionné
  prend la valeur tapée et tous les autres suivent en proportion ; le
  bouton garde le focus et dit le tempo obtenu (« Tap Tempo : 120 BPM »).
  La case Click active ou coupe le click comme la touche C. Le
  dialogue d'édition : Mesure, Temps, Pas, BPM (texte, « 46,5 ») et, pour
  Modifier, la portée : « Changer le tempo le plus récent », « Changer
  tous les tempos à cette valeur » (un seul tempo reste), « Changer tous
  les tempos proportionnellement ». Un Undo par changement (« Tempo :
  insérer 70 BPM à 21:2:1 »…) ; en lecture, le changement s'entend aussitôt.
- Durées des notes : toujours en millisecondes ; les ms par pas
  (quantisation des durées, grille et dialogue de l'éditeur MIDI) prennent
  le tempo de la position.

---

## Signatures rythmiques

Phase 7 étape 20 (docs/DESIGN.md § 20a1, 20e2) :

- **Une signature par pattern** (numérateur 1..16, dénominateur 2, 4, 8,
  16), sauvée dans le `.gvp` (`"num_beats"`, `"denominator"`, absents =
  4/4) ; chaque pattern d'un song garde la sienne. Pas de changement de
  signature à l'intérieur d'un pattern.
- **Le temps est le dénominateur** (comme la documentation de Cakewalk) :
  en 6/8, 6 temps de croche, positions 1:1:1 à 1:6:x, un click par croche
  avec accent sur le 1. **Le BPM reste compté en noires.**
- **Résolution** (remplace « Pas ») : 1/16, 1/32, 1/64, 1/128 ; pas par
  mesure = résolution × numérateur / dénominateur (3/4 en 1/16 : 12 ;
  6/8 : 12 ; 5/4 : 20 ; 7/8 : 14 ; 4/4 : 16 comme avant).
- **Valeurs de note** : « 1/16 » de la grille, de la quantisation, de
  l'enregistrement et du Note Repeat est une double croche quelle que soit
  la signature (« 1 mes. » reste une mesure) ; grille de quantisation
  continue depuis le début du pattern.
- **Changer la signature garde les notes en place dans le temps** : seules
  les barres de mesure bougent, le nombre de mesures est recalculé pour
  garder la longueur ; tempos et boucle inchangés.
- **Propriétés du pattern (Alt+Entrée)** : Nom, Début, Longueur, **Tempo
  (BPM)**, **Signature, temps par mesure**, **Signature, valeur du temps**,
  **Résolution**, Boucler, Action. Le Tempo (tempo de départ, arrondi)
  change tous les tempos dans la même proportion ; **tempo et signature
  s'appliquent en direct** (click et lecture suivent), Annuler les
  rétablit, Ok les garde (l'Undo ramène l'état d'avant le dialogue) ;
  longueur et résolution s'appliquent à Ok (la résolution garde
  mesure:pas des notes). « Nouveau » : pattern neuf dans la signature et
  au tempo choisis.
- **Grille de la fenêtre principale** : seules les colonnes de la mesure
  sont actives (12 en 3/4 à 1/16) ; curseur et flèches bornés, case hors
  mesure refusée.

---

## Pitch Shifting (`pyrubberband`)

- Algorithme : Rubber Band (C++), bindings Python via `pyrubberband`
- Pitch pur : **pas de changement de durée** (phase vocoder / WSOLA)
- Pré-calcul de toutes les notes de la gamme au chargement d'un patch
- Si la gamme ou l'octave change, le pré-calcul est relancé en arrière-plan
- Cache par `(midi_note, duration_ms)` → `pygame.Sound`

---

## Points de bouclage et cross-fading

### Détection (`AudioTools.find_loop_points`)
- Analyse la fin du sample (queue) par corrélation avec le reste du signal
- Paramètres : `tail_ratio` (part analysée, défaut 15%) et `min_corr` (seuil, défaut 0.98)
- Retourne `(loop_start, loop_end)` en secondes, ou `None` si aucun point valide
- Cross-fade aux points de bouclage : appliqué lors du pré-calcul dans `SynthEngine`

### Chunk `smpl` dans les fichiers WAV
- Certains fichiers WAV (sortie FluidSynth, Kontakt…) embarquent des loop points dans le chunk `smpl`
- `AudioSampler.from_file()` lit ce chunk automatiquement

### Script `tools/find_loop_points.py`
- Analyse tous les samples d'un patch et met à jour `patch.json` (`loop_start`/`loop_end` par sample)
- Option `--dry-run` : affiche les résultats sans modifier le fichier
- Options : `--tail`, `--min-corr`

*Statut : détection implémentée, cross-fade FluidSynth-style appliqué dans AudioSampler. Interface graphique d'édition manuelle non terminée.*

---

## Export MIDI (Alt+Shift+E)

Exporte le pattern courant en fichier MIDI standard (`src/midi/midi_export.py`,
Phase 7 étape 10), depuis la fenêtre principale ou l'éditeur MIDI. Un
dialogue propose `Pat_NN[_nom].mid` dans `exports_dir`.

**Choix « Pattern courant / Song courant »** (Phase 8 étape 4,
docs/DESIGN.md § 4a) : dans la fenêtre principale et l'éditeur MIDI,
Alt+Shift+E ouvre d'abord le dialogue « Exporter en MIDI », à deux
lignes : « Exporter : Pattern courant (Pat_02 Intro) » et « Exporter : Song
courant (Song_01 Mon song, 3 patterns) » (« vide » pour un song sans
pattern, refusé ensuite). Entrée valide. Le dernier choix est sélectionné
à l'ouverture, gardé pour la session (« Pattern courant » au premier
export). Annuler : « Export MIDI annulé ». La fenêtre Songs exporte
directement le song courant, sans ce choix. Depuis la Phase 8 étape 15,
l'export audio (Alt+Shift+W) choisit sa source dans son propre dialogue
(voir Export audio).

- SMF de type 1, 480 ticks par noire ; piste conductor : nom, tempo
  (un temps = 60/BPM, quel que soit le nombre de pas), un `set_tempo` par
  changement de la carte de tempo (Phase 7 étape 19b1), signature du
  pattern (Phase 7 étape 20b1) ;
  fins de notes calculées au tempo en vigueur sur la note
- Une piste SMF par piste non vide et audible, nommée d'après son slot, sur
  le canal de la piste ; en tête : Program Change du slot, volume (CC7,
  atténué du gain GM du slot), pan (CC10), reverb et chorus à 0 (CC91,
  CC93)
- Mute et solo suivis comme au rejeu (Phase 7 étape 12f2) : une piste
  muette ou hors solo n'est pas exportée ; les cases de grille d'un pad
  muet ou hors solo non plus
- Vélocité d'une case de grille = gain joué :
  `round(127 · min(1, vel/100 · volume du pad/100))` (une case par défaut
  sort à 127) ; KIT et PATCH gardent leur vélocité
- Notes d'un synthé transposées de la transposition GM du slot
- Le fichier finit pile à la fin du pattern (Phase 7 étape 12i2) : une
  note qui déborde est coupée, un événement hors du pattern est omis
- Notes : grille (gamme du pattern pour un synthé, note du son du pad
  pour un kit), KIT, PATCH ; les PATCH d'une piste sans synthé, muettes au
  rejeu, ne sont pas écrites ; CC, Program Change et Pitch Bend capturés
- Notes de kit converties en GM (Phase 7 étape 11) : grille d'une piste
  kit et KIT, via `gm_note_map` du kit chargé ; un son sans
  correspondance garde sa note et est signalé au statut
  (`— non converti en GM : Libellé (note)`)
- Non exportés : pan des pads, canal d'origine des événements, résonance
  des notes au-delà de la fin du pattern
- Un seul kit chargé à la fois : toutes les pistes kit sont converties
  avec la table du kit du slot courant
- Au démarrage, à Ctrl+N et à Ctrl+O, une piste sur un slot Kit restée sur
  son canal par défaut passe au canal 10, dans tous les patterns (Phase 8
  étape 3) ; un autre canal est un choix, gardé. Ni Undo ni projet modifié ;
  Ctrl+O annonce « — N pistes kit mises au canal 10 ». Un ancien projet sans
  canaux enregistrés est traité de même
- Une piste sur un slot Kit est toujours écrite au canal 10 (Phase 8 étape
  2p2), quel que soit le canal enregistré : un pattern créé sans réglage a
  ses pistes sur le kit du slot 0, mais aux canaux 1, 2, 3…
- Piste sur slot Banque (Phase 7 étape 17) : banque et programme viennent
  de ses événements (entête) ; à tick égal, CC0 et CC32 avant le Program
  Change ; chaque événement sur le canal courant de la piste ; nom de
  piste = nom du preset ; notes KIT non converties
- Notes PATCH d'une piste sur un kit : écrites telles quelles (notes GM),
  dans les deux modes, puisqu'elles sonnent (Phase 8 étape 5f1).
- Pattern en **mode Rack 16 canaux** (Phase 8 étape 5f1, § 5a M18) : le
  canal de chaque piste suit ses Program Change quel que soit son slot
  (Program Change, CC0 et CC32 sur leur propre canal) ; chaque piste est
  décrite par le slot que joue son canal à 1.1.1 (canal de son entête,
  sinon le sien) : programme de tête, transposition, gain, conversion du
  kit ; elle garde son canal, kit compris (pas de « kit → 10 »). Limite :
  une piste qui passe en cours de morceau sur un canal d'un autre type de
  slot garde les réglages GM de son slot de départ.

**Export d'un song** (Phase 8 étape 2, docs/DESIGN.md § 2a E5-E10, E15) :
Alt+Shift+E dans la fenêtre Songs exporte le song courant, comme « Song
courant » dans la fenêtre principale et l'éditeur MIDI (Phase 8 étape 4).
Le dialogue
propose `Song_NN[_nom].mid` dans `exports_dir`. Le pattern en cours
d'édition est rangé d'abord ; un song vide est refusé.
- Chaque pattern est écrit une fois, en entier, comme en lecture (ses
  points de boucle sont ignorés), avec son tempo, sa carte de tempo, sa
  signature et son propre état : slots, mix, mute et solo, canaux, voix
  des pads, gamme. Le Rack et le kit sont ceux du projet.
- Piste conductor : nom du song ; à chaque pattern, un marqueur à son
  libellé, puis le tempo et la signature s'ils changent.
- État des pistes : complet au premier pattern joué sur un canal
  (programme, CC7, CC10, CC91, CC93) ; ensuite, seulement ce qui diffère
  de l'état laissé sur ce canal, événements enregistrés compris.
- Une note qui déborde sur le pattern suivant garde sa durée, au tempo de
  ce pattern ; elle n'est coupée qu'à la fin du song.
- Une piste n'est omise que si elle est vide, muette ou hors solo dans
  tous les patterns. Son nom est celui de son slot au premier pattern où
  elle joue ; une piste en Banque prend le nom de son slot.
- Le fichier d'un pattern seul est inchangé : un pattern est un song d'un
  seul segment, sans marqueur.
- Compte rendu : « Song 01 exporté : Song_01.mid (3 patterns) ».

---

## Export audio (Alt+Shift+W)

Rendu du pattern courant, du song courant, de la sélection ou du
presse-papier en fichier WAV (`src/audio/audio_export.py`, Phase 8 étape
1), depuis la fenêtre principale, l'éditeur MIDI et la fenêtre Songs ;
pistes séparées (Phase 8 étape 2). Depuis la Phase 8 étape 15, **un seul
dialogue** (« Exporter en audio ») où l'on choisit aussi la source, puis
le nom du fichier ; Alt+Shift+S (export de la sélection) est retiré. Les
plans et leurs avenants sont dans `docs/DESIGN.md` (§ Phase 8 étape 1a,
1d2, 1h3, 1h6, 1h8, 1h11, 2a, 4a, 15a).

**Parcours** :
1. La lecture est mise en pause, position gardée. Un second export pendant
   un rendu est refusé (« Export audio déjà en cours »).
2. Dialogue « **Exporter en audio** », focus sur la source :
   - **Source** : « Pattern courant (Pat_02 Intro) », « Song courant
     (Song_01 Mon song, 3 patterns) », « Sélection », « Boucle (2:1:1 à
     4:1:1) » (Phase 9 étape 13d3 ; « Boucle (aucune boucle posée) »),
     « Presse-papier ».
     Alt+Shift+W ouvre sur la dernière source utilisée ; la fenêtre Songs,
     sur son song ; dans l'éditeur MIDI, le presse-papier est celui des
     notes ;
   - **Exporter les pistes sélectionnées** (décochée : toutes les pistes) :
     les pistes sélectionnées de la liste des pistes, sinon la piste
     courante ; pour un song, les mêmes numéros dans chaque pattern ;
     grisée pour le presse-papier ;
   - **Tenir compte des Mutes**, **Tenir compte des Solos** (cochées : on
     exporte ce qu'on entend ; décochées, les pistes muettes ou hors solo
     sont exportées quand même ; l'écoute n'est pas touchée) ;
   - **Début / Fin de la sélection** (mesure:temps:pas, préremplis par les
     limiteurs ou tout le pattern), actifs pour la source Sélection ;
     invalides ou fin avant début : message, le dialogue reste ouvert ;
   - **Fin** : « Boucle exacte (résonance repliée) » (défaut) ou
     « Pattern + résonance » (« Song », « Sélection », « Presse-papier +
     résonance » selon la source) ; pour un song, la fin proposée suit son
     mode boucle et n'est pas gardée pour les patterns ;
   - **Format** : 16 bits (défaut, avec dither TPDF), 24 bits, 32 bits
     flottant ; stéréo, 44,1 kHz ;
   - **Sortie** : « Mix » (défaut), « Pistes séparées » ou « Mix +
     pistes » (voir plus bas) ;
   - **Normaliser** (décochée) ; si cochée, **Mesure** (Crête, RMS, LUFS-I
     par défaut) et **Niveau visé** de −24 à 0 dB (−14 par défaut).

   Entrée sur une liste valide. Song vide ou presse-papier vide : refusés
   après ce dialogue (« Song vide — … », « Presse-papier vide ») ; source
   Boucle sans point de boucle : bip, « Aucune boucle posée — … ».
3. Dialogue du fichier : `Pat_NN[_nom].wav`, `Song_NN[_nom].wav`,
   `…_selection.wav`, `…_boucle.wav` ou `…_presse-papier.wav`. Le dossier proposé est le
   dernier choisi dans la session, sinon `exports_dir`. Les choix du
   dialogue sont gardés pour la session une fois le fichier choisi :
   Annuler à l'un ou l'autre dialogue ne change rien.
4. Le rendu tourne dans un fil, et le statut annonce l'avancement
   (« Export audio : 40 % »).
5. Compte rendu : fichier, durée, fin, format, normalisation, réduction du
   limiteur, résonance coupée, messages de chargement. Par exemple :
   « Pattern 01 exporté en WAV : Pat_01.wav — 9,60 s, boucle exacte,
   16 bits — normalisé à −6 LUFS-I : +4,20 dB — limiteur : −3,10 dB au
   plus » ; avec des pistes choisies : « Pattern 02 (pistes 2, 4) … ».

**Rendu** : hors temps réel, à l'échantillon près, avec les moteurs de
l'appli. Ce sont des copies (sons, synthés, FluidSynth) branchées sur un
`Mixer` sans carte son : l'écoute n'est pas touchée.
- **Ce qui est rendu** : ce qu'on entend en lecture. La carte de tempo, la
  signature, le mute et le solo des pistes (sauf cases « Tenir compte »
  décochées) et des pads, les volumes et pans
  (pads, pistes, globaux), la courbe GM et l'état des banques. Ni le
  métronome ni le Note Repeat.
- **Passage à blanc** d'abord : les événements sont joués une fois sans
  rien mixer. Les chargements à la volée (patch assigné par Program
  Change) sont ainsi demandés, et le rendu les attend.
- **Boucle exacte** : longueur exacte du pattern, en régime établi. Le
  pattern est rendu deux fois (ou plus si la résonance est plus longue) et
  le dernier passage est gardé, comme le « 2nd pass render » de Reaper. La
  jonction sonne comme la lecture en boucle (charleston coupée par son
  groupe, notes tenues).
- **Pattern + résonance** : le pattern, puis la résonance jusqu'au
  dernier échantillon non nul (plafond 30 s, signalé).
- **Gain** : si « Normaliser », le niveau mesuré est amené au niveau visé,
  vers le haut ou vers le bas. LUFS-I suit l'UIT-R BS.1770-4 (pondération
  K, portes −70 LUFS et −10 LU). Ensuite, toujours, un **limiteur**
  brickwall tient les crêtes à −0,3 dBFS : anticipation 5 ms, retour
  50 ms, stéréo liée, circulaire en boucle exacte. Hors des crêtes, le
  fichier garde le niveau du mixage.

**Sources Sélection, Boucle et Presse-papier** :
- **Sélection** : les pistes sélectionnées (case cochée) ou toutes les
  pistes, entre « Début » et « Fin de la sélection » (les modifier ne
  déplace pas les limiteurs). Le pas de fin est compris en entier. Les
  instruments des banques sont réglés comme à la position de début ; les
  notes commencées avant sont ignorées.
- **Boucle** (Phase 9 étape 13d3, `_loop_export_window`) : comme
  Sélection, entre les points de boucle du pattern courant (fin de boucle
  exclue, comme à l'écoute ; un point absent : début ou fin du pattern),
  un seul passage ; « Fin : Boucle exacte » donne un fichier qui boucle
  sans raccord. Aucun point de boucle posé : refusé (bip).
- **Presse-papier** : celui de la fenêtre.
  - Fenêtre principale, presse-papier des pistes : rendu depuis 0, au
    tempo du pattern courant, sur les pistes d'origine (leur état
    actuel), remis à l'échelle si la résolution diffère.
  - Éditeur MIDI, presse-papier des notes : du début de la mesure de la
    première note à la fin de celle de la dernière ; notes seulement.

**Source Song** (Phase 8 étape 2, § 2a E1, E2, E11, E15 ; fenêtre
Songs : son song) :
- Rendu continu : chaque pattern une fois, en entier, à sa place, par sa
  carte de tempo. À chaque frontière, à l'échantillon près, l'état du
  pattern est appliqué (slots, mix, mute et solo, canaux, gamme, voix des
  pads, banques), comme en lecture ; les voix en cours continuent, et une
  charleston fermée coupe l'ouverte du pattern précédent.
- Le passage à blanc parcourt tout le song et charge aussi les patchs des
  patterns suivants.
- Fin proposée : boucle exacte si le song est en mode boucle (l'état du
  premier pattern est rétabli à la reprise), sinon « Song + résonance ».
  Ce choix n'est pas gardé pour les patterns.
- Pattern en cours d'édition rangé une fois le fichier choisi ; song vide
  refusé. Compte
  rendu : « Song 01 exporté en WAV : Song_01.wav (2 patterns) — … ».

**Pistes séparées (stems)** (Phase 8 étape 2l1, § 2a E3, E4, E12-E14) :
- Un rendu par piste non vide (du pattern, de la sélection, du
  presse-papier ou d'au moins un pattern du song), ramené à la longueur du
  mix. Une piste muette ou hors solo donne un rendu silencieux, qui n'est
  pas écrit.
- **Gain commun** : normalisation et limiteur calculés sur le mix, puis
  appliqués tels quels à chaque piste. La somme des stems redonne le mix
  (vérifié à 1e-6 près en flottant), sauf un groupe de mute partagé entre
  deux pistes, ou deux pistes sur un même canal de banque.
- Fichiers dans un sous-dossier du nom du fichier :
  `Song_01/Song_01_03_Piano_1.wav` (numéro de piste, nom du slot, ou
  `Track_NN`). Avec « Mix + pistes », le mix est écrit à côté du dossier.
- Avancement sur le mix puis chaque piste. Compte rendu : « … : Song_01.wav
  + 4 pistes séparées dans Song_01/ — … ».

**Non exportés** : autres fréquences et formats compressés, réverbération
et chorus de FluidSynth, true peak, stems en MIDI (le SMF de type 1
sépare déjà les pistes), sélection temporelle dans un song.

---

## Import MIDI (Alt+Shift+I)

Importe un fichier MIDI standard dans le **pattern courant**
(`src/midi/midi_import.py`, Phase 7 étape 18, docs/DESIGN.md § 18a1),
depuis la fenêtre principale ou l'éditeur MIDI. Un `.mid` = un pattern ;
l'import est l'inverse de l'export, et un aller-retour rend le même
pattern (pan à ±1 près).

- **Dialogue** : `*.mid` et `*.midi`, ouvert dans le dernier dossier
  validé de la session, sinon `exports_dir`. Le fichier est lu avant toute
  question : un fichier illisible n'est signalé qu'au statut. Lecture
  tolérante (octet de données hors 0..127 ramené à 127). SMF de type 2
  refusé.
- **Pattern courant remplacé** : confirmation Oui / Non (Non par défaut)
  s'il n'est pas vide ; lecture arrêtée, lecteur remis à 1.1.1, Undo
  « Import MIDI : nom.mid ». Nom du pattern = nom de la piste conductor,
  sinon nom du fichier (type 0 : nom de son unique piste) ; boucle, mute,
  solo et voix d'un pattern neuf.
- **Slot** : toutes les pistes importées vont sur le premier slot Banque
  du Rack ; sans slot Banque, l'import en crée un dans le premier slot
  vide, avec `gm_soundfont` (emplacement qui la tient déjà, sinon premier
  emplacement libre, sinon le premier) ; Rack plein sans slot Banque :
  import refusé en Banque GM, accepté en mode Rack.
- **Choix « Banque GM / Rack 16 canaux »** (Phase 8 étape 5f1,
  `ImportModeDialog`) après la lecture du fichier, avant la confirmation ;
  dernier choix gardé pour la session ; Annuler = « Import MIDI annulé ».
  Rack 16 canaux : mêmes pistes et même slot Banque, pattern en mode Rack
  (chaque canal joue son slot, voir « Mode Rack 16 canaux ») ; le compte
  rendu finit par « mode Rack 16 canaux » et les avertissements du kit.
- **Pistes** : une piste par couple (piste SMF, canal), dans l'ordre du
  fichier (un type 0 donne une piste par canal) ; au-delà de 16, les
  pistes d'un même canal sont fusionnées. Canal de la piste = canal MIDI ;
  nom SMF → nom de la piste (nom du pad de même numéro).
- **Entête** : Program Change, CC0 et CC32 placés avant la première note
  d'une piste vont à 1.1.1 (CC0, CC32, Program Change ; le dernier de
  chaque type l'emporte). CC7 et CC10 placés avant la première note
  règlent le volume et le pan de la piste.
- **Événements** : notes → PATCH (durée en ms au tempo en vigueur sur la note ; note on
  de vélocité 0 = note off ; note jamais fermée fermée à la fin de sa
  piste) ; CC, Pitch Bend, Program Change à leur position exacte (temps
  flottant), sur leur canal. Ignorés et comptés : aftertouch, SysEx,
  métas autres que nom, tempo, signature, fin de piste.
- **Temps** : notes **arrondies au pas** : la plus petite résolution
  (1/16 … 1/128) qui les place toutes exactement, sinon 1/128 et arrondi.
  Signature : la première du fichier (Phase 7 étape 20b1) ; les
  changements suivants sont comptés et ignorés ; une signature non prise
  en charge (dénominateur hors de 2, 4, 8, 16) est lue en 4/4. Tempo
  de départ = dernier tempo au tick 0 (120 sans tempo) ; chaque tempo
  suivant devient un changement de la carte, à 0,01 près (Phase 7
  étape 19). Longueur
  = fin la plus tardive, arrondie à la mesure, 1 à 999 mesures. Une
  mesure vide au début est gardée (TiMidity, lui, la saute par défaut).
- **Compte rendu** au statut : pistes, mesures, BPM, résolution, signature, slot créé, notes
  déplacées, changements de tempo, signature, fusion, événements perdus,
  messages ignorés.
- Pas encore : notes en temps flottant (chantier reporté, non urgent ;
  venir).

---

## Mode Song

### Structure d'un Song

```
Song
  ├── MAX_SONGS   16
  ├── _idx        int (0–15)
  ├── _name       str
  ├── _sequence   [int]  indices 0-based dans _pattern_list (0..98)
  └── _looping    bool
```

- 16 songs disponibles (Song_01–Song_16)
- Chaque song = une liste ordonnée de patterns (un pattern peut apparaître plusieurs fois)
- `label()` : `"Nom (n)"` avec le nombre d'entrées dans la séquence

### SongWindow (Alt+5)

Fenêtre dédiée à la composition de songs :
- **Liste Patterns disponibles** : 99 patterns (Entrée ou double-clic pour ajouter à la fin ; Ctrl+Entrée pour insérer avant la position)
- **Séquence** : liste ordonnée des patterns du song courant (Suppr pour retirer, Alt+↑/↓ pour réordonner)
- **Liste Songs** : 16 songs (sélection du song courant)
- Transport Song-aware : Play/Pause, Goto Start/End, navigate_bar inter-patterns
- Persistance du song courant (`cur_song`) dans le projet
- **Alt+Shift+E** : export MIDI du song courant ; **Alt+Shift+W** : dialogue
  d'export audio sur la source Song (Phase 8 étapes 2 et 15, voir Export
  MIDI et Export audio). Compte rendu dans la ligne d'état de la fenêtre.

### Lecture Song

- Le player enchaîne les patterns dans l'ordre de la séquence ; chacun est
  joué une fois, en entier, avec son propre état (slots, mix, voix des
  pads, gamme), rétabli à son passage. Pour l'export, `song_segments`
  (`src/song.py`) fige chaque pattern du song (`SongSegment`)
- `navigate_bar` fonctionne en mode song : si en fin de pattern, passe au pattern suivant/précédent
- PageDown/PageUp naviguent mesure par mesure entre les patterns
- La boucle (`l`) s'applique au song entier

---

## TrackEditor — édition multi-pistes

### Sélection de pistes

```
TrackEditor
  ├── _sel_tracks    set[int]   pistes sélectionnées
  ├── _lim_left      int | None step de début de plage temporelle
  └── _lim_right     int | None step de fin de plage temporelle
```

| Raccourci | Action |
|---|---|
| Ctrl+A | Sélectionner toutes les pistes + limiteurs sur plage complète |
| Ctrl+Shift+A | Désélectionner tout + réinitialiser les limiteurs |
| Shift+Espace | Ajouter/retirer la piste courante de la sélection (non-adjacente) |
| Shift+↑/↓ | Étendre la sélection vers le haut/bas (adjacentes) |
| ↑/↓ | Naviguer entre les pistes (sélection multi-pistes préservée) |

### Limiteurs temporels (in/out points)

| Raccourci | Action |
|---|---|
| i | Poser le limiteur gauche (In) à la position courante du playhead |
| o | Poser le limiteur droit (Out) à la position courante du playhead |
| Shift+I | Limiteur gauche au début du pattern (step 0) |
| Shift+O | Limiteur droit à la fin du pattern (dernier step) |
| Début (Home) | Aller au limiteur gauche |
| Fin (End) | Aller au limiteur droit |
| Shift+Début | Aller au début de la boucle |
| Shift+Fin | Aller à la fin de la boucle |
| Ctrl+Début | Aller au début absolu du pattern (step 0) |
| Ctrl+Fin | Aller à la fin absolue du pattern (dernier step) |

### Presse-papier pistes

| Raccourci | Action |
|---|---|
| Ctrl+C | Copier la plage des limiteurs (tout le pattern sans limiteurs) des pistes sélectionnées |
| Ctrl+X | Couper avec silence : copie, puis efface la plage (notes d'avant raccourcies, clips coupés, entête de banque gardée) |
| Ctrl+D | Couper sans silence : comme Ctrl+X, puis la suite des pistes visées recule de la longueur de la plage |
| Ctrl+V | Coller à la position courante, au pas près (Phase 9 étape 30d1 ; avant : à sa mesure) ; seule la longueur copiée est remplacée |
| Shift+V | Coller par fusion (grille max + tape union) |
| Ctrl+Suppr | Effacer sans presse-papier : comme Ctrl+X, sans copier |
| Suppr | Supprimer la sélection : les pistes, dans la liste des pistes seulement |
| Shift+Suppr | Réinitialiser le pattern entier |

Plage : entre les limiteurs, le droit exclu ; sans limiteurs, tout le pattern ; un seul : l'autre au
début ou à la fin (Phase 9 étape 28, `src/time_remove.py`, `src/ui/mw_edit_range.py`). Refusées
pendant la lecture et l'enregistrement, sur une piste gelée (sauf Ctrl+C) et sur la ligne Master.

Dans l'éditeur MIDI (Phase 9 étape 29c1) : les mêmes touches, et Shift+V. Elles visent les lignes
sélectionnées (notes, CC, Program Change, Pitch Bend ; pas les lignes Tempo), sinon la plage des
limiteurs des pistes de l'éditeur (mode Notes : la courante ; mode Tous : les sélectionnées). Ctrl+D
avec une sélection : la plage du premier au dernier pas sélectionné, refusé si un événement non
sélectionné y commence. Presse-papier des événements (`_EventClipboard` : copie de chaque événement,
plage, pistes) ; Ctrl+V colle au pas de la ligne du curseur et remplace la plage d'arrivée, Shift+V
fusionne ; un seul des deux presse-papiers à la fois, Ctrl+V colle la dernière copie dans les deux
fenêtres. Refusées aussi sur une piste audio (l'éditeur ne montre pas les clips). La liste de
l'éditeur montre tout le pattern, quels que soient les limiteurs, et la sélection ne les déplace pas ;
Suppr sans sélection supprime la seule ligne du curseur (essai de 29c1).
Affichage > Afficher seulement la plage des limiteurs (Ctrl+H, éditeur seul, Phase 9 étape 29e1) :
case décochée par défaut et gardée pour la session ; cochée, la liste ne montre que ce qui commence
entre les limiteurs (droit exclu ; sans limiteurs, tout le pattern) et suit les limiteurs posés ; après
i, o, Shift+I, Shift+O ou Ctrl+Shift+I, le curseur garde sa ligne, sinon la plus proche, et la position
de lecture ne bouge pas (Phase 9 étape 30b1).
Mode Ripple, auto-décalage (Phase 9 étape 30d1, `src/ripple.py`, `src/ui/mw_ripple.py`) : Options >
Mode Ripple (auto-décalage)… (Ctrl+Shift+P, fenêtre principale et éditeur MIDI ; boutons radio, mode
dans le libellé de l'élément) : Désactivé (défaut),
Sur une piste (la courante), Sur toutes les pistes (les sélectionnées, sinon toutes) ; un mode par
pattern, clé `ripple` du `.gvp`, Undo, copié par Dupliquer le pattern. En Ripple : Ctrl+X, Ctrl+Suppr
(et Suppr de l'éditeur) rebouchent la plage comme Ctrl+D ; Ctrl+V pousse la suite de la longueur
copiée exacte puis colle (Sur une piste : la première piste du presse-papier) ; Shift+V reste une
fusion ; Ctrl+G va au-delà de la fin, Ctrl+V et Shift+V y collent et allongent le pattern ; Insérer un
media sur la piste courante pousse la suite de sa longueur exacte. Toutes les
pistes du pattern visées (aussi une seule piste, et Ctrl+D hors Ripple avec toutes les pistes
sélectionnées) : couper raccourcit le pattern à la mesure entière, pousser l'allonge, tempos, boucle et
limiteurs suivent ; annonces « Ripple, … ». Enregistrer en Ripple (Phase 9 étape 30e1) :
la suite des pistes visées (la courante comprise) est mise de côté au départ de la prise, le pattern
s'allonge à chaque fin atteinte, et à l'arrêt la suite revient poussée au pas près de la longueur
enregistrée ; un seul Undo ; boucle On : Off le temps de la prise, remise à l'arrêt.
Noms des notes (Phase 9 étape 29f2) : une seule convention, 60 = C4, libellé « 36: C2 » (numéro MIDI
compté à partir de 0) dans la liste de l'éditeur, le clavier virtuel, le filtre, la boîte d'édition
d'une note et Insérer un événement ; une note de grille d'une piste à notes (synthé, banque, SFZ) prend
la note jouée, avec son pad (« 36: C2  Pad 8 », mode Tous « Note, 36: C2, Pad 8 ») ; pad de kit
« Pad 2: Snare » ; les annonces gardent le nom seul. Clavier virtuel : Entrée insère la note par la boîte
d'insertion (Ctrl+Shift+N, curseur sur la note insérée), Ctrl+Entrée insère sans avancer, Shift+Entrée insère puis avance.
Numpad 0 joue, sans bouger, les notes sélectionnées, sinon l'accord ou la note du curseur.

Le presse-papier est **cross-pattern** et dure toute la session : on peut copier d'un pattern
et coller dans un autre, ou dans un autre projet ouvert ensuite. Il n'est pas enregistré dans
le projet (`.gvp`), seulement dans l'historique d'Undo (Ctrl+Z le rend). Il retient les pistes
d'origine (`_ClipboardData.tracks`, Phase 8 étape 1h12, pour l'export audio du presse-papier ;
`"tracks"` dans l'état de l'Undo, absent : 0..n−1) et la plage copiée (`range`, Phase 9 étape
28c1 : tout ce qui y commence est remplacé au collage, sauf l'entête de banque de la piste
d'arrivée ; absente : mesures entières ; l'export audio du presse-papier ne rend qu'elle). Un clip
copié retient son fichier en chemin absolu (`src_path`) : collé dans un autre projet, le fichier est
copié dans le dossier des prises de celui-ci. Coller est refusé pour un clip audio vers une piste
MIDI et pour des événements MIDI vers une piste audio.

---

## UndoManager

Historique des annulations avec pile future (redo).

```
UndoManager
  ├── MAX_HISTORY     50
  ├── _history        deque[UndoEntry]
  └── _future         list[UndoEntry]
```

| Raccourci | Action |
|---|---|
| Ctrl+Z | Annuler (Undo) |
| Shift+Z | Refaire (Redo) |
| Ctrl+Shift+Z | Afficher l'historique des annulations (dialog) |

`_add_undo(title)` est appelé avant ~20 actions destructives (cocher/décocher cellule, modifier BPM, renommer, quantiser, dupliquer, coller, etc.). Depuis les Phase 7 étapes 13 et 15, les réglages de mixage et les boucles y passent aussi, et marquent le projet modifié :
- **mute et solo** des pistes et des pads : X, S, Shift+X et Shift+S, sur la liste des pistes, sur les pads et dans l'éditeur MIDI (une seule entrée pour toutes les pistes sélectionnées), et les boutons Mute et Solo des pads ;
- **volume et pan** des pistes et des pads : Alt+↑/↓, Alt+←/→, Shift+Retour arrière, les CC7 et CC10 du contrôleur, les SpinCtrl Volume et Pan des pads ;
- **volume et pan globaux** : Ctrl+↑/↓, Ctrl+←/→, Ctrl+Retour arrière, `+`/`-`, les champs « Vol: » et « Pan: » ;
- **points de boucle** : Ctrl+L, Shift+L, Alt+L, le dialogue Ctrl+Shift+L ; et la case **« Boucler » d'un song** ;
- les dialogues de propriétés de piste et de pad (entrée retirée si Annuler ou si rien n'a changé).

Rien n'est enregistré si la valeur ne change pas (volume déjà à 100, Shift+Retour arrière sur une piste déjà à 100 / 0, Shift+X sans rien de muet, Ok du dialogue de boucle sans changement).

`_add_mix_undo(title, key)` : les changements successifs d'un même volume ou pan (même `key`, moins de 1 s entre deux, sans autre action entre eux) ne forment qu'une entrée, dont le titre suit la valeur atteinte (`Volume piste 2: 80`, `Pan pad 5: -20`, `Volume global: 75`). Un tour de bouton rotatif s'annule ainsi d'un seul Ctrl+Z. Les bascules et les boucles font une entrée chacune (`Début de boucle: 2:2:1`, `Song 03: boucle On`).

`pop_last_undo()` : retire la dernière entrée — utilisé après annulation d'un dialog (Cancel ou valeur inchangée). L'état « modifié » d'avant est rétabli (Phase 7 étape 16d1).

**Point propre** (Phase 7 étape 16) : `UndoManager` numérote les états (`current_id`, `saved_id`, `state_id` de chaque entrée). Le projet est « modifié » (astérisque du titre, sauvegarde proposée à la fermeture) quand l'état courant n'est pas celui du fichier :
- revenir par Ctrl+Z à l'état sauvegardé efface l'astérisque, et la fermeture ne propose rien ;
- Ctrl+Z au-delà d'une sauvegarde, ou Shift+Z, remet l'astérisque ;
- une annulation (dialogue annulé, F2 inchangé, prise live sans effet) rétablit l'état d'avant.

L'historique appartient au projet : **Ctrl+O et Ctrl+N le vident** (Undo et Redo).

---

## ProjectManager — Fichier projet `.gvp`

Format `.gvp` (JSON renommé) : regroupe le rack, les 99 patterns et les 16 songs dans un seul fichier.

```json
{
  "version": 1,
  "rack":     { ... },
  "patterns": [ ... ],
  "songs":    [ ... ],
  "cur_song": 0,
  "master":   { "volume": 100, "pan": 0 }
}
```

| Raccourci | Action |
|---|---|
| Ctrl+N | Nouveau projet (demande confirmation si modifié ; vide l'historique d'Undo) |
| Ctrl+O | Ouvrir un projet (.gvp ou .json ; vide l'historique d'Undo) |
| Ctrl+S | Enregistrer le projet |
| Ctrl+Shift+S | Enregistrer sous… |
| Ctrl+Shift+W | Dupliquer le pattern courant vers un autre slot |

- Les projets sont créés dans le répertoire `data/PROJECTS/` (créé si absent)
- Le titre de la fenêtre principale affiche le nom du projet courant
- Le song courant (`cur_song`) est persisté dans le projet
- Le volume et le pan globaux (`master`) sont persistés dans le projet ; un ancien projet sans la clé prend les défauts de `data/config.json`

---

## Renommage (F2)

`F2` renomme l'élément courant selon le focus :
- Focus liste des pistes → renomme la piste
- Focus liste des patterns → renomme le pattern
- Depuis SongWindow → renomme le song courant
- Focus ailleurs → renomme le pattern courant

Un `_add_undo` est posé avant le dialog ; si l'utilisateur annule ou laisse le nom inchangé, `pop_last_undo()` retire l'entrée.

---

## Sérialisations — Fichiers JSON

### Projet (`.gvp` ou `preset_*.json`)

```json
{
  "version": 1,
  "rack": {
    "slots": [
      { "index": 0, "type": "kit",   "name": "TR-707",
        "config": { "kit": "/chemin/tr_707.json" } },
      { "index": 1, "type": "synth", "name": "Piano",
        "config": { "patch": "/chemin/Piano" } },
      { "index": 5, "type": "bank",  "name": "FluidR3_GM",
        "config": { "bank_slot": 0 } },
      { "index": 6, "type": "sfz",   "name": "Discord GM — Melodic",
        "config": { "sfz_source": "Discord-SFZ-GM-Bank/Discord GM/Melodic",
                    "sfz_gain_db": -10 } }
    ],
    "bank_files": ["/usr/share/sounds/sf2/FluidR3_GM.sf2", null, null, null]
  },
  "patterns": [
    {
      "name": "",
      "bpm": 100,
      "tempo_changes": [[32, 80], [40.5, 46.5]],
      "num_bars": 1,
      "num_steps": 16,
      "num_beats": 4,
      "denominator": 4,
      "rack_mode": false,
      "start_bar": 0,
      "looping": true,
      "loop_start": null,
      "loop_end": null,
      "loop_count": 0,
      "track_slots":   [0, 0, 0, 0, 0, 0, 0, 0],
      "track_mutes":   [false, "…"],
      "track_solos":   [false, "…"],
      "track_volumes": [100, "…"],
      "track_pans":    [0, "…"],
      "voices":        [{ "name": "", "volume": 100, "pan": 0, "mute": false,
                          "solo": false, "duration_ms": 500 }, "…"],
      "tape_v2":       [[[time, etype, dur_ms, channel, payload], "…"], "… (une liste par piste)"]
    },
    "…"
  ],
  "songs": [
    { "name": "", "sequence": [0, 2, 1], "looping": false },
    "…"
  ],
  "cur_song": 0,
  "master":   { "volume": 100, "pan": 0 }
}
```

- Le projet sauvegarde l'intégralité des 99 patterns + le rack complet + les 16 songs.
- `tape` remplace les anciens `kit_tape` / `patch_tape` / `curpattern` ; les trois etypes G/K/P sont sérialisés en une seule liste.

### Kit (`data/kits/tr_707.json`)

```json
{
  "name": "TR-707",
  "pads": [
    { "pad": 1, "note": 35, "filename": "/chemin/35_BassDrum2.wav", "label": "Kick 2", "mute_group": 0 },
    "…"
  ]
}
```

### Patch (`/PATCHS/Piano/patch.json`)

```json
{
  "name": "Piano",
  "loop": false,
  "loop_start": null,
  "loop_end": null,
  "samples": [
    { "file": "01_C1.wav", "root": "C1" },
    "…"
  ]
}
```

---

## Interface graphique

### Fenêtres

| Raccourci | Fenêtre | Description |
|---|---|---|
| (principale) | MainWindow | Grille séquenceur + listes + contrôles |
| Alt+4 | MidiEditorWindow | Éditeur MIDI événements (Phase 6) |
| Alt+5 | SongWindow | Composition de songs |

### Fenêtre principale — widgets

| Widget | Type | Description |
|---|---|---|
| Grille | CheckBox 16×16 | Séquenceur pas-à-pas |
| Liste Quantisation | ListBox | Valeurs de quant (1/1 à 1/128) |
| Liste Patterns | ListBox | 99 patterns (Pattern 01–99) |
| Liste Mode | ListBox | Mode Pad / Mode Keyboard |
| Liste Gammes | ListBox | Gammes disponibles |
| Liste Slots | ListBox | 16 slots du Rack ; parcourir la liste n'en charge aucun (Phase 8 étape 5d3) : Ctrl+T, Entrée ou double-clic assigne le slot listé à la piste et le charge, Alt+X y charge un kit, un patch ou une banque (sons chargés seulement si c'est le slot de la piste courante) |
| Liste Pistes | ListBox | 16 pistes du pattern courant |
| Liste Pads | ListBox | 16 pads de la piste courante |
| Liste Vel Level | ListBox | Niveaux de quantification vélocité MIDI |
| Liste MIDI Ports | ListBox | Ports MIDI in disponibles |
| Barre de statut | ListBox (1 item) | Messages d'état accessibles |

### Grille (séquenceur)

- 16 lignes (pads) × 16 colonnes (pas)
- Cases à cocher — accessibles au lecteur d'écran
- Navigation clavier : flèches, Entrée (cocher/décocher + jouer la ligne), Shift+Entrée (décocher + jouer)
- Autoplay : cocher/décocher une case rejoue automatiquement la ligne courante
- La valeur d'une case = vélocité (0 ou 1–127)

### Éditeur MIDI — MidiEditorWindow (Alt+4)

Fenêtre d'édition liste des événements MIDI du pattern courant.

**Modes d'affichage :**
- Ctrl+1 (MODE_NOTES, mode par défaut) : piste courante seulement, groupée par
  accord (format historique : `BBT  TrNN  Nom  Vel:NNN  [Dur:NNNms]`)
- Ctrl+2 (MODE_ALL) : tous les événements des pistes sélectionnées (grille +
  tape KIT/PATCH + CC/Program Change/Pitch Bend), en **liste plate, sans
  regroupement**, un événement par ligne :
  - Note : `index: position, Canal N, Note, numéro (nom), Durée NNNms, Vel NNN`
  - CC générique : `index: position, Canal N, CC, Numéro NN (nom), Valeur NNN`
  - Program Change : `index: position, Canal N, Program Change, Program NN (nom)`
  - Pitch Bend : `index: position, Canal N, Pitch Bend, Valeur +NNN`
  - Tempo (Phase 7 étape 19f1) : `index: position, Tempo, NN BPM[, départ]`,
    en tête de sa position, quelles que soient les pistes sélectionnées ; le
    tempo de départ est toujours listé (une liste n'est jamais vide)
    (même format que les autres types depuis la Phase 7 étape 6d1)
  - `index` = position 1-based de la ligne dans la liste affichée (pas un
    compteur d'accord) ; `Canal` = canal MIDI réel de l'événement
    (`TapeEvent.channel`, 0-15)

**Navigation :**
- Mode Notes (Ctrl+1) : ←/→ = groupe temporel (accord) précédent/suivant
  (joue la note) ; ↑/↓ = note précédente/suivante dans l'accord courant
- Mode Tous les événements (Ctrl+2) : ←/→ inactifs (pas de notion de groupe
  en liste plate) ; ↑/↓ = navigation **native** de la ListBox (`evt.Skip()`,
  pas de `SetSelection()` programmatique — nécessaire pour qu'Orca annonce
  la ligne, cf. section accessibilité ci-dessous) — événement précédent/
  suivant un par un, index affiché en tête de ligne mis à jour par la
  navigation elle-même ; `EVT_LISTBOX` (`_on_listbox_select`) synchronise le
  playhead et joue la note si l'événement en est une, silencieux sinon
  (CC/Bend)
- Home/End : premier/dernier événement (les deux modes)

**Sélection :**
- Ctrl+A : sélectionner tout / Ctrl+Shift+A : désélectionner
- Mode Notes (Ctrl+1) : Shift+←/→ = sélectionner/désélectionner le groupe (accord)
  + avancer ; Shift+↑/↓ = sélectionner une note individuelle dans l'accord
- Mode Tous les événements (Ctrl+2, liste plate) : Shift+↑/↓ = sélectionner/
  désélectionner l'événement précédent/suivant, un à la fois, **sans**
  regroupement par offset (`_select_move_up_flat`/`_select_move_down_flat` —
  la version groupée par accord ne convient pas à une liste plate). Shift+←/→
  non adapté pour ce mode (←/→ déjà neutralisés hors sélection, cf. Navigation
  ci-dessus) — pas de besoin identifié pour l'instant.
  **Ancrage** : si l'événement courant n'est pas encore sélectionné (première
  pression, ou après une navigation libre sans Shift), il est d'abord
  sélectionné sans déplacer le curseur, avant que les pressions suivantes
  n'étendent la sélection événement par événement — sinon le tout premier
  événement visité n'est jamais inclus dans la sélection (bug corrigé).
- Alt+Shift+F (Ctrl+Shift+F avant la Phase 9 étape 11d1) : EventFilterDialog — filtre = mécanisme de sélection (pas un affichage
  séparé) ; type (Notes/Pitch Bend/Mod Wheel/CC générique/Program Change ; Poly AT/
  Channel Pressure/SysEx toujours reportés), note/vélocité/pitch bend/numéro et valeur
  de CC/numéro de program/position ; Ok/Appliquer remplacent la sélection,
  Ajouter/Supprimer la modifient, Réinitialiser la vide, Effacer le filtre remet les
  critères à un état permissif. Dernier état mémorisé en session
  (`DrumPlayer._event_filter_state`, comme les derniers paramètres de quantisation :
  survit à l'undo/redo, pas écrit dans le .gvp)

**Édition :**
- Entrée sur une note : dialog pitch / position (Bar/Beat/Tick) / longueur / vélocité
  (`_MidiEventEditDialog`) — le listbox de note/pad reflète la même convention que
  la liste (`_dialog_note_choices`) : PATCH → note MIDI brute, KIT → nom de pad,
  GRID → résolu selon le slot (pitch réel si synthé, nom de pad sinon)
- Entrée sur un événement Pitch Bend, CC ou Program Change, en MODE_ALL
  (Ctrl+2) uniquement : dialog dédié position (Bar/Beat/Tick) + valeur
  (`_CcEventEditDialog`, bend -8192..8191, CC/program 0..127) —
  `edit_bend_event`/`edit_cc_event`/`edit_pgm_event` dans `MidiEditor`. Valeur
  seule modifiée → position exacte (fraction de pas) conservée ; position
  modifiée → posé sur le pas entier choisi
- Entrée sur une ligne Tempo : le dialogue d'édition du dialogue Tempo
  (position, BPM, portée), Undo par la fenêtre principale (Phase 7 étape 19f1)
- Suppr : supprimer l'élément courant ou la sélection (Phase 7 étape 7b1)
  - sélection : tous les événements sélectionnés, quel que soit leur type
    (notes, CC, Program Change, Pitch Bend)
  - sans sélection, curseur sur une note : l'accord entier (les CC/PGM/bends
    du même pas sont conservés)
  - sans sélection, curseur sur un CC, un Program Change ou un Pitch Bend
    (Ctrl+2) : cet événement seul
  - curseur sur une ligne Tempo : ce changement de tempo ; le tempo de
    départ ne se supprime pas (Phase 7 étape 19f1)
- Limiteurs (i/o) : le limiteur droit inclut tout son pas, fraction comprise
  (un CC/bend à 5.4 est dans une plage qui finit au pas 5 — Phase 7 étape 6g2)
- Ctrl+C/X/V : presse-papier événements (cross-pistes)
- Ctrl+Z / Shift+Z : Undo/Redo
- Ctrl+Shift+Q : QuantizeDialog
- Ctrl+Q / Shift+Q : quantiser sans dialog

**Limiteurs :** i/o posent In/Out ; Shift+I/O pour début/fin du pattern.

**Transport partagé :** Espace, g, Shift+G, PageDown/Up, w, b, l, U, Ctrl+G, Ctrl+Shift+G, Ctrl+F12 identiques à la fenêtre principale.

Le mode d'affichage (piste seule / tout) est mémorisé entre les ouvertures (Alt+4 rouvre dans le dernier mode).

**Statut MIDI live :** `_midi_status_ctrl` (ListBox à un item, distincte de
`_status_ctrl` utilisée pour les annonces de navigation/sélection) affiche en
temps réel le dernier message MIDI reçu du clavier externe (Note On/Off, CC,
Pitch Bend), tant que la fenêtre est ouverte. `format_midi_status()`/
`CC_NAMES`/`MidiHandler._notify_editor_midi()` dans `ui/midi_handler.py`,
branché en tête de `on_note_on`/`on_note_off`/`on_cc`/`on_pitch_bend`. Chan
1-based ; `Num` affiche le nom standard MIDI 1.0 du contrôleur entre
parenthèses s'il est connu (`CC_NAMES`), sinon le numéro seul :
- Note On  : `Note: On, Chan: 10, Pitch: 48 (C4), Vel: 100`
- Note Off : `Note: Off, Chan: 1, Pitch: 60 (C4)` (pas de vélocité — non transmise par `MidiManager`)
- CC       : `CC, Chan: 1, Num: 64 (Sustain Pedal), Val: 126`
- Pitch Bend : `Pitch Bend, Chan: 1, Val: +500`

### Gestion du focus et Enter sur ListBox (GTK)

Sur Linux/GTK, la touche Entrée sur une `wx.ListBox` est interceptée par GTK et transformée en `EVT_LISTBOX_DCLICK` **avant** qu'elle n'atteigne `EVT_CHAR_HOOK`. Solution utilisée : handler `EVT_LISTBOX_DCLICK` avec `wx.GetKeyState(wx.WXK_RETURN)` pour distinguer Entrée d'un vrai double-clic.

### Astuces d'accessibilité (Orca / AT-SPI)

Toutes les astuces et recettes d'accessibilité (listes, SpinCtrl,
libellés des champs, dialogues, ligne d'état, barre de menus, focus entre
fenêtres, clavier, vérifications sans Orca et tests) sont rassemblées
dans `docs/accessibility_orca_gtk.md` (Phase 9 étape 26h1 ; renommé à la
Phase 9 étape 27d1, ancien nom `docs/accessibility.md`).

---

## Boîtes de dialogue

| Classe | Module | Déclencheur | Description |
|---|---|---|---|
| `KeyboardHelpDialog` | dialogs_simple | F1 | Aide raccourcis clavier |
| `GenRowDialog` | dialogs_simple | Traitement > Midi | Générer un motif sur la ligne + choisir la quantisation |
| `InsertEventDialog` | dialogs_insert_event | Ctrl+Shift+E | Insérer une note, un CC, un Pitch Bend ou un Program Change (Phase 9 étape 26b4) |
| `QuantizeDialog` | dialogs_temporal | Ctrl+Shift+Q | Quant + force, swing, fenêtre, direction, débuts/durées |
| `GridDialog` | dialogs_properties | Ctrl+Shift+G | Résolution de grille (4 mes. à 1/128) |
| `GotoDialog` | dialogs_temporal | Ctrl+G | Aller à une position (bar:beat:tick) |
| `LoopSelectDialog` | dialogs_temporal | Ctrl+Shift+L | Points de boucle (début, fin, répétitions) |
| `EventFilterDialog` | dialogs_temporal | Alt+Shift+F | Filtre/sélection d'événements MIDI par type (dont Tempo, Phase 7 étape 19f1), note, vélocité, pitch bend, position |
| `SavePatternDialog` | dialogs_simple | (interne) | Sauvegarder le pattern sous un nouveau nom |
| `RenameDialog` | dialogs_simple | F2 | Renommer piste, pattern ou song |
| `TrackPropertiesDialog` | dialogs_properties | Alt+Entrée (ou Ctrl+Maj+T) sur piste | Propriétés de la piste (slot, canal, programme, transposition et gain GM du slot, volume, pan, mute, solo ; sur une banque : programme du canal, banque MSB / LSB, en direct ; en mode Rack, le slot est le canal, Phase 8 étape 5d1) ; liste sélectionnée par le code = curseur clavier placé aussi (5d2) |
| `TrackSelectDialog` | dialogs_properties | Ctrl+Entrée (liste pistes) | Sélection de pistes + plage BBT |
| `PatternPropertiesDialog` | dialogs_properties | Alt+Entrée sur pattern | Propriétés du pattern (nom, début, longueur, tempo, signature, résolution ; tempo et signature en direct, Phase 7 étape 20 ; case Mode Rack 16 canaux, Phase 8 étape 5d1) |
| `TempoDialog` | dialogs_tempo | Alt+Shift+T | Liste des tempos du pattern : insérer, modifier, supprimer (Phase 7 étape 19f1) ; Tap Tempo et case Click (19i1) |
| `TempoEditDialog` | dialogs_tempo | Insérer / Modifier, Entrée sur une ligne Tempo | Position, BPM et portée d'un tempo |
| `PadPropertiesDialog` | dialogs_properties | Alt+Entrée sur grille | Propriétés du pad (volume, pan, mute, solo, durée, mute_group) |
| `UndoHistoryDialog` | dialogs_simple | Ctrl+Shift+Z | Historique des annulations |
| `ExplorerDialog` | dialogs | Alt+X | Sélection du type de ressource à charger |
| `BankSlotDialog` | dialogs_bank | Alt+X → Banque | Emplacement (1 à 4) et fichier SF2/SF3 du slot courant |
| `PreferencesDialog` | dialogs_preferences | Alt+Shift+P (fenêtre principale, éditeur MIDI, fenêtre Songs) | Préférences à onglets : Général, Matériel, Audio, Midi, Traitement (Phase 9 étape 7d1), Projet, Raccourcis, Divers ; Gauche / Droite sur l'onglet, Ctrl+Tab / Ctrl+Shift+Tab ; Ok, Annuler, Appliquer, Valeurs par défaut de l'onglet (Phase 8 étape 10) |
| `ExportTargetDialog` | dialogs_simple | Alt+Shift+E (fenêtre principale, éditeur MIDI) | Ce qu'on exporte en MIDI : pattern courant ou song courant ; dernier choix gardé (Phase 8 étape 4 ; plus pour l'audio depuis l'étape 15) |
| `ImportModeDialog` | dialogs_simple | Alt+Shift+I, après le fichier | Import en Banque GM ou en Rack 16 canaux ; dernier choix gardé (Phase 8 étape 5f1) |
| `AudioExportDialog` | dialogs_simple | Alt+Shift+W (fenêtre principale, éditeur MIDI, fenêtre Songs), avant le nom du fichier | « Exporter en audio » : source (pattern, song, sélection, presse-papier), pistes sélectionnées, Mutes, Solos, début et fin de la sélection, fin, format, sortie (mix, pistes séparées, les deux), Normaliser, mesure, niveau visé (Phase 8 étapes 1, 2 et 15) |
| `RecordOptionsDialog` | dialogs_simple | Ctrl+Shift+R (fenêtre principale, éditeur MIDI, fenêtre Songs) | Options de l'enregistrement : mode (table extensible), clic et décompte pendant la lecture, clic et décompte pendant l'enregistrement (Phase 8 étape 16) |

### ExplorerDialog (Alt+X)

ListBox avec 8 items :
- **Projects** : ouvre un projet `.gvp` dans `projects_dir`
- **Preset** : ouvre un FileDialog dans `presets_dir`, charge le fichier `.json` sélectionné
- **Kit** : ouvre un FileDialog dans `kits_dir`, affecte le kit au slot courant
- **Patch** : ouvre un FileDialog dans `patches_dir`, affecte le patch au slot courant (SYNTH)
- **Sound** : ouvre un FileDialog dans `samples_dir`, remplace le WAV du pad courant
- **Banque** : `BankSlotDialog` — le slot courant devient un slot Banque
  (emplacement, fichier ; nom du slot = nom du fichier ; Undo)
- **SFZ** : slot Synth SFZ (Phase 8 étape 7h1)
- **Media** : insérer un media audio ou MIDI, comme Insertion > Insérer un
  media… (navigateur du paquet `src/mediabrowser/`, Phase 9 étape 21f1)

Le double-clic sur un item valide directement la sélection (`EVT_LISTBOX_DCLICK → EndModal(ID_OK)`).

---

## Chargement des ressources

### Projet
1. `rack.from_dict(data["rack"])` — restaure les 16 slots
2. `_pattern_list[i].from_dict(p)` pour chaque pattern
3. `_song_list[i].from_dict(s)` pour chaque song
4. Pour chaque slot KIT distinct utilisé par les pistes : `_load_kit_slot(slot_idx)`
5. Pour le slot de la piste courante si SYNTH : `_router.load_slot_preview(cur_slot)`
6. `_router.clear_slot_synths()` — invalide le cache des moteurs SYNTH

### Kit
- `sound_manager.load_kit(json_path)` → met à jour `drum_sounds[16]` et `note_map`
- Labels des pads mis à jour dans `voice_manager`
- `mute_groups` synchronisés entre `SoundManager` et `VoiceManager`

### Patch
- `_router.reload_slot(slot_idx)` → invalide l'ancien moteur, crée un `SynthEngine`, pré-calcule
- Toutes les pistes utilisant ce slot bénéficient du nouveau moteur

### Sound (sample individuel)
- `sound_manager.load_pad_sound(pad_idx, wav_path)` → remplace `drum_sounds[pad_idx]`
- `voice_manager.set_name(pad_idx, nom)` + mise à jour de `_media_lst`

---

## Gestion MIDI

### MidiManager
- Détection et connexion des ports MIDI in via `rtmidi`
- Callback `on_note_on(note, velocity, channel)` / `on_note_off(note, channel)`
- Thread de lecture MIDI indépendant

### MidiHandler (logique extraite de MainWindow)
- `on_note_on` / `on_note_off` : dispatch selon le mode (Pad, Keyboard)
- Mode Pad : mapping note MIDI → pad via `note_map` du SoundManager
- Mode Keyboard : jeu sur les notes de la gamme (`kb_notes`)
- Note Repeat MIDI : répétition au taux sélectionné
- Erase MIDI : effacement par plage de notes tenues
- Vel Level : quantification de la vélocité entrante
- CC : dispatch vers les handlers volume, pan, sustain, all-off, mod wheel, pitch bend

### _tape (capture MIDI unifiée)
- `_tape[track] = [TapeEvent, …]` (liste plate par piste)
- `TapeEvent(etype, dur, channel, payload, time)` — etype GRID/KIT/PATCH/CC/PGM/BEND
- Protégé par `threading.RLock` pour accès thread-safe (lecture MIDI + thread player)

---

## Raccourcis clavier

Liste complète dans `docs/shortcuts.md`.

Catégories principales :
- Projet (Ctrl+N/O/S/Shift+S)
- Pattern (Ctrl+W/D/H, Shift+H, Ctrl+Shift+W)
- Effets en temps réel (Ctrl+Shift+F, Ctrl+F, F9, Ctrl+F9, menu Effets)
- Quantisation (Ctrl+E/Q, Shift+E/Q, Ctrl+Shift+Q, Ctrl+Shift+G)
- Lecture (Espace, P, V, Ctrl+Space, g, Shift+G, l, U)
- Transport (PageUp/Down, Ctrl+PageUp/Down, Shift+PageUp/Down, w, b, Ctrl+G)
- Mute/Solo pads et pistes (X, S, Shift+X/S)
- Volume/Pan pad (Alt+flèches)
- Enregistrement (R, Shift+R, Ctrl+R)
- Erase (E)
- Note Repeat (Q, touches 1–9)
- BPM/Volume/Pan global
- Tap Tempo (H)
- Navigation grille (flèches, Entrée)
- NumPad (1–9, Entrée, 0, +, -)
- Mode Keyboard (Ctrl+1/2, NumPad+/-/×/÷)
- Sélection multi-pistes (Ctrl+A, Shift+Espace, Shift+↑/↓)
- Limiteurs temporels (i, o, Shift+I/O)
- Navigation limiteurs (Home/End, Shift+Home/End, Ctrl+Home/End)
- Loop points (Ctrl+L, Shift+L, Ctrl+Shift+L, Alt+L)
- Presse-papier pistes (Ctrl+C/X/D/V, Shift+V, Ctrl+Suppr, Suppr)
- Patterns (Alt+Entrée, double-clic)
- Slots (double-clic)
- Pistes (Ctrl+T, Ctrl+Entrée, Entrée, F2)
- MIDI (Alt+M, Alt+Shift+M)
- Undo/Redo (Ctrl+Z, Shift+Z, Ctrl+Shift+Z)
- Éditeur MIDI (Alt+4, ←/→/↑/↓, Ctrl+A, Shift+←/→/↑/↓, Numpad édition, D/Shift+D, Ctrl+I/Ctrl+U/Ctrl+Shift+N, A, Ctrl+G/Ctrl+Shift+G)
- Songs (Alt+5, Entrée, Ctrl+Entrée, Suppr, Alt+↑/↓)
- Aide (F1)
- Renommer (F2)
- Panic (Ctrl+F12)

---

## Tests unitaires

Tous les tests sont dans `tests/`, lancés par pytest (`pytest.ini` à la
racine : `testpaths = tests`, `--strict-markers`). Exécution : en trois
niveaux par `tools/tests.sh` (voir ci-dessous) ; `bash tests/test_all.sh`
(chaque fichier lancé seul comme un script) n'est plus la référence.

### Niveaux et marques (Phase 8 étape 17)

Trois **marques**, déclarées dans `pytest.ini` (une marque inconnue est
refusée) ; un test peut en porter plusieurs :

| Marque | Tests | Exemples |
|---|---|---|
| `slow` | calcul long, sans matériel ni attente | LUFS et limiteur sur de longs fichiers |
| `audio` | temps réel (le fil de lecture joue et attend vraiment) ou vraie carte son | songs, décomptes, boucles, prises |
| `gui` | vraie fenêtre principale (clients ALSA / MIDI), ou dialogue affiché avec sa boucle d'événements | `test_real_main_window_*`, fixtures à fenêtre (`pytestmark`), focus d'un dialogue (`Show` + `SafeYield`) |

Trois **niveaux**, par `tools/tests.sh` :

| Niveau | Commande | Contenu | Quand |
|---|---|---|---|
| Basique | `tools/tests.sh -b tests/test_x.py …` (ou `--basic`) | les fichiers donnés ; sans fichier : les derniers tests en échec qui existent encore | à chaque petite modification |
| Intermédiaire | `tools/tests.sh -i` (ou `--intermediate`) | tout sauf `slow`, `audio`, `gui` | à chaque étape d'implémentation, avant l'essai |
| Avancé | `tools/tests.sh -a` (ou `--advanced`) | toute la suite, avec le garde-fou, en trois passages : A tout sauf `audio` et `gtk_menus`, en parallèle ; M les vrais menus GTK (`gtk_menus`), seuls et en série ; B les tests `audio` entre eux | avant chaque commit, à chaque clôture |

- Options supplémentaires passées à pytest (`-x`, `-k motif`…).
- **Parallèle** (Phase 8 étapes 17c1, 17d2) : Intermédiaire et Avancé
  tournent avec **un processus par cœur physique** (pytest-xdist,
  `--dist worksteal` : un processus libre reprend le travail des autres ;
  les fils de l'hyperthreading partagent un cœur — 4 processus allaient
  aussi vite que 8) ; les tests `audio` (temps réel) ne sont **jamais
  mêlés** aux autres : ils échouaient au hasard quand les tests qui
  calculent prenaient la machine ; `TESTS_SERIE=1` force la série (un seul
  passage) ; sans pytest-xdist (paquet Debian `python3-pytest-xdist`), la
  série est prise d'office.
- **Menus GTK à part** (Phase 9 étape 6g4) : les processus parallèles
  partagent le même écran virtuel ; un menu GTK ouvert par l'un prend le
  clavier et la souris de tout l'écran, et les tests de menus échouaient
  au hasard selon les fenêtres des autres (« GDK_IS_WINDOW » faux). Les
  fichiers qui ouvrent de vrais menus (`test_menukeys.py`,
  `test_menu_bar.py`, marque de module `gtk_menus`) passent au niveau
  Avancé dans un passage M à part, seuls et en série (≈ 9 s). Un nouveau
  fichier qui ouvre de vrais menus GTK reçoit la même marque.
- **Mémoire** (Phase 8 étape 20e2) : un processus ne rend jamais la
  mémoire des fichiers qu'il a passés (vraie fenêtre principale,
  FluidSynth, sfizz : ≈ 300 Mo chacune ; `test_live_limiter` ≈ 600 Mo) ;
  4 processus montaient à 2 Go chacun au niveau Avancé et la machine
  (7,8 Go) s'est bloquée. Le nombre de processus est aussi borné par la
  mémoire disponible : (disponible − 1,5 Go de réserve) / coût d'un
  processus — 2 Go pour le passage A de l'Avancé, 768 Mo pour
  l'Intermédiaire et le passage B — au moins 1 (série) ; annoncé en tête
  du passage A. Réglages : `TESTS_RESERVE_MO`, `TESTS_MO_AVANCE`,
  `TESTS_MO_INTERMEDIAIRE`. **Fenêtres vraiment supprimées** (Phase 8
  étape 20e3, `tests/conftest.py`) : `Destroy()` ne supprime une fenêtre
  qu'au repos de la boucle d'événements, que pytest ne fait pas tourner ;
  après chaque test qui a laissé une nouvelle fenêtre lourde (pilote
  audio), un `wx.SafeYield()` la supprime avec ses moteurs. Coût compté
  pour le passage A : 900 Mo. Mesure (5,5 Go disponibles) : Avancé A en 4
  processus ≈ 30 s, B ≈ 12 s, mémoire disponible jamais sous 2,4 Go
  (avant 20e2 : 0,9-1,3 Go) ; suite en série : 0,6 Go au lieu de 2,6 Go.
- **Garde-fou** (`--slow-guard`, niveau Avancé) : signale en fin de suite
  tout test **sans marque** qui a pris au moins 0,3 s en série, 1 s en
  parallèle (préparation + exécution) ; le marquer ou l'accélérer, pour
  garder le niveau Intermédiaire rapide.
- Mesures (2026-11-18, Intel Core i5-8350U : 4 cœurs physiques, 8 fils) :
  Basique sur un fichier < 1 s ; Intermédiaire 4613 tests ≈ 17 s (série
  ≈ 30 s) ; Avancé 4723 tests ≈ 45-49 s, A ≈ 32 s + B ≈ 13 s (série
  ≈ 77 s ; avant ce chantier ≈ 81 s). Pourquoi pas 8 fois plus vite :
  4 cœurs physiques et une fréquence qui baisse quand tous travaillent ;
  travail total doublé en parallèle (échanges entre processus,
  préparations recréées dans chaque processus, démarrage) ; ≈ 29 s
  d'attentes réelles des tests `audio`, que le calcul ne raccourcit pas.
- **Règles pour les tests** : un test ne doit pas dépendre d'un autre
  (lancé seul, sans les tests marqués, ou dans un autre processus que ses
  voisins en parallèle, il passe : une fixture partagée prépare elle-même
  ce dont les tests ont besoin) ; ne jamais détruire la
  wx.App de la session (`wx.GetApp() or wx.App(False)`, pas de
  `app.Destroy()`) — `tests/conftest.py` en recrée une avant chaque test
  si besoin ; une vraie fenêtre principale ferme son flux audio et son MIDI
  avant `Destroy`.
- **Écran virtuel et accessibilité** (Phase 9 étape 1d1, 1e1) : avec
  `xvfb-run` (paquet xvfb), `tools/tests.sh` fait tourner toute la suite
  sur un écran virtuel (`TESTS_XVFB=0` l'évite) — les tests ouvrent de
  vrais menus GTK, qui prennent clavier et souris du bureau ; et il coupe
  l'accessibilité des tests (`NO_AT_BRIDGE=1`, `GTK_A11Y=none`) : même
  sous Xvfb, chaque fenêtre de test se déclarait au bus d'accessibilité
  du bureau, et Orca montait à 100 % du processeur (machine ralentie,
  piste la plus probable d'un gel pendant un niveau Avancé).
- **wx.CallAfter synchrone** dans un test à vraie fenêtre principale :
  `monkeypatch.setattr(wx, "CallAfter", main_thread_call_after())`
  (`tests/conftest.py`, Phase 9 étape 1e2) — synchrone dans le fil
  principal seulement ; un fil (chargement du routeur) qui appelait GTK
  hors du fil principal interrompait Python au hasard (« Fatal Python
  error: Aborted »).

Cette table et l'arborescence plus haut doivent lister chaque `tests/test_*.py` : à vérifier avec `python3 tools/check_specs_tests.py` avant de committer un nouveau fichier de tests, et à chaque clôture de chantier.

| Fichier | Couvre |
|---|---|
| `test_add_remove_tracks.py` | Ajout et suppression de pistes, couche des données (Phase 9 étape 15c1, tests de 15b1) : Pattern.new_track_values (toutes les listes, canal 1, type) ; Pattern.insert_tracks (après la piste courante, pistes neuves vides aux réglages d'une piste ajoutée, pistes déplacées avec réglages, canal et événements, clip audio qui suit sa piste, pistes audio, effets indépendants, listes reconstruites, bornes de la place, rien sous 1, tape courte complétée) ; Pattern.remove_tracks (pistes suivantes remontées, indices hors du pattern et doublons, jusqu'à une piste, toutes refusées sans rien retirer) ; from_dict (1, 3, 17, 120 pistes relues, au moins 1, assez pour les événements, listes plus longues coupées) ; TrackRouter.insert_tracks / remove_tracks (14 listes (13 avant 16d1, + _track_frozen) décalées ensemble et remplacées, canal courant, Post-Fader par défaut du routeur, pistes déplacées ou retirées seules coupées, vrai chemin : clips arrêtés au pilote et voix suivies oubliées) ; pattern et routeur décalés de même (43 tests) |
| `test_add_tracks_window.py` | Ajout et suppression de pistes dans la fenêtre principale (Phase 9 étape 15e1, tests de 15d1) : AddTracksDialog (lignes qui portent leur sens « Piste MIDI » / « 3 pistes », défauts, bornes, libellé avant chaque liste, Entrée sur une liste) ; Ctrl+Shift+T par la vraie touche, derniers choix gardés, Annuler sans rien changer, dialogue détruit ; ajout (après la piste courante, la première courante, type et canal 1, pistes déplacées avec réglages, noms et événements, une piste / plusieurs, après la dernière, Undo, maximum des Préférences : alerte et places restantes, sélection décalée, ligne Master après la dernière piste) ; suppression par Suppr (piste courante, sélection vidée, suivante sinon précédente, Undo, toutes et la dernière refusées, ligne Master sans objet, Ctrl+Suppr efface sans supprimer) ; menu Piste et Edition > Supprimer selon le focus ; refus pendant l'enregistrement (MIDI, décompte, prise audio) ; état de la fenêtre (Mute / Solo d'avant le mode exclusif décalés et mode réappliqué, monitoring F8 fermé, chaînes d'effets des pistes déplacées refaites, la première comprise, bus des pistes disparues retirés) ; nombre de pistes enregistré et relu ; changement de projet (Phase 9 étape 15e3) : Ctrl+N et Ctrl+O vident la sélection de pistes, Annuler et un fichier illisible la gardent, Suppr après Ctrl+N (51 tests) |
| `test_app_config.py` | Clés de config.json du slot Banque : soundfonts_dir, gm_soundfont, midi_bank_select, fluidsynth_gain ; du slot Synth SFZ et des moteurs optionnels (Phase 8 étape 7c1) : sfz_dir, sfizz_gain, fluidsynth, sfizz ; anciens dossiers par défaut sans banks/ (Phase 8 étape 10c1) |
| `test_app_launch.py` | Démarrage de l'application |
| `test_apply_effects.py` | Appliquer les effets aux clips audio (Phase 9 étape 12i1, tests de 12h1) : effect_chain (effets en bypass laissés de côté, paramètres refusés) ; render_effects (chaîne et gain du clip, mono → stéréo, queue des échos au-delà de la fin jusqu'à −60 dBFS, attente limitée à la mémoire des effets, plafond de la queue, passage entre limiteurs avec les échos dans ce qui suit) ; effects_changes (nouveau fichier au gain 1, longueur de la queue comprise ; paramètres refusés : aucun fichier) ; EffectsMixin sur une fenêtre factice (piste courante, pistes sélectionnées, un seul point d'Undo pris avant, chaîne retirée ensuite sans toucher l'état de l'Undo, pistes non audio annoncées pour Geler les pistes, rien d'entendu dans quatre cas, effet en bypass absent du fichier, prise en cours, aucun clip, fichiers introuvables, paramètres refusés et disque plein sans changement, limiteurs) ; menu Effets (Appliquer avant Activer / retirer) ; vraie fenêtre principale (gui) : élément du menu puis Ctrl+Z (25 tests) |
| `test_audio_export.py` | Export audio WAV, Phase 8 étape 1g1 : positions à l'échantillon, carte de tempo et signature, longueur exacte, régime établi (passages identiques, repli, charleston coupée à la jonction), fin de la résonance et plafond, fins de note avant les notes, passage à blanc et chargements à la volée, banque, écoute intacte, mixage, progression et annulation, limiteur (seuil, niveau gardé hors des crêtes, anticipation, retour, stéréo liée, boucle circulaire), mesures (crête, RMS, LUFS-I étalonné BS.1770-4, pondération K, portes), normalisation au niveau visé puis limiteur, dialogue (Mesure, Niveau visé −24 à 0), dither, formats, compte rendu, sélection (fenêtre, tempo, poursuite à G, pistes filtrées, boucle sur la fenêtre) et presse-papiers (pistes d'origine sauvegardées, résolution, notes alignées sur la mesure) ; song (Phase 8 étape 2i1 : longueur et positions, tempo et signature par pattern, voix qui continuent, état appliqué à la frontière — mix, mute, solo, voix des pads, slot, patch chargé au passage à blanc —, charleston coupée à la frontière, deux fins, état du premier pattern rétabli à la reprise, écoute intacte) ; pistes séparées (Phase 8 étape 2m1 : enveloppe du limiteur, gain calculé puis appliqué, gain du mix passé aux stems, somme des stems égale au mix — pattern, boucle, song —, longueur alignée, noms et dossier, pistes non vides, stems silencieux, champ Sortie) ; mode Rack 16 canaux (Phase 8 étape 5g1 : slot du canal joué, synthé chargé au passage à blanc, écoute intacte, mode normal, song qui suit le mode du pattern) (130 tests) |
| `test_audio_export_ui.py` | Interface de l'export audio (Phase 8 étape 1i1, réécrit en 15c1 pour le dialogue unique) : paramètres PUIS nom du fichier, annulations (rien gardé si le fichier est annulé), extension, nom proposé selon la source, dossier et options gardés, pause de la lecture, export déjà en cours, statut et compte rendu, erreur ; sources Sélection (limiteurs, pistes sélectionnées ou toutes) et Presse-papier (pistes, notes de l'éditeur MIDI), presse-papier vide ; dialogue « Exporter en audio » (Source en tête, ordre de tabulation et libellés, cases et leurs défauts, champs selon la source, fin qui suit la source, sélection préremplie et validée, Entrée sur une liste, Normaliser, bornes) ; Alt+Shift+W sur la dernière source, Alt+Shift+S retiré, éditeur MIDI avec son presse-papier ; choix de session, Mutes / Solos / pistes passés au rendu, pattern sur la piste courante ; pistes séparées (Phase 8 étape 2m1) ; rendu réel jusqu'au fichier, stems = mix, toutes les pistes entre les limiteurs ; rendu réel des Mutes / Solos ignorés (pattern, song à chaque frontière) et des pistes sélectionnées d'un song (74 tests) |
| `test_audio_preview.py` | Préécoute et dialogue des traitements audio (Phase 9 étape 6g1, tests de 6f1) : StemPlayer (stems alignés ajoutés au mixage, stem court, fin, rampe de gain sans saut sur plusieurs blocs, changement à mi-rampe, stem muet, boucle dans un bloc et rampes au retour, stems vides) ; AudioProcessDialog avec préécoute factice (champs tirés de la description : SpinCtrlDouble, liste Type, SpinCtrl ; libellés avant les champs ; valeurs de départ ; get_params ; Ctrl+P / F2 ; états envoyés ; Ctrl+B, F3 / F4 exclusifs sans déplacer le focus ; Ctrl+L, F5 ; autres touches laissées passer ; fin ; fermeture ; sans préécoute) ; paramètres hors dialogue jamais construits (Phase 9 étape 7c1) ; case « Boucle du pattern » (Phase 9 étape 11i1, tests de l'avenant 11h2 : état de la boucle, Ctrl+L et clic la mettent à jour, cachée sans préécoute, préécoute sans looping) (38 tests) |
| `test_audio_process.py` | Traitements audio dans l'appli (Phase 9 étape 6e1, tests de 6d1 à 6d3) : audio_process (file_info ; fenêtre du clip bornée par le fichier ; fichiers introuvables une fois ; passage entre limiteurs, à cheval à gauche / à droite, hors passage, un seul limiteur = clips entiers, carte de tempo, fréquence du fichier ; rendu du seul passage ; nouveaux fichiers WAV float 32 bits, gain gardé, clips et original intacts, pas d'écrêtage, mono gardé, paramètres refusés sans fichier écrit) ; mixin par fenêtre factice (type de piste lu dans le routeur, bug 6d2 ; piste MIDI : bip ; pistes sélectionnées ou courante ; limiteur droit exclu ; un seul Undo pour plusieurs clips ; introuvables ; prise en cours ; erreur de disque ; calcul hors du verrou, Undo de l'état d'avant) ; éléments du menu ; vraie fenêtre (gui) : élément du menu, Ctrl++ / Ctrl+- et Ctrl+Z, variantes du clavier français, Ctrl+« + » / « - » du pavé aux pads (6d3) ; traitement d'ensemble (Phase 9 étape 6g1, tests de 6f1) : passage commun (limiteurs, étendue des clips), fondu sur tout le passage et entre limiteurs, Normaliser clip par clip au même niveau, Inverser en miroir du passage (restes en place, gain gardé), apply_changes, render_pattern avec clips en cours ; fondu synchrone sur deux pistes ; titres ; dialogues par fabrique (Ok, Annuler, derniers réglages, préécoute fermée, pas ouverts sans clip ni pendant une prise) ; préécoute sans rendu (fenêtre selon la boucle du pattern, gains des stems, bande de la préécoute = Ok, Ctrl+L / F5, relance, erreurs, fin) ; vraie fenêtre : trois stems rendus, Shift+N, Ctrl+L / F5 avec Undo ; raideur dans le fondu d'ensemble, raideur 5 par défaut dans l'appli (Phase 9 étape 7c1) ; réglages de l'onglet Traitement (Phase 9 étape 7g1, tests de 7f1) : Options et rappel du mode, fichiers 24 bits, Normaliser avec un seul gain (toutes pistes), Inverser chaque clip séparément (avec limiteurs), fusion (parties à leur place, gains, superpositions, trous, rééchantillonnage, stéréo, restes des clips à cheval), plan, apply_changes et changed_tape avec clips retirés et posés ; mixin : options et raideur des Préférences, compte rendu, préécoute = Ok avec fusion ; vraie fenêtre : Préférences isolées lues au traitement ; avenant 11h2 (tests de 11i1) : AudioPreview.looping, repère pris avant le dialogue et défait à l'Annuler seulement, boucle et F5 du dialogue défaits par le vrai mécanisme d'EffectsMixin (111 tests) |
| `test_audio_loop_recording.py` | Prises audio en boucle (Phase 8 étape 14g3) : pass_window (premier passage au début effectif, suivants au début de la boucle), loop_passes (sans trou ni chevauchement, dernier borné), carve (avant, après, coupé en deux, couvert, jusqu'à la fin, morceaux minuscules jetés, échantillons du fichier) ; prise en mémoire et live_range (capté, rempli au fil des blocs, futur, mono → stéréo, t0, samplerate) ; routeur : pin_clip / unpin_clips / clip_file_info ; lecteur : rappel d'ancre, rappel 0,3 s avant chaque retour (et ses absences) ; AudioRecMixin : drapeau Remplacer, Overdub (passage posé avant le retour, une fois, depuis la mémoire ; Stop : dernier passage ajouté, passages posés gardés), Remplacer (silence dès le départ ou au milieu, voix coupées et passage refait, dernier passage gardé, Stop juste après la pose, sans boucle, prise vide, fichier introuvable), rappels après la prise ; nom demandé seulement à un projet jamais enregistré ; vraie fenêtre principale (Overdub en boucle, Remplacer muet dès le 1er passage, Ctrl+Z) (46 tests) |
| `test_edit_range_window.py` | Édition d'une plage dans la vraie fenêtre (Phase 9 étape 28d3, tests de 28d1 et 28d2), par les vraies touches : Ctrl+X avec silence, Ctrl+D sans silence (suite reculée, un tick, rien dans la plage mais une suite), Ctrl+Suppr (presse-papier gardé), Ctrl+C (sans changement ni Undo) ; plage annoncée fin exclue (sans limiteurs, un seul), titres d'Undo, Undo ; pistes sélectionnées, notes raccourcies, pluriels ; rien dans la plage : bip, pas d'Undo, presse-papier gardé ; gauche après droit ; refus pendant la lecture, l'enregistrement, le décompte, la prise audio sans rien arrêter, Ctrl+C permis pendant la lecture ; ligne Master ; Coller au pas près de la position, plage copiée seule remplacée (entête de banque d'arrivée gardée, clip retiré), fusion, plage d'arrivée à partir de la position fin exclue, presse-papier vide (bip), piste d'arrivée gelée (aussi la 2e de deux), notes de l'éditeur d'abord ; audio vers MIDI et MIDI vers audio refusés (pluriels, deux sens, pistes au-delà de la dernière) ; clips coupés aux limiteurs (src_path), collés dans le même projet ou un autre (fichier copié une fois, deux fichiers), projet sans nom (annulé, nommé), copie impossible ; export du presse-papier à la plage (ticks, mesures, ancien presse-papier, notes de l'éditeur sans fenêtre) ; éléments du menu Edition ; jamais de vraie boîte « Enregistrer sous » (73 tests) |
| `test_event_clipboard.py` | Presse-papier des événements de l'éditeur MIDI, sans fenêtre (Phase 9 étape 29b2, tests de 29b1) : copy_events (tous les types MIDI sauf Tempo, copie de l'événement réel : durée propre, fraction de pas, canal, payload, event_idx ; ancre, longueur, pistes ; lignes sans pattern) ; un presse-papier à la fois (copie, coupe et copie de plan vident l'autre, rien copié ou Effacer sans presse-papier le gardent, Undo) ; copy_plan_events (ancre G, longueur, pistes, entête de banque, clips laissés) ; paramètre tracks de plan, copy, remove ; paste_events (Ctrl+V remplace la plage d'arrivée sur toutes les pistes d'arrivée, entête gardée, fin exclue, autres pistes intactes ; Shift+V fusionne, vélocité la plus forte sur une case de grille ; fraction de pas ; hors du pattern, pad hors de la grille ; copies ; entrées d'avant par type) ; export audio des notes ; rien à coller dans le pattern, rien retiré (Phase 9 étape 29c3, correctif de 29c2) (37 tests) |
| `test_midi_editor_cut_window.py` | Couper avec / sans silence, Effacer, Copier, Coller et Coller par fusion dans le vrai éditeur MIDI (Phase 9 étape 29c3, tests de 29c1 et 29c2), par les vraies touches : lignes sélectionnées d'abord (séparées, sans limiteurs ; Tempo laissées, seules refusées), Ctrl+D sur la plage de la sélection (non sélectionnés refusés, pluriel, entête de banque, mode Notes), sinon la plage des limiteurs (mode Notes : la piste courante ; mode Tous : les sélectionnées ; vide, gauche après droit) ; Coller au pas du curseur (remplace, fusionne, presse-papier vide, liste vide, hors du pattern sans rien retirer, copie de la fenêtre principale, Shift+V de la principale) ; refus (lecture, enregistrement sans rien arrêter, piste gelée sauf Ctrl+C, piste audio) ; Suppr (note du curseur seule, lignes séparées) ; éléments du menu Edition (42 tests) |
| `test_midi_editor_note_names.py` | Noms des notes et clavier virtuel dans le vrai éditeur MIDI (Phase 9 étape 29f3, tests de 29f2, avenant Y14) : note de grille d'une piste à notes nommée par la note jouée (« 36: C2  Pad 8 », mode Tous « Note, 36: C2, Pad 8 »), ligne hors de la gamme (« Pad 16 »), note de synthé « 60: C4 », pad de kit « Pad 2: Snare » ou « Pad 8 » ; annonces au nom seul ; « 36: C2 » dans le clavier virtuel (liste, annonce), le filtre, la boîte d'édition d'une note, Insérer un événement ; clavier virtuel : Entrée (boîte d'insertion de sa note, curseur sur la note insérée, annulée sans rien), Ctrl+Entrée, Shift+Entrée, par le clavier de l'éditeur et par row-activated, Ctrl+Shift+Entrée sans effet, Entrée de la liste des événements, Ctrl+Shift+N garde le curseur ; Numpad 0 (accord, note seule, sélection de notes seules, Verr. Num éteint, liste vide, Ctrl+Numpad 0) (27 tests) |
| `test_midi_editor_pitch_order.py` | Ctrl+U et ordre des notes d'un pas dans le vrai éditeur MIDI (Phase 9 étape 29d2, tests de 29d1) : Ctrl+U insère sans avancer (curseur sur la note), Ctrl+I avance, Alt+I ouvre le menu Insertion sans insérer, élément du menu sur Ctrl+U ; notes d'un pas rangées par la note jouée (note insérée dans un accord de grille d'une piste à notes à sa hauteur, curseur sur elle ; mode Tous : Tempo, notes, puis CC, pistes séparées ; notes brutes et lignes de grille mêlées ; note jouée qui ne suit pas le numéro de ligne ; ligne sans note ; piste de kit rangée par pad) ; Bas parcourt l'accord du grave à l'aigu (15 tests) |
| `test_midi_editor_range_only.py` | Affichage > Afficher seulement la plage des limiteurs (Ctrl+H) dans le vrai éditeur MIDI (Phase 9 étape 29e2, tests de 29e1) : décochée, tout le pattern ; cochée par Ctrl+H ou le menu, plage des limiteurs le droit exclu (sans limiteurs, un seul limiteur, plage vide, mode Tous avec CC) ; annonces ; la liste suit les limiteurs (i, o, Shift+I, Shift+O, Ctrl+Début), une coupe et son Undo ; curseur gardé (aussi sur sa note d'un accord), sinon la ligne la plus proche ; état de session (éditeur rouvert) ; élément de l'éditeur seul, Ctrl+H de la principale reste Doubler ; insertion hors de la liste annoncée ; après i, o, Shift+I, Shift+O, Ctrl+Shift+I (Phase 9 étape 30b2, tests de 30b1) : curseur gardé sur sa ligne (aussi sa note d'un accord, mode Tous), sinon la plus proche (première note d'un accord), position de lecture inchangée, o refusé, Ctrl+Début (28 tests) |
| `test_input_monitor.py` | Monitoring de l'entrée audio (Phase 8 étape 20e1) : InputMonitor sur un flux factice (bloc de 256, latence basse, canaux bornés, refus, fermeture, anomalies ; mono sur les deux côtés, retard plafonné, bloc trop grand, tours du tampon, amorce, vide, ajout au mix ; gain, loi du pan, rampe de 10 ms) ; AudioRecorder.on_block ; AudioMonitorMixin (case décochée, piste audio, pilote, entrée de la piste, flux rouvert seulement au changement, volume / pan global / Mute, entrée refusée : un seul bip, entrée remplacée, relais de la prise, fréquence changée, options du projet, fermeture) ; F8 (Undo, annonces, KeyManager) ; Détecter ; prise : flux libéré avant l'enregistreur ; latences de Tester (device_latency, format_ms, textes et messages) ; vraie entrée (audio) ; minuterie sans propriétaire sur une fenêtre détruite et case du dialogue affiché (gui) (64 tests) |
| `test_insert_time_window.py` | Insérer des mesures vides dans l'appli et sélection des pistes par Shift+Haut / Shift+Bas (Phase 9 étape 24e1, tests de 24d1, 24d2 et 24d3) : InsertTimeDialog (ordre de Tab comme Sonar, libellés avant leurs champs, valeurs de départ, Ok par défaut, contenu des listes, positions connues avec ou sans limiteurs et boucle, listes qui remplissent les champs, frappe → Personnalisé, lecture de la position et du nombre, unités et singulier, Ok, Entrée dans une liste, refus avec bip et message, une case suffit, Ctrl+P, aucun crochet sur le dialogue, vraies touches GTK) ; menu Insertion (après Insérer un media, fenêtre principale, sans raccourci) ; InsertTimeMixin avec dialogue factice (arguments, annulé, piste courante ou sélection, pattern gardé et joué, un Undo qui rend tout, tempos au player, boucle, lecture arrêtée avant l'Undo, refus Master / enregistrement / piste gelée sauf sans Événements / 999 mesures, annonces : ticks des Secondes et Frames, accord du participe, singulier, sans Événements, clip coupé par clip_file_info ou gardé sans fichier) ; TrackEditor.extend (1re frappe sans bouger, avance et retour, sélection d'avant gardée, bips aux bouts, plage oubliée, reset_anchor) ; vraies touches de la fenêtre (Shift+Bas puis Shift+Haut, annonces, « * », Haut sans Shift qui oublie la plage, bip en haut) (90 tests) |
| `test_insert_event.py` | Insertion > Insérer un événement… (Phase 9 étape 26c1, tests de 26b4) : MidiEditor.insert_cc / insert_bend / insert_pgm (bande, canal, event_idx, bornes, refus hors du pattern) ; InsertEventDialog (types dans l'ordre, valeurs de départ et données, champs des autres types grisés, durée grisée pour les pads, ordre de Tab, chaque libellé juste avant son champ, libellés à gauche et listes dessous, listes nommées, kits au canal 10, position par les champs Bar / Beat / Tick ou le champ texte, positions et durées invalides refusées avec bip et message, curseur GTK au focus) ; vraie fenêtre principale (Ctrl+Shift+E, canal de la piste, un Undo, Annuler, annonces, pad d'une piste de kit, note et sa durée, dernières valeurs, banque suivie hors notes, hors limites, refus Master / audio / gelée / enregistrement, Master ignoré depuis l'éditeur) ; vrai éditeur MIDI (dialogue sur l'éditeur, curseur sur l'événement inséré de chaque type, compléments d'annonce, note du clavier virtuel et vélocité gardée, refus audio) ; curseur posé après MODE_CURSOR_MS à Ctrl+1 / Ctrl+2, sauté après un autre changement ou sans événement ; menus Insertion et Traitement > Midi (79 tests) |
| `test_isolated_projects.py` | Dossier des projets imposé par GROOVYBOXIT_PROJECTS (Phase 9 étape 20c1, tests de 20b1 et 20b2) : la variable passe avant config.json et les préférences, chemin rendu absolu (~, relatif), blancs retirés, vide ignorée ; dossiers voisins qui la suivent (EXPORTS, banques de l'utilisateur, ancien media/sfz, ancien PRESETS), clés explicites gardées ; garde-fou de la session (dossier temporaire, jamais le vrai PROJECTS), fixture default_projects_dir ; vraie fenêtre principale partie du dossier temporaire (gui) |
| `test_record_options.py` | Options de l'enregistrement (Phase 8 étape 16c1) : table des modes (identifiants, libellés, mode inconnu → Overdub), défauts = ancien comportement, normalize (champs invalides), count_label, describe ; dialogue (ordre des champs, focus, libellés, valeurs montrées et rendues, Entrée) ; RecordOptionsMixin (lecteur réglé, Undo et annonce, inchangé, annulé, valeurs normalisées) ; touches (R / Ctrl+R suivent le mode, prise audio, Shift+R = Remplacer, Ctrl+Shift+R dans les trois fenêtres, Espace et Ctrl+Espace avec le décompte de lecture, Espace l'annule) ; lecteur (clic pendant la lecture, clic manuel gardé, arrêts, fin d'un Rec pendant la lecture, clic pendant l'enregistrement décoché, décompte d'enregistrement en Remplacer, décompte de lecture, fin des décomptes, clic du décompte selon les options) ; vraie fenêtre principale (options appliquées, Undo / Redo, sauvegarde et relecture, ancien projet, Ctrl+N) ; case et clé monitor (20e1) (80 tests) |
| `test_record_mpc.py` | Mode MPC « Remplacer puis Overdub » (Phase 8 étape 16e1) : lecteur (drapeau par Shift+R / R / Ctrl+R, arrêts, Overdub au retour de boucle une seule fois, pas à la fin du décompte, pas sans boucle, Remplacer simple inchangé, piste qui rejoue après le premier passage) ; touches (R, Ctrl+R, prise audio, Shift+R = Remplacer simple) ; prise audio (drapeau, passages qui remplacent, premier passage muet puis rejoué, suivants superposés, Stop : tous les passages et « le premier remplace », départ au milieu, Stop pendant ou juste après le premier passage, sans boucle) ; Undo de la boucle (correctif 16d2 : L dans la fenêtre principale et le transport partagé, Shift+L du transport partagé avec Undo et store, fin inchangée sans Undo) (41 tests) |
| `test_audio_recording.py` | Prise audio simple (Phase 8 étape 14g1) : capture_time (heures de la carte, repli), place_take (début sauté, fenêtre, fin de boucle, rien de reste, carte de tempo), bars_for ; AudioRecorder sur un flux factice (WAV 24 bits, datation du premier bloc, sans heures de carte, rien de capté, anomalies, échec au départ, flux perdu, écriture dans un autre fil) ; latence de sortie du pilote, audio_latency_ms, projet sans nom, canaux de l'entrée ; Pattern.set_bar_count (ids gardés), noms de piste (.gvp, anciens projets, copie pour l'Undo) ; DrumPlayer (armement, ancre unique, boucle sans points et avec points, décompte, fin de prise à chaque arrêt, allongement et ses refus, fin de pattern allongée ou en pause, vrai fil de lecture) ; AudioRecMixin (piste audio, prise ouverte et armée, entrée de la piste / première cochée / défaut / absente, projet sans nom nommé ou annulé, entrée refusée, clip posé, latence, début sauté, mesures gardées ou ramenées, prise vide, anomalies, CallAfter) ; libellé « Track_08 - Audio 1 » et noms de piste ; vraie fenêtre principale (R, prise, Ctrl+Z, Espace, F2 et Undo) (92 tests ; fenêtres factices mises à jour en 14g3) |
| `test_audio_clips_playback.py` | Lecture des clips audio (Phase 8 étape 14d1) : AUDIO_TAPE_EVENT et ses données, clips déjà commencés, rappels « clip en cours » toutes les 0,25 s (fin du clip, de la fenêtre, durée inconnue), play_event ; TrackAudioMixin (piste audio seulement, volume × gain, pan, Mute, Solo, sans pilote, départ au milieu, au-delà de la fin, pas de relance d'un clip qui sonne, nouveau départ, reprise après coupure, voix finie, deux clips ; coupures Stop / Mute / Panic / piste ; fichier introuvable ou illisible signalé une fois, cache et rechargement, stéréo et rééchantillonnage, render_copy) ; DrumPlayer (événements de la mesure, décompte, répartition, saut de position en lecture) ; rendu WAV (position, gain, Mute, stems, piste MIDI) ; fenêtre start / length d'un clip (Phase 8 étape 14e4 : clip_payload, clip_window et ses bornes, données de l'événement, rappels jusqu'à la fin de la fenêtre, échantillons du fichier, vue sans copie, fenêtre au-delà du fichier, départ au milieu, deux fenêtres du même fichier, rendu d'une portion et d'une portion répétée, .gvp avec et sans fenêtre) ; vraie fenêtre principale ; clips bornés à la fin de la boucle (Phase 9 étape 6g3, tests de 6g2) : durée jouable until (boucle, points de boucle, reprise au milieu, rappels, sans boucle, export sans borne), voix bornée et coupée net par le routeur (décalage, fenêtre start / length, vue sans copie), chaîne lecteur → routeur de la vraie fenêtre (78 tests) |
| `test_audio_beep.py` | Bips (Phase 8 étape 20c1) : module autonome audio_beep (aucun import de l'appli ; carré par défaut, dents de scie ; harmoniques impaires du carré, toutes de la dent de scie, rien de replié au-dessus de Nyquist ; longueur, crête, fondus ; stéréo float32 contigu ; ALERT montant, CONFIRM descendant ; durée ; lecteur fourni, sounddevice, erreurs remontées ; écoute en ligne de commande) ; MainWindow._alert_beep / _confirm_beep par le pilote, repli wx.Bell, rien sans pilote ; ui_beep.alert (parents, fenêtre de tête, wx.Bell) ; SaveConfirmDialog bipe avant de s'afficher ; carré au niveau moyen des dents de scie (crête 0,15), niveau par forme d'onde (31 tests) |
| `test_audio_device.py` | Périphériques audio (Phase 8 étape 11b1) : paquet autonome devices (aucun import de l'appli, noms des fichiers), audio_device sur un PortAudio factice (pilotes, périphériques par nom et par sens, défauts, nom retrouvé après renumérotation, sortie absente, relecture, La 440 Hz d'une seconde, crête d'une entrée, refus), python3 -m devices ; SoundDeviceDriver.set_device (refus : précédent rouvert), voix et sources gardées, start_stream / stop_stream ; clés audio_* ; démarrage (sortie enregistrée, absente, refusée, pilote), boîte « Périphérique introuvable » et bip d'alerte (montant, audio_beep, 20c1) ; sortie changée depuis les Préférences ; vraie fenêtre principale (70 tests) |
| `test_audio_tracks_data.py` | Données des pistes audio (Phase 8 étape 14b1) : type de piste et entrée audio par pattern (.gvp, anciens projets, valeurs invalides, redimensionnement, song figé, routeur), clips ETYPE_AUDIO (sérialisation, ignorés par la lecture avant 14d1) ; audio_takes (dossier Audios, chemin choisi, noms, numéros libres, WAV 24 bits mono / stéréo, chemins relatifs, renommage, copie vers le nouveau projet ou un dossier choisi, prise introuvable, dossier du projet) ; Enregistrer sous (case et chemin, Parcourir…, projet dans son dossier ou non, prises copiées et clips repointés, audio_dir relatif ou absolu, prises introuvables) ; propriétés de piste (listes en tête, focus, réglages MIDI grisés, retour en MIDI, entrée absente, effet immédiat, Ok, Annuler, notes coupées) ; vraie fenêtre principale (54 tests) |
| `test_audio_sampler.py` | AudioSampler : boucle, crossfade, ADSR, pitch shift |
| `test_auto_input_mode.py` | Mode Clavier d'office sur une banque ou un Synth SFZ, mode Pad sur un kit (Phase 8 étapes 9b1-9c1) : règle (Banque / SFZ → Clavier, Kit → Pad, synthé WAV et slot vide → mode inchangé), choix manuel gardé sur le même slot, passage d'office refait quand le contenu change de type, rien pendant l'enregistrement ou le décompte, annonce « — Mode Clavier » / « — Mode Pad » ajoutée aux messages de l'action, appelants (navigation des pistes, Ctrl+T, chargement d'un pattern) ; référence commune 36 du pavé et du contrôleur (9b2) : NumPad1 = touche la plus grave = 36, NumPad + / − déplacent les deux, racine de lecture = celle du pattern, nouveaux patterns à 36, anciens à 48 ; vraie fenêtre principale et vrai MidiHandler (32 tests) |
| `test_bank_dialogs.py` | Slot Banque, dialogues : entête de piste, propriétés de piste en direct (liste du canal, MSB / LSB, le canal impose son instrument, piste temporaire, autres pistes du canal, note d'aperçu, Annuler, Undo, aller-retour de canal), dialogue Banque de l'Explorateur |
| `test_bank_slot.py` | Slot Banque, modèle « orchestre » : Rack et .gvp (slot = emplacement), instrument par canal, Program Change et Bank Select (canal de l'événement, la piste suit), poursuite, le canal impose son instrument, canal 10 = batterie, rejeu, jeu direct, poursuite par le player, export (Bank Select avant le programme, canal courant) ; pédale au canal de la piste, Zero Controllers à l'arrêt, poursuite de la pédale, du Pitch Bend et de la modulation, rappel de fin de lecture |
| `test_bend_log.py` | bend_log partagé : drapeau, format des lignes, chemin par défaut |
| `test_buttons_order.py` | Ordre des boutons de GTK dans tous les dialogues (Phase 9 étape 27c1, tests de 27b1) : Annuler, Ok dans les dialogues d'édition de l'éditeur MIDI (note, note de grille, CC, Pitch Bend, Program Change), Insérer un événement, Insérer des mesures vides, Série de contrôleurs, renommage du navigateur — boutons en dernier dans l'ordre de Tab, Ok bouton par défaut, Annuler = Échap, libellés jamais détachés de leur champ — ; filtre d'événements Appliquer, Annuler, Ok (ordre de Tab, positions de gauche à droite, Tab maison à travers les boutons, Ok par défaut) ; navigateur des medias Insérer, Annuler, Ok (avec ou sans Ok, avec ou sans action, après les champs) ; dialogues à choix inchangés (demande d'enregistrer, nom déjà pris) (51 tests) |
| `test_cc_event_edit_dialog.py` | _CcEventEditDialog : bend/mod/CC générique/Program Change, champ Canal + dispatch d'édition, piste Banque suivie (19 tests) |
| `test_check_changelog.py` | tools/check_changelog.py (Phase 9 étape 8i1) : lecture des entrées (avec ou sans numéro d'étape, phase du titre, ligne de repères), tags d'étape (Phase_N_Etape_M, vX.Y_Phase_N_Etape_M, deux tags pour une étape), tag sans entrée, doublon, ordre (phases, étapes, entrées sans numéro après celles de leur phase), mauvaise phase, repères absents, étape sans tag permise ; main sur un faux dépôt git, sans changeLog, sans git ; le vrai changeLog du dépôt à jour ; tags des repères (Phase 9 étape 10d1) : repères sur deux lignes, « clôture » refusé, étape taguée qui nomme son tag (l'un d'eux), tag d'une autre étape, tag inexistant, entrée la plus récente et son tag à poser (note, main), sans aucun tag rien d'exigé (36 tests) |
| `test_check_specs_tests.py` | tools/check_specs_tests.py sur un faux dépôt : absents, disparus, ligne proposée, code de sortie |
| `test_controller_series.py` | Série de contrôleurs, données (Phase 9 étape 26e1, tests de 26d1) : constantes, tick_steps (480 par noire, selon la signature) ; curve_x (bornes, Linéaire, Exponentielle lente puis rapide, Logarithmique son inverse, croissantes, courbe inconnue) ; series_points (début et fin exacts, valeurs au tick où la courbe les atteint, au plus un point par tick — la plus avancée l'emporte, la première et la dernière restent —, plage plus courte qu'un tick, fin entre deux ticks, valeur d'arrivée posée une seule fois, valeurs égales, séries décroissantes de même forme, Pitch Bend un par tick) ; palier (0, 10… 120, 127, décroissant, diviseur de l'écart, plus grand que l'écart, suit la courbe) ; plan_series (25 refus sans rien changer, bornes acceptées, demande notée, numéro du CC seulement, pistes filtrées et triées, remplacés par type / canal / numéro / bornes incluses, entête de banque signalée) ; apply_series (refusé sans effet, remplacés retirés, autres gardés, payload et canal par type, piste triée, listes neuves, même plan sur deux patterns, piste absente sautée, entête de banque remplacée, autre canal gardé, sous le verrou) (90 tests) |
| `test_controller_series_window.py` | Insertion > Série de contrôleurs… (Phase 9 étape 26g1, tests de 26f1 et 26f2) : ControllerSeriesDialog seul (listes, valeurs de départ — limiteurs, sinon position courante et fin de sa mesure, bornée à la fin du pattern —, positions connues, Personnalisé gardé, frappe → Personnalisé, position au-delà du pattern bornée, valeurs gardées par type et bornes de chaque type, Contrôleur grisé hors CC, réglages de la session et valeurs hors limites bornées, liste Canal — « Canal de chaque piste » en premier —, courbe, ordre de Tab de Sonar et boutons dans l'ordre de GTK, libellés juste avant leurs champs, à gauche ou au-dessus, reliés dans GTK, refus — début, fin, fin avant le début — avec bip, message et focus, Ok, Entrée dans une liste, Ctrl+P, curseur GTK) ; series_name, _channels_text ; menu Insertion ; vraie fenêtre principale (piste courante, pattern gardé et joué, un Undo, remplacés annoncés, sélection avec pistes audio laissées de côté, canal de chaque piste ou canal choisi, Annuler, plan refusé, réglages gardés sans le canal, Pitch Bend, entête de banque suivie piste par piste — Program Change et CC 32 depuis 1.1.1 seulement —, lecture réveillée, offsets recalculés, refus Master / enregistrement / pistes audio / gelée, gel vérifié sur les pistes MIDI seules) ; vrai éditeur MIDI (dialogue sur l'éditeur, piste de l'éditeur seule, ligne d'état, liste rafraîchie, Master ignoré, refus audio) (65 tests) |
| `test_effects.py` | Paquet autonome effects — effets en temps réel (Phase 9 étape 11c1, tests de 11b1) : chaque effet n'importe que numpy et math, le paquet rien de l'appli, signatures C (effets, EffectType) ; registre (ordre, genres audio / midi, libellés, params_of en copie, défauts), descriptions bien formées et plages du plan, check_params (défauts, conversion, bornes, NaN / inf, texte, paramètre inconnu, choix) ; EffectType (genre, fonctions, paramètres copiés, from_module), register / unregister (effet externe traité dans la chaîne, nom pris, replace, genre midi à part) ; _dsp (dB, rampe, passe-bas à un pôle égal à la boucle par échantillon, continu d'un bloc à l'autre, coupure bornée) ; Amplifier (identité, gain, rampe sur un bloc, sur place, reset), Simple Delay (échos et réinjection, mélange 0 / 100, indépendant de la taille des blocs, sur place, temps borné, reset, ligne de 2 s), Distortion (dure = écrêtage, douce = tanh, niveau, mélange, tonalité, blocs, rampe du gain d'entrée, reset), Chorus (mélange 0, retard de base pur, lecture entre deux échantillons, signal constant gardé, gauche / droite décalés, mono, blocs, bornes du retard, reset) ; Chain (vide, positions, effet inconnu refusé à l'ajout, fondu d'entrée de 10 ms, load sans fondu, describe, défauts, chargement refusé sans changement, remove, set_param vérifié, ordre en série, égale aux effets l'un après l'autre, bypass d'un effet et de la chaîne avec fondu, effet contourné non traité, mémoires vidées au retour, effet inconnu gardé muet, reset, tampons agrandis, effets externes rouverts sans set_param / reset, close) ; ligne de commande (--list, parse_effect, WAV float 32 bits avec --tail, mono gardé, erreurs code 1, entrée intacte) ; check_value d'un seul paramètre (Phase 9 étape 11i1) ; chaîne remplacée pendant un bloc par le fil de l'interface : effet fermé sauté, bloc suivant par la nouvelle chaîne — Phase 9 étape 23i4 (129 tests) |
| `test_engine_options.py` | Moteurs optionnels (Phase 8 étape 7c1) : --no-fluidsynth / --no-sfizz de main.py, création des moteurs FluidSynth et sfizz selon l'option, la clé de config.json et la bibliothèque, messages de démarrage, vraie fenêtre principale sans les deux moteurs (12 tests) |
| `test_event_filter_dialog.py` | EventFilterDialog : critères, types (dont CC/Program Change) et "à venir", Tab order, on_action (51 tests) |
| `test_event_filter_channels.py` | Canaux et listes nommées (Phase 9 étape 26c1, tests de 26b1 et 26b3) : libellés des canaux 1 à 16, des numéros de CC « 7 - Channel Volume » (sans nom : le numéro seul) et des programmes au numéro réel, kits GM2 au canal 10 ; filter_events par canal (tous types, ligne Tempo sans canal écartée, avec le type, inversé, filtre inactif) ; EventFilterDialog (liste Canal : Tous par défaut, choix, état gardé, active pour tous les types, deuxième dans l'ordre de Tab ; listes Numéro CC et Program nommées et lues, sans choix = bornes ; Effacer le filtre ; curseur GTK posé au focus) ; dialogues d'édition (liste Program nommée, kits au canal 10, suit le champ Canal en gardant le choix ; titre et liste Contrôleur d'un CC ; Bend sans liste ; ordre de Tab ; curseur au focus) ; edit_cc_event(new_cc_num=) borné, _edit_cc_dialog qui change le contrôleur ; _tab_order (libellés emmenés, None sautés) ; libellés reliés à leur champ dans GTK (nom lu par Orca) pour les dialogues d'édition de CC, de note et Insérer un événement (43 tests) |
| `test_exclusive_mute_solo.py` | Mute / Solo exclusifs et F5 (Phase 8 étape 6e1) : F4 / F3 (solo ou mute de la piste courante seule, notes coupées avant, Undo, annonce, passage d'un mode à l'autre, refusé pendant l'enregistrement), navigation (le mode suit, Undo groupé en moins d'une seconde, notes coupées, sans mode rien, même piste rien), second F3 / F4 (état d'avant rétabli, même après changement de mode, Undo dans les deux sens), drapeaux réels (écoute), X / S / Shift+X / Shift+S pendant un mode, X de l'éditeur MIDI, F5 (tout retiré, mode quitté, Undo s'il y a lieu), touches F3 / F4 / F5 par le KeyManager, F4 avec modificateur sans effet ; Undo du premier F3 / F4 puis la touche réactive le mode, Undo de la sortie puis la touche quitte de nouveau, Undo du passage d'un mode à l'autre, Rétablir (Phase 8 étape 18c4) (32 tests) |
| `test_explorer_actions.py` | Actions explorer : Preset, Kit, Patch, Sound (OK + annulation) |
| `test_export_effects.py` | Export audio avec les effets des pistes (Phase 9 étape 12g1, tests de 12f1), sur des impulsions : effet de la piste seule, sans fondu d'entrée ; Bypass, chaîne retirée ou abîmée = fichier sans effet à l'identique ; routeur de l'écoute intact, aucun bus sans effet ; résonance (échos tardifs, en série, −80 dBFS, plafond), boucle repliée, END_CUT ; pistes séparées (somme = mix, chaînes utiles seulement), song (effets de chaque pattern, écho à la frontière) ; canal de banque vers son bus, partagé, changé ; mémoire des effets ; préécoute des Traitements (25 tests) |
| `test_explorer_dialog.py` | ExplorerDialog : ITEMS, sélection, double-clic |
| `test_fluidsynth_engine.py` | Moteur de banque : BankEngine (GS/MMA), FluidSynthEngine sur FluidR3_GM (TimGM6mb en repli : emplacements, presets, canaux, rendu), branchement MainWindow ; sautés sans libfluidsynth |
| `test_gm_program.py` | Program Change par slot : guess_gm_program, gm_program, export au tick 0, propriétés de piste (aperçu, Annuler, Undo, transposition et gain GM) |
| `test_gm_slot_export.py` | Transposition et gain GM d'un slot : accesseurs, sérialisation du Rack, effet à l'export |
| `test_grid_notes_128.py` | Notes de grille sur 128 notes et écoute de la grille (Phase 9 étape 5c1, tests de 5b1 et 5b3) : convert_grid_to_patch (position, vélocité, canal, durée ; refus) ; éditeur MIDI d'une vraie fenêtre : dialogue à 128 notes (note jouée présélectionnée, préécoute de la note), note gardée dans la grille ou convertie (durée du pad, annonce, Undo, case de la grille qui suit), Num 2 / 8 (conversion au-delà des notes de la grille, puis montée continue), Ctrl+Num 2 / 8, bornes 0..127, pistes de kit inchangées ; écoute de la grille par l'instrument de la piste (Haut / Bas, Entrée, Entrée du pavé ; volume, pan, durée du pad ; piste muette audible à l'écoute, muette à la lecture) (14 tests) |
| `test_key_manager.py` | Raccourcis clavier, transport, ProjectManager ; Alt+0 libéré, Shift+Retour arrière par le chemin complet (Phase 8 étape 19c1) ; Ctrl+Shift+T = Ajout de pistes (Phase 9 étape 15e1) |
| `test_menu_bar.py` | Barre de menus (Phase 9 étape 1c1) : description (15 menus et leur lettre, Pattern et Mixer depuis 3c1, lettres partagées F / T / A, lettres d'éléments uniques dans chaque menu et sous-menu, séparateurs, actions et méthodes existantes, fenêtres connues, sous-menus Audio et Midi, demandes de l'essai, raccourcis présents dans l'aide F1) ; lettres des titres (lettre absente, lettre prise par une commande : K3) ; raccourci rejoué comme le clavier (key_event, syntaxe GTK), run (raccourci, méthode, sans effet annoncé, fenêtre détruite, après fermeture du menu), actions du mixin ; KeyManager (Alt+lettre d'un menu, commandes Alt+lettre d'abord, Alt+Shift, F10, fenêtre sans barre) ; barre GTK affichée (gui) : menus et sous-menus, raccourcis affichés mais non déclenchés par GTK, éléments grisés, EVT_MENU, alternance, Alt+W et Alt+G, F10, lettre sans menu, Alt+lettre menu ouvert, Échap dans un sous-menu entré, non entré (retour au titre depuis 9b1), en mode barre (fermeture) ; éditeur MIDI et Songs (Phase 9 étape 1e1) : Fichier de partout (Item.main, raccourcis Ctrl+N / O / S / Shift+S joués par la principale), éléments propres à Songs, Fenêtres et Aide partout, méthodes appelées présentes dans chaque fenêtre, accel_of, handle_key (Alt+lettre, F10, Alt+I gardé à l'éditeur, autres touches laissées), retour du focus différé, aucun retour quand une fenêtre se ferme, Quitter depuis Songs, délégation à la principale, aide clavier, annonces dans _set_status ; barres de chaque fenêtre (3g1 : aucun élément désactivé, éléments « (Indisponible) » en gris et sélectionnables dans un menu GTK ouvert, annoncés sans être exécutés, sous-menu Midi indisponible dans Songs, sous-menu Note ; Insertion sans lettre dans l'éditeur) ; vraies fenêtres (gui, une principale pour le module) : barre et vrai chemin du clavier, F10, même barre dans l'éditeur et Songs, Alt+I, Ctrl+S et Alt+R dans l'éditeur, Notes / Liste, éléments de Songs ; accel_of des touches nommées, action différée de MENU_DELAY_MS (Phase 9 étape 3c1) ; sous-menus de Traitement par fenêtre (Audio : fenêtre principale seule, Phase 9 étape 6e1) ; mode barre dans la vraie fenêtre principale (Phase 9 étape 9e1, touches avec code matériel, `gtk_keys.py`) : F10 sur le titre, Shift / lettres / flèches / chiffre / Tab / Échap / Haut / Bas jamais au clavier de la fenêtre (défaut des pads de 9b1), bips, Alt+P sur le titre puis F10 ferme, Bas puis lettre d'élément (Aide clavier) ; pointeur immobile au-dessus du menu « Aller à » (Phase 9 étape 12i1, régression corrigée en 12h2) : Droite / Gauche, Bas, Échap ; cases du menu Effets dans la vraie fenêtre (Phase 9 étape 12j1) : F9 et Ctrl+F9 par le clavier, état vu par GTK, remises quand menukeys ouvre le menu sur une autre piste, Appliquer en tête ; cases à cocher (Phase 9 étape 13e1, tests de 13d2) : Espace coche sans exécuter, Espace puis Entrée une fois, Entrée seule, Espace deux fois puis Entrée rien (aussi menu refermé avant l'activation), menu refermé : état repris, menu refermé avant l'activation sur Entrée, case en attente gardée par refresh_checks, validée par un autre élément ; vraie fenêtre (gui), vraies touches GTK : Espace + Entrée, Espace + Échap ; scénario de l'essai de la Phase 9 étape 17 (Outils, Gauche jusqu'à « Aller à », Bas, Droite / Gauche, pointeur dans « Aller à », instant entre deux menus imité : le blocage du pointeur tient) (124 tests) |
| `test_menukeys.py` | Paquet autonome menukeys (Phase 9 étape 2c1) : aucun import de l'appli, exports, title_letter (« && »), keys (aller-retour, syntaxe GTK) ; AltState (Alt seul, Alt droit, répétition, autre touche, AltGr, Ctrl+Alt, relâchement sans appui, focus perdu par Alt+Tab, réarmement) ; MenuKeys sans GTK (lettres des titres, ajoutées, prises ; handle_key ; Alt seul selon la fenêtre active, inactive, détruite ; fermeture menu ouvert ; sans GTK) ; démonstration affichée (gui) : barre et lettres, raccourcis affichés non déclenchés par GTK, Alt seul ouvre puis referme (aussi d'un sous-menu), Alt+F4 / Alt+4, AltGr, retour par Alt+Tab, fenêtre inactive : rien ; alternance menu ouvert, Alt+W, F10, lettre prise, Échap de sous-menu entré ou non, clavier et menus de la démonstration ; touches nommées (flèches, Suppr, Début, Fin, Retour arrière, pavé, parenthèses) et leur syntaxe GTK, alternance calculée par le paquet (ouverture comme F10), menu alterné avec le clavier, sur son titre depuis 9b1 (Phase 9 étape 3c1) ; dimmed : libellé gris, élément sensible que GTK sélectionne, élément désactivé jamais sélectionné (Phase 9 étape 3g1) ; touches « + » et « - » : split_accel, Ctrl++ / Ctrl+- (événement, syntaxe GTK, aller-retour) (Phase 9 étape 6e1) ; mode barre (touches avec code matériel et clavier du siège) : Alt seul, F10, Alt+lettre sur le titre, lettre seule (minuscule, majuscule, lettre ajoutée, partagée qui alterne), Alt+lettre en mode barre, bip pour les autres touches (lettre sans menu, chiffre, Tab, Origine, Alt+Q, Ctrl+S non déclenché, F4) mais pas pour les modificateurs seuls, Gauche / Droite en boucle (aussi après une lettre : rien au clavier de la fenêtre), Bas / Entrée / pavé → premier élément, Haut → dernier (séparateur et élément désactivé sautés), lettres des éléments une fois entré, Échap retour au titre puis fermeture, F10 et Alt seul ferment, Échap d'un sous-menu non entré → titre ; sans GTK : is_modifier_key, lettre d'un keyval, bell par défaut ou donné, open_first / open_menu en mode barre, bar_letter, bar_move en boucle (Phase 9 étape 9c1) ; pointeur de la souris en mode barre (Phase 9 étape 12i1, tests de 12h2) : menu ouvert sur son titre retenu (bar_item), ouverture ratée, Gauche / Droite à partir du menu ouvert au clavier et non de celui de GTK, pointeur bloqué tant que des menus ouverts au clavier le sont et libre une fois tout fermé, close ; ignore_pointer (entrées et mouvements arrêtés ou rendus à GTK, erreur, sans widget, sans GTK), branché sur la barre et chaque menu ; démonstration (gui) avec le pointeur posé dans un menu ou sur un titre : Droite / Gauche, Bas sur le premier élément, Échap au titre, élément sélectionné par GTK seul ; blocage du pointeur jusqu'à la fermeture de la barre (Phase 9 étape 17c1) : tenu entre deux menus (fausse barre, puis vraie barre après Bas et en mode barre, l'instant entre deux menus imité par call_between_menus), relâché à la fermeture par GTK (deactivate) et à l'élément choisi, on_deactivate sans GTK ni widget, branché sur la barre seule (151 tests) |
| `test_mediabrowser.py` | Paquet autonome mediabrowser (Phase 9 étape 21c1, tests de 21b1) : aucun import de l'appli, listing sans wx, exports ; listing (tri naturel sans casse, type par extension, dossiers puis medias, cachés écartés, Tous les fichiers mêlés au tri, kinds donnés, lien vers un dossier, dossier absent, is_empty, parent_dir à la racine, start_dir) ; MediaBrowserDialog non affiché (dossier de départ ou personnel, titre et dossier courant, « Dossier vide » / « Aucun fichier de ce type », filtres selon les types, filtre donné et borné, changement de filtre qui garde sélection et curseur, Shift+Espace sur dossier et fichier avec bip à l'ajout, Ctrl+A / Ctrl+Shift+A, ligne d'état : bip, sélection vidée au changement de dossier et jamais revenue, medias rendus : sélection dans l'ordre de la liste sans dossiers ni autres fichiers, sinon le curseur ; Entrée sur dossier même sélectionné, sur media, sur autre fichier, bouton d'action et sans media, case et bouton facultatifs, Retour arrière et racine, dossier illisible ou disparu, premier dossier illisible ; clavier de la liste et touches laissées à GTK ; double clic, bouton et filtre par leurs événements) ; formats audio du filtre (21f2 : AUDIO_FORMATS triés, without, formats donnés triés et limités aux extensions connues, format couvrant tout son type non répété, filtre d'un format) ; dialogue affiché (gui) : vraies touches GTK (Entrée → EVT_LISTBOX_DCLICK, Shift+Espace, Ctrl+A, Ctrl+Shift+A, Retour arrière), curseur GTK, ShowModal fermé par Entrée et par le bouton, ouvert après Entrée sur un dossier ; démonstration avec un faux dialogue (dossier, case et filtre retenus, sortie) (63 tests) |
| `test_mediabrowser_files.py` | Commandes de fichiers du navigateur (Phase 9 étape 22i1, tests de 22h1 et 22h2) — fileops sans wx : unique_name (fichier, dossier, numéros suivants), is_inside, check_name (vide, « / », nul, « . », « .. »), Result ; copier et déplacer (autre dossier, son propre dossier : demandé comme un nom pris depuis 27c3, déplacement ignoré), dossier dans lui-même ou un sous-dossier refusé, nom pris : Remplacer, Garder les deux, Ignorer, sans question, Annuler qui arrête (Pour tous ignoré), Pour tous demandé une fois, fusion d'un dossier remplacé (rien d'effacé), source vidée retirée ou gardée, Annuler dans la fusion, erreur qui arrête en gardant le fait, liens gardés, raisons lisibles ; corbeille (moyen donné, erreur qui arrête, raisons, indisponible, send2trash d'abord, freedesktop selon le système, XDG_DATA_HOME, fiche .trashinfo encodée et datée, numéros, dossier, autre disque, échec du déplacement), supprimer (liens, erreur), renommer (refus, nom pris, erreur du système), presse-papier interne ; textes des annonces et de la ligne d'état ; touches de la liste (prises, laissées à GTK, file_commands=False) avec de fausses questions : cible (curseur, dossier, sélection dans l'ordre), dossier vide, coller (autre dossier, le sien, plusieurs, couper-coller vidé, fichiers disparus, presse-papier vide, nom pris, ignorés, Annuler, dossier dans lui-même, erreur partielle), corbeille (confirmation Oui par défaut, curseur sur la ligne suivante, plusieurs, refus, impossible : conseil Shift+Suppr), Shift+Suppr (Non par défaut, erreur), F2 (dossier, curseur et non sélection, Annuler, même nom, refus) ; pré-écoute déchargée si son media est touché (corbeille, dossier, renommage, couper-coller, collage par-dessus), gardée sinon ; résultat dans la ligne d'état, gardé jusqu'à une commande de pré-écoute ou « Fin », pas changé sous le focus ; « État : » et filtre après la liste (ordre de Tab) ; dialogues non affichés (Nom déjà pris fichier / dossier, Renommer et sa sélection, confirmations Oui / Non et bouton par défaut) ; dialogue affiché (gui) : vraies touches GTK Ctrl+C, Ctrl+V, F2, Suppr, Shift+Suppr ; Nom déjà pris à la copie dans son dossier et au renommage (Phase 9 étape 27c4, tests de 27c3) : same_path (liens), son dossier — Ignorer, Pour tous, Annuler, sans question —, Remplacer sur lui-même jamais d'effacement (fichier, dossier, Pour tous), déplacement non demandé, autre dossier inchangé, curseur gardé quand rien n'est collé (son dossier, autre dossier), plusieurs avec Pour tous, F2 vers un nom pris — Garder les deux (nom numéroté, l'autre gardé), Annuler (« Renommer annulé »), dossier, pré-écoute déchargée —, fileops.rename refuse toujours (129 tests) |
| `test_mediabrowser_keys.py` | Touches du navigateur (Phase 9 étape 23e1, tests de 23d1) — Espace : Lecture / Pause sur la liste, la ligne d'état, Trier par et Type de fichiers, laissé aux cases, au Volume et à la case de l'hôte, Ctrl+Espace depuis le début partout, sans pré-écoute : bip ; Shift+Haut / Shift+Bas : première frappe sur la ligne du curseur sans bouger, avance, retour jusqu'à la ligne de départ comprise, nouvelle plage dans les deux sens, départ vers le haut, sélection d'avant gardée, rien de changé, bouts de liste et ligne d'état (bip), select_beep à l'ajout seulement, ancre oubliée par une autre touche (pas par Shift seul), par un changement de dossier, Ctrl / Alt laissés, Lecture automatique quand le curseur bouge ; recherche : lettre avec ou sans Shift, Shift+chiffre (5 seul : tempo), sans casse, après le curseur puis depuis le début, même lettre répétée, début allongé à moins d'une seconde et ligne du curseur gardée si elle répond, délai dépassé, rien trouvé, dossier vide, Ctrl / Alt laissés, lettres des autres champs laissées, ancre oubliée, Lecture automatique, horloge monotone ; dialogue affiché (gui) : vraies touches GTK Shift+Bas, lettre, Espace sur Trier par (47 tests) |
| `test_mediabrowser_name.py` | Champ « Nom du fichier » et touches hors d'un media (Phase 9 étape 23g1, tests de 23f1 et 23f2) — disposition (après la liste, TE_PROCESS_ENTER) ; go_to_name : texte vide, « .. » et racine, chemins relatif / absolu / « ~ » / normalisé, chemin vers un fichier ou absent, dossier illisible, nom exact d'un dossier sans casse et avant un début de nom, nom exact d'un fichier (curseur seul, sans validation) avant un début de nom, début de nom depuis le haut, rien trouvé (texte gardé), champ vidé seulement à l'ouverture d'un dossier, focus rendu à la liste, ancre oubliée, Lecture automatique, Entrée par EVT_TEXT_ENTER ; motifs * ? [ (sans casse, dossiers compris, sélection remplacée, annonce au singulier et au pluriel, rien) ; crochet du champ : touches laissées au texte (lettres, Espace, flèches, Ctrl+flèches, Retour arrière, Suppr, F2, Ctrl+A / C / V, modificateurs en plus), F5 et Ctrl+Espace / P / B / L pris ; avenant 23f2 : Espace (pause, reprise) et Ctrl+P (arrêt, puis bip) sur un dossier, un autre fichier, la ligne d'état, depuis la pause, rien de chargé ou media déchargé (bip), Ctrl+Espace : bip, media au curseur inchangé, depuis les champs, Lecture automatique après l'arrêt ; dialogue affiché (gui) : vraies touches GTK dans le champ, Entrée qui ne ferme pas le dialogue (61 tests) |
| `test_mediabrowser_preview.py` | Transport de la pré-écoute dans le navigateur (Phase 9 étape 22g1, tests de 22f1 et 22f2) — dialogue avec une fausse pré-écoute : champs créés ou non, valeurs données (volume borné et arrondi) et lues, lignes « Volume −6 dB », Volume et Boucler par leurs événements, bouton Ok facultatif ; Ctrl+Espace (Lecture / Pause, autre media chargé), Espace laissé aux champs, Ctrl+P, Shift+W, refus hors d'un media ou au chargement (bip, annonce), media déchargé rechargé ; ±1 / ±5 s, refus au bout sans annonce d'une ancienne erreur ; < / > parmi la liste ou les sélectionnés, > par Shift+<, bornes ; ( / ) tempo (AZERTY, refus annoncé) ; Ctrl+B / Ctrl+L annoncés ; Lecture automatique programmée et relancée, selon l'état retenu (arrêt, lecture, pause, dossier : son gardé) ; « Fin » une fois ; ligne d'état pas changée sous le focus, relue en y entrant ; raccourcis depuis chaque champ par son crochet, ligne d'état qui garde ses flèches, boutons sans crochet ; son gardé en changeant de dossier, arrêt à la validation, Annuler, fermeture, Destroy immédiat (22f2) ; Ok comme Entrée et focus rendu ; vraie Preview : volume en rampe puis constant, mix_into, transport_text, premier tempo du fichier ou 120, MidiSource.set_rate (retimé, place gardée, queue gardée, rien rejoué, refus), Preview.change_tempo (audio, bornes 20-300, arrondi), dialogue avec un vrai fichier ; démonstration (settings_path XDG, réglages lus et écrits, fichier abîmé, échec silencieux, make_previewer, sortie impossible, sans mediapreview, réglages gardés d'une ouverture à l'autre, périphérique par numéro ou nom) ; dialogue affiché (gui) : vraies touches GTK sur la liste, une case et la ligne d'état ; Lecture automatique de l'essai de 22j1 (cochée : jouée dès l'ouverture, case cochée plus tard par Ctrl+B ou son événement, décochée, « Fin » qui garde la lecture) (67 tests) |
| `test_mediabrowser_sort.py` | Tri, F5 et réglages gardés du navigateur (Phase 9 étape 23c1, tests de 23b1) — listing sans wx : SORTS, sort_entries (Nom, Date, Taille, Extension, croissant / décroissant, dossiers en tête qui suivent sauf par Extension, égalités par nom naturel dans le sens, extension sans casse, critère inconnu, liste donnée intacte), Entry.size / mtime (défauts), list_dir(sort=) et taille des dossiers seulement par Taille, fichier illisible ; dir_sizes (du : sous-dossiers et cachés, un seul appel, liens non suivis ; repli Python sans du ou si du échoue, chemin oublié ou ligne abîmée, tabulation dans un nom, dossier illisible), size_text ; dialogue non affiché : Trier par (8 lignes, donné, inconnu, borné, son événement), set_sort qui garde sélection et curseur, tailles montrées par Taille seulement ; filtre par son libellé (gagne sur le numéro, inconnu) ; F5 (fichiers ajoutés / retirés, sélection, curseur sur le même nom sinon la même ligne bornée, annonce singulier / pluriel, dossier disparu : bip), F5 par la liste et les champs, modificateurs laissés ; reannounce (au changement de dossier seulement, remplacé, arrêté à la destruction, sans focus ou une ligne : rien) ; Trier par avant la liste ; dialogue affiché (gui) : reannounce sans événement wx, vraie touche F5 (50 tests) |
| `test_media_browse_prefs_app.py` | Tri et type de fichiers du navigateur gardés dans l'appli (Phase 9 étape 23i1, tests de 23h1) : AppConfig (media_sort : critères du paquet, valeur inconnue ou d'un autre type → name, espaces ôtés ; media_sort_descending booléen seul ; media_filter texte seul) ; Insérer un media, navigateur factice : arguments donnés par les préférences (filtre vide → None, plus d'index), écrits à la fermeture s'ils ont changé, seul le réglage changé, rien sinon, première ligne du filtre écrite "", après Ok et insertion, avec les réglages de la pré-écoute en un seul enregistrement ; vrai navigateur (ShowModal remplacé) : rien d'écrit sur la première ligne, choix repris à l'ouverture et au lancement suivants, retour à Nom et à la première ligne, libellé inconnu → première ligne puis "" écrit (35 tests) |
| `test_media_insert.py` | Insérer un media, données (Phase 9 étape 21e1, tests de 21d1 et 21d2) : midi_import.read_midi_media / read_midi_file (noires exactes, PPQ impair et triolets, notes triées et non fermées, fin du fichier, tempos avec départ en 0 et défaut 120, entête avant la première note — le dernier l'emporte, piste sans note —, signature et changements, pistes par canal et noms, type 0, fusion au-delà de 16, type 2 refusé, nom du fichier) ; audio_takes.import_media (copie WAV sans perte, sous-types gardés, DOUBLE, OGG et MP3 en PCM_24, FLAC, noms numérotés, media_wav_name, dossier des fichiers audios donné, par blocs, source illisible, écriture ratée sans reste) ; media_insert.merge_tempos (milieu et tempo remis, départ, changements remplacés, changement à la fin gardé, tempos hors du media) ; plan_insert (pattern intact, liste vide, audio sur piste courante ou nouvelle, position fractionnaire, MIDI fusionné au canal de la piste courante, entête à la position et CC7 / CC10 ignorés, temps et durées, autre résolution et temps flottants, notes arrondies comptées, nouvelles pistes par piste du fichier avec nom, canal, volume, pan, séparés : le premier seul sur la courante, bout à bout audio et MIDI, pistes par rang, entête du premier media seul, types mêlés, type différent de la courante, tempos : aucun par défaut, insérés avec durées au tempo final, au départ, premier MIDI seul quand séparés, chaque fichier en bout à bout, audio qui suit le tempo inséré ; allongement, jamais raccourci, fin du fichier MIDI, coupure à MAX_BARS avec événements perdus, signatures différentes) ; apply_plan (piste courante gardée et triée, nouvelles pistes après la courante ou à l'indice donné, réglages, pistes décalées, tempos et mesures, carte gardée sans tempo) (74 tests) |
| `test_media_insert_window.py` | Insérer un media dans l'appli (Phase 9 étape 21g1, tests de 21f1, 21f2 et 21f3) — vraie fenêtre, navigateur et dialogue MIDI factices : menu Insertion (premier élément, fenêtre principale, sans raccourci), Explorateur > Media avec le focus relevé avant l'Explorateur, menu qui relève le focus ; navigateur (dossier du projet puis de la session, dossier disparu, types et formats, titre, bouton, case, filtre, choix gardés même après Annuler, Ok sans media, sans MP3 si libsndfile ne le lit pas, Entrée ou bouton, case bout à bout) ; audio (piste courante audio, FLAC copié en WAV 24 bits, piste MIDI → nouvelle piste après elle et pistes décalées, bouton, allongement, un par piste, bout à bout, copies numérotées, un Ctrl+Z qui rend tout et garde la copie) ; MIDI (canal de la piste pris au routeur — 21f3, canal 10 d'un kit —, dialogue annulé, un dialogue pour tous les MIDI, tempo non inséré par défaut, inséré au départ ou à la position et gardé pour la session, Undo du tempo, une piste par piste du fichier avec noms et canaux, slot de la courante ou Banque du Rack, aucun slot créé, volume et pan d'entête d'une nouvelle piste, signature et mix ignorés, notes déplacées, allongement, coupure au maximum de mesures avec accord, programme d'entête à la position, rien à insérer, pas d'Enregistrer sous pour un MIDI seul) ; refus (ligne Master, enregistrement, piste courante gelée, gelée mais nouvelles pistes, maximum de pistes, fichier audio ou MIDI illisible, copie ratée avec copies retirées, projet sans nom : Enregistrer sous annulé ou fait) ; lecture arrêtée, position gardée ; sélection décalée ; textes (_tracks_text, midi_summary, MidiInsertDialog : titre, case, valeur, Ok par défaut) (54 tests) |
| `test_media_preview_app.py` | Pré-écoute et réglages du navigateur dans l'appli (Phase 9 étape 22k1, tests de 22j1) : AppConfig (media_autoplay, media_loop, media_volume_db borné, media_browser_dir, media_dir distinct) ; make_preview (soundfont donnée ou du système) ; _media_previewer (sans pilote, paquet en échec, créée une fois et gardée, soundfont changée ou absente) et _media_preview_close ; Insérer un media avec pilote et pré-écoute factices : pattern arrêté avant, arguments du navigateur (pré-écoute, réglages, annonce), pré-écoute branchée pendant le dialogue seulement, déchargée avant et après, même en erreur ; réglages et dossier écrits s'ils ont changé, rien sinon, erreur d'écriture ignorée ; sans pré-écoute : dossier seul ; dossier gardé au lancement suivant, la session l'emporte, dossier disparu : celui du projet ; insertion inchangée ; refus avant toute pré-écoute ; clés Boucler / Lecture automatique distinctes, pré-écoute gardée non rendue sans pilote (29 tests) |
| `test_mediapreview.py` | Paquet autonome mediapreview (Phase 9 étape 22c1, tests de 22b1 et 22b2) — sans wx : autonomie (ni appli ni wx, sounddevice dans output.py seul), exports, format_time ; AudioStream avec un faux fil de lecture (amorce de la demi-réserve, lecture sans disque, silence et réserve vide comptée, tout le fichier par une petite réserve qui fait le tour, tableau donné, mono et quatre canaux, fenêtre start / length bornée, début négatif, réserve minimale de deux blocs, fenêtre vide — 22b2 —, fin sans réserve vide comptée, boucle du fichier et d'une fenêtre sans trou, saut exact et réamorcé, borné, après la fin, refusé, rewind avec head — mémoire puis reprise, fin de fenêtre respectée, pas fini pendant la reprise — et sans head, saut qui quitte le head, durée apprise, réveil du fil, fermeture, fichier illisible, échec) ; StreamReader réel (un fil pour plusieurs flux, fermeture et reprise, flux en erreur, disque lent : réserves vides mais données dans l'ordre) ; Preview (chargement et échec qui garde le précédent, flux précédent fermé, silence hors lecture, rendu identique au fichier, Pause / Lecture, Arrêt, Lecture / Arrêt, depuis le début, sans media, fin puis rejouer, boucle avant et après le chargement, saut borné, ±5 s et bornes, avancer en boucle au-delà de la fin, sauts refusés, ligne d'état, mix_into, rééchantillonnage exact entre blocs de tailles variées à 48 / 22,05 / 96 kHz, après un saut, unload) ; SoundDeviceOutput avec un faux sounddevice (périphérique, format, callback, erreur de rendu = silence, échec d'ouverture) ; démonstration (commandes, bornes, boucle, périphérique par nom ou numéro, Fin annoncée une fois, fichier illisible, sortie impossible et media fermé) (66 tests) |
| `test_mediapreview_midi.py` | Fichiers MIDI du paquet mediapreview (Phase 9 étape 22e1, tests de 22d1 et 22d2) — sans wx : read_events (tempo par défaut, carte de tempo, images arrondies, messages de canal seuls, pistes fusionnées, types 0 / 1, type 2 et fichier illisible refusés, message vide) ; MidiSource avec un faux synthé (préparation, événement à son image exacte, à la fin du bloc joué au bloc suivant, une image d'avance, blocs coupés aux événements, tous les messages, queue puis fin, tableau donné remis à zéro, boucle sans queue, fichier vide jamais en boucle sans fin, garde contre un tour sans progrès — 22d2 —, saut : état des canaux rejoué sans les notes, borné, au-delà de la fin avec queue, rewind, fermé) ; Preview et MIDI (un synthé au premier MIDI, réutilisé, recréé si la soundfont change, échec qui ne laisse que l'audio, transport, boucle, refus lisibles, audio après MIDI et unload qui taisent le synthé) ; vrai FluidSynth s'il est là (bibliothèque chargée une fois ou introuvable, soundfont refusée, son rendu sur les deux voies, vélocité 0, voix coupées sur les 16 canaux, pitch bend au centre à 0, Preview réelle) ; find_soundfont ; démonstration (--soundfont ou soundfont du système, MIDI indisponible, prompt « -> » au terminal seul) (45 tests) |
| `test_message_dialogs.py` | Dialogues de message lus en entier par Orca et Nom déjà pris (Phase 9 étape 27c4, tests de 27c2 et 27c3) : gtk_alert et sa copie du navigateur (spoken, wx.Dialog seul = « frame », rôle « alert » et nom « titre : message », titre visible inchangé, tenus à l'affichage, sans message, rien hors d'un vrai wx.Dialog ni sans GTK, copie identique) ; demande d'enregistrer (rôle, nom, boutons) par le vrai chemin — Quitter (refermeture refusée sur Annuler), Nouveau projet, Ouvrir un projet — ; CollisionDialog (quatre boutons, Remplacer au focus et par défaut, message lu, case Pour tous, Fusionner et « Le dossier », sans Remplacer, choix du renommage sans case, réponses des boutons) ; FileDialogsUI.collision (même élément ou même dossier sans Remplacer, ailleurs quatre boutons) et rename_collision (Garder les deux, Annuler, sans case, focus, message, dossier) (31 tests) |
| `test_menu_items.py` | Nouveaux éléments de menus (Phase 9 étape 3c1) : description (Edition et sous-menu Sélection, Transport > Métronome et Limiteurs, Aller à, Piste, menus Pattern et Mixer, pas des éléments = pas des raccourcis, Ctrl+P et Shift+P retirés, aide F1) ; run avec arguments, Supprimer rejoué dans l'éditeur MIDI ; vraie fenêtre principale (gui) : piste et pattern précédents / suivants (liste qui suit, bornes annoncées, sélection gardée), Sélectionner / Désélectionner la piste courante, volume et pan de la piste depuis la grille (pas le pad), global et remises, Mute / Solo de la piste, Undo de Suppr et de Vider le pattern, limiteurs ↔ boucle (Undo unique, rien si inchangé, absents = tout le pattern, refus si croisés), Alt+Début / Alt+Fin, BPM annoncé, Tap Tempo partagé, éléments rejoués par le vrai clavier ; dialogues des menus (Phase 9 étape 3e1) : libellés créés avant les champs, bornes, Entrée valide, Régler le tempo… (( ) et H, Ctrl+H laissé, Tap Tempo, case Click, entendu en direct), Régler… volume et pan (valeur courante, Annuler, Undo, rien si inchangé), Choisir un pattern (liste qui suit, pattern déjà courant), Redimensionner (pattern gardé, Undo, résolution impossible), Régler le tempo (Annuler rétablit, OK sans changement sans Undo, tous les tempos en proportion, Click gardé) ; éléments de l'éditeur MIDI (Phase 9 étape 3g1) : description, chaque élément rejoué par le vrai clavier de l'éditeur (Alt+I insère sans ouvrir Insertion, pavé numérique, Ctrl+Num), indisponibles dans la principale et inversement, libellés « (Indisponible) » des vraies fenêtres ; raccourcis de changement de pattern (Phase 9 étape 4c7) : < / > et leurs bips, Shift+< = >, Ctrl+< / Ctrl+> (premier, dernier pattern non vide, Ctrl+Shift+<), dernier pattern utilisé (tous vides : le premier), rien dans un champ de saisie, indisponibles dans l'éditeur, < et > dans menukeys (73 tests) |
| `test_kit_channel_migration.py` | Règle « kit → canal 10 » des données (Phase 8 étape 3c1) : piste kit restée sur son canal par défaut au canal 10, canal choisi gardé, synthé et banque intacts, projet sans canaux, seconde application sans effet ; démarrage (projet absent compris, routeur aligné), Ctrl+N, Ctrl+O sur tous les patterns, ni Undo ni « modifié », compte rendu (16 tests) |
| `test_live_limiter.py` | Limiteur du mix à l'écoute et volume global jusqu'à 200 (Phase 8 étape 8d1) : LiveLimiter comparé au calcul échantillon par échantillon (blocs de tailles diverses), seuil jamais dépassé, attaque immédiate, retour de 50 ms, état entre blocs, stéréo liée, signal sous le seuil intact, réduction mesurée ; callback avec et sans limiteur, set_limiter, Mixer de l'export non limité ; set_master_volume (entier = %, réel = rapport, volume 1 = ×0,01, jusqu'à ×2) ; volume 0..200 du lecteur et de SoundManager, annonce en dB, clés live_limiter et master_volume ; vraie fenêtre principale (clé transmise au pilote) ; export à 200 (46 tests) |
| `test_live_take.py` | Prise d'enregistrement live : Undo avant la prise, retiré si _tape n'a pas changé |
| `test_limiters.py` | Limiteurs dans le projet et l'Undo (Phase 9 étape 3g5, tests de 3g4) : LimiterSelectDialog (panneaux, sources dont la boucle, sans options de boucle, ouvert sur les limiteurs ou tout le pattern, refus si gauche > droite avec le bip d'alerte, Points de boucle inchangés) ; vraie fenêtre principale : une entrée d'Undo par commande et rien si inchangé (Shift+I / Shift+O, i / o, Ctrl+A / Ctrl+Shift+A, Alt+Début, Ctrl+Entrée), Ctrl+Z / Shift+Z, limiteurs rétablis par toute entrée, Ctrl+Shift+I (principale, menu, éditeur), Ctrl+Shift+N dans l'éditeur, touches de l'éditeur annulables, sélection de l'éditeur sans entrée ; .gvp écrit et relu, ancien projet, Ctrl+N, clé invalide, état d'Undo ; bips de l'historique (4c9 : seulement quand Ctrl+Z / Shift+Z / Ctrl+Shift+Z ne peuvent rien faire, niveau par niveau ; dialogue vide de l'éditeur) ; limiteur droit exclu (Phase 9 étape 4e1) : o en position exclue et son refus avec le bip, Shift+O à la mesure suivante, Fin, Alt+Début / Alt+Fin à la même position, o et Shift+O de l'éditeur, Ctrl+Entrée (fin exclue, jamais vide), Sélection des limiteurs (refus d'une plage vide), compte rendu de l'export de la sélection ; focus rendu après une tâche longue (différé, fenêtre puis widget, rien hors du fil principal) (33 tests) |
| `test_load_project_cache.py` | Non-régression : Ctrl+O invalide le cache des patterns sérialisés de l'Undo |
| `test_loop_points_pattern.py` | Loop points : données Pattern (29 tests) |
| `test_loop_end_excluded.py` | Fin de boucle exclue, comme dans Sonar (Phase 9 étape 4c1, tests de 4b1) : LoopManager (quatre mesures = 64 pas, fin du pattern, bornes) ; migration des projets version 1 (fin + 1, sans version, version 2 inchangée, lecture) ; Points de boucle (Fin du pattern = mesure suivante, champ borné, ouvert sur la fin exclue, refus d'une boucle vide avec le bip d'alerte) ; Sélection des limiteurs (Fin de boucle = son dernier pas) ; vraie fenêtre principale : Shift+L (fin exclue, refus au début de boucle ou avant, même Shift+L pour l'éditeur et Songs), Shift+Fin, limiteurs ↔ boucle, projet enregistré en version 2 ; correctifs 4c2 et 4c3 (Phase 9 étape 4c4) : la boucle de chaque pattern suit le changement de pattern et la réouverture du projet (compteur de répétitions compris), clips audio coupés au changement de pattern (pas au même), copy_from sans boucle (song, export) ; Boucle On / Off en lecture : position gardée et lecteur réveillé, rien à l'arrêt, même bascule dans l'éditeur et Songs, lecture qui continue au-delà de la fin de boucle ; correctif 4c8 (Phase 9 étape 4c9) : Undo du BPM — pas rapprochés en une entrée, pas espacés en deux, champ BPM (rien si inchangé), BPM +5 du menu, tous les tempos rétablis, bornes (32 tests) |
| `test_loop_points_player.py` | Loop points : DrumPlayer (21 tests) |
| `test_loop_select_dialog.py` | LoopSelectDialog (42 tests) |
| `test_loop_undo.py` | Undo des points de boucle (Ctrl+L, Shift+L, Alt+L, dialogue) et de la case Boucler du song |
| `test_master_mix.py` | Volume et pan globaux : défauts de config.json, clé « master » du .gvp, Nouveau projet, Undo, raccourcis et champs ; Ctrl+Retour arrière (volume et pan globaux aux préférences, une entrée d'Undo, annonce en dB, rien si déjà aux préférences, rien dans le champ Pan:, Ctrl+Shift sans effet), Ctrl+0 libéré (Phase 8 étape 19c1) ; sens d'une liste (Phase 9 étape 19c1) : Ctrl+Bas / Ctrl+Haut = +1 / −1, Bas = +1 dans le champ Pan:, PageDown / PageUp ±10 et Début / Fin aux bornes dans le champ Pan:, laissés à GTK dans les autres champs, navigation gardée avec Ctrl / Maj / Alt et hors des champs |
| `test_master_stage.py` | Étage Master du Mixer et pan global en balance (Phase 9 étape 14c1, tests de 14b1) : neutre par défaut (son identique, aucun tampon de plus) ; chaîne Master puis balance puis volume global (après une Distortion : saturation inchangée), chaîne vide ou contournée, échos qui continuent, chaîne retirée ; balance (loi des voix, rampe de 10 ms, sans rampe aussi pendant une rampe, retour au neutre, bornes) ; bips et métronome (play_on_master) hors de la chaîne et de la balance mais au volume global, avec le mix, inchangés au neutre ; bus d'une piste par l'étage Master ; TrackRouter.set_master_pan jusqu'au pilote (sans pilote aussi), jamais sur les voix ni les bus, CC10 sans pan global ; pads en direct : pan du pad seul ; export : balance dès le premier échantillon, pan passé au rendu, écoute intacte, session sans rampe (33 tests) |
| `test_master_export.py` | Export via le Master (Phase 9 étape 14i1, tests de 14h1) : rendu (rien sans effet, en bypass ni avec une description abîmée, dès le premier échantillon, effet en bypass seul, échos dans la résonance, avant le volume global, pistes séparées par leur propre chaîne, régime établi END_LOOP, song, écoute intacte, chaîne fermée et retirée, aucune chaîne sans effet entendu) ; fenêtre (chaîne passée en copie, pistes séparées avec ou sans elle selon la case, choix gardé pour la session et passé au dialogue, pas gardé si Annuler) ; dialogue (case « Pistes séparées via le Master », défaut, active avec les pistes séparées, ordre de tabulation) ; suites de l'essai (nom de dossier pour les pistes séparées seules, fenêtre de la source Boucle, retour du focus au widget d'avant les dialogues) (42 tests) |
| `test_master_track.py` | Ligne Master de la fenêtre principale (Phase 9 étape 14g1, tests de 14f1) : noms (« piste 3 » / « Master », libellé des effets) ; affichage (cachée par défaut et au démarrage, Ctrl+F8 par la vraie touche, F8 seul reste le monitoring, case du menu Affichage, ligne après la dernière piste à 16 ou 24 pistes, libellé, [Effets] / [Bypass], cachée alors que choisie, ligne choisie seulement) ; piste courante gardée (pads, bus du jeu en direct), Bas jusqu'à la ligne, Shift+Bas et Piste suivante s'arrêtent avant ; volume et pan globaux (Alt+flèches, Shift+Retour arrière, Ctrl+Haut, menus Mixer) avec Undo, piste ailleurs ; chaîne Master (aucune sans effet, ajout, ailleurs sur la piste, F9, Ctrl+F9, Activer / retirer, Undo, dialogues) ; sans objet (14 touches par la vraie touche, autres touches gardées, Entrée / Alt+Entrée / Ctrl+Entrée, Appliquer les effets avec ou sans effet, Effets Pré-Fader) ; case « Effets Pré-Fader » cochée sur la ligne Master, celle de la piste courante ailleurs (Phase 9 étape 16c1) ; projet (clé "master", Ctrl+N, Ctrl+O, projet d'avant 14f1, l'Undo garde l'affichage, valeurs abîmées) (61 tests) |
| `test_mixer_buses.py` | Bus du Mixer et sorties par canal (Phase 9 étape 12c1, tests de 12b1) : bus (création, chaîne, sortie, sources gardées, retrait), boucle d'envois et envoi à soi-même refusés sans changement, ordre des envois (sous-groupes), sortie vers un bus absent ; voix dans leur bus (chaîne, bus absent → mix, set_voice_bus, voix bouclante, deux voix, volume global après) ; sources par bus (création, une seule fois, retrait), tampons remis à zéro et à la taille du bloc, chaîne d'un bus de groupe, chaîne contournée ou vide, chaîne sur son bus seulement, queues sur un bus muet ; sources par canal (routage, bus absent, deux canaux dans un bus, retrait), sans bus rien de nouveau ; FluidSynth (canal dans son tampon, rien d'autre, somme sans outs = somme des canaux, ajout, tampons remis à zéro, taille du bloc, à travers un bus du Mixer) ; sfizz (canal dans son tampon, sans outs, autres canaux dans out) ; étage de volume des bus (Phase 9 étape 13c1, tests de 13b1) : pan_gains partagé avec les voix, défaut neutre et création du bus, son identique au neutre, gain et balance après la rampe, rampe linéaire de 10 ms sur plusieurs blocs et selon le taux, nouvelle cible pendant une rampe sans saut, gain après la chaîne, volume 0 qui tait les échos (la chaîne continue), gain gardé quand le bus change, avant le bus de groupe, volume global après, autres bus intacts (51 tests) |
| `test_midi_device.py` | Périphériques MIDI (Phase 8 étape 11d1) : devices.midi_device sur un rtmidi factice (noms des notes, ports, sans rtmidi, adresse ALSA changée, nom exact préféré, plusieurs entrées ensemble, message vide, port déjà ouvert ou refusé, fermeture, sorties, A4 d'une seconde, prochaine note, délai) ; python3 -m devices (ports MIDI, --note, --listen) ; MidiManager.open_names ; clés midi_* ; DevicesMixin (ouverture au démarrage, Shift+F12, Ctrl+Shift+F12, boîte bloquante, A4 sur un port ou le Synthé FluidSynth, écoute d'une entrée) ; boîte devant la fenêtre active ; raccourcis F12 dans les trois fenêtres, Alt+M retiré ; vraie fenêtre principale (69 tests) |
| `test_midi_constants.py` | midi_constants : tables CC/GM/GM2, noms des percussions GM, note GM devinée, courbe gm_gain |
| `test_midi_editor.py` | MidiEditor : get_note_events, get_cc_pgm_events, sélection, édition |
| `test_midi_editor_filter.py` | MidiEditor.filter_events : type/note/vélocité/bend/CC/program/position (30 tests) |
| `test_midi_editor_lists.py` | Éditeur MIDI, étape 25 (Phase 9 étape 25c1, tests de 25b1 à 25b4), vraie fenêtre et vrai éditeur : Insérer des mesures vides depuis l'éditeur (piste de l'éditeur seule, dialogue posé sur l'éditeur, annulée / refus / compte rendu sur sa ligne d'état, ligne Master de la principale ignorée, élément du menu) ; liste lue par Orca (vrai curseur GTK tout de suite, ligne d'état après NAV_ANNOUNCE_MS, une seule fois, annulée à la fermeture) ; bips aux bornes (Haut / Bas natifs, clavier virtuel, premier / dernier groupe, bout de l'accord, liste vide) ; Shift+flèches au modèle de l'utilisateur (1re frappe ou changement de sens sur la ligne du curseur sans bouger, sélection ou retrait ; groupes, notes de l'accord, événements ; sélection d'avant gardée ; suite oubliée — flèche sans Shift, curseur déplacé, sélection ou genre changés — ; limiteurs ; marque « * ») ; Shift+Espace (lignes non adjacentes, annonces, clavier virtuel, Espace joue toujours) ; Ctrl+1 / Ctrl+2 effacent la sélection et ses limiteurs, gardent ceux de l'utilisateur (41 tests) |
| `test_midi_editor_window.py` | MidiEditorWindow : solo/mute des pistes (avec Undo, notes coupées avant, Phase 8 étape 6c1), statut MIDI live ; notes de grille jouées et nommées comme le lecteur (Phase 8 étape 15c3, correctif 15c2 : grid_play_note synthé / banque / canal 10 / hors gamme, écoute Gauche / Droite, noms de la liste, du dialogue et de Ctrl+2) |
| `test_midi_export.py` | Export MIDI : fichier relu par mido, pistes, canaux, notes GRID/KIT/PATCH, CC/PGM/BEND, conversion GM, mute/solo, fin pile ; song (Phase 8 étape 2e1) : pattern identique à l'octet, marqueurs, tempo et signature au changement, état des pistes réécrit au changement, canal par pattern, notes qui débordent au tempo suivant, pistes muettes par pattern, banque ; mode Rack 16 canaux (Phase 8 étape 5g1 : canal qui suit les Program Change quel que soit le slot, mode normal inchangé, case de grille d'un kit, notes PATCH d'un kit exportées dans les deux modes, fichier identique sans le mode) |
| `test_midi_export_mix.py` | Export MIDI : volume et pan de piste (CC7/CC10), notes PATCH sans synthé omises, CC91/CC93 à 0 |
| `test_midi_export_ui.py` | Interface de l'export MIDI : exports_dir, paramètres, nom de fichier, FileDialog, Alt+Shift+E ; piste sur un slot Kit au canal 10 (Phase 8 étape 2p3) |
| `test_midi_import.py` | Import MIDI : nom, tempo, signature, longueur, pas et arrondi des notes, durées, pistes par canal, type 0, fusion, entête, volume / pan, CC / Bend, ignorés, compte rendu, aller-retour, fichier abîmé |
| `test_midi_import_ui.py` | Interface de l'import MIDI : slot Banque trouvé ou créé, dossier du dialogue, annulation, erreur de lecture, confirmation, remplacement du pattern, noms de pistes, Undo, compte rendu, Alt+Shift+I ; mode Rack 16 canaux (Phase 8 étape 5g1 : ImportModeDialog, choix proposé avec le nom du fichier et le dernier choix, Annuler, import en mode Rack ou en Banque GM, slot courant du canal, Rack plein accepté en mode Rack, avertissements du kit au compte rendu ; réglages de l'export MIDI d'un pattern ou d'un song Rack : slot du canal à 1.1.1, kit gardé sur son canal, mode normal inchangé) |
| `test_midi_handler_window.py` | Statut MIDI live de l'éditeur : format_midi_status, _notify_editor_midi |
| `test_midi_manager.py` | MidiManager : connexion, déconnexion, ports |
| `test_midi_parser.py` | midi_parser en isolation : decode_message, describe_note/cc/program |
| `test_midi_virtual_keyboard.py` | VirtualKeyboardMixin : clavier virtuel de l'éditeur MIDI |
| `test_mix_undo.py` | Undo du mute, du solo et du volume : regroupement < 1 s, chaque chemin, dialogue du pad ; Shift+Retour arrière sur la piste ou le pad (une entrée d'Undo, pistes voisines et piste intactes, pad réécouté sur la liste des pads, rien si déjà à 100 / 0), combinaisons sans effet (Alt, pris par Orca, Alt+Shift, Ctrl+Shift, Ctrl+Alt, seul), champs de saisie, Alt+0 libéré (Phase 8 étape 19c1) ; Alt+Bas augmente, Alt+Haut diminue, piste et pad (Phase 9 étape 19c1) |
| `test_live_volume_pan.py` | Volume et pan de piste en temps réel (Phase 8 étape 18c2, docs/DESIGN.md § Phase 8 étape 18a, V1-V8) : loi de pan, rampe de 10 ms à l'échantillon près (voix simple, bouclante, sur plusieurs blocs, demi-tour, sans changement), voix finie, `live_voice_ids`, formule `live_gain` ; vrai TrackRouter + Mixer : grille Kit et Wave, notes KIT / PATCH avec pan de piste + pan global, clips sans courbe GM, piste voisine intacte, sortie mixée, banque par CC, voix finies oubliées, copie de rendu ; retour de boucle en retard sans note perdue, réveil sans note rejouée (`audio`) ; vrais FluidSynth, sfizz, Wave, Kit et clip sous pan global (`slow`) ; vraie fenêtre : clip qui suit volume, pan, Ctrl+Droite, note de kit qui suit les Ctrl+Z (`gui`) (32 tests) |
| `test_mixer.py` | Mixer (Phase 8 étape 1c1) : mélange sans carte son ni écrêtage, volume global, pan, sources externes, voix qui avancent d'un appel à l'autre, découpage en blocs sans effet, release, callback du driver sans limiteur = mix puis écrêtage (le limiteur : `test_live_limiter.py`) |
| `test_multitrack.py` | Dispatch audio multi-piste (mute, solo, volume, pan) |
| `test_mute_groups.py` | Groupes mute exclusif (AudioSampler + SoundManager) |
| `test_note_cuts.py` | Notes coupées avant un changement de son (Phase 8 étape 6c1) : CC120 d'un canal (défaut et FluidSynth), cut_all_notes (tous les moteurs une fois, kit, banque et pédale sur 16 canaux, Pitch Bend et modulation gardés, sans banque), cut_track_notes (canal courant d'une banque, préécoute une fois, note tenue au contrôleur coupée avant le changement de canal, moteur du synthé et préécoute, autres moteurs intacts, kit, mode Rack), Program Change rejoué sans coupure ; gestes : X / S / Shift+X / Shift+S (avant la bascule), pads sans coupure, propriétés de piste (canal, slot, volume sans coupure, Mute, Annuler), Ctrl+T (deux modes, même slot sans coupure), Program Change du contrôleur ; relâchement là où la note a été jouée (Phase 8 étape 6c2 : canal retenu par BankPreview, note tenue pendant la navigation des pistes arrêtée sur le canal ou le synthé de la piste précédente, fin de note enregistrée avec la note jouée, pad de batterie au canal 10) (33 tests) |
| `test_overdub_recording.py` | Overdub comme Sonar (Phase 8 étape 13b1) : add_grid_note, case = vélocité de la dernière note jouée (get_cell, grid_row), iter_grid, saisie à la main et effacement vident la case entière, doublons gardés à la sauvegarde ; toutes les frappes gardées (grille, Note Repeat, kit, synthé, note off sur la dernière, piste courante) ; métronome rétabli au retour de l'effacement (13b2 : enregistrement, Remplacement, sans métronome, métronome lancé avant, effacement hors enregistrement) (22 tests) |
| `test_pad_properties_dialog.py` | PadPropertiesDialog : valeurs initiales, callbacks, durée |
| `test_pattern.py` | Pattern : création, reset, resize, double/halve, random |
| `test_pattern_grid_api.py` | API grille de Pattern (get_cell, set_cell, iter_grid, copy_from…) au-dessus de _tape ; grid_row en un passage |
| `test_pattern_properties_bug.py` | Non-régression : Doubler/Diviser/Redimensionner gardent grille et _tape synchronisées |
| `test_pattern_properties_dialog.py` | PatternPropertiesDialog : nom, début, mesures, résolution, actions, Ctrl+P |
| `test_pattern_serialization.py` | to_dict / from_dict (round-trip) |
| `test_playback_loop.py` | Boucle de lecture : _build_measure_events (ordre de _tape à temps égal), _dispatch_event, _on_measure_end (rappel de fin de lecture) |
| `test_playback_rewind.py` | Lecture remise au début (Phase 8 étape 7e2) : _rewind_playback (arrêt, mode Song quitté, début) ; vraie fenêtre principale : après une pause, Ctrl+N, Ctrl+O (lecture en cours arrêtée), ouverture et fermeture de la fenêtre Song repartent du début ; fenêtre Song déjà ouverte : position gardée (8 tests) |
| `test_post_fader.py` | Volume Pré-Fader / Post-Fader (Phase 9 étape 13e1, tests de 13d1 et 13d3) : défaut des pistes neuves et des tests, post_fader hors bornes, ce que portent les voix ; bus_fader (neutre en Pré-Fader, courbe GM ou linéaire selon la piste, pan de piste + pan global borné, muette ou hors solo) ; sync_bus_gains (bus créés en Post-Fader, bus d'une piste en Pré-Fader au neutre, sans pilote, sans rampe), set_bus_gain sans rampe (rampe en cours abandonnée) ; volume, pan, pan global, Mute / Solo et leur remise à zéro jusqu'au bus tout de suite ; set_post_fader ; render_copy ; voix de grille (pan du pad gardé, pan global retiré), suivi en temps réel, clips audio, monitoring ; banques (CC7 / CC10 au neutre, canal partagé : la piste du bus décide) ; Pattern (aller-retour, clé absente ou abîmée, liste courte, copie), pattern figé du song ; export (même niveau qu'en Pré-Fader, pas de rampe au début, échos baissés avec le volume, bus de la session puis fermés) ; Mixer > Effets Pré-Fader, « Volume Post-Fader » jusqu'à 16b1 (piste courante, pistes sélectionnées d'après la courante, Undo et annonce aux mots de Reaper, Phase 9 étape 16c1) ; source Boucle de l'export audio (aucune boucle, fenêtres et libellés, pistes sélectionnées) (54 tests) |
| `test_preferences.py` | Préférences de l'utilisateur (Phase 8 étape 10b1) : preferences.json par-dessus data/config.json, emplacement (variable GROOVYBOXIT_PREFS, ~/.config/groovyboxit), save_preferences (clés gardées, None = défaut, .bak d'un fichier illisible, écriture par renommage, échec sans perte), clés startup / last_project / autoplay / explorer_autoplay, dossiers de l'appli et de l'utilisateur, banks/sf2 et banks/sfz (anciens dossiers tant qu'ils manquent), relocate et _relocate_rack_files ; traitements audio (Phase 9 étape 7e1) : cinq clés process_*, défauts = comportement d'avant, valeurs lues, valeurs invalides (format inconnu, raideur hors bornes ou non entière, cases non booléennes) ; nombre maximum de pistes (Phase 9 étape 15c1) : 99 par défaut, borné à 1..999, valeur invalide → défaut, pris à tout moment après save_preferences (84 tests) |
| `test_preferences_dialog.py` | Dialogue des Préférences (Phase 8 étape 10d1) : huit onglets (sept avant la Phase 9 étape 7d1), valeurs lues dans AppConfig, réglages changés (champ vidé = défaut), Ok / Annuler / Appliquer, Parcourir… et Valeurs par défaut, Ctrl+Tab / Ctrl+Shift+Tab et Gauche / Droite sur l'onglet (en boucle, autres touches laissées passer), libellé créé avant chaque champ (Orca) ; _open_preferences / _apply_preferences ; Alt+Shift+P dans la fenêtre principale, l'éditeur MIDI et la fenêtre Songs ; huit onglets depuis l'onglet Traitement (Phase 9 étape 7e1) : champs dans l'ordre, défauts, valeurs des préférences, changements, Valeurs par défaut (clés retirées), values_of, enregistré et relu ; champ « Nombre maximum de pistes » de l'onglet Général (Phase 9 étape 15c1) : bornes, valeur lue, libellé, Valeurs par défaut (clé retirée) (69 tests) |
| `test_preferences_effects.py` | Effets des Préférences (Phase 8 étapes 10f1, 10f2) : projet au démarrage (nouveau, dernier, repli), dernier projet retenu par Ctrl+O / Explorateur / Ctrl+S, dossier de départ de l'Explorateur (utilisateur, appli, ~), effet immédiat (Autoplay, limiteur, gains, dossiers, volume / pan d'un nouveau projet) ou au prochain lancement, FluidSynthEngine.set_gain, bouton « Valeurs par défaut » ; vraie fenêtre principale (44 tests) |
| `test_prefs_hardware.py` | Onglet Matériel des Préférences (Phase 8 étape 11f1) : HardwarePage sur un matériel factice (ordre des contrôles, libellés, « (Aucun) » coché quand rien d'autre ne l'est et qui décoche tout, périphérique absent gardé, sélection gardée, pilote, sortie principale = sorties cochées ou défaut, réglages changés, valeur par défaut retirée, Valeurs par défaut, Tester sans sélection / ligne non cochée / entrées en différé, focus jamais déplacé, Détecter) ; greffons ALSA, diagnostic d'une entrée (silence, bloqué, présent malgré un pic), RMS, stéréo, écoute de 3 s, nom d'un indice ; clients rtmidi retirés ; HardwareAccess (listes, Synthé FluidSynth, Détecter audio sur la même sortie, La 440 par le pilote ou directement, écoute avec réécoute ou non ; bip de confirmation descendant puis attente puis écoute, sans bip si l'entrée manque ou sans pilote, 20c1) ; ports MIDI rouverts depuis les Préférences (75 tests) |
| `test_process.py` | Paquet autonome process — traitements audio (Phase 9 étape 6c1, tests de 6b1) : chaque traitement n'importe que numpy, le paquet rien de l'appli, signature C documentée ; registre (ordre du menu, libellés, params_of en copie, défauts), descriptions de paramètres bien formées et plages du plan ; check_params (défauts, conversion, bornes incluses, hors bornes, NaN / inf, texte, paramètre inconnu, choix absent, type int, type inconnu) ; run (données jamais modifiées, float32, mono 1D et listes, formes refusées) ; gain (facteur, +3 dB / −3 dB, pas d'écrêtage), normaliser (crête visée, tous canaux, signal au-dessus de 0 dBFS, silence, vide), fondu (6 types, bornes, monotonie, milieu des courbes, Fade Out = miroir, tous canaux, longueurs 0 et 1), inverser ; ligne de commande (--list, WAV float 32 bits, mono gardé, codes de retour 0 / 1 / 2) ; traitement d'ensemble (Phase 9 étape 6g1) : fade.gains_at (égal à l'enveloppe, positions bornées), normalize.scaled (crête d'un ensemble, silence) ; raideur des fondus (Phase 9 étape 7c1) : description de curve hors dialogue, dialog_params, bornes acceptées et refusées, courbes exponentielles selon la raideur, défaut = l'ancienne courbe, process et ligne de commande --curve (100 tests) |
| `test_quantize.py` | (Phase 8 étape 13e1 : notes de grille placées comme de vraies notes, plus dans float_offsets) Quantisation : apply_quant_row, apply_quant_to_pattern, force/swing/fenêtre/direction |
| `test_quantize_notes.py` | Quantisation de toutes les notes (Phase 8 étapes 13d1-13d3) : grille, kit et synthé de la même façon (vélocité, canal, durée gardés ; contrôleurs intacts ; arrondi au pas hors de la fenêtre), « Enlever les doublons » (la dernière jouée ; autre pad, canal ou type gardés ; sans déplacement), « Quantiser la vélocité », réglages retenus (quant_kwargs, Ctrl+Q, Shift+Q, dialogue, état de l'Undo) ; QuantizeDialog (cases, liste, mode enregistrement) ; snap_position ; frappes enregistrées (position, vélocité, doublons remplacés, canal, case décochée, Note Repeat) ; dialogue Alt+Shift+Q (réglages, annonces, Undo, autre fenêtre) ; Alt+Shift+Q dans la fenêtre principale et l'éditeur MIDI (50 tests) |
| `test_rack_mode.py` | Mode Rack 16 canaux, moteur (Phase 8 étape 5c1) : `_rack_mode` du pattern (défaut, .gvp, clé absente ou non booléenne, copy_from, song figé), slot effectif (canal N → slot N, repli sur le premier slot Banque, slot vide muet sans banque, `_track_slots` intact, mode normal), lecture par canal (PATCH, KIT, cases de grille, Pitch Bend et modulation, batterie GM au canal 10, mute), note PATCH sur un kit par sa note GM (deux modes), Program Change sans pont (la piste suit son canal et son slot, ignoré sur un synthé, instrument d'une banque ou du repli, rejeu), pont gardé en mode normal, poursuite de toutes les pistes, moteurs des slots synthé des canaux joués, `render_copy`, kit du pattern (canal 10 d'abord, autres kits, canaux muets), `kit_note_of_gm` et `kit_path`, `_apply_rack_kit` (sans renommer les pads, pas de rechargement, avertissements, sons par défaut, mode normal), mode posé au changement de pattern, à l'avance du song et à l'export WAV (62 tests) |
| `test_rack_mode_ui.py` | Mode Rack 16 canaux, interface (Phase 8 étape 5e1) : case des propriétés du pattern (libellé, ordre de tabulation, valeur passée), activation et désactivation avec leur Undo, avec un redimensionnement, inchangée ; poursuite et slot courant ; libellés « Canal N → slot » (repli sur la banque, muet, canal courant, mute, mode normal inchangé) ; Ctrl+T = canal du slot (entête réécrit, Undo, même canal, mode normal) ; slot courant qui suit la piste (synthé, banque de repli, changement de piste) ; kit sans renommer les pads ; Program Change reçu (message, pas de pont, banque, enregistrement au canal de la piste, mode normal) ; propriétés de piste où le slot est le canal (vrai dialogue : libellés, canal → slot et programmes, slot → canal ; fenêtre : arguments, changement de canal sans toucher au slot de la piste, Annuler, mode normal) ; changement de pattern ; curseur clavier des listes (Phase 8 étape 5e2 : défaut de SetSelection sous GTK, select_with_cursor sans événement, hors limites et hors GTK, canal après un slot kit, mode Rack dans les deux sens, programme du canal) ; Program Change du contrôleur de bout en bout (octets MIDI → MidiManager → MidiHandler : banque du canal de la piste, Bank Select puis programme, synthé sans pont, enregistrement au canal de la piste, mode normal) ; parcourir la liste des slots sans les charger (Phase 8 étape 5e4 : kit, synthé, slot vide, Ctrl+T qui assigne et charge le slot listé, Explorateur kit / patch / banque dans un slot listé ou joué, liste et curseur gardés sur le slot listé, curseur au changement de piste) ; Undo de Ctrl+T de bout en bout (Phase 8 étape 5e5 : Undo et Redo rétablissent slot, canal et son du slot joué, même slot sans Undo, Undo d'une autre action sans recharger le kit) (61 tests) |
| `test_rename.py` | Renommage F2 : piste, pattern, song (18 tests) |
| `test_render_copy.py` | Rendu hors temps réel, Phase 8 étape 1e1 : ordonnanceur des fins de note injecté dans TrackRouter, copies des moteurs (routeur, sons, synthés, FluidSynth) indépendantes de l'écoute, événements de _tape et jeu partagés par la lecture et le rendu (30 tests) |
| `test_render_single_track.py` | Rendu en une seule piste (Phase 9 étape 18c1, tests de 18b1) : audio_export.render_tracks (mélange = somme des pistes rendues seules ; post-fader par défaut : volume et pan de chaque piste ; effets de chaque piste gardés et repliés ; pré-fader : volume et pan ignorés ; Mutes, Solos, pan et volume globaux ignorés ; les autres pistes absentes ; doublons, ordre et itérables sans effet ; refus avant tout rendu : liste vide, piste hors du pattern, dernière piste acceptée ; longueur du pattern en boucle, float 32 stéréo ; mono ; non écrêté ; routeur de l'écoute inchangé) ; render_track passe par render_tracks et reste pré-fader par défaut (22 tests) ; zone de temps (Phase 9 étape 20g1, tests de 20f1) : notes de la zone seules, résonance gardée et bornée (TAIL_MAX_S), sans repli au début, sans zone inchangé, render_track transmet la zone, mono et pré-fader |
| `test_render_single_window.py` | Rendu en une seule piste dans la fenêtre principale (Phase 9 étape 18e1, tests de 18d1) : menu (après les rendus en stems, avant les gels, sans raccourci, exécuté dans la fenêtre) ; vrai dialogue (toutes les pistes rendables, « * » devant les sources, Espace ajoute / retire, dernière source gardée avec bip, curseur gardé, destinations hors sources puis « Nouvelle piste » à la fin, refaites à chaque changement, choix gardé ou première ligne, mode, case, focus sur les sources) ; ce que reçoit le dialogue (pistes à contenu, sources de départ, pistes audio non gelées) ; nouvelle piste (après la dernière source, noms « Rendu des pistes 2, 4 » / « nom (rendu) », volume 100 / pan 0 / sans effet, clip au début, WAV float 32 nommé d'après la destination, post-fader = ce qu'on entend, mono, originales mutées ou non, sélection vidée, piste courante, annonce aux numéros d'après l'insertion, Undo avec fichier gardé, maximum des Préférences sans fichier) ; piste audio existante (contenu remplacé, nom / volume / pan / effets gardés, Undo) ; sources changées dans le dialogue ; refus (aucune source sans dialogue : vide, sortie MIDI externe ; annulé ; rendu silencieux ; ligne Master ; enregistrement) ; piste gelée source (24 tests) |
| `test_render_zone.py` | Rendu d'une zone de temps dans l'appli (Phase 9 étape 20g1, tests de 20f1, gui) : zone prise des limiteurs (aucun, les deux, gauche seul, droit seul, tout le pattern, gauche après droit), texte « de 2:1:1 à 4:1:1 » (droit exclu) ; stems de la zone (clip au début de la zone, fichier = rendu de la zone avec la résonance, note d'avant la zone absente, annonce et titre d'Undo, Ctrl+Z, zone sans note refusée, limiteurs couvrant tout le pattern) ; rendu en une seule piste de la zone et sans zone ; gel : tout le pattern, limiteurs ignorés |
| `test_render_job.py` | Rendu en tâche de fond sans interface (Phase 9 étape 20e1, tests de 20d1) : audio.render_job.RenderJob — fin normale (fil appelant et vrai fil daemon), avancement borné qui ne recule pas, annulation (RenderCancelled, dans un fil, arrivée après la fin : résultat écarté et discard appelé, erreur de discard gardée), erreur (FAILED), erreur pendant une annulation, lancement en double refusé, wait borné, module sans wx (portable C/C++) |
| `test_render_background.py` | Rendu en tâche de fond dans l'appli (Phase 9 étape 20e1, tests de 20d1, gui) : vrai RenderProgressDialog (fin normale, pourcentage qui suit la jauge, focus sur Annuler, Annuler, Échap par une vraie touche GDK, fermeture, attente de la fin du fil, erreur, aucun fil restant) ; commandes (faux dialogue synchrone de conftest) : un dialogue par commande titré par l'action, annulation à mi-rendu des stems et du gel (ni piste, ni Undo, ni fichier), erreur annoncée (fichier déjà écrit supprimé), annulation arrivée après la fin (fichiers supprimés), avancement cumulé sur les pistes ; rendu en une seule piste annulé, en erreur, annulé trop tard, abouti ; lecture arrêtée avant le rendu (voix coupées), rien à l'arrêt ; focus rendu au widget du lancement (abouti ou annulé) |
| `test_save_confirm_dialog.py` | SaveConfirmDialog : Entrée sur le bouton focus, raccourcis O/Y/N/A/C, garde-fou EndModal |
| `test_sfizz_engine.py` | Moteur SFZ (Phase 8 étape 7c1) : SfzEngine sur des .sfz et WAV fabriqués — emplacements (slots du Rack), chargement en arrière-plan et échange d'instance (échange périmé écarté), file d'événements, état des CC et du Bend rejoué, une instance par canal, hauteur, coupures (pédale comprise), gain, render_copy hors temps réel, fichier refusé, fermeture ; banque de programmes (7g1) : dossier et .bank.xml (définitions), préchargement et bascule sans chargement, instances en extinction (fin de note, pédale, coupure), abandon et libération, gain par slot ; 7i1 : notes retenues pendant un chargement, programmes factices ; 7k1 : source modifiée (source_stale) ; sautés sans libsfizz (73 tests) ; rendu hors temps réel (Phase 8 étape 17b3, correctif 17b2 : offline par défaut hors temps réel et pour render_copy, échantillons préchargés en entier, écoute inchangée, libsfizz sans les fonctions, rendu jamais muet sous charge) |
| `test_sfz_dialogs.py` | Interface du slot Synth SFZ (Phase 8 étape 7i1) : SfzSlotDialog (sources, présélection, gain borné, source ajoutée ou retrouvée, source hors de sfz_dir, ordre Tab, chemin enregistré), élément « SFZ » de l'Explorateur sur une vraie fenêtre sans moteurs (slot rempli, Undo, Annuler, inchangé, réglages gardés, message de moteur coupé, liste des slots rétablie par l'Undo), Alt+Entrée sur un SFZ (programmes, MSB / LSB grisés), note d'aperçu qui attend le chargement ; 7k1 : composition d'une banque SFZ (ajout, numéro, monter / descendre, renommer, retirer, touches, enregistrement, modification), boutons de banque du dialogue du slot, banque modifiée relue par l'Explorateur (44 tests) |
| `test_sfz_slot.py` | Slot Synth SFZ (Phase 8 étape 7e1) : type SFZ du Rack (fichier, programme GM, .gvp), routeur à deux moteurs avec un sfizz factice — fichiers des slots, sélection des canaux, notes de grille (canal 10 : 36 + pad), KIT / PATCH, Bend, CC, pédale, mixage, Program Change (canal sans changement de son), poursuite, canal partagé banque / SFZ, coupures, préécoute, mode Rack (repli sur une banque seulement), copie de rendu ; exports MIDI et WAV ; rendu de bout en bout avec le vrai sfizz ; banque de programmes (7g1) : Program Change qui choisit le programme, préchargement à la poursuite, canaux libérés, gain du slot, noms des programmes, nom de piste sans préfixe ; 7k1 : source modifiée relue à la synchronisation (57 tests) |
| `test_sfz_sources.py` | Sources de programmes SFZ (Phase 8 étape 7g1), module pur sfz_sources.py : .sfz seul, .bank.xml de Sforzando (<Key> avant <AriaBank>, <Define> sans $, programme sans fichier), fragments (inclus, #include introuvable), dossier numéroté par préfixe (à partir de 1 ou de 0, numéros libres, doublons, plus de 128), banque SFZ JSON (aller-retour, chemins relatifs, entrées invalides), nom affiché sans préfixe ; 7i1 : #include résolus depuis le fichier racine, nom « parent — dossier », liste des sources, programmes factices « (Dummy) » ; 7k1 : composition d'une banque (SfzBankDraft), chemins relatifs ou absolus, empreinte d'une source (66 tests) |
| `test_sixteen_tracks.py` | 16 pistes par pattern neuf : défauts, presets à 8 pistes gardés à 8 depuis la Phase 9 étape 15c1 (tape_v2 et curpattern, listes absentes complétées, dict de l'appelant intact), sérialisation, piste 16 (11 tests) |
| `test_song.py` | Song : création, séquence, label |
| `test_song_export_ui.py` | Interface de l'export d'un song, Phase 8 étape 2g1 : nom proposé, réglages de chaque pattern d'après son état figé et cohérence avec le pattern courant, Alt+Shift+E de la fenêtre Songs (Ok, Annuler, extension, erreur, song vide, dossier créé, compte rendu, notes de kit non converties), modifications non rangées du pattern courant, état propre à chaque pattern dans le fichier ; export audio du song, Phase 8 étape 2k1 : Alt+Shift+W de la fenêtre Songs (fichier puis paramètres, nom, fin proposée d'après la boucle du song et non gardée pour les patterns, libellé « Song + résonance », render_song et ses paramètres, annulations, song vide, pause, export déjà en cours, erreur, compte rendu, rendu réel jusqu'au fichier) ; stems d'un song (2m1) ; pistes kit d'un pattern créé sans réglage au canal 10 (2p3) ; choix « Pattern courant / Song courant » d'Alt+Shift+E et Alt+Shift+W (Phase 8 étape 4c1 : libellés, dialogue, pattern ou song, choix gardé et partagé, annulation, export en cours, song vide, de bout en bout) ; Phase 8 étape 15c1 : source Song du dialogue unique (paramètres puis fichier, song de la fenêtre Songs, song vide refusé après le dialogue, pistes sélectionnées / Mutes / Solos), choix pattern / song réservé à l'export MIDI (54 tests) |
| `test_song_segments.py` | Segments d'un song pour l'export, Phase 8 étape 2c1 : début en secondes et en noires, tempo, carte de tempo et signature par pattern, pattern répété, indices hors du store, copie figée de l'état du pattern (pistes, voix, gamme), boucle ignorée, rangement du pattern courant avant l'export (18 tests) |
| `test_song_serialization.py` | to_dict / from_dict Song (16 tests) |
| `test_sound_cache.py` | sound_cache : init, load, save_async, hash (21 tests) |
| `test_sound_device_driver.py` | SoundDeviceDriver : play, mix, polyphonie |
| `test_signature.py` | Signatures rythmiques : unités (temps du dénominateur, noire du tempo, résolution), pas par mesure, changement de signature qui garde les notes en place, sauvegarde, valeurs de note, minutage, métronome, position, décompte, import et export (3/4, 6/8, 5/4, 7/8, 2/2) |
| `test_signature_ui.py` | Interface des signatures : dialogue des propriétés (champ Tempo, signature, résolution, longueur recalculée ; tempo et signature en direct, Annuler, Undo), application au pattern (notes en place, Nouveau, Doubler), grille limitée à la mesure |
| `test_sound_manager.py` | SoundManager : load_kit, mute_groups, play_note ; Phase 8 étape 17c1 : SoundDeviceDriver seul (plus de PygameDriver), tests communs lancés par pytest |
| `test_step_duration.py` | Durée du pas indépendante de la résolution : set_bpm, load_pattern, song, métronome, Note Repeat |
| `test_synth_engine.py` | SynthEngine : chargement patch, pré-calcul, lecture |
| `test_synth_utils.py` | Utilitaires : scale_midi_notes, midi_to_note_name |
| `test_tap_tempo.py` | Tap Tempo : BPM, TAP_MIN_TAPS, timeout (20 tests) |
| `test_tape.py` | _tape (TapeEvent G/K/P) : enregistrement, sérialisation |
| `test_tempo_dialog.py` | Liste des tempos : insérer, modifier (tempo le plus récent, tous à cette valeur, tous proportionnellement), supprimer, Undo, dialogue Tempo et dialogue d'édition par le chemin de l'appli, Entrée / Espace / Suppr, lignes Tempo de Ctrl+2, filtre, Alt+Shift+T ; Tap Tempo et case Click du dialogue |
| `test_tempo_map.py` | Carte de tempo : TempoMap (pas ↔ secondes par morceaux, tempo en vigueur), changements de tempo du pattern (.gvp, copie, redimensionner, doubler, diviser), import et export de la carte, durées au tempo local, aller-retour |
| `test_tempo_playback.py` | Player sur la carte de tempo : tempo en vigueur, tempo changé à la position ou partout en proportion, position dans la fenêtre, minutage (événements, métronome, Note Repeat, décompte), tempos franchis signalés, pause, position gardée, song, ms par pas, Aller à en secondes, champ BPM, lecture chronométrée |
| `test_ripple.py` | Mode Ripple, données (Phase 9 étape 30c2, tests de 30c1) : modes (normalize, libellés, inconnu = Désactivé) ; targets (Sur une piste, Sur toutes les pistes, hors Ripple pour Ctrl+D, sélection, whole : toutes les pistes ou une seule) ; bar_round, shrunk_bars ; plan_cut (refus, pattern intact, une partie des pistes sans toucher longueur / tempos / boucle / limiteurs, toutes les pistes : pattern raccourci à la mesure entière, au moins une, tempos de la plage retirés et celui qui joue à F ramené à G, tempo de départ si G = 0, boucle et limiteurs reculés, plages vides retirées) ; apply_cut ; plan_push (toutes les pistes comme Insérer des mesures vides, une partie : allongé seulement si besoin, pile au début d'une mesure, MAX_BARS) ; plan_insert_time(grow=False) ; plages poussées par Ctrl+V ; TrackEditor.paste / paste_events(max_tracks=) ; Pattern._ripple (défaut, .gvp, absent ou inconnu, copy_from) ; collage au pas près (Phase 9 étape 30d2, tests de 30d1) : track_paste_span(offset=), TrackEditor.paste_span, paste(offset=) (écart gardé, plage seule remplacée, entêtes de banque gardés, fusion, fraction de pas, mesures du presse-papier, pattern allongé à la mesure entière, max_tracks) ; fin des événements poussés (note, CC flottant, clip poussé : fenêtre, début dans le fichier, fin pile à la mesure et erreur d'arrondi, 2e partie d'un clip coupé au point, clip_info absent, en erreur ou vide, clip fini avant le point) (115 tests) |
| `test_ripple_window.py` | Mode Ripple dans la vraie fenêtre principale et le vrai éditeur MIDI (Phase 9 étape 30d2, tests de 30d1) : dialogue à trois boutons radio (mode coché, Haut / Bas et ceux du pavé cochent, bip système aux bouts, modificateurs laissés, Ok par défaut) ; Ctrl+Shift+P (Undo, annulé, inchangé, index borné ; éditeur : sa ligne d'état) ; mode dans le libellé du menu Options (Item(text=), construction et refresh_checks, éditeur) ; Dupliquer le pattern copie le mode ; Ctrl+X / Ctrl+Suppr en Ripple (Sur une piste, Sur toutes les pistes : pattern raccourci, mesures vides de la fin), Ctrl+D hors Ripple avec toutes les pistes ; Ctrl+V en Ripple (suite poussée, première piste du presse-papier seule, toutes les pistes avec tempos et limiteurs, au-delà de la fin, à la fin, MAX_BARS refusé), Shift+V sans poussée, presse-papier des événements ; position à la fin du collage et du media, Ctrl+Z avant, Shift+Z après même après un déplacement, autres actions inchangées ; éditeur MIDI : Ctrl+X et Suppr en Ripple, refus d'un événement non sélectionné, curseur sur la suite après un collage ; Insérer un media en Ripple (longueur du media, store, piste courante non sélectionnée, rien à la fin, clip poussé qui allonge) ; Ctrl+G (champ en premier, Ok lit le champ, position annoncée) ; liste des patterns réécrite ligne à ligne (73 tests) |
| `test_time_insert.py` | Insérer des mesures vides, données (Phase 9 étape 24c1, tests de 24b1) : steps_for (Mesures, Battements selon la signature, Ticks, Secondes et Frames par la carte de tempo depuis le point, changement de tempo dans la durée, arrondis, au moins 1, unité inconnue et nombre < 1 refusés) ; plan_insert_time (refus sans rien changer, 999 mesures exactement permises, longueur en mesures entières, pistes filtrées, comptes, pattern intact) ; événements (tous les types décalés à P ou après, fraction gardée, avant P le même objet, notes raccourcies, note finie à P intacte, entête de banque gardée à 1.1.1 quand P = 0, autres pistes intactes, listes neuves et triées, case décochée, insertion à la fin) ; clips (coupés en deux fenêtres sans trou ni doublon, fichier entier ou fenêtre, carte de tempo, fini avant ou pile au point, au point, juste avant le point, sans clip_info ou en erreur, trop court) ; tempos, boucle et limiteurs selon les cases (bornes, fins absentes) ; apply_insert_time (refusé sans effet, même plan sur deux patterns, événements partagés décalés une fois, jamais raccourci) ; durées des notes en ms (Phase 9 étape 28b3, tests du correctif 28b1 / 28b2 : note_ms par type, PATCH sans durée 500 ms, grille et kit sans durée jamais raccourcis, cut_note_ms par la carte de tempo, changement de tempo, note finie pile au point, arrondi, au moins 1 ms, tempo du player, régression de l'étape 24) (103 tests) |
| `test_time_remove.py` | Couper avec / sans silence, effacer et copier une plage, données (Phase 9 étape 28c2, tests de 28c1) : range_of (aucun limiteur, un seul, gauche après droit, plage d'un pas) ; plan_remove (refus, pattern intact, pistes filtrées, numéros relatifs gardés) ; effacement (tous les types dans [G, F[, F exclue, fraction de pas, avant et après le même objet, notes d'avant raccourcies en ms, grille et kit sans durée intacts, note commencée dans la plage effacée en entier, entête de banque gardée et copiée) ; recul (suite reculée, longueur, tempos et boucle inchangés, sans suite = sans silence, dernière piste) ; clips (tête, milieu copié, reste à F ou reculé, sans trou ni doublon, carte de tempo, fini à G, commencé à F, dans la plage, fenêtre sans longueur, sans clip_info ou en erreur, fichier et gain gardés) ; apply_remove (même plan sur deux patterns) ; clipboard_parts (clés depuis la mesure de G, plage, mesures couvertes, copies) ; TrackEditor (copy et remove à la plage exacte, un seul limiteur, presse-papier gardé si rien dans la plage, sans presse-papier, plage refusée, pistes sélectionnées, clip_info et tempo, paste qui ne vide que la plage, ancien presse-papier, fusion, clip collé) ; presse-papier de l'Undo (clips, durée des notes de grille, plage, ancien format, vide) (71 tests) |
| `test_track_buses.py` | Bus des pistes dans l'appli et Note Repeat (Phase 9 étape 12e1, tests de 12d1 à 12d3) : Mixer.voice_bus (imbriqué, erreur, propre au fil), live_bus, play_on_master, métronome et bips au mix général ; routeur (Kit, synthé, clip dans le bus de leur piste, canal de banque partagé) ; EffectsMixin (seize bus, canaux, taux changé, description refusée annoncée une fois, note du canal partagé, entrée monitorée entendue une fois, Undo sans monitoring) ; Note Repeat (une note sans pad, pad comme hors Note Repeat, mode Clavier au pavé et au contrôleur, notes aiguës, coups enregistrés à leur note) ; Kit transposé au contrôleur, pas en enregistrement ni en effacement (41 tests) |
| `test_track_channels.py` | Canal MIDI par piste : défauts, migration, règle du kit, Ctrl+T et propriétés de piste (Undo) |
| `test_track_channel_follow.py` | Liste des canaux des propriétés de la piste lue par Orca (Phase 9 étape 26c1, tests de 26b2) : CHANNEL_FOLLOW_MS ; canal changé seul, programmes et aperçu suivis une fois après le délai ; délai repris en défilant ; slot hors Banque ; slot et réglages GM en mode Rack ; touches de navigation qui attendent, autres touches, modificateurs ou liste sans focus qui suivent tout de suite ; Ctrl+P ; sortie de la liste, autre réglage, EndModal ; Destroy qui arrête le suivi ; dialogue détruit ; listes hors focus en sélection seule, curseur posé au focus (27 tests) |
| `test_freeze_window.py` | Rendu et gel des pistes dans la fenêtre principale (Phase 9 étape 16g1, tests de 16f1 et de 16g1) : menu Piste > Rendu / Gel des pistes (dernier élément, six éléments sans raccourci (rendu en une seule piste : 18d1), exécutés dans la fenêtre) ; gel (piste audio jouant le clip de son rendu, fichier float 32 stéréo ou mono à la longueur du pattern, contenu mis de côté, volume gardé, libellé « [Gelée] », même son qu'avant, pistes sélectionnées, laissées : vide, sortie MIDI externe, déjà gelée, aucune piste sans Undo ni fichier, ligne Master, enregistrement et décompte, Undo avec fichier gardé) ; dégel (contenu rendu, volume du moment, fichier gardé, Ctrl+Z revient au gel, piste non gelée, sélection mêlée) ; stems (piste audio juste après chacune, noms, originales mutées, volume 100 / pan 0 / sans effet, sélection vidée, piste courante, annonce aux numéros d'après l'insertion, titre d'Undo, post-fader = le son entendu, mono, Undo, maximum des Préférences sans fichier, piste gelée, pistes vides) ; verrou (R, Shift+R, Ctrl+R, Ctrl+V, Shift+V, Ctrl+X, Ctrl+Suppr par la vraie touche, Edition > Supprimer, grille avec la case gardée, Propriétés, éditeur MIDI, 8 commandes d'effets dont Effets Pré-Fader, traitements direct et dialogue, sélection avec une piste gelée ; une autre piste libre ; Mute et volume libres, courbe GM gardée) ; projet (enregistré et relu, Enregistrer sous copie et repointe les clips mis de côté, aussi ceux d'un autre pattern) ; sélection hors du pattern ignorée ; piste gelée qui n'est pas la première de la sélection ; Couper avec / sans silence, Effacer sans presse-papier refusés, Ctrl+C permis (Phase 9 étape 28d3) (55 tests) |
| `test_gtk_spin.py` | Champs numériques dans le sens d'une liste (Phase 9 étapes 19c1 et 19f1, tests de 19b1 et 19e1) : gtk_spin.install sur de vrais GtkSpinButton, vraies touches GDK (Bas +1, Haut −1, PageDown +10, PageUp −10, Début / Fin = bornes, pavé compris), tout champ sans réglage, champ créé avant l'installation, SpinCtrlDouble, bornes, uninstall rend le sens GTK, installée une fois, sans GTK et hors wxGTK sans effet ; démarrage (src/main.py : installée avant la fenêtre principale) ; vrais dialogues (GenRowDialog : Bas, Fin, Début ; « Aller à » : Bas par son code, PageDown par GTK, texte suivi) ; vraie fenêtre principale : Bas dans le champ BPM (+1, annulable), Bas / Haut dans le Vol d'un pad |
| `test_track_freeze.py` | Gel des pistes, données et rendu (Phase 9 étape 16e1, tests de 16d1) : track_freeze (réglages d'une piste gelée, listes mises de côté et gardées, normalize : sans événements, valeurs manquantes et abîmées, Post-Fader seulement si False, événements abîmés laissés, payloads copiés ; listes, copie profonde, fichiers des clips mis de côté, repointés sans changer en place) ; Pattern (14 listes, gel : contenu mis de côté, piste audio sans effet en Effets Pré-Fader, slot et canal gardés, volume / pan / Mute / Solo / nom gardés, autres pistes intactes, listes et _tape remplacées, refus hors du pattern et déjà gelée, payloads copiés, piste audio et ses clips ; dégel : contenu rendu, mix du moment gardé, événements neufs, refus ; regel ; track_values copiées ; .gvp aller-retour, copie profonde, projet d'avant 16d1, valeurs abîmées ; pistes ajoutées et retirées ; fichiers mis de côté et repointés ; pattern figé du song) ; TrackRouter (liste, set_num_tracks, insertion, render_copy, set_track_values : coupe d'abord, canal joué, noms inconnus, hors du pattern ; recopie vers le store) ; rendu d'une piste (pré-fader : volume, pan, Mute, Solo et pan global ignorés, effets gardés et repliés ; post-fader : volume et pan, Mute et pan global ignorés ; la piste seule ; longueur du pattern en boucle ; mono ; routeur de l'écoute inchangé ; neutre aux frontières d'un song ; mono_data) ; audio_takes (noms gel / rendu, numéros par genre, WAV float 32 non écrêté) ; piste gelée qui sonne comme avant et suit son volume ; courbe de volume du type d'origine (défaut trouvé en 16e1) ; valeurs imbriquées des payloads copiées au dégel ; pistes complétées par une tape plus longue non gelées (69 tests) |
| `test_track_list_nav.py` | Navigation fluide dans la liste des pistes (Phase 9 étape 24e2, tests de 24d4) : Haut / Bas (vraies touches) — piste courante changée tout de suite, suivi (_go_to_track) après TRACK_FOLLOW_MS, une seule fois après plusieurs frappes, avec la piste d'avant le défilement, rien d'autre à l'écran pendant le défilement, Undo du mode exclusif sur la piste atteinte et aucun au retour sur la piste de départ ; suivi fait tout de suite (autre touche, Ctrl+flèche, perte du focus et EVT_KILL_FOCUS, ligne Master, fermeture), gardé pour Shift+flèche ; enregistrement (refus sans délai, ou lancé pendant l'attente : piste d'avant rendue) ; bip au bout ; liste des slots (sélection seule hors focus, curseur GTK posé à EVT_SET_FOCUS, Skip) ; Shift+Haut / Shift+Bas (libellés puis select_with_cursor, vrai curseur GTK et « * », bip au bout) (23 tests) |
| `test_track_midi_out.py` | Sortie MIDI externe des pistes (Phase 8 étape 12b1) : port de la piste (ouvert, absent, sans fournisseur), notes de grille traduites (kit → note GM, synthé → gamme, banque au canal 10 → 36 + pad), KIT / PATCH, Note Off, bornes, piste muette, son interne tu ou repli si le port manque, port débranché ; CC (canal de l'événement pour CC0 / CC32, CC globaux gardés au port), CC7 / CC10 en mixage, Pitch Bend, Program Change (la piste suit le canal), poursuite ; All Notes Off au Stop, au changement de son, au Mute, Panic ; entrée / sortie par piste dans Pattern (.gvp, anciens projets, clés invalides, redimensionnement, song figé, retour au store) ; avertissement une fois par port (boîte, démarrage) ; rendu WAV interne ; vraie fenêtre principale (46 tests) |
| `test_track_midi_ports.py` | Entrée et sortie MIDI dans les propriétés de piste (Phase 8 étape 12d1) : listes entre Slot et Canal, « Toutes les entrées » / « Interne (son du slot) », port courant sélectionné, port absent gardé, on_ports_change, sans ports ; _track_properties_dialog (ports cochés passés, synthé interne retiré, Ok garde, Annuler remet, port seul = modification, notes coupées et mixage envoyé, port absent → son interne et avertissement, sans configuration) ; filtre du jeu en direct (autres ports refusés, Note Off toujours passés, port inconnu, ports transmis par MidiInputs, _midi_port_accepted : Toutes, même port, adresse ALSA changée, piste courante) (24 tests) |
| `test_track_editor.py` | TrackEditor : sélection multi-pistes, limiteurs, clipboard |
| `test_track_effects.py` | Effets en temps réel dans l'appli (Phase 9 étape 11e1, tests de 11d1) : track_effects (défaut, normalize : valeurs abîmées, booléens stricts, effets mal formés retirés, effet inconnu gardé, copie ; listes complétées et coupées, copie profonde, heard, new_effect) ; sync_chain (depuis vide, un effet ajouté ou retiré sans rouvrir les autres, autre changement rechargé, paramètres et bypass d'un effet sans rien rouvrir, bypass de la chaîne selon Appliquer / F9, effet inconnu, paramètres refusés sans changement) ; Pattern (défaut, aller-retour JSON, copie profonde dans to_dict, ancien projet, effets abîmés, pistes ajoutées), routeur, recopie dans le pattern du store ; InputMonitor.set_chain (avant le gain, queues quand l'entrée se tait, silence sans chaîne, chaîne contournée sans effet, bloc partiel, tampon agrandi) ; EffectsMixin sur une fenêtre factice avec le vrai monitoring (Effets > Audio : Undo, annonce, nouvelle description, piste MIDI ; entendu tout de suite ; Appliquer les effets avec Undo, pistes sélectionnées ; F9 sans Undo, projet modifié, pistes sélectionnées ; chaîne entendue après F9 / Appliquer, après un Undo, autre piste = chaîne neuve, monitoring coupé, chaîne abîmée annoncée ; dialogues à venir annoncés) ; touches F9, Ctrl+F, Ctrl+Shift+F, Alt+Shift+F, Shift+F libre ; menu Effets (ordre, raccourcis, sous-menu Audio = registre, Midi en attente), raccourcis déplacés, aide F1 ; vraie fenêtre principale (gui) : ajout, F9 au clavier, Undo, duplication, enregistrement et réouverture ; dialogue « Ajouter un effet… » (Phase 9 étape 11g1, tests de 11f1) : titre, listes, libellés avant leurs champs et ordre de Tab, lettres, Ajouter (bouton, Entrée / double-clic, toujours à la fin), Supprimer (bouton, Suppr sur la liste seulement, sans modificateur, dernier effet, rien à supprimer), effet inconnu, Paramètres… (bouton, Entrée, sans effet choisi), historique (titres, états dans l'ordre), description d'origine intacte, active / bypass gardés ; fenêtre : piste courante, changements entendus tout de suite, Ok = un point d'Undo par opération avec la chaîne d'avant, singulier, chaîne finale entendue, Annuler et Ok sans changement (rien posé, chaîne rétablie), piste MIDI, Paramètres à venir, dialogue détruit même sur erreur, vrai dialogue dans la fenêtre, aide F1 ; dialogue « Paramètres des effets… » (Phase 9 étape 11i1, tests de 11h1 et 11h2) : nombres à la française, titre, listes, libellés avant leurs champs, Valeur au pas / aux bornes / au nom de chaque paramètre, liste déroulante d'un choix, événements des listes, valeur envoyée (champ, flèches, liste), Valeur en texte (arrondie au pas, virgule et moins, refusée avec bip, Entrée), Bypass de l'effet (Ctrl+B, liste « (bypass) ») et de la chaîne (F9), cases au clic, touches des actions et autres touches, Lecture et case Boucle à l'état de la boucle, sans actions, effet inconnu figé, piste sans effet, description d'origine intacte ; fenêtre (vrai UndoManager) : Ctrl+F sur la piste courante, entendu tout de suite, un seul point d'Undo avec la chaîne d'avant, Annuler (paramètres et Bypass rétablis), Ok sans changement, points d'Undo des actions sans les réglages en cours, Annuler qui défait les actions et leurs points d'Undo, lecture arrêtée même lancée avant, Ok qui garde, regroupement de mixage coupé, sans historique ; Paramètres… du dialogue d'ajout (une opération, Annuler = None, actions défaites ou gardées selon l'Annuler ou l'Ok du dialogue d'ajout, vrai dialogue), aide F1 ; avenant du menu Effets (Phase 9 étape 12j1, tests de 12i3 et 12i4) : Ctrl+F9 (tous en bypass puis tous actifs, en partie en bypass → tous, Bypass de la chaîne inchangé, nouvelle description, projet modifié sans Undo, pistes sélectionnées sans effet laissées de côté, bip sans effet, chaîne entendue), états des trois cases (six chaînes, tous les effets en bypass, piste courante), Activer / retirer sans effet (bip, rien de changé), pistes vides laissées de côté, état de la première piste qui a des effets ; cases remises par _sync_effects_chain ; vraie barre (cases ITEM_CHECK, cochées dès la construction, refresh_checks, EVT_MENU_OPEN, fenêtre où elles sont indisponibles : non cochées, sans barre) (173 tests) |
| `test_track_properties_dialog.py` | TrackPropertiesDialog : slot, volume, pan |
| `test_track_router.py` | TrackRouter : routing, mute/solo, SynthEngine cache |
| `test_track_select_dialog.py` | TrackSelectDialog : checkboxes, plage BBT (33 tests) |
| `test_transport.py` | Transport : navigate_bar, move_by_*, GotoDialog |
| `test_undo_clean_point.py` | Point propre de l'Undo : Ctrl+Z jusqu'à l'état sauvegardé, annulations, prise live, historique vidé par Ctrl+O/Ctrl+N |
| `test_undo_manager.py` | UndoManager : add, undo, redo, pop_last |
| `test_variable_tracks.py` | Nombre de pistes variable (Phase 9 étape 14e1, tests de 14d1 ; revu en 15c1 : un nombre par pattern) : Pattern (bornes : au moins 1, plus de plafond fixe ; pattern à 24 pistes chargé et aller-retour ; 99 et 120 pistes gardées ; _truncate_tracks ; pistes ajoutées en Post-Fader) ; TrackRouter (16 par défaut, set_num_tracks : défauts des pistes ajoutées, canal 16 au-delà, listes remplacées, pistes retirées coupées, même nombre sans effet ; volume, Mute, Solo, tout démuter sur 24 pistes ; render_copy avec nombre et ports MIDI ; poursuite des ports externes au-delà de 16) ; export (le pattern porte le routeur du rendu à son nombre) ; VoiceManager.get_name hors des pads ; import MIDI toujours fusionné au-delà de 16 ; éditeur MIDI : Program Change d'une piste au-delà de 16 ; vraie fenêtre : Ctrl+O à 24 et 120 pistes (rien d'ignoré, les autres patterns gardent 16), _fit_project_tracks retiré, Ctrl+N (piste courante ramenée), changement de pattern qui suit son nombre, pattern neuf non complété, pattern à 3 pistes enregistré et relu, Undo, Alt+Haut sur la piste 21, avance du song (routeur, liste des pistes, piste courante) (29 tests) |
| `test_voice_manager.py` | VoiceManager : volume, pan, mute, solo, durée, mute_group |

---

## Outils

### `tools/tests.sh`

Tests en trois niveaux (Phase 8 étape 17b1) : `-b, --basic [fichiers…]`,
`-i, --intermediate`, `-a, --advanced`, `-h, --help` (options standard
depuis Phase 8 étape 20e2 ; anciennes formes `b` / `basique`, `i` /
`intermediaire`, `a` / `avance` encore acceptées), les deux derniers en
parallèle (17c1 ; `TESTS_SERIE=1` pour la série ; nombre de processus
borné par la mémoire, 20e2 ; fenêtres supprimées après chaque test, 20e3) ; voir « Tests unitaires », Niveaux et
marques. Sans argument : l'aide. Option inconnue : l'aide, code 2. Les
options qui suivent le niveau vont à pytest. Code de sortie : celui de
pytest (0 si tout passe).

### `tools/check_changelog.py`

```
python3 tools/check_changelog.py
python3 tools/check_changelog.py --root /autre/dépôt
```

Vérifie `./changeLog` (Phase 9 étape 8) : chaque tag git d'étape
(`Phase_N_Etape_M_…`, `vX.Y_Phase_N_Etape_M_…`) a son entrée
`## Phase N étape M — …`, sans doublon ; les entrées vont de la plus
récente à la plus ancienne (entrées sans numéro d'étape, `## Phase N —
…`, après les étapes de leur phase), chacune sous le titre de sa phase
(`# Phase N — …`) et avec sa ligne de repères. Une étape sans tag peut
avoir son entrée. Tags des repères (Phase 9 étape 10) : une étape taguée
nomme son tag (`` `Phase_N_Etape_M_…` ``, l'un d'eux s'il y en a
plusieurs) ; un tag nommé existe et est celui de l'étape — l'entrée la
plus récente peut nommer un tag pas encore posé : note « tag à poser »,
code 0 ; « clôture » est refusé dans les repères. Sans aucun tag (pas de
git), rien n'est exigé des tags. Code de sortie 0 si tout va bien, 1
sinon (problèmes listés). **À chaque clôture de chantier** : ajouter
l'entrée de l'étape au `changeLog` dans le commit de clôture, ligne de
repères ``AAAA-MM-JJ · tag `Phase_N_Etape_M_…` `` sans commits (les
commits d'une étape : `git log <tag précédent>..<tag>`), puis lancer ce
script, avec `check_specs_tests.py` ; l'utilisateur pose ensuite ce tag
sur le commit de clôture.

### `tools/check_specs_tests.py`

Vérifie que `docs/SPECS.md` liste tous les fichiers `tests/test_*.py`, dans l'arborescence du projet et dans la table « Tests unitaires » (Phase 7 étape 14c1).

```
Usage:
  python3 tools/check_specs_tests.py
  python3 tools/check_specs_tests.py --root /autre/dépôt
```

- Signale les fichiers absents de l'arborescence, ceux absents de la table, et ceux cités mais qui n'existent plus
- Pour un fichier absent de la table, propose une ligne prête à coller, tirée de la première phrase de son docstring
- Code de sortie : 0 si tout est à jour, 1 sinon

### `tools/extract_gm_drums.py`

Extrait les 47 sons de batterie GM (notes 35–81) depuis un soundfont SF2 via FluidSynth, et génère le fichier kit JSON correspondant.

```
Usage:
  python3 tools/extract_gm_drums.py
  python3 tools/extract_gm_drums.py --sf2 /chemin/soundfont.sf2
  python3 tools/extract_gm_drums.py --out /répertoire/sortie
  python3 tools/extract_gm_drums.py --duration 3000
```

- SF2 par défaut : `/usr/share/sounds/sf2/FluidR3_GM.sf2`
- Génère : un WAV par note + un fichier `kit_gm.json`

### `tools/extract_instruments_sf2.py`

Exporteur général d'instruments depuis un soundfont SF2 : patches mélodiques ou batteries. Génère WAV + JSON.

### `tools/extract_organ_sf2.py`

Extraction des samples d'orgue depuis un soundfont SF2 (B3, Farfisa…). Génère le dossier patch avec `patch.json`.

### `tools/find_loop_points.py`

Détecte les points de bouclage d'un patch et met à jour `patch.json`.

```
Usage:
  python3 tools/find_loop_points.py synths/Organ_B3
  python3 tools/find_loop_points.py synths/Organ_B3 --dry-run
  python3 tools/find_loop_points.py synths/Organ_B3 --tail 0.20 --min-corr 0.95
  python3 tools/find_loop_points.py synths/Organ_B3 --json-only
```

- Analyse chaque sample via `AudioTools.find_loop_points()`
- Met à jour `loop_start` / `loop_end` dans `patch.json` par sample
- Si au moins un point trouvé, passe `"loop": true`
- `--json-only` : met à jour uniquement la clé `"loop"` sans toucher aux offsets

### `tools/bench_latency.py`

Comparaison de la latence entre PygameDriver et SoundDeviceDriver.

### `tools/diag_loop.py`

Outil de diagnostic des points de bouclage : affiche les paramètres, aligne les périodes pour les notes root.

### `tools/sfizz_probe.py`

Essai de libsfizz par ctypes, sans l'appli (Phase 8 étape 7a1) : vérifie qu'une libsfizz compilée (`docs/sfizz_build.md`) se charge et joue comme le moteur SFZ de l'appli en aura besoin.

```
Usage:
  python3 tools/sfizz_probe.py
  python3 tools/sfizz_probe.py --lib /chemin/libsfizz.so.1
  python3 tools/sfizz_probe.py --keep /dossier
```

- Fabrique des WAV synthétiques et de petits `.sfz` dans un dossier temporaire (`--keep` pour les garder)
- Vérifie : chargement et refus, opcodes inconnus, hauteur (transposition, Pitch Bend), vélocité, note off et release, délai exact dans le bloc, All Sound Off, CC64, groupes exclusifs, deux instances, coût du rendu ; informe sur le niveau et les CC 7, 10, 11
- Code de sortie : 0 si tout passe, 1 en cas d'échec, 2 si la bibliothèque est introuvable

---

## Points ouverts / Phase suivante

- **Éditeur MIDI (Phase 6)** : en cours — MidiEditorWindow opérationnel, QuantizeDialog avancée opérationnelle ; intégration cross-fenêtres et sauvegarde projets en cours de finalisation
- **Format JSON `.gvp` — unification `tape`** : `to_dict()`/`from_dict()` sérialisent encore séparément `curpattern`/`kit_tape`/`patch_tape` (rétrocompatibilité des presets existants) ; le format cible documenté plus haut (une seule liste `tape` avec `etype`) reste à implémenter dans une session dédiée
- **AudioSampler — UI groupes mute exclusif** : logique FAITE, PadPropertiesDialog à compléter
- **Slots LOOP / AUDIO / MIDI_FILE / MIDI_PORT** : types définis, non implémentés
- **Mode Chord** : voicings d'accords sur la gamme courante
- **Explorateur graphique avancé** : navigation arborescente par type, preview sonore
- **Interface édition points de bouclage** : visualisation forme d'onde, édition manuelle loop_start/loop_end
- **MIDI Clock** : synchronisation entrante/sortante
- **Multi-fenêtres supplémentaires** : Piano Roll graphique (Alt+3)

