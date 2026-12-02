"""La pantalla de carga al abrir el juego.

Mientras se ve al gato y una barra, se carga todo lo pesado: SymPy, matplotlib y la música (en un
hilo aparte, ver app.precargar_en_segundo_plano) y después las islas del mapa (acá, de a pedacitos
por cuadro). Así, del menú en adelante no queda nada por cargar y nada se traba."""

import math
import random

from .. import escenas, paisaje, ui
from ..gato import Gato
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
PRESUPUESTO = 0.018      # segundos por cuadro para armar islas (que la animación no se trabe)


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
        self.pasos = None                   # islas por armar (cuando termina la precarga)
        self.total_pasos = 1
        self.listo = False
        self.consejo = random.choice(CONSEJOS)

    def _avance(self):
        from ..app import avance_precarga
        precarga, que = avance_precarga()
        if self.pasos is None:
            return 0.7 * precarga, que
        hechos = 1 - len(self.pasos) / self.total_pasos
        return 0.7 + 0.3 * hechos, "Armando las islas…"

    def actualizar(self, dt):
        import time

        from ..app import precarga_lista
        self.t += dt
        self.cielo.actualizar(dt)
        self.mar.actualizar(dt)
        self.gato.actualizar(dt)
        if self.listo or not precarga_lista():
            return
        if self.pasos is None:
            self.pasos = escenas.Mapa.pasos_para_preparar(self.app)
            self.total_pasos = max(1, len(self.pasos))
        inicio = time.perf_counter()
        while self.pasos and time.perf_counter() - inicio < PRESUPUESTO:
            self.pasos.pop(0)()
        if not self.pasos:
            self.listo = True
            self.app.cambiar(self.siguiente(), "fundido")

    def dibujar(self, sup):
        self.cielo.dibujar(sup)
        self.mar.dibujar(sup)
        titulo = ui.texto_borde("Derivia", 110, SOL, BORDE, 6)
        sup.blit(titulo, titulo.get_rect(midtop=(ANCHO // 2, 60 + math.sin(self.t * 1.6) * 5)))
        salto = abs(math.sin(self.t * 5)) * 26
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
