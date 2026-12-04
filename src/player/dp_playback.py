import time

from metronome import Metronome
from pattern import Pattern, ETYPE_KIT, ETYPE_PATCH
from player import tape_events as te


class PlaybackLoopMixin:
    """DrumPlayer — boucle de lecture (_run_thread) et marqueurs internes d'événements."""

    NR_EVENT         = -100  # marqueur interne pour les événements Note Repeat dans la liste
    # Marqueurs des événements de _tape : player/tape_events.py, partagé avec
    # le rendu de l'export WAV (Phase 8 étape 1d1)
    GRID_EVENT       = te.GRID_EVENT
    AUDIO_TAPE_EVENT = te.AUDIO_TAPE_EVENT   # clip audio (Phase 8 étape 14d1)
    KIT_TAPE_EVENT   = te.KIT_TAPE_EVENT
    PATCH_TAPE_EVENT = te.PATCH_TAPE_EVENT
    BEND_TAPE_EVENT  = te.BEND_TAPE_EVENT
    # MOD_TAPE_EVENT (-5) supprimé en Phase 7 étape 5h : CC#1 rejoué via
    # CC_TAPE_EVENT (_tape), qui délègue déjà à on_mod_tape (TrackRouter.on_cc_tape).
    CC_TAPE_EVENT    = te.CC_TAPE_EVENT
    PGM_TAPE_EVENT   = te.PGM_TAPE_EVENT
    TEMPO_EVENT      = -9   # changement de tempo franchi (carte de tempo, Phase 7 étape 19d3)
    AUDIO_WRAP_LEAD  = 0.3  # passage d'une prise en boucle posé avant le retour (14g2)

    def _run_thread(self):
        # Position de reprise, appliquée dès que la fenêtre est connue (19d1)
        pending = self._resume_offset
        self._resume_offset = None
        measure_start = time.perf_counter()
        # Nouveau passage après une fin de mesure normale (Phase 8 étape 18b1,
        # essai) : rien n'en est écarté même si le fil arrive en retard — sous
        # la charge du fil principal (GIL rendu toutes les 5 ms), le retour de
        # boucle perdait les notes de son début (pas 0 joué 2 fois sur 11).
        fresh_pass = False

        while (self.playing or self.clicking or self._note_repeat_active) \
                and not self.stop_event.is_set():
            self._wakeup.clear()
            if self._resync_offset is not None:       # tempo changé en lecture (19d1)
                pending, self._resync_offset = self._resync_offset, None
            num_steps = self._pattern._num_steps
            # Pendant le count-in, on boucle par mesure unitaire (1 bar)
            # pour déclencher l'enregistrement exactement après 1 mesure musicale.
            if self._count_in > 0:
                lp_start    = 0
                lp_end      = num_steps - 1
                total_steps = num_steps
                loop_bars   = 1
                self._cur_lp_start   = 0
                self._cur_loop_steps = 0
            else:
                win = self._lm.compute_window(self._pattern)
                lp_start, lp_end       = win.lp_start, win.lp_end
                total_steps, loop_bars = win.total_steps, win.loop_bars
                self._cur_lp_start   = win.cur_lp_start
                self._cur_loop_steps = win.cur_loop_steps
            # Durée de la fenêtre par la carte de tempo (Phase 7 étape 19d1)
            to_sec       = self._measure_clock(lp_start)
            measure_secs = to_sec(total_steps)
            now = time.perf_counter()
            if pending is not None:
                # Hors de la fenêtre : ramenée dedans modulo sa longueur, comme
                # l'ancien calcul linéaire ; dedans : position exacte
                if not lp_start <= pending < lp_start + total_steps:
                    pending = lp_start + pending % total_steps
                measure_start = now - to_sec(pending - lp_start)
                pending = None

            # Avancer measure_start si la mesure précédente est terminée
            passes = 0
            while measure_start + measure_secs <= now:
                measure_start += measure_secs
                passes += 1
            if passes > 1:
                fresh_pass = False          # plus d'un passage de retard : au présent
            self._measure_start = measure_start
            elapsed = now - measure_start
            if (self._audio_take is not None and self._audio_take["anchor"] is None
                    and self.playing and self.recording and self._count_in == 0):
                self._set_audio_anchor(measure_start, lp_start, now)   # prise audio (14f1)

            events = self._build_measure_events(lp_start, lp_end, total_steps,
                                                loop_bars, 0.0 if fresh_pass else elapsed)
            fresh_pass = False

            for t_sec, track_or_type, evt_data, velocity in events:
                if self.stop_event.is_set():
                    return
                if self._wakeup.is_set():
                    break   # état changé → reconstruire les événements
                target = measure_start + t_sec
                while not self.stop_event.is_set() and not self._wakeup.is_set():
                    remaining = target - time.perf_counter()
                    if remaining <= 0:
                        break
                    time.sleep(min(remaining, 0.005))
                if self.stop_event.is_set():
                    return
                if self._wakeup.is_set():
                    break
                self._dispatch_event(track_or_type, evt_data, velocity, t_sec)
            else:
                counting = self._count_in > 0     # fin de décompte : reprise au milieu
                measure_start = self._on_measure_end(measure_start, measure_secs, lp_start)
                fresh_pass = (not counting and not self._wakeup.is_set()
                              and not self.stop_event.is_set() and self._resume_offset is None)

    #--------------------------------------------------------------------------

    def _build_measure_events(self, lp_start, lp_end, total_steps, loop_bars, elapsed):
        """Événements restant à jouer dans la mesure courante, triés par temps
        (t_sec, marqueur, données, vélocité) : tape, métronome, Note Repeat."""
        # Construire les événements restants dans cette mesure
        # (on exclut ceux déjà passés avec une petite tolérance)
        events = []
        to_sec = self._measure_clock(lp_start)          # 19d1
        if self.playing:
            # Snapshot atomique sous verrou — immunise contre les modifications
            # concurrentes (record_*, erase_*) pendant l'itération.
            with self._pattern._lock:
                tape_snap = [list(track_list) for track_list in self._pattern._tape]
            events.extend(te.tape_events(tape_snap, lp_start, lp_end, to_sec,
                                         min_sec=elapsed - 0.002))
            if self._count_in == 0:          # clips déjà commencés (14d1)
                events.extend(te.audio_clips_under_way(tape_snap, lp_start, lp_end,
                                                       to_sec, elapsed))
                if self._clip_duration_cb is not None:   # reprise après Mute / Solo / F5
                    events.extend(te.audio_clip_resyncs(
                        tape_snap, lp_start, lp_end, to_sec, elapsed,
                        to_sec(total_steps), self._clip_duration_cb))
                if self._pattern._looping:               # boucle qui déborde (6g2)
                    events = self._clips_until_loop_end(events, to_sec(total_steps))
            # Tempos franchis, pour l'affichage du champ BPM en lecture (§ 19d2
            # R2) : début de la fenêtre (retour de boucle) et chaque changement
            tm = self.tempo_map()
            if not tm.is_constant and self._count_in == 0:
                marks = [(lp_start, tm.bpm_at(lp_start))] + \
                        [(at, b) for at, b in tm.changes if lp_start < at < lp_end + 1]
                for at, b in marks:
                    t_sec = to_sec(at - lp_start)
                    if t_sec > elapsed - 0.002:
                        events.append((t_sec, self.TEMPO_EVENT, b, 0))
        events.extend(self._metro.build_events(
            loop_bars, self._pattern._num_steps, self._pattern._num_beats,
            to_sec, elapsed))
        if self._note_repeat_active:
            denom    = Pattern.QUANT_STEPS[self._nr_quant_idx]
            nr_step  = 0.0
            interval = self._pattern.note_steps(denom)    # valeur de note 1/denom, en pas (20b1, S6)
            while nr_step < total_steps:
                t_sec = to_sec(nr_step)
                if t_sec > elapsed - 0.002:
                    events.append((t_sec, self.NR_EVENT, 0, 100))
                nr_step += interval
        # Tri stable sur (temps, marqueur) seulement (§ 18d2) : te.sort_events
        return te.sort_events(events)

    #--------------------------------------------------------------------------

    def _clips_until_loop_end(self, events, window_secs):
        """Pattern en boucle (Phase 9 étape 6g2, essai de l'utilisateur) :
        chaque clip audio reçoit sa durée jouable jusqu'à la fin de la
        fenêtre (until, en secondes depuis le début du clip) ; un clip qui
        dépasse la fin de la boucle s'arrête au retour, au lieu de sonner
        par-dessus le passage suivant (comme dans la préécoute). Le routeur
        borne la voix à l'échantillon près : couper au retour par ce fil
        dépendrait de son horloge."""
        out = []
        for t_sec, kind, data, vel in events:
            if kind == self.AUDIO_TAPE_EVENT:
                clip_start = t_sec - data[4]          # temps de l'événement − décalage
                data = tuple(data) + (window_secs - clip_start,)
            out.append((t_sec, kind, data, vel))
        return out

    def _measure_clock(self, lp_start):
        """Fonction pas relatifs → secondes depuis le début de la fenêtre
        (Phase 7 étape 19d1, § 19a1 T4). Pendant le décompte : un pas dure
        ce qu'il dure au tempo de la position de reprise."""
        tm = self.tempo_map()
        if self._count_in > 0:
            sec = tm.secs_between(0, 1) if tm.is_constant else \
                  60.0 / (tm.bpm_at(self._count_in_resume_offset or 0.0) * tm.steps_per_beat)
            return lambda steps: steps * sec
        base = tm.secs(lp_start)
        return lambda steps: tm.secs(lp_start + steps) - base

    def _count_in_offset_secs(self):
        """Secondes entre le début de la fenêtre et la position de reprise
        après le décompte (19d1)."""
        lp_start = self._lm.compute_window(self._pattern).lp_start
        return self.tempo_map().secs_between(lp_start, self._count_in_resume_offset or 0.0)

    def _dispatch_event(self, track_or_type, evt_data, velocity, t_sec):
        """Joue (ou efface, en mode Erase) un événement de la mesure selon son marqueur."""
        if track_or_type == self.GRID_EVENT:
            t_idx, pad_idx, dur_override = evt_data
            if t_idx == self._cur_track \
                    and (pad_idx in self._erase_active_pads or self.replace_recording):
                # Erase, ou Remplacer : effacée SANS être jouée — la piste se
                # tait dans la plage remplacée (Phase 8 étape 16b1, essai :
                # on entendait l'ancienne note au premier passage)
                self._clear_offset(pad_idx, self._t_to_offset(t_sec))
            elif self.voice_manager.is_audible(pad_idx):
                # Volume, pan et durée : règles partagées avec le rendu (1d1)
                vol, pan, dur = te.grid_hit(self.voice_manager, pad_idx, velocity,
                                            dur_override, self.pan)
                if self._on_track_play_cb:
                    self._on_track_play_cb(t_idx, pad_idx, vol, pan, dur)
                else:
                    self.sound_man.play_sound(pad_idx, vol, pan)
        elif track_or_type == self.KIT_TAPE_EVENT:
            t_idx, midi_note, dur = evt_data
            if t_idx == self._cur_track and (self.replace_recording or (
                    self.erasing and midi_note in self._erase_active_midi_notes)):
                # Remplacer : note KIT de la piste effacée sans être jouée (16b1, essai)
                self._erase_tape_event(t_idx, midi_note, t_sec, ETYPE_KIT)
            elif self._on_kit_tape_cb:
                self._on_kit_tape_cb(t_idx, midi_note, velocity, dur)
            else:
                self.sound_man.play_note(midi_note, velocity / 127.0)
        elif track_or_type == self.PATCH_TAPE_EVENT:
            # Plus de bend par note (Phase 7 étape 7f1) : un ETYPE_BEND
            # au même temps est rejoué avant (BEND_TAPE_EVENT=-4 trié
            # avant PATCH_TAPE_EVENT=-3 par events.sort()).
            t_idx, midi_note, dur = evt_data
            if t_idx == self._cur_track and (self.replace_recording or (
                    self.erasing and midi_note in self._erase_active_midi_notes)):
                # Remplacer : note PATCH de la piste effacée sans être jouée (16b1, essai)
                self._erase_tape_event(t_idx, midi_note, t_sec, ETYPE_PATCH)
            elif self._on_patch_tape_cb:
                self._on_patch_tape_cb(t_idx, midi_note, velocity, dur)
        elif track_or_type == self.BEND_TAPE_EVENT:
            t_idx, bend_val = evt_data
            if self._on_bend_tape_cb:
                self._on_bend_tape_cb(t_idx, bend_val)
        elif track_or_type == self.CC_TAPE_EVENT:
            t_idx, cc_num, value, channel = evt_data
            if self._on_cc_tape_cb:
                self._on_cc_tape_cb(t_idx, cc_num, value, channel)
        elif track_or_type == self.PGM_TAPE_EVENT:
            t_idx, program, channel = evt_data
            if self._on_program_change_tape_cb:
                self._on_program_change_tape_cb(t_idx, program, channel)
        elif track_or_type == self.AUDIO_TAPE_EVENT:
            if self._on_audio_clip_cb:
                self._on_audio_clip_cb(*evt_data)
        elif track_or_type == self.NR_EVENT:
            pad = self._nr_get_pad() if self._nr_get_pad else self.last_played_pad
            play_cb, record_cb = self._nr_play_cb, self._nr_record_cb
            if play_cb and record_cb:                  # une note, mode Clavier (12d3)
                play_cb(pad)
                if self.recording:
                    record_cb()
            elif pad is not None and self.voice_manager.is_audible(pad):
                if self._nr_play_cb:
                    self._nr_play_cb(pad)
                else:
                    self.sound_man.play_sound(
                        pad,
                        self.voice_manager.get_volume_factor(pad),
                        self._mix_pan(self.voice_manager.get_pan(pad)),
                    )
                if self.recording:
                    self._record_nr_hit(pad, self._t_to_offset(t_sec))
        elif track_or_type == self.TEMPO_EVENT:
            if self._on_tempo_cb:
                self._on_tempo_cb(evt_data)
        elif track_or_type == Metronome.METRO_EVENT:
            self.sound_man.play_metronome(evt_data)

    #--------------------------------------------------------------------------

    def _on_measure_end(self, measure_start, measure_secs, lp_start):
        """Fin de mesure : pré-armement du count-in, attente de la fin de mesure,
        puis count-in, compteur de boucle, enchaînement du song ou pause en fin
        de pattern. Retourne le measure_start de la mesure suivante."""
        # Pré-armer l'enregistrement sur le DERNIER bar de count-in
        # (avant l'attente) pour capturer les frappes anticipées sur
        # le premier temps : l'utilisateur réagit au dernier click
        # (~150-300 ms avant la fin de mesure) donc recording doit
        # être True AVANT que la mesure se termine.
        was_last_count_in  = (self._count_in == 1)
        next_measure_start = measure_start + measure_secs
        if was_last_count_in:
            self.playing   = True
            self.recording = self._count_in_record    # décompte de lecture : pas de Rec (16b1, essai)
            self._count_in_click_done()                # clic pendant l'enregistrement (16b1)
            offset_secs    = self._count_in_offset_secs()
            self._measure_start = next_measure_start - offset_secs
            if self._on_count_in_done_cb:
                self._on_count_in_done_cb()

        # Prise audio en boucle (Phase 8 étape 14g2) : le passage qui finit est
        # annoncé AUDIO_WRAP_LEAD s avant le retour, pour être joué dès le suivant
        take = self._audio_take
        wrap_cb = self._on_audio_wrap_cb if (
            take is not None and take["anchor"] is not None and take["anchor"][3] is not None
            and self.recording and self._count_in == 0 and self._pattern._looping) else None

        # Tous les événements joués → attendre la fin de mesure
        while not self.stop_event.is_set() and not self._wakeup.is_set():
            remaining = next_measure_start - time.perf_counter()
            if wrap_cb is not None and remaining <= self.AUDIO_WRAP_LEAD:
                wrap_cb(next_measure_start)
                wrap_cb = None
            if remaining <= 0:
                break
            time.sleep(min(remaining, 0.010))
        if self._count_in > 0 and not self._wakeup.is_set() and not self.stop_event.is_set():
            self._count_in -= 1
            if self._count_in == 0:
                offset_secs = self._count_in_offset_secs()
                self._count_in_resume_offset = None
                if was_last_count_in:
                    measure_start = next_measure_start - offset_secs
                else:
                    self.playing   = True
                    self.recording = self._count_in_record   # 16b1, essai
                    self._count_in_click_done()        # 16b1
                    measure_start  = time.perf_counter() - offset_secs
                    if self._on_count_in_done_cb:
                        self._on_count_in_done_cb()
        elif not self._wakeup.is_set() and not self.stop_event.is_set():
            self._mpc_pass_done()              # Mode MPC : Overdub après le 1er passage (16d1)
            # Décrémenter le compteur de boucle si actif (loop_count > 0)
            if self._lm.remaining > 0 and self.playing:
                if self._lm.on_measure_end():
                    self._resume_offset = float(lp_start)
                    self.playing = False
                    self._play_stopped()               # 18d3, § 18d2 P2
                    if self._song_mode:
                        self._song_mode = False
                        if self._on_song_advance_cb:
                            self._on_song_advance_cb(-1)
            elif not self._pattern._looping and self.playing:
                if (self._song_mode and self._pattern_list_ref
                        and self._song_pos + 1 < len(self._song_sequence)):
                    self._song_pos += 1
                    next_idx = self._song_sequence[self._song_pos]
                    next_pat = self._pattern_list_ref[next_idx]
                    self._pattern.copy_from(next_pat)
                    self._pattern._looping = False
                    # Recalcul même à BPM égal : _num_steps peut changer
                    self.bpm = self._pattern._bpm = next_pat._bpm
                    self._update_step_duration()
                    self._compute_offsets()
                    measure_start = next_measure_start
                    if self._on_song_advance_cb:
                        self._on_song_advance_cb(next_idx)
                else:
                    if self._song_mode and self._song_looping and self._pattern_list_ref:
                        # Boucle : repart du 1er pattern sans interruption
                        self._song_pos = 0
                        first_idx = self._song_sequence[0]
                        first_pat = self._pattern_list_ref[first_idx]
                        self._pattern.copy_from(first_pat)
                        self._pattern._looping = False
                        self.bpm = self._pattern._bpm = first_pat._bpm
                        self._update_step_duration()
                        self._compute_offsets()
                        measure_start = next_measure_start
                        if self._on_song_advance_cb:
                            self._on_song_advance_cb(first_idx)
                    elif self._extend_for_audio_take():
                        # Prise audio sans boucle (14f1, R3) : une mesure de
                        # plus, la fenêtre garde son début → la lecture continue
                        pass
                    else:
                        # Pause à la fin (dernier tick) plutôt qu'arrêt complet :
                        # _resume_offset conserve la position → navigate_bar fonctionne.
                        total_steps = self._pattern._num_bars * self._pattern._num_steps
                        self._resume_offset = float(total_steps - 1)
                        self.playing = False
                        self._play_stopped()           # 18d3, § 18d2 P2
                        if self._song_mode:
                            self._song_mode = False
                            if self._on_song_advance_cb:
                                self._on_song_advance_cb(-1)
        return measure_start
