"""Arma los logotipos de la ficha de la Microsoft Store: el arte de póster (9:16, 720×1080) y el arte de
caja (1:1, 1080×1080). Son el cielo, el mar, la isla y el gato del menú, con el título.

    python herramientas/logos_tienda.py

Los deja en tienda/logos/."""

import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import pygame  # noqa: E402

ESCALA = 1.5                     # 1280×720 lógicos -> 1920×1080 píxeles
SALIDA = os.path.join(RAIZ, "tienda", "logos")


def armar(ancho, tam_titulo, isla_w, y_titulo):
    """Dibuja la escena entera y devuelve la franja del medio de ancho lógico `ancho` (alto: 720)."""
    from juego import paisaje, pincel, ui
    from juego.escenas.base import CREMA
    from juego.gato import Gato
    from juego.lienzo import Lienzo
    from juego.ui import ALTO, ANCHO, BORDE, SOL

    medio = ANCHO // 2
    hoja = Lienzo(ANCHO, ALTO, alfa=False)
    with pincel.siempre():
        paisaje.Cielo(semilla=2, nubes=4).dibujar(hoja, sol=False)
        paisaje.Mar(500).dibujar(hoja)
        paisaje.dibujar_isla(hoja, (medio - isla_w // 2, 520), isla_w, 200, ui.PASTO, semilla=5, palmeras=2)
        gato = Gato(190)
        gato.reaccionar("feliz", 9, saltar=False)
        gato.actualizar(0.3)
        gato.dibujar(hoja, (medio, 660))
        titulo = ui.texto_borde("Derivia", tam_titulo, SOL, BORDE, 6)
        hoja.blit(titulo, titulo.get_rect(midtop=(medio, y_titulo)))
        y = y_titulo + titulo.get_height() + 6
        for renglon in ("Derivadas e integrales,", "isla por isla"):
            t = ui.texto_borde(renglon, 30, CREMA, BORDE, 3)
            hoja.blit(t, t.get_rect(midtop=(medio, y)))
            y += t.get_height() - 4
    x = round((medio - ancho / 2) * ESCALA)
    return hoja.sup.subsurface((x, 0, round(ancho * ESCALA), hoja.sup.get_height())).copy()


def main():
    pygame.init()
    pygame.display.set_mode((1, 1))
    from juego.lienzo import poner_escala
    poner_escala(ESCALA)
    os.makedirs(SALIDA, exist_ok=True)
    for nombre, args in (("poster-9x16-720x1080.png", (480, 96, 440, 70)),
                         ("caja-1x1-1080x1080.png", (720, 120, 560, 40))):
        sup = armar(*args)
        pygame.image.save(sup, os.path.join(SALIDA, nombre))
        print("  ", nombre, sup.get_size())


if __name__ == "__main__":
    main()
