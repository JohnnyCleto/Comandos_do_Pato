"""Persistencia de progresso, desbloqueio progressivo e preferencias de acessibilidade."""

import json
import os

from config import SAVE_FILE
from levels import GROUPS, PHASES

DEFAULT_ACCESSIBILITY = {
    'high_contrast': False,
    'large_text': False,
    'tts_enabled': False,
}

DEFAULT_AUDIO = {
    'music_volume': 0.5,
    'sfx_volume': 0.8,
}

DEFAULT_GAMEPLAY = {
    'fast_mode': False,
}


def format_time(seconds):
    if seconds is None:
        return '--:--'
    mins = int(seconds) // 60
    rem = seconds - mins * 60
    return f'{mins:02d}:{rem:04.1f}'


class ProgressStore:
    """Gerencia leitura, gravacao e migracao de progresso.json."""

    def __init__(self, save_file=SAVE_FILE, phases=PHASES, groups=GROUPS):
        self.save_file = save_file
        self.phases = phases
        self.groups = groups
        self.data = {
            'version': 2,
            'phases': {},
            'accessibility': dict(DEFAULT_ACCESSIBILITY),
            'audio': dict(DEFAULT_AUDIO),
            'gameplay': dict(DEFAULT_GAMEPLAY),
        }

    def load(self):
        default = {
            'version': 2,
            'phases': {},
            'accessibility': dict(DEFAULT_ACCESSIBILITY),
            'audio': dict(DEFAULT_AUDIO),
            'gameplay': dict(DEFAULT_GAMEPLAY),
        }
        if not os.path.exists(self.save_file):
            self.data = default
            return self.data
        try:
            with open(self.save_file, 'r', encoding='utf-8') as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                self.data = default
                return self.data

            old_version = raw.get('version', 1)
            # Migracao automatica de saves antigos (15 fases -> 24 fases)
            v1_map = {9: 12, 10: 13, 11: 14, 12: 18, 13: 19, 14: 20}
            raw_phases = raw.get('phases', {})
            clean_phases = {}
            if isinstance(raw_phases, dict):
                for k, v in raw_phases.items():
                    if not isinstance(v, dict):
                        continue
                    try:
                        idx = int(k)
                    except ValueError:
                        continue
                    if old_version < 2 and idx in v1_map:
                        idx = v1_map[idx]
                    if 0 <= idx < len(self.phases) and v.get('completed'):
                        bt = v.get('best_time')
                        bm = v.get('best_moves')
                        ba = v.get('best_attempts', 1)
                        if isinstance(bt, (int, float)) and isinstance(bm, int):
                            clean_phases[str(idx)] = {
                                'completed': True,
                                'best_time': round(float(bt), 1),
                                'best_moves': int(bm),
                                'best_attempts': int(ba) if isinstance(ba, int) and ba > 0 else 1,
                            }

            raw_acc = raw.get('accessibility', {})
            clean_acc = dict(DEFAULT_ACCESSIBILITY)
            if isinstance(raw_acc, dict):
                for key in clean_acc:
                    if isinstance(raw_acc.get(key), bool):
                        clean_acc[key] = raw_acc[key]

            raw_audio = raw.get('audio', {})
            clean_audio = dict(DEFAULT_AUDIO)
            if isinstance(raw_audio, dict):
                for key in clean_audio:
                    val = raw_audio.get(key)
                    if isinstance(val, (int, float)):
                        clean_audio[key] = round(max(0.0, min(1.0, float(val))), 2)

            raw_gameplay = raw.get('gameplay', {})
            clean_gameplay = dict(DEFAULT_GAMEPLAY)
            if isinstance(raw_gameplay, dict):
                if isinstance(raw_gameplay.get('fast_mode'), bool):
                    clean_gameplay['fast_mode'] = raw_gameplay['fast_mode']

            self.data = {
                'version': 2,
                'phases': clean_phases,
                'accessibility': clean_acc,
                'audio': clean_audio,
                'gameplay': clean_gameplay,
            }
            if not self.speed_2x_unlocked():
                self.data['gameplay']['fast_mode'] = False
            if old_version < 2:
                self.save()
        except (OSError, ValueError, TypeError):
            self.data = default
        return self.data

    def save(self):
        self.data['version'] = 2
        try:
            with open(self.save_file, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
        except OSError:
            pass

    def phase_record(self, idx):
        return self.data['phases'].get(str(idx))

    def is_completed(self, idx):
        rec = self.phase_record(idx)
        return bool(rec and rec.get('completed'))

    def main_indices(self):
        return [i for g in self.groups if not g.get('secret') for i in g['indices']]

    def secret_indices(self):
        return [i for g in self.groups if g.get('secret') for i in g['indices']]

    def main_completed_count(self):
        return sum(1 for i in self.main_indices() if self.is_completed(i))

    def secret_completed_count(self):
        return sum(1 for i in self.secret_indices() if self.is_completed(i))

    def all_main_completed(self):
        main = self.main_indices()
        return bool(main) and self.main_completed_count() == len(main)

    def secret_unlocked(self):
        return bool(self.secret_indices()) and self.all_main_completed()

    def is_unlocked(self, idx):
        grp = self.groups[self.phases[idx]['group']]
        if grp.get('secret') and not self.secret_unlocked():
            return False
        pos = grp['indices'].index(idx)
        if pos == 0:
            return True
        return self.is_completed(grp['indices'][pos - 1])

    def completed_count(self):
        return sum(1 for i in range(len(self.phases)) if self.is_completed(i))

    def group_completed_count(self, g_idx):
        return sum(1 for i in self.groups[g_idx]['indices'] if self.is_completed(i))

    def all_group_completed(self, g_idx):
        return self.group_completed_count(g_idx) == len(self.groups[g_idx]['indices'])

    def all_completed(self):
        return self.completed_count() == len(self.phases)

    def can_view_complete(self):
        return self.all_group_completed(0) or self.all_main_completed() or self.all_completed()

    def speed_2x_unlocked(self):
        return self.completed_count() >= 6

    def total_best_time(self):
        times = [self.phase_record(i)['best_time'] for i in range(len(self.phases)) if self.is_completed(i)]
        return round(sum(times), 1) if times else None

    def total_best_moves(self):
        moves = [self.phase_record(i)['best_moves'] for i in range(len(self.phases)) if self.is_completed(i)]
        return sum(moves) if moves else None

    def next_playable_in_group(self, g_idx):
        indices = self.groups[g_idx]['indices']
        for i in indices:
            if self.is_unlocked(i) and not self.is_completed(i):
                return i
        return indices[0]

    def record_victory(self, idx, elapsed_sec, moves_used, attempts_used):
        key = str(idx)
        prev = self.data['phases'].get(key)
        elapsed_sec = max(0.1, round(float(elapsed_sec), 1))
        if prev:
            rec = {
                'completed': True,
                'best_time': min(prev['best_time'], elapsed_sec),
                'best_moves': min(prev['best_moves'], moves_used),
                'best_attempts': min(prev.get('best_attempts', attempts_used), attempts_used),
            }
        else:
            rec = {
                'completed': True,
                'best_time': elapsed_sec,
                'best_moves': moves_used,
                'best_attempts': attempts_used,
            }
        self.data['phases'][key] = rec
        self.save()
        return rec

    def clear_progress(self):
        self.data['phases'] = {}
        self.data['gameplay'] = dict(DEFAULT_GAMEPLAY)
        self.save()

    def get_fast_mode(self):
        if not self.speed_2x_unlocked():
            return False
        gameplay = self.data.get('gameplay', DEFAULT_GAMEPLAY)
        return bool(gameplay.get('fast_mode', False))

    def set_fast_mode(self, enabled):
        val = bool(enabled) and self.speed_2x_unlocked()
        self.data.setdefault('gameplay', dict(DEFAULT_GAMEPLAY))['fast_mode'] = val
        self.save()
        return val

    def get_accessibility(self):
        return dict(self.data.get('accessibility', DEFAULT_ACCESSIBILITY))

    def set_accessibility(self, settings):
        self.data['accessibility'] = dict(settings)
        self.save()

    def get_audio(self):
        return dict(self.data.get('audio', DEFAULT_AUDIO))

    def set_audio(self, settings):
        self.data['audio'] = dict(settings)
        self.save()
