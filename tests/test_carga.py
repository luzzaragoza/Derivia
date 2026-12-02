"""Pruebas de la pantalla de carga: que la animación no se trabe y que la medición lo detecte.

La medición de verdad (a 60 cuadros por segundo, en Full HD, con todas las islas abiertas) la hace la
autoprueba (python main.py --autoprueba), que también corre sobre el juego armado en Windows. Acá se
prueba que esa medición avise cuando algo traba la animación.

Correr con:  python tests/test_carga.py"""

import os
import sys
import tempfile
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["APPDATA"] = os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(prefix="derivia_carga_")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pygame  # noqa: E402

from juego import app as juego_app  # noqa: E402
from juego import autoprueba, escenas  # noqa: E402
from juego.app import App  # noqa: E402

pygame.init()


def test_juzgar_cuadros_parejos():
    _, problema = autoprueba.juzgar_carga([(17, True)] * 100)
    assert problema is None


def test_juzgar_detecta_saltitos_con_el_gato_saltando():
    cuadros = [(17, True)] * 80 + [(30, True)] * 20
    _, problema = autoprueba.juzgar_carga(cuadros)
    assert problema and "se traba" in problema


def test_juzgar_tolera_cuadros_largos_con_el_gato_quieto():
    # armando las islas el gato está sentado: ahí un cuadro de 30 ms no se nota
    _, problema = autoprueba.juzgar_carga([(17, True)] * 80 + [(30, False)] * 20)
    assert problema is None


def test_juzgar_detecta_un_congelamiento():
    cuadros = [(17, True)] * 50 + [(400, False)] + [(17, False)] * 10
    _, problema = autoprueba.juzgar_carga(cuadros)
    assert problema and "congela" in problema


def test_los_primeros_cuadros_no_cuentan():
    _, problema = autoprueba.juzgar_carga([(300, True)] * autoprueba.PRIMEROS + [(17, True)] * 60)
    assert problema is None


def test_la_medicion_atrapa_una_carga_que_traba():
    """Si algo hace lento cada cuadro (como pasaba al armar las islas en el hilo principal), falla."""
    original, lista = escenas.Carga.dibujar, juego_app.precarga_lista
    llamadas = [0]

    def dibujar_lento(self, sup):
        original(self, sup)
        time.sleep(0.03)

    def precarga_lenta():           # 60 cuadros de carga con el gato saltando (la precarga ya se hizo antes)
        llamadas[0] += 1
        return llamadas[0] > 60 and lista()

    escenas.Carga.dibujar, juego_app.precarga_lista = dibujar_lento, precarga_lenta
    try:
        app = App(pygame.display.set_mode((1280, 720)))
        _, problema = autoprueba.juzgar_carga(autoprueba.medir_carga(app))
    finally:
        escenas.Carga.dibujar, juego_app.precarga_lista = original, lista
    assert problema and "se traba" in problema, problema


def test_el_gato_se_sienta_mientras_se_arman_las_islas():
    app = App(pygame.display.set_mode((1280, 720)))
    carga = app.escena
    assert isinstance(carga, escenas.Carga) and carga.animo == 1
    while isinstance(app.escena, escenas.Carga):
        carga.actualizar(1 / 60)
        time.sleep(0.005)
    assert carga.pasos is not None and carga.animo == 0      # se sentó antes de empezar con las islas


def main():
    pruebas = [f for nombre, f in sorted(globals().items()) if nombre.startswith("test_")]
    for f in pruebas:
        f()
        print("  ok", f.__name__)
    print(f"Todo OK ({len(pruebas)} pruebas)")


if __name__ == "__main__":
    main()
