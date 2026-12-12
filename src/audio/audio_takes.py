#python3
"""
    File: src/audio/audio_takes.py
    Prises audio des pistes audio (Phase 8 étape 14b1, docs/DESIGN.md
    § Phase 8 étape 14a A3, A7) : dossier « Audios » à côté du .gvp, noms
    « projet_pattern01_piste03_take_001.wav », WAV 24 bits mono ou stéréo,
    copie des prises quand le projet change de nom ou de dossier
    (Enregistrer sous). Les clips (ETYPE_AUDIO) gardent le chemin relatif au
    dossier du .gvp (« Audios/… .wav »).
    Date: Sun, 15/11/2026
    Author: Coolbrother
"""
import os
import re
import shutil

import soundfile as sf

AUDIOS_DIR = "Audios"
SUBTYPE    = "PCM_24"          # WAV 24 bits (A7)
FLOAT_SUBTYPE = "FLOAT"        # gel et rendu des pistes : sans écrêtage (Phase 9 étape 16d1, G8)
TAKE   = "take"                # prise enregistrée
FREEZE = "gel"                 # rendu d'un gel (16d1, G8)
RENDER = "rendu"               # rendu en stem (16d1, G8)


def project_stem(project_path):
    """Nom du projet : le nom du .gvp sans extension."""
    return os.path.splitext(os.path.basename(project_path))[0]


def is_unnamed(project_path):
    """Vrai pour un projet encore sans nom choisi (noname_NNN.gvp, Ctrl+N) :
    la première prise audio demande d'abord un nom (Phase 8 étape 14f1,
    § 14a A4)."""
    return re.fullmatch(r"noname_\d{3}", project_stem(project_path)) is not None


def audios_dir(project_path, audio_dir=""):
    """Dossier des prises : audio_dir (« Chemin des fichiers audios » du
    projet, absolu ou relatif au dossier du .gvp, essai de 14b1) ; par
    défaut « Audios » à côté du .gvp."""
    base = os.path.dirname(os.path.abspath(project_path))
    if not audio_dir:
        return os.path.join(base, AUDIOS_DIR)
    return audio_dir if os.path.isabs(audio_dir) else os.path.normpath(os.path.join(base, audio_dir))


def relative_to_project(project_path, path):
    """Chemin d'un fichier relatif au dossier du .gvp, avec « / » (gardé
    dans les clips et le .gvp, projet déplaçable avec son dossier)."""
    base = os.path.dirname(os.path.abspath(project_path))
    return os.path.relpath(os.path.abspath(path), base).replace(os.sep, "/")


def take_name(project_path, pattern_idx, track_idx, number, what=TAKE):
    """« projet_pattern01_piste03_take_001.wav » (pattern, piste et prise
    comptés à partir de 1) ; what : TAKE, FREEZE (« …_gel_001.wav ») ou
    RENDER (« …_rendu_001.wav », Phase 9 étape 16d1, § 16a G8)."""
    return (f"{project_stem(project_path)}_pattern{pattern_idx + 1:02d}"
            f"_piste{track_idx + 1:02d}_{what}_{number:03d}.wav")


def next_take(project_path, pattern_idx, track_idx, audio_dir="", what=TAKE):
    """(chemin absolu, chemin relatif au dossier du .gvp) de la prochaine
    prise libre de cette piste de ce pattern (de ce genre : what)."""
    folder = audios_dir(project_path, audio_dir)
    n = 1
    while os.path.exists(os.path.join(folder, take_name(project_path, pattern_idx,
                                                       track_idx, n, what))):
        n += 1
    path = os.path.join(folder, take_name(project_path, pattern_idx, track_idx, n, what))
    return path, relative_to_project(project_path, path)


def resolve(project_path, rel_path):
    """Chemin absolu d'un fichier de clip (relatif au dossier du .gvp)."""
    if os.path.isabs(rel_path):
        return rel_path
    return os.path.join(os.path.dirname(os.path.abspath(project_path)), rel_path)


