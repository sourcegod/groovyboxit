#python3
"""
    File: src/ui/mw_audio_process.py
    Mixin MainWindow — menu Traitement > Audio (Phase 9 étapes 6d1 et 6f1,
    docs/DESIGN.md § Phase 9 étape 6a, T2, T3, T5-T7) :
    - portée : pistes sélectionnées, sinon la piste courante ; pistes MIDI
      ignorées ; avec les deux limiteurs, seulement le passage entre eux
      (limiteur droit exclu) ; sans, les clips entiers ;
    - aucun clip audio dans la portée : bip d'alerte et « Aucun clip audio
      à traiter » ;
    - un traitement = un point d'Undo (« Traitement : +3 dB ») ; chaque
      clip pointe sur un nouveau fichier (prise suivante de sa piste, WAV
      float 32 bits) ; Ctrl+Z remet l'ancien fichier dans chaque clip ;
    - éléments directs (sans « … ») : +3 dB, −3 dB, Inverser ; compte rendu
      dans la barre d'état (« +3 dB : 2 clips traités ») ;
    - dialogues (6f1) : Gain…, Normaliser… (Shift+N), Fondu / Enveloppe… ;
      derniers réglages gardés pendant la session ; préécoute (AudioPreview) ;
    - traitement d'ensemble (essai de 6f1) : les parties de clips visées
      traitées comme un seul signal, clips gardés séparés (voir
      audio/audio_process.py) ;
    - réglages de l'onglet Traitement des Préférences (7f1) : fusion des
      clips, Inverser séparé, Normaliser avec un seul gain, format des
      fichiers, raideur des fondus ; lus au moment de traiter ou de
      préécouter, rappelés dans le compte rendu et le champ Préécoute.
    La logique sans wx est dans audio/audio_process.py et
    audio/audio_preview.py.
    Date: Fri, 27/11/2026
    Author: Coolbrother
"""
import os
import tempfile

import numpy as np
import wx

import process
from process import fade, gain
from audio import audio_export, audio_process, audio_preview, audio_takes
from loop_manager import LoopManager
from pattern import ETYPE_AUDIO, TRACK_AUDIO, TapeEvent

# Éléments directs du menu : libellé → (traitement, paramètres)
DIRECT = {
    "+3 dB":    ("gain", gain.PRESETS["+3 dB"]),
    "−3 dB":    ("gain", gain.PRESETS["−3 dB"]),
    "Inverser": ("reverse", {}),
}

# Stems de la préécoute (T6)
OTHERS, ORIGINAL, RESULT = "others", "original", "result"


def clips_text(n):
    return f"{n} clip traité" if n == 1 else f"{n} clips traités"


def _num(v):
    return f"{v:.1f}".replace(".", ",")


def process_title(name, params):
    """Libellé annoncé et titre d'Undo d'un traitement à dialogue :
    « Gain +3,0 dB », « Normaliser −0,1 dBFS », « Fade Out exponentiel »."""
    if name == "gain":
        db = params["db"]
        return f"Gain {'+' if db >= 0 else '−'}{_num(abs(db))} dB"
    if name == "normalize":
        peak = params["peak_db"]
        return f"Normaliser {'−' if peak < 0 else ''}{_num(abs(peak))} dBFS"
    if name == "fade":
        return dict(fade.SHAPES)[params["shape"]]
    return process.label_of(name)


