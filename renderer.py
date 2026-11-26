"""Renderizacao vetorial, suporte a resolucoes nativas, acessibilidade visual e telas do jogo."""

import math
import pygame

from config import (
    CMD_SYMBOLS,
    DIR_NAMES,
    GRID_SIZE,
    H,
    LABEL,
    MAX_QUEUE,
    W,
    best_text_color,
    build_resolutions,
)
from storage import format_time


def detect_desktop_size():
    try:
        sizes = pygame.display.get_desktop_sizes()
        if sizes and sizes[0][0] > 0 and sizes[0][1] > 0:
            return sizes[0]
    except Exception:
        pass
    info = pygame.display.Info()
    return (info.current_w or 1920, info.current_h or 1080)


class Renderer:
    """Responsavel por janela, resolucoes, fontes nativas, layout e desenho de todas as telas."""

    def __init__(self, engine, store, accessibility):
        self.engine = engine
        self.store = store
        self.acc = accessibility

        self.desktop_w, self.desktop_h = detect_desktop_size()
        self.resolutions = build_resolutions(self.desktop_w, self.desktop_h)
        self.res_index = 0
        self.last_windowed_res = 0

        self.screen = None
        self.view_scale = 1.0
        self.view_ox = 0
        self.view_oy = 0
        self.view_w = W
        self.view_h = H

        self.FONT = None
        self.TITLE = None
        self.SMALL = None
        self.TINY = None
        self.BIG = None

    @property
    def pal(self):
        return self.acc.palette

    def rebuild_fonts(self):
        s = self.view_scale * self.acc.font_multiplier
        bold_ui = self.acc.high_contrast
        self.FONT = pygame.font.SysFont('arial', max(10, int(round(19 * s))), bold=bold_ui)
        self.TITLE = pygame.font.SysFont('arial', max(12, int(round(23 * s))), bold=True)
        self.SMALL = pygame.font.SysFont('arial', max(9, int(round(15 * s))), bold=bold_ui)
        self.TINY = pygame.font.SysFont('arial', max(8, int(round(13 * s))), bold=bold_ui)
        self.BIG = pygame.font.SysFont('arial', max(14, int(round(30 * s))), bold=True)

    def apply_resolution(self, idx):
        self.res_index = idx % len(self.resolutions)
        _, (rw, rh), fullscreen = self.resolutions[self.res_index]
        if fullscreen:
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.last_windowed_res = self.res_index
            self.screen = pygame.display.set_mode((rw, rh))
        pygame.display.set_caption('Comandos do Pato | Pygame')
        sw, sh = self.screen.get_size()
        self.view_scale = min(sw / W, sh / H)
        self.view_w = max(1, int(round(W * self.view_scale)))
        self.view_h = max(1, int(round(H * self.view_scale)))
        self.view_ox = (sw - self.view_w) // 2
        self.view_oy = (sh - self.view_h) // 2
        self.rebuild_fonts()

    def toggle_fullscreen(self):
        fullscreen_idx = len(self.resolutions) - 1
        if self.res_index == fullscreen_idx:
            self.apply_resolution(self.last_windowed_res)
        else:
            self.apply_resolution(fullscreen_idx)

    def to_canvas(self, pos):
        mx, my = pos
        vx = (mx - self.view_ox) / self.view_scale
        vy = (my - self.view_oy) / self.view_scale
        if 0 <= vx < W and 0 <= vy < H:
            return int(vx), int(vy)
        return None

    # --- Primitivas escaladas para renderizacao nativa ---
    def sx(self, x):
        return self.view_ox + int(round(x * self.view_scale))

    def sy(self, y):
        return self.view_oy + int(round(y * self.view_scale))

    def sv(self, v):
        return max(1, int(round(v * self.view_scale)))

    def srect(self, rect):
        if not isinstance(rect, pygame.Rect):
            rect = pygame.Rect(rect)
        x1 = self.sx(rect.x)
        y1 = self.sy(rect.y)
        x2 = self.sx(rect.right)
        y2 = self.sy(rect.bottom)
        return pygame.Rect(x1, y1, max(1, x2 - x1), max(1, y2 - y1))

    def drect(self, color, rect, width=0, border_radius=0):
        sr = self.srect(rect)
        w = self.sv(width) if width > 0 else 0
        br = self.sv(border_radius) if border_radius > 0 else 0
        pygame.draw.rect(self.screen, color, sr, w, border_radius=br)

    def dcircle(self, color, center, radius, width=0):
        w = self.sv(width) if width > 0 else 0
        pygame.draw.circle(self.screen, color, (self.sx(center[0]), self.sy(center[1])), self.sv(radius), w)

    def dellipse(self, color, rect):
        pygame.draw.ellipse(self.screen, color, self.srect(rect))

    def dline(self, color, p1, p2, width=1):
        pygame.draw.line(
            self.screen,
            color,
            (self.sx(p1[0]), self.sy(p1[1])),
            (self.sx(p2[0]), self.sy(p2[1])),
            self.sv(width),
        )

    def dpoly(self, color, points):
        pygame.draw.polygon(self.screen, color, [(self.sx(px), self.sy(py)) for px, py in points])

    def text(self, s, x, y, font=None, color=None):
        f = self.FONT if font is None else font
        c = self.pal['dark'] if color is None else color
        self.screen.blit(f.render(str(s), True, c), (self.sx(x), self.sy(y)))

    def text_center(self, s, cx, cy, font=None, color=None):
        f = self.FONT if font is None else font
        c = self.pal['dark'] if color is None else color
        rendered = f.render(str(s), True, c)
        self.screen.blit(rendered, rendered.get_rect(center=(self.sx(cx), self.sy(cy))))

    def button(self, label, rect, color, enabled=True, font=None, text_color=None):
        f = self.SMALL if font is None else font
        sr = self.srect(rect)
        fill = color if enabled else self.pal['muted']
        pygame.draw.rect(self.screen, fill, sr, border_radius=self.sv(9))
        if self.acc.high_contrast:
            border_c = self.pal['dark'] if enabled else self.pal['locked_border']
            pygame.draw.rect(self.screen, border_c, sr, self.sv(2), border_radius=self.sv(9))
        if not enabled:
            tc = self.pal['btn_disabled_text']
        elif text_color is not None:
            tc = text_color
        elif self.acc.high_contrast:
            tc = best_text_color(fill)
        else:
            tc = self.pal['btn_text']
        rendered = f.render(label, True, tc)
        if rendered.get_width() > sr.width - self.sv(8):
            rendered = self.TINY.render(label, True, tc)
        self.screen.blit(rendered, rendered.get_rect(center=sr.center))
        return rect

    # --- Desenho vetorial das entidades e terrenos ---
    def _rot_oval(self, cx, cy, fx, fy, rx, ry, u0, v0, ru, rv, color, steps=18):
        pts = []
        for i in range(steps):
            a = 2.0 * math.pi * i / steps
            u = u0 + math.cos(a) * ru
            v = v0 + math.sin(a) * rv
            pts.append((cx + u * fx + v * rx, cy + u * fy + v * ry))
        self.dpoly(color, pts)

    def draw_duck(self, cx, cy, d, show_arrow=True, angle_deg=None, hop_px=0.0, wobble_deg=0.0, is_sliding=False, scale=1.0):
        s = float(scale)
        base_deg = float(d * 90) if angle_deg is None else float(angle_deg)
        rad = math.radians(base_deg + wobble_deg)
        # Vetor frente (+u) e direita (+v): 0 deg = Norte, 90 deg = Leste, 180 deg = Sul, 270 deg = Oeste
        fx, fy = math.sin(rad), -math.cos(rad)
        rx, ry = math.cos(rad), math.sin(rad)

        # Sombra no chao (nao acompanha o salto vertical, dando sensacao real de pulo)
        if s >= 0.6:
            shadow_scale = max(0.72, 1.0 - max(0.0, hop_px) * 0.025) * s
            sw = 34 * shadow_scale
            sh = 14 * shadow_scale
            shadow_surf = pygame.Surface((self.sv(sw + 4), self.sv(sh + 4)), pygame.SRCALPHA)
            pygame.draw.ellipse(shadow_surf, (15, 32, 46, 72), (0, 0, self.sv(sw), self.sv(sh)))
            self.screen.blit(shadow_surf, (self.sx(cx - sw / 2), self.sy(cy + 11 * s - sh / 2)))

        dy_cy = cy - hop_px

        def pt(u, v):
            return (cx + (u * s) * fx + (v * s) * rx, dy_cy + (u * s) * fy + (v * s) * ry)

        # Linhas de velocidade atras do pato ao deslizar no gelo
        if is_sliding:
            streak_c = (255, 255, 255)
            for sv_off in (-9, 0, 9):
                self.dline(streak_c, pt(-18, sv_off), pt(-30, sv_off), 2)

        # Rabinho / cauda apontando para tras
        self.dpoly((234, 168, 36), [pt(-14, -6), pt(-25, 0), pt(-14, 6)])

        # Corpo oval rotacionado
        self._rot_oval(cx, dy_cy, fx, fy, rx, ry, -3 * s, 0, 17 * s, 14 * s, (244, 187, 45))

        # Asinhas laterais com leve abertura durante o passo
        wing_spread = 13.5 + min(3.0, max(0.0, hop_px) * 0.28)
        self._rot_oval(cx, dy_cy, fx, fy, rx, ry, -4 * s, -wing_spread * s, 9.5 * s, 4.2 * s, (232, 158, 36))
        self._rot_oval(cx, dy_cy, fx, fy, rx, ry, -4 * s, wing_spread * s, 9.5 * s, 4.2 * s, (232, 158, 36))

        # Bico laranja apontando para a frente (+u)
        self._rot_oval(cx, dy_cy, fx, fy, rx, ry, 17.5 * s, 0, 7.0 * s, 5.2 * s, (247, 139, 36))

        # Cabeca redonda
        self.dcircle((255, 221, 75), pt(7.0, 0), max(2.0, 12.2 * s))

        # Olhinhos com brilho apontando na direcao da frente
        if s >= 0.45:
            for side in (-4.8, 4.8):
                eye_p = pt(11.8, side)
                self.dcircle((29, 51, 65), eye_p, max(1.2, 2.5 * s))
                self.dcircle((255, 255, 255), pt(12.6, side - 0.8), max(0.8, 1.0 * s))

        # Seta direcional flutuando limpa logo a frente do bico
        if show_arrow and s >= 0.85:
            a_rad = math.radians(base_deg)
            afx, afy = math.sin(a_rad), -math.cos(a_rad)
            arx, ary = math.cos(a_rad), math.sin(a_rad)
            arrow_c = (10, 42, 92) if self.acc.high_contrast else self.pal['blue']
            tip_white = [
                (cx + 37 * afx, dy_cy + 37 * afy),
                (cx + 26 * afx - 7.5 * arx, dy_cy + 26 * afy - 7.5 * ary),
                (cx + 26 * afx + 7.5 * arx, dy_cy + 26 * afy + 7.5 * ary),
            ]
            tip_color = [
                (cx + 35 * afx, dy_cy + 35 * afy),
                (cx + 27.5 * afx - 5.2 * arx, dy_cy + 27.5 * afy - 5.2 * ary),
                (cx + 27.5 * afx + 5.2 * arx, dy_cy + 27.5 * afy + 5.2 * ary),
            ]
            self.dpoly((255, 255, 255), tip_white)
            self.dpoly(arrow_c, tip_color)

    def draw_splash_fx(self, cx, cy, progress):
        """Efeito simples de respingo e aneis de agua quando o pato cai na agua."""
        if progress < 0.35:
            return
        sp = min(1.0, (progress - 0.35) / 0.65)
        # Dois aneis brancos/azul-claro se expandindo na agua
        r1 = 10 + sp * 22
        r2 = 5 + sp * 14
        ring_c = (232, 249, 255)
        self.dcircle(ring_c, (cx, cy + 2), r1, width=2)
        if sp > 0.2:
            self.dcircle((182, 234, 250), (cx, cy + 2), r2, width=2)
        # Gotinhas de agua pulando em arco
        drop_hop = math.sin(math.pi * sp) * 18.0
        for i in range(6):
            ang = math.radians(i * 60 + 20)
            dist = 8 + sp * 20
            dx = cx + math.cos(ang) * dist
            dy = cy + math.sin(ang) * dist * 0.6 - drop_hop
            rad = max(1.5, 4.2 * (1.0 - sp * 0.65))
            self.dcircle(ring_c, (dx, dy), rad)

    def draw_victory_fx(self, cx, cy, elapsed_ms):
        """Efeito simples de vitoria: confetes coloridos e brilho alegre sobre o pato e a capivara."""
        # Brilho suave pulsante ao redor da casa de vitoria
        pulse = 0.5 + 0.5 * math.sin(elapsed_ms / 200.0)
        self.dcircle((255, 232, 112), (cx, cy), 30 + pulse * 4, width=2)

        # Estrelinhas/confetes subindo em arco durante 1.6s (e ciclando suavemente)
        colors = [
            (255, 214, 64),
            (66, 206, 126),
            (72, 178, 252),
            (255, 118, 158),
            (204, 138, 255),
        ]
        t = (elapsed_ms % 1400) / 1400.0
        for i in range(8):
            ang = math.radians(i * 45 + 15)
            spread = 12 + t * 30
            lift = math.sin(math.pi * t) * 26.0 + t * 8.0
            px = cx + math.cos(ang) * spread
            py = cy - 6 + math.sin(ang) * spread * 0.45 - lift
            rad = max(1.8, 4.2 * (1.0 - t * 0.55))
            self.dcircle(colors[i % len(colors)], (px, py), rad)

    def draw_lilypad_break_fx(self, cx, cy, progress):
        """Efeito simples da vitoria-regia quebrando e afundando na agua."""
        t = max(0.0, min(1.0, progress))
        # Anel claro se expandindo na agua
        self.dcircle((216, 244, 255), (cx, cy + 1), 10 + t * 20, width=2)
        # 3 pedacos da folha se afastando e encolhendo
        frag_s = max(0.15, 1.0 - t * 0.85)
        for ang_deg, col in ((210, (54, 152, 86)), (325, (76, 184, 112)), (95, (44, 134, 76))):
            ar = math.radians(ang_deg)
            dist = 4 + t * 15
            fx = cx + math.cos(ar) * dist
            fy = cy + math.sin(ar) * dist + t * 4
            r = 10.5 * frag_s
            self.dpoly(
                col,
                [
                    (fx, fy),
                    (fx + math.cos(ar - 0.6) * r, fy + math.sin(ar - 0.6) * r),
                    (fx + math.cos(ar + 0.6) * r, fy + math.sin(ar + 0.6) * r),
                ],
            )
        # 4 gotinhas discretas
        hop = math.sin(math.pi * t) * 10.0
        for i in range(4):
            a = math.radians(i * 90 + 45)
            self.dcircle((232, 249, 255), (cx + math.cos(a) * (10 + t * 14), cy + math.sin(a) * 8 - hop), max(1.2, 3.0 * (1 - t * 0.6)))

    def draw_grass_pickup_fx(self, cx, cy, progress):
        """Efeito simples ao coletar o capim: anel verde, folhinhas e brilhos subindo."""
        t = max(0.0, min(1.0, progress))
        # Anel verde de coleta se expandindo
        self.dcircle((86, 212, 108), (cx, cy), 12 + t * 20, width=2)
        lift = t * 24.0
        fade_s = max(0.2, 1.0 - t * 0.75)
        # 3 folhinhas verdes subindo em leque
        for dx_base, ang, col in ((-9, -0.5, (66, 174, 66)), (0, 0.0, (112, 214, 92)), (9, 0.5, (66, 174, 66))):
            px = cx + dx_base * (1.0 + t * 0.9)
            py = cy - lift + abs(dx_base) * 0.3
            h = 11.0 * fade_s
            w = 4.2 * fade_s
            self.dpoly(col, [(px, py - h), (px - w, py + h * 0.4), (px + w, py + h * 0.4)])
        # 3 estrelinhas douradas da palha do capim
        for i, (ox, oy) in enumerate(((-14, -6), (14, -4), (0, -14))):
            sx = cx + ox * (0.6 + t * 0.9)
            sy = cy + oy - lift * 1.15
            self.dcircle((255, 216, 74), (sx, sy), max(1.4, 3.4 * fade_s))

    def draw_tree_bump_fx(self, cx, cy, progress):
        """Efeito simples de impacto suave quando o pato para numa arvore vindo do gelo."""
        t = max(0.0, min(1.0, progress))
        self.dcircle((255, 246, 200), (cx, cy - 4), 14 + t * 18, width=2)
        fade = max(0.2, 1.0 - t * 0.75)
        for ang_deg, col in ((220, (92, 174, 72)), (310, (132, 204, 96)), (140, (74, 152, 62))):
            ar = math.radians(ang_deg)
            dist = 12 + t * 14
            lx = cx + math.cos(ar) * dist
            ly = cy - 6 + math.sin(ar) * dist + t * 6
            self.dcircle(col, (lx, ly), max(1.5, 3.6 * fade))

    def draw_capy(self, cx, cy, angle_deg=270.0, hop_px=0.0):
        rad = math.radians(float(angle_deg))
        # Mesmo sistema vetorial rotacionado do pato: +u frente, +v direita
        fx, fy = math.sin(rad), -math.cos(rad)
        rx, ry = math.cos(rad), math.sin(rad)

        # Sombra suave no chao (identica ao pato)
        shadow_scale = max(0.76, 1.0 - hop_px * 0.025)
        sw = 38 * shadow_scale
        sh = 15 * shadow_scale
        shadow_surf = pygame.Surface((self.sv(sw + 4), self.sv(sh + 4)), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (15, 32, 46, 72), (0, 0, self.sv(sw), self.sv(sh)))
        self.screen.blit(shadow_surf, (self.sx(cx - sw / 2), self.sy(cy + 12 - sh / 2)))

        dy_cy = cy - hop_px

        def pt(u, v):
            return (cx + u * fx + v * rx, dy_cy + u * fy + v * ry)

        # Patinhas discretas nas laterais
        for pu in (-11.0, 5.5):
            for pv in (-12.5, 12.5):
                self._rot_oval(cx, dy_cy, fx, fy, rx, ry, pu, pv, 4.8, 3.6, (124, 78, 50), steps=12)

        # Corpo fofinho e costas levemente mais claras
        self._rot_oval(cx, dy_cy, fx, fy, rx, ry, -4.5, 0, 18.5, 15.5, (158, 105, 66))
        self._rot_oval(cx, dy_cy, fx, fy, rx, ry, -6.0, 0, 12.5, 9.5, (172, 118, 78))

        # Orelhinhas redondas simetricas com miolo claro
        for side in (-10.2, 10.2):
            self.dcircle((142, 90, 56), pt(3.2, side), 5.0)
            self.dcircle((202, 152, 114), pt(3.5, side), 2.5)

        # Cabeca redonda
        self._rot_oval(cx, dy_cy, fx, fy, rx, ry, 8.5, 0, 12.5, 11.5, (172, 118, 78))

        # Focinho arredondado claro + narizinho escuro
        self._rot_oval(cx, dy_cy, fx, fy, rx, ry, 17.5, 0, 7.2, 8.0, (192, 142, 102))
        self._rot_oval(cx, dy_cy, fx, fy, rx, ry, 22.0, 0, 3.0, 4.2, (92, 54, 34), steps=14)

        # Olhinhos com brilho no mesmo estilo do pato
        for side in (-5.4, 5.4):
            self.dcircle((42, 26, 18), pt(12.2, side), 2.6)
            self.dcircle((255, 255, 255), pt(13.0, side - 0.8), 1.0)

    def draw_tree(self, cx, cy, scale=1.0):
        s = float(scale)

        # Sombra suave no chao (mesmo padrao do pato e da capivara)
        sw, sh = 46 * s, 18 * s
        shadow_surf = pygame.Surface((self.sv(sw + 4), self.sv(sh + 4)), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (15, 32, 46, 72), (0, 0, self.sv(sw), self.sv(sh)))
        self.screen.blit(shadow_surf, (self.sx(cx - sw / 2), self.sy(cy + 16 * s - sh / 2)))

        # Tronco curto com base firme e luz lateral
        self.dpoly(
            (98, 64, 38),
            [
                (cx - 6.5 * s, cy + 4 * s),
                (cx + 6.5 * s, cy + 4 * s),
                (cx + 8.5 * s, cy + 22 * s),
                (cx - 8.5 * s, cy + 22 * s),
            ],
        )
        self.dpoly(
            (132, 90, 56),
            [
                (cx - 4.5 * s, cy + 5 * s),
                (cx + 1.5 * s, cy + 5 * s),
                (cx + 2.5 * s, cy + 21 * s),
                (cx - 6.0 * s, cy + 21 * s),
            ],
        )

        # Camada base da copa (sombra profunda em tufos)
        base_tufts = [
            (-11, 1, 14),
            (11, 1, 14),
            (0, 4, 15),
            (-9, -10, 13),
            (9, -10, 13),
            (0, -14, 14),
        ]
        for ox, oy, r in base_tufts:
            self.dcircle((56, 104, 48), (cx + ox * s, cy + oy * s), r * s)

        # Camada intermediaria da copa (verde vibrante)
        mid_tufts = [
            (-10, -2, 12.5),
            (10, -2, 12.5),
            (0, 1, 13.5),
            (-7, -11, 11.5),
            (7, -11, 11.5),
            (0, -14, 12.0),
        ]
        for ox, oy, r in mid_tufts:
            self.dcircle((84, 148, 64), (cx + ox * s, cy + oy * s), r * s)

        # Camada iluminada no topo (volume 3/4)
        top_tufts = [
            (-5, -12, 9.0),
            (5, -10, 8.2),
            (-2, -5, 9.5),
        ]
        for ox, oy, r in top_tufts:
            self.dcircle((120, 184, 86), (cx + ox * s, cy + oy * s), r * s)

        # Pontinhos sutis de brilho nas folhas
        self.dcircle((162, 216, 118), (cx - 7 * s, cy - 14 * s), 3.2 * s)
        self.dcircle((162, 216, 118), (cx + 2 * s, cy - 16 * s), 2.4 * s)

    def draw_sand_tile(self, rect, r=0, c=0):
        base = self.pal['sand']
        self.drect(base, rect, border_radius=7)
        # Bevel suave 3/4: borda inferior quente e brilho sutil no topo
        shade = (224, 188, 118) if not self.acc.high_contrast else (228, 184, 78)
        hi = (252, 229, 174) if not self.acc.high_contrast else (255, 232, 154)
        self.drect(shade, (rect.x + 2, rect.bottom - 7, rect.width - 4, 6), border_radius=4)
        self.dline(hi, (rect.x + 6, rect.y + 3), (rect.right - 6, rect.y + 3), 2)

        # Textura sutil deterministica (graozinhos/pedrinhas leves de areia)
        h = (r * 17 + c * 31) % 5
        pebble_dark = (212, 174, 106) if not self.acc.high_contrast else (210, 166, 68)
        pebble_light = (252, 234, 186) if not self.acc.high_contrast else (255, 238, 172)
        dots = [
            (12 + h * 3, 14 + (h % 3) * 4, 2.2, pebble_dark),
            (rect.width - 15 - (h % 3) * 3, rect.height - 16 - (h % 2) * 4, 1.8, pebble_dark),
            (rect.width - 18 + (h % 2) * 3, 15 + (h % 3) * 3, 1.6, pebble_light),
        ]
        for dx, dy, rad, col in dots:
            if 6 < dx < rect.width - 6 and 6 < dy < rect.height - 8:
                self.dcircle(col, (rect.x + dx, rect.y + dy), rad)

    def draw_water_tile(self, rect, r=0, c=0, now_ms=0):
        water_c = self.pal['water']
        self.drect(water_c, rect, border_radius=7)
        if not self.acc.high_contrast:
            # Profundidade sutil na parte inferior e brilho suave no topo
            self.drect((100, 186, 210), (rect.x + 2, rect.bottom - 8, rect.width - 4, 7), border_radius=4)
            self.drect((136, 214, 234), (rect.x + 4, rect.y + 3, rect.width - 8, 5), border_radius=3)
        else:
            self.drect((8, 58, 100), (rect.x + 2, rect.bottom - 8, rect.width - 4, 7), border_radius=4)

        shift = math.sin(now_ms / 700.0 + r * 0.9 + c * 0.7) * 2.2
        wave_c = (180, 226, 245) if self.acc.high_contrast else (82, 168, 196)
        shine_c = (232, 248, 255) if self.acc.high_contrast else (182, 236, 248)

        # Duas ondinhas vetoriais com leve movimento horizontal
        w1x = rect.x + 12 + shift
        w1y = rect.y + 22
        self.dline(wave_c, (w1x, w1y + 3), (w1x + 12, w1y), 2)
        self.dline(wave_c, (w1x + 12, w1y), (w1x + 24, w1y + 3), 2)
        self.dline(shine_c, (w1x + 5, w1y - 2), (w1x + 15, w1y - 2), 1)

        w2x = rect.x + 22 - shift
        w2y = rect.y + 42
        self.dline(wave_c, (w2x, w2y + 3), (w2x + 12, w2y), 2)
        self.dline(wave_c, (w2x + 12, w2y), (w2x + 24, w2y + 3), 2)
        self.dcircle(shine_c, (rect.x + 15, rect.y + 46), 1.6)

    def draw_lilypad(self, rect, r=0, c=0, now_ms=0):
        self.draw_water_tile(rect, r=r, c=c, now_ms=now_ms)
        water_c = self.pal['water']
        cx, cy = rect.center
        bob = math.sin(now_ms / 650.0 + r + c) * 1.0
        cy_b = cy + bob
        rad = max(12, rect.width // 2 - 7)

        # Anel sutil de ondulacao na agua ao redor da folha
        ripple_c = (150, 214, 242) if self.acc.high_contrast else (166, 228, 242)
        self.dcircle(ripple_c, (cx, cy_b + 1), rad + 3, width=1)

        # Sombra suave da folha na agua
        shadow_surf = pygame.Surface((self.sv(rad * 2 + 6), self.sv(rad * 2 + 6)), pygame.SRCALPHA)
        pygame.draw.circle(shadow_surf, (12, 48, 66, 76), (self.sv(rad + 3), self.sv(rad + 3)), self.sv(rad))
        self.screen.blit(shadow_surf, (self.sx(cx - rad - 3), self.sy(cy_b - rad - 1)))

        # Folha em 3 camadas (borda virada escura, corpo verde vivo e centro iluminado)
        self.dcircle((44, 134, 76), (cx, cy_b), rad)
        self.dcircle((70, 176, 106), (cx, cy_b - 0.5), max(4, rad - 3))
        self.dcircle((108, 208, 138), (cx - 1.5, cy_b - 2), max(3, rad - 9))

        # Recorte em V tipico da vitoria-regia
        self.dpoly(water_c, [(cx + 1, cy_b), (cx + rad + 3, cy_b - rad * 0.36), (cx + rad + 3, cy_b + rad * 0.36)])

        # Nervuras radiais delicadas
        vein_c = (48, 136, 78)
        for ang_deg in (125, 180, 235, 290):
            ar = math.radians(ang_deg)
            self.dline(
                vein_c,
                (cx + math.cos(ar) * 3, cy_b + math.sin(ar) * 3),
                (cx + math.cos(ar) * (rad - 5), cy_b + math.sin(ar) * (rad - 5)),
                2,
            )

        # Gotinha de orvalho brilhante
        self.dcircle((224, 248, 255), (cx - rad * 0.35, cy_b - rad * 0.35), 2.3)

        if self.acc.high_contrast:
            self.dcircle((248, 252, 255), (cx, cy_b), rad, width=2)

    def draw_ice(self, rect, r=0, c=0, now_ms=0):
        # Base do bloco de gelo com bevel 3/4 (espessura glacial embaixo e luz no topo)
        self.drect(self.pal['ice_bg'], rect, border_radius=7)
        bottom_c = (138, 198, 232) if self.acc.high_contrast else (162, 216, 242)
        self.drect(bottom_c, (rect.x + 2, rect.bottom - 8, rect.width - 4, 7), border_radius=4)
        self.dline((246, 253, 255), (rect.x + 6, rect.y + 3), (rect.right - 6, rect.y + 3), 2)

        # Facetas diagonais translucidas de gelo polido
        glint_surf = pygame.Surface((self.sv(rect.width), self.sv(rect.height)), pygame.SRCALPHA)
        rw, rh = rect.width, rect.height
        stripe1 = [
            (self.sv(rw * 0.14), self.sv(rh * 0.62)),
            (self.sv(rw * 0.62), self.sv(rh * 0.12)),
            (self.sv(rw * 0.78), self.sv(rh * 0.12)),
            (self.sv(rw * 0.14), self.sv(rh * 0.78)),
        ]
        stripe2 = [
            (self.sv(rw * 0.44), self.sv(rh * 0.84)),
            (self.sv(rw * 0.86), self.sv(rh * 0.42)),
            (self.sv(rw * 0.86), self.sv(rh * 0.56)),
            (self.sv(rw * 0.58), self.sv(rh * 0.84)),
        ]
        pygame.draw.polygon(glint_surf, (255, 255, 255, 135), stripe1)
        pygame.draw.polygon(glint_surf, (255, 255, 255, 105), stripe2)
        self.screen.blit(glint_surf, (self.sx(rect.x), self.sy(rect.y)))

        # Moldura interna cristalina + riscos nitidos de reflexo
        inner = pygame.Rect(rect.x + 3, rect.y + 3, rect.width - 6, rect.height - 6)
        self.drect(self.pal['ice_border'], inner, width=2, border_radius=5)
        self.dline((255, 255, 255), (rect.x + 11, rect.y + 24), (rect.x + 25, rect.y + 10), 3)
        self.dline((255, 255, 255), (rect.right - 24, rect.bottom - 13), (rect.right - 12, rect.bottom - 25), 2)

        # Pequena cintilacao cristalina (estrelinha sutil)
        pulse = 0.5 + 0.5 * math.sin(now_ms / 600.0 + r * 1.3 + c * 1.7)
        sx_off = 14 if (r + c) % 2 == 0 else rect.width - 16
        sy_off = 14 if (r + c) % 2 == 1 else rect.height - 18
        sp_r = 2.2 + pulse * 1.4
        px, py = rect.x + sx_off, rect.y + sy_off
        self.dline((255, 255, 255), (px - sp_r, py), (px + sp_r, py), 1)
        self.dline((255, 255, 255), (px, py - sp_r), (px, py + sp_r), 1)

    def draw_log(self, cx, cy, size=50):
        w = size
        h = int(size * 0.56)

        # Sombra suave no chao (mesmo padrao do pato/arvore)
        sw, sh = w + 4, int(h * 0.52)
        shadow_surf = pygame.Surface((self.sv(sw + 4), self.sv(sh + 4)), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (15, 32, 46, 76), (0, 0, self.sv(sw), self.sv(sh)))
        self.screen.blit(shadow_surf, (self.sx(cx - sw / 2), self.sy(cy + h * 0.36 - sh / 2)))

        body = pygame.Rect(cx - w // 2, cy - h // 2, w, h)
        # Cilindro de madeira com 3 camadas de iluminacao (sombra, corpo, topo claro)
        self.drect((96, 56, 30), body, border_radius=10)
        self.drect((138, 86, 48), (body.x + 1, body.y + 1, body.width - 2, int(body.height * 0.72)), border_radius=9)
        self.drect((168, 112, 68), (body.x + 4, body.y + 3, body.width - 14, max(4, int(body.height * 0.32))), border_radius=5)
        self.drect((78, 44, 22), body, width=2, border_radius=10)

        # Ranhuras da casca e no de madeira
        self.dline((102, 60, 32), (body.x + 8, cy - 3), (body.right - 18, cy - 3), 2)
        self.dline((102, 60, 32), (body.x + 12, cy + 5), (body.right - 20, cy + 5), 2)
        self.dcircle((108, 66, 36), (body.x + 14, cy + 1), 2.8)

        # Corte lateral com aneis concentricos de arvore
        cap_w = max(10, int(h * 0.56))
        cap_h = h - 4
        cap_x = body.right - cap_w - 2
        cap_y = body.y + 2
        self.dellipse((212, 168, 116), (cap_x, cap_y, cap_w, cap_h))
        self.dellipse((166, 118, 72), (cap_x + 3, cap_y + 4, max(4, cap_w - 6), max(4, cap_h - 8)))
        self.dellipse((206, 160, 108), (cap_x + 5, cap_y + 7, max(2, cap_w - 10), max(2, cap_h - 14)))
        self.dcircle((132, 84, 46), (cap_x + cap_w / 2, cy), 2.0)

    def draw_bridge(self, rect, r=0, c=0, now_ms=0):
        self.draw_water_tile(rect, r=r, c=c, now_ms=now_ms)
        cx, cy = rect.center
        bob = math.sin(now_ms / 750.0 + r + c) * 0.8
        cy_b = cy + bob

        # Espuminhas brancas na agua encostando na ponte flutuante
        foam_c = (224, 248, 255)
        self.dline(foam_c, (rect.x + 9, rect.y + 8 + bob), (rect.right - 9, rect.y + 8 + bob), 2)
        self.dline(foam_c, (rect.x + 11, rect.bottom - 8 + bob), (rect.right - 11, rect.bottom - 8 + bob), 2)

        # Sombra submersa na agua abaixo das toras
        sw, sh = rect.width - 8, rect.height - 16
        shadow_surf = pygame.Surface((self.sv(sw + 4), self.sv(sh + 4)), pygame.SRCALPHA)
        pygame.draw.rect(shadow_surf, (10, 46, 68, 92), (0, 0, self.sv(sw), self.sv(sh)), border_radius=self.sv(7))
        self.screen.blit(shadow_surf, (self.sx(rect.x + 4), self.sy(rect.y + 11 + bob)))

        # Duas toras paralelas com volume 3D formando uma ponte segura
        log_h = 19
        log_w = rect.width - 10
        lx = rect.x + 5
        for ly in (cy_b - log_h - 1, cy_b + 1):
            trect = pygame.Rect(lx, ly, log_w, log_h)
            self.drect((102, 62, 34), trect, border_radius=7)
            self.drect((152, 98, 54), (lx + 1, ly + 1, log_w - 2, int(log_h * 0.72)), border_radius=6)
            self.drect((182, 126, 76), (lx + 4, ly + 3, log_w - 14, 5), border_radius=3)
            self.drect((82, 48, 24), trect, width=2, border_radius=7)
            # Corte lateral com miolo claro na ponta direita de cada tora
            self.dellipse((214, 170, 118), (lx + log_w - 11, ly + 2, 9, log_h - 4))
            self.dcircle((144, 92, 52), (lx + log_w - 6.5, ly + log_h / 2), 1.8)

        # Amarracoes de corda dourada prendendo as toras (mesmo tom do capim)
        for rx_off in (13, log_w - 22):
            self.drect((182, 130, 38), (lx + rx_off, cy_b - log_h - 2, 6, log_h * 2 + 4), border_radius=3)
            self.drect((234, 182, 66), (lx + rx_off + 1, cy_b - log_h - 1, 4, log_h * 2 + 2), border_radius=2)

    def draw_grass(self, cx, cy, now_ms=0):
        sway = math.sin(now_ms / 420.0) * 1.8

        # Sombra suave no chao
        sw, sh = 34, 12
        shadow_surf = pygame.Surface((self.sv(sw + 4), self.sv(sh + 4)), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (15, 32, 46, 68), (0, 0, self.sv(sw), self.sv(sh)))
        self.screen.blit(shadow_surf, (self.sx(cx - sw / 2), self.sy(cy + 16 - sh / 2)))

        # Folhas de fundo (sombra verde escura em leque)
        back_blades = [
            [(-8, 15), (-22 + sway * 0.7, -6), (-11 + sway * 0.4, -2), (-2, 14)],
            [(2, 14), (11 + sway * 0.4, -2), (22 + sway * 0.7, -6), (8, 15)],
            [(-5, 15), (-13 + sway * 0.8, -17), (-3 + sway * 0.5, -10), (1, 14)],
            [(-1, 14), (3 + sway * 0.5, -10), (13 + sway * 0.8, -17), (5, 15)],
        ]
        for pts in back_blades:
            self.dpoly((42, 124, 48), [(cx + px, cy + py) for px, py in pts])

        # Folhas principais (verde vibrante e centro iluminado)
        mid_blades = [
            ((66, 166, 62), [(-7, 15), (-18 + sway * 0.8, -11), (-6 + sway * 0.5, -3), (-1, 15)]),
            ((66, 166, 62), [(1, 15), (6 + sway * 0.5, -3), (18 + sway * 0.8, -11), (7, 15)]),
            ((94, 198, 76), [(-4, 15), (-8 + sway * 0.9, -19), (0 + sway * 0.6, -12), (3, 15)]),
            ((94, 198, 76), [(-3, 15), (0 + sway * 0.6, -12), (8 + sway * 0.9, -19), (4, 15)]),
            ((124, 218, 96), [(-3, 15), (0 + sway, -23), (3, 15)]),
        ]
        for col, pts in mid_blades:
            self.dpoly(col, [(cx + px, cy + py) for px, py in pts])

        # Brilhos sutis nas laminas centrais
        self.dline((172, 240, 134), (cx - 1, cy + 7), (cx + sway * 0.75, cy - 16), 2)

        # Amarracao de palha dourada formando um feixe de capim
        self.drect((186, 134, 38), (cx - 12, cy + 10, 24, 7), border_radius=3)
        self.drect((234, 182, 62), (cx - 11, cy + 9, 22, 6), border_radius=3)
        self.dcircle((248, 206, 94), (cx, cy + 12), 3.2)

    def draw_tile_preview(self, g_idx, rect):
        if g_idx == 1:
            self.draw_lilypad(rect)
        elif g_idx == 2:
            self.draw_ice(rect)
        elif g_idx == 3:
            self.draw_sand_tile(rect, 0, 0)
            self.draw_log(rect.centerx, rect.centery, size=rect.width - 12)
        elif g_idx == 4:
            # Icone misto compacto do Modo Secreto (gelo + vitoria-regia + tronco dentro do 46x46)
            self.drect(self.pal['water'], rect, border_radius=7)
            self.drect(self.pal['ice_bg'], (rect.x + 2, rect.y + 2, rect.width // 2 - 2, rect.height - 4), border_radius=5)
            self.dline((255, 255, 255), (rect.x + 6, rect.y + 18), (rect.x + 17, rect.y + 7), 2)
            self.dcircle((70, 176, 106), (rect.right - 12, rect.y + 14), 8)
            self.dpoly(self.pal['water'], [(rect.right - 12, rect.y + 14), (rect.right - 3, rect.y + 11), (rect.right - 3, rect.y + 17)])
            self.draw_log(rect.centerx, rect.bottom - 12, size=rect.width - 14)

    # --- Retangulos clicaveis das telas ---
    def menu_rects(self):
        secret_rect = pygame.Rect(42, 24, 184, 26)
        play_rect = pygame.Rect(42, 322, 344, 42)
        res_rect = pygame.Rect(42, 370, 344, 34)
        acc_rects = {
            'contrast': pygame.Rect(42, 428, 168, 30),
            'large_text': pygame.Rect(218, 428, 168, 30),
            'tts': pygame.Rect(42, 463, 344, 30),
        }
        audio_rects = {
            'music_down': pygame.Rect(42, 502, 36, 28),
            'music_bar': pygame.Rect(83, 502, 262, 28),
            'music_up': pygame.Rect(350, 502, 36, 28),
            'sfx_down': pygame.Rect(42, 535, 36, 28),
            'sfx_bar': pygame.Rect(83, 535, 262, 28),
            'sfx_up': pygame.Rect(350, 535, 36, 28),
        }
        complete_rect = pygame.Rect(42, 574, 344, 34)
        reset_rect = pygame.Rect(42, 614, 344, 34)
        quit_rect = pygame.Rect(42, 654, 344, 34)

        tab_rects = []
        tab_widths = [126, 152, 118, 146]
        tx = 435
        for tw in tab_widths:
            tab_rects.append(pygame.Rect(tx, 140, tw, 34))
            tx += tw + 8

        card_rects = []
        indices = self.engine.groups[self.engine.menu_group]['indices']
        if self.engine.menu_group == 0:
            for pos, p_idx in enumerate(indices):
                col = pos % 2
                row = pos // 2
                card_rects.append((p_idx, pygame.Rect(435 + col * 290, 188 + row * 155, 276, 142)))
        else:
            for pos, p_idx in enumerate(indices):
                col = pos % 2
                row = pos // 2
                card_rects.append((p_idx, pygame.Rect(435 + col * 290, 256 + row * 134, 276, 124)))

        return secret_rect, play_rect, res_rect, acc_rects, audio_rects, complete_rect, reset_rect, quit_rect, tab_rects, card_rects

    def command_buttons(self):
        return [
            ('ANDAR', pygame.Rect(544, 197, 108, 48), self.pal['blue'], True),
            ('ESQUERDA', pygame.Rect(661, 197, 108, 48), self.pal['blue'], True),
            ('DIREITA', pygame.Rect(778, 197, 108, 48), self.pal['blue'], True),
            ('REPETIR 2x', pygame.Rect(895, 197, 108, 48), self.pal['purple'], self.engine.current_phase['repeat']),
        ]

    def game_phase_buttons(self):
        grp = self.engine.groups[self.engine.current_phase['group']]
        indices = grp['indices']
        result = []
        for pos, idx in enumerate(indices):
            result.append((idx, f'FASE {idx + 1}', pygame.Rect(40 + pos * 78, 112, 72, 36)))
        return result

    def game_top_buttons(self):
        return {
            'read': pygame.Rect(548, 36, 84, 38),
            'contrast': pygame.Rect(640, 36, 106, 38),
            'res': pygame.Rect(754, 36, 134, 38),
            'menu': pygame.Rect(896, 36, 126, 38),
        }

    def game_speed_button(self):
        return pygame.Rect(895, 121, 108, 34)

    def game_action_buttons(self):
        return {
            'run': pygame.Rect(544, 514, 141, 41),
            'clear': pygame.Rect(697, 514, 139, 41),
            'reset': pygame.Rect(848, 514, 155, 41),
        }

    # --- Desenho das telas ---
    def draw_menu(self):
        p = self.pal
        self.screen.fill(p['bg'])
        self.drect(p['white'], (18, 18, 1024, 704), border_radius=18)
        if self.acc.high_contrast:
            self.drect(p['divider'], (18, 18, 1024, 704), width=2, border_radius=18)

        secret_rect, play_rect, res_rect, acc_rects, audio_rects, complete_rect, reset_rect, quit_rect, tab_rects, card_rects = self.menu_rects()
        if self.store.secret_unlocked():
            in_secret = self.engine.menu_group == 4
            sec_done = self.store.secret_completed_count()
            sec_total = len(self.store.secret_indices())
            sec_label = f'* VOLTAR ({sec_done}/{sec_total})' if in_secret else f'* SECRETO ({sec_done}/{sec_total})'
            sec_col = p['purple'] if in_secret else p['amber']
            self.button(sec_label, secret_rect, sec_col, True, self.TINY)
            self.drect((255, 224, 92), secret_rect, width=2, border_radius=9)
            title_f = self.TITLE if self.acc.large_text else self.BIG
            self.text('COMANDOS DO PATO', 42, 54, title_f, p['blue'])
            self.text('Programe os movimentos do pato.', 42, 92, self.SMALL, p['dark'])
        else:
            self.text('COMANDOS DO PATO', 42, 34, self.BIG, p['blue'])
            self.text('Aprenda sequenciamento logico', 42, 74, self.SMALL, p['dark'])
            self.text('programando os movimentos do pato.', 42, 92, self.SMALL, p['dark'])

        scene = pygame.Rect(42, 118, 344, 196)
        self.drect(p['water'], scene, border_radius=14)
        for col in range(4):
            self.draw_sand_tile(pygame.Rect(68 + col * 74, 184, 70, 70), 1, col)
        self.draw_sand_tile(pygame.Rect(142, 128, 54, 48), 0, 1)
        self.draw_tree(169, 152, scale=0.72)
        self.draw_duck(103, 219, 1, show_arrow=True)
        self.draw_capy(325, 219)
        self.text_center('Leve o pato ate a capivara!', scene.centerx, 290, self.SMALL, (255, 255, 255))

        g_idx = self.engine.menu_group
        target = self.store.next_playable_in_group(g_idx)
        if self.store.all_group_completed(g_idx):
            play_label = f'REJOGAR - FASE {self.engine.groups[g_idx]["indices"][0] + 1}'
        elif self.store.group_completed_count(g_idx) > 0:
            play_label = f'CONTINUAR - FASE {target + 1}'
        else:
            play_label = f'JOGAR - FASE {target + 1}'
        self.button(play_label, play_rect, p['green'], True, self.FONT)

        res_name = self.resolutions[self.res_index][0]
        self.button(f'RESOLUCAO: {res_name}', res_rect, p['blue'], True, self.SMALL)
        self.text('Acessibilidade (C contraste | R ler | F11)', 42, 410, self.TINY, p['gray'])

        self.button(
            'CONTRASTE: ON' if self.acc.high_contrast else 'CONTRASTE: OFF',
            acc_rects['contrast'],
            p['green'] if self.acc.high_contrast else p['gray'],
            True,
            self.TINY,
        )
        self.button(
            'TEXTO: MAIOR' if self.acc.large_text else 'TEXTO: NORMAL',
            acc_rects['large_text'],
            p['green'] if self.acc.large_text else p['gray'],
            True,
            self.TINY,
        )
        self.button(
            'LEITURA EM VOZ ALTA: ON' if self.acc.tts_enabled else 'LEITURA EM VOZ ALTA: OFF',
            acc_rects['tts'],
            p['purple'] if self.acc.tts_enabled else p['gray'],
            True,
            self.TINY,
        )

        # Controles de volume: Musica e Efeitos Sonoros
        snd = self.engine.sound
        m_vol = snd.music_volume if snd is not None else 0.5
        s_vol = snd.sfx_volume if snd is not None else 0.8
        m_pct = int(round(m_vol * 100))
        s_pct = int(round(s_vol * 100))

        self.button('-', audio_rects['music_down'], p['blue'], m_vol > 0.0, self.SMALL)
        self.button('+', audio_rects['music_up'], p['blue'], m_vol < 1.0, self.SMALL)
        m_bar = audio_rects['music_bar']
        self.drect(p['panel'], m_bar, border_radius=8)
        self.drect(p['divider'] if not self.acc.high_contrast else p['dark'], m_bar, width=2, border_radius=8)
        m_track = pygame.Rect(m_bar.x + 8, m_bar.bottom - 8, m_bar.width - 16, 4)
        self.drect(p['white'] if not self.acc.high_contrast else p['muted'], m_track, border_radius=2)
        if m_vol > 0:
            self.drect(p['blue'], (m_track.x, m_track.y, max(4, int(m_track.width * m_vol)), m_track.height), border_radius=2)
        m_lbl = f'MUSICA: {m_pct}%' if m_pct > 0 else 'MUSICA: MUDO'
        self.text_center(m_lbl, m_bar.centerx, m_bar.y + 10, self.TINY, p['dark'])

        self.button('-', audio_rects['sfx_down'], p['green'], s_vol > 0.0, self.SMALL)
        self.button('+', audio_rects['sfx_up'], p['green'], s_vol < 1.0, self.SMALL)
        s_bar = audio_rects['sfx_bar']
        self.drect(p['panel'], s_bar, border_radius=8)
        self.drect(p['divider'] if not self.acc.high_contrast else p['dark'], s_bar, width=2, border_radius=8)
        s_track = pygame.Rect(s_bar.x + 8, s_bar.bottom - 8, s_bar.width - 16, 4)
        self.drect(p['white'] if not self.acc.high_contrast else p['muted'], s_track, border_radius=2)
        if s_vol > 0:
            self.drect(p['green'], (s_track.x, s_track.y, max(4, int(s_track.width * s_vol)), s_track.height), border_radius=2)
        s_lbl = f'EFEITOS: {s_pct}%' if s_pct > 0 else 'EFEITOS: MUDO'
        self.text_center(s_lbl, s_bar.centerx, s_bar.y + 10, self.TINY, p['dark'])

        self.button('VER TELA DE CONCLUSAO', complete_rect, p['purple'], self.store.can_view_complete(), self.SMALL)
        reset_label = 'CONFIRMAR RESET?' if self.engine.confirm_reset else 'ZERAR PROGRESSO SALVO'
        self.button(
            reset_label,
            reset_rect,
            p['red'] if self.engine.confirm_reset else p['amber'],
            self.store.completed_count() > 0,
            self.SMALL,
        )
        self.button('SAIR DO JOGO', quit_rect, p['gray'], True, self.SMALL)

        # Painel direito: Progresso salvo + abas + selecao de fases
        self.drect(p['panel'], (414, 38, 608, 660), border_radius=15)
        self.text('PROGRESSO E SELECAO DE FASES', 435, 52, self.TITLE, p['dark'])

        main_done = self.store.main_completed_count()
        main_total = len(self.store.main_indices())
        sec_done = self.store.secret_completed_count()
        sec_total = len(self.store.secret_indices())
        tot_t = self.store.total_best_time()
        tot_m = self.store.total_best_moves()
        sec_tag = f' (+{sec_done}/{sec_total} sec.)' if self.store.secret_unlocked() else ''
        summary = (
            f'Concluidas: {main_done}/{main_total}{sec_tag}  |  '
            f'Tempo: {format_time(tot_t)}  |  '
            f'Mov.: {tot_m if tot_m is not None else "-"}'
        )
        self.text(summary, 435, 84, self.TINY if (self.acc.large_text or self.store.secret_unlocked()) else self.SMALL, p['dark'])

        bar_bg = pygame.Rect(435, 110, 566, 16)
        self.drect(p['white'], bar_bg, border_radius=8)
        if main_done > 0:
            if self.store.secret_unlocked() and sec_done > 0:
                fill_w = int(bar_bg.width * (self.store.completed_count() / len(self.engine.phases)))
                bar_col = p['purple'] if self.store.all_completed() else p['green']
            else:
                fill_w = int(bar_bg.width * (main_done / main_total))
                bar_col = p['green'] if main_done == main_total else p['blue']
            self.drect(bar_col, (435, 110, fill_w, 16), border_radius=8)

        for idx_g, trect in enumerate(tab_rects):
            g = self.engine.groups[idx_g]
            active_tab = idx_g == self.engine.menu_group
            g_done = self.store.all_group_completed(idx_g)
            tcol = p['blue'] if active_tab else (p['green'] if g_done else p['gray'])
            self.button(g['label'], trect, tcol, True, self.TINY)

        if self.engine.menu_group == 0:
            for i, card in card_rects:
                ph = self.engine.phases[i]
                rec = self.store.phase_record(i)
                unlocked = self.store.is_unlocked(i)
                done_flag = self.store.is_completed(i)

                bg_card = p['white'] if unlocked else p['locked_bg']
                border_col = p['green'] if done_flag else (p['blue'] if unlocked else p['locked_border'])
                self.drect(bg_card, card, border_radius=12)
                self.drect(border_col, card, width=2, border_radius=12)

                short_name = ph['title'].split(' - ', 1)[1] if ' - ' in ph['title'] else ph['title']
                self.text(f'FASE {i + 1}', card.x + 14, card.y + 10, self.FONT, p['blue'] if unlocked else p['gray'])
                pill_rect = pygame.Rect(card.right - 114, card.y + 10, 102, 22)
                if done_flag:
                    self.button('CONCLUIDA', pill_rect, p['green'], True, self.TINY)
                elif unlocked:
                    self.button('LIBERADA', pill_rect, p['blue'], True, self.TINY)
                else:
                    self.button('BLOQUEADA', pill_rect, p['muted'], True, self.TINY)

                self.text(short_name, card.x + 14, card.y + 38, self.SMALL, p['dark'] if unlocked else p['gray'])
                self.dline(p['divider'], (card.x + 14, card.y + 62), (card.right - 14, card.y + 62), 1)

                if done_flag and rec:
                    self.text(f'Melhor tempo: {format_time(rec["best_time"])}', card.x + 14, card.y + 72, self.SMALL, p['dark'])
                    self.text(f'Movimentos: {rec["best_moves"]} comandos', card.x + 14, card.y + 94, self.SMALL, p['dark'])
                    self.text('Clique para jogar novamente', card.x + 14, card.y + 118, self.TINY, p['green'])
                elif unlocked:
                    self.text('Melhor tempo: --:--', card.x + 14, card.y + 72, self.SMALL, p['gray'])
                    self.text('Movimentos: -', card.x + 14, card.y + 94, self.SMALL, p['gray'])
                    self.text('Clique neste card para jogar', card.x + 14, card.y + 118, self.TINY, p['blue'])
                else:
                    self.text(f'Conclua a Fase {i} para', card.x + 14, card.y + 76, self.SMALL, p['gray'])
                    self.text('desbloquear esta fase.', card.x + 14, card.y + 98, self.SMALL, p['gray'])
        else:
            grp = self.engine.groups[self.engine.menu_group]
            is_secret_tab = bool(grp.get('secret'))
            info_box = pygame.Rect(435, 184, 566, 62)
            self.drect(p['white'], info_box, border_radius=12)
            self.drect(p['purple'] if is_secret_tab else p['blue'], info_box, width=2, border_radius=12)
            self.draw_tile_preview(self.engine.menu_group, pygame.Rect(446, 192, 46, 46))
            self.text(grp['title'], 504, 191, self.FONT, p['purple'] if is_secret_tab else p['blue'])
            self.text(grp['tip'], 504, 218, self.TINY, p['dark'])

            diff_colors = {
                'FACIL': p['green'],
                'MEDIA': p['amber'],
                'DIFICIL': p['red'],
                'AVANCADA': p['blue'],
                'DESAFIO': p['purple'],
                'MESTRE': p['master'],
            }
            for p_idx, card in card_rects:
                ph = self.engine.phases[p_idx]
                rec = self.store.phase_record(p_idx)
                unlocked = self.store.is_unlocked(p_idx)
                done_flag = self.store.is_completed(p_idx)

                bg_card = p['white'] if unlocked else p['locked_bg']
                border_col = p['green'] if done_flag else (p['blue'] if unlocked else p['locked_border'])
                self.drect(bg_card, card, border_radius=12)
                self.drect(border_col, card, width=2, border_radius=12)

                self.text(f'FASE {p_idx + 1}', card.x + 12, card.y + 9, self.FONT, p['blue'] if unlocked else p['gray'])
                pill_rect = pygame.Rect(card.right - 108, card.y + 9, 98, 22)
                if done_flag:
                    self.button('CONCLUIDA', pill_rect, p['green'], True, self.TINY)
                elif unlocked:
                    self.button('LIBERADA', pill_rect, p['blue'], True, self.TINY)
                else:
                    self.button('BLOQUEADA', pill_rect, p['muted'], True, self.TINY)

                diff_rect = pygame.Rect(card.x + 12, card.y + 37, 84, 20)
                self.button(ph['level'], diff_rect, diff_colors.get(ph['level'], p['blue']), unlocked, self.TINY)
                if is_secret_tab and ': ' in ph['title']:
                    sub_lbl = ph['title'].split(': ', 1)[1]
                    self.text(sub_lbl, card.x + 104, card.y + 40, self.TINY, p['dark'] if unlocked else p['gray'])
                self.dline(p['divider'], (card.x + 12, card.y + 63), (card.right - 12, card.y + 63), 1)

                if done_flag and rec:
                    self.text(
                        f'Tempo: {format_time(rec["best_time"])}  |  Mov.: {rec["best_moves"]}',
                        card.x + 12,
                        card.y + 71,
                        self.TINY if self.acc.large_text else self.SMALL,
                        p['dark'],
                    )
                    self.text('Clique para rejogar', card.x + 12, card.y + 97, self.TINY, p['green'])
                elif unlocked:
                    self.text('Tempo: --:--  |  Mov.: -', card.x + 12, card.y + 71, self.TINY if self.acc.large_text else self.SMALL, p['gray'])
                    self.text('Clique neste card para jogar', card.x + 12, card.y + 97, self.TINY, p['blue'])
                else:
                    self.text(f'Conclua a Fase {p_idx} para', card.x + 12, card.y + 70, self.TINY, p['gray'])
                    self.text('desbloquear esta fase.', card.x + 12, card.y + 88, self.TINY, p['gray'])

        self.text('Progresso salvo automaticamente entre sessoes (progresso.json).', 435, 666, self.TINY, p['gray'])

    def draw_game(self, now_ms=None):
        p = self.pal
        e = self.engine
        ph = e.current_phase
        if now_ms is None:
            now_ms = pygame.time.get_ticks() if pygame.get_init() else e.last_now_ms

        self.screen.fill(p['bg'])
        self.drect(p['white'], (18, 18, 1024, 704), border_radius=18)
        if self.acc.high_contrast:
            self.drect(p['divider'], (18, 18, 1024, 704), width=2, border_radius=18)

        self.text('COMANDOS DO PATO', 38, 31, self.BIG, p['blue'])
        self.text('Aprenda sequenciamento logico programando os movimentos do pato.', 40, 74, self.SMALL, p['dark'])

        top = self.game_top_buttons()
        self.button('LER (R)', top['read'], p['purple'], True, self.TINY)
        self.button(
            'CONTRASTE' if not self.acc.high_contrast else 'PADRAO',
            top['contrast'],
            p['green'] if self.acc.high_contrast else p['amber'],
            True,
            self.TINY,
        )
        self.button(f'TELA: {self.resolutions[self.res_index][0]}', top['res'], p['blue'], True, self.TINY)
        self.button('MENU', top['menu'], p['gray'], True, self.SMALL)

        for idx, label, brect in self.game_phase_buttons():
            unlocked = self.store.is_unlocked(idx)
            if e.phase == idx:
                col = p['blue']
            elif self.store.is_completed(idx):
                col = p['green']
            elif unlocked:
                col = p['gray']
            else:
                col = p['muted']
            self.button(label, brect, col, unlocked)

        self.text(ph['title'], 40, 165, self.TITLE if len(ph['title']) > 24 else self.BIG, p['dark'])
        self.text(ph['desc'], 40, 204, self.TINY if self.acc.large_text else self.SMALL, p['dark'])

        cell = 69
        ox = 54
        oy = 238
        preview_rc = e.next_preview_cell() if (not e.running and not e.dead and not e.won) else None
        vis_r, vis_c, vis_ang, hop_px, wobble_deg, is_sliding = e.get_duck_visual(now_ms=now_ms)
        anim_log = e.get_animated_log(now_ms=now_ms)
        anim_log_target = anim_log[1] if anim_log else None
        anim_log_to_bridge = anim_log[2] if anim_log else False

        for r in range(GRID_SIZE):
            for c in range(GRID_SIZE):
                tile = e.board[r][c]
                # Enquanto o tronco ainda desliza ate virar ponte, mostra agua por baixo
                if anim_log_to_bridge and anim_log_target == (r, c):
                    tile = 0
                rect = pygame.Rect(ox + c * cell, oy + r * cell, cell - 3, cell - 3)
                if tile == 0:
                    self.draw_water_tile(rect, r=r, c=c, now_ms=now_ms)
                elif tile == 1:
                    self.draw_sand_tile(rect, r=r, c=c)
                elif tile == 2:
                    self.draw_sand_tile(rect, r=r, c=c)
                    self.draw_tree(*rect.center)
                elif tile == 3:
                    self.draw_lilypad(rect, r=r, c=c, now_ms=now_ms)
                elif tile == 4:
                    self.draw_ice(rect, r=r, c=c, now_ms=now_ms)
                elif tile == 6:
                    self.draw_bridge(rect, r=r, c=c, now_ms=now_ms)

                if p['tile_outline'] is not None:
                    self.drect(p['tile_outline'], rect, width=1, border_radius=7)

                if (r, c) in e.logs and (r, c) != anim_log_target:
                    self.draw_log(*rect.center, size=50)
                if (r, c) in e.grass:
                    self.drect(p['green'], rect, width=3, border_radius=7)
                    self.draw_grass(*rect.center, now_ms=now_ms)
                if (r, c) == ph['goal']:
                    ring_c = p['amber'] if e.grass else p['green']
                    self.drect(ring_c, rect, width=3, border_radius=7)
                    dc_g = vis_c - c
                    dr_g = vis_r - r
                    capy_ang = math.degrees(math.atan2(dc_g, -dr_g)) if (dc_g * dc_g + dr_g * dr_g) > 0.04 else 270.0
                    capy_hop = abs(math.sin((now_ms - e.win_anim_start_ms) / 210.0 + 1.4)) * 7.0 if e.won else 0.0
                    capy_cx = rect.centerx + (10 if e.won else 0)
                    self.draw_capy(capy_cx, rect.centery, angle_deg=capy_ang, hop_px=capy_hop)
                if preview_rc == (r, c):
                    self.drect(p['blue'], pygame.Rect(rect.x + 4, rect.y + 4, rect.width - 8, rect.height - 8), width=2, border_radius=5)

        if anim_log is not None:
            (lr, lc), _, _ = anim_log
            self.draw_log(
                ox + lc * cell + (cell - 3) // 2,
                oy + lr * cell + (cell - 3) // 2,
                size=50,
            )

        active_fx = e.get_active_fx(now_ms=now_ms)
        for fx_kind, fr, fc, fx_t in active_fx:
            if fx_kind == 'lilypad_break':
                self.draw_lilypad_break_fx(
                    ox + fc * cell + (cell - 3) // 2,
                    oy + fr * cell + (cell - 3) // 2,
                    fx_t,
                )

        splash = e.get_splash_visual(now_ms=now_ms)
        duck_scale = 1.0
        duck_hop = hop_px
        duck_wobble = wobble_deg
        show_duck_arrow = True
        if splash is not None:
            wr, wc, sp_t = splash
            show_duck_arrow = False
            if sp_t >= 0.45:
                duck_scale = max(0.22, 1.0 - ((sp_t - 0.45) / 0.55) * 0.78)
        elif e.won:
            win_elapsed = max(0, now_ms - e.win_anim_start_ms)
            duck_hop = max(duck_hop, abs(math.sin(win_elapsed / 210.0)) * 8.0)
            duck_wobble = math.sin(win_elapsed / 160.0) * 6.0
            show_duck_arrow = False

        duck_cx = ox + vis_c * cell + (cell - 3) // 2 - (10 if e.won else 0)
        duck_cy = oy + vis_r * cell + (cell - 3) // 2
        self.draw_duck(
            duck_cx,
            duck_cy,
            e.duck[2],
            show_arrow=show_duck_arrow,
            angle_deg=90.0 if e.won else vis_ang,
            hop_px=duck_hop,
            wobble_deg=duck_wobble,
            is_sliding=is_sliding,
            scale=duck_scale,
        )

        for fx_kind, fr, fc, fx_t in active_fx:
            if fx_kind == 'grass_pickup':
                self.draw_grass_pickup_fx(
                    ox + fc * cell + (cell - 3) // 2,
                    oy + fr * cell + (cell - 3) // 2,
                    fx_t,
                )
            elif fx_kind == 'tree_bump':
                self.draw_tree_bump_fx(
                    ox + fc * cell + (cell - 3) // 2,
                    oy + fr * cell + (cell - 3) // 2,
                    fx_t,
                )

        if splash is not None:
            wr, wc, sp_t = splash
            self.draw_splash_fx(
                ox + wc * cell + (cell - 3) // 2,
                oy + wr * cell + (cell - 3) // 2,
                sp_t,
            )
        elif e.won:
            gr, gc = ph['goal']
            self.draw_victory_fx(
                ox + gc * cell + (cell - 3) // 2,
                oy + gr * cell + (cell - 3) // 2,
                max(0, now_ms - e.win_anim_start_ms),
            )

        # Indicador textual de direcao (guia visual padrao)
        self.text(f'Direcao do pato: {DIR_NAMES[e.duck[2]]}', 54, 650, self.TINY, p['blue'])

        self.drect(p['panel'], (522, 105, 502, 560), border_radius=13)
        speed_unlocked = self.store.speed_2x_unlocked()
        if speed_unlocked:
            self.text('PAINEL DE COMANDOS', 544, 126, self.TITLE, p['dark'])
            speed_label = 'VEL: 2x' if e.speed_multiplier == 2 else 'VEL: 1x'
            speed_col = p['purple'] if e.speed_multiplier == 2 else p['gray']
            self.button(speed_label, self.game_speed_button(), speed_col, True, self.SMALL)
        else:
            self.text('PAINEL DE COMANDOS', 544, 124, self.TITLE if self.acc.large_text else self.BIG, p['dark'])
        self.text('Clique para adicionar. Clique na fila para remover.', 544, 164, self.TINY if self.acc.large_text else self.SMALL, p['dark'])
        for label, rect, color, allowed in self.command_buttons():
            self.button(label, rect, color, allowed)

        self.text(f'FILA DE EXECUCAO (max. {MAX_QUEUE})', 544, 272, self.SMALL if self.acc.large_text else self.FONT, p['dark'])
        self.drect(p['white'], (542, 300, 461, 204), border_radius=9)
        if not e.queue:
            self.text('A fila esta vazia.', 558, 322, self.SMALL, p['gray'])
        for i, cmd in enumerate(e.queue):
            col = i % 2
            row = i // 2
            if row >= 10:
                break
            rect = pygame.Rect(551 + col * 224, 306 + row * 19, 214, 18)
            bg = p['red'] if i == e.failed else (p['active_green'] if i == e.active else p['queue_idle'])
            prefix = '[X] ' if i == e.failed else ('[>] ' if i == e.active else '')
            sym = f' ({CMD_SYMBOLS[cmd]})' if not prefix else ''
            self.button(f'{prefix}{i + 1}. {LABEL[cmd]}{sym}', rect, bg, True, self.TINY)

        actions = self.game_action_buttons()
        self.button('EXECUTAR', actions['run'], p['green'], not e.running and not e.won)
        self.button('LIMPAR', actions['clear'], p['red'], bool(e.queue) and not e.running and not e.dead)
        self.button('REINICIAR', actions['reset'], p['amber'], not e.running)

        rec = self.store.phase_record(e.phase)
        current_sec = e.phase_elapsed_ms / 1000.0
        total_gr = len(ph['grass'])
        if total_gr == 1:
            gr_str = f'   |   Capim: {"OK" if not e.grass else "Falta"}'
        elif total_gr > 1:
            gr_str = f'   |   Capim: {total_gr - len(e.grass)}/{total_gr}'
        else:
            gr_str = ''
        self.text(
            f'Tempo: {format_time(current_sec)}   |   Tentativas: {e.attempts}   |   Comandos: {len(e.queue)}{gr_str}',
            544,
            566,
            self.TINY if (total_gr or self.acc.large_text) else self.SMALL,
            p['dark'],
        )
        if rec:
            rec_line = f'Recorde salvo: {format_time(rec["best_time"])}   |   Menor mov.: {rec["best_moves"]}'
        else:
            rec_line = 'Recorde salvo: --:--   |   Menor mov.: -'
        self.text(rec_line, 544, 588, self.TINY, p['blue'] if rec else p['gray'])

        main_end = len(self.store.main_indices()) - 1
        if e.phase == len(e.phases) - 1:
            next_label = 'CONCLUIR JOGO'
            next_col = p['green']
        elif e.phase == main_end and self.store.secret_unlocked():
            next_label = 'IR PARA FASES SECRETAS'
            next_col = p['purple']
        elif e.phase == main_end:
            next_label = 'CONCLUIR JOGO'
            next_col = p['green']
        else:
            next_label = 'PROXIMA FASE'
            next_col = p['blue']
        self.button(next_label, pygame.Rect(544, 615, 459, 41), next_col, e.won)

        status_bg = p['status_err'] if e.failed >= 0 else (p['status_win'] if e.won else p['status_ok'])
        self.drect(status_bg, (39, 670, 985, 36), border_radius=8)
        self.text(
            e.message[:100],
            51,
            679,
            self.TINY if self.acc.large_text else self.SMALL,
            p['status_err_text'] if e.failed >= 0 else p['dark'],
        )

        if e.dead:
            shade = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
            shade.fill((8, 18, 31, 200))
            self.screen.blit(shade, (0, 0))
            panel = pygame.Rect(W // 2 - 265, H // 2 - 145, 530, 315)
            self.drect(p['gameover_bg'], panel, border_radius=20)
            self.drect(p['red'], panel, width=4, border_radius=20)
            self.text_center('GAME OVER - VOCE MORREU!', W // 2, H // 2 - 90, self.BIG, p['red'])
            self.text_center(e.death_reason, W // 2, H // 2 - 32, self.SMALL if self.acc.large_text else self.FONT, p['dark'])
            self.text_center('O pato voltou ao inicio. Ajuste a fila e tente outra vez.', W // 2, H // 2 + 8, self.SMALL, p['dark'])
            self.button('TENTAR NOVAMENTE', pygame.Rect(W // 2 - 115, H // 2 + 78, 230, 48), p['blue'])

    def draw_complete(self):
        p = self.pal
        self.screen.fill(p['bg'])
        self.drect(p['white'], (18, 18, 1024, 704), border_radius=18)

        title_msg = 'PARABENS! JOGO CONCLUIDO!' if self.store.all_completed() else 'PARABENS! FASES CONCLUIDAS!'
        self.text_center(title_msg, W // 2, 54, self.BIG, p['blue'])
        self.text_center(
            f'Voce concluiu {self.store.completed_count()} de {len(self.engine.phases)} fases em Comandos do Pato.',
            W // 2,
            92,
            self.FONT,
            p['dark'],
        )

        banner = pygame.Rect(140, 116, 780, 96)
        self.drect(p['water'], banner, border_radius=14)
        for idx in range(5):
            self.draw_sand_tile(pygame.Rect(345 + idx * 74, 130, 68, 68), 0, idx)
        self.draw_duck(454, 165, 1, show_arrow=False)
        self.draw_capy(602, 165)

        box = pygame.Rect(50, 224, 960, 404)
        self.drect(p['panel'], box, border_radius=14)
        self.text('RESUMO DOS SEUS MELHORES RESULTADOS (24 FASES)', 72, 236, self.TITLE, p['dark'])

        quads = [(0, 72, 270), (1, 536, 270), (2, 72, 424), (3, 536, 424)]
        for g_idx, qx, qy in quads:
            grp = self.engine.groups[g_idx]
            self.text(grp['title'], qx, qy, self.TINY, p['blue'])
            self.text('TEMPO', qx + 314, qy, self.TINY, p['blue'])
            self.text('MOV.', qx + 388, qy, self.TINY, p['blue'])
            self.dline(p['divider'], (qx, qy + 18), (qx + 448, qy + 18), 1)
            for row_i, p_idx in enumerate(grp['indices']):
                ry = qy + 23 + row_i * 21
                rec = self.store.phase_record(p_idx)
                if row_i % 2 == 0:
                    self.drect(p['white'], (qx, ry - 2, 448, 19), border_radius=4)
                short = self.engine.phases[p_idx]['title'].replace('Fase ', 'F')
                self.text(short[:32], qx + 6, ry, self.TINY, p['dark'])
                self.text(format_time(rec['best_time']) if rec else '--:--', qx + 310, ry, self.TINY, p['dark'])
                self.text(f'{rec["best_moves"]}' if rec else '-', qx + 394, ry, self.TINY, p['dark'])

        self.dline(p['divider'], (72, 582), (986, 582), 2)
        tot_m = self.store.total_best_moves()
        sec_info = (
            f'   |   Secretas: {self.store.secret_completed_count()}/{len(self.store.secret_indices())}'
            if self.store.secret_unlocked()
            else ''
        )
        self.text(
            f'TOTAL: {self.store.main_completed_count()}/{len(self.store.main_indices())} principais{sec_info}   |   '
            f'Tempo: {format_time(self.store.total_best_time())}   |   '
            f'Mov.: {tot_m if tot_m is not None else "-"}',
            72,
            592,
            self.TINY if (self.acc.large_text or self.store.secret_unlocked()) else self.SMALL,
            p['green'],
        )

        btn_f = self.SMALL if self.acc.large_text else self.FONT
        self.button('VOLTAR AO MENU', pygame.Rect(275, 646, 240, 48), p['blue'], True, btn_f)
        self.button('JOGAR NOVAMENTE', pygame.Rect(545, 646, 240, 48), p['green'], True, btn_f)

    def draw(self, now_ms=None):
        if self.engine.mode == 'game':
            self.draw_game(now_ms=now_ms)
        elif self.engine.mode == 'complete':
            self.draw_complete()
        else:
            self.draw_menu()
