"""Suite de testes automatizados para Comandos do Pato.

Valida caminhos solucionaveis nas 30 fases, condicoes de vitoria e derrota,
mecanicas especiais (vitoria-regia, capim, gelo, tronco), persistencia/migracao,
acessibilidade e renderizacao headless.
"""

from collections import deque
import json
import os
import tempfile
import unittest

from accessibility import AccessibilityManager
from audio import MUSIC_FILES, SOUND_FILES, SoundManager
from config import (
    DELTA,
    GRID_SIZE,
    ICE_DELAY_MS,
    INITIAL_DELAY_MS,
    MAX_QUEUE,
    PALETTE_DEFAULT,
    PALETTE_HIGH_CONTRAST,
    SLIDE_ANIM_MS,
    SOUNDS_DIR,
    SPLASH_ANIM_MS,
    STEP_DELAY_MS,
    TURN_ANIM_MS,
    WALK_ANIM_MS,
    best_text_color,
    contrast_ratio,
)
from engine import GameEngine, expand
from levels import GROUPS, PHASES, fase
from storage import ProgressStore


def solve_phase_bfs(phase_data, max_steps=MAX_QUEUE):
    """Resolve uma fase com BFS no espaco de estados exato do motor do jogo.

    Retorna uma lista de comandos ('walk', 'left', 'right') com o menor numero
    de comandos ate a vitoria, ou None se nao houver solucao ate max_steps.
    """
    grid = phase_data['grid']
    sr, sc, sd = phase_data['start']
    goal = phase_data['goal']
    init_logs = frozenset(phase_data['logs'])
    init_grass = frozenset(phase_data['grass'])

    # Estado: (r, c, d, sunk_pads, bridges, logs, grass)
    start_state = (sr, sc, sd, frozenset(), frozenset(), init_logs, init_grass)
    queue = deque([(start_state, [])])
    visited = {start_state}

    def tile_at(r, c, sunk, bridges):
        if (r, c) in bridges:
            return 6
        if (r, c) in sunk:
            return 0
        return grid[r][c]

    while queue:
        state, path = queue.popleft()
        r, c, d, sunk, bridges, logs, grass = state

        if (r, c) == goal and not grass:
            return path
        if len(path) >= max_steps:
            continue

        cur_tile = tile_at(r, c, sunk, bridges)

        # 1) Curvas (proibidas sobre vitoria-regia fragil)
        if cur_tile != 3:
            for cmd, nd in (('left', (d - 1) % 4), ('right', (d + 1) % 4)):
                nxt = (r, c, nd, sunk, bridges, logs, grass)
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append((nxt, path + [cmd]))

        # 2) Andar (inclui empurrar tronco, afundar vitoria-regia, coletar capim e deslizar no gelo)
        dr, dc = DELTA[d]
        nr, nc = r + dr, c + dc
        if not (0 <= nr < GRID_SIZE and 0 <= nc < GRID_SIZE):
            continue

        n_sunk = set(sunk)
        n_bridges = set(bridges)
        n_logs = set(logs)
        n_grass = set(grass)

        if (nr, nc) in n_logs:
            lr, lc = nr + dr, nc + dc
            if not (0 <= lr < GRID_SIZE and 0 <= lc < GRID_SIZE):
                continue
            if (lr, lc) in n_logs or tile_at(lr, lc, n_sunk, n_bridges) == 2 or (lr, lc) == goal:
                continue
            n_logs.remove((nr, nc))
            if tile_at(lr, lc, n_sunk, n_bridges) == 0:
                n_bridges.add((lr, lc))
            else:
                n_logs.add((lr, lc))

        t = tile_at(nr, nc, n_sunk, n_bridges)
        if t in (0, 2):
            continue
        if (nr, nc) == goal and n_grass:
            continue

        if cur_tile == 3:
            n_sunk.add((r, c))

        cr, cc = nr, nc
        if (cr, cc) in n_grass:
            n_grass.remove((cr, cc))

        alive = True
        won_now = (cr, cc) == goal and not n_grass

        # Deslizamento continuo sobre gelo (4)
        slide_guard = 0
        while alive and not won_now and tile_at(cr, cc, n_sunk, n_bridges) == 4:
            slide_guard += 1
            if slide_guard > GRID_SIZE * GRID_SIZE:
                alive = False
                break
            sr2, sc2 = cr + dr, cc + dc
            if not (0 <= sr2 < GRID_SIZE and 0 <= sc2 < GRID_SIZE):
                alive = False
                break
            if (sr2, sc2) in n_logs:
                alive = False
                break
            st = tile_at(sr2, sc2, n_sunk, n_bridges)
            if st == 0:
                alive = False
                break
            if st == 2:
                # No gelo, bater na arvore para o pato na casa de gelo anterior
                break
            if (sr2, sc2) == goal and n_grass:
                alive = False
                break
            cr, cc = sr2, sc2
            if (cr, cc) in n_grass:
                n_grass.remove((cr, cc))
            if (cr, cc) == goal and not n_grass:
                won_now = True
                break

        if not alive:
            continue

        nxt = (
            cr,
            cc,
            d,
            frozenset(n_sunk),
            frozenset(n_bridges),
            frozenset(n_logs),
            frozenset(n_grass),
        )
        if won_now:
            return path + ['walk']
        if nxt not in visited:
            visited.add(nxt)
            queue.append((nxt, path + ['walk']))

    return None


def run_engine_to_completion(engine, commands, max_ticks=300):
    """Enfileira comandos no GameEngine e avanca o relogio virtual ate terminar."""
    engine.clear_queue()
    for cmd in commands:
        added = engine.add_command(cmd)
        assert added, f'Falha ao adicionar comando {cmd!r} na fila'
    started = engine.start(now_ms=0)
    assert started, 'GameEngine.start() retornou False'
    now = 0
    ticks = 0
    while engine.running and ticks < max_ticks:
        now = max(now + 10, engine.next_step)
        engine.update_timer(100)
        engine.tick(now_ms=now)
        ticks += 1
    assert not engine.running, 'Execucao nao encerrou dentro do limite de ticks'
    return engine


