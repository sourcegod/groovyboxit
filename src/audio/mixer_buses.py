#python3
"""
    File: src/audio/mixer_buses.py
    Bus du Mixer (Phase 9 étape 12b1, docs/DESIGN.md § Phase 9 étape 12a,
    B1, B10) : un bus par piste reçoit ce qu'elle joue, passe dans sa
    chaîne d'effets (effects.Chain), puis va à sa sortie.
    - set_bus(id, chain, output) : crée ou change un bus ; output = None
      (mix général) ou l'id d'un autre bus (bus de groupe, chantier des
      envois) ; une boucle d'envois est refusée (ValueError) ;
    - voix : Mixer.play(…, bus=id) ou set_voice_bus ; une voix dont le bus
      n'existe pas va au mix général ; « with mixer.voice_bus(id): » donne
      ce bus aux voix lancées dans le bloc par ce fil (12d1 : le routeur
      l'utilise autour des moteurs de synthé et du gestionnaire de sons,
      sans changer leurs signatures ; propre à chaque fil, donc sans mélange
      entre le séquenceur et le clavier) ; une voix lancée sans bus ni
      contexte va au bus du jeu en direct, live_bus (la piste courante,
      posée par la fenêtre : pads au pavé, contrôleur, Note Repeat,
      auditions) ; voice_bus(MASTER) : mix général quoi qu'il arrive
      (métronome) ;
    - sources par bus : add_bus_source(id, fn) — fn(buf) ajoute au tampon
      du bus (entrée monitorée…) ;
    - sources par canal MIDI : add_channel_source(fn) — fn(mix, outs), outs
      = 16 tampons (None : le canal va au mix) ; set_channel_bus(canal, id)
      dit quel bus reçoit un canal (moteurs de banque FluidSynth, sfizz) ;
    - ordre : un bus est traité après tous ceux qui lui envoient ;
    - étage de volume (Phase 9 étape 13b1, docs/DESIGN.md § Phase 9 étape
      13a F4) : set_bus_gain(id, vol, pan) — après la chaîne, gain et
      balance (pan_gains, la loi des voix), par une rampe de GAIN_RAMP_MS ;
      1 / 0 par défaut (Pré-Fader : rien n'est multiplié) ; gardé quand le
      bus change (set_bus, sources) ;
    - étage Master (Phase 9 étape 14b1, docs/DESIGN.md § Phase 9 étape 14a
      M5, M6) : set_master_chain(chain) — chaîne d'effets du mix général ;
      set_master_pan(pan) — balance du mix (pan_gains, rampe), comme le pan
      de la piste Master de Reaper ; mix → chaîne Master → balance → volume
      global (Mixer.mix) ; les voix du bus MASTER (bips, sons de test,
      métronome : play_on_master) n'y passent pas, elles sont ajoutées
      après, avec le seul volume global, comme avant.
    Tables remplacées en entier à chaque changement (lecture sans verrou
    dans le callback). Prototype Python, cible C/C++ : tampons alloués au
    premier bloc de chaque taille, aucune allocation ensuite.
    Date: Thu, 03/12/2026
    Author: Coolbrother
"""
import contextlib
import threading

import numpy as np

NUM_CHANNELS = 16
MASTER = "master"       # bus « mix général » : voice_bus(MASTER), jamais d'effets
_UNSET = object()
RAMP_MS = 10            # rampe de l'étage de volume si le Mixer n'en donne pas


def pan_gains(vol, pan):
    """(gauche, droite) d'un volume et d'un pan −100..100 : le pan atténue un
    seul côté (loi de Mixer.play, commune à set_voice_gain, 18b1 ; aussi la
    balance de l'étage de volume des bus, 13b1)."""
    pan_norm = max(-1.0, min(1.0, pan / 100.0))
    return vol * (1.0 - max(0.0, pan_norm)), vol * (1.0 + min(0.0, pan_norm))


