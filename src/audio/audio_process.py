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
    Normaliser travaille clip par clip (crête propre à chaque clip).
    Date: Fri, 27/11/2026
    Author: Coolbrother
"""
import os

import numpy as np
import soundfile as sf

import process
from pattern import clip_payload, clip_window

SUBTYPE = "FLOAT"            # fichiers traités : WAV float 32 bits (T4)


class ClipJob:
    """Un clip à traiter : piste, événement, chemin relatif et absolu du
    fichier, fenêtre (start, length) en échantillons du fichier, fréquence
    du fichier, passage traité [first, last[ en échantillons du clip."""

    __slots__ = ("track", "ev", "rel", "path", "start", "length", "samplerate",
                 "first", "last")

    def __init__(self, track, ev, rel, path, start, length, samplerate, first, last):
        self.track, self.ev, self.rel, self.path = track, ev, rel, path
        self.start, self.length, self.samplerate = start, length, samplerate
        self.first, self.last = first, last

    def whole(self):
        """Vrai si tout le clip est traité."""
        return self.first == 0 and self.last == self.length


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
        jobs.append(ClipJob(track, ev, rel, path, start, length, sr, first, last))
    return jobs, missing


def render(job, name, params):
    """Fenêtre du clip traitée sur son passage (tableau float32
    (échantillons, canaux)) : le reste de la fenêtre recopié tel quel."""
    data, _sr = sf.read(job.path, start=job.start, stop=job.start + job.length,
                        dtype="float32", always_2d=True)
    out = data.copy()
    out[job.first:job.last] = process.run(name, data[job.first:job.last],
                                          job.samplerate, params)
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


def process_jobs(jobs, name, params, next_file):
    """Traite chaque clip dans un nouveau fichier, sans toucher aux clips.
    next_file(job) → (chemin absolu, chemin relatif) du prochain fichier
    libre de la piste du clip (appelé après l'écriture du précédent : deux
    clips d'une même piste ont chacun leur fichier). Paramètres vérifiés
    avant tout fichier écrit (ValueError). Retourne [(ev, nouveau payload)]
    dans l'ordre des clips ; l'appelant les pose sous le verrou du pattern."""
    params = process.check_params(name, params)
    done = []
    for job in jobs:
        out = render(job, name, params)
        path, rel = next_file(job)
        write(path, out, job.samplerate)
        done.append((job.ev, new_payload(job, rel, len(out))))
    return done