class AudioPreview:
    """Préécoute d'un dialogue de traitement (T6) : la boucle du pattern,
    ou le passage traité (voir window), rendu par
    audio_export.render_pattern en trois stems de même début — les autres
    pistes, les pistes visées d'origine, les pistes visées dont les clips
    sont remplacés par leur résultat (fichiers temporaires) — joués
    ensemble par la sortie principale (StemPlayer, source de rendu du
    pilote). Bypass, Mute et Solo des pistes visées = gains des stems, en
    direct ; un réglage du traitement est pris au Ctrl+P suivant. Les deux
    premiers stems sont gardés pour la durée du dialogue (le pattern ne
    change pas pendant un dialogue modal)."""

    def __init__(self, win, name):
        self.win, self.name = win, name
        self.player = None
        self.states = (False, False, False)        # bypass, muettes, solo
        self._tmp = None
        self._cache = {}
        self._count = 0

    @property
    def playing(self):
        return self.player is not None and not self.player.finished

    def _driver(self):
        return self.win._audio_driver

    def gains(self):
        bypass, mute, solo = self.states
        target = 0.0 if mute else 1.0
        return {OTHERS: 0.0 if solo else 1.0,
                ORIGINAL: target if bypass else 0.0,
                RESULT: 0.0 if bypass else target}

    def set_states(self, bypass, mute, solo):
        self.states = (bool(bypass), bool(mute), bool(solo))
        if self.player is not None:
            for k, g in self.gains().items():
                if k in self.player.stems:
                    self.player.set_gain(k, g)

    def toggle(self, params):
        """Ctrl+P : arrête la préécoute, ou la lance ; message de l'état."""
        if self.playing:
            self.stop()
            return "arrêtée"
        self.stop()
        try:
            return self.start(params)
        except Exception as e:             # fichier illisible, rendu : annoncé, rien ne joue
            self.stop()
            self.win._alert_beep()
            return f"erreur : {e}"

    def _restart(self, params):
        """Préécoute relancée si elle jouait (fenêtre ou mix changés) ;
        message, ou "" si elle ne jouait pas."""
        if not self.playing:
            return ""
        self.stop()
        try:
            return self.start(params)
        except Exception as e:
            self.stop()
            self.win._alert_beep()
            return f"erreur : {e}"

    @property
    def looping(self):
        """Boucle du pattern (case « Boucle du pattern », avenant 11h2)."""
        return bool(self.win._player._pattern._looping)

    def toggle_loop(self, params):
        """Ctrl+L du dialogue (essai de 6f1) : boucle du pattern On / Off,
        comme L dans la fenêtre principale (avec Undo) ; préécoute relancée
        sur la nouvelle fenêtre si elle jouait."""
        self.win._key_manager.toggle_loop()
        msg = f"Boucle : {'On' if self.win._player._pattern._looping else 'Off'}"
        again = self._restart(params)
        return f"{msg} ; {again}" if again else msg

    def reset_mute_solo(self, params):
        """F5 du dialogue (essai de 6f1) : tous les Mutes / Solos du pattern
        retirés, comme F5 dans la fenêtre principale (avec Undo) ; stems
        recalculés, préécoute relancée si elle jouait."""
        self.win._reset_mute_solo()
        self._cache = {}
        again = self._restart(params)
        msg = "Mute et Solo des pistes réinitialisés"
        return f"{msg} ; {again}" if again else msg

    def window(self, jobs):
        """((début, fin) en pas, en boucle ?) de la préécoute. Comme la
        lecture (essai de 6f1) : pattern en boucle → sa boucle (points de
        boucle, fin exclue, sinon tout le pattern), répétée jusqu'au Ctrl+P
        suivant (le nombre de répétitions n'est pas suivi) ; sinon le passage
        traité (limiteurs, sinon du début du premier clip visé à la fin du
        dernier), joué une fois."""
        pat = self.win._player._pattern
        if pat._looping:
            lw = LoopManager().compute_window(pat)
            return (lw.lp_start, lw.lp_end + 1), True
        a, b = self.win._audio_process_range()
        if a is not None:
            return (a, b), False
        tm = self.win._player.tempo_map()
        start = min(j.ev.time for j in jobs)
        end = max(tm.steps(tm.secs(j.ev.time) + j.length / float(j.samplerate)) for j in jobs)
        return (start, end), False

    def _tmpdir(self):
        if self._tmp is None:
            self._tmp = tempfile.TemporaryDirectory(prefix="groovybox_preecoute_")
        return self._tmp.name

    def _result_tape(self, jobs, params):
        """Bande du pattern avec les changements que ferait Ok (mêmes calculs :
        _audio_process_plan, Préférences comprises, 7f1), sur des fichiers
        temporaires (chemins absolus) ; le pattern n'est pas touché."""
        self._count += 1
        names = iter(range(1 << 30))

        def next_file(job):
            path = os.path.join(self._tmpdir(), f"p{self._count}_{next(names)}.wav")
            return path, path
        changes, _n = self.win._audio_process_plan(jobs, self.name, params, next_file)
        pat = self.win._player._pattern
        with pat._lock:
            return audio_process.changed_tape(
                pat._tape, changes, lambda p, t: TapeEvent(ETYPE_AUDIO, payload=p, time=t))

    def _length(self, window):
        """Longueur du passage en échantillons du pilote."""
        tm = self.win._player.tempo_map()
        secs = tm.secs(window[1]) - tm.secs(window[0])
        return max(1, int(round(secs * self._driver().samplerate)))

    def _render(self, window, tracks, tape=None):
        """Stem des pistes tracks sur le passage, coupé ou complété à sa
        longueur exacte (lecture en boucle, essai de 6f1)."""
        w = self.win
        p = w._player
        n = self._length(window)
        if not tracks:
            return np.zeros((n, 2), np.float32)
        res = audio_export.render_pattern(
            p._pattern, p.tempo_map(), w._router, p.voice_manager,
            end=audio_export.END_CUT, master_pan=p.pan, master_volume=1.0,
            samplerate=self._driver().samplerate, window=window, tracks=set(tracks),
            tape=tape, clips_under_way=True)
        data = res.data[:n]
        if len(data) < n:
            data = np.concatenate([data, np.zeros((n - len(data), 2), np.float32)])
        return data

    def start(self, params):
        """Rend les stems et lance la préécoute ; message de l'état, ou None
        (aucun clip : bip et barre d'état, comme le traitement)."""
        w = self.win
        jobs, _missing = w._audio_process_jobs()
        if not jobs:
            w._alert_beep()
            return "aucun clip audio à traiter"
        params = process.check_params(self.name, params)
        targets = w._audio_process_tracks()
        window, loop = self.window(jobs)
        others = [t for t in range(len(w._player._pattern._tape)) if t not in targets]
        if w._player.playing:
            w._player.stop_pattern()
        key = (window, tuple(targets))
        with wx.BusyCursor():
            if key not in self._cache:
                self._cache = {key: (self._render(window, others),
                                     self._render(window, targets))}
            other_data, original = self._cache[key]
            result = self._render(window, targets, self._result_tape(jobs, params))
        stems = {OTHERS: other_data, ORIGINAL: original, RESULT: result}
        self.player = audio_preview.StemPlayer(stems, self._driver().samplerate, self.gains(),
                                               loop=loop)
        self._driver().add_render_source(self.player)
        secs = self.player.length / float(self.player.samplerate)
        notes = w._audio_process_options().notes(self.name)        # rappel du mode (R3)
        return (f"{'en boucle' if loop else 'en cours'}, {_num(secs)} s, "
                f"{process_title(self.name, params)}"
                + (f" ({', '.join(notes)})" if notes else ""))

    def poll(self):
        """Appelé régulièrement : faux une fois la préécoute finie (arrêtée)."""
        if self.player is not None and self.player.finished:
            self.stop()
        return self.player is not None

    def stop(self):
        if self.player is not None:
            self._driver().remove_render_source(self.player)
            self.player = None

    def close(self):
        self.stop()
        self._cache = {}
        if self._tmp is not None:
            self._tmp.cleanup()
            self._tmp = None