class _Fader:
    """Étage de volume d'un bus (13b1) : gains courants, rampe en cours,
    cible posée par un autre fil (un seul tuple, lu par le callback)."""
    __slots__ = ("gain_l", "gain_r", "step_l", "step_r", "ramp", "target", "applied")

    def __init__(self):
        self.gain_l = self.gain_r = 1.0
        self.step_l = self.step_r = 0.0
        self.ramp = 0
        self.target = self.applied = (1.0, 1.0)

    def apply(self, buf, ramp_frames):
        """Gains appliqués à buf (frames, 2) ; une nouvelle cible part du
        gain courant et y va en ramp_frames échantillons."""
        target = self.target
        if target != self.applied:
            n = max(1, int(ramp_frames))
            self.step_l = (target[0] - self.gain_l) / n
            self.step_r = (target[1] - self.gain_r) / n
            self.ramp, self.applied = n, target
        frames = len(buf)
        if self.ramp > 0:
            n = min(self.ramp, frames)
            k = np.arange(1, frames + 1, dtype=np.float32)
            k[n:] = n
            buf[:, 0] *= (self.gain_l + self.step_l * k).astype(np.float32)
            buf[:, 1] *= (self.gain_r + self.step_r * k).astype(np.float32)
            self.ramp -= n
            if self.ramp:
                self.gain_l += self.step_l * n
                self.gain_r += self.step_r * n
            else:
                self.gain_l, self.gain_r = self.applied
        elif (self.gain_l, self.gain_r) != (1.0, 1.0):
            buf[:, 0] *= np.float32(self.gain_l)
            buf[:, 1] *= np.float32(self.gain_r)


def play_on_master(driver, sound, *args, **kw):
    """driver.play(sound, …) au mix général, jamais dans le bus d'une piste :
    bips d'alerte, sons de test, métronome (Phase 9 étape 12d1, essai : le
    bip « Sauvegarder le projet ? » passait par les effets de la piste
    courante). Pilote sans bus : play tel quel."""
    voice_bus = getattr(driver, "voice_bus", None)
    if voice_bus is None:
        return driver.play(sound, *args, **kw)
    with voice_bus(MASTER):
        return driver.play(sound, *args, **kw)


class _Bus:
    __slots__ = ("bus_id", "chain", "output", "sources", "buf", "fader")

    def __init__(self, bus_id, chain=None, output=None, sources=(), fader=None):
        self.bus_id, self.chain, self.output = bus_id, chain, output
        self.sources = tuple(sources)
        self.buf = np.zeros((0, 2), dtype=np.float32)
        self.fader = fader if fader is not None else _Fader()


