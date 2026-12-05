#python3
"""
    File: src/audio/audio_process.py
    Traitements audio appliqués aux clips des pistes audio (Phase 9 étape
    6d1, docs/DESIGN.md § Phase 9 étape 6a, T2-T4) — la partie sans wx :
    - portée : clips audio des pistes visées ; avec limiteurs, seulement le
      passage [a, b[ en pas (limiteur droit exclu), sinon les clips entiers ;
      pas → secondes par la carte de tempo, comme à la lecture (un clip est
      rejoué à vitesse réelle depuis son pas de départ) ; un clip à cheval
      sur un limiteur n'est traité que sur sa partie couverte ;
    - traitement : la fenêtre du clip est lue dans son fichier, le passage
      couvert passe par le paquet process (le reste est recopié tel quel),
      le résultat va dans un NOUVEAU fichier WAV float 32 bits (le fichier
      d'origine n'est jamais modifié : il peut servir à plusieurs clips) ;
      le clip pointe alors sur ce fichier, fenêtre entière (start 0, même
      longueur), même pas de départ et même gain.
    Traitement d'ensemble (essai de 6f1, décisions de l'utilisateur) : les
    parties de clips visées sont traitées comme un seul signal, les clips
    restant séparés — fondu calculé sur tout le passage (chaque clip en
    reçoit sa part), Inverser en miroir du passage (contenu
    retourné, positions retournées ; les restes d'un clip à cheval sur un
    limiteur restent en place sur l'ancien fichier). Passage : limiteurs,
    sinon du début du premier clip visé à la fin du dernier, commun à
    toutes les pistes visées. Les mêmes changements servent à la préécoute
    et à Ok. Normaliser reste clip par clip (essai de 6f1 : tous les clips
    visés au même niveau ; un seul gain, essayé, gardait leurs écarts).
    Réglages de l'onglet Traitement des Préférences (Phase 9 étape 7f1,
    docs/DESIGN.md § Phase 9 étape 7a, R1-R6), passés par Options : format
    des fichiers (float 32 bits ou 24 bits), Normaliser avec un seul gain
    pour tous les clips visés, Inverser chaque clip séparément (à sa
    place), fusion des clips avant le traitement (merge : parties de chaque
    piste mixées à leur place en un clip, gains appliqués, silence dans les
    trous ; restes des clips à cheval en place). plan() enchaîne fusion,
    contexte et traitement : Ok et la préécoute l'appellent tous deux.
    Effets gravés dans les clips (Phase 9 étape 12h1, § Phase 9 étape 12a
    B5, B6) : render_effects / effects_changes — la chaîne d'effets de la
    piste appliquée au passage du clip (gain du clip compris, comme à
    l'écoute ; le nouveau clip repart au gain 1), queue des échos ajoutée à
    la suite, jusqu'à −60 dBFS, FX_TAIL_MAX_S au plus (le clip s'allonge si
    besoin) ; clip mono rendu en stéréo.
    Date: Fri, 27/11/2026
    Author: Coolbrother
"""
import os

import numpy as np
import soundfile as sf

import effects
import process
from process import fade, normalize
from pattern import ETYPE_AUDIO, TapeEvent, clip_payload, clip_window

SUBTYPE = "FLOAT"            # fichiers traités : WAV float 32 bits (T4), par défaut
SUBTYPES = {"float": "FLOAT", "pcm24": "PCM_24"}     # Préférences (7f1, R1)


FX_TAIL_MAX_S = 5.0          # queue des échos gravée au plus (12h1, B6)
FX_TAIL_FLOOR = 10 ** (-60 / 20.0)   # −60 dBFS
FX_BLOCK      = 512


class Options:
    """Réglages de l'onglet Traitement (7f1) : merge (fusionner les clips
    avant le traitement), reverse_separately (Inverser chaque clip à sa
    place), normalize_one_gain (un seul gain pour tous les clips visés),
    file_format ("float" ou "pcm24"). Défauts : comportement d'avant."""

    __slots__ = ("merge", "reverse_separately", "normalize_one_gain", "file_format")

    def __init__(self, merge=False, reverse_separately=False, normalize_one_gain=False,
                 file_format="float"):
        self.merge = bool(merge)
        self.reverse_separately = bool(reverse_separately)
        self.normalize_one_gain = bool(normalize_one_gain)
        self.file_format = file_format if file_format in SUBTYPES else "float"

    @property
    def subtype(self):
        return SUBTYPES[self.file_format]

    def notes(self, name):
        """Modes qui changent le résultat du traitement name, à rappeler
        (R3) : « clips fusionnés », « chaque clip inversé », « un seul gain »."""
        out = []
        if self.merge:
            out.append("clips fusionnés")
        if name == "reverse" and self.reverse_separately:
            out.append("chaque clip inversé")
        if name == "normalize" and self.normalize_one_gain:
            out.append("un seul gain")
        return out


