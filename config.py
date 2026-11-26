"""Configuracoes globais, constantes, resolucoes e paletas do Comandos do Pato."""

import os
import sys

W, H = 1060, 740
GRID_SIZE = 6
MAX_QUEUE = 20
FPS = 60

INITIAL_DELAY_MS = 350
STEP_DELAY_MS = 650
ICE_DELAY_MS = 220

WALK_ANIM_MS = 320
TURN_ANIM_MS = 260
SLIDE_ANIM_MS = 200
SPLASH_ANIM_MS = 520

if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    RESOURCE_DIR = getattr(sys, '_MEIPASS', BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    RESOURCE_DIR = BASE_DIR
SAVE_FILE = os.path.join(BASE_DIR, 'progresso.json')
SOUNDS_DIR = os.path.join(RESOURCE_DIR, 'sounds')

# Direcoes: norte, leste, sul, oeste
DELTA = [(-1, 0), (0, 1), (1, 0), (0, -1)]
DIR_NAMES = ['Norte (^)', 'Leste (>)', 'Sul (v)', 'Oeste (<)']
DIR_SPEECH = ['norte, para cima', 'leste, para a direita', 'sul, para baixo', 'oeste, para a esquerda']

LABEL = {
    'walk': 'Andar',
    'left': 'Virar esquerda',
    'right': 'Virar direita',
    'repeat': 'Repetir 2x',
}

CMD_SYMBOLS = {
    'walk': '^',
    'left': '<',
    'right': '>',
    'repeat': '2x',
}

PALETTE_DEFAULT = {
    'bg': (241, 247, 249),
    'panel': (236, 243, 248),
    'white': (255, 255, 255),
    'dark': (29, 51, 65),
    'blue': (29, 111, 165),
    'red': (209, 67, 67),
    'green': (31, 145, 94),
    'active_green': (49, 155, 104),
    'gray': (112, 137, 149),
    'muted': (160, 170, 175),
    'locked_bg': (225, 232, 238),
    'locked_border': (188, 198, 206),
    'divider': (226, 234, 240),
    'queue_idle': (87, 117, 141),
    'clear_btn': (119, 132, 146),
    'amber': (179, 123, 56),
    'purple': (141, 91, 167),
    'master': (158, 42, 72),
    'water': (117, 201, 223),
    'sand': (244, 213, 145),
    'tree_tile': (244, 213, 145),
    'ice_bg': (204, 238, 252),
    'ice_border': (155, 214, 240),
    'status_ok': (229, 238, 247),
    'status_win': (226, 245, 235),
    'status_err': (255, 236, 224),
    'status_err_text': (209, 67, 67),
    'gameover_bg': (255, 248, 240),
    'btn_text': (255, 255, 255),
    'btn_disabled_text': (240, 244, 247),
    'tile_outline': None,
}

# Paleta de alto contraste (WCAG AAA >= 7:1 em botoes, textos e paineis)
PALETTE_HIGH_CONTRAST = {
    'bg': (10, 16, 24),
    'panel': (26, 38, 54),
    'white': (18, 28, 40),
    'dark': (250, 252, 255),
    'blue': (86, 196, 255),
    'red': (255, 118, 118),
    'green': (74, 222, 128),
    'active_green': (74, 222, 128),
    'gray': (168, 186, 204),
    'muted': (50, 62, 76),
    'locked_bg': (30, 42, 58),
    'locked_border': (112, 134, 158),
    'divider': (92, 114, 140),
    'queue_idle': (36, 62, 94),
    'clear_btn': (46, 62, 82),
    'amber': (251, 191, 36),
    'purple': (216, 164, 255),
    'master': (255, 134, 174),
    'water': (12, 72, 120),
    'sand': (252, 214, 110),
    'tree_tile': (252, 214, 110),
    'ice_bg': (218, 246, 255),
    'ice_border': (16, 86, 142),
    'status_ok': (26, 42, 62),
    'status_win': (18, 66, 42),
    'status_err': (84, 20, 24),
    'status_err_text': (255, 232, 232),
    'gameover_bg': (18, 28, 40),
    'btn_text': (10, 16, 24),
    'btn_disabled_text': (220, 230, 242),
    'tile_outline': (245, 250, 255),
}


def relative_luminance(rgb):
    """Calcula a luminancia relativa WCAG 2.1 de uma cor RGB (0..255)."""
    def _lin(ch):
        v = ch / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast_ratio(c1, c2):
    """Calcula a razao de contraste WCAG 2.1 entre duas cores RGB."""
    l1 = relative_luminance(c1)
    l2 = relative_luminance(c2)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def best_text_color(bg_rgb, dark_text=(10, 16, 24), light_text=(255, 255, 255)):
    """Escolhe automaticamente texto escuro ou claro com maior contraste WCAG sobre bg_rgb."""
    return dark_text if contrast_ratio(bg_rgb, dark_text) >= contrast_ratio(bg_rgb, light_text) else light_text


def build_resolutions(desktop_w, desktop_h):
    """Retorna os presets fixos de resolucao (sempre inicia em 1060x740) + Tela Cheia."""
    return [
        ('1060x740', (1060, 740), False),
        ('1270x880', (1270, 880), False),
        ('1400x960', (1400, 960), False),
        ('Tela Cheia', (desktop_w, desktop_h), True),
    ]
