#python3
"""
    File: tests/test_mediapreview.py
    Paquet autonome mediapreview (Phase 9 étape 22c1, tests de 22b1,
    docs/DESIGN.md § Phase 9 étape 22a1 P1, P2, P3, P13) — sans wx :
    - autonomie (aucun import de l'appli ni de wx ; sounddevice dans
      output.py seul) ; exports ; format_time ;
    - AudioStream, avec un faux fil de lecture avancé par le test : amorce,
      lecture sans disque, silence et réserve vide comptée, mono et plus de
      deux canaux, fenêtre start / length, fin, boucle, saut, rewind avec
      et sans head, durée apprise, réserve qui fait le tour, réveil du fil,
      fermeture, échec ;
    - StreamReader réel : un fil pour plusieurs flux, fermeture et reprise,
      flux en erreur, disque lent (réserves vides, données dans l'ordre) ;
    - Preview : chargement, transport, fin, boucle, sauts et bornes, état,
      render / mix_into, rééchantillonnage exact entre blocs ;
    - SoundDeviceOutput avec un faux sounddevice ; démonstration.
    Date: Sun, 13/12/2026
    Author: Coolbrother
"""
import ast
import io
import os
import sys
import threading
import time
import types

import numpy as np
import pytest
import soundfile as sf

import mediapreview
from mediapreview import core, stream
from mediapreview.__main__ import main
from mediapreview.core import PAUSED, PLAYING, STOPPED, Preview, format_time
from mediapreview.output import SoundDeviceOutput
from mediapreview.stream import AudioStream, StreamReader

PKG = os.path.join(os.path.dirname(__file__), "..", "src", "mediapreview")
SR = 44100


# ----------------------------------------------------------------------
# Outils
# ----------------------------------------------------------------------

class ManualReader:
    """Faux fil de lecture : rien ne tourne ; le test appelle step()."""

    def __init__(self):
        self.streams = []
        self.wakes = 0

    def add(self, s):
        self.streams.append(s)

    def remove(self, s):
        self.streams = [x for x in self.streams if x is not s]

    def wake(self):
        self.wakes += 1

    def step(self, times=1000):
        for _ in range(times):
            if not any([s.fill_step() for s in list(self.streams)]):
                return


def _signal(n, channels=2, seed=1):
    rng = np.random.default_rng(seed)
    return ((rng.random((n, channels)) - 0.5) * 0.5).astype(np.float32)


@pytest.fixture
def wav(tmp_path):
    """Fichier WAV float 32 (pour des comparaisons exactes) : (chemin,
    données)."""
    def make(n=SR * 2, channels=2, sr=SR, name="s.wav", seed=1):
        data = _signal(n, channels, seed)
        path = str(tmp_path / name)
        sf.write(path, data, sr, subtype="FLOAT")
        return path, data
    return make


@pytest.fixture
def reader():
    return ManualReader()


def _stereo(data):
    return np.repeat(data, 2, axis=1) if data.shape[1] == 1 else data[:, :2]


def _read_all(s, reader, n, blk=1000):
    """n images lues par blocs, le faux fil avancé entre deux blocs."""
    parts = []
    left = n
    while left > 0:
        k = min(blk, left)
        out, _got = s.read(k)
        parts.append(out)
        left -= k
        reader.step()
    return np.concatenate(parts)


def _pull(p, reader, n, blk=512):
    parts = []
    left = n
    while left > 0:
        k = min(blk, left)
        parts.append(p.render(k))
        left -= k
        reader.step()
    return np.concatenate(parts)


# ----------------------------------------------------------------------
# Autonomie
# ----------------------------------------------------------------------

