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
    Date: Fri, 27/11/2026
    Author: Coolbrother
"""
import os

import numpy as np
import soundfile as sf

import process
from process import fade
from pattern import clip_payload, clip_window

SUBTYPE = "FLOAT"            # fichiers traités : WAV float 32 bits (T4)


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
        """Fenêtre du clip (float32 (échantillons, canaux)), lue une fois."""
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
    steps(secondes) → pas (Inverser)."""

    def __init__(self, passage, steps):
        self.passage, self.steps = passage, steps


def passage_of(jobs, secs, a=None, b=None):
    """Passage commun en secondes : limiteurs [a, b[, sinon du début du
    premier clip visé à la fin du dernier."""
    if a is not None and b is not None:
        return secs(a), secs(b)
    spans = [j.span() for j in jobs]
    return min(s[0] for s in spans), max(s[1] for s in spans)


def context(jobs, name, secs, steps, a=None, b=None):
    """Contexte d'ensemble des travaux (name : pour un traitement futur qui
    demanderait une mesure de l'ensemble)."""
    return Context(passage_of(jobs, secs, a, b), steps)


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
    return process.run(name, part, job.samplerate, params)


def render(job, name, params, ctx=None):
    """Fenêtre du clip traitée sur son passage (tableau float32
    (échantillons, canaux)) : le reste de la fenêtre recopié tel quel."""
    out = job.read().copy()
    out[job.first:job.last] = _processed(job, name, params, ctx)
    return out


def write(path, data, samplerate):
    """Écrit un fichier traité en WAV float 32 bits (dossier créé au besoin)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    sf.write(path, data, samplerate, subtype=SUBTYPE)
    return path


def new_payload(job, rel, frames):
    """Payload du clip après traitement : nouveau fichier, fenêtre entière,
    même gain."""
    return clip_payload(rel, job.ev.payload.get("gain", 1.0), 0, frames)


class Change:
    """Effet d'un traitement sur un clip : ev reçoit payload et time ;
    extras : [(payload, time)] clips ajoutés sur la même piste (restes d'un
    clip inversé à cheval sur un limiteur, sur l'ancien fichier)."""

    __slots__ = ("track", "ev", "payload", "time", "extras")

    def __init__(self, track, ev, payload, time, extras=()):
        self.track, self.ev, self.payload, self.time = track, ev, payload, time
        self.extras = list(extras)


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
    done = []
    for job in jobs:
        if ctx is not None and name == "reverse":
            out = _processed(job, name, params, ctx)
            path, rel = next_file(job)
            write(path, out, job.samplerate)
            done.append(_reverse_change(job, rel, ctx))
            continue
        out = render(job, name, params, ctx)
        path, rel = next_file(job)
        write(path, out, job.samplerate)
        done.append(Change(job.track, job.ev, new_payload(job, rel, len(out)), job.ev.time))
    return done


def apply_changes(tape, changes, make_event):
    """Pose les changements sur tape (liste des pistes, verrou tenu par
    l'appelant) : payload et temps de chaque clip, clips ajoutés par
    make_event(payload, time) en fin de leur piste."""
    for ch in changes:
        ch.ev.payload = ch.payload
        ch.ev.time = ch.time
        for payload, time in ch.extras:
            tape[ch.track].append(make_event(payload, time))