class MixerBusesMixin:
    """Bus du Mixer ; _init_buses() dans son __init__ ; dans mix() : order =
    self._bus_order, bufs = _bus_buffers(order, frames) (tampons à zéro,
    les voix y vont), puis _mix_buses(mix, order, bufs) (sources, chaînes,
    sorties). order est pris une fois par bloc : un changement venu d'un
    autre fil compte au bloc suivant."""

    def _init_buses(self):
        self._buses = {}                    # id → _Bus
        self._bus_order = ()                # traitement : envoyeurs d'abord
        self._channel_bus = (None,) * NUM_CHANNELS
        self._channel_sources = ()
        self._voice_bus_local = threading.local()
        self.live_bus = None                # bus du jeu en direct (piste courante)
        self._master_chain = None           # chaîne Master (14b1, M5)
        self._master_fader = _Fader()       # balance du mix (14b1, M6)
        self._master_pan = 0
        self._direct_buf = np.zeros((0, 2), dtype=np.float32)   # voix du bus MASTER

    # -- étage Master (Phase 9 étape 14b1) -------------------------------------

    def set_master_chain(self, chain):
        """Chaîne d'effets du mix général (effects.Chain ou None)."""
        self._master_chain = chain

    @property
    def master_chain(self):
        return self._master_chain

    def set_master_pan(self, pan, ramp=True):
        """Pan global (−100..100) : balance du mix, après la chaîne Master,
        par une rampe de GAIN_RAMP_MS ; ramp=False : tout de suite (export)."""
        self._master_pan = max(-100, min(100, int(pan)))
        target = tuple(float(g) for g in pan_gains(1.0, self._master_pan))
        fader = self._master_fader
        if not ramp:
            fader.gain_l, fader.gain_r = target
            fader.ramp = 0
            fader.applied = target
        fader.target = target

    @property
    def master_pan(self):
        return self._master_pan

    def _master_active(self):
        """Vrai si l'étage Master change quelque chose à ce bloc."""
        f = self._master_fader
        return (self._master_chain is not None or f.ramp > 0
                or f.target != f.applied or (f.gain_l, f.gain_r) != (1.0, 1.0))

    def _direct_buffer(self, frames):
        """Tampon à zéro des voix du bus MASTER pour ce bloc."""
        if len(self._direct_buf) != frames:
            self._direct_buf = np.zeros((frames, 2), dtype=np.float32)
        else:
            self._direct_buf.fill(0.0)
        return self._direct_buf

    def _master_stage(self, mix, direct):
        """Chaîne Master puis balance sur mix ; voix du bus MASTER ajoutées
        ensuite (sans effet ni balance)."""
        chain = self._master_chain
        if chain is not None and not chain.silent():
            chain.process(mix)
        self._master_fader.apply(mix, getattr(self, "GAIN_RAMP_MS", RAMP_MS) / 1000.0
                                 * getattr(self, "_sr", 44100))
        mix += direct

    # -- bus des voix lancées par ce fil --------------------------------------

    @contextlib.contextmanager
    def voice_bus(self, bus_id):
        """Les voix lancées par ce fil dans le bloc « with » vont au bus
        bus_id (sauf bus donné à play) ; blocs imbriqués permis."""
        local = self._voice_bus_local
        old = getattr(local, "bus", _UNSET)
        local.bus = bus_id
        try:
            yield
        finally:
            if old is _UNSET:
                del local.bus
            else:
                local.bus = old

    def default_voice_bus(self):
        """Bus d'une voix lancée sans bus : celui de voice_bus pour ce fil,
        sinon le bus du jeu en direct (live_bus) ; MASTER : mix général."""
        bus = getattr(self._voice_bus_local, "bus", _UNSET)
        return self.live_bus if bus is _UNSET else bus

    # -- bus ---------------------------------------------------------------

    def set_bus(self, bus_id, chain=None, output=None):
        """Crée ou change le bus bus_id : chaîne (effects.Chain ou None),
        sortie (None = mix général, ou un autre bus). ValueError si la
        sortie ferait une boucle d'envois."""
        buses = dict(self._buses)
        old = buses.get(bus_id)
        bus = _Bus(bus_id, chain, output, old.sources if old else (),
                   old.fader if old else None)
        if old is not None:
            bus.buf = old.buf
        buses[bus_id] = bus
        order = self._order(buses)
        self._buses, self._bus_order = buses, order

    def remove_bus(self, bus_id):
        """Retire le bus (ses voix et ses sources vont au mix général)."""
        if bus_id not in self._buses:
            return
        buses = dict(self._buses)
        del buses[bus_id]
        self._buses, self._bus_order = buses, self._order(buses)

    def set_bus_gain(self, bus_id, vol, pan=0, ramp=True):
        """Volume (≥ 0, 1 = tel quel) et balance (−100..100) du bus, après sa
        chaîne (Post-Fader, 13b1) ; le mixage y va par une rampe de
        GAIN_RAMP_MS ; ramp=False : tout de suite (rendu hors temps réel,
        début d'un export, 13d1). Le bus est créé s'il n'existe pas."""
        if bus_id not in self._buses:
            self.set_bus(bus_id)
        tl, tr = pan_gains(max(0.0, float(vol)), pan)
        fader = self._buses[bus_id].fader
        target = (float(tl), float(tr))
        if not ramp:
            fader.gain_l, fader.gain_r = target
            fader.ramp = 0
            fader.applied = target
        fader.target = target

    def bus_gain(self, bus_id):
        """(gauche, droite) visés par l'étage de volume du bus ; None sans bus."""
        bus = self._buses.get(bus_id)
        return None if bus is None else bus.fader.target

    def bus_ids(self):
        return list(self._buses)

    def bus_chain(self, bus_id):
        bus = self._buses.get(bus_id)
        return None if bus is None else bus.chain

    def bus_output(self, bus_id):
        bus = self._buses.get(bus_id)
        return None if bus is None else bus.output

    @staticmethod
    def _order(buses):
        """Bus dans l'ordre de traitement : chacun après tous ceux qui lui
        envoient ; ValueError sur une boucle. Une sortie vers un bus absent
        va au mix général."""
        order, state = [], {}

        def visit(bus_id, path):
            if state.get(bus_id) == "fait":
                return
            if state.get(bus_id) == "en cours":
                raise ValueError("boucle d'envois entre les bus : %s"
                                 % " → ".join(str(b) for b in path + [bus_id]))
            state[bus_id] = "en cours"
            for other in buses.values():           # ceux qui envoient ici d'abord
                if other.output == bus_id and other.bus_id != bus_id:
                    visit(other.bus_id, path + [bus_id])
            if buses[bus_id].output == bus_id:
                raise ValueError("un bus ne peut pas s'envoyer à lui-même : %s" % bus_id)
            state[bus_id] = "fait"
            order.append(buses[bus_id])

        for bus_id in buses:
            visit(bus_id, [])
        # visit met un bus après ses envoyeurs : l'ordre est déjà le bon
        return tuple(order)

    # -- sources -----------------------------------------------------------

    def add_bus_source(self, bus_id, fn):
        """fn(buf) ajoute ses échantillons au tampon du bus ; le bus est créé
        s'il n'existe pas (sans chaîne, sortie au mix général)."""
        if bus_id not in self._buses:
            self.set_bus(bus_id)
        buses = dict(self._buses)
        bus = buses[bus_id]
        if fn in bus.sources:
            return
        new = _Bus(bus_id, bus.chain, bus.output, bus.sources + (fn,), bus.fader)
        new.buf = bus.buf
        buses[bus_id] = new
        self._buses, self._bus_order = buses, self._order(buses)

    def remove_bus_source(self, bus_id, fn):
        bus = self._buses.get(bus_id)
        if bus is None or fn not in bus.sources:
            return
        buses = dict(self._buses)
        new = _Bus(bus_id, bus.chain, bus.output, tuple(f for f in bus.sources if f != fn),
                   bus.fader)
        new.buf = bus.buf
        buses[bus_id] = new
        self._buses, self._bus_order = buses, self._order(buses)

    def add_channel_source(self, fn):
        """fn(mix, outs) : moteur à sorties par canal MIDI ; outs[c] est le
        tampon du bus du canal c, ou None (le canal va dans mix)."""
        if fn not in self._channel_sources:
            self._channel_sources = self._channel_sources + (fn,)

    def remove_channel_source(self, fn):
        self._channel_sources = tuple(f for f in self._channel_sources if f != fn)

    def set_channel_bus(self, channel, bus_id):
        """Bus qui reçoit le canal MIDI channel (0..15) des moteurs de
        banque ; None : mix général."""
        table = list(self._channel_bus)
        table[channel] = bus_id
        self._channel_bus = tuple(table)

    def channel_bus(self, channel):
        return self._channel_bus[channel]

    # -- voix --------------------------------------------------------------

    def set_voice_bus(self, voice, bus_id):
        """Bus d'une voix qui sonne (pris au bloc suivant)."""
        if voice is not None:
            voice.bus = bus_id

    # -- mélange -----------------------------------------------------------

    @staticmethod
    def _bus_buffers(order, frames):
        """Tampons des bus à zéro pour ce bloc ; {id: tampon}."""
        out = {}
        for bus in order:
            if len(bus.buf) != frames:
                bus.buf = np.zeros((frames, 2), dtype=np.float32)
            else:
                bus.buf.fill(0.0)
            out[bus.bus_id] = bus.buf
        return out

    def _mix_buses(self, mix, order, bufs):
        """Sources par bus et par canal, puis chaîne de chaque bus dans
        l'ordre, ajouté à sa sortie (bus de groupe ou mix)."""
        for bus in order:
            for fn in bus.sources:
                fn(bus.buf)
        if self._channel_sources:
            outs = [bufs.get(b) if b is not None else None for b in self._channel_bus]
            for fn in self._channel_sources:
                fn(mix, outs)
        for bus in order:
            buf = bufs.get(bus.bus_id)
            if buf is None:
                continue
            chain = bus.chain
            if chain is not None and not chain.silent():
                chain.process(buf)
            bus.fader.apply(buf, getattr(self, "GAIN_RAMP_MS", RAMP_MS) / 1000.0
                            * getattr(self, "_sr", 44100))
            target = bufs.get(bus.output) if bus.output is not None else None
            (mix if target is None else target)[:] += buf