def _imports(name):
    tree = ast.parse(open(os.path.join(PKG, name), encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")[0], 0
        elif isinstance(node, ast.ImportFrom):
            yield (node.module or "").split(".")[0], node.level


def test_package_imports_nothing_from_the_app_nor_wx():
    allowed = {"numpy", "soundfile", "sounddevice", "threading", "os", "math", "sys",
               "argparse", "mediapreview", "",
               "ctypes", "mido"}                     # MIDI : FluidSynth, fichiers (22d1)
    for name in sorted(os.listdir(PKG)):
        if name.endswith(".py"):
            for root, level in _imports(name):
                assert level > 0 or root in allowed, (name, root)


def test_sounddevice_only_in_output():
    for name in sorted(os.listdir(PKG)):
        if name.endswith(".py") and name != "output.py":
            assert "sounddevice" not in {r for r, _l in _imports(name)}, name


def test_exports():
    for name in mediapreview.__all__:
        assert hasattr(mediapreview, name), name
    assert mediapreview.Preview is Preview and mediapreview.AudioStream is AudioStream


def test_format_time():
    assert format_time(0) == "0:00"
    assert format_time(5.9) == "0:05"
    assert format_time(200) == "3:20"
    assert format_time(3723) == "1:02:03"
    assert format_time(-3) == "0:00"


# ----------------------------------------------------------------------
# AudioStream
# ----------------------------------------------------------------------

def test_open_reads_header_and_primes_half_the_reserve(wav, reader):
    path, data = wav()
    s = AudioStream(path, reader=reader)
    assert (s.samplerate, s.channels, s.frames, s.seekable) == (SR, 2, len(data), True)
    assert reader.streams == [s]
    assert s.available() == s._cap // 2 == SR // 2
    assert s._ring.shape == (SR, 2) and s._ring.dtype == np.float32
    out, got = s.read(1000)
    assert got == 1000 and np.array_equal(out, data[:1000])
    assert s.position == 1000


def test_read_never_reads_the_disk(wav, reader, monkeypatch):
    path, data = wav()
    s = AudioStream(path, reader=reader)
    monkeypatch.setattr(s._file, "read", lambda *a, **k: pytest.fail("disque lu"))
    out, got = s.read(2000)
    assert got == 2000 and np.array_equal(out, data[:2000])


def test_empty_reserve_gives_silence_and_counts_underrun(wav, reader):
    path, data = wav()
    s = AudioStream(path, reader=reader)
    half = s.available()
    out, got = s.read(half + 100)
    assert got == half and np.array_equal(out[:half], data[:half])
    assert not out[half:].any() and s.underruns == 1
    reader.step()
    out, got = s.read(100)
    assert got == 100 and np.array_equal(out, data[half:half + 100])


def test_whole_file_through_the_ring_with_small_blocks(wav, reader):
    path, data = wav(SR)
    s = AudioStream(path, reader=reader, reserve_seconds=0.01, block=64)
    assert s._cap == 441
    y = _read_all(s, reader, len(data), blk=100)
    assert np.array_equal(y, data) and s.underruns == 0


def test_out_array_given_is_filled(wav, reader):
    path, data = wav()
    s = AudioStream(path, reader=reader)
    buf = np.ones((500, 2), dtype=np.float32)
    out, got = s.read(300, buf)
    assert out is buf and np.array_equal(buf[:300], data[:300])
    assert np.array_equal(buf[300:], np.ones((200, 2)))


def test_mono_and_more_than_two_channels(wav, reader):
    path, data = wav(5000, channels=1, name="m.wav")
    out, _ = AudioStream(path, reader=reader).read(5000)
    assert np.array_equal(out, _stereo(data))
    path, data = wav(5000, channels=4, name="q.wav")
    out, _ = AudioStream(path, reader=reader).read(5000)
    assert np.array_equal(out, data[:, :2])


def test_window_start_length(wav, reader):
    path, data = wav(SR)
    s = AudioStream(path, start=1000, length=5000, reader=reader)
    assert s.frames == 5000
    y = _read_all(s, reader, 6000)
    assert np.array_equal(y[:5000], data[1000:6000]) and not y[5000:].any()
    assert s.finished and s.underruns == 0


def test_window_bounded_by_the_file(wav, reader):
    path, data = wav(10000)
    assert AudioStream(path, start=8000, length=5000, reader=reader).frames == 2000
    assert AudioStream(path, start=20000, reader=reader).frames == 0
    for length in (-5, 0):                         # fenêtre vide : rien, pas tout le fichier
        empty = AudioStream(path, length=length, reader=reader)
        out, got = empty.read(100)
        assert empty.frames == 0 and got == 0 and empty.finished and empty.underruns == 0
    beyond = AudioStream(path, start=20000, reader=reader)
    assert beyond.read(100)[1] == 0 and beyond.finished and beyond.frames == 0


def test_end_of_file(wav, reader):
    path, data = wav(3000)
    s = AudioStream(path, reader=reader)
    out, got = s.read(4000)
    assert got == 3000 and np.array_equal(out[:3000], data) and not out[3000:].any()
    assert s.finished and s.underruns == 0
    out, got = s.read(100)
    assert got == 0 and not out.any() and s.underruns == 0


def test_loop_wraps_without_gap(wav, reader):
    path, data = wav(3000)
    s = AudioStream(path, loop=True, reader=reader)
    y = _read_all(s, reader, 7500, blk=700)
    assert np.array_equal(y, np.concatenate([data, data, data[:1500]]))
    assert not s.finished and s.position == 1500 and s.underruns == 0


def test_loop_of_a_window(wav, reader):
    path, data = wav(10000)
    s = AudioStream(path, start=2000, length=1000, loop=True, reader=reader)
    y = _read_all(s, reader, 2500, blk=300)
    w = data[2000:3000]
    assert np.array_equal(y, np.concatenate([w, w, w[:500]]))


def test_negative_start_and_tiny_reserve(wav, reader):
    path, data = wav(SR)
    s = AudioStream(path, start=-100, reader=reader)
    assert s.start == 0 and np.array_equal(s.read(200)[0], data[:200])
    t = AudioStream(path, reader=reader, reserve_seconds=0.0001, block=64)
    assert t._cap == 128                                  # au moins deux blocs
    assert np.array_equal(_read_all(t, reader, 2000, blk=50), data[:2000])


def test_head_respects_the_window_end(wav, reader):
    path, data = wav(SR)
    s = AudioStream(path, start=100, length=3000, head_ms=10, reader=reader)
    y = _read_all(s, reader, 4000, blk=250)
    assert np.array_equal(y[:3000], data[100:3100]) and not y[3000:].any()


def test_not_finished_while_rewinding_into_head(wav, reader):
    path, data = wav(2000)
    s = AudioStream(path, head_ms=10, reader=reader)
    s.read(3000)
    assert s.finished
    s.rewind()
    assert not s.finished
    assert np.array_equal(s.read(441)[0], data[:441])
    assert not s.finished                                 # la reprise attend le fil
    reader.step()
    y = _read_all(s, reader, 2000 - 441)
    assert np.array_equal(y, data[441:]) and s.read(10)[1] == 0 and s.finished


def test_seek_leaves_the_head(wav, reader):
    path, data = wav(SR)
    s = AudioStream(path, head_ms=20, reader=reader)
    assert s._head_pos == 0
    s.seek(5000)
    assert np.array_equal(s.read(1000)[0], data[5000:6000])


def test_seek_is_exact_and_primed(wav, reader):
    path, data = wav()
    s = AudioStream(path, reader=reader)
    s.read(500)
    assert s.seek(30000)
    assert s.position == 30000 and s.available() == s._cap // 2
    out, _ = s.read(1000)
    assert np.array_equal(out, data[30000:31000])


def test_seek_bounded_and_after_the_end(wav, reader):
    path, data = wav(3000)
    s = AudioStream(path, reader=reader)
    s.read(4000)
    assert s.finished
    assert s.seek(-10) and s.position == 0 and not s.finished
    out, _ = s.read(3000)
    assert np.array_equal(out, data)
    assert s.seek(99999) and s.position == 3000
    assert s.read(10)[1] == 0 and s.finished


def test_seek_refused_when_not_seekable_or_closed(wav, reader):
    path, _data = wav()
    s = AudioStream(path, reader=reader)
    s.seekable = False
    assert not s.seek(10)
    t = AudioStream(path, reader=reader)
    t.close()
    assert not t.seek(10)


def test_rewind_with_head_plays_memory_then_resumes(wav, reader):
    path, data = wav(SR)
    s = AudioStream(path, head_ms=20, reader=reader)
    head = len(s._head)
    assert head == 882
    s.read(5000)
    assert s.rewind() and s.position == 0
    out, got = s.read(500)                      # dans le head, rien du disque
    assert got == 500 and np.array_equal(out, data[:500])
    assert s._pending == head
    out, got = s.read(500)                      # reprise pas encore faite : silence
    assert got == head - 500 and np.array_equal(out[:got], data[500:head])
    assert s.underruns == 1
    reader.step()
    assert s._pending is None
    y = _read_all(s, reader, 3000)
    assert np.array_equal(y, data[head:head + 3000])


def test_head_at_open_then_ring(wav, reader):
    path, data = wav(SR)
    s = AudioStream(path, start=100, head_ms=10, reader=reader)
    y = _read_all(s, reader, 2000, blk=250)
    assert np.array_equal(y, data[100:2100]) and s.underruns == 0


def test_rewind_without_head_is_seek(wav, reader):
    path, data = wav()
    s = AudioStream(path, reader=reader)
    s.read(4000)
    assert s.rewind() and s.position == 0
    assert np.array_equal(s.read(100)[0], data[:100])


def test_duration_learned_when_header_lacks_it(wav, reader):
    path, data = wav(SR)
    s = AudioStream(path, reader=reader)
    s.frames = 0                                   # comme un entête sans durée
    y = _read_all(s, reader, SR + 500)
    assert s.frames == SR and np.array_equal(y[:SR], data) and s.finished


def test_reader_woken_when_reserve_half_empty(wav, reader):
    path, _data = wav()
    s = AudioStream(path, reader=reader)
    n = reader.wakes
    s.read(10)
    assert reader.wakes == n + 1                   # sous la moitié après l'amorce
    reader.step()
    n = reader.wakes
    s.read(10)
    assert reader.wakes == n


def test_fill_step_reports_work(wav, reader):
    path, _data = wav()
    s = AudioStream(path, reader=reader)
    assert s.fill_step() is True
    reader.step()
    assert s.available() > s._cap - s.block
    assert s.fill_step() is False


def test_close(wav, reader):
    path, _data = wav()
    s = AudioStream(path, reader=reader)
    s.close()
    s.close()
    assert reader.streams == [] and s._file.closed and s.fill_step() is False


def test_unreadable_file(tmp_path, reader):
    bad = tmp_path / "x.wav"
    bad.write_text("pas un son")
    with pytest.raises(Exception):
        AudioStream(str(bad), reader=reader)
    assert reader.streams == []


def test_fail_sets_error_and_end(wav, reader):
    path, _data = wav()
    s = AudioStream(path, reader=reader)
    s._fail(OSError("disque"))
    assert s.error == "disque" and s._eof


# ----------------------------------------------------------------------
# StreamReader réel
# ----------------------------------------------------------------------

def _threads():
    return [t for t in threading.enumerate() if t.name == "mediapreview-reader"]


def _wait(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.005)
    return cond()


def test_one_thread_for_all_streams(wav):
    path, data = wav()
    before = len(_threads())
    rd = StreamReader()
    try:
        a = AudioStream(path, reader=rd)
        b = AudioStream(path, reader=rd, start=1000)
        assert len(_threads()) == before + 1 and rd.is_alive()
        assert rd.streams() == [a, b]
        a.read(SR // 2)
        b.read(SR // 2)
        assert _wait(lambda: a.available() > SR // 2 and b.available() > SR // 2)
        assert np.array_equal(b.read(100)[0], data[1000 + SR // 2:1100 + SR // 2])
        a.close()
        assert rd.streams() == [b]
    finally:
        rd.close()
    assert not rd.is_alive() and len(_threads()) == before
    rd.add(b)                                         # repart au besoin
    try:
        assert rd.is_alive()
    finally:
        b.close()
        rd.close()


def test_reader_survives_a_failing_stream(wav):
    path, _data = wav()
    rd = StreamReader()
    try:
        good = AudioStream(path, reader=rd)

        class Broken:
            error = None
            _eof = False

            def fill_step(self):
                raise OSError("disque arraché")

            def _fail(self, e):
                self.error, self._eof = str(e), True
        bad = Broken()
        rd.add(bad)
        good.read(SR // 2)
        assert _wait(lambda: bad.error == "disque arraché" and good.available() > SR // 2)
        assert rd.is_alive()
    finally:
        rd.close()


def test_default_reader_shared():
    assert stream.default_reader() is stream.default_reader()


def test_slow_disk_gives_underruns_but_data_in_order(wav, monkeypatch):
    path, data = wav(SR)
    rd = StreamReader()
    try:
        s = AudioStream(path, reader=rd, reserve_seconds=0.05, block=256)
        real = s._file.read

        def slow(*a, **k):
            time.sleep(0.004)
            return real(*a, **k)
        monkeypatch.setattr(s._file, "read", slow)
        # Rythme d'un callback audio (1 ms entre deux lectures, 512 trames
        # demandées : bien plus que le disque lent n'en donne) ; sans pause,
        # la boucle disputait le GIL au fil de lecture et le test passait de
        # 0,5 s à plus de 3 s en parallèle (Phase 9 étape 23i2).
        n, got_parts, total = 8000, [], 0
        deadline = time.monotonic() + 10
        while total < n and time.monotonic() < deadline:
            out, got = s.read(512)
            got_parts.append(out[:got])
            total += got
            time.sleep(0.001)
        y = np.concatenate(got_parts)[:n]
        assert s.underruns > 0
        assert np.array_equal(y, data[:n])
    finally:
        rd.close()


# ----------------------------------------------------------------------
# Preview
# ----------------------------------------------------------------------

@pytest.fixture
def preview(reader):
    p = Preview(SR, reader=reader)
    yield p
    p.close()


def test_load_and_failed_load_keeps_previous(preview, wav, tmp_path):
    path, _data = wav()
    assert not preview.loaded and preview.status_text() == "Aucun media"
    assert preview.load(path)
    assert preview.loaded and preview.name == "s.wav" and preview.path == path
    assert preview.error is None and preview.state == STOPPED
    bad = tmp_path / "x.wav"
    bad.write_text("non")
    assert not preview.load(str(bad))
    assert preview.error and preview.name == "s.wav" and preview.loaded


def test_reload_closes_previous_stream(preview, wav, reader):
    a, _ = wav(name="a.wav")
    b, _ = wav(name="b.wav")
    preview.load(a)
    old = preview._stream
    preview.load(b)
    assert old._closed and reader.streams == [preview._stream]


def test_silence_when_not_playing(preview, wav):
    preview.load(wav()[0])
    assert not preview.render(256).any()
    assert preview.position == 0.0


def test_play_renders_the_file(preview, wav, reader):
    path, data = wav()
    preview.load(path)
    assert preview.play() and preview.state == PLAYING
    y = _pull(preview, reader, SR)
    assert np.array_equal(y, data[:SR])
    assert preview.position == pytest.approx(1.0)


def test_pause_toggle_keeps_position(preview, wav, reader):
    path, data = wav()
    preview.load(path)
    preview.toggle()
    _pull(preview, reader, 1000)
    assert preview.toggle() is True and preview.state == PAUSED
    assert not preview.render(100).any()
    preview.toggle()
    assert np.array_equal(_pull(preview, reader, 500), data[1000:1500])
    assert not preview.pause() or preview.state == PAUSED


def test_pause_when_not_playing(preview, wav):
    preview.load(wav()[0])
    assert preview.pause() is False


def test_stop_and_toggle_stop(preview, wav, reader):
    path, data = wav()
    preview.load(path)
    preview.toggle_stop()
    _pull(preview, reader, 3000)
    assert preview.toggle_stop() and preview.state == STOPPED and preview.position == 0.0
    preview.toggle_stop()
    assert np.array_equal(_pull(preview, reader, 300), data[:300])


def test_play_from_start(preview, wav, reader):
    path, data = wav()
    preview.load(path)
    preview.play()
    _pull(preview, reader, 5000)
    assert preview.play_from_start() and preview.state == PLAYING
    assert np.array_equal(_pull(preview, reader, 300), data[:300])


def test_transport_without_media(preview):
    for cmd in (preview.play, preview.stop, preview.play_from_start, preview.forward,
                preview.back):
        assert cmd() is False
    assert preview.seek(1.0) is False
    assert preview.duration == 0.0 and preview.position == 0.0 and preview.underruns == 0
    assert not preview.render(64).any()


def test_end_without_loop_then_play_restarts(preview, wav, reader):
    path, data = wav(3000)
    preview.load(path)
    preview.play()
    y = _pull(preview, reader, 4000)
    assert np.array_equal(y[:3000], data) and not y[3000:].any()
    assert preview.ended and preview.state == STOPPED
    preview.play()
    assert not preview.ended and preview.position == 0.0
    assert np.array_equal(_pull(preview, reader, 500), data[:500])


def test_loop_before_and_after_load(preview, wav, reader):
    path, data = wav(3000)
    preview.set_loop(True)
    preview.load(path)
    assert preview._stream.loop
    preview.play()
    y = _pull(preview, reader, 7000)
    assert np.array_equal(y, np.concatenate([data, data, data[:1000]]))
    assert not preview.ended and preview.state == PLAYING
    preview.set_loop(False)
    assert not preview._stream.loop


def test_seek_bounded(preview, wav, reader):
    path, data = wav()
    preview.load(path)
    assert preview.seek(1.5) and preview.position == pytest.approx(1.5)
    preview.play()
    assert np.array_equal(_pull(preview, reader, 200), data[int(1.5 * SR):int(1.5 * SR) + 200])
    assert preview.seek(99) and preview.position == pytest.approx(2.0)
    assert preview.seek(-1) and preview.position == 0.0


def test_forward_back_and_bounds(wav, reader):
    path, _data = wav(SR * 12)
    p = Preview(SR, reader=reader)
    p.load(path)
    assert p.back() is False                         # au début
    assert p.forward() and p.position == pytest.approx(5.0)
    assert p.forward() and p.position == pytest.approx(10.0)
    assert p.forward() and p.position == pytest.approx(12.0)   # borné à la fin
    assert p.forward() is False                       # déjà au bout
    assert p.back() and p.position == pytest.approx(7.0)
    assert p.back(10) and p.position == 0.0
    p.close()


def test_forward_past_the_end_in_loop_wraps(wav, reader):
    path, _data = wav(SR * 7)
    p = Preview(SR, reader=reader)
    p.set_loop(True)
    p.load(path)
    p.seek(4.0)
    assert p.forward() and p.position == pytest.approx(2.0)
    p.close()


def test_jumps_refused_when_not_seekable(preview, wav):
    preview.load(wav()[0])
    preview._stream.seekable = False
    assert not preview.seekable
    assert preview.forward() is False and preview.error == "saut impossible dans ce fichier"
    preview.error = None
    assert preview.back() is False and preview.error == "saut impossible dans ce fichier"
    preview.error = None
    assert preview.seek(1.0) is False and preview.error == "saut impossible dans ce fichier"


def test_status_text(preview, wav, reader):
    path, _data = wav(SR * 200)
    preview.load(path)
    assert preview.status_text() == "Arrêt : s.wav, 0:00 / 3:20"
    preview.seek(5.2)
    preview.play()
    assert preview.status_text() == "Lecture : s.wav, 0:05 / 3:20"
    preview.pause()
    assert preview.status_text() == "Pause : s.wav, 0:05 / 3:20"
    preview._stream.frames = 0
    assert preview.status_text() == "Pause : s.wav, 0:05"


def test_mix_into_adds(preview, wav, reader):
    path, data = wav()
    preview.load(path)
    mix = np.full((256, 2), 0.25, dtype=np.float32)
    preview.mix_into(mix)
    assert np.allclose(mix, 0.25)                     # pas en lecture : rien
    preview.play()
    preview.mix_into(mix)
    assert np.allclose(mix, data[:256] + 0.25)


@pytest.mark.parametrize("out_sr,blocks", [(48000, [512, 300, 1024, 7]),
                                            (22050, [300, 512]),
                                            (96000, [1024, 333]),
                                            (44100, [512])])
def test_resampling_exact_across_blocks(wav, reader, out_sr, blocks):
    path, data = wav(SR)
    p = Preview(out_sr, reader=reader)
    p.load(path)
    p.play()
    parts, n = [], 0
    for i in range(30):
        k = blocks[i % len(blocks)]
        parts.append(p.render(k))
        n += k
        reader.step()
    y = np.concatenate(parts)
    t = np.arange(n) * SR / out_sr
    ref = np.stack([np.interp(t, np.arange(len(data)), data[:, c]) for c in (0, 1)], 1)
    assert np.abs(y - ref).max() < 1e-6
    assert p.position == pytest.approx(n / out_sr, abs=3 / SR)
    p.close()


def test_resampling_restarts_cleanly_after_seek(wav, reader):
    path, data = wav(SR)
    p = Preview(48000, reader=reader)
    p.load(path)
    p.play()
    _pull(p, reader, 5000)
    p.seek(0.5)
    y = _pull(p, reader, 4800, blk=480)
    t = 0.5 * SR + np.arange(4800) * SR / 48000
    ref = np.stack([np.interp(t, np.arange(len(data)), data[:, c]) for c in (0, 1)], 1)
    assert np.abs(y - ref).max() < 1e-6
    p.close()


def test_unload(preview, wav, reader):
    preview.load(wav()[0])
    preview.play()
    preview.unload()
    assert not preview.loaded and preview.state == STOPPED and preview.name == ""
    assert reader.streams == []


# ----------------------------------------------------------------------
# Sortie (faux sounddevice)
# ----------------------------------------------------------------------

class FakeStream:
    made = []
    fail = None

    def __init__(self, **kw):
        if FakeStream.fail:
            raise FakeStream.fail
        self.kw = kw
        self.started = self.stopped = self.closed = False
        FakeStream.made.append(self)

    def start(self):  self.started = True
    def stop(self):   self.stopped = True
    def close(self):  self.closed = True


@pytest.fixture
def fake_sd(monkeypatch):
    mod = types.SimpleNamespace(OutputStream=FakeStream)
    monkeypatch.setitem(sys.modules, "sounddevice", mod)
    monkeypatch.setattr(FakeStream, "made", [])
    monkeypatch.setattr(FakeStream, "fail", None)
    return mod


def test_output_opens_device_and_plays_render(fake_sd):
    calls = []

    def render(n):
        calls.append(n)
        return np.full((n, 2), 0.5, dtype=np.float32)
    o = SoundDeviceOutput(render, 48000, device=3, blocksize=256)
    o.start()
    o.start()                                          # déjà ouvert : rien
    st, = FakeStream.made
    assert st.started and o.running
    assert st.kw["samplerate"] == 48000 and st.kw["device"] == 3
    assert st.kw["channels"] == 2 and st.kw["dtype"] == "float32" and st.kw["blocksize"] == 256
    buf = np.zeros((64, 2), dtype=np.float32)
    st.kw["callback"](buf, 64, None, None)
    assert calls == [64] and np.allclose(buf, 0.5)
    o.stop()
    assert st.stopped and st.closed and not o.running
    o.stop()


def test_output_render_error_gives_silence(fake_sd):
    def boom(n):
        raise RuntimeError("x")
    o = SoundDeviceOutput(boom)
    o.start()
    buf = np.ones((16, 2), dtype=np.float32)
    FakeStream.made[0].kw["callback"](buf, 16, None, None)
    assert not buf.any()
    o.close()


def test_output_open_failure(fake_sd):
    FakeStream.fail = RuntimeError("pas de carte")
    o = SoundDeviceOutput(lambda n: np.zeros((n, 2)))
    with pytest.raises(OSError, match="sortie audio impossible : pas de carte"):
        o.start()
    assert not o.running


# ----------------------------------------------------------------------
# Démonstration
# ----------------------------------------------------------------------

class FakeOut:
    made = []
    fail = None

    def __init__(self, render, samplerate, device=None):
        self.render, self.samplerate, self.device = render, samplerate, device
        self.started = self.stopped = False
        FakeOut.made.append(self)

    def start(self):
        if FakeOut.fail:
            raise OSError(FakeOut.fail)
        self.started = True

    def stop(self):
        self.stopped = True


@pytest.fixture
def fake_out(monkeypatch):
    monkeypatch.setattr(FakeOut, "made", [])
    monkeypatch.setattr(FakeOut, "fail", None)
    return FakeOut


def _demo(args, commands, fake):
    out = io.StringIO()
    code = main(args, inp=io.StringIO(commands), out=out, output_factory=fake)
    return code, out.getvalue().splitlines()


def test_demo_commands(wav, fake_out):
    path, _data = wav(SR * 12)
    code, lines = _demo([path, "--device", "2", "--samplerate", "48000"],
                        "\n\n+\n-\nl\nl\ns\nd\nq\n", fake_out)
    assert code == 0
    o, = FakeOut.made
    assert o.device == 2 and o.samplerate == 48000 and o.started and o.stopped
    assert lines[0].startswith("Entrée : Lecture / Pause")
    assert lines[1] == "Lecture : s.wav, 0:00 / 0:12"
    assert lines[2] == "Pause : s.wav, 0:00 / 0:12"
    assert lines[3] == "Lecture : s.wav, 0:00 / 0:12"
    assert lines[4] == "Lecture : s.wav, 0:05 / 0:12"
    assert lines[5] == "Lecture : s.wav, 0:00 / 0:12"
    assert lines[6:10] == ["Boucle : oui", "Lecture : s.wav, 0:00 / 0:12",
                           "Boucle : non", "Lecture : s.wav, 0:00 / 0:12"]
    assert lines[10] == "Arrêt : s.wav, 0:00 / 0:12"
    assert lines[11] == "Lecture : s.wav, 0:00 / 0:12"


def test_demo_bounds_loop_and_named_device(wav, fake_out):
    path, _data = wav(SR * 3)
    code, lines = _demo([path, "--loop", "--device", "pulse"], "-\n+\nq\n", fake_out)
    assert code == 0 and FakeOut.made[0].device == "pulse"
    assert "(déjà au début)" in lines
    assert lines[-1] == "Lecture : s.wav, 0:02 / 0:03"        # boucle : 5 s → 2 s


def test_demo_end_announced(wav, fake_out):
    """Le media va au bout entre deux commandes : « Fin » après la suivante."""
    path, _data = wav(2000)

    def lines():
        yield "x\n"                                    # commande inconnue : rien
        FakeOut.made[0].render(3000)
        yield "x\n"
        yield "x\n"
        yield "q\n"
    out = io.StringIO()
    assert main([path], inp=lines(), out=out, output_factory=fake_out) == 0
    text = out.getvalue().splitlines()
    assert text[-3:] == ["Fin", "Arrêt : s.wav, 0:00 / 0:00", "Arrêt : s.wav, 0:00 / 0:00"]
    assert text.count("Fin") == 1                       # annoncé une fois


def test_demo_unreadable_and_no_output(tmp_path, wav, fake_out):
    bad = tmp_path / "x.wav"
    bad.write_text("non")
    code, lines = _demo([str(bad)], "", fake_out)
    assert code == 1 and lines[0].startswith("Fichier illisible : ")
    FakeOut.fail = "sortie audio impossible : occupée"
    before = stream.default_reader().streams()
    code, lines = _demo([wav()[0]], "", fake_out)
    assert code == 1 and lines == ["sortie audio impossible : occupée"]
    assert stream.default_reader().streams() == before        # media fermé


def test_demo_forward_at_the_end(wav, fake_out):
    path, _data = wav(SR * 3)
    code, lines = _demo([path], "+\n+\n", fake_out)
    assert lines[-3:] == ["Lecture : s.wav, 0:03 / 0:03", "(déjà à la fin)",
                          "Lecture : s.wav, 0:03 / 0:03"]