def write_take(path, data, samplerate, subtype=SUBTYPE):
    """Écrit la prise en WAV 24 bits (dossier créé au besoin) ; data :
    tableau (trames,) ou (trames, canaux) en float ; subtype FLOAT_SUBTYPE :
    float 32 bits (gel et rendu des pistes, 16d1, G8)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sf.write(path, data, samplerate, subtype=subtype)
    return path


def renamed(rel_path, old_stem, new_stem):
    """Nom d'une prise pour un projet renommé : le préfixe « ancien_ »
    devient « nouveau_ » (toutes les prises gardent la forme
    projet_pattern_piste_take) ; les autres noms ne changent pas."""
    folder, name = os.path.split(rel_path)
    prefix = old_stem + "_"
    if old_stem != new_stem and name.startswith(prefix) and re.search(
            r"_pattern\d+_piste\d+_take_\d+\.wav$", name):
        name = new_stem + "_" + name[len(prefix):]
    return f"{folder}/{name}" if folder else name


def copy_takes(old_project, new_project, rel_paths, new_audio_dir=""):
    """Enregistrer sous (A3) : copie les prises des clips vers le dossier
    des fichiers audios du nouveau projet (new_audio_dir, défaut Audios),
    renommées au nouveau nom. Retourne ({ancien relatif: nouveau relatif},
    [prises introuvables]). Rien n'est effacé à l'ancien emplacement."""
    old_stem, new_stem = project_stem(old_project), project_stem(new_project)
    folder = audios_dir(new_project, new_audio_dir)
    mapping, missing = {}, []
    for rel in dict.fromkeys(rel_paths):
        name = os.path.basename(renamed(rel, old_stem, new_stem))
        src, dst = resolve(old_project, rel), os.path.join(folder, name)
        new_rel = relative_to_project(new_project, dst)
        mapping[rel] = new_rel
        if os.path.abspath(src) == os.path.abspath(dst):
            continue
        if not os.path.isfile(src):
            missing.append(rel)
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    return mapping, missing


def project_folder_path(path):
    """« Créer un nouveau dossier pour ce projet » (A3) :
    /…/MonProjet.gvp → /…/MonProjet/MonProjet.gvp ; inchangé si le .gvp
    est déjà dans un dossier de son nom."""
    stem = project_stem(path)
    folder = os.path.dirname(os.path.abspath(path))
    if os.path.basename(folder) == stem:
        return path
    return os.path.join(folder, stem, stem + ".gvp")


# ----------------------------------------------------------------------
# Media inséré (Phase 9 étape 21d1, docs/DESIGN.md § Phase 9 étape 21a1
# M7) : copie en WAV dans le dossier des fichiers audios du projet
# ----------------------------------------------------------------------

# Sous-types gardés tels quels en WAV ; les autres (MP3, Vorbis, FLAC…)
# deviennent PCM_24 (M7)
WAV_SUBTYPES = ("PCM_U8", "PCM_16", "PCM_24", "PCM_32", "FLOAT", "DOUBLE")
COPY_BLOCK = 65536             # trames par bloc : fichier jamais lu en entier


def media_wav_name(folder, source_path):
    """« <nom du fichier>.wav » dans folder, « <nom>_2.wav », « _3 »… s'il
    existe déjà."""
    stem = os.path.splitext(os.path.basename(source_path))[0] or "media"
    name, n = f"{stem}.wav", 1
    while os.path.exists(os.path.join(folder, name)):
        n += 1
        name = f"{stem}_{n}.wav"
    return os.path.join(folder, name)


def import_media(source_path, project_path, audio_dir=""):
    """Copie le fichier audio source_path en WAV dans le dossier des
    fichiers audios du projet (Audios par défaut) : fréquence et canaux
    d'origine, sous-type de la source s'il existe en WAV, sinon PCM_24.
    Retourne (chemin absolu, chemin relatif au dossier du .gvp, trames,
    fréquence). Fichier illisible ou écriture impossible : lève
    (RuntimeError, OSError, soundfile.LibsndfileError), rien ne reste."""
    folder = audios_dir(project_path, audio_dir)
    with sf.SoundFile(source_path) as src:
        subtype = src.subtype if src.subtype in WAV_SUBTYPES else SUBTYPE
        os.makedirs(folder, exist_ok=True)
        path = media_wav_name(folder, source_path)
        frames = 0
        try:
            with sf.SoundFile(path, "w", samplerate=src.samplerate, channels=src.channels,
                              format="WAV", subtype=subtype) as dst:
                dtype = "float64" if subtype == "DOUBLE" else \
                        "int32" if subtype.startswith("PCM") else "float32"
                for block in src.blocks(COPY_BLOCK, dtype=dtype, always_2d=True):
                    dst.write(block)
                    frames += len(block)
        except BaseException:
            if os.path.exists(path):
                os.remove(path)
            raise
        samplerate = src.samplerate
    return path, relative_to_project(project_path, path), frames, samplerate
