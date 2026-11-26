"""Recursos de acessibilidade: alto contraste, texto ampliado e leitura em voz alta."""

import subprocess
import sys
import threading

from config import PALETTE_DEFAULT, PALETTE_HIGH_CONTRAST


class AccessibilityManager:
    """Gerencia preferencias de acessibilidade e leitura de tela assincrona (Windows SAPI)."""

    def __init__(self, store=None, enable_audio_io=True):
        self.store = store
        self.enable_audio_io = enable_audio_io
        saved = store.get_accessibility() if store else {}
        self.high_contrast = bool(saved.get('high_contrast', False))
        self.large_text = bool(saved.get('large_text', False))
        self.tts_enabled = bool(saved.get('tts_enabled', False))

        self.last_spoken = ''
        self._lock = threading.Lock()
        self._proc = None

    def _persist(self):
        if self.store is not None:
            self.store.set_accessibility(self.as_dict())

    def as_dict(self):
        return {
            'high_contrast': self.high_contrast,
            'large_text': self.large_text,
            'tts_enabled': self.tts_enabled,
        }

    @property
    def palette(self):
        return PALETTE_HIGH_CONTRAST if self.high_contrast else PALETTE_DEFAULT

    @property
    def font_multiplier(self):
        return 1.14 if self.large_text else 1.0

    def toggle_high_contrast(self):
        self.high_contrast = not self.high_contrast
        self._persist()
        if self.tts_enabled:
            self.speak('Alto contraste ativado.' if self.high_contrast else 'Alto contraste desativado.')
        return self.high_contrast

    def toggle_large_text(self):
        self.large_text = not self.large_text
        self._persist()
        if self.tts_enabled:
            self.speak('Texto ampliado ativado.' if self.large_text else 'Texto normal ativado.')
        return self.large_text

    def toggle_tts(self):
        self.tts_enabled = not self.tts_enabled
        self._persist()
        if self.tts_enabled:
            self.speak('Leitura em voz alta ativada.', force=True)
        else:
            self.stop_speaking()
        return self.tts_enabled

    def stop_speaking(self):
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                except OSError:
                    pass
            self._proc = None

    def speak(self, message, force=False):
        """Le uma mensagem em voz alta de forma assincrona usando Windows SAPI (sem travar o jogo)."""
        if not message:
            return
        if not (self.tts_enabled or force):
            return
        clean = str(message).strip()
        self.last_spoken = clean
        if not self.enable_audio_io or sys.platform != 'win32':
            return

        def _worker(text_to_say):
            self.stop_speaking()
            escaped = text_to_say.replace("'", "''")
            ps_script = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.Rate = 1; "
                f"$s.Speak('{escaped}')"
            )
            try:
                creation_flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
                proc = subprocess.Popen(
                    ['powershell', '-NoProfile', '-NonInteractive', '-Command', ps_script],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creation_flags,
                )
                with self._lock:
                    self._proc = proc
            except OSError:
                pass

        threading.Thread(target=_worker, args=(clean,), daemon=True).start()
