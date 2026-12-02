"""El taller: dibuja las piezas pesadas de las islas del mapa en otros procesos.

Las olas y la base de cada isla se pintan con Skia y tardan mucho (en una compu común, cerca de un
segundo por isla). Skia no suelta a Python mientras pinta, así que si se pintan en un hilo del juego
la animación igual se traba. El taller las pinta en procesos aparte (en otros núcleos de la compu, de
a varias islas a la vez) y le manda al juego las piezas terminadas, que van a las mismas memorias
donde el juego las buscaría: cuando el mapa arma una isla, ya encuentra todo hecho.

Si el taller no puede arrancar o tarda demasiado, no pasa nada: el juego pinta lo que falte él mismo,
como siempre."""

import logging
import os

log = logging.getLogger(__name__)

MAX_AYUDANTES = 3        # procesos que pintan a la vez (cada uno usa un núcleo y ~150 MB)
_ABIERTOS = []           # talleres con ayudantes que pueden seguir andando (ver cerrar_todos)


# ------------------------------------------------ las piezas de cada isla (las usan el mapa y el taller)
def fondo_isla(idx):
    """El cielo y el mar de la isla idx del mapa."""
    from . import paisaje, ui
    from .mundos import MUNDOS
    t = paisaje.tema(MUNDOS[idx].id)
    return (paisaje.Cielo(semilla=4, nubes=5, tema=t),
            paisaje.Mar(215, [ui.aclarar(t["mar"][0], 0.1)] + t["mar"]))


def dibujar_isla(sup, idx):
    """La isla idx del mapa (arena, pasto y palmeras), sin el camino ni los niveles."""
    from . import paisaje
    from .mundos import MUNDOS
    paisaje.isla_tema(sup, (100, 205), 1080, 500, paisaje.tema(MUNDOS[idx].id), semilla=idx * 7 + 1, palmeras=4,
                      palmeras_borde=True)


# ------------------------------------------------ en el proceso ayudante
def _memorias():
    from . import paisaje, pincel
    return {"pincel": pincel._CACHE, "paisaje": paisaje._CACHE}


def _empezar_ayudante():
    os.environ["SDL_VIDEODRIVER"] = "dummy"      # sin ventana ni sonido: solo pinta
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    _prioridad_baja()


def _prioridad_baja():
    """Que el ayudante le deje la compu al juego cuando el juego la necesita (así la animación no se
    traba aunque la compu tenga pocos núcleos)."""
    try:
        if os.name == "nt":
            import ctypes
            BAJO_LO_NORMAL = 0x4000                  # BELOW_NORMAL_PRIORITY_CLASS
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), BAJO_LO_NORMAL)
        else:
            os.nice(10)
    except Exception:
        pass


# piezas que el juego no necesita recibir: la base de la isla ya viene adentro de la isla terminada
NO_MANDAR = {"isla_base"}


def pintar_isla(idx, escala):
    """(En un proceso ayudante.) Pinta las piezas de la isla idx y las devuelve como bytes:
    {memoria: [(clave, ancho_lógico, alto_lógico, escala, alfa, tamaño, bytes)]}."""
    import pygame

    from . import lienzo, pincel
    from .lienzo import Lienzo
    from .ui import ALTO, ANCHO
    lienzo.poner_escala(escala)
    memorias = _memorias()
    antes = {nombre: set(m) for nombre, m in memorias.items()}
    with pincel.siempre():
        cielo, mar = fondo_isla(idx)
        hoja = Lienzo(ANCHO, ALTO, alfa=False)
        cielo.dibujar(hoja)
        mar.dibujar(hoja)
        dibujar_isla(Lienzo(ANCHO, ALTO), idx)
    piezas = {}
    for nombre, memoria in memorias.items():
        piezas[nombre] = [(clave, v.w, v.h, v.e, bool(v.sup.get_flags() & pygame.SRCALPHA), v.sup.get_size(),
                           bytes(v.sup.get_buffer()))
                          for clave, v in memoria.items()
                          if clave not in antes[nombre] and isinstance(v, Lienzo) and v.sup.get_bitsize() == 32
                          and not (isinstance(clave, tuple) and clave and clave[0] in NO_MANDAR)]
    return piezas