class ClipJob:
    """Un clip à traiter : piste, événement, chemin relatif et absolu du
    fichier, fenêtre (start, length) en échantillons du fichier, fréquence
    du fichier, passage traité [first, last[ en échantillons du clip."""

    __slots__ = ("track", "ev", "rel", "path", "start", "length", "samplerate",
                 "first", "last", "secs0", "_data")

    def __init__(self, track, ev, rel, path, start, length, samplerate, first, last,
                 secs0=0.0):
        self.track, self.ev, self.rel, self.path = track, ev, rel, path
        self.start, self.length, self.samplerate = start, length, samplerate
        self.first, self.last = first, last
        self.secs0 = secs0                   # départ du clip, en secondes
        self._data = None

    def whole(self):
        """Vrai si tout le clip est traité."""
        return self.first == 0 and self.last == self.length

    def read(self):
        """Fenêtre du clip (float32 (échantillons, canaux)), lue une fois
        (clip fusionné : déjà en mémoire, 7f1)."""
        if self._data is None:
            self._data, _sr = sf.read(self.path, start=self.start,
                                      stop=self.start + self.length,
                                      dtype="float32", always_2d=True)
        return self._data

    def span(self):
        """(début, fin) en secondes de la partie traitée."""
        sr = float(self.samplerate)
        return self.secs0 + self.first / sr, self.secs0 + self.last / sr


def file_info(path):
    """(échantillons, fréquence) d'un fichier audio, ou None s'il est
    introuvable ou illisible."""
    try:
        info = sf.info(path)
    except (RuntimeError, OSError):
        return None
    return int(info.frames), int(info.samplerate)


def clip_jobs(clips, secs, resolve, a=None, b=None):
    """(travaux, fichiers introuvables) pour les clips [(piste, ev)].
    secs(pas) → secondes (carte de tempo) ; resolve(relatif) → absolu ;
    a, b : passage en pas (b exclu), None = clips entiers. Un clip hors du
    passage, vide ou dont le fichier manque n'est pas retenu (les fichiers
    introuvables sont rendus, une fois chacun)."""
    jobs, missing = [], []
    span = None if a is None or b is None else (secs(a), secs(b))
    for track, ev in clips:
        rel = ev.payload.get("file", "")
        path = resolve(rel)
        info = file_info(path)
        if info is None:
            if rel not in missing:
                missing.append(rel)
            continue
        frames, sr = info
        start, length = clip_window(ev.payload)
        start = min(start, frames)
        length = frames - start if length is None else min(length, frames - start)
        if length <= 0:
            continue
        first, last = 0, length
        if span is not None:
            c0 = secs(ev.time)
            first = max(0, int(round((span[0] - c0) * sr)))
            last = min(length, int(round((span[1] - c0) * sr)))
            if last <= first:
                continue
        jobs.append(ClipJob(track, ev, rel, path, start, length, sr, first, last,
                            secs(ev.time)))
    return jobs, missing


class Context:
    """Traitement d'ensemble : passage (début, fin) en secondes,
    steps(secondes) → pas (Inverser), options (Options, 7f1), peak : crête
    de l'ensemble pour Normaliser avec un seul gain (None sinon)."""

    def __init__(self, passage, steps, options=None, peak=None):
        self.passage, self.steps = passage, steps
        self.options = options or Options()
        self.peak = peak


def passage_of(jobs, secs, a=None, b=None):
    """Passage commun en secondes : limiteurs [a, b[, sinon du début du
    premier clip visé à la fin du dernier."""
    if a is not None and b is not None:
        return secs(a), secs(b)
    spans = [j.span() for j in jobs]
    return min(s[0] for s in spans), max(s[1] for s in spans)


def context(jobs, name, secs, steps, a=None, b=None, options=None):
    """Contexte d'ensemble des travaux ; Normaliser avec un seul gain
    (options, 7f1, R6) : crête de toutes les parties visées, toutes pistes."""
    options = options or Options()
    peak = None
    if name == "normalize" and options.normalize_one_gain:
        peak = 0.0
        for j in jobs:
            part = j.read()[j.first:j.last]
            if part.size:
                peak = max(peak, float(np.max(np.abs(part))))
    return Context(passage_of(jobs, secs, a, b), steps, options, peak)


