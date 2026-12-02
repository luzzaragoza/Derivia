"""La pantalla de carga al abrir el juego.

Mientras se ve al gato y una barra, se carga todo lo pesado: SymPy, matplotlib y la música (ver
app.precargar_en_segundo_plano) y después las islas del mapa. Todo en un hilo aparte: el hilo
principal solo dibuja esta pantalla, así el gato salta sin trabarse. Las piezas más pesadas de las
islas (olas y bases, pintadas con Skia) las pinta desde el principio el taller, en otros procesos
(ver taller.py); el hilo de las islas solo las junta. Del menú en adelante no queda nada por cargar.

Python corre un hilo a la vez y por defecto cambia de hilo cada 5 ms: mientras dura la carga se
cambia cada medio milisegundo, para que el cuadro no espere su turno detrás de la carga."""

import logging
import math
import random
import sys
import threading
import time

from .. import escenas, lienzo, paisaje, pincel, taller, ui
from ..gato import Gato
from ..sonido import sonidos
from ..ui import ANCHO, BORDE, SOL, TINTA
from .base import CREMA, Escena

CONSEJOS = [
    "No hace falta simplificar: si es la misma función escrita distinto, está bien.",
    "En una fracción del teclado, con ▶ pasás del numerador al denominador.",
    "Lo que te sale mal va al cuaderno de errores, para corregirlo cuando quieras.",
    "Equivocarte al tipear no te saca vidas.",
    "Con la tecla M prendés o apagás el sonido.",
    "En las integrales podés poner + C o no.",
]
TURNO_CORTO = 0.0005     # cada cuánto cambia Python de hilo durante la carga (segundos)
# Mientras el taller pinta (en otros procesos) el gato salta tranquilo. Juntar las piezas y armar las
# islas sí compite con el dibujo de cada cuadro (no se puede evitar con hilos de Python), así que para
# ese último tramo, que es corto, el gato se sienta y el título se queda quieto (antes de empezar):
# solo avanza la barra, y ahí que un cuadro tarde un poco más no se nota.
CALMA = 0.25             # segundos que tarda el gato en quedarse quieto
ESPERA_TALLER = 60       # segundos que se espera al taller (después, lo que falte lo pinta el juego)

_TURNO_NORMAL = sys.getswitchinterval()

log = logging.getLogger(__name__)


