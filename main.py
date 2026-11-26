"""Ponto de entrada do jogo Comandos do Pato.

Orquestra os modulos de configuracao, fases, persistencia, acessibilidade,
motor logico e renderizacao.
"""

import ctypes
import os
import sys
import pygame

from accessibility import AccessibilityManager
from audio import SoundManager
from config import FPS, H, W
from engine import GameEngine, expand
from levels import GROUPS, PHASES, fase
from renderer import Renderer
from storage import ProgressStore

__all__ = ['PHASES', 'GROUPS', 'fase', 'expand', 'main']


def _enable_windows_dpi():
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def handle_menu_click(x, y, engine, store, acc, renderer):
    secret_rect, play_rect, res_rect, acc_rects, audio_rects, complete_rect, reset_rect, quit_rect, tab_rects, card_rects = renderer.menu_rects()
    if store.secret_unlocked() and secret_rect.collidepoint(x, y):
        engine.confirm_reset = False
        engine.menu_group = 0 if engine.menu_group == 4 else 4
        return
    if play_rect.collidepoint(x, y):
        engine.change_phase(store.next_playable_in_group(engine.menu_group))
        return
    if res_rect.collidepoint(x, y):
        engine.confirm_reset = False
        renderer.apply_resolution(renderer.res_index + 1)
        return
    if acc_rects['contrast'].collidepoint(x, y):
        engine.confirm_reset = False
        acc.toggle_high_contrast()
        renderer.rebuild_fonts()
        return
    if acc_rects['large_text'].collidepoint(x, y):
        engine.confirm_reset = False
        acc.toggle_large_text()
        renderer.rebuild_fonts()
        return
    if acc_rects['tts'].collidepoint(x, y):
        engine.confirm_reset = False
        acc.toggle_tts()
        return
    if engine.sound is not None:
        if audio_rects['music_down'].collidepoint(x, y):
            engine.confirm_reset = False
            engine.sound.adjust_music_volume(-0.1)
            return
        if audio_rects['music_up'].collidepoint(x, y):
            engine.confirm_reset = False
            engine.sound.adjust_music_volume(0.1)
            return
        if audio_rects['music_bar'].collidepoint(x, y):
            engine.confirm_reset = False
            engine.sound.toggle_music_mute()
            return
        if audio_rects['sfx_down'].collidepoint(x, y):
            engine.confirm_reset = False
            engine.sound.adjust_sfx_volume(-0.1)
            return
        if audio_rects['sfx_up'].collidepoint(x, y):
            engine.confirm_reset = False
            engine.sound.adjust_sfx_volume(0.1)
            return
        if audio_rects['sfx_bar'].collidepoint(x, y):
            engine.confirm_reset = False
            engine.sound.toggle_sfx_mute()
            return
    if complete_rect.collidepoint(x, y) and store.can_view_complete():
        engine.open_complete()
        return
    if reset_rect.collidepoint(x, y) and store.completed_count() > 0:
        if engine.confirm_reset:
            store.clear_progress()
            engine.sync_speed_unlock()
            engine.confirm_reset = False
            if engine.groups[engine.menu_group].get('secret'):
                engine.menu_group = 0
        else:
            engine.confirm_reset = True
        return
    if quit_rect.collidepoint(x, y):
        acc.stop_speaking()
        pygame.quit()
        sys.exit()
    for g_idx, trect in enumerate(tab_rects):
        if trect.collidepoint(x, y):
            engine.confirm_reset = False
            engine.menu_group = g_idx
            return
    engine.confirm_reset = False
    for p_idx, card in card_rects:
        if card.collidepoint(x, y) and store.is_unlocked(p_idx):
            engine.change_phase(p_idx)
            return


