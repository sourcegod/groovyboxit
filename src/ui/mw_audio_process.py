#python3
"""
    File: src/ui/mw_audio_process.py
    Mixin MainWindow — menu Traitement > Audio (Phase 9 étape 6d1,
    docs/DESIGN.md § Phase 9 étape 6a, T2, T3, T7) :
    - portée : pistes sélectionnées, sinon la piste courante ; pistes MIDI
      ignorées ; avec les deux limiteurs, seulement le passage entre eux
      (limiteur droit exclu) ; sans, les clips entiers ;
    - aucun clip audio dans la portée : bip d'alerte et « Aucun clip audio
      à traiter » ;
    - un traitement = un point d'Undo (« Traitement : +3 dB ») ; chaque
      clip pointe sur un nouveau fichier (prise suivante de sa piste, WAV
      float 32 bits) ; Ctrl+Z remet l'ancien fichier dans chaque clip ;
    - éléments directs (sans « … ») : +3 dB, −3 dB, Inverser ; compte rendu
      dans la barre d'état (« +3 dB : 2 clips traités »).
    La logique sans wx est dans audio/audio_process.py.
    Date: Fri, 27/11/2026
    Author: Coolbrother
"""
from process import gain
from audio import audio_process, audio_takes
from pattern import TRACK_AUDIO

# Éléments directs du menu : libellé → (traitement, paramètres)
DIRECT = {
    "+3 dB":    ("gain", gain.PRESETS["+3 dB"]),
    "−3 dB":    ("gain", gain.PRESETS["−3 dB"]),
    "Inverser": ("reverse", {}),
}


def clips_text(n):
    return f"{n} clip traité" if n == 1 else f"{n} clips traités"


class AudioProcessMixin:

    def _audio_process_tracks(self):
        """Pistes audio visées : sélectionnées, sinon la courante (T2). Type
        de piste lu dans le routeur, qui fait foi en direct (6d2) : celui du
        pattern n'est recopié qu'à l'enregistrement du pattern."""
        kinds = self._router._track_kinds
        tracks = self._track_editor.get_effective_tracks(self._player._cur_track)
        return [t for t in tracks if 0 <= t < len(kinds) and kinds[t] == TRACK_AUDIO]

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

    def _audio_process(self, name, params, title):
        """Applique le traitement name aux clips de la portée ; title :
        libellé annoncé et titre de l'Undo. Retourne le nombre de clips
        traités (0 : rien n'a changé)."""
        if getattr(self, "_audio_rec", None) is not None:
            self._alert_beep()
            self._show_status(f"{title} : impossible pendant une prise audio")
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
            done = audio_process.process_jobs(jobs, name, params, next_file)
        except (ValueError, RuntimeError, OSError) as e:        # paramètres, disque
            self._alert_beep()
            self._show_status(f"ERREUR {title} : {e}")
            return 0
        self._add_undo(f"Traitement : {title}")
        pat = self._player._pattern
        with pat._lock:
            for ev, payload in done:
                ev.payload = payload
        self._player._wakeup.set()
        self._update_title()
        self._refresh_track_list()
        msg = f"{title} : {clips_text(len(done))}"
        if missing:
            msg += f" ; {len(missing)} fichier(s) introuvable(s)"
        self._show_status(msg)
        return len(done)

    def _menu_audio_direct(self, label):
        """Élément direct du menu Traitement > Audio (+3 dB, −3 dB, Inverser)."""
        name, params = DIRECT[label]
        return self._audio_process(name, params, label)

    @staticmethod
    def audio_process_label(name):
        return process.label_of(name)
