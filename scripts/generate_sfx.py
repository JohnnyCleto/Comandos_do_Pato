"""Gera quatro efeitos originais discretos para o Comandos do Pato.

Somente biblioteca padrao; deterministicamente gera WAV mono 22.050 Hz / PCM 16 bits.
Execute: python scripts/generate_sfx.py

Os WAV prontos ja acompanham o projeto; a geracao e opcional.
"""
from pathlib import Path
import math
import random
import struct
import wave

RATE = 22050
DEST = Path(__file__).resolve().parent.parent / 'sounds'


def render(name, duration, synth, seed):
    rng = random.Random(seed)
    count = int(RATE * duration)
    samples = []
    low = 0.0
    slow = 0.0
    for i in range(count):
        t = i / RATE
        noise = rng.uniform(-1, 1)
        low += 0.075 * (noise - low)
        slow += 0.014 * (noise - slow)
        val = synth(t, duration, noise, low, slow)
        # Soft limit so transients never clip or click unexpectedly.
        val = math.tanh(1.3 * val) / 1.3
        samples.append(val)
    # Short fade in/out to avoid DC clicks when played repeatedly.
    fade = 0.008
    peak = max(abs(x) for x in samples) if samples else 1.0
    scale = 0.65 / max(peak, 0.65)
    pcm = bytearray()
    for i, x in enumerate(samples):
        t = i / RATE
        env = min(1, t / fade, (duration - t) / fade)
        x = max(-1, min(1, x * scale * max(0, env)))
        pcm.extend(struct.pack('<h', int(x * 32767)))
    DEST.mkdir(parents=True, exist_ok=True)
    path = DEST / name
    with wave.open(str(path), 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        wav.writeframes(pcm)
    print(f'{path.name}: {duration * 1000:.0f} ms')


def step(t, dur, noise, low, slow):
    # Passinho macio de pato: um golpe seco e baixo + sussurro de movimento.
    envelope = (1 - t / dur) ** 3.4
    thump = (0.72 * math.sin(2 * math.pi * (92 * t - 68 * t*t))
             + 0.24 * math.sin(2 * math.pi * 175 * t))
    return envelope * (0.60 * thump + 0.24 * low + 0.12 * noise)


def turn(t, dur, noise, low, slow):
    # Virada: pequeno atrito de pena/corpo sem efeito de comando agressivo.
    p = t / dur
    env = math.sin(math.pi * p) ** 1.3
    flutter = math.sin(2 * math.pi * (260 * t + 70 * t * t))
    return env * (0.36 * noise + 0.62 * low + 0.09 * flutter)


def ice(t, dur, noise, low, slow):
    # Deslizamento sutil e arejado; cada trecho dura menos que um passo de gelo.
    p = t / dur
    env = (math.sin(math.pi * p) ** 0.62)
    crystalline = math.sin(2 * math.pi * (880 * t + 210 * t * t))
    return env * (0.28 * noise + 0.45 * low + 0.09 * crystalline)


def log_push(t, dur, noise, low, slow):
    # Peso arrastando madeira com rangido/atrito, curto e sem estridencia.
    p = t / dur
    env = math.sin(math.pi * p) ** 0.75
    body = math.sin(2 * math.pi * (91 * t - 17 * t * t))
    squeak = math.sin(2 * math.pi * (360 * t - 105 * t * t))
    bump = math.exp(-t * 23) * math.sin(2 * math.pi * 115 * t)
    return env * (0.58 * low + 0.18 * noise + 0.34 * body + 0.16 * squeak) + bump * 0.25


if __name__ == '__main__':
    render('duck_step.wav', 0.170, step, 4031)
    render('duck_turn.wav', 0.165, turn, 4032)
    render('ice_slide.wav', 0.190, ice, 4033)
    render('log_push.wav', 0.360, log_push, 4034)