class BaseTempStoreTest(unittest.TestCase):
    """Base de testes com arquivo de progresso temporario e TTS sem audio real."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.save_path = os.path.join(self._tmpdir.name, 'progresso_test.json')
        self.store = ProgressStore(save_file=self.save_path)
        self.store.load()
        self.acc = AccessibilityManager(store=self.store, enable_audio_io=False)
        self.sound = SoundManager(store=self.store, enable_audio_io=False)
        self.engine = GameEngine(store=self.store, accessibility=self.acc, sound=self.sound)

    def tearDown(self):
        self.acc.stop_speaking()
        self._tmpdir.cleanup()

    def unlock_all_phases(self):
        for i in range(len(PHASES)):
            self.store.data['phases'][str(i)] = {
                'completed': True,
                'best_time': 10.0,
                'best_moves': 10,
                'best_attempts': 1,
            }


class TestLevelDefinitionsAndPaths(BaseTempStoreTest):
    """Valida a integridade estrutural e caminhos solucionaveis das 30 fases (24 principais + 6 secretas)."""

    def test_groups_and_phase_counts(self):
        self.assertEqual(len(GROUPS), 5)
        self.assertEqual(len(PHASES), 30)
        all_indices = [idx for g in GROUPS for idx in g['indices']]
        self.assertEqual(all_indices, list(range(30)))
        for g_idx, grp in enumerate(GROUPS):
            self.assertEqual(len(grp['indices']), 6)
            for p_idx in grp['indices']:
                ph = PHASES[p_idx]
                self.assertEqual(ph['group'], g_idx)
                self.assertEqual(len(ph['grid']), GRID_SIZE)
                for row in ph['grid']:
                    self.assertEqual(len(row), GRID_SIZE)
                sr, sc, sd = ph['start']
                gr, gc = ph['goal']
                self.assertIn(sd, (0, 1, 2, 3))
                self.assertIn(ph['grid'][sr][sc], (1, 3, 6))
                self.assertIn(ph['grid'][gr][gc], (1, 3, 6))
                self.assertNotEqual((sr, sc), (gr, gc))

        # Fase 1 nao usa repetir; demais fases permitem
        self.assertFalse(PHASES[0]['repeat'])
        for i in range(1, len(PHASES)):
            self.assertTrue(PHASES[i]['repeat'])

        # Todas as 6 fases classicas comecam olhando para Leste (1)
        for i in range(6):
            self.assertEqual(PHASES[i]['start'][2], 1)

    def test_mechanic_tiles_present_in_each_group(self):
        # Grupo 1 (Fases 7-12): vitoria-regia (3) + capim (7), Fase 12 com 2 capins
        for idx in range(6, 12):
            ph = PHASES[idx]
            has_lilypad = any(cell == 3 for row in ph['grid'] for cell in row)
            self.assertTrue(has_lilypad, f'Fase {idx + 1} sem vitoria-regia')
            self.assertGreaterEqual(len(ph['grass']), 1, f'Fase {idx + 1} sem capim')
        self.assertEqual(len(PHASES[11]['grass']), 2)

        # Grupo 2 (Fases 13-18): gelo (4)
        for idx in range(12, 18):
            ph = PHASES[idx]
            has_ice = any(cell == 4 for row in ph['grid'] for cell in row)
            self.assertTrue(has_ice, f'Fase {idx + 1} sem gelo')

        # Grupo 3 (Fases 19-24): tronco (5)
        for idx in range(18, 24):
            ph = PHASES[idx]
            self.assertGreaterEqual(len(ph['logs']), 1, f'Fase {idx + 1} sem tronco')

        # Grupo 4 (Fases Secretas 25-30): misturas hibridas
        has_tile = lambda idx, t: any(cell == t for row in PHASES[idx]['grid'] for cell in row)
        # F25: regia + gelo
        self.assertTrue(has_tile(24, 3) and has_tile(24, 4) and len(PHASES[24]['grass']) >= 1)
        # F26: gelo + madeira
        self.assertTrue(has_tile(25, 4) and len(PHASES[25]['logs']) >= 1)
        # F27: madeira + regia
        self.assertTrue(has_tile(26, 3) and len(PHASES[26]['logs']) >= 1 and len(PHASES[26]['grass']) >= 1)
        # F28, F29, F30: os 3 elementos novos juntos
        for idx in (27, 28, 29):
            self.assertTrue(
                has_tile(idx, 3) and has_tile(idx, 4) and len(PHASES[idx]['logs']) >= 1 and len(PHASES[idx]['grass']) >= 1,
                f'Fase secreta {idx + 1} deveria misturar regia, gelo e tronco',
            )
        self.assertEqual(len(PHASES[29]['grass']), 2)

    def test_classic_phases_exact_optimal_lengths(self):
        expected = [3, 9, 11, 14, 18, 20]
        for idx, exp_len in enumerate(expected):
            path = solve_phase_bfs(PHASES[idx])
            self.assertIsNotNone(path, f'Fase {idx + 1} sem solucao')
            self.assertEqual(len(path), exp_len, f'Fase {idx + 1}: esperado {exp_len}, obtido {len(path)}')

    def test_all_30_phases_have_valid_path_and_win_in_engine(self):
        """Valida via BFS e reproduz no GameEngine a vitoria de todas as 30 fases (24 principais + 6 secretas)."""
        for g_idx, grp in enumerate(GROUPS):
            for p_idx in grp['indices']:
                ph = PHASES[p_idx]
                path = solve_phase_bfs(ph, max_steps=MAX_QUEUE)
                self.assertIsNotNone(path, f'Fase {p_idx + 1} ({ph["title"]}) nao tem solucao <= {MAX_QUEUE} comandos')
                self.assertLessEqual(len(path), MAX_QUEUE)

                # Verifica desbloqueio progressivo ao concluir cada fase do grupo
                self.assertTrue(
                    self.store.is_unlocked(p_idx),
                    f'Fase {p_idx + 1} deveria estar desbloqueada no grupo {g_idx}',
                )
                self.assertTrue(self.engine.change_phase(p_idx))
                run_engine_to_completion(self.engine, path)

                self.assertTrue(self.engine.won, f'Fase {p_idx + 1} nao venceu com caminho BFS')
                self.assertFalse(self.engine.dead, f'Fase {p_idx + 1} morreu com caminho BFS')
                self.assertEqual(tuple(self.engine.duck[:2]), ph['goal'])
                self.assertEqual(len(self.engine.grass), 0)
                self.assertTrue(self.store.is_completed(p_idx))
                self.assertEqual(self.store.phase_record(p_idx)['best_moves'], len(path))

        self.assertTrue(self.store.all_main_completed())
        self.assertTrue(self.store.secret_unlocked())
        self.assertTrue(self.store.all_completed())
        self.assertEqual(self.store.completed_count(), 30)


class TestVictoryAndDefeatConditions(BaseTempStoreTest):
    """Valida condicoes de vitoria, derrota, fila de comandos e repeticao."""

    def test_phase1_hints_victory_and_unlock_phase2(self):
        self.engine.change_phase(0)
        self.assertIn('3 vezes em ANDAR', self.engine.message)
        self.engine.add_command('walk')
        self.assertIn('mais 2', self.engine.message)
        self.engine.add_command('walk')
        self.assertIn('mais 1', self.engine.message)
        self.engine.add_command('walk')
        self.assertIn('EXECUTAR', self.engine.message)

        self.assertFalse(self.store.is_unlocked(1))
        run_engine_to_completion(self.engine, ['walk', 'walk', 'walk'])
        self.assertTrue(self.engine.won)
        self.assertTrue(self.store.is_completed(0))
        self.assertTrue(self.store.is_unlocked(1))

    def test_empty_queue_cannot_start(self):
        self.engine.change_phase(0)
        self.assertFalse(self.engine.start(now_ms=0))
        self.assertIn('Adicione comandos', self.engine.message)

    def test_invalid_commands_are_rejected_and_cannot_stall_execution(self):
        self.engine.change_phase(0)
        self.assertFalse(self.engine.add_command('teleport'))
        self.assertFalse(self.engine.add_command(None))
        self.assertEqual(self.engine.queue, [])

        # Incluso um comando inserido diretamente na fila deve terminar em
        # Game Over, em vez de deixar o pato em execucao infinita.
        self.engine.queue = ['teleport']
        self.assertTrue(self.engine.start(now_ms=0))
        self.engine.tick(now_ms=self.engine.next_step)
        self.assertFalse(self.engine.running)
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.engine.failed, 0)
        self.assertIn('invalido', self.engine.death_reason)

    def test_pop_last_command_removes_only_last_item(self):
        self.engine.change_phase(0)
        self.assertFalse(self.engine.pop_last_command())

        self.engine.add_command('walk')
        self.engine.add_command('left')
        self.engine.add_command('right')
        self.assertEqual(self.engine.queue, ['walk', 'left', 'right'])

        self.assertTrue(self.engine.pop_last_command())
        self.assertEqual(self.engine.queue, ['walk', 'left'])

        self.assertTrue(self.engine.pop_last_command())
        self.assertEqual(self.engine.queue, ['walk'])

        self.assertTrue(self.engine.pop_last_command())
        self.assertEqual(self.engine.queue, [])
        self.assertFalse(self.engine.pop_last_command())

    def test_sequence_ends_before_goal_triggers_defeat(self):
        self.engine.change_phase(0)
        run_engine_to_completion(self.engine, ['walk', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertFalse(self.engine.won)
        self.assertIn('acabou antes de chegar', self.engine.death_reason)

    def test_fall_into_water_marks_failed_index(self):
        self.engine.change_phase(0)
        run_engine_to_completion(self.engine, ['left', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.engine.failed, 1)
        self.assertIn('agua', self.engine.death_reason)

    def test_hit_tree_obstacle_triggers_defeat(self):
        self.unlock_all_phases()
        # Fase 3: pato em (3, 0) olhando Leste; arvore em (3, 2)
        self.engine.change_phase(2)
        run_engine_to_completion(self.engine, ['walk', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.engine.failed, 1)
        self.assertIn('obstaculo', self.engine.death_reason)

    def test_exit_map_bounds_triggers_defeat(self):
        self.engine.change_phase(0)
        # Pato em (2, 0) olhando Leste -> vira 2x para Oeste e anda para fora do mapa
        run_engine_to_completion(self.engine, ['left', 'left', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.engine.failed, 2)
        self.assertIn('saiu do mapa', self.engine.death_reason)

    def test_retry_preserves_queue_and_resets_state(self):
        self.engine.change_phase(0)
        run_engine_to_completion(self.engine, ['left', 'walk'])
        self.assertTrue(self.engine.dead)
        self.engine.retry()
        self.assertFalse(self.engine.dead)
        self.assertEqual(self.engine.failed, 1)
        self.assertEqual(self.engine.queue, ['left', 'walk'])
        self.assertEqual(self.engine.duck, list(PHASES[0]['start']))

    def test_failed_command_stays_red_until_removed(self):
        # 1) Erro no meio da fila (indice 1) mantem vermelho ao limpar comandos posteriores com LIMPAR
        self.engine.change_phase(0)
        run_engine_to_completion(self.engine, ['left', 'walk', 'right', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.engine.failed, 1)

        self.engine.retry()
        self.assertEqual(self.engine.failed, 1)

        # Adicionar novo comando nao apaga o erro
        self.engine.add_command('walk')
        self.assertEqual(self.engine.failed, 1)

        # Remover comandos depois do erro mantem o indice 1 em vermelho
        self.engine.pop_last_command()  # remove indice 4
        self.assertEqual(self.engine.failed, 1)
        self.engine.pop_last_command()  # remove indice 3
        self.assertEqual(self.engine.failed, 1)
        self.engine.pop_last_command()  # remove indice 2
        self.assertEqual(self.engine.failed, 1)

        # Remover exatamente o comando com erro (indice 1) limpa o destaque vermelho
        self.engine.pop_last_command()  # remove indice 1
        self.assertEqual(self.engine.failed, -1)

        # 2) Remover um comando ANTES do erro ajusta o indice vermelho para acompanhar o comando errado
        self.engine.change_phase(0)
        run_engine_to_completion(self.engine, ['walk', 'left', 'walk', 'right'])
        self.assertEqual(self.engine.failed, 2)
        self.engine.retry()
        self.engine.remove_command(0)  # erro move de indice 2 para indice 1
        self.assertEqual(self.engine.failed, 1)
        self.engine.remove_command(2)  # remove depois do erro; erro segue no indice 1
        self.assertEqual(self.engine.failed, 1)
        self.engine.remove_command(1)  # remove o proprio comando que deu erro
        self.assertEqual(self.engine.failed, -1)

    def test_expand_repeat_and_queue_limit(self):
        self.assertEqual(
            expand(['repeat', 'walk', 'repeat', 'right', 'repeat']),
            [('walk', 1), ('walk', 2), ('right', 3), ('right', 4)],
        )
        # Repeat desabilitado na Fase 1
        self.engine.change_phase(0)
        self.engine.add_command('walk')
        self.assertFalse(self.engine.add_command('repeat'))

        # Repeat habilitado na Fase 2, mas bloqueado se fila estiver vazia
        self.unlock_all_phases()
        self.engine.change_phase(1)
        self.assertFalse(self.engine.add_command('repeat'))
        self.assertTrue(self.engine.add_command('walk'))
        self.assertTrue(self.engine.add_command('repeat'))

        # Limite maximo de 20 comandos
        while len(self.engine.queue) < MAX_QUEUE:
            self.assertTrue(self.engine.add_command('walk'))
        self.assertEqual(len(self.engine.queue), MAX_QUEUE)
        self.assertFalse(self.engine.add_command('walk'))

    def test_repeat_command_wins_phase2(self):
        self.unlock_all_phases()
        # Fase 2 caminho curto: 3x walk (4,3), left, 3x walk (1,3), right, walk (1,4)
        self.engine.change_phase(1)
        cmds = ['walk', 'repeat', 'walk', 'left', 'walk', 'repeat', 'walk', 'right', 'walk']
        run_engine_to_completion(self.engine, cmds)
        self.assertTrue(self.engine.won)

    def test_duck_walk_turn_and_slide_animations(self):
        # 1) Deslocamento suave com salto (walk) na Fase 1
        self.engine.change_phase(0)
        self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        t0 = self.engine.next_step
        self.engine.tick(now_ms=t0)  # move de (2,0) para (2,1)
        r_mid, c_mid, ang_mid, hop_mid, _, sliding_mid = self.engine.get_duck_visual(now_ms=t0 + 160)
        self.assertAlmostEqual(r_mid, 2.0, places=3)
        self.assertGreater(c_mid, 0.2)
        self.assertLess(c_mid, 1.0)
        self.assertGreater(hop_mid, 0.0)
        self.assertFalse(sliding_mid)
        self.assertAlmostEqual(ang_mid, 90.0, places=3)

        r_end, c_end, _, hop_end, _, _ = self.engine.get_duck_visual(now_ms=t0 + 400)
        self.assertEqual((r_end, c_end), (2.0, 1.0))
        self.assertEqual(hop_end, 0.0)

        # 2) Rotacao suave pelo menor arco (Leste 90 -> Norte 0 -> Oeste -90)
        self.engine.change_phase(0)
        self.engine.add_command('left')
        self.engine.add_command('left')
        self.engine.start(now_ms=0)
        t1 = self.engine.next_step
        self.engine.tick(now_ms=t1)  # Leste (90) -> Norte (0)
        _, _, ang1, hop1, _, _ = self.engine.get_duck_visual(now_ms=t1 + 130)
        self.assertAlmostEqual(ang1, 45.0, places=1)
        self.assertGreater(hop1, 0.0)

        t2 = self.engine.next_step
        self.engine.tick(now_ms=t2)  # Norte (0) -> Oeste (-90, sem dar volta de 270)
        _, _, ang2, _, _, _ = self.engine.get_duck_visual(now_ms=t2 + 130)
        self.assertAlmostEqual(ang2, -45.0, places=1)

        # 3) Deslizamento liso no gelo (sem pulo e is_sliding=True) + parada na arvore
        self.engine.change_phase(12)  # Fase 13: (3,0) -> (3,1),(3,2),(3,3) gelo -> arvore em (3,4)
        self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        ts1 = self.engine.next_step
        self.engine.tick(now_ms=ts1)  # entra no gelo (3,1)
        ts2 = self.engine.next_step
        self.engine.tick(now_ms=ts2)  # desliza para (3,2)
        _, c_sl, _, hop_sl, _, is_sl = self.engine.get_duck_visual(now_ms=ts2 + 100)
        self.assertTrue(is_sl)
        self.assertEqual(hop_sl, 0.0)
        self.assertGreater(c_sl, 1.0)
        self.assertLess(c_sl, 2.0)

        # 4) Empurrao animado do tronco na Fase 19
        self.engine.change_phase(18)
        self.engine.add_command('walk')
        self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        tl1 = self.engine.next_step
        self.engine.tick(now_ms=tl1)  # (3,0) -> (3,1)
        tl2 = self.engine.next_step
        self.engine.tick(now_ms=tl2)  # empurra tronco (3,2) -> (3,3)
        log_vis = self.engine.get_animated_log(now_ms=tl2 + 160)
        self.assertIsNotNone(log_vis)
        (lr, lc), target_rc, to_bridge = log_vis
        self.assertEqual(target_rc, (3, 3))
        self.assertFalse(to_bridge)
        self.assertGreater(lc, 2.0)
        self.assertLess(lc, 3.0)

        # 5) Animacao de cair na agua (splash) antes do Game Over
        self.engine.change_phase(0)
        self.engine.add_command('left')
        self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        t_left = self.engine.next_step
        self.engine.tick(now_ms=t_left)
        t_fall = self.engine.next_step
        self.engine.tick(now_ms=t_fall)  # entra na animacao de splash antes do Game Over
        self.assertFalse(self.engine.dead)
        self.assertTrue(self.engine.running)
        splash = self.engine.get_splash_visual(now_ms=t_fall + 260)
        self.assertIsNotNone(splash)
        self.assertEqual((splash[0], splash[1]), (1.0, 0.0))
        self.assertGreater(splash[2], 0.3)

        # Ao concluir a animacao de splash, dispara o Game Over normalmente
        self.engine.tick(now_ms=self.engine.next_step)
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.engine.failed, 1)
        self.assertIn('agua', self.engine.death_reason)

        # 6) Efeitos de quebra da vitoria-regia e coleta do capim na Fase 7
        self.engine.change_phase(6)
        for _ in range(3):
            self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        t_s1 = self.engine.next_step
        self.engine.tick(now_ms=t_s1)  # entra em (4,1) vitoria-regia
        t_s2 = self.engine.next_step
        self.engine.tick(now_ms=t_s2)  # sai de (4,1) -> quebra vitoria-regia
        fx_break = self.engine.get_active_fx(now_ms=t_s2 + 150)
        self.assertTrue(any(k == 'lilypad_break' and (r, c) == (4.0, 1.0) for k, r, c, _ in fx_break))

        t_s3 = self.engine.next_step
        self.engine.tick(now_ms=t_s3)  # pisa em (4,3) -> coleta capim e quebra (4,2)
        fx_both = self.engine.get_active_fx(now_ms=t_s3 + 150)
        kinds = {k for k, _, _, _ in fx_both}
        self.assertIn('lilypad_break', kinds)
        self.assertIn('grass_pickup', kinds)
        # Apos a duracao, efeitos expiram automaticamente
        self.assertEqual(self.engine.get_active_fx(now_ms=t_s3 + 600), [])


class TestSpecialMechanics(BaseTempStoreTest):
    """Valida as regras especificas de vitoria-regia, capim, gelo e tronco."""

    def test_turning_on_lilypad_kills_duck(self):
        # Fase 7 (indice 6) e a primeira do grupo Vitoria-regia, ja desbloqueada
        self.engine.change_phase(6)
        # (4,0) -> walk -> (4,1) que e vitoria-regia (3) -> tentar virar esquerda
        run_engine_to_completion(self.engine, ['walk', 'left'])
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.engine.failed, 1)
        self.assertIn('vitoria-regia', self.engine.death_reason)

    def test_lilypad_sinks_and_blocks_return(self):
        self.engine.change_phase(6)
        # Vai reto sobre (4,1) e (4,2) ate ilha (4,3) com capim, vira 180 graus e tenta voltar em (4,2) ja afundada
        run_engine_to_completion(self.engine, ['walk', 'walk', 'walk', 'left', 'left', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.engine.failed, 5)
        self.assertIn('agua', self.engine.death_reason)

    def test_goal_blocked_without_grass_single_and_double(self):
        # Fase sintetica com 1 capim ao lado e capivara direto na frente
        custom_phase = fase(
            'Teste Capim',
            'Pegue o capim antes.',
            ['000000', '000000', '111700', '000000', '000000', '000000'],
            (2, 0, 1),
            (2, 2),
            True,
            0,
        )
        custom_groups = [dict(label='T', title='T', tip='T', indices=[0])]
        store = ProgressStore(save_file=self.save_path, phases=[custom_phase], groups=custom_groups)
        eng = GameEngine(store=store, accessibility=self.acc, phases=[custom_phase], groups=custom_groups)
        eng.change_phase(0)
        run_engine_to_completion(eng, ['walk', 'walk'])
        self.assertTrue(eng.dead)
        self.assertIn('capim', eng.death_reason.lower())

        # Fase com 2 capins: pegar apenas 1 e tentar ir na capivara deve falhar
        two_grass = fase(
            'Teste 2 Capins',
            'Pegue os 2 capins.',
            ['000000', '000000', '171170', '000000', '000000', '000000'],
            (2, 0, 1),
            (2, 3),
            True,
            0,
        )
        store2 = ProgressStore(save_file=self.save_path, phases=[two_grass], groups=custom_groups)
        eng2 = GameEngine(store=store2, accessibility=self.acc, phases=[two_grass], groups=custom_groups)
        eng2.change_phase(0)
        # Pega apenas o 1o capim em (2,1) e tenta pisar na capivara em (2,3)
        run_engine_to_completion(eng2, ['walk', 'walk', 'walk'])
        self.assertTrue(eng2.dead)
        self.assertEqual(len(eng2.grass), 2)  # die() reseta o tabuleiro
        self.assertIn('capim', eng2.death_reason.lower())

        # Fase 9 (indice 8): virar na casa (0,1) e ir direto a capivara sem pegar o capim deve dar Game Over
        self.unlock_all_phases()
        self.engine.change_phase(8)
        self.assertEqual(PHASES[8]['grid'][0][1], 1)
        run_engine_to_completion(self.engine, ['walk', 'right', 'walk', 'walk', 'left', 'walk', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.engine.failed, 6)
        self.assertIn('capim', self.engine.death_reason.lower())

    def test_ice_slides_until_tree_stops_and_can_turn_or_fall_in_water(self):
        # Fase 13 (indice 12): inicio (3,0) Leste, (3,1..3)=4, arvore em (3,4)=2
        # 1) Bate na arvore (3,4), para vivo em (3,3), dispara fx tree_bump, vira Norte e vence!
        self.engine.change_phase(12)
        self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        now = 0
        for _ in range(4):  # (3,1), (3,2), (3,3), bate em (3,4) e para
            now = self.engine.next_step
            self.engine.tick(now_ms=now)
        self.assertEqual(self.engine.duck[:2], [3, 3])
        self.assertFalse(self.engine.sliding)
        self.assertFalse(self.engine.dead)
        bump_fx = self.engine.get_active_fx(now_ms=now + 100)
        self.assertTrue(any(k == 'tree_bump' and (r, c) == (3.0, 4.0) for k, r, c, _ in bump_fx))

        # Sequencia completa usando 2 arvores-batente vence a Fase 13
        self.engine.change_phase(12)
        run_engine_to_completion(self.engine, ['walk', 'left', 'walk', 'right', 'walk'])
        self.assertTrue(self.engine.won)

        # 2) Virar para o lado errado (Sul em (3,3)) cai na agua (4,3)=0
        self.engine.change_phase(12)
        run_engine_to_completion(self.engine, ['walk', 'right', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertIn('agua', self.engine.death_reason)

    def test_log_bridge_and_blocked_push_rules(self):
        # Fase 19 (indice 18): empurrar tronco (3,2) direto para Leste bate na arvore (3,4)
        self.engine.change_phase(18)
        run_engine_to_completion(self.engine, ['walk', 'walk', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertIn('bloqueado', self.engine.death_reason)

        # Fase 19: contornar por baixo e empurrar (3,2) para Norte na agua (2,2) cria ponte (6) e vence
        self.engine.change_phase(18)
        cmds = ['walk', 'right', 'walk', 'left', 'walk', 'left', 'walk', 'walk', 'walk']
        run_engine_to_completion(self.engine, cmds)
        self.assertTrue(self.engine.won)
        self.assertEqual(self.engine.board[2][2], 6)

        # Empurrar tronco contra a capivara deve falhar
        capy_log = fase(
            'Teste Tronco Capivara',
            'Nao esmague a capivara.',
            ['000000', '000000', '151000', '000000', '000000', '000000'],
            (2, 0, 1),
            (2, 2),
            True,
            0,
        )
        grp = [dict(label='T', title='T', tip='T', indices=[0])]
        st = ProgressStore(save_file=self.save_path, phases=[capy_log], groups=grp)
        eng = GameEngine(store=st, accessibility=self.acc, phases=[capy_log], groups=grp)
        eng.change_phase(0)
        run_engine_to_completion(eng, ['walk'])
        self.assertTrue(eng.dead)
        self.assertIn('capivara', eng.death_reason)

        # Empurrar tronco para fora do mapa deve falhar
        edge_log = fase(
            'Teste Tronco Borda',
            'Nao jogue fora do mapa.',
            ['000000', '000000', '000115', '000000', '000000', '000000'],
            (2, 4, 1),
            (2, 3),
            True,
            0,
        )
        st2 = ProgressStore(save_file=self.save_path, phases=[edge_log], groups=grp)
        eng2 = GameEngine(store=st2, accessibility=self.acc, phases=[edge_log], groups=grp)
        eng2.change_phase(0)
        run_engine_to_completion(eng2, ['walk'])
        self.assertTrue(eng2.dead)
        self.assertIn('fora do mapa', eng2.death_reason)

    def test_double_bridge_mechanic_phase21(self):
        self.unlock_all_phases()
        self.engine.change_phase(20)  # Fase 21
        path = solve_phase_bfs(PHASES[20])
        self.assertIsNotNone(path)
        run_engine_to_completion(self.engine, path)
        self.assertTrue(self.engine.won)
        self.assertEqual(self.engine.board[2][3], 6)
        self.assertEqual(self.engine.board[2][4], 6)

    def test_triple_bridge_chain_phase24(self):
        self.unlock_all_phases()
        self.engine.change_phase(23)  # Fase 24 (Mestre)
        path = solve_phase_bfs(PHASES[23])
        self.assertIsNotNone(path)
        self.assertEqual(len(path), 20)
        run_engine_to_completion(self.engine, path)
        self.assertTrue(self.engine.won)
        self.assertEqual(self.engine.board[3][2], 6)
        self.assertEqual(self.engine.board[2][2], 6)
        self.assertEqual(self.engine.board[2][3], 6)
        self.assertEqual(len(self.engine.logs), 0)


class TestPersistenceAndAccessibility(BaseTempStoreTest):
    """Valida persistencia, migracao v1->v2 e recursos de acessibilidade."""

    def test_progress_save_load_records_and_clear(self):
        # Primeira fase de cada grupo principal comeca desbloqueada; grupo secreto comeca bloqueado
        for grp in GROUPS:
            if grp.get('secret'):
                self.assertFalse(self.store.is_unlocked(grp['indices'][0]))
            else:
                self.assertTrue(self.store.is_unlocked(grp['indices'][0]))
            self.assertFalse(self.store.is_unlocked(grp['indices'][1]))

        self.store.record_victory(0, 12.4, 5, 2)
        self.store.record_victory(0, 8.2, 3, 1)
        self.store.record_victory(0, 15.0, 6, 3)

        reloaded = ProgressStore(save_file=self.save_path)
        reloaded.load()
        rec = reloaded.phase_record(0)
        self.assertEqual(rec['best_time'], 8.2)
        self.assertEqual(rec['best_moves'], 3)
        self.assertEqual(rec['best_attempts'], 1)
        self.assertTrue(reloaded.is_unlocked(1))

        reloaded.clear_progress()
        self.assertEqual(reloaded.completed_count(), 0)
        self.assertFalse(reloaded.is_unlocked(1))
        self.assertFalse(reloaded.secret_unlocked())

    def test_secret_group_unlocks_only_after_all_24_main_phases(self):
        self.assertFalse(self.store.secret_unlocked())
        self.assertFalse(self.store.is_unlocked(24))
        self.assertFalse(self.engine.change_phase(24))

        # Conclui 23 das 24 fases principais: secreto ainda deve continuar bloqueado
        for i in range(23):
            self.store.record_victory(i, 5.0, 5, 1)
        self.assertFalse(self.store.secret_unlocked())
        self.assertFalse(self.store.is_unlocked(24))

        # Conclui a 24a fase principal: libera botao secreto e Fase 25 (mas Fase 26 segue bloqueada)
        self.store.record_victory(23, 5.0, 5, 1)
        self.assertTrue(self.store.secret_unlocked())
        self.assertTrue(self.store.is_unlocked(24))
        self.assertFalse(self.store.is_unlocked(25))
        self.assertTrue(self.engine.change_phase(24))

    def test_speed_2x_unlocks_after_completing_6_phases(self):
        self.assertFalse(self.store.speed_2x_unlocked())
        self.assertEqual(self.engine.speed_multiplier, 1)
        self.assertFalse(self.engine.toggle_speed())
        self.assertEqual(self.engine.speed_multiplier, 1)
        self.assertIn('6 fases', self.engine.message)

        # Concluir 5 fases (mesmo de grupos diferentes) ainda NAO libera 2x
        for i in (0, 1, 6, 12, 18):
            self.store.record_victory(i, 5.0, 5, 1)
        self.assertEqual(self.store.completed_count(), 5)
        self.assertFalse(self.store.speed_2x_unlocked())
        self.assertFalse(self.engine.toggle_speed())
        self.assertEqual(self.engine.speed_multiplier, 1)

        # Concluir a 6a fase (ex: Fase 3, indice 2) pelo motor libera 2x e informa na mensagem
        self.assertTrue(self.engine.change_phase(2))
        path = solve_phase_bfs(PHASES[2])
        run_engine_to_completion(self.engine, path)
        self.assertTrue(self.engine.won)
        self.assertEqual(self.store.completed_count(), 6)
        self.assertTrue(self.store.speed_2x_unlocked())
        self.assertIn('Velocidade 2x liberada', self.engine.message)

        # Alterna para 2x, persiste em disco e recarrega
        self.assertTrue(self.engine.toggle_speed())
        self.assertEqual(self.engine.speed_multiplier, 2)

        store2 = ProgressStore(save_file=self.save_path)
        store2.load()
        eng2 = GameEngine(store=store2, accessibility=self.acc, sound=self.sound)
        self.assertTrue(store2.speed_2x_unlocked())
        self.assertEqual(eng2.speed_multiplier, 2)

        # Alterna de volta para 1x
        self.assertTrue(eng2.toggle_speed())
        self.assertEqual(eng2.speed_multiplier, 1)

        # Zerar progresso bloqueia novamente e forca velocidade 1x
        self.assertTrue(eng2.toggle_speed())
        self.assertEqual(eng2.speed_multiplier, 2)
        store2.clear_progress()
        eng2.sync_speed_unlock()
        self.assertFalse(store2.speed_2x_unlocked())
        self.assertEqual(eng2.speed_multiplier, 1)
        self.assertFalse(eng2.toggle_speed())

    def test_speed_2x_halves_movement_delays_and_animation_durations(self):
        # Libera o primeiro grupo (fases 0..5) e ativa velocidade 2x
        for i in range(6):
            self.store.record_victory(i, 5.0, 5, 1)
        self.assertTrue(self.engine.toggle_speed())
        self.assertEqual(self.engine.speed_multiplier, 2)

        # 1) Passo (walk) e delay inicial pela metade na Fase 1
        self.engine.change_phase(0)
        self.engine.add_command('walk')
        self.engine.add_command('left')
        self.engine.start(now_ms=1000)
        self.assertEqual(self.engine.next_step, 1000 + INITIAL_DELAY_MS // 2)

        t_walk = self.engine.next_step
        self.engine.tick(now_ms=t_walk)
        self.assertEqual(self.engine.anim_duration_ms, WALK_ANIM_MS // 2)
        self.assertEqual(self.engine.next_step, t_walk + STEP_DELAY_MS // 2)

        # 2) Giro (turn) pela metade
        t_turn = self.engine.next_step
        self.engine.tick(now_ms=t_turn)
        self.assertEqual(self.engine.anim_duration_ms, TURN_ANIM_MS // 2)
        self.assertEqual(self.engine.next_step, t_turn + STEP_DELAY_MS // 2)

        # 3) Deslizamento no gelo (slide) pela metade na Fase 13
        self.engine.change_phase(12)
        self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        t_enter_ice = self.engine.next_step
        self.engine.tick(now_ms=t_enter_ice)
        self.assertEqual(self.engine.next_step, t_enter_ice + ICE_DELAY_MS // 2)
        t_slide = self.engine.next_step
        self.engine.tick(now_ms=t_slide)
        self.assertEqual(self.engine.anim_duration_ms, SLIDE_ANIM_MS // 2)
        self.assertEqual(self.engine.next_step, t_slide + ICE_DELAY_MS // 2)

        # 4) Queda na agua (splash) pela metade
        self.engine.change_phase(0)
        self.engine.add_command('left')
        self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        self.engine.tick(now_ms=self.engine.next_step)  # left
        t_splash = self.engine.next_step
        self.engine.tick(now_ms=t_splash)  # walk -> agua
        self.assertEqual(self.engine.anim_duration_ms, SPLASH_ANIM_MS // 2)
        self.assertEqual(self.engine.next_step, t_splash + SPLASH_ANIM_MS // 2)
        self.engine.tick(now_ms=self.engine.next_step)
        self.assertTrue(self.engine.dead)

        # 5) Alternar velocidade durante a execucao ajusta espera restante sem quebrar a vitoria
        self.engine.change_phase(0)
        self.assertTrue(self.engine.toggle_speed())  # volta para 1x
        self.assertEqual(self.engine.speed_multiplier, 1)
        for _ in range(3):
            self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        t0 = self.engine.next_step  # 350
        self.engine.tick(now_ms=t0)  # move para (2,1); next_step = 350 + 650 = 1000
        self.assertEqual(self.engine.next_step, t0 + STEP_DELAY_MS)
        # No meio da pausa (t0 + 400, animacao de 320ms ja acabou), ativa 2x
        mid_now = t0 + 400
        self.assertTrue(self.engine.toggle_speed(now_ms=mid_now))
        self.assertEqual(self.engine.speed_multiplier, 2)
        self.assertLess(self.engine.next_step, t0 + STEP_DELAY_MS)
        # Continua ate vencer normalmente
        now = mid_now
        while self.engine.running:
            now = max(now + 10, self.engine.next_step)
            self.engine.tick(now_ms=now)
        self.assertTrue(self.engine.won)

    def test_v1_to_v2_migration(self):
        v1_payload = {
            'phases': {
                '0': {'completed': True, 'best_time': 4.5, 'best_moves': 3, 'best_attempts': 1},
                '9': {'completed': True, 'best_time': 20.0, 'best_moves': 10, 'best_attempts': 2},
                '10': {'completed': True, 'best_time': 25.0, 'best_moves': 13, 'best_attempts': 1},
                '11': {'completed': True, 'best_time': 30.0, 'best_moves': 17, 'best_attempts': 1},
                '12': {'completed': True, 'best_time': 14.0, 'best_moves': 9, 'best_attempts': 1},
                '13': {'completed': True, 'best_time': 18.0, 'best_moves': 15, 'best_attempts': 1},
                '14': {'completed': True, 'best_time': 22.0, 'best_moves': 18, 'best_attempts': 1},
            }
        }
        with open(self.save_path, 'w', encoding='utf-8') as f:
            json.dump(v1_payload, f)

        migrated = ProgressStore(save_file=self.save_path)
        migrated.load()
        self.assertEqual(migrated.data['version'], 2)
        self.assertTrue(migrated.is_completed(0))
        # Gelo 9,10,11 -> 12,13,14; Tronco 12,13,14 -> 18,19,20
        for new_idx in (12, 13, 14, 18, 19, 20):
            self.assertTrue(migrated.is_completed(new_idx), f'Indice migrado {new_idx} ausente')
        self.assertEqual(migrated.phase_record(12)['best_moves'], 10)
        self.assertEqual(migrated.phase_record(18)['best_moves'], 9)

    def test_accessibility_toggles_and_persistence(self):
        self.assertEqual(self.acc.palette, PALETTE_DEFAULT)
        self.assertEqual(self.acc.font_multiplier, 1.0)

        self.acc.toggle_high_contrast()
        self.acc.toggle_large_text()
        self.acc.toggle_tts()

        self.assertEqual(self.acc.palette, PALETTE_HIGH_CONTRAST)
        self.assertGreater(self.acc.font_multiplier, 1.0)
        self.assertTrue(self.acc.tts_enabled)

        # Recarrega do disco e verifica se preferencias foram mantidas
        store2 = ProgressStore(save_file=self.save_path)
        store2.load()
        acc2 = AccessibilityManager(store=store2, enable_audio_io=False)
        self.assertTrue(acc2.high_contrast)
        self.assertTrue(acc2.large_text)
        self.assertTrue(acc2.tts_enabled)

    def test_screen_reading_and_visual_feedback_helpers(self):
        # Menu
        self.engine.open_menu()
        self.engine.read_current_screen()
        self.assertIn('Menu principal', self.acc.last_spoken)

        # Jogo (Fase 7 com capim) + preview da proxima casa
        self.engine.change_phase(6)
        self.assertEqual(self.engine.next_preview_cell(), (4, 1))
        self.engine.read_current_screen()
        self.assertIn('Fase 7', self.acc.last_spoken)
        self.assertIn('capim', self.acc.last_spoken.lower())

        # Derrota
        run_engine_to_completion(self.engine, ['walk', 'left'])
        self.engine.read_current_screen()
        self.assertIn('Game Over', self.acc.last_spoken)

        # Conclusao
        self.unlock_all_phases()
        self.engine.open_complete()
        self.engine.read_current_screen()
        self.assertIn('30', self.acc.last_spoken)

    def test_high_contrast_palette_meets_wcag_aaa(self):
        """Garante contraste WCAG AAA (>= 7:1) nos botoes e textos do modo alto contraste."""
        p = PALETTE_HIGH_CONTRAST
        for btn_key in ('blue', 'green', 'active_green', 'red', 'amber', 'purple', 'master', 'gray', 'queue_idle', 'clear_btn'):
            fg = best_text_color(p[btn_key])
            ratio = contrast_ratio(p[btn_key], fg)
            self.assertGreaterEqual(ratio, 7.0, f'Contraste baixo em {btn_key}: {ratio:.2f}')

        # Botao desabilitado e textos sobre card/painel/status
        self.assertGreaterEqual(contrast_ratio(p['muted'], p['btn_disabled_text']), 7.0)
        self.assertGreaterEqual(contrast_ratio(p['white'], p['dark']), 7.0)
        self.assertGreaterEqual(contrast_ratio(p['panel'], p['dark']), 7.0)
        self.assertGreaterEqual(contrast_ratio(p['status_ok'], p['dark']), 7.0)
        self.assertGreaterEqual(contrast_ratio(p['status_win'], p['dark']), 7.0)
        self.assertGreaterEqual(contrast_ratio(p['status_err'], p['status_err_text']), 7.0)

    def test_sound_effects_triggers_and_asset_loading(self):
        # 1) Todos os arquivos de som existem na pasta sounds/
        for key, (filename, _) in SOUND_FILES.items():
            full_path = os.path.join(SOUNDS_DIR, filename)
            self.assertTrue(os.path.exists(full_path), f'Arquivo de som ausente: {full_path}')

        # 2) Gatilho 'levelcomplete' ao completar fase
        self.sound.played_events.clear()
        self.engine.change_phase(0)
        run_engine_to_completion(self.engine, ['walk', 'walk', 'walk'])
        self.assertIn('levelcomplete', self.sound.played_events)

        # 3) Gatilho 'watersplash' ao cair na agua
        self.sound.played_events.clear()
        self.engine.change_phase(0)
        run_engine_to_completion(self.engine, ['left', 'walk'])
        self.assertIn('watersplash', self.sound.played_events)

        # 4) Gatilho 'lilypad_sink' ao sair da vitoria-regia (Fase 7) e ao jogar tronco na agua (Fase 19)
        self.sound.played_events.clear()
        self.engine.change_phase(6)
        run_engine_to_completion(self.engine, ['walk', 'walk', 'walk'])
        self.assertEqual(self.sound.played_events.count('lilypad_sink'), 2)

        self.sound.played_events.clear()
        self.engine.change_phase(18)  # Fase 19: empurra tronco na agua (2,2) virando ponte
        run_engine_to_completion(self.engine, ['walk', 'right', 'walk', 'left', 'walk', 'left', 'walk', 'walk', 'walk'])
        self.assertEqual(self.sound.played_events.count('lilypad_sink'), 1)

        # 5) Gatilho 'tree_impact' ao bater na arvore (no gelo e em colisao direta)
        self.sound.played_events.clear()
        self.engine.change_phase(12)  # Fase 13: bate em 2 arvores no gelo ate vencer
        run_engine_to_completion(self.engine, ['walk', 'left', 'walk', 'right', 'walk'])
        self.assertEqual(self.sound.played_events.count('tree_impact'), 2)

        self.unlock_all_phases()
        self.sound.played_events.clear()
        self.engine.change_phase(2)  # Fase 3: anda direto na arvore em (3,2)
        run_engine_to_completion(self.engine, ['walk', 'walk'])
        self.assertIn('tree_impact', self.sound.played_events)

        # 6) Carregamento real dos 8 efeitos e das 5 musicas no pygame.mixer (driver dummy)
        for key, filename in MUSIC_FILES.items():
            full_path = os.path.join(SOUNDS_DIR, filename)
            self.assertTrue(os.path.exists(full_path), f'Arquivo de musica ausente: {full_path}')

        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        pygame.mixer.init()
        try:
            real_sound = SoundManager(store=self.store, enable_audio_io=True)
            self.assertEqual(set(real_sound.sounds.keys()), set(SOUND_FILES.keys()))
            for track in ('menu', 'classic', 'lilypad', 'ice', 'logs'):
                self.assertTrue(real_sound.play_music(track), f'Falha ao carregar musica {track}')
            real_sound.stop_music()
        finally:
            pygame.mixer.quit()

    def test_new_movement_sfx_trigger_on_success(self):
        """Passo, giro, gelo e tronco so fazem som em acoes validas."""
        self.engine.change_phase(0)
        self.sound.played_events.clear()
        self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        self.engine.tick(now_ms=self.engine.next_step)
        self.assertEqual(self.sound.played_events.count('duck_step'), 1)
        self.assertNotIn('ice_slide', self.sound.played_events)
        self.assertNotIn('log_push', self.sound.played_events)

        self.engine.change_phase(0)
        self.sound.played_events.clear()
        self.engine.add_command('left')
        self.engine.start(now_ms=0)
        self.engine.tick(now_ms=self.engine.next_step)
        self.assertEqual(self.sound.played_events.count('duck_turn'), 1)
        self.assertNotIn('duck_step', self.sound.played_events)

        # Fase 13: entrar no gelo e deslizar mais uma casa.
        self.unlock_all_phases()
        self.engine.change_phase(12)
        self.sound.played_events.clear()
        self.engine.add_command('walk')
        self.engine.start(now_ms=0)
        self.engine.tick(now_ms=self.engine.next_step)
        self.assertEqual(self.sound.played_events.count('duck_step'), 1)
        self.engine.tick(now_ms=self.engine.next_step)
        self.assertEqual(self.sound.played_events.count('ice_slide'), 1)
        self.assertEqual(self.sound.played_events.count('duck_step'), 1)

        # Fase 19: empurrar tronco forma ponte sem duplo passo.
        self.engine.change_phase(18)
        self.sound.played_events.clear()
        run_engine_to_completion(
            self.engine, ['walk', 'right', 'walk', 'left', 'walk', 'left', 'walk', 'walk', 'walk']
        )
        self.assertIn('log_push', self.sound.played_events)
        self.assertEqual(self.sound.played_events.count('log_push'), 1)
        self.assertIn('duck_step', self.sound.played_events)

    def test_no_positive_movement_sfx_on_collisions(self):
        """Queda/colisao nao devem produzir um passo ou empurrao ficticio."""
        self.engine.change_phase(0)
        self.sound.played_events.clear()
        run_engine_to_completion(self.engine, ['left', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertIn('watersplash', self.sound.played_events)
        self.assertEqual(self.sound.played_events.count('duck_step'), 0)
        self.assertEqual(self.sound.played_events.count('log_push'), 0)

        self.unlock_all_phases()
        self.engine.change_phase(2)
        self.sound.played_events.clear()
        run_engine_to_completion(self.engine, ['walk', 'walk'])
        self.assertTrue(self.engine.dead)
        self.assertEqual(self.sound.played_events.count('duck_step'), 1)
        self.assertEqual(self.sound.played_events.count('log_push'), 0)

    def test_generated_wav_sfx_properties_and_subtle_base_volume(self):
        """Efeitos originais devem ser WAV curtos e com volume-base discreto."""
        import wave
        for key in ('duck_step', 'duck_turn', 'ice_slide', 'log_push'):
            filename, base_vol = SOUND_FILES[key]
            self.assertLessEqual(base_vol, 0.35)
            with wave.open(os.path.join(SOUNDS_DIR, filename), 'rb') as sound_file:
                self.assertEqual(sound_file.getnchannels(), 1)
                self.assertEqual(sound_file.getsampwidth(), 2)
                self.assertEqual(sound_file.getframerate(), 22050)
                self.assertGreater(sound_file.getnframes(), 2000)
                self.assertLess(sound_file.getnframes() / sound_file.getframerate(), 0.5)

    def test_music_transitions_and_volume_persistence(self):
        # Menu toca Harp ('menu') em loop
        self.engine.open_menu()
        self.assertEqual(self.sound.current_music, 'menu')

        # Primeiras 6 fases (Fase 1) tocam Old City Theme ('classic')
        self.engine.change_phase(0)
        self.assertEqual(self.sound.current_music, 'classic')

        # Fases de vitoria-regia (Fase 7) tocam Cleyton ('lilypad')
        self.engine.change_phase(6)
        self.assertEqual(self.sound.current_music, 'lilypad')

        # Fases de gelo (Fase 13) tocam Snowfall ('ice')
        self.engine.change_phase(12)
        self.assertEqual(self.sound.current_music, 'ice')

        # Fases de tronco (Fase 19) tocam Puzzle 1a ('logs')
        self.engine.change_phase(18)
        self.assertEqual(self.sound.current_music, 'logs')

        # Fases secretas (Fase 25) tambem tocam Old City Theme ('classic')
        self.unlock_all_phases()
        self.engine.change_phase(24)
        self.assertEqual(self.sound.current_music, 'classic')

        # Voltar ao menu volta a tocar Harp ('menu')
        self.engine.open_menu()
        self.assertEqual(self.sound.current_music, 'menu')

        # Ajustes de volume + mudo + persistencia em progresso.json
        self.sound.adjust_music_volume(0.2)
        self.assertEqual(self.sound.music_percent, 70)
        self.sound.adjust_sfx_volume(-0.3)
        self.assertEqual(self.sound.sfx_percent, 50)

        self.sound.toggle_music_mute()
        self.assertEqual(self.sound.music_percent, 0)
        self.sound.toggle_music_mute()
        self.assertEqual(self.sound.music_percent, 70)

        store2 = ProgressStore(save_file=self.save_path)
        store2.load()
        sound2 = SoundManager(store=store2, enable_audio_io=False)
        self.assertEqual(sound2.music_percent, 70)
        self.assertEqual(sound2.sfx_percent, 50)


class TestRendererSmoke(BaseTempStoreTest):
    """Testa a renderizacao headless de todas as telas nos modos padrao e acessivel."""

    def test_headless_render_all_modes_and_accessibility_themes(self):
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from main import handle_game_click
        from renderer import Renderer

        pygame.init()
        try:
            renderer = Renderer(engine=self.engine, store=self.store, accessibility=self.acc)
            renderer.apply_resolution(0)
            self.assertEqual(renderer.to_canvas((530, 370)), (530, 370))
            renderer.apply_resolution(1)

            # Botao 2x oculto antes de completar o grupo 0: clique na area nao ativa 2x nem altera mensagem
            self.engine.change_phase(0)
            orig_msg = self.engine.message
            speed_rect = renderer.game_speed_button()
            renderer.draw()
            handle_game_click(speed_rect.centerx, speed_rect.centery, self.engine, self.store, self.acc, renderer, 0)
            self.assertEqual(self.engine.speed_multiplier, 1)
            self.assertEqual(self.engine.message, orig_msg)

            self.unlock_all_phases()

            # Apos concluir o grupo 0, clique no botao alterna 1x <-> 2x mesmo em execucao
            self.engine.change_phase(0)
            handle_game_click(speed_rect.centerx, speed_rect.centery, self.engine, self.store, self.acc, renderer, 0)
            self.assertEqual(self.engine.speed_multiplier, 2)

            for high_contrast, large_text in ((False, False), (True, True)):
                self.acc.high_contrast = high_contrast
                self.acc.large_text = large_text
                renderer.rebuild_fonts()

                # Menu em abas classica, especial e secreta
                self.engine.open_menu()
                self.engine.menu_group = 0
                renderer.draw()
                self.engine.menu_group = 1
                renderer.draw()
                self.engine.menu_group = 4
                renderer.draw()

                # Jogo em execucao/fila (1x e 2x) + overlay Game Over
                self.engine.change_phase(11)
                self.engine.add_command('walk')
                self.engine.add_command('right')
                renderer.draw()
                handle_game_click(speed_rect.centerx, speed_rect.centery, self.engine, self.store, self.acc, renderer, 100)
                renderer.draw()
                self.engine.die('Teste de overlay acessivel.')
                renderer.draw()

                # Tela de conclusao
                self.engine.open_complete()
                renderer.draw()
        finally:
            pygame.quit()


if __name__ == '__main__':
    unittest.main()