def handle_game_click(x, y, engine, store, acc, renderer, now_ms):
    top = renderer.game_top_buttons()
    if top['read'].collidepoint(x, y):
        engine.read_current_screen()
        return
    if top['contrast'].collidepoint(x, y):
        acc.toggle_high_contrast()
        renderer.rebuild_fonts()
        return
    if top['res'].collidepoint(x, y):
        renderer.apply_resolution(renderer.res_index + 1)
        return
    if top['menu'].collidepoint(x, y):
        engine.open_menu()
        return
    if engine.dead:
        if pygame.Rect(W // 2 - 115, H // 2 + 78, 230, 48).collidepoint(x, y):
            engine.retry()
        return

    if store.speed_2x_unlocked() and renderer.game_speed_button().collidepoint(x, y):
        engine.toggle_speed(now_ms=now_ms)
        return

    if engine.running:
        return

    actions = renderer.game_action_buttons()

    for idx, _, brect in renderer.game_phase_buttons():
        if brect.collidepoint(x, y) and store.is_unlocked(idx):
            engine.change_phase(idx)
            return
    for idx, (_, rect, _, allowed) in enumerate(renderer.command_buttons()):
        if allowed and rect.collidepoint(x, y):
            cmd = ['walk', 'left', 'right', 'repeat'][idx]
            engine.add_command(cmd)
            return
    for i in range(min(len(engine.queue), 20)):
        if pygame.Rect(551 + (i % 2) * 224, 306 + (i // 2) * 19, 214, 18).collidepoint(x, y):
            engine.remove_command(i)
            return
    if actions['run'].collidepoint(x, y):
        engine.start(now_ms=now_ms)
    elif actions['clear'].collidepoint(x, y):
        engine.pop_last_command()
    elif actions['reset'].collidepoint(x, y):
        engine.reset(clear=True)
    elif engine.won and pygame.Rect(544, 615, 459, 41).collidepoint(x, y):
        main_end = len(store.main_indices()) - 1
        if engine.phase == len(engine.phases) - 1 or (engine.phase == main_end and not store.secret_unlocked()):
            engine.open_complete()
        else:
            engine.change_phase(engine.phase + 1)


def handle_complete_click(x, y, engine):
    if pygame.Rect(275, 646, 240, 48).collidepoint(x, y):
        engine.open_menu()
    elif pygame.Rect(545, 646, 240, 48).collidepoint(x, y):
        engine.change_phase(0)


def main():
    _enable_windows_dpi()
    os.environ.setdefault('SDL_VIDEO_CENTERED', '1')
    pygame.init()
    clock = pygame.time.Clock()

    store = ProgressStore()
    store.load()
    acc = AccessibilityManager(store=store)
    sound = SoundManager(store=store)
    engine = GameEngine(store=store, accessibility=acc, sound=sound)
    renderer = Renderer(engine=engine, store=store, accessibility=acc)

    # Sempre inicia fixo em 1060x740
    renderer.apply_resolution(0)
    engine.reset(clear=True)
    engine.sync_music()

    while True:
        dt = clock.tick(FPS)
        now_ms = pygame.time.get_ticks()
        engine.update_timer(dt)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                acc.stop_speaking()
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    renderer.toggle_fullscreen()
                elif event.key == pygame.K_c:
                    acc.toggle_high_contrast()
                    renderer.rebuild_fonts()
                elif event.key == pygame.K_r:
                    engine.read_current_screen()
                elif event.key == pygame.K_ESCAPE:
                    if engine.mode == 'menu':
                        acc.stop_speaking()
                        pygame.quit()
                        sys.exit()
                    else:
                        engine.open_menu()
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE) and engine.mode == 'game' and engine.dead:
                    engine.retry()
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                pos = renderer.to_canvas(event.pos)
                if pos is not None:
                    x, y = pos
                    if engine.mode == 'menu':
                        handle_menu_click(x, y, engine, store, acc, renderer)
                    elif engine.mode == 'game':
                        handle_game_click(x, y, engine, store, acc, renderer, now_ms)
                    elif engine.mode == 'complete':
                        handle_complete_click(x, y, engine)

        if engine.mode == 'game':
            engine.tick(now_ms=now_ms)
        renderer.draw(now_ms=now_ms)
        pygame.display.flip()


if __name__ == '__main__':
    main()
