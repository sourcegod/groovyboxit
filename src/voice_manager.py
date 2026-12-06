class Voice:
    def __init__(self):
        self.name        = ""
        self.volume      = 100   # 0-100
        self.velocity    = 100   # 0-127 (réservé MIDI / sounddevice)
        self.pan         = 0     # -100 (gauche) … 0 (centre) … +100 (droite)
        self.mute        = False
        self.solo        = False
        self.duration_ms = 500   # durée de note en ms (0 = fin du WAV)
        self.mute_group  = 0     # groupe mute exclusif (0 = aucun)


class VoiceManager:
    def __init__(self, num_pads=16):
        self._num_pads = num_pads
        self._voices   = [Voice() for _ in range(num_pads)]

    # ------------------------------------------------------------------
    # Lecture d'état

    def is_audible(self, pad_idx):
        """True si le pad doit produire du son (solo/mute pris en compte)."""
        v = self._voices[pad_idx]
        if v.mute:
            return False
        if any(vx.solo for vx in self._voices):
            return v.solo
        return True

    def get_volume_factor(self, pad_idx):
        """Facteur de volume 0.0–1.0."""
        return self._voices[pad_idx].volume / 100.0

    def get_name(self, pad_idx):
        """Nom du pad ; "" hors des pads (repli du nom des pistes au-delà de
        la 16e, Phase 9 étape 14d1)."""
        if not 0 <= pad_idx < len(self._voices):
            return ""
        return self._voices[pad_idx].name

    def get_pan(self, pad_idx):
        return self._voices[pad_idx].pan

    def get_velocity(self, pad_idx):
        return self._voices[pad_idx].velocity

    def get_duration_ms(self, pad_idx):
        return self._voices[pad_idx].duration_ms

    def get_mute_group(self, pad_idx):
        return self._voices[pad_idx].mute_group

    def get_voice(self, pad_idx):
        return self._voices[pad_idx]

    # ------------------------------------------------------------------
    # Setters avec validation

    def set_name(self, pad_idx, value):
        self._voices[pad_idx].name = str(value)

    def set_volume(self, pad_idx, value):
        self._voices[pad_idx].volume = max(0, min(100, int(value)))

    def set_velocity(self, pad_idx, value):
        self._voices[pad_idx].velocity = max(0, min(127, int(value)))

    def set_duration_ms(self, pad_idx, value):
        self._voices[pad_idx].duration_ms = max(0, int(value))

    def set_mute_group(self, pad_idx, value):
        self._voices[pad_idx].mute_group = max(0, int(value))

    def set_pan(self, pad_idx, value):
        self._voices[pad_idx].pan = max(-100, min(100, int(value)))

    def set_mute(self, pad_idx, value):
        self._voices[pad_idx].mute = bool(value)

    def set_solo(self, pad_idx, value):
        self._voices[pad_idx].solo = bool(value)

    def toggle_mute(self, pad_idx):
        self._voices[pad_idx].mute = not self._voices[pad_idx].mute
        return self._voices[pad_idx].mute

    def toggle_solo(self, pad_idx):
        self._voices[pad_idx].solo = not self._voices[pad_idx].solo
        return self._voices[pad_idx].solo

    # ------------------------------------------------------------------
    # Utilitaires

    def reset(self):
        for v in self._voices:
            v.name        = ""
            v.volume      = 100
            v.velocity    = 100
            v.pan         = 0
            v.mute        = False
            v.solo        = False
            v.duration_ms = 500
            v.mute_group  = 0

    def reset_pad(self, pad_idx):
        v = self._voices[pad_idx]
        v.name        = ""
        v.volume      = 100
        v.velocity    = 100
        v.pan         = 0
        v.mute        = False
        v.solo        = False
        v.duration_ms = 500
        v.mute_group  = 0

    def set_mute_all(self, value):
        for v in self._voices:
            v.mute = bool(value)

    def set_solo_all(self, value):
        for v in self._voices:
            v.solo = bool(value)

    def any_solo(self):
        return any(v.solo for v in self._voices)

    def any_mute(self):
        return any(v.mute for v in self._voices)

    def solo_pads(self):
        return [i for i, v in enumerate(self._voices) if v.solo]

    def muted_pads(self):
        return [i for i, v in enumerate(self._voices) if v.mute]

    def to_list(self):
        return [
            {"name": v.name, "volume": v.volume, "pan": v.pan,
             "mute": v.mute, "solo": v.solo, "duration_ms": v.duration_ms,
             "mute_group": v.mute_group}
            for v in self._voices
        ]

    def from_list(self, data):
        for i, d in enumerate(data):
            if i >= self._num_pads:
                break
            v = self._voices[i]
            v.name        = str(d.get("name", ""))
            v.volume      = max(0,    min(100, int(d.get("volume", 100))))
            v.pan         = max(-100, min(100, int(d.get("pan",    0))))
            v.mute        = bool(d.get("mute",  False))
            v.solo        = bool(d.get("solo",  False))
            v.duration_ms = max(0, int(d.get("duration_ms", 500)))
            v.mute_group  = max(0, int(d.get("mute_group", 0)))
