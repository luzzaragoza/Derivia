"""Autoprueba del juego armado:  Derivia.exe --autoprueba [archivo.txt]

Abre el juego como siempre pero sin tocar tu progreso (usa una carpeta temporal y un progreso con todas
las islas abiertas, que es cuando más hay que cargar), pasa la pantalla de carga midiendo cada cuadro
(si la animación se traba, falla), recorre el menú, el mapa, la tienda y los 49 niveles (con fórmulas,
el teclado y los gráficos de regiones), dibuja unos cuadros de cada uno y se cierra. Sale con código 0 si todo anduvo y 1 si algo falló
(el detalle queda en el archivo, si se pasó uno). La usa GitHub para probar el .exe antes de publicarlo."""

import os
import sys
import tempfile
import time
import traceback

# Que la pantalla de carga no se trabe (medido a 60 cuadros por segundo, como el juego). Un cuadro
# normal dura 16,7 ms; uno de más de 33 ms ya se ve como un saltito.
SALTITO_MS = 25           # mientras el gato salta, un cuadro más largo que esto (un cuadro y medio) se nota
MAX_SALTITOS = 0.10       # ...y puede pasar en hasta el 10% de los cuadros (las compus de GitHub varían)
TRABON_MS = 250           # un cuadro así es el juego congelado: nunca (salvo los primeros, ver abajo)
PRIMEROS = 3              # los primeros cuadros arman letras y al gato (la ventana recién aparece)


def medir_carga(app, tope=120):
    """Pasa la pantalla de carga como el juego (a 60 cuadros por segundo) y mide cuánto dura cada cuadro.
    Devuelve [(milisegundos, el gato estaba saltando, qué se estaba cargando)]."""
    import pygame

    from . import escenas
    reloj = pygame.time.Clock()
    reloj.tick()
    cuadros = []
    inicio = time.perf_counter()
    while isinstance(app.escena, escenas.Carga):
        if time.perf_counter() - inicio > tope:
            raise RuntimeError(f"la pantalla de carga no terminó en {tope} s")
        saltando = app.escena.animo > 0
        que = app.escena._avance()[1]
        app.escena.actualizar(1 / 60)
        app.escena.dibujar(app.lienzo)
        app._componer(1 / 60)
        pygame.display.flip()
        pygame.event.pump()
        cuadros.append((reloj.tick(60), saltando, que))
    return cuadros


def detalle_carga(cuadros, carga):
    """Renglones con cuánto duró cada parte de la carga y los pasos de las islas más lentos (para
    saber qué se traba si la autoprueba falla)."""
    partes = {}
    for ms, _, que in cuadros:
        p = partes.setdefault(que, [0, 0, 0, 0])
        p[0] += 1
        p[1] += ms
        p[2] = max(p[2], ms)
        p[3] += ms > SALTITO_MS
    renglones = [f"      {que:28s} {n:4d} cuadros  {total / 1000:5.1f} s  peor {peor:3d} ms  saltitos {s}"
                 for que, (n, total, peor, s) in partes.items()]
    renglones.append(f"      taller: {carga.taller.pintadas} de {len(carga.islas)} islas pintadas en "
                     f"{carga.taller.ayudantes} procesos aparte")
    lentos = sorted(carga.tiempos, key=lambda x: -x[1])[:6]
    if lentos:
        renglones.append("      islas más lentas: " + ", ".join(f"{p} {ms:.0f} ms" for p, ms in lentos))
        renglones.append(f"      islas en total: {sum(ms for _, ms in carga.tiempos) / 1000:.1f} s")
    return renglones


def juzgar_carga(cuadros):
    """(resumen, problema o None) de los cuadros de medir_carga."""
    resto = cuadros[PRIMEROS:]
    ms = sorted(c[0] for c in resto) or [0]
    con_gato = [c[0] for c in resto if c[1]]
    saltitos = sum(c > SALTITO_MS for c in con_gato)
    resumen = (f"{len(cuadros)} cuadros, mediana {ms[len(ms) // 2]} ms, peor {ms[-1]} ms, "
               f"saltitos con el gato saltando: {saltitos} de {len(con_gato)}")
    if ms[-1] > TRABON_MS:
        return resumen, f"un cuadro tardó {ms[-1]} ms (el juego se congela)"
    if saltitos > MAX_SALTITOS * max(1, len(con_gato)):
        return resumen, f"la animación se traba: {saltitos} de {len(con_gato)} cuadros tardaron más de {SALTITO_MS} ms"
    return resumen, None


def _todo_abierto():
    """Guarda un progreso con todos los niveles ganados: así la pantalla de carga arma todas las islas."""
    from .mundos import MUNDOS
    from .progreso import Progreso
    p = Progreso()
    for m in MUNDOS:
        for i in range(len(m.niveles)):
            p.registrar(m.id, i, 3, 100)
    p.nombre_gato = "Autoprueba"
    p.guardar()


def correr(archivo_log=None):
    os.environ["APPDATA"] = os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(prefix="derivia_autoprueba_")
    renglones = []
    inicio = time.perf_counter()
    try:
        import pygame

        from . import escenas, ui
        from .app import App
        from .mundos import MUNDOS

        pygame.init()
        _todo_abierto()
        # en Full HD, que es cuando más cuesta dibujar (en una pantalla más chica la ventana sobresale, no importa)
        app = App(pygame.display.set_mode((1920, 1080), pygame.RESIZABLE))

        def mostrar(escena, cuadros=5):
            app.escena = escena
            for _ in range(cuadros):
                escena.actualizar(1 / 60)
                escena.dibujar(app.lienzo)
                app._componer(1 / 60)
                pygame.display.flip()
                pygame.event.pump()

        t = time.perf_counter()
        carga = app.escena
        cuadros = medir_carga(app)                             # la pantalla de carga, como al abrir el juego
        resumen, problema = juzgar_carga(cuadros)
        renglones.append(f"{'MAL' if problema else 'ok '} pantalla de carga ({time.perf_counter() - t:.1f} s; {resumen})")
        renglones += detalle_carga(cuadros, carga)
        if problema:
            raise RuntimeError(f"la pantalla de carga se traba: {problema}")
        mostrar(app.escena)
        for pantalla in (escenas.Menu(app), escenas.Mapa(app), escenas.Tienda(app), escenas.Ayuda(app)):
            mostrar(pantalla)
            renglones.append(f"ok  {type(pantalla).__name__}")
        ui.formula(r"\int_0^1 x^2\,dx = \frac{1}{3}", 40)
        for m in MUNDOS:
            for i, nivel in enumerate(m.niveles):
                t = time.perf_counter()
                mostrar(escenas.Juego(app, m.id, i))
                renglones.append(f"ok  {m.nombre} · {nivel.nombre} ({time.perf_counter() - t:.2f} s)")
        codigo = 0
    except Exception:
        renglones.append(traceback.format_exc())
        codigo = 1
    from . import taller
    taller.cerrar_todos()
    renglones.append(f"{'TODO OK' if codigo == 0 else 'FALLÓ'} en {time.perf_counter() - inicio:.1f} s")
    texto = "\n".join(renglones)
    if archivo_log:
        with open(archivo_log, "w", encoding="utf-8") as f:
            f.write(texto + "\n")
    elif sys.stdout:
        print(texto)
    return codigo
