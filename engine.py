"""Motor logico puro de Comandos do Pato (independente do Pygame para facilitar testes e manutencao)."""

import math

from config import (
    DELTA,
    DIR_SPEECH,
    GRID_SIZE,
    ICE_DELAY_MS,
    INITIAL_DELAY_MS,
    MAX_QUEUE,
    SLIDE_ANIM_MS,
    SPLASH_ANIM_MS,
    STEP_DELAY_MS,
    TURN_ANIM_MS,
    WALK_ANIM_MS,
)
from levels import GROUPS, PHASES
from storage import format_time


def _ease_out_cubic(t):
    return 1.0 - (1.0 - t) ** 3


def _ease_in_out_cubic(t):
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


def expand(commands):
    """Expande a fila de comandos interpretando 'repeat' (Repetir 2x)."""
    result = []
    for i, cmd in enumerate(commands):
        if cmd == 'repeat':
            if result:
                result.append((result[-1][0], i))
        else:
            result.append((cmd, i))
    return result


class GameEngine:
    """Controla estado das fases, execucao de comandos, colisoes, vitoria e derrota."""

    def __init__(self, store, accessibility=None, sound=None, phases=PHASES, groups=GROUPS):
        self.store = store
        self.accessibility = accessibility
        self.sound = sound
        self.phases = phases
        self.groups = groups

        self.mode = 'menu'  # 'menu', 'game', 'complete'
        self.menu_group = 0
        self.confirm_reset = False

        self.phase = 0
        self.duck = list(self.phases[0]['start'])
        self.board = [row[:] for row in self.phases[0]['grid']]
        self.logs = set(self.phases[0]['logs'])
        self.grass = set(self.phases[0]['grass'])
        self.sliding = False
        self.slide_source = -1

        self.last_now_ms = 0
        self.anim_kind = 'idle'  # 'idle', 'walk', 'slide', 'turn', 'splash'
        self.anim_start_ms = 0
        self.anim_duration_ms = 0
        self.anim_from_pos = (float(self.duck[0]), float(self.duck[1]))
        self.anim_to_pos = (float(self.duck[0]), float(self.duck[1]))
        self.anim_from_angle = float(self.duck[2] * 90)
        self.anim_to_angle = float(self.duck[2] * 90)
        self.log_anim = None
        self.pending_death_reason = ''
        self.win_anim_start_ms = 0
        self.fx_list = []

        self.queue = []
        self.attempts = 0
        self.active = -1
        self.failed = -1
        self.running = False
        self.won = False
        self.dead = False
        self.death_reason = ''
        self.steps = []
        self.step_i = 0
        self.next_step = 0
        self.phase_elapsed_ms = 0
        self.last_win_time = None
        self.last_win_moves = None
        self.fast_mode = self.store.get_fast_mode()
        self.message = 'Monte a sequencia e clique em EXECUTAR.'

    @property
    def speed_multiplier(self):
        return 2 if (self.fast_mode and self.store.speed_2x_unlocked()) else 1

    def _scaled_ms(self, ms):
        return max(1, int(round(ms / self.speed_multiplier)))

    def sync_speed_unlock(self):
        if not self.store.speed_2x_unlocked():
            self.fast_mode = False

    def toggle_speed(self, now_ms=None):
        if not self.store.speed_2x_unlocked():
            self.fast_mode = False
            if not self.running and not self.won and not self.dead:
                self.message = 'Complete 6 fases para desbloquear a velocidade 2x.'
            self._speak('Complete 6 fases para desbloquear a velocidade 2x.')
            return False

        old_mult = self.speed_multiplier
        self.fast_mode = not (old_mult == 2)
        self.store.set_fast_mode(self.fast_mode)
        new_mult = self.speed_multiplier

        if self.running and now_ms is not None and not self.pending_death_reason and self.next_step > now_ms:
            remaining = self.next_step - now_ms
            scaled_rem = max(0, int(round(remaining * old_mult / new_mult)))
            anim_end = self.anim_start_ms + self.anim_duration_ms if self.anim_duration_ms > 0 else now_ms
            self.next_step = max(now_ms + scaled_rem, anim_end) if new_mult > old_mult else now_ms + scaled_rem

        if self.running:
            self.message = 'Executando comandos (2x)...' if new_mult == 2 else 'Executando comandos...'
        elif not self.won and not self.dead:
            self.message = f'Velocidade dos movimentos alterada para {new_mult}x.'
        self._speak('Velocidade 2x ativada.' if new_mult == 2 else 'Velocidade normal 1x ativada.')
        return True

    def _speak(self, text, force=False):
        if self.accessibility is not None:
            self.accessibility.speak(text, force=force)

    def _play_sound(self, name):
        if self.sound is not None:
            self.sound.play(name)

    def sync_music(self):
        """Sincroniza a musica de fundo conforme a tela/fase atual.

        - Menu / Conclusao (fora de fase): toca 'menu' (Harp) em loop.
        - Fases classicas (1-6) e secretas (25-30): toca 'classic' (Old City Theme) em loop.
        - Fases de vitoria-regia (7-12): toca 'lilypad' (Cleyton) em loop.
        - Fases de gelo (13-18): toca 'ice' (Snowfall) em loop.
        - Fases de tronco (19-24): toca 'logs' (Puzzle 1a) em loop.
        """
        if self.sound is None:
            return
        if self.mode != 'game':
            self.sound.play_music('menu')
            return
        group_tracks = {
            0: 'classic',
            1: 'lilypad',
            2: 'ice',
            3: 'logs',
            4: 'classic',
        }
        track = group_tracks.get(self.current_phase['group'])
        if track:
            self.sound.play_music(track)
        else:
            self.sound.stop_music()

    @property
    def current_phase(self):
        return self.phases[self.phase]

    def reset_board_state(self):
        p = self.current_phase
        self.duck = list(p['start'])
        self.board = [row[:] for row in p['grid']]
        self.logs = set(p['logs'])
        self.grass = set(p['grass'])
        self.sliding = False
        self.slide_source = -1
        self._reset_anim()

    def _reset_anim(self):
        self.anim_kind = 'idle'
        self.anim_start_ms = 0
        self.anim_duration_ms = 0
        self.anim_from_pos = (float(self.duck[0]), float(self.duck[1]))
        self.anim_to_pos = (float(self.duck[0]), float(self.duck[1]))
        self.anim_from_angle = float(self.duck[2] * 90)
        self.anim_to_angle = float(self.duck[2] * 90)
        self.log_anim = None
        self.pending_death_reason = ''
        self.fx_list = []

    def add_fx(self, kind, r, c, now_ms, duration_ms=420):
        self.fx_list.append(
            {
                'kind': kind,
                'r': float(r),
                'c': float(c),
                'start_ms': now_ms,
                'duration_ms': duration_ms,
            }
        )

    def get_active_fx(self, now_ms=None):
        """Retorna lista de (kind, r, c, progress_0_1) dos efeitos visuais ainda ativos."""
        if not self.fx_list:
            return []
        if now_ms is None:
            now_ms = self.last_now_ms
        active = []
        still_alive = []
        for fx in self.fx_list:
            dur = fx['duration_ms']
            raw_t = (now_ms - fx['start_ms']) / float(dur) if dur > 0 else 1.0
            if raw_t < 1.0:
                still_alive.append(fx)
                active.append((fx['kind'], fx['r'], fx['c'], max(0.0, raw_t)))
        self.fx_list = still_alive
        return active

    def _start_splash_anim(self, from_pos, water_pos, reason, now_ms):
        angle = float(self.duck[2] * 90)
        dur = self._scaled_ms(SPLASH_ANIM_MS)
        self.anim_kind = 'splash'
        self.anim_start_ms = now_ms
        self.anim_duration_ms = dur
        self.anim_from_pos = (float(from_pos[0]), float(from_pos[1]))
        self.anim_to_pos = (float(water_pos[0]), float(water_pos[1]))
        self.anim_from_angle = angle
        self.anim_to_angle = angle + 160.0
        self.log_anim = None
        self.sliding = False
        self.slide_source = -1
        self.pending_death_reason = reason
        self.next_step = now_ms + dur
        self._play_sound('watersplash')

    def get_splash_visual(self, now_ms=None):
        """Retorna (water_r, water_c, progress_0_1) durante a animacao de queda na agua, ou None."""
        if self.anim_kind != 'splash' or self.anim_duration_ms <= 0:
            return None
        if now_ms is None:
            now_ms = self.last_now_ms
        raw_t = (now_ms - self.anim_start_ms) / float(self.anim_duration_ms)
        t = max(0.0, min(1.0, raw_t))
        return (self.anim_to_pos[0], self.anim_to_pos[1], t)

    def _start_move_anim(self, old_pos, new_pos, now_ms, is_slide=False):
        angle = float(self.duck[2] * 90)
        self.anim_kind = 'slide' if is_slide else 'walk'
        self.anim_start_ms = now_ms
        self.anim_duration_ms = self._scaled_ms(SLIDE_ANIM_MS if is_slide else WALK_ANIM_MS)
        self.anim_from_pos = (float(old_pos[0]), float(old_pos[1]))
        self.anim_to_pos = (float(new_pos[0]), float(new_pos[1]))
        self.anim_from_angle = angle
        self.anim_to_angle = angle

    def _start_turn_anim(self, delta_deg, now_ms):
        cur_angle = self.anim_to_angle % 360.0
        self.anim_kind = 'turn'
        self.anim_start_ms = now_ms
        self.anim_duration_ms = self._scaled_ms(TURN_ANIM_MS)
        self.anim_from_pos = (float(self.duck[0]), float(self.duck[1]))
        self.anim_to_pos = (float(self.duck[0]), float(self.duck[1]))
        self.anim_from_angle = cur_angle
        self.anim_to_angle = cur_angle + float(delta_deg)
        self.log_anim = None

    def get_duck_visual(self, now_ms=None):
        """Retorna (row, col, angle_deg, hop_px, wobble_deg, is_sliding) interpolados."""
        if now_ms is None:
            now_ms = self.last_now_ms
        if self.anim_duration_ms <= 0 or self.anim_kind == 'idle':
            return (float(self.duck[0]), float(self.duck[1]), float(self.duck[2] * 90), 0.0, 0.0, False)

        raw_t = (now_ms - self.anim_start_ms) / float(self.anim_duration_ms)
        t = max(0.0, min(1.0, raw_t))
        if t >= 1.0:
            return (float(self.duck[0]), float(self.duck[1]), float(self.duck[2] * 90), 0.0, 0.0, False)

        if self.anim_kind == 'walk':
            e = _ease_out_cubic(t)
            r = self.anim_from_pos[0] + (self.anim_to_pos[0] - self.anim_from_pos[0]) * e
            c = self.anim_from_pos[1] + (self.anim_to_pos[1] - self.anim_from_pos[1]) * e
            hop = math.sin(math.pi * t) * 9.0
            wobble = math.sin(2.0 * math.pi * t) * 7.5
            return (r, c, self.anim_to_angle, hop, wobble, False)

        if self.anim_kind == 'slide':
            r = self.anim_from_pos[0] + (self.anim_to_pos[0] - self.anim_from_pos[0]) * t
            c = self.anim_from_pos[1] + (self.anim_to_pos[1] - self.anim_from_pos[1]) * t
            return (r, c, self.anim_to_angle, 0.0, 0.0, True)

        if self.anim_kind == 'turn':
            e = _ease_in_out_cubic(t)
            ang = self.anim_from_angle + (self.anim_to_angle - self.anim_from_angle) * e
            hop = math.sin(math.pi * t) * 5.0
            return (float(self.duck[0]), float(self.duck[1]), ang, hop, 0.0, False)

        if self.anim_kind == 'splash':
            # Primeira metade: cai para a casa da agua; segunda metade: afunda no local
            move_t = min(1.0, t / 0.45)
            e = _ease_out_cubic(move_t)
            r = self.anim_from_pos[0] + (self.anim_to_pos[0] - self.anim_from_pos[0]) * e
            c = self.anim_from_pos[1] + (self.anim_to_pos[1] - self.anim_from_pos[1]) * e
            ang = self.anim_from_angle + (self.anim_to_angle - self.anim_from_angle) * t
            hop = math.sin(math.pi * move_t) * 8.0 if t < 0.45 else -((t - 0.45) / 0.55) * 6.0
            return (r, c, ang, hop, 0.0, False)

        return (float(self.duck[0]), float(self.duck[1]), float(self.duck[2] * 90), 0.0, 0.0, False)

    def get_animated_log(self, now_ms=None):
        """Retorna ((vis_r, vis_c), target_rc, to_bridge) se houver tronco deslizando, ou None."""
        if not self.log_anim:
            return None
        if now_ms is None:
            now_ms = self.last_now_ms
        dur = self.log_anim['duration_ms']
        raw_t = (now_ms - self.log_anim['start_ms']) / float(dur) if dur > 0 else 1.0
        if raw_t >= 1.0:
            return None
        t = max(0.0, raw_t)
        e = _ease_out_cubic(t)
        fr, fc = self.log_anim['from']
        tr, tc = self.log_anim['to']
        return ((fr + (tr - fr) * e, fc + (tc - fc) * e), (int(tr), int(tc)), self.log_anim['to_bridge'])

    def phase1_hint(self):
        if not self.queue:
            return 'Dica: Clique 3 vezes em ANDAR para levar o pato ate a capivara.'
        if len(self.queue) < 3 and all(c == 'walk' for c in self.queue):
            return f'Dica: Adicione mais {3 - len(self.queue)} comando(s) ANDAR na fila.'
        if self.queue == ['walk', 'walk', 'walk']:
            return 'Dica: Sequencia pronta! Clique em EXECUTAR para ver o pato andar.'
        return 'Monte a sequencia e clique em EXECUTAR.'

    def reset(self, clear=True):
        self.reset_board_state()
        self.active = -1
        self.failed = -1
        self.running = False
        self.won = False
        self.dead = False
        self.death_reason = ''
        if clear:
            self.queue = []
            self.attempts = 0
            self.phase_elapsed_ms = 0
            self.last_win_time = None
            self.last_win_moves = None
        self.message = self.phase1_hint() if self.phase == 0 else 'Monte a sequencia e clique em EXECUTAR.'

    def change_phase(self, n):
        if not (0 <= n < len(self.phases)) or not self.store.is_unlocked(n):
            return False
        self.phase = n
        self.menu_group = self.phases[n]['group']
        self.mode = 'game'
        self.confirm_reset = False
        self.reset(clear=True)
        self.sync_music()
        self._speak(self.summary_text_for_reading())
        return True

    def open_menu(self):
        self.running = False
        self.dead = False
        self.sliding = False
        self.confirm_reset = False
        if self.groups[self.menu_group].get('secret') and not self.store.secret_unlocked():
            self.menu_group = 0
        self.mode = 'menu'
        self.sync_music()
        self._speak('Menu principal.')

    def open_complete(self):
        if self.store.can_view_complete():
            self.confirm_reset = False
            self.mode = 'complete'
            self.sync_music()
            self._speak(
                f'Tela de conclusao. Voce concluiu {self.store.completed_count()} '
                f'de {len(self.phases)} fases.'
            )

    def add_command(self, cmd):
        # A interface so envia os quatro comandos conhecidos. Validar tambem
        # aqui impede que uma integracao externa trave o loop com um comando desconhecido.
        if cmd not in ('walk', 'left', 'right', 'repeat'):
            return False
        if self.running or self.dead or self.won or len(self.queue) >= MAX_QUEUE:
            return False
        if cmd == 'repeat' and (not self.current_phase['repeat'] or not self.queue):
            return False
        self.queue.append(cmd)
        self.won = False
        self.message = self.phase1_hint() if self.phase == 0 else 'Comando adicionado.'
        return True

    def remove_command(self, index):
        if self.running or self.dead or self.won:
            return False
        if 0 <= index < len(self.queue):
            self.queue.pop(index)
            if self.failed == index:
                self.failed = -1
            elif self.failed > index:
                self.failed -= 1
            self.won = False
            if self.phase == 0:
                self.message = self.phase1_hint()
            return True
        return False

    def pop_last_command(self):
        if self.running or self.dead or not self.queue:
            return False
        removed_idx = len(self.queue) - 1
        self.queue.pop()
        if self.failed == removed_idx:
            self.failed = -1
        self.won = False
        self.message = self.phase1_hint() if self.phase == 0 else 'Ultimo comando removido.'
        return True

    def clear_queue(self):
        if self.running:
            return False
        self.queue = []
        self.failed = -1
        self.won = False
        self.message = self.phase1_hint() if self.phase == 0 else 'Fila limpa.'
        return True

    def update_timer(self, dt_ms):
        if self.mode == 'game' and not self.won:
            self.phase_elapsed_ms += dt_ms

    def start(self, now_ms=0):
        if self.running or self.dead or self.won or not self.queue:
            if not self.queue and not self.running and not self.dead:
                self.message = 'Adicione comandos antes de executar.'
                self._speak(self.message)
            return False
        self.reset_board_state()
        self.steps = expand(self.queue)
        self.step_i = 0
        self.next_step = now_ms + self._scaled_ms(INITIAL_DELAY_MS)
        self.attempts += 1
        self.failed = -1
        self.active = -1
        self.won = False
        self.running = True
        self.message = 'Executando comandos (2x)...' if self.speed_multiplier == 2 else 'Executando comandos...'
        self._speak('Executando comandos.')
        return True

    def complete_phase(self, now_ms=None):
        self.running = False
        self.sliding = False
        self.won = True
        self.active = -1
        self.win_anim_start_ms = self.last_now_ms if now_ms is None else now_ms
        self.last_win_time = max(0.1, round(self.phase_elapsed_ms / 1000.0, 1))
        self.last_win_moves = len(self.queue)
        was_speed_unlocked = self.store.speed_2x_unlocked()
        self.store.record_victory(self.phase, self.last_win_time, self.last_win_moves, self.attempts)
        just_unlocked_speed = (not was_speed_unlocked) and self.store.speed_2x_unlocked()
        main_end = len(self.store.main_indices()) - 1
        if self.phase == len(self.phases) - 1:
            self.message = (
                f'VITORIA! Tempo: {format_time(self.last_win_time)} | '
                f'Movimentos: {self.last_win_moves}. Clique em CONCLUIR JOGO.'
            )
        elif self.phase == main_end and self.store.secret_unlocked():
            self.message = (
                f'VITORIA! Modo Secreto liberado no menu! '
                f'Tempo: {format_time(self.last_win_time)} | Movimentos: {self.last_win_moves}.'
            )
        elif self.phase == main_end:
            self.message = (
                f'VITORIA! Tempo: {format_time(self.last_win_time)} | '
                f'Movimentos: {self.last_win_moves}. Clique em CONCLUIR JOGO.'
            )
        elif just_unlocked_speed:
            self.message = (
                f'VITORIA! Velocidade 2x liberada! '
                f'Tempo: {format_time(self.last_win_time)} | Movimentos: {self.last_win_moves}.'
            )
        else:
            self.message = (
                f'VITORIA! Tempo: {format_time(self.last_win_time)} | '
                f'Movimentos: {self.last_win_moves}. Clique em PROXIMA FASE.'
            )
        self._play_sound('levelcomplete')
        speed_speech = ' Velocidade 2x liberada!' if just_unlocked_speed else ''
        self._speak(
            f'Vitoria! O pato encontrou a capivara em {self.last_win_moves} comandos.{speed_speech}'
        )

    def sink_if_lilypad(self, r, c, now_ms=None, play_sound=True):
        if self.board[r][c] == 3:
            self.board[r][c] = 0
            ts = self.last_now_ms if now_ms is None else now_ms
            self.add_fx('lilypad_break', r, c, ts, duration_ms=self._scaled_ms(420))
            if play_sound:
                self._play_sound('lilypad_sink')

    def step_forward(self, source, now_ms=0, is_slide=False):
        p = self.current_phase
        old_r, old_c = self.duck[0], self.duck[1]
        dr, dc = DELTA[self.duck[2]]
        r = old_r + dr
        c = old_c + dc

        if not (0 <= r < GRID_SIZE and 0 <= c < GRID_SIZE):
            self.failed = source
            self.die('O pato escorregou para fora do mapa!' if is_slide else 'O pato saiu do mapa!')
            return

        if (r, c) in self.logs:
            if is_slide:
                self.failed = source
                self.die('O pato escorregou e bateu no tronco!')
                return
            lr, lc = r + dr, c + dc
            if not (0 <= lr < GRID_SIZE and 0 <= lc < GRID_SIZE):
                self.failed = source
                self.die('O tronco nao pode ser empurrado para fora do mapa!')
                return
            if (lr, lc) in self.logs or self.board[lr][lc] == 2:
                self.failed = source
                self.die('O tronco esta bloqueado e nao pode ser empurrado!')
                return
            if (lr, lc) == p['goal']:
                self.failed = source
                self.die('O tronco nao pode atingir a capivara!')
                return
            self.logs.remove((r, c))
            to_bridge = self.board[lr][lc] == 0
            if to_bridge:
                self.board[lr][lc] = 6  # tronco na agua vira ponte segura
                self._play_sound('lilypad_sink')
            else:
                self.logs.add((lr, lc))
            self.log_anim = {
                'from': (float(r), float(c)),
                'to': (float(lr), float(lc)),
                'to_bridge': to_bridge,
                'start_ms': now_ms,
                'duration_ms': self._scaled_ms(WALK_ANIM_MS),
            }
        else:
            self.log_anim = None

        if self.board[r][c] == 0:
            self.failed = source
            self.sink_if_lilypad(old_r, old_c, now_ms=now_ms, play_sound=False)
            reason = 'O pato escorregou e caiu na agua!' if is_slide else 'O pato caiu na agua!'
            self._start_splash_anim((old_r, old_c), (r, c), reason, now_ms)
            return
        if self.board[r][c] == 2:
            self._play_sound('tree_impact')
            if is_slide:
                # No gelo, bater na arvore freia o pato no bloco anterior para virar e continuar
                self.sliding = False
                self.slide_source = -1
                self.step_i += 1
                self.next_step = now_ms + self._scaled_ms(STEP_DELAY_MS)
                self.add_fx('tree_bump', r, c, now_ms, duration_ms=self._scaled_ms(260))
                return
            self.failed = source
            self.die('O pato bateu em um obstaculo!')
            return
        if (r, c) == p['goal'] and self.grass:
            self.failed = source
            self.die('Pegue o capim antes de encontrar a capivara!')
            return

        played_bridge_splash = bool(self.log_anim and self.log_anim['to_bridge'])
        self.sink_if_lilypad(old_r, old_c, now_ms=now_ms, play_sound=not played_bridge_splash)
        self.duck[0], self.duck[1] = r, c
        self._start_move_anim((old_r, old_c), (r, c), now_ms, is_slide=is_slide)
        # Um som por acao efetivamente realizada: empurrar tem prioridade
        # sobre o passo comum; colisao/queda nao reproduz passo de sucesso.
        if self.log_anim is not None:
            self._play_sound('log_push')
        elif is_slide:
            self._play_sound('ice_slide')
        else:
            self._play_sound('duck_step')
        if (r, c) in self.grass:
            self.grass.remove((r, c))
            self.add_fx('grass_pickup', r, c, now_ms, duration_ms=self._scaled_ms(440))

        if (r, c) == p['goal']:
            self.complete_phase(now_ms=now_ms)
            return

        if self.board[r][c] == 4:
            self.sliding = True
            self.slide_source = source
            self.next_step = now_ms + self._scaled_ms(ICE_DELAY_MS)
        else:
            self.sliding = False
            self.slide_source = -1
            self.step_i += 1
            self.next_step = now_ms + self._scaled_ms(STEP_DELAY_MS)

    def tick(self, now_ms=0):
        self.last_now_ms = now_ms
        if not self.running or now_ms < self.next_step:
            return
        if self.pending_death_reason:
            reason = self.pending_death_reason
            self.pending_death_reason = ''
            self.die(reason)
            return
        if self.sliding:
            self.step_forward(self.slide_source, now_ms=now_ms, is_slide=True)
            return
        p = self.current_phase
        if self.step_i >= len(self.steps):
            self.running = False
            self.active = -1
            if tuple(self.duck[:2]) == p['goal'] and not self.grass:
                self.complete_phase(now_ms=now_ms)
            else:
                self.die('A sequencia acabou antes de chegar na capivara.')
            return

        cmd, source = self.steps[self.step_i]
        self.active = source
        if cmd in ('left', 'right'):
            if self.board[self.duck[0]][self.duck[1]] == 3:
                self.failed = source
                r, c = self.duck[0], self.duck[1]
                self.sink_if_lilypad(r, c, now_ms=now_ms, play_sound=False)
                self._start_splash_anim((r, c), (r, c), 'O pato tentou virar na vitoria-regia e caiu na agua!', now_ms)
                return
            delta_deg = -90.0 if cmd == 'left' else 90.0
            self._start_turn_anim(delta_deg, now_ms)
            self._play_sound('duck_turn')
            self.duck[2] = (self.duck[2] - 1) % 4 if cmd == 'left' else (self.duck[2] + 1) % 4
            self.step_i += 1
            self.next_step = now_ms + self._scaled_ms(STEP_DELAY_MS)
        elif cmd == 'walk':
            self.step_forward(source, now_ms=now_ms, is_slide=False)
        else:
            # Defesa para filas modificadas diretamente (sem usar add_command).
            self.failed = source
            self.die('Comando invalido na sequencia!')

    def die(self, reason):
        self.running = False
        self.dead = True
        self.death_reason = reason
        self.reset_board_state()
        self.message = 'GAME OVER - ' + reason
        self._speak('Derrota. ' + reason)

    def retry(self):
        self.dead = False
        self.active = -1
        self.reset_board_state()
        if 0 <= self.failed < len(self.queue):
            self.message = f'Remova o comando {self.failed + 1} em vermelho e tente novamente.'
        else:
            self.message = 'Corrija os comandos e tente novamente.'
        self._speak(self.message)

    def next_preview_cell(self):
        """Retorna a proxima casa a frente do pato (usada pelo feedback visual de acessibilidade)."""
        dr, dc = DELTA[self.duck[2]]
        nr, nc = self.duck[0] + dr, self.duck[1] + dc
        if 0 <= nr < GRID_SIZE and 0 <= nc < GRID_SIZE:
            return (nr, nc)
        return None

    def summary_text_for_reading(self):
        """Gera texto claro e acessivel descrevendo a fase atual para leitura em voz alta."""
        p = self.current_phase
        d_txt = DIR_SPEECH[self.duck[2]]
        extra = ''
        if p['grass']:
            rest = len(self.grass)
            if rest > 0:
                extra = f' Falta pegar {rest} capim.'
            else:
                extra = ' Capim ja coletado.'
        return (
            f'{p["title"]}. {p["desc"]} '
            f'O pato esta virado para {d_txt}. '
            f'Fila com {len(self.queue)} comandos.{extra}'
        )

    def read_current_screen(self):
        if self.mode == 'game':
            if self.dead:
                self._speak(f'Game Over. {self.death_reason}', force=True)
            else:
                self._speak(self.summary_text_for_reading(), force=True)
        elif self.mode == 'complete':
            self._speak(
                f'Tela de conclusao. {self.store.completed_count()} de {len(self.phases)} fases concluidas.',
                force=True,
            )
        else:
            grp = self.groups[self.menu_group]
            self._speak(
                f'Menu principal. Aba {grp["title"]}. {grp["tip"]}',
                force=True,
            )