class AudioProcessMixin:

    def _audio_process_tracks(self):
        """Pistes audio visées : sélectionnées, sinon la courante (T2). Type
        de piste lu dans le routeur, qui fait foi en direct (6d2) : celui du
        pattern n'est recopié qu'à l'enregistrement du pattern."""
        kinds = self._router._track_kinds
        tracks = self._track_editor.get_effective_tracks(self._player._cur_track)
        return [t for t in tracks if 0 <= t < len(kinds) and kinds[t] == TRACK_AUDIO]

    def _process_frozen_refused(self, title):
        """Piste gelée visée (Phase 9 étape 16f1, § 16a G11) : son clip est
        son rendu, on ne le traite pas ; bip, annonce, vrai."""
        refused = getattr(self, "_frozen_refused", None)
        tracks = self._track_editor.get_effective_tracks(self._player._cur_track)
        return refused is not None and refused(tracks, title)

    def _audio_process_range(self):
        """(a, b) en pas, limiteur droit exclu ; (None, None) sans les deux
        limiteurs."""
        te = self._track_editor
        if te._lim_left is None or te._lim_right is None:
            return None, None
        return te._lim_left, te._lim_right + 1

    def _audio_process_jobs(self):
        """(travaux, fichiers introuvables) de la portée courante."""
        pat = self._player._pattern
        tracks = self._audio_process_tracks()
        with pat._lock:
            clips = [c for t in tracks for c in pat.audio_clips(t)]
        a, b = self._audio_process_range()
        tm = self._player.tempo_map()
        return audio_process.clip_jobs(
            clips, tm.secs, lambda rel: audio_takes.resolve(self._project_path, rel), a, b)

    def _audio_process_options(self):
        """Réglages de l'onglet Traitement des Préférences (7f1), lus au moment
        du traitement ou du Ctrl+P ; sans configuration : comportement d'avant."""
        cfg = getattr(self, "_cfg", None)
        if cfg is None:
            return audio_process.Options()
        return audio_process.Options(cfg.process_merge_clips, cfg.process_reverse_separately,
                                     cfg.process_normalize_one_gain, cfg.process_file_format)

    def _audio_process_params(self, name, params):
        """Paramètres du traitement complétés par les Préférences : raideur
        des fondus (curve, absente du dialogue, 7f1) si elle n'est pas donnée."""
        params = dict(params or {})
        cfg = getattr(self, "_cfg", None)
        if name == "fade" and cfg is not None:
            params.setdefault("curve", float(cfg.process_fade_curve))
        return params

    def _audio_process_plan(self, jobs, name, params, next_file):
        """(changements, nombre de clips traités) du traitement name sur les
        travaux : Préférences, passage (limiteurs), carte de tempo ; commun
        à Ok et à la préécoute (R4)."""
        tm = self._player.tempo_map()
        a, b = self._audio_process_range()
        return audio_process.plan(jobs, name, self._audio_process_params(name, params),
                                  next_file, tm.secs, tm.steps, a, b,
                                  self._audio_process_options())

    def _audio_process(self, name, params, title):
        """Applique le traitement name aux clips de la portée ; title :
        libellé annoncé et titre de l'Undo. Retourne le nombre de clips
        traités (0 : rien n'a changé)."""
        if getattr(self, "_audio_rec", None) is not None:
            self._alert_beep()
            self._show_status(f"{title} : impossible pendant une prise audio")
            return 0
        if self._process_frozen_refused(title):
            return 0
        jobs, missing = self._audio_process_jobs()
        if not jobs:
            self._alert_beep()
            msg = "Aucun clip audio à traiter"
            if missing:
                msg += f" ({len(missing)} fichier(s) introuvable(s))"
            self._show_status(msg)
            return 0
        pidx = self._cur_pattern_idx

        def next_file(job):
            return audio_takes.next_take(self._project_path, pidx, job.track, self._audio_dir)
        try:
            done, count = self._audio_process_plan(jobs, name, params, next_file)
        except (ValueError, RuntimeError, OSError) as e:        # paramètres, disque
            self._alert_beep()
            self._show_status(f"ERREUR {title} : {e}")
            return 0
        self._add_undo(f"Traitement : {title}")
        pat = self._player._pattern
        with pat._lock:
            audio_process.apply_changes(
                pat._tape, done, lambda p, t: TapeEvent(ETYPE_AUDIO, payload=p, time=t))
        self._player._wakeup.set()
        self._update_title()
        self._refresh_track_list()
        msg = f"{title} : {clips_text(count)}"
        notes = self._audio_process_options().notes(name)            # rappel du mode (R3)
        if notes:
            msg += f" ({', '.join(notes)})"
        if missing:
            msg += f" ; {len(missing)} fichier(s) introuvable(s)"
        self._show_status(msg)
        return count

    def _menu_audio_direct(self, label):
        """Élément direct du menu Traitement > Audio (+3 dB, −3 dB, Inverser)."""
        name, params = DIRECT[label]
        return self._audio_process(name, params, label)

    # ------------------------------------------------------------------
    # Dialogues (6f1)
    # ------------------------------------------------------------------

    _audio_dialog_factory = None          # remplacé en test

    def _audio_process_last(self):
        """Derniers réglages de chaque dialogue, pour la session."""
        if not hasattr(self, "_audio_params_last"):
            self._audio_params_last = {}
        return self._audio_params_last

    def _menu_audio_dialog(self, name):
        """Gain…, Normaliser…, Fondu / Enveloppe… : dialogue du traitement ;
        Ok applique (T5). Aucun clip dans la portée : bip et annonce, sans
        ouvrir le dialogue. Retourne le nombre de clips traités."""
        if getattr(self, "_audio_rec", None) is not None:
            self._alert_beep()
            self._show_status(f"{process.label_of(name)} : impossible pendant une prise audio")
            return 0
        if self._process_frozen_refused(process.label_of(name)):
            return 0
        jobs, missing = self._audio_process_jobs()
        if not jobs:
            self._alert_beep()
            msg = "Aucun clip audio à traiter"
            if missing:
                msg += f" ({len(missing)} fichier(s) introuvable(s))"
            self._show_status(msg)
            return 0
        from ui.dialogs_audio_process import AudioProcessDialog
        factory = self._audio_dialog_factory or AudioProcessDialog
        last = self._audio_process_last()
        preview = AudioPreview(self, name)
        revert = getattr(self, "_fx_actions_revert", None)
        mark = self._fx_actions_mark() if revert is not None else None
        dlg = factory(self, name, last.get(name), preview)
        try:
            ok = dlg.ShowModal() == wx.ID_OK
            params = dlg.get_params()
        finally:
            preview.close()
            dlg.Destroy()
        if not ok:
            if revert is not None:          # boucle et F5 du dialogue défaits (11h2)
                revert(mark)
            self._show_status(f"{process.label_of(name)} : annulé")
            return 0
        last[name] = params
        return self._audio_process(name, params, process_title(name, params))