def _ayudante(conexion, islas, escala):
    """(Un proceso ayudante.) Pinta sus islas en orden y guarda las piezas; se las manda al juego recién
    cuando el juego se las pide (así el juego las recibe cuando le conviene y no en plena animación)."""
    _empezar_ayudante()
    hechas, pedidas = {}, []

    def atender():
        while pedidas and pedidas[0] in hechas:
            conexion.send(hechas.pop(pedidas.pop(0)))

    try:
        for idx in islas:
            try:
                hechas[idx] = pintar_isla(idx, escala)
            except Exception as error:          # esa isla la pinta el juego
                hechas[idx] = error
            while conexion.poll():
                pedidas.append(conexion.recv())
            atender()
        while True:                             # ya pintó todo: entrega lo que le pidan
            pedidas.append(conexion.recv())
            atender()
    except (EOFError, OSError):                 # el juego cerró la conexión: terminó
        pass


# ------------------------------------------------ en el juego
def _guardar(piezas, escala):
    """Pone las piezas que mandó un ayudante en las memorias del juego (tal cual, sin convertir)."""
    import pygame

    from . import lienzo
    from .lienzo import Lienzo
    if lienzo.escala() != escala:                # cambió el tamaño de la ventana: ya no sirven
        return
    memorias = _memorias()
    for nombre, lista in piezas.items():
        memoria = memorias[nombre]
        for clave, w, h, e, alfa, tam, datos in lista:
            if clave in memoria:
                continue
            sup = pygame.Surface(tam, pygame.SRCALPHA if alfa else 0)
            if sup.get_bitsize() != 32 or sup.get_pitch() * tam[1] != len(datos):
                continue                         # (formato distinto: que la pinte el juego)
            sup.get_buffer().write(datos)
            memoria[clave] = Lienzo(w, h, sup=sup, e=e)


class Taller:
    """Reparte las islas entre procesos ayudantes, que empiezan a pintar ya. Después, recibir(idx) trae
    las piezas de una isla (esperando si todavía no está); si no llegan, las pinta el juego."""

    def __init__(self, islas, escala, ayudantes=None):
        self.escala = escala
        self.pintadas = 0                         # islas que llegaron del taller (para la autoprueba)
        self.ayudantes = 0
        self._de = {}                             # isla -> conexión con su ayudante
        self._procesos = []
        nucleos = os.cpu_count() or 2
        # quedan libres un núcleo para el dibujo del juego y otro para la carga de SymPy y matplotlib
        n = ayudantes or max(1, min(MAX_AYUDANTES, nucleos - 2, len(islas)))
        if not islas:
            return
        try:
            import atexit
            import multiprocessing
            ctx = multiprocessing.get_context("spawn")
            for k in range(n):
                suyas = islas[k::n]             # repartidas en orden: las primeras salen enseguida
                propia, del_ayudante = ctx.Pipe()
                proceso = ctx.Process(target=_ayudante, args=(del_ayudante, suyas, escala), name=f"taller-{k}",
                                      daemon=True)
                proceso.start()
                del_ayudante.close()
                self._procesos.append((proceso, propia))
                self._de.update(dict.fromkeys(suyas, propia))
                self.ayudantes += 1
            _ABIERTOS.append(self)
            # al salir de Python, cerrar los ayudantes antes de que multiprocessing se quede esperándolos:
            # atexit corre primero lo último que se anotó, y multiprocessing se anota al arrancar el primer
            # proceso (por eso esto va después, y se vuelve a anotar cada vez para quedar último)
            atexit.unregister(cerrar_todos)
            atexit.register(cerrar_todos)
        except Exception:
            log.warning("No arrancó el taller: el juego pinta las islas", exc_info=True)
            self.cancelar()

    def recibir(self, idx, tope):
        """Pide las piezas de la isla idx y las guarda en las memorias del juego. False si no llegaron en
        tope segundos (entonces conviene cancelar(): lo que falte lo pinta el juego)."""
        conexion = self._de.pop(idx, None)
        if conexion is None:
            return True
        try:
            conexion.send(idx)
            if not conexion.poll(tope):
                return False
            piezas = conexion.recv()
        except (EOFError, OSError):
            log.warning("Se cortó el taller: el juego pinta la isla %s", idx)
            return True
        if isinstance(piezas, Exception):
            log.warning("El taller no pudo pintar la isla %s (%s): la pinta el juego", idx, piezas)
        else:
            _guardar(piezas, self.escala)
            self.pintadas += 1
        return True

    def cancelar(self):
        """Cerrar los ayudantes (lo que falte lo pinta el juego)."""
        self._de.clear()
        for proceso, conexion in self._procesos:
            conexion.close()
            if proceso.is_alive():
                proceso.kill()                  # (kill y no terminate: SDL puede ignorar el aviso de cerrar)
        self._procesos = []


def cerrar_todos():
    """Al cerrar el juego: que no queden ayudantes pintando."""
    while _ABIERTOS:
        _ABIERTOS.pop().cancelar()
