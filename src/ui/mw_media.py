#python3
"""
    File: src/ui/mw_media.py
    Insérer un media (Phase 9 étape 21f1, docs/DESIGN.md § Phase 9 étape
    21a1 M1 à M12) : Insertion > « Insérer un media… » et l'élément Media de
    l'Explorateur (Alt+X) ouvrent le navigateur (paquet mediabrowser) ;
    Entrée : piste courante, bouton Insérer : nouvelles pistes après elle ;
    case « Un media par piste » ; fichiers MIDI : dialogue du tempo ;
    fichiers audio copiés en WAV dans le dossier des fichiers audios ;
    calcul dans media_insert (sans wx), appliqué au store, au pattern joué
    et au routeur ; un point d'Undo ; annonce.
    Pré-écoute (Phase 9 étape 22j1, § 22a1 P10, P14) : Preview du paquet
    mediapreview branchée sur le Mixer de l'appli (add_render_source)
    pendant que le navigateur est ouvert, gardée d'une ouverture à l'autre
    (soundfont chargée une fois), soundfont gm_soundfont ; lecture du
    pattern arrêtée à l'ouverture ; Lecture automatique, Boucler et Volume
    gardés dans preferences.json ; annonces du navigateur dans la barre
    d'état ; commandes de fichiers du navigateur.
    Refus : ligne Master, enregistrement, piste courante gelée (quand le
    media y va), nombre maximum de pistes.
    Date: Sat, 12/12/2026
    Author: Coolbrother
"""
import math
import os

import soundfile as sf
import wx

import media_insert
from audio import audio_takes
from mediabrowser import MediaBrowserDialog, listing
from midi.midi_import import read_midi_file
from ui.dialogs_media import MidiInsertDialog

ACTION = "Insertion de media"


def mp3_readable():
    """Vrai si la libsndfile installée lit le MP3 (1.1.0 et plus, Phase 9
    étape 21f2)."""
    try:
        return "MP3" in sf.available_formats()
    except Exception:
        return False


def browser_types():
    """(kinds, formats) du navigateur : sans le MP3 s'il n'est pas lu."""
    kinds, formats = listing.DEFAULT_KINDS, listing.AUDIO_FORMATS
    if not mp3_readable():
        kinds, formats = listing.without(kinds, formats, (".mp3",))
    return kinds, formats


def _quoted(name):
    return f"'{name}'"


def _tracks_text(tracks):
    """« piste 3 », « pistes 3 à 5 », « pistes 2, 5 »."""
    tracks = sorted(tracks)
    nums = [t + 1 for t in tracks]
    if len(nums) == 1:
        return f"piste {nums[0]}"
    if nums == list(range(nums[0], nums[-1] + 1)):
        return f"pistes {nums[0]} à {nums[-1]}"
    return "pistes " + ", ".join(str(n) for n in nums)


class _AudioInfo:
    """Fichier audio choisi, lu par soundfile (copié plus tard)."""

    kind = media_insert.AUDIO

    def __init__(self, path):
        info = sf.info(path)
        self.path = path
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.frames, self.samplerate = int(info.frames), int(info.samplerate)

    def media(self, file):
        return media_insert.AudioMedia(self.name, file, self.frames, self.samplerate)


def make_preview(samplerate, soundfont):
    """Preview de mediapreview (import tardif : paquet facultatif) ;
    soundfont absente : celle trouvée sur le système."""
    from mediapreview import Preview, find_soundfont
    if not soundfont or not os.path.isfile(soundfont):
        soundfont = find_soundfont()
    return Preview(samplerate=samplerate, soundfont=soundfont)