def _processed(job, name, params, ctx):
    """Partie traitée du clip (float32) ; ctx None : traitement du clip seul,
    sinon d'ensemble (fondu sur le passage ; Normaliser : clip par clip)."""
    part = job.read()[job.first:job.last]
    if ctx is not None and name == "fade":
        s0, s1 = ctx.passage
        t0 = job.span()[0]
        t = (t0 + np.arange(len(part)) / float(job.samplerate) - s0) / max(1e-9, s1 - s0)
        g = fade.gains_at(params["shape"], t, params.get("curve", fade.CURVE_K))
        return (part * g[:, None]).astype(np.float32)
    if ctx is not None and name == "normalize" and ctx.peak is not None:
        return normalize.scaled(part, ctx.peak, params["peak_db"])     # un seul gain (R6)
    return process.run(name, part, job.samplerate, params)


def render(job, name, params, ctx=None):
    """Fenêtre du clip traitée sur son passage (tableau float32
    (échantillons, canaux)) : le reste de la fenêtre recopié tel quel."""
    out = job.read().copy()
    out[job.first:job.last] = _processed(job, name, params, ctx)
    return out


def write(path, data, samplerate, subtype=SUBTYPE):
    """Écrit un fichier traité, WAV float 32 bits par défaut, ou au format
    des Préférences (subtype "PCM_24", 7f1) ; dossier créé au besoin."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    sf.write(path, data, samplerate, subtype=subtype)
    return path


def new_payload(job, rel, frames):
    """Payload du clip après traitement : nouveau fichier, fenêtre entière,
    même gain."""
    return clip_payload(rel, job.ev.payload.get("gain", 1.0), 0, frames)


class Change:
    """Effet d'un traitement sur un clip : ev reçoit payload et time ;
    extras : [(payload, time)] clips ajoutés sur la même piste (restes d'un
    clip inversé à cheval sur un limiteur, sur l'ancien fichier). kind
    (7f1, fusion) : "set" (défaut), "remove" (ev retiré de sa piste),
    "add" (ev, nouveau, posé sur sa piste avec payload et time)."""

    __slots__ = ("track", "ev", "payload", "time", "extras", "kind")

    def __init__(self, track, ev, payload, time, extras=(), kind="set"):
        self.track, self.ev, self.payload, self.time = track, ev, payload, time
        self.extras = list(extras)
        self.kind = kind


def _reverse_change(job, path_rel, ctx):
    """Inverser d'ensemble : la partie traitée, retournée, va à la place
    miroir dans le passage (nouveau fichier : la partie seule) ; les restes
    du clip gardent leur place sur l'ancien fichier."""
    rel = path_rel
    gain = job.ev.payload.get("gain", 1.0)
    s0, s1 = ctx.passage
    a, b = job.span()
    n = job.last - job.first
    extras = []
    if job.first > 0:                                 # avant le passage
        extras.append((clip_payload(job.rel, gain, job.start, job.first), job.ev.time))
    if job.last < job.length:                         # après le passage
        extras.append((clip_payload(job.rel, gain, job.start + job.last, job.length - job.last),
                       ctx.steps(b)))
    return Change(job.track, job.ev, clip_payload(rel, gain, 0, n), ctx.steps(s0 + s1 - b),
                  extras)


def process_jobs(jobs, name, params, next_file, ctx=None):
    """Traite chaque clip dans un nouveau fichier, sans toucher aux clips.
    next_file(job) → (chemin absolu, chemin relatif) du prochain fichier
    libre de la piste du clip (appelé après l'écriture du précédent : deux
    clips d'une même piste ont chacun leur fichier). ctx (Context) :
    traitement d'ensemble ; None : chaque clip seul. Paramètres vérifiés
    avant tout fichier écrit (ValueError). Retourne [Change] dans l'ordre
    des clips ; l'appelant les pose sous le verrou du pattern (apply_changes)."""
    params = process.check_params(name, params)
    subtype = ctx.options.subtype if ctx is not None else SUBTYPE
    mirror = ctx is not None and name == "reverse" and not ctx.options.reverse_separately
    done = []
    for job in jobs:
        kind = "add" if job.path is None else "set"          # clip fusionné : à poser
        if mirror:
            out = _processed(job, name, params, ctx)
            path, rel = next_file(job)
            write(path, out, job.samplerate, subtype)
            ch = _reverse_change(job, rel, ctx)
            ch.kind = kind
            done.append(ch)
            continue
        out = render(job, name, params, ctx)
        path, rel = next_file(job)
        write(path, out, job.samplerate, subtype)
        done.append(Change(job.track, job.ev, new_payload(job, rel, len(out)), job.ev.time,
                           kind=kind))
    return done


# ---------------------------------------------------------------------------
# Fusion des clips avant le traitement (7f1, R2)
# ---------------------------------------------------------------------------

def _fit(part, samplerate, rate, channels):
    """Partie rééchantillonnée à rate (interpolation linéaire) et passée à
    channels canaux (mono dupliqué)."""
    if samplerate != rate and len(part) > 1:
        n = max(1, int(round(len(part) * rate / float(samplerate))))
        x = np.linspace(0.0, len(part) - 1, n)
        part = np.column_stack([np.interp(x, np.arange(len(part)), part[:, c])
                                for c in range(part.shape[1])]).astype(np.float32)
    if part.shape[1] < channels:
        part = np.repeat(part[:, :1], channels, axis=1)
    return part


def _cut_change(job, steps):
    """Fusion : le clip d'origine perd sa partie couverte — retiré s'il est
    couvert en entier ; sinon ses restes gardent leur place sur l'ancien
    fichier (avant : l'événement raccourci ; après : un clip ajouté, ou
    l'événement déplacé s'il n'a pas de reste avant)."""
    gain = job.ev.payload.get("gain", 1.0)
    if job.whole():
        return Change(job.track, job.ev, job.ev.payload, job.ev.time, kind="remove")
    after = None
    if job.last < job.length:
        after = (clip_payload(job.rel, gain, job.start + job.last, job.length - job.last),
                 steps(job.span()[1]))
    if job.first > 0:
        return Change(job.track, job.ev, clip_payload(job.rel, gain, job.start, job.first),
                      job.ev.time, [after] if after else [])
    return Change(job.track, job.ev, after[0], after[1])


def merge(jobs, steps):
    """Fusionne les parties de clips de chaque piste (R2) : (travaux des
    clips fusionnés — un par piste, en mémoire, gain 1, événement neuf —,
    changements des clips d'origine). Chaque partie à sa place, gain du
    clip appliqué, superpositions additionnées, silence dans les trous ;
    fréquence de la première partie de la piste, stéréo si une partie
    l'est."""
    merged, cuts = [], []
    for track in dict.fromkeys(j.track for j in jobs):
        parts = [j for j in jobs if j.track == track]
        rate = parts[0].samplerate
        s0 = min(j.span()[0] for j in parts)
        s1 = max(j.span()[1] for j in parts)
        channels = max(j.read().shape[1] for j in parts)
        n = max(1, int(round((s1 - s0) * rate)))
        buf = np.zeros((n, channels), np.float32)
        for j in parts:
            part = j.read()[j.first:j.last] * np.float32(j.ev.payload.get("gain", 1.0))
            part = _fit(part, j.samplerate, rate, channels)
            at = int(round((j.span()[0] - s0) * rate))
            k = max(0, min(len(part), n - at))
            buf[at:at + k] += part[:k]
            cuts.append(_cut_change(j, steps))
        ev = TapeEvent(ETYPE_AUDIO, payload=clip_payload("", 1.0, 0, n), time=steps(s0))
        job = ClipJob(track, ev, "", None, 0, n, rate, 0, n, s0)
        job._data = buf
        merged.append(job)
    return merged, cuts


def plan(jobs, name, params, next_file, secs, steps, a=None, b=None, options=None):
    """Changements du traitement name sur les travaux, selon les options
    (Préférences, 7f1) : fusion d'abord si demandée, puis traitement
    d'ensemble. Ok (apply_changes) et la préécoute (changed_tape) les
    posent. Retourne (changements, nombre de clips traités)."""
    options = options or Options()
    cuts = []
    if options.merge:
        jobs, cuts = merge(jobs, steps)
    ctx = context(jobs, name, secs, steps, a, b, options)
    done = process_jobs(jobs, name, params, next_file, ctx)
    return cuts + done, len(done)


def apply_changes(tape, changes, make_event):
    """Pose les changements sur tape (liste des pistes, verrou tenu par
    l'appelant) : payload et temps de chaque clip, clips retirés ou posés
    (fusion, 7f1), clips ajoutés par make_event(payload, time) en fin de
    leur piste."""
    for ch in changes:
        if ch.kind == "remove":
            tape[ch.track][:] = [e for e in tape[ch.track] if e is not ch.ev]
            continue
        ch.ev.payload = ch.payload
        ch.ev.time = ch.time
        if ch.kind == "add":
            tape[ch.track].append(ch.ev)
        for payload, time in ch.extras:
            tape[ch.track].append(make_event(payload, time))


def changed_tape(tape, changes, make_event):
    """Copie de tape avec les changements, sans toucher aux événements
    (préécoute, R4) : un clip changé est remplacé par une copie
    make_event(payload, time), un clip retiré manque, les clips posés et
    ajoutés sont des copies."""
    by_ev = {id(ch.ev): ch for ch in changes if ch.kind != "add"}
    out = []
    for lst in tape:
        row = []
        for ev in lst:
            ch = by_ev.get(id(ev))
            if ch is None:
                row.append(ev)
            elif ch.kind == "set":
                row.append(make_event(ch.payload, ch.time))
        out.append(row)
    for ch in changes:
        if ch.kind == "add":
            out[ch.track].append(make_event(ch.payload, ch.time))
        for payload, time in ch.extras:
            out[ch.track].append(make_event(payload, time))
    return out


# ---------------------------------------------------------------------------
# Effets gravés dans les clips (Phase 9 étape 12h1, § 12a B5, B6)
# ---------------------------------------------------------------------------

def effect_chain(fx, samplerate):
    """Chaîne (effects.Chain stéréo) des effets entendus de la description
    fx (effets en bypass laissés de côté) ; ValueError pour des paramètres
    refusés."""
    chain = effects.Chain(samplerate, 2)
    chain.load([e for e in fx["effects"] if not e["bypass"]])
    return chain


def render_effects(job, fx):
    """Fenêtre du clip, gain compris, avec la chaîne de fx appliquée à son
    passage [first, last[ ; la queue des échos (après last, jusqu'à
    FX_TAIL_FLOOR et FX_TAIL_MAX_S au plus, la mémoire des effets attendue
    en silence) s'ajoute à ce qui suit, au-delà de la fin si besoin. Stéréo
    float32."""
    sr = job.samplerate
    data = job.read()
    if data.shape[1] == 1:
        data = np.repeat(data, 2, axis=1)
    out = (data[:, :2] * np.float32(job.ev.payload.get("gain", 1.0))).astype(np.float32)
    chain = effect_chain(fx, sr)
    part = out[job.first:job.last]
    for s in range(0, len(part), FX_BLOCK):
        chain.process(part[s:s + FX_BLOCK])
    tail, quiet, last_loud, n = [], 0, 0, 0
    need = max(1, int(round(chain.memory() * sr)))
    while n < int(FX_TAIL_MAX_S * sr):
        block = np.zeros((FX_BLOCK, 2), np.float32)
        chain.process(block)
        tail.append(block)
        loud = np.flatnonzero(np.max(np.abs(block), axis=1) > FX_TAIL_FLOOR)
        if len(loud):
            last_loud, quiet = n + int(loud[-1]) + 1, 0
        else:
            quiet += FX_BLOCK
        n += FX_BLOCK
        if quiet >= need:
            break
    tail = np.concatenate(tail)[:last_loud] if tail else np.zeros((0, 2), np.float32)
    end = job.last + len(tail)
    if end > len(out):
        out = np.concatenate([out, np.zeros((end - len(out), 2), np.float32)])
    out[job.last:end] += tail
    return out


def effects_changes(jobs, fx_of, next_file, subtype=SUBTYPE):
    """Grave la chaîne de chaque piste (fx_of[piste]) dans ses clips, chacun
    dans un nouveau fichier (next_file comme process_jobs), au gain 1.
    Paramètres refusés : ValueError avant tout fichier écrit. Retourne
    ([Change], nombre de clips)."""
    for job in jobs:
        effect_chain(fx_of[job.track], job.samplerate)       # vérifiées d'abord
    done = []
    for job in jobs:
        out = render_effects(job, fx_of[job.track])
        path, rel = next_file(job)
        write(path, out, job.samplerate, subtype)
        done.append(Change(job.track, job.ev, clip_payload(rel, 1.0, 0, len(out)), job.ev.time))
    return done, len(done)
