"""Gerenciador de efeitos sonoros, musicas em loop e volumes de Comandos do Pato."""

import os

from config import SOUNDS_DIR

SOUND_FILES = {
    'levelcomplete': ('levelcomplete.mp3', 0.85),
    'watersplash': ('watersplash.flac', 0.95),
    'lilypad_sink': ('lilypad_sink.flac', 0.85),
    'tree_impact': ('impact_4.ogg', 0.9),
    # Efeitos originais, intencionalmente baixos em relacao aos sons de evento.
    'duck_step': ('duck_step.wav', 0.22),
    'duck_turn': ('duck_turn.wav', 0.16),
    'ice_slide': ('ice_slide.wav', 0.23),
    'log_push': ('log_push.wav', 0.31),
}

MUSIC_FILES = {
    'menu': 'harp.mp3',
    'classic': 'old_city_theme.flac',
    'lilypad': 'cleyton.mp3',
    'ice': 'snowfall.ogg',
    'logs': 'puzzle_1a.mp3',
}


class SoundManager:
    """Carrega e reproduz efeitos sonoros e musicas em loop com controle de volume persistente."""

    def __init__(self, store=None, sounds_dir=SOUNDS_DIR, enable_audio_io=True):
        self.store = store
        self.sounds_dir = sounds_dir
        self.enable_audio_io = enable_audio_io
        self.enabled = True
        self.sounds = {}
        self.last_played = ''
        self.played_events = []
        self.current_music = None

        saved = store.get_audio() if store is not None else {}
        self.music_volume = round(max(0.0, min(1.0, float(saved.get('music_volume', 0.5)))), 2)
        self.sfx_volume = round(max(0.0, min(1.0, float(saved.get('sfx_volume', 0.8)))), 2)
        self._last_nonzero_music = self.music_volume if self.music_volume > 0 else 0.5
        self._last_nonzero_sfx = self.sfx_volume if self.sfx_volume > 0 else 0.8

        if self.enable_audio_io:
            self._load_sounds()

    def _persist(self):
        if self.store is not None:
            self.store.set_audio(
                {
                    'music_volume': self.music_volume,
                    'sfx_volume': self.sfx_volume,
                }
            )

    def _load_sounds(self):
        try:
            import pygame

            if not pygame.mixer.get_init():
                pygame.mixer.init()
            for key, (filename, base_vol) in SOUND_FILES.items():
                path = os.path.join(self.sounds_dir, filename)
                if os.path.isfile(path):
                    try:
                        snd = pygame.mixer.Sound(path)
                        snd.set_volume(base_vol * self.sfx_volume)
                        self.sounds[key] = snd
                    except (OSError, pygame.error):
                        # Um arquivo ausente/corrompido nao deve silenciar os demais.
                        continue
            pygame.mixer.music.set_volume(self.music_volume)
        except Exception:
            self.sounds = {}

    def _apply_sfx_volumes(self):
        for key, snd in self.sounds.items():
            base_vol = SOUND_FILES[key][1]
            try:
                snd.set_volume(base_vol * self.sfx_volume)
            except Exception:
                pass

    def _apply_music_volume(self):
        if not self.enable_audio_io:
            return
        try:
            import pygame

            if pygame.mixer.get_init():
                pygame.mixer.music.set_volume(self.music_volume)
        except Exception:
            pass

    @property
    def music_percent(self):
        return int(round(self.music_volume * 100))

    @property
    def sfx_percent(self):
        return int(round(self.sfx_volume * 100))

    def set_music_volume(self, value):
        self.music_volume = round(max(0.0, min(1.0, float(value))), 2)
        if self.music_volume > 0:
            self._last_nonzero_music = self.music_volume
        self._apply_music_volume()
        self._persist()
        return self.music_volume

    def adjust_music_volume(self, delta):
        return self.set_music_volume(self.music_volume + delta)

    def toggle_music_mute(self):
        if self.music_volume > 0:
            return self.set_music_volume(0.0)
        return self.set_music_volume(self._last_nonzero_music)

    def set_sfx_volume(self, value):
        self.sfx_volume = round(max(0.0, min(1.0, float(value))), 2)
        if self.sfx_volume > 0:
            self._last_nonzero_sfx = self.sfx_volume
        self._apply_sfx_volumes()
        self._persist()
        return self.sfx_volume

    def adjust_sfx_volume(self, delta):
        return self.set_sfx_volume(self.sfx_volume + delta)

    def toggle_sfx_mute(self):
        if self.sfx_volume > 0:
            return self.set_sfx_volume(0.0)
        return self.set_sfx_volume(self._last_nonzero_sfx)

    def play(self, name):
        """Reproduz um evento de SOUND_FILES, respeitando volume e silencio."""
        if not self.enabled or name not in SOUND_FILES:
            return False
        self.last_played = name
        self.played_events.append(name)
        if not self.enable_audio_io or self.sfx_volume <= 0.0:
            return True
        snd = self.sounds.get(name)
        if snd is not None:
            try:
                snd.play()
                return True
            except Exception:
                return False
        return False

    def play_music(self, track_name):
        """Toca uma musica em loop continuo ('menu' ou 'ice'), sem reiniciar se ja estiver tocando."""
        if track_name is None:
            self.stop_music()
            return False
        if track_name not in MUSIC_FILES:
            return False
        if self.current_music == track_name:
            return True
        self.current_music = track_name
        if not self.enable_audio_io:
            return True
        path = os.path.join(self.sounds_dir, MUSIC_FILES[track_name])
        if not os.path.exists(path):
            return False
        try:
            import pygame

            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(self.music_volume)
            pygame.mixer.music.play(-1)
            return True
        except Exception:
            return False

    def stop_music(self):
        """Para a musica atual (usado ao entrar em fases sem musica dedicada)."""
        self.current_music = None
        if not self.enable_audio_io:
            return
        try:
            import pygame

            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
        except Exception:
            pass