class Carga(Escena):
    permite_m = True

    def __init__(self, app, siguiente):
        super().__init__(app)
        self.siguiente = siguiente          # qué pantalla viene después (menú o ponerle nombre al gato)
        self.cielo = paisaje.Cielo(semilla=2)
        self.mar = paisaje.Mar(470)
        self.gato = Gato(150)
        self.gato.reaccionar("feliz", 1.2)
        self.t = 0.0
        self.animo = 1.0                    # cuánto salta el gato y se mece el título (0: quietos)
        self.pasos = None                   # islas por armar (cuando termina la precarga)
        self.hechos = 0
        self.tiempos = []                   # (paso, ms) de cada paso de las islas, para la autoprueba
        self.islas_listas = threading.Event()
        self.proxima = None                 # la pantalla que sigue (se arma y se dibuja una vez antes)
        self.caliente = threading.Event()
        self.listo = False
        self.consejo = random.choice(CONSEJOS)
        self._escala = None                 # la resolución con la que se arman las islas
        sys.setswitchinterval(TURNO_CORTO)
        # las piezas pesadas de las islas se pintan en otros procesos desde ya, mientras carga lo demás
        self.islas = escenas.Mapa.islas_para_preparar(app)
        self.taller = taller.Taller(self.islas if pincel.HAY_SKIA else [], lienzo.escala())
        self._esperando_taller = 0.0        # segundos esperando al taller después de la precarga

    def _armar_islas(self):
        """En el hilo aparte: arma las islas una por una. Si algo falla, esa isla se arma al usarla."""
        try:
            for paso in self.pasos:
                if self.listo:              # (se cerró la pantalla de carga)
                    return
                if not self.taller.recibir(paso.args[0]):
                    log.warning("El taller tarda demasiado: el juego pinta las islas que faltan")
                    self.taller.cancelar()
                inicio = time.perf_counter()
                try:
                    paso()
                except Exception:
                    log.exception("No se pudo preparar una isla")
                self.tiempos.append((getattr(paso, "func", paso).__name__ + str(getattr(paso, "args", "")),
                                     (time.perf_counter() - inicio) * 1000))
                self.hechos += 1
            try:                            # y la música, que se pasa a sonido la primera vez que suena
                sonidos.preparar_musicas()
            except Exception:
                log.exception("No se pudo preparar la música")
        finally:
            self.islas_listas.set()

    def _calentar(self):
        """En otro hilo: dibuja una vez la pantalla que sigue, sin mostrarla, para que lo que usa (letras,
        botones, el gato) ya esté hecho cuando aparezca y el fundido no se trabe."""
        try:
            with pincel.siempre():
                self.proxima.dibujar(lienzo.Lienzo(ANCHO, ui.ALTO))
        except Exception:
            log.exception("No se pudo preparar la pantalla que sigue")
        finally:
            self.caliente.set()

    def _avance(self):
        from ..app import avance_precarga
        precarga, que = avance_precarga()
        if self.pasos is None:
            partes = [precarga] + ([self.taller.avance()] if self.taller.total else [])
            if precarga >= 1 and self.taller.total:
                que = "Pintando las islas…"
            return 0.75 * sum(partes) / len(partes), que
        return 0.75 + 0.25 * self.hechos / max(1, len(self.pasos)), "Armando las islas…"

    def actualizar(self, dt):
        from ..app import precarga_lista
        self.t += dt
        self.cielo.actualizar(dt)
        self.mar.actualizar(dt)
        self.gato.actualizar(dt)
        if self.listo or not precarga_lista():
            return
        if self.pasos is None and not self.taller.terminado():   # el taller sigue pintando: el gato salta
            self._esperando_taller += dt
            if self._esperando_taller < ESPERA_TALLER:
                return
            log.warning("El taller tarda demasiado: el juego pinta las islas que faltan")
            self.taller.cancelar()
        if self.animo > 0:                  # antes de armar las islas, el gato se sienta a esperar (ver CALMA)
            self.animo = max(0.0, self.animo - dt / CALMA)
            return
        if self.pasos is None:
            self.pasos = escenas.Mapa.pasos_para_preparar(self.app, self.islas)
            self._escala = lienzo.escala()
            threading.Thread(target=self._armar_islas, name="islas", daemon=True).start()
        if self.islas_listas.is_set() and self.proxima is None:
            self.proxima = self.siguiente()     # (acá: puede necesitar el hilo principal, p. ej. para tipear)
            threading.Thread(target=self._calentar, name="calentar", daemon=True).start()
        if self.caliente.is_set():
            self.listo = True
            self.taller.cancelar()
            sys.setswitchinterval(_TURNO_NORMAL)
            if lienzo.escala() != self._escala:
                # cambió el tamaño de la ventana mientras se armaban: se tiran (el mapa las arma de nuevo)
                from ..app import limpiar_caches
                limpiar_caches()
            self.app.cambiar(self.proxima, "fundido")

    def dibujar(self, sup):
        self.cielo.dibujar(sup)
        self.mar.dibujar(sup)
        titulo = ui.texto_borde("Derivia", 110, SOL, BORDE, 6)
        sup.blit(titulo, titulo.get_rect(midtop=(ANCHO // 2, 60 + math.sin(self.t * 1.6) * 5 * self.animo)))
        salto = abs(math.sin(self.t * 5)) * 26 * self.animo
        self.gato.dibujar(sup, (ANCHO // 2, 430 - salto))
        avance, que = self._avance()
        rect = (ANCHO // 2 - 260, 470, 520, 26)
        ui.barra(sup, rect, avance, SOL, (250, 240, 220))
        t = ui.texto_borde(que, 22, CREMA, BORDE, 3)
        sup.blit(t, t.get_rect(midtop=(ANCHO // 2, 510)))
        c = ui.rico(f"**Consejo:** {self.consejo}", 18, TINTA, ancho=700, centrado=True, color_negrita=ui.CORAL_OSC)
        caja = c.get_rect(midtop=(ANCHO // 2, 596)).inflate(40, 24)
        ui.tarjeta(sup, caja, radio=16, alto_base=4)
        sup.blit(c, c.get_rect(center=caja.move(0, -2).center))