class MediaInsertMixin:

    _media_browser_factory = MediaBrowserDialog          # remplacés en test
    _midi_insert_dialog_factory = MidiInsertDialog
    _media_preview_factory = staticmethod(make_preview)
    _media_preview = None                                # gardée (22j1)

    # Derniers choix de la session (M2, M8, M12)
    _media_dir = None
    _media_separate = True
    _media_with_tempo = False

    # ------------------------------------------------------------------
    # Navigateur
    # ------------------------------------------------------------------

    def _media_refused(self):
        """Ligne Master ou enregistrement : refus annoncé (vrai)."""
        on_master = getattr(self, "_on_master_line", None)
        if on_master is not None and on_master():
            self._master_no_object()
            return True
        return self._track_count_refused(ACTION)

    def _media_start_dir(self):
        """Dernier dossier de la session, sinon celui gardé dans les
        préférences (22j1), sinon le dossier du projet."""
        project = getattr(self, "_project_path", None)
        return listing.start_dir([self._media_dir, self._cfg.media_browser_dir or None,
                                  os.path.dirname(project) if project else None])

    def _media_previewer(self):
        """Pré-écoute du navigateur, créée à la première ouverture puis
        gardée ; None sans pilote audio ou sans mediapreview (le navigateur
        marche alors sans transport)."""
        driver = getattr(self, "_audio_driver", None)
        if driver is None:
            return None
        soundfont = getattr(self, "_gm_soundfont", None)
        if self._media_preview is None:
            try:
                self._media_preview = self._media_preview_factory(driver.samplerate, soundfont)
            except Exception:                        # ImportError, numpy, soundfile…
                return None
        elif soundfont and os.path.isfile(soundfont):
            self._media_preview.soundfont = soundfont   # changée aux Préférences
        return self._media_preview

    def _media_preview_close(self):
        """Fermeture de l'appli : synthé de la pré-écoute libéré."""
        if self._media_preview is not None:
            self._media_preview.close()
            self._media_preview = None

    def _save_media_settings(self, folder, preview=None, browse=None):
        """Dossier du navigateur, réglages de la pré-écoute (autoplay,
        loop, volume_db ; None : sans pré-écoute) et de la liste (browse :
        tri, décroissant, libellé du type de fichiers ; 23h1) dans
        preferences.json, s'ils ont changé ; erreur d'écriture ignorée."""
        cfg = self._cfg
        values = {}
        if folder and os.path.abspath(folder) != cfg.media_browser_dir:
            values["media_browser_dir"] = os.path.abspath(folder)
        if browse is not None:
            sort, descending, filter_label = browse
            for key, value, now in (("media_sort", str(sort), cfg.media_sort),
                                    ("media_sort_descending", bool(descending),
                                     cfg.media_sort_descending),
                                    ("media_filter", str(filter_label), cfg.media_filter)):
                if value != now:
                    values[key] = value
        if preview is not None:
            autoplay, loop, volume_db = preview
            for key, value, now in (("media_autoplay", bool(autoplay), cfg.media_autoplay),
                                    ("media_loop", bool(loop), cfg.media_loop),
                                    ("media_volume_db", int(volume_db), cfg.media_volume_db)):
                if value != now:
                    values[key] = value
        if not values:
            return
        try:
            cfg.save_preferences(values)
        except OSError:
            pass

    def _insert_media_dialog(self, before=None):
        """Insertion > Insérer un media…, Explorateur > Media : navigateur,
        puis insertion. Retourne les pistes touchées ([] : rien). before :
        widget qui avait le focus avant l'Explorateur (essai de 21f1 : relevé
        après lui, il n'y en avait plus, et le focus allait à la grille)."""
        before = before or wx.Window.FindFocus()
        if self._media_refused():
            return []
        kinds, formats = browser_types()
        self._stop_playback_for_render()               # P14 : pattern arrêté, position gardée
        preview, source = self._media_previewer(), None
        if preview is not None:
            preview.unload()
            source = preview.mix_into
            self._audio_driver.add_render_source(source)
        cfg = self._cfg
        settings = browse = None
        try:
            dlg = self._media_browser_factory(
                self, start=self._media_start_dir(), kinds=kinds, formats=formats,
                title="Insérer un media",
                action_label="&Insérer", option_label="&Un media par piste",
                option=self._media_separate, filter_label=cfg.media_filter or None,
                sort=cfg.media_sort, descending=cfg.media_sort_descending,
                bell=self._alert_beep, previewer=preview,
                autoplay=cfg.media_autoplay, loop=cfg.media_loop,
                volume_db=cfg.media_volume_db, announce=self._show_status)
            try:
                ok = dlg.ShowModal() == wx.ID_OK
                self._media_dir = dlg.get_dir()
                self._media_separate = bool(dlg.get_option())
                browse = (*dlg.get_sort(),                               # 23h1 ; première
                          dlg.get_filter_label() if dlg.get_filter() else "")   # ligne : ""
                entries = dlg.get_entries() if ok else []
                on_current = dlg.get_mode() == MediaBrowserDialog.ENTER
                if preview is not None:
                    settings = (dlg.get_autoplay(), dlg.get_loop(), dlg.get_volume_db())
            finally:
                dlg.Destroy()
        finally:
            if source is not None:
                self._audio_driver.remove_render_source(source)
                preview.unload()
        self._save_media_settings(self._media_dir, settings, browse)
        if not ok or not entries:
            self._show_status(f"{ACTION} annulée")
            return []
        return self._insert_media([e.path for e in entries], on_current=on_current,
                                  separate=self._media_separate, before=before)

    # ------------------------------------------------------------------
    # Insertion
    # ------------------------------------------------------------------

    def _read_media(self, paths):
        """[_AudioInfo ou MidiMedia] dans l'ordre ; None si un fichier ne se
        lit pas (annoncé)."""
        out = []
        for path in paths:
            kind = listing.kind_of(path)
            try:
                if kind == listing.MIDI:
                    m = read_midi_file(path)
                    m.path = path
                else:
                    m = _AudioInfo(path)
            except Exception as e:                       # mido, soundfile, disque
                self._alert_beep()
                self._show_status(f"{ACTION} : fichier illisible, "
                                  f"{os.path.basename(path)} ({e})")
                return None
            out.append(m)
        return out

    def _media_midi_slot(self, cur):
        """Slot des nouvelles pistes MIDI : le slot Banque du Rack s'il y en
        a un (comme l'import), sinon celui de la piste courante."""
        target = self._import_bank_slot()
        if target is not None and not target[2]:
            return target[0]
        return self._router._track_slots[cur]

    def _insert_media(self, paths, on_current=True, separate=True, before=None):
        """Insère les fichiers paths à la position courante (Entrée :
        on_current) ; retourne les pistes touchées ([] : refusé, annulé)."""
        if self._media_refused():
            return []
        items = self._read_media(paths)
        if items is None:
            return []
        midi = [m for m in items if m.kind == media_insert.MIDI]
        with_tempo = False
        if midi:
            dlg = self._midi_insert_dialog_factory(self, midi, self._media_with_tempo)
            try:
                if dlg.ShowModal() != wx.ID_OK:
                    self._show_status(f"{ACTION} annulée")
                    return []
                with_tempo = self._media_with_tempo = dlg.get_with_tempo()
            finally:
                dlg.Destroy()

        p, live = self._player, self._player._pattern
        cur = p._cur_track
        live._bpm = p.bpm                             # tempo de départ du player
        kind = self._router._track_kinds[cur]
        channel = self._router._track_channels[cur]    # 21f3 : celui du pattern joué est périmé

        def plan_for(files):
            media = [m.media(files.get(m.path, "")) if m.kind == media_insert.AUDIO else m
                     for m in items]
            return media_insert.plan_insert(live, media, p._current_offset(),
                                            on_current=on_current, current_kind=kind,
                                            current_channel=channel, separate=separate,
                                            with_tempo=with_tempo)

        self._stop_playback_for_render()               # position gardée
        plan = plan_for({})
        if plan.is_empty():
            self._alert_beep()
            self._show_status(f"{ACTION} : rien à insérer")
            return []
        if plan.current is not None and self._cur_track_frozen_refused(ACTION):
            return []
        n = len(plan.new_lanes)
        count, top = self._router.num_tracks, self._cfg.max_tracks
        if count + n > top:
            room = max(0, top - count)
            self._alert_beep()
            self._show_status(
                f"{ACTION} impossible : {n} nouvelle{'s' if n > 1 else ''} piste{'s' if n > 1 else ''}, "
                f"maximum {top} pistes, " + (f"{room} possible{'s' if room > 1 else ''}"
                                             if room else "aucune possible"))
            return []

        audio = [m for m in items if m.kind == media_insert.AUDIO]
        if audio and self._project_needs_name():
            self._show_status("Premier media audio : choisir le nom du projet")
            if not self._save_project_as():
                self._show_status(f"{ACTION} annulée : projet sans nom")
                return []
        files, copied = {}, []
        for m in audio:
            try:
                path, rel, _frames, _sr = audio_takes.import_media(m.path, self._project_path,
                                                                   self._audio_dir)
            except Exception as e:
                for done in copied:
                    try:
                        os.remove(done)
                    except OSError:
                        pass
                self._alert_beep()
                self._show_status(f"{ACTION} : copie impossible, {m.name} ({e})")
                return []
            copied.append(path)
            files[m.path] = rel
        plan = plan_for(files)

        title = self._media_title(items, plan, cur)
        self._add_undo(title)                          # store = état joué (flush)
        # Ctrl+Z ramène la position au point d'insertion (essai de 30d1 ;
        # après l'insertion, elle va à la fin du media)
        self._undo.last_entry().state["position"] = float(p._current_offset())
        # mode Ripple (Phase 9 étape 30d1, § 30a1 R10) : un media sur la
        # piste courante pousse la suite de sa longueur exacte (essai de 30d1)
        pushed = 0
        if plan.current is not None and self._ripple_on():
            pushed = self._media_ripple_push(plan, cur)
            if pushed is None:
                self._pop_last_undo()
                return []
            plan = plan_for(files)
        store = self._pattern_list[self._cur_pattern_idx]
        at = cur + 1
        added = media_insert.apply_plan(store, plan, cur, at)
        media_insert.apply_plan(live, plan, cur, at)
        midi_slot = self._media_midi_slot(cur) if any(
            lane.kind == media_insert.MIDI for lane in plan.new_lanes) else None
        for t, lane in zip(added, plan.new_lanes):
            self._router.insert_tracks(t, 1, lane.kind)
            values = {"_track_channels": lane.channel}
            if lane.volume is not None:
                values["_track_volumes"] = lane.volume
            if lane.pan is not None:
                values["_track_pans"] = lane.pan
            if lane.kind == media_insert.MIDI:
                values["_track_slots"] = midi_slot
                for pat in (store, live):
                    slots = list(pat._track_slots)
                    slots[t] = midi_slot
                    pat._track_slots = slots
            self._router.set_track_values(t, values)
        if added:
            sel = self._track_editor._sel_tracks
            self._track_editor._sel_tracks = {u + n if u >= at else u for u in sel}
            self._shift_window_tracks(lambda u: u + n if u >= at else u, at,
                                      inserted=(at, n))
        if plan.tempo_inserted:
            p.set_bpm(plan.start_bpm)
            p._set_changes(plan.tempo_changes)
            store._bpm, store._tempo_changes = p.bpm, list(live._tempo_changes)
        self._after_track_count_change(cur if plan.current is not None else added[0])
        self._update_bpm_display()
        if plan.lengthened and hasattr(self, "_refresh_pattern_listbox"):
            self._refresh_pattern_listbox()
        if getattr(self, "_midi_editor_window", None) is not None:
            self._midi_editor_window.refresh()
        touched = ([cur] if plan.current is not None else []) + added
        report = self._media_report(title, plan)
        if pushed:
            report += f" ; Ripple, suite poussée de {pushed} tick{'s' if pushed > 1 else ''}"
        # Position à la fin du media, comme Reaper (essai de Phase 9 étape
        # 30d1) : plusieurs medias à la suite sans se replacer ; au pas
        # suivant la fin, pour que le suivant ne chevauche pas ; fin coupée au
        # maximum de mesures : la fin du pattern
        end = min(math.ceil(plan.end - 1e-9), live._num_bars * live._num_steps)
        if end > 0:
            p._go_to_offset(float(end))
            self._undo.last_entry().state["position_after"] = float(end)   # Shift+Z
            report += f" ; position {p.position_str().split(' / ')[0]}"
        self._show_status(report)
        reader_refocus = getattr(self, "_reader_refocus", None)
        if reader_refocus:
            reader_refocus(self, before)
        return touched

    # ------------------------------------------------------------------
    # Titre et annonce
    # ------------------------------------------------------------------

    def _media_ripple_push(self, plan, cur):
        """Poussée de la suite avant un media en Ripple (R10) : pistes du
        mode (Sur une piste : la courante), de la longueur exacte du media
        (essai de 30d1 ; avant : arrondie à la mesure), sur le store et le
        pattern joué ; None si refusée (annoncée), sinon les ticks poussés
        (0 : rien à pousser, à la fin du pattern ou au-delà)."""
        live = self._player._pattern
        pos = int(self._player._current_offset())
        if pos >= live._num_bars * live._num_steps:
            return 0
        steps = max(1, math.ceil(plan.end - pos))
        tracks, whole = self._ripple_targets()
        if cur not in tracks:
            tracks = sorted(set(tracks) | {cur})
        if self._frozen_refused(tracks, ACTION):
            return None
        done = self._ripple_push(pos, steps, tracks, whole, ACTION, self._show_status,
                                 store=True)
        return None if done is None else steps

    def _media_title(self, items, plan, cur):
        what = _quoted(os.path.basename(items[0].path)) if len(items) == 1 else \
            f"{len(items)} medias"
        tracks = ([cur] if plan.current is not None else []) + \
            list(range(cur + 1, cur + 1 + len(plan.new_lanes)))
        return f"Insertion de {what} : {_tracks_text(tracks)}"

    def _media_report(self, title, plan):
        msg = f"{title}, à {self._tempo_pos_str(self._player._current_offset())}"
        details = []
        if plan.tempo_inserted:
            details.append("tempo du fichier inséré")
        if plan.lengthened:
            details.append(f"pattern allongé à {plan.num_bars} mesures")
        if plan.cut:
            lost = plan.lost_events                    # accord : 21f3
            details.append(f"fin coupée à {plan.num_bars} mesures"
                           + (f", {lost} événement{'s' if lost > 1 else ''} "
                              f"perdu{'s' if lost > 1 else ''}" if lost else ""))
        if plan.moved_notes:
            n = plan.moved_notes
            details.append(f"{n} note{'s' if n > 1 else ''} déplacée{'s' if n > 1 else ''} au pas")
        for num, den in dict.fromkeys(plan.signatures):
            details.append(f"signature {num}/{den} du fichier ignorée")
        if plan.mix_ignored:
            details.append("volume et pan du fichier ignorés")
        return msg + (" ; " + " ; ".join(details) if details else "")
