# -*- coding: utf-8 -*-
# Leo Descriptor
# Copyright (C) 2026 Ricardo Domínguez
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.

"""Leo Descriptor para NVDA.

Describe imágenes con Gemini por internet. La IA se llama Leo.
Comandos:
  NVDA+Control+Shift+X  pantalla completa
  NVDA+Control+Shift+C  imagen o zona enfocada
  NVDA+Control+Shift+V  cargar imagen de la biblioteca
  NVDA+Control+Shift+B  tomar una fotografía con la cámara y describirla
  NVDA+Control+Shift+S  leer un documento, hoja, billete o recibo con la cámara
  NVDA+Control+Shift+A  configuración
  NVDA+Control+Shift+E  capturar para adjuntar al chat que espera imagen
"""
import base64, ctypes, json, os, struct, threading, time, urllib.request, urllib.error, uuid, zlib
from datetime import datetime

try:
    import globalPluginHandler, api, ui, wx, globalVars, gui
    from scriptHandler import script as _script_nvda
    from logHandler import log
except Exception:
    globalPluginHandler = api = ui = wx = globalVars = gui = None
    _script_nvda = None
    class _Log:
        def info(self,*a,**k): pass
        def exception(self,*a,**k): pass
        def error(self,*a,**k): pass
    log = _Log()

CATEGORIA = "Leo Descriptor"
API_BASE = "https://generativelanguage.googleapis.com/v1beta"
MODELO_DEFECTO = "gemini-2.5-flash"
DETALLES = ["corto", "normal", "detallado"]
PROMPT_DETALLE = {
    "corto": ("NIVEL CORTO, obligatorio: responde muy breve, en dos o tres "
              "oraciones y como máximo unas setenta palabras en total. Di "
              "solo lo principal: quién o qué se ve, qué está haciendo y, "
              "si hay texto importante, léelo en pocas palabras. No "
              "enumeres todo lo que hay, no describas el fondo ni los "
              "detalles pequeños y no hagas párrafos. Aunque en esta "
              "conversación haya respuestas anteriores largas, esta debe "
              "ser corta."),
    "normal": ("NIVEL NORMAL, obligatorio: responde con una descripción "
               "completa y normal, de unos dos párrafos y entre ciento "
               "ochenta y doscientas ochenta palabras. Empieza con la "
               "escena general y después describe las personas u objetos "
               "principales: su apariencia, ropa, expresiones, acciones y "
               "posición; los colores, el fondo y el ambiente; y lee todo "
               "el texto visible. Describe bien todo lo importante, pero "
               "sin detenerte en minucias ni enumerar cada detalle "
               "pequeño: eso es del nivel detallado. Aunque en esta "
               "conversación haya respuestas anteriores de otra extensión, "
               "esta debe quedar en este tamaño normal."),
    "detallado": ("NIVEL DETALLADO, obligatorio: responde súper "
                  "detalladamente, mucho más largo que una descripción "
                  "normal, al menos el triple. Cuando la imagen lo "
                  "permita, apunta a entre seiscientas y mil palabras, en "
                  "varios párrafos, recorriendo todo paso a paso y sin "
                  "escatimar ni resumir: primero la escena general; "
                  "después, una por una, cada persona con su apariencia, "
                  "rostro, expresión, peinado, ropa completa, postura, "
                  "manos y qué está haciendo; cada objeto, qué es, cómo "
                  "es y dónde está en relación con lo demás; el primer "
                  "plano, el fondo y los lados; colores, luz, sombras y "
                  "ambiente; y todo el texto visible, leído tal cual y "
                  "completo, diciendo dónde está cada texto. Describe "
                  "también los detalles pequeños que se distingan. Si la "
                  "imagen es sencilla y tiene poco contenido, agota todo "
                  "lo visible sin inventar nada, y aun así sé mucho más "
                  "detallado que en el nivel normal. Aunque en esta "
                  "conversación haya respuestas anteriores cortas o "
                  "normales, esta debe ser la descripción larga y "
                  "exhaustiva."),
}
# Techo de salida por nivel: Corto no puede alargarse y Normal no
# puede alcanzar a Detallado, que tiene espacio de sobra para no
# cortarse a la mitad.
TOKENS_DETALLE = {"corto": 600, "normal": 1600, "detallado": 8192}
# Recordatorio final de cada petición, sin guardarlo en el historial:
# va al final, junto a la última orden, para que el nivel elegido
# mande sobre la extensión de las respuestas anteriores del chat.
RECORDATORIO_DETALLE = {
    "corto": ("Recuerda: nivel Corto. Esta respuesta debe ser breve, de "
              "dos o tres oraciones y unas setenta palabras como máximo."),
    "normal": ("Recuerda: nivel Normal. Esta respuesta debe ser completa, "
               "de unos dos párrafos y entre ciento ochenta y doscientas "
               "ochenta palabras, sin minucias."),
    "detallado": ("Recuerda: nivel Detallado. Esta respuesta debe ser "
                  "súper detallada y mucho más larga que una normal, al "
                  "menos el triple, recorriendo todo paso a paso sin "
                  "resumir."),
}

def detalle_valido(valor):
    return valor if valor in DETALLES else "normal"

def _script(**kwargs):
    kwargs.setdefault("category", CATEGORIA)
    if _script_nvda is None:
        return lambda f: f
    try:
        return _script_nvda(speakOnDemand=True, **kwargs)
    except TypeError:
        return _script_nvda(**kwargs)

def decir(texto):
    if ui:
        try: ui.message(texto)
        except Exception: pass

def reproducir_sonido(nombre):
    """Reproduce un sonido corto del complemento, sin bloquear."""
    try:
        import winsound
        ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "sonidos", nombre)
        winsound.PlaySound(ruta, winsound.SND_FILENAME | winsound.SND_ASYNC)
    except Exception:
        pass

def ventana_principal():
    try: return gui.mainFrame
    except Exception: return None

def mostrar_modal(dlg, foco=None):
    """Muestra un diálogo modal como lo espera NVDA.

    Abrir un diálogo con ShowModal() directamente dentro del script
    del gesto, con padre None y sin prePopup/postPopup, deja el
    diálogo sin foco anunciado y a NVDA sin hablar, como trabado.
    Por eso todo diálogo modal de primer nivel se abre diferido con
    wx.CallAfter (el script termina primero), con gui.mainFrame de
    padre y con prePopup/postPopup.
    """
    padre = dlg.GetParent()
    es_principal = padre is not None and padre is ventana_principal()
    pre = False
    try:
        try: dlg.CentreOnScreen()
        except Exception: pass
        if es_principal and hasattr(padre, "prePopup"):
            padre.prePopup(); pre = True
        try: dlg.Raise()
        except Exception: pass
        if foco is not None:
            try: foco.SetFocus()
            except Exception: pass
            # Antes de mostrarse, el foco puede no quedarse donde se
            # pidió y Windows lo pasa al primer control. Se repite ya
            # dentro del bucle modal, cuando el diálogo está visible.
            try: wx.CallAfter(foco.SetFocus)
            except Exception: pass
        return dlg.ShowModal()
    finally:
        if pre:
            try: padre.postPopup()
            except Exception: pass

def diferir(funcion, *args):
    """Ejecuta en el hilo de interfaz después de que el script acabe."""
    if wx: wx.CallAfter(funcion, *args)
    else: funcion(*args)

def carpeta_datos():
    base = None
    try: base = globalVars.appArgs.configPath
    except Exception: pass
    if not base:
        base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "nvda")
    ruta = os.path.join(base, "leoDescriptor")
    os.makedirs(os.path.join(ruta, "imagenes"), exist_ok=True)
    return ruta

def cargar_json(nombre, defecto):
    try:
        with open(os.path.join(carpeta_datos(), nombre), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto

def guardar_json(nombre, datos):
    ruta = os.path.join(carpeta_datos(), nombre)
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)

def config():
    c = {"clave": "", "modelo": MODELO_DEFECTO, "copiar": True, "detalle": "normal", "camara": ""}
    c.update(cargar_json("config.json", {}))
    c["detalle"] = detalle_valido(c.get("detalle"))
    return c

def guardar_config(c):
    guardar_json("config.json", c)

def historial():
    h = cargar_json("historial.json", [])
    return h if isinstance(h, list) else []

def guardar_historial(h):
    guardar_json("historial.json", h)

# ------------------------------------------------------------------ imágenes
def png_desde_bgra(ancho, alto, datos):
    """datos BGRA de arriba abajo -> PNG RGB. Solo biblioteca estándar."""
    filas = []
    paso = ancho * 4
    for y in range(alto):
        fila = datos[y*paso:(y+1)*paso]
        rgb = bytearray(ancho*3)
        rgb[0::3] = fila[2::4]; rgb[1::3] = fila[1::4]; rgb[2::3] = fila[0::4]
        filas.append(b"\x00" + bytes(rgb))
    def chunk(tipo, datos):
        c = struct.pack(">I", len(datos)) + tipo + datos
        return c + struct.pack(">I", zlib.crc32(tipo + datos) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(b"".join(filas), 6)) + chunk(b"IEND", b""))

def _pantalla_virtual():
    u = ctypes.windll.user32
    x, y = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
    w, h = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
    if w <= 0 or h <= 0:
        x, y, w, h = 0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    return (int(x), int(y), int(w), int(h))

def _capturar_crudo(x, y, ancho, alto):
    """Captura GDI en píxeles físicos. Devuelve (bytearray BGRA, ancho, alto).

    NVDA da la ubicación del objeto en píxeles físicos, pero la captura GDI sin contexto de DPI se
    virtualiza según la escala de pantalla (125 %, 150 %...), así que
    el recorte caía corrido y recortaba otra cosa. Aquí se captura con
    contexto por monitor v2, en las mismas coordenadas que NVDA, y el
    recorte se limita a la pantalla virtual para que una zona a medias
    fuera de pantalla no salga con bandas negras ni desplazada.
    """
    vx, vy, vw, vh = _pantalla_virtual()
    x, y, ancho, alto = int(x), int(y), int(ancho), int(alto)
    if x < vx: ancho -= vx - x; x = vx
    if y < vy: alto -= vy - y; y = vy
    ancho = min(ancho, vx + vw - x); alto = min(alto, vy + vh - y)
    ancho = max(1, ancho); alto = max(1, alto)
    user32 = ctypes.windll.user32; gdi32 = ctypes.windll.gdi32
    anterior = None
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        anterior = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4 & (2**64 - 1)))
    except Exception:
        anterior = None
    try:
        hdc = user32.GetDC(0)
        mem = gdi32.CreateCompatibleDC(hdc)
        bmp = gdi32.CreateCompatibleBitmap(hdc, ancho, alto)
        viejo = gdi32.SelectObject(mem, bmp)
        gdi32.BitBlt(mem, 0, 0, ancho, alto, hdc, x, y, 0x00CC0020)
        class BMI(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("w", ctypes.c_int32), ("h", ctypes.c_int32),
                        ("planes", ctypes.c_uint16), ("bpp", ctypes.c_uint16),
                        ("comp", ctypes.c_uint32), ("img", ctypes.c_uint32),
                        ("xppm", ctypes.c_int32), ("yppm", ctypes.c_int32),
                        ("used", ctypes.c_uint32), ("important", ctypes.c_uint32)]
        bmi = BMI(ctypes.sizeof(BMI), ancho, -alto, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(ancho*alto*4)
        gdi32.GetDIBits(mem, bmp, 0, alto, buf, ctypes.byref(bmi), 0)
        gdi32.SelectObject(mem, viejo); gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem); user32.ReleaseDC(0, hdc)
        return bytearray(buf.raw), ancho, alto, x, y
    finally:
        if anterior:
            try: user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(anterior))
            except Exception: pass

def capturar(x, y, ancho, alto):
    datos, w, h, _x, _y = _capturar_crudo(x, y, ancho, alto)
    return png_desde_bgra(w, h, bytes(datos)), "image/png"

def capturar_pantalla():
    x, y, w, h = _pantalla_virtual()
    return capturar(x, y, w, h)

def _rect_de(algo):
    """Rectángulo (izquierda, arriba, ancho, alto) de un objeto o texto."""
    if algo is None: return None
    loc = getattr(algo, "location", None)
    if loc is None: loc = getattr(algo, "boundingRect", None)
    if loc is None: return None
    try:
        if isinstance(loc, (tuple, list)):
            x, y, w, h = loc[:4]
        else:
            x, y, w, h = loc.left, loc.top, loc.width, loc.height
        x, y, w, h = int(x), int(y), int(w), int(h)
    except Exception:
        return None
    if w <= 0 or h <= 0: return None
    return (x, y, w, h)

def _rect_valido(rect, permitir_enorme=False):
    if not rect: return False
    x, y, w, h = rect
    vx, vy, vw, vh = _pantalla_virtual()
    cx, cy = x + w // 2, y + h // 2
    if not (vx <= cx < vx + vw and vy <= cy < vy + vh): return False
    if not permitir_enorme and w >= vw * 0.92 and h >= vh * 0.92:
        return False  # es el documento o la ventana entera, no lo enfocado
    return True

def _rol_texto(obj):
    try:
        rol = getattr(obj, "role", "")
        nombre = getattr(rol, "name", None) or str(rol)
    except Exception:
        return ""
    return nombre.lower()

def _es_grafico(obj):
    rol = _rol_texto(obj)
    return "graphic" in rol or "image" in rol or "picture" in rol

def _centro(rect):
    return (rect[0] + rect[2] // 2, rect[1] + rect[3] // 2)

def _contiene(rect, punto, tolerancia=8):
    if not rect or not punto:
        return False
    x, y, w, h = rect
    return (x - tolerancia <= punto[0] <= x + w + tolerancia and
            y - tolerancia <= punto[1] <= y + h + tolerancia)

def _interseccion(a, b):
    x = max(a[0], b[0]); y = max(a[1], b[1])
    x2 = min(a[0] + a[2], b[0] + b[2]); y2 = min(a[1] + a[3], b[1] + b[3])
    if x2 <= x or y2 <= y:
        return None
    return (x, y, x2 - x, y2 - y)

def _visible(rect):
    """Parte del rectángulo que de verdad se ve en pantalla, o None.

    Antes se rechazaba todo lo cuyo centro quedara fuera de pantalla,
    aunque media imagen enfocada sí se viera, y se aceptaba sin
    recortar lo que se salía. Ahora el ancla es la parte visible.
    """
    if not rect:
        return None
    inter = _interseccion(rect, _pantalla_virtual())
    if not inter or inter[2] < 8 or inter[3] < 8:
        return None
    if inter[2] * inter[3] < 0.15 * rect[2] * rect[3]:
        return None  # apenas asoma: no es lo que la persona está viendo
    return inter

def _es_enorme(rect):
    vx, vy, vw, vh = _pantalla_virtual()
    return rect[2] >= vw * 0.92 and rect[3] >= vh * 0.92

def _rect_valido(rect, permitir_enorme=False):
    visible = _visible(rect)
    if not visible:
        return False
    if not permitir_enorme and _es_enorme(visible):
        return False  # es el documento o la ventana entera, no lo enfocado
    return True

def _se_tocan(a, b):
    return not (a[0] + a[2] < b[0] or b[0] + b[2] < a[0] or
                a[1] + a[3] < b[1] or b[1] + b[3] < a[1])

def _candidatos_grafico(obj, punto, fuente, prioridad):
    """Imágenes que contienen de verdad el punto donde está la persona.

    No basta que un gráfico toque el borde de la zona de revisión
    para aceptarlo: un icono vecino que apenas tocara el párrafo
    ganaría contra la imagen real y Leo describiría otra cosa. Un
    gráfico solo es candidato si contiene el punto exacto de la posición de la persona, y la
    búsqueda de descendientes se poda: solo se baja por hijos que
    contienen ese punto, nunca se recorre la página entera.
    """
    candidatos = []
    if obj is None or not punto:
        return candidatos
    actual = obj
    for nivel in range(7):
        if actual is None:
            break
        if _es_grafico(actual):
            rect = _visible(_rect_de(actual))
            if rect and _contiene(rect, punto):
                candidatos.append({"rect": rect, "obj": actual, "fuente": fuente,
                                   "prioridad": prioridad, "nivel": nivel})
        try:
            actual = actual.parent
        except Exception:
            break
    cola = [(obj, 0)]; vistos = 0
    while cola and vistos < 160:
        actual, nivel = cola.pop(0); vistos += 1
        if nivel >= 4:
            continue
        try:
            hijos = actual.children or []
        except Exception:
            hijos = []
        for hijo in hijos:
            rect = _rect_de(hijo)
            if rect and not _contiene(rect, punto):
                continue  # poda: ese hijo no contiene a la persona
            if _es_grafico(hijo):
                visible = _visible(rect)
                if visible and visible[2] >= 16 and visible[3] >= 16:
                    candidatos.append({"rect": visible, "obj": hijo, "fuente": fuente,
                                       "prioridad": prioridad, "nivel": nivel + 1})
            cola.append((hijo, nivel + 1))
    return candidatos

def _info_objeto(obj):
    """Cómo identifica NVDA lo enfocado, como pista para Leo."""
    if obj is None:
        return ""
    roles = {"graphic": "una imagen", "image": "una imagen", "link": "un enlace",
             "button": "un botón", "heading": "un encabezado",
             "edit": "un cuadro de edición", "checkbox": "una casilla de verificación",
             "combobox": "un cuadro combinado", "listitem": "un elemento de lista",
             "menuitem": "una opción de menú", "tab": "una pestaña",
             "document": "un documento", "window": "una ventana", "text": "un texto"}
    rol = _rol_texto(obj)
    descripcion = ""
    for clave, texto in roles.items():
        if clave in rol:
            descripcion = texto
            break
    nombre = ""
    try:
        nombre = str(getattr(obj, "name", "") or "").strip()
    except Exception:
        nombre = ""
    nombre = " ".join(nombre.split())[:120]
    if descripcion and nombre:
        return "%s con nombre «%s»" % (descripcion, nombre)
    if nombre:
        return "un elemento con nombre «%s»" % nombre
    return descripcion

def _rect_revision():
    """Dónde estás con las flechas: rectángulo, objeto y línea."""
    if not api:
        return None, None, None
    try:
        pos = api.getReviewPosition()
    except Exception:
        return None, None, None
    if pos is None:
        return None, None, None
    rect = _visible(_rect_de(pos))
    if rect and _es_enorme(rect):
        rect = None
    linea = None
    for unidad in ("line", "paragraph"):
        try:
            copia = pos.copy(); copia.expand(unidad)
            candidato = _visible(_rect_de(copia))
        except Exception:
            candidato = None
        if candidato and not _es_enorme(candidato):
            linea = candidato
            break
    if rect is None:
        rect = linea
    return rect, getattr(pos, "obj", None), linea

def _rect_cursor_texto(obj_foco):
    """Posición del cursor de texto en un cuadro de edición, si hay."""
    if obj_foco is None:
        return None
    try:
        info = obj_foco.makeTextInfo("caret")
        copia = info.copy(); copia.expand("line")
        linea = _visible(_rect_de(copia))
        if linea and not _es_enorme(linea):
            return linea
        rect = _visible(_rect_de(info))
        return rect if rect and not _es_enorme(rect) else None
    except Exception:
        return None

def _punto_raton():
    """Posición del ratón en píxeles físicos, como las demás medidas."""
    try:
        user32 = ctypes.windll.user32
        anterior = None
        try:
            user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            anterior = user32.SetThreadDpiAwarenessContext(
                ctypes.c_void_p(-4 & (2 ** 64 - 1)))
        except Exception:
            anterior = None
        try:
            class P(ctypes.Structure):
                _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int)]
            p = P(); user32.GetCursorPos(ctypes.byref(p))
            return (int(p.x), int(p.y))
        finally:
            if anterior:
                try:
                    user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(anterior))
                except Exception:
                    pass
    except Exception:
        return None

def _objeto_en_punto(punto):
    try:
        escritorio = api.getDesktopObject()
        return escritorio.objectFromPoint(punto[0], punto[1])
    except Exception:
        return None

def _union(a, b):
    if not a: return b
    if not b: return a
    x=min(a[0],b[0]); y=min(a[1],b[1])
    x2=max(a[0]+a[2],b[0]+b[2]); y2=max(a[1]+a[3],b[1]+b[3])
    return (x,y,x2-x,y2-y)

def _clase_ventana(obj):
    clases=[]
    actual=obj
    for _ in range(4):
        if actual is None: break
        try: clases.append(str(getattr(actual,"windowClassName","") or ""))
        except Exception: pass
        try: actual=actual.parent
        except Exception: break
    return " ".join(clases)

def _es_elemento_concreto(obj, rect):
    """Elemento real enfocado con flechas: icono, botón, opción, pestaña.

    La línea de revisión no debe ganar siempre contra el elemento
    enfocado. En el escritorio esa línea puede ser solo la etiqueta
    del icono (o un fragmento), así que el ancla quedaría recortada
    a un pedazo y la orden estricta de no describir vecinos dejaría
    fuera el dibujo del icono o su texto, que están separados: el
    dibujo arriba y la etiqueta abajo. El ancla debe ser el elemento
    entero.
    """
    if obj is None or not rect or _es_enorme(rect):
        return False
    rol=_rol_texto(obj)
    if any(r in rol for r in ("listitem","treeitem","menuitem","button","tab","checkbox","radiobutton")):
        return rect[2]<=700 and rect[3]<=500
    clase=_clase_ventana(obj)
    if "SysListView32" in clase or "DirectUIHWND" in clase:
        return rect[2]<=400 and rect[3]<=400
    return False

def _es_icono_escritorio(obj, rect):
    if obj is None or not rect:
        return False
    clase=_clase_ventana(obj)
    rol=_rol_texto(obj)
    return (("SysListView32" in clase or "DirectUIHWND" in clase)
            and rect[2]<=260 and rect[3]<=320) or ("listitem" in rol and rect[2]<=260 and rect[3]<=320)

def _ancla_elemento(obj, rect, rect_rev, linea_rev):
    """Ancla del elemento entero: dibujo más etiqueta, no un fragmento."""
    ancla=rect
    for otro in (rect_rev, linea_rev):
        if otro and (_se_tocan(ancla, otro) or
                     abs(_centro(ancla)[0]-_centro(otro)[0])<=140 and
                     abs(_centro(ancla)[1]-_centro(otro)[1])<=180):
            ancla=_union(ancla, otro)
    if _es_icono_escritorio(obj, rect):
        # El dibujo y la etiqueta van separados y el rectángulo que
        # da NVDA a veces cubre solo uno de los dos. Se amplía el
        # ancla hacia arriba y hacia abajo para abarcar ambos.
        x,y,w,h=ancla
        arriba=70 if h<70 else 14
        abajo=64 if h<90 else 14
        ancla=(x-8, y-arriba, w+16, h+arriba+abajo)
        ancla=_visible(ancla) or ancla
    return ancla


def _zona_enfocada():
    """Qué capturar y qué señalar como enfocado, con máxima precisión.

    La posición se congela en el instante de pulsar el comando. Se
    cruzan la posición de revisión (las flechas), el objeto navegador,
    el foco, el cursor de texto y el ratón. El punto principal sale de
    la revisión si es concreta; el ratón solo manda si el teclado no
    da una posición concreta, porque un ratón aparcado en otra esquina
    no debe robarle el sitio a las flechas. Entre las imágenes que
    contienen ese punto gana la de la fuente más fiable y tamaño más
    ajustado a lo enfocado, no la primera ni la más chica sin más.
    """
    vx, vy, vw, vh = _pantalla_virtual()
    rect_rev, obj_rev, linea_rev = _rect_revision()
    objetos = []
    for nombre, obtener in (("revisión", lambda: obj_rev),
                            ("navegador", lambda: api.getNavigatorObject() if api else None),
                            ("foco", lambda: api.getFocusObject() if api else None)):
        try:
            obj = obtener()
        except Exception:
            obj = None
        if obj is not None:
            objetos.append((nombre, obj))
    rects = {}
    for nombre, obj in objetos:
        rect = _visible(_rect_de(obj))
        rects[nombre] = rect if rect and not _es_enorme(rect) else None
    obj_foco = dict(objetos).get("foco")
    rect_cursor = _rect_cursor_texto(obj_foco)
    punto_raton = _punto_raton()

    # Punto principal: donde la persona está de verdad.
    punto = None; fuente_punto = ""
    for nombre, rect in (("revisión", rect_rev), ("cursor de texto", rect_cursor),
                         ("navegador", rects.get("navegador")),
                         ("foco", rects.get("foco"))):
        if rect:
            punto, fuente_punto = _centro(rect), nombre
            break
    if punto is None and punto_raton:
        punto, fuente_punto = punto_raton, "ratón"

    ancla = None; fuente = ""; es_imagen = False; obj_ancla = None; es_icono = False
    # Elemento concreto enfocado con flechas (icono del escritorio,
    # botón, opción): manda sobre la línea de revisión y sobre un
    # gráfico fragmento, porque su rectángulo es el elemento entero.
    for nombre in ("foco", "navegador", "revisión"):
        obj_c = dict(objetos).get(nombre)
        rect_c = rects.get(nombre)
        if _es_elemento_concreto(obj_c, rect_c):
            # Solo si coincide con donde está la persona, para no
            # robar el sitio en páginas web donde el foco es otra cosa.
            if punto and not _contiene(rect_c, punto, tolerancia=90):
                continue
            ancla = _ancla_elemento(obj_c, rect_c, rect_rev, linea_rev)
            obj_ancla, fuente = obj_c, nombre + " (elemento)"
            es_icono = _es_icono_escritorio(obj_c, rect_c)
            break
    if ancla is None and punto:
        candidatos = []
        for prioridad, (nombre, obj) in enumerate(objetos):
            candidatos += _candidatos_grafico(obj, punto, nombre, 3 - prioridad)
        if fuente_punto == "ratón":
            candidatos += _candidatos_grafico(_objeto_en_punto(punto), punto, "ratón", 1)
        # Sin duplicados: el mismo rectángulo por varias fuentes.
        unicos = {}
        for c in candidatos:
            clave = c["rect"]
            if clave not in unicos or c["prioridad"] > unicos[clave]["prioridad"]:
                unicos[clave] = c
        mejor = None; mejor_puntos = None
        for c in unicos.values():
            x, y, w, h = c["rect"]
            puntos = c["prioridad"] * 1000 - c["nivel"] * 15
            # Tamaño ajustado: ni icono diminuto ni fondo de pantalla.
            puntos -= min(350.0, (w * h) / float(vw * vh) * 700)
            if w < 40 or h < 40:
                puntos -= 250
            if rect_rev:
                inter = _interseccion(c["rect"], rect_rev)
                if inter:
                    union = w * h + rect_rev[2] * rect_rev[3] - inter[2] * inter[3]
                    puntos += 300.0 * (inter[2] * inter[3]) / union
            if punto_raton and _contiene(c["rect"], punto_raton):
                puntos += 60  # el ratón confirma esa imagen
            if mejor_puntos is None or puntos > mejor_puntos:
                mejor, mejor_puntos = c, puntos
        if mejor:
            ancla, obj_ancla = mejor["rect"], mejor["obj"]
            fuente, es_imagen = mejor["fuente"] + " (imagen)", True

    if ancla is None:
        # Sin imagen: el elemento concreto más fiable que contenga el
        # punto. La línea de revisión manda sobre el carácter suelto,
        # para señalar la línea que la persona está leyendo y no una
        # letra diminuta que Leo no puede ubicar.
        opciones = []
        for prioridad, (nombre, rect, obj) in enumerate((
                ("revisión", linea_rev or rect_rev, obj_rev),
                ("cursor de texto", rect_cursor, obj_foco),
                ("navegador", rects.get("navegador"), dict(objetos).get("navegador")),
                ("foco", rects.get("foco"), obj_foco))):
            if rect:
                puntos = (4 - prioridad) * 1000
                if punto and _contiene(rect, punto):
                    puntos += 400
                puntos -= min(300.0, (rect[2] * rect[3]) / float(vw * vh) * 600)
                opciones.append((puntos, nombre, rect, obj))
        if opciones:
            opciones.sort(key=lambda o: o[0], reverse=True)
            _p, fuente, ancla, obj_ancla = opciones[0]
            if ancla[2] > 900 and ancla[3] <= 80 and punto:
                # Línea larguísima: se señala el tramo alrededor del punto.
                x = max(vx, min(punto[0] - 380, vx + vw - 760))
                ancla = (x, ancla[1], min(760, vw), ancla[3])
    if ancla is None and punto_raton:
        obj_raton = _objeto_en_punto(punto_raton)
        rect_raton = _visible(_rect_de(obj_raton)) if obj_raton else None
        if rect_raton and not _es_enorme(rect_raton):
            ancla, obj_ancla, fuente = rect_raton, obj_raton, "ratón"
            es_imagen = _es_grafico(obj_raton)
        else:
            ancla = (punto_raton[0] - 12, punto_raton[1] - 12, 24, 24)
            fuente = "ratón"
    if ancla is None:
        ancla, fuente = (vx + vw // 2 - 12, vy + vh // 2 - 12, 24, 24), "centro"

    ax, ay, aw, ah = ancla
    if es_imagen and aw >= 160 and ah >= 120:
        # Imagen clara: ella entera con poco margen, para que los
        # alrededores no le roben atención a Leo.
        mx = max(16, aw // 16); my = max(16, ah // 16)
        recorte = (ax - mx, ay - my, aw + 2 * mx, ah + 2 * my)
    elif es_imagen:
        ancho = min(vw, max(640, aw + 160)); alto = min(vh, max(480, ah + 160))
        cx, cy = ax + aw // 2, ay + ah // 2
        recorte = (cx - ancho // 2, cy - alto // 2, ancho, alto)
    elif aw <= 300 and ah <= 340:
        # Icono o elemento chico: recorte más cerrado, para que el
        # dibujo y su texto no se pierdan en 800 por 600 de contexto.
        ancho = min(vw, max(520, aw + 220)); alto = min(vh, max(440, ah + 220))
        cx, cy = ax + aw // 2, ay + ah // 2
        recorte = (cx - ancho // 2, cy - alto // 2, ancho, alto)
    else:
        ancho = min(vw, max(800, aw + 160)); alto = min(vh, max(600, ah + 160))
        cx, cy = ax + aw // 2, ay + ah // 2
        recorte = (cx - ancho // 2, cy - alto // 2, ancho, alto)
    x, y, w, h = recorte
    x = max(vx, min(x, vx + vw - min(w, vw))); y = max(vy, min(y, vy + vh - min(h, vh)))
    recorte = (x, y, min(w, vw), min(h, vh))
    zona = {"recorte": recorte, "ancla": ancla, "fuente": fuente,
            "es_imagen": es_imagen, "es_icono": es_icono, "info": _info_objeto(obj_ancla),
            "punto": punto, "fuente_punto": fuente_punto}
    try:
        log.info("Leo Descriptor: enfocado por %s (punto de %s), ancla=%r, recorte=%r, info=%r"
                 % (fuente, fuente_punto, ancla, recorte, zona["info"]))
    except Exception:
        pass
    return zona

def _posicion_relativa(ancla, recorte):
    """Dónde queda lo enfocado dentro de la captura, en palabras."""
    cx, cy = _centro(ancla)
    fx = (cx - recorte[0]) / float(max(1, recorte[2]))
    fy = (cy - recorte[1]) / float(max(1, recorte[3]))
    horizontal = "izquierda" if fx < 0.36 else ("derecha" if fx > 0.64 else "centro")
    vertical = "superior" if fy < 0.36 else ("inferior" if fy > 0.64 else "central")
    if horizontal == "centro" and vertical == "central":
        return "en el centro"
    if horizontal == "centro":
        return "en la parte %s, centrado" % vertical
    if vertical == "central":
        return "en la parte central de la %s" % horizontal
    return "en la parte %s %s" % (vertical, horizontal)

def _ampliar(datos, ancho, alto):
    """Amplía capturas chicas para que Leo lea el detalle fino."""
    if not wx or ancho >= 640 or alto >= 640:
        return datos, ancho, alto
    factor = 2
    if ancho * factor > 1440 or alto * factor > 1440:
        return datos, ancho, alto
    try:
        rgb = bytearray(ancho * alto * 3)
        rgb[0::3] = datos[2::4]; rgb[1::3] = datos[1::4]; rgb[2::3] = datos[0::4]
        imagen = wx.Image(ancho, alto)
        imagen.SetData(bytes(rgb))
        imagen = imagen.Scale(ancho * factor, alto * factor, wx.IMAGE_QUALITY_HIGH)
        datos_rgb = imagen.GetData()
        salida = bytearray(ancho * alto * factor * factor * 4)
        salida[0::4] = datos_rgb[2::3]; salida[1::4] = datos_rgb[1::3]
        salida[2::4] = datos_rgb[0::3]; salida[3::4] = b"\xff" * (ancho * alto * factor * factor)
        return salida, ancho * factor, alto * factor
    except Exception:
        return datos, ancho, alto

def capturar_enfocado(zona=None):
    """Lo enfocado con contexto, señalado para Leo sin taparlo.

    La señal se dibuja por fuera del elemento, no encima de sus
    bordes: antes el trazo de cinco píxeles tapaba justo el borde de
    la imagen o el principio y el final de la línea de texto.
    Devuelve la imagen, su tipo y la orden precisa para Leo.
    """
    if zona is None:
        zona = _zona_enfocada()
    (x, y, w, h) = zona["recorte"]
    (ax, ay, aw, ah) = zona["ancla"]
    datos, w, h, x, y = _capturar_crudo(x, y, w, h)
    rx, ry = ax - x - 4, ay - y - 4
    rw, rh = aw + 8, ah + 8
    if rx < 0 or ry < 0 or rx + rw > w or ry + rh > h:
        rx, ry, rw, rh = ax - x, ay - y, aw, ah  # sin sitio fuera: por dentro
    grosor = 4
    for yy in range(max(0, ry), min(h, ry + rh)):
        for xx in range(max(0, rx), min(w, rx + rw)):
            if (xx - rx < grosor or rx + rw - 1 - xx < grosor or
                    yy - ry < grosor or ry + rh - 1 - yy < grosor):
                i = (yy * w + xx) * 4
                datos[i:i + 4] = b"\x00\x00\xff\xff"  # rojo en BGRA
    datos, w, h = _ampliar(datos, w, h)
    return png_desde_bgra(w, h, bytes(datos)), "image/png", texto_enfocado(zona)


TEXTO_ENFOCADO = (
    "Describe directamente, completo y con detalle, exactamente el "
    "elemento que tengo enfocado, y ningún otro. La captura incluye "
    "los alrededores solo como contexto para ubicarlo: no describas "
    "elementos vecinos aunque sean más grandes o más llamativos. "
    "Hay una referencia visual interna que señala lo enfocado: úsala "
    "únicamente para saber qué describir y no la menciones jamás. "
    "No digas «en el cuadro rojo hay» ni uses «cuadro rojo», «recuadro», "
    "«marco», «borde», «rectángulo», «marca» o «encuadre» para referirte "
    "a esa referencia. Empieza directamente con el contenido enfocado, "
    "como si esa referencia no existiera. Si lo enfocado es una imagen, "
    "descríbela entera aunque se salga un poco de la referencia. "
    "Si lo enfocado es texto, léelo primero tal cual y después descríbelo. "
    "Si lo enfocado tiene texto dentro o justo debajo, como la etiqueta "
    "de un icono, ese texto forma parte de lo enfocado: léelo siempre "
    "tal cual, completo, y no lo omitas nunca."
)

def texto_enfocado(zona):
    """Orden precisa para Leo: dónde está lo enfocado y qué es según NVDA."""
    texto = TEXTO_ENFOCADO
    texto += (" Lo enfocado está %s de la captura; describe exactamente "
              "ese elemento y no otro parecido de los alrededores."
              % _posicion_relativa(zona["ancla"], zona["recorte"]))
    if zona.get("es_icono"):
        texto += (" Lo enfocado es un icono: describe el dibujo del icono "
                  "y lee completa, tal cual, la etiqueta de texto que lleva "
                  "debajo. El dibujo y la etiqueta son el mismo elemento "
                  "enfocado; no describas los iconos vecinos.")
    if zona.get("info"):
        texto += (" Como pista para ubicarlo, NVDA lo identifica como %s; "
                  "úsala solo para encontrarlo y describe lo que realmente "
                  "se ve, sin limitarte a repetir esa pista." % zona["info"])
    return texto

# Variante de la orden de imagen enfocada; se conserva solo para ocultarla.
TEXTO_ENFOCADO_ALTERNO_A = TEXTO_ENFOCADO.replace(
    " Si lo enfocado tiene texto dentro o justo debajo, como la etiqueta "
    "de un icono, ese texto forma parte de lo enfocado: léelo siempre "
    "tal cual, completo, y no lo omitas nunca.", "")

# Otra variante de esa orden. Se conserva solo para seguir
# ocultándola al abrir chats guardados; no se envía en peticiones nuevas.
TEXTO_ENFOCADO_ALTERNO_B = (
    "Describe directamente, completo y con detalle, lo que tengo enfocado. "
    "La captura incluye los alrededores solo como contexto para ubicarlo. "
    "Hay una referencia visual interna que señala lo enfocado: úsala "
    "únicamente para saber qué describir y no la menciones jamás. "
    "No digas «en el cuadro rojo hay» ni uses «cuadro rojo», «recuadro», "
    "«marco», «borde», «rectángulo», «marca» o «encuadre» para referirte "
    "a esa referencia. Empieza directamente con el contenido enfocado, "
    "como si esa referencia no existiera. Si lo enfocado es una imagen, "
    "descríbela entera aunque se salga un poco de la referencia."
)

# Otra variante de esa orden. Se conserva solo para seguir
# ocultándola al abrir chats guardados; no se envía en peticiones nuevas.
TEXTO_ENFOCADO_ALTERNO_C = (
    "En esta captura, lo que tengo enfocado está dentro del recuadro rojo. "
    "Describe principalmente eso, completo y con detalle; lo demás es solo "
    "contexto para ubicarlo. Si el recuadro marca una imagen, descríbela "
    "entera aunque se salga un poco del recuadro."
)

REGLA_REFERENCIA_INTERNA = (
    "Algunas capturas pueden traer una referencia visual interna para "
    "señalar lo que la persona tiene enfocado. Esa referencia es solo "
    "una ayuda interna para que sepas qué describir: no forma parte del "
    "contenido y jamás debes mencionarla ni aludir a ella. Nunca digas "
    "«en el cuadro rojo hay» ni uses «cuadro rojo», «recuadro», «marco», "
    "«borde», «rectángulo», «marca» o «encuadre» para referirte a esa "
    "referencia. Describe directamente lo enfocado, como si la "
    "referencia no existiera. Esta regla también se aplica al título."
)

RECORDATORIO_REFERENCIA_INTERNA = (
    "Recordatorio interno para esta respuesta: si la captura trae una "
    "referencia visual para señalar lo enfocado, úsala solo para ubicar "
    "qué describir. No la menciones jamás ni aludas a ella; no digas "
    "«en el cuadro rojo hay» ni uses «cuadro rojo», «recuadro», «marco», "
    "«borde», «rectángulo», «marca» o «encuadre» para referirte a esa "
    "referencia. Describe directamente el contenido enfocado."
)

TEXTO_FOTOGRAFIA = "Describe esta fotografía que acabo de tomar con la cámara."

TEXTO_DOCUMENTO = (
    "Lee este documento que acabo de fotografiar con la cámara. Primero "
    "di qué es: por ejemplo, una hoja, una carta, un recibo, una factura, "
    "una credencial o un billete. Si es un billete, di primero su "
    "denominación y su moneda, con la cantidad en número y en letra, y "
    "después describe los elementos que se distingan; no afirmes que es "
    "auténtico, porque una fotografía no permite comprobarlo. Si es un "
    "documento, transcribe todo su texto tal cual, completo y en orden, "
    "respetando títulos, párrafos, listas y renglones; en tablas, lee "
    "fila por fila diciendo a qué columna corresponde cada dato. Destaca "
    "con claridad fechas, cantidades, totales, nombres y cualquier dato "
    "importante. Si una parte no se distingue, dilo en su lugar sin "
    "inventar el texto. No resumas ni omitas renglones."
)

# Órdenes automáticas que el complemento manda a Leo al capturar o
# adjuntar una imagen. Se conservan en el historial interno porque
# forman parte del contexto de la conversación, pero no se muestran
# en la ventana del chat: el usuario ve primero la descripción de
# Leo y, a partir de ahí, solo los mensajes que él escribe.
ORDENES_OCULTAS = {
    "Describe toda mi pantalla.",
    "Describe esta imagen de mi biblioteca.",
    "Describe esta imagen que acabo de adjuntarte.",
    TEXTO_FOTOGRAFIA,
    TEXTO_DOCUMENTO,
    TEXTO_ENFOCADO,
    TEXTO_ENFOCADO_ALTERNO_A,
    TEXTO_ENFOCADO_ALTERNO_B,
    TEXTO_ENFOCADO_ALTERNO_C,
}

def mensaje_visible(mensaje):
    """Si un mensaje debe verse en la ventana del chat.

    Los mensajes nuevos de orden automática llevan «oculto»: True.
    En algunos historiales guardados no existe esa marca, así que
    también se oculta toda orden automática conocida que lleve
    una imagen adjunta. Las preguntas escritas por el
    usuario no llevan imágenes y siempre se muestran.
    """
    if mensaje.get("oculto"):
        return False
    if (mensaje.get("rol") == "usuario" and mensaje.get("imagenes")
            and mensaje.get("texto") in ORDENES_OCULTAS):
        return False
    return True

def mensajes_visibles(entrada):
    return [m for m in entrada.get("mensajes", []) if mensaje_visible(m)]

MIMES = {".png":"image/png", ".jpg":"image/jpeg", ".jpeg":"image/jpeg",
         ".webp":"image/webp", ".gif":"image/gif", ".heic":"image/heic", ".heif":"image/heif"}

def leer_imagen(ruta):
    ext = os.path.splitext(ruta)[1].lower()
    if ext in MIMES:
        with open(ruta, "rb") as f: return f.read(), MIMES[ext]
    # bmp y otros: convertir con wx
    img = wx.Image(ruta)
    if not img.IsOk(): raise ValueError("No pude abrir esa imagen.")
    import io
    flujo = io.BytesIO(); img.SaveFile(flujo, wx.BITMAP_TYPE_PNG)
    return flujo.getvalue(), "image/png"

def guardar_imagen(datos, mime):
    ext = {"image/png":".png","image/jpeg":".jpg","image/webp":".webp","image/gif":".gif"}.get(mime, ".png")
    nombre = uuid.uuid4().hex + ext
    ruta = os.path.join(carpeta_datos(), "imagenes", nombre)
    with open(ruta, "wb") as f: f.write(datos)
    return nombre

# ------------------------------------------------------------------ cámara
# La fotografía de la cámara nunca se guarda como archivo: vive solo
# en la memoria de NVDA mientras el chat está abierto, para poder
# preguntarle más a Leo sobre ella, y se borra al cerrar el chat.
# En el historial queda la conversación, pero no la fotografía.
IMAGENES_MEMORIA = {}

def registrar_imagen_memoria(datos, mime):
    token = uuid.uuid4().hex
    IMAGENES_MEMORIA[token] = (datos, mime)
    return token

def borrar_imagenes_memoria(entrada):
    for m in entrada.get("mensajes", []):
        for token in m.get("imagenes_memoria", []):
            IMAGENES_MEMORIA.pop(token, None)

class ErrorCamara(Exception):
    def __init__(self, mensaje, etapa=None, hr=None):
        super().__init__(mensaje)
        self.etapa = etapa
        self.hr = hr

# Etapa actual de la cámara, para que un fallo inesperado se anuncie
# con el punto exacto donde ocurrió y no con un mensaje genérico.
_ETAPA_CAMARA = ["al preparar la cámara"]

def _etapa_camara(etapa):
    _ETAPA_CAMARA[0] = etapa
    log.info("Leo Descriptor: cámara, %s" % etapa)

# Media Foundation reparte sus funciones entre tres bibliotecas:
# MFStartup, MFShutdown, MFCreateAttributes y MFCreateMediaType están
# en mfplat.dll; MFEnumDeviceSources está en mf.dll, no en mfplat.dll;
# y MFCreateSourceReaderFromMediaSource está en mfreadwrite.dll.
# Buscar MFEnumDeviceSources en mfplat.dll producía el error
# «function 'MFEnumDeviceSources' not found».
def _funcion_media_foundation(biblioteca, nombre):
    try:
        funcion = getattr(ctypes.WinDLL(biblioteca), nombre)
    except (AttributeError, OSError) as ex:
        log.exception("Leo Descriptor: no se encontró %s en %s",
                      nombre, biblioteca)
        raise ErrorCamara(
            "No pude abrir la cámara porque Windows no tiene disponible "
            "una parte necesaria para usarla. Revisa que la cámara esté "
            "conectada y que Windows permita usarla en Configuración, "
            "Privacidad y seguridad, Cámara. Detalle técnico: no se "
            "encontró %s en %s (%s)." % (nombre, biblioteca, ex),
            etapa="al cargar las bibliotecas de la cámara") from ex
    funcion.restype = ctypes.c_long
    return funcion

def _mensaje_error_camara(hr, contexto):
    codigo = (hr or 0) & 0xffffffff
    detalle = "Detalle técnico: %s, código de Windows 0x%08X." % (
        contexto, codigo)
    if codigo == 0x80070005:
        return ("No pude usar la cámara porque Windows no dio permiso. "
                "Revisa en Configuración, Privacidad y seguridad, Cámara, "
                "que el acceso a la cámara esté activado y que las "
                "aplicaciones de escritorio puedan usarla. " + detalle)
    if codigo in (0x800700aa, 0x80070020, 0xc00d36b2):
        return ("No pude usar la cámara porque parece que otra aplicación "
                "la está usando. Cierra esa aplicación e inténtalo otra vez. "
                + detalle)
    if codigo in (0xc00d36d5, 0x80070002):
        return ("No encontré ninguna cámara disponible. Revisa que esté "
                "conectada y que Windows permita usarla en Configuración, "
                "Privacidad y seguridad, Cámara. " + detalle)
    return ("No pude tomar la fotografía con la cámara. Revisa que la "
            "cámara esté conectada, que ninguna otra aplicación la esté "
            "usando y que Windows dé permiso en Configuración, Privacidad "
            "y seguridad, Cámara. " + detalle)

def _error_camara(hr, contexto):
    return ErrorCamara(_mensaje_error_camara(hr, contexto),
                       etapa=contexto, hr=hr)

class _GUID(ctypes.Structure):
    _fields_ = [("d1", ctypes.c_uint32), ("d2", ctypes.c_uint16),
                ("d3", ctypes.c_uint16), ("d4", ctypes.c_ubyte * 8)]

def _guid(texto):
    g = _GUID()
    ctypes.memmove(ctypes.byref(g), uuid.UUID(texto).bytes_le, 16)
    return g

def _guid_texto(g):
    return str(uuid.UUID(bytes_le=ctypes.string_at(ctypes.byref(g), 16)))

def _metodo_com(ptr, indice, restype, argtypes):
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    direccion = ctypes.cast(vtable, ctypes.POINTER(ctypes.c_void_p))[indice]
    # Los métodos COM de Windows usan la convención stdcall.
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(direccion)

def _liberar_com(ptr):
    if ptr:
        try:
            _metodo_com(ptr, 2, ctypes.c_uint32, [])(ptr)
        except Exception:
            pass

# Índices de la tabla de métodos COM que se usan aquí.
# IMFAttributes: GetGUID 10, GetUINT64 8, GetAllocatedString 13,
# SetGUID 24. IMFActivate: ActivateObject 33.
# IMFMediaSource: Shutdown 12. IMFSourceReader: GetNativeMediaType 5,
# GetCurrentMediaType 6, SetCurrentMediaType 7, ReadSample 9.
# IMFSample: ConvertToContiguousBuffer 41.
# IMFMediaBuffer: Lock 3, Unlock 4.
def _atributo_guid(obj, clave):
    valor = _GUID()
    hr = _metodo_com(obj, 10, ctypes.c_long,
                     [ctypes.POINTER(_GUID), ctypes.POINTER(_GUID)])(
                         obj, ctypes.byref(clave), ctypes.byref(valor))
    if hr < 0:
        return None
    return _guid_texto(valor)

def _atributo_uint64(obj, clave):
    valor = ctypes.c_uint64(0)
    hr = _metodo_com(obj, 8, ctypes.c_long,
                     [ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_uint64)])(
                         obj, ctypes.byref(clave), ctypes.byref(valor))
    if hr < 0:
        return None
    return valor.value

def _atributo_uint32(obj, clave):
    valor = ctypes.c_uint32(0)
    hr = _metodo_com(obj, 7, ctypes.c_long,
                     [ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_uint32)])(
                         obj, ctypes.byref(clave), ctypes.byref(valor))
    if hr < 0:
        return None
    return valor.value

_GUID_TIPO_FUENTE = _guid("c60ac5fe-252a-478f-a0ef-bc8f-a5f7cad3")
_GUID_CAMARA = _guid("8ac3587a-4ae7-42d8-99e0-0a6013eef90f")
_GUID_NOMBRE_CAMARA = _guid("60d0e559-52f8-4fa2-bbce-acdb34a8ec01")
_GUID_ENLACE_CAMARA = _guid("58f5eda7-22bf-4f8a-bb3d-d2cbc4be830e")

def _atributo_texto(obj, clave):
    valor = ctypes.c_void_p(0)
    largo = ctypes.c_uint32(0)
    hr = _metodo_com(obj, 13, ctypes.c_long,
                     [ctypes.POINTER(_GUID),
                      ctypes.POINTER(ctypes.c_void_p),
                      ctypes.POINTER(ctypes.c_uint32)])(
                         obj, ctypes.byref(clave), ctypes.byref(valor),
                         ctypes.byref(largo))
    if hr < 0 or not valor.value:
        return ""
    try:
        return ctypes.wstring_at(valor.value, largo.value)
    except Exception:
        return ""
    finally:
        try:
            ctypes.WinDLL("ole32.dll").CoTaskMemFree(valor.value)
        except Exception:
            pass

_PALABRAS_CAMARA_VIRTUAL = (
    "virtual", "obs", "manycam", "snap camera", "xsplit", "vcam",
    "droidcam", "iriun", "camo", "epoccam", "nvidia broadcast",
    "splitcam", "avatarify", "mmhmm", "streamlabs", "e2esoft",
    "ndi", "fake", "screen capture", "desktop capture", "youcam",
    "cyberlink", "webcamoid", "akvcam", "v4l2loopback")

def _es_camara_virtual(nombre):
    texto = (nombre or "").lower()
    return any(palabra in texto for palabra in _PALABRAS_CAMARA_VIRTUAL)

def _orden_camaras(camaras):
    """Cámaras reales primero; las virtuales, al final. La elegida
    en configuración va antes que todas."""
    elegida = str(config().get("camara") or "")
    def clave(par):
        indice, info = par
        nombre = info.get("nombre", "")
        enlace = info.get("enlace", "")
        es_elegida = bool(elegida) and elegida in (enlace, nombre)
        return (0 if es_elegida else 1,
                1 if _es_camara_virtual(nombre) else 0, indice)
    return [info for _i, info in sorted(enumerate(camaras), key=clave)]
_GUID_IID_FUENTE = _guid("279a808d-aec7-40c8-9c6b-a6b492c78a66")
_GUID_MT_SUBTIPO = _guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5")
_GUID_MT_TAMANO = _guid("1652c33d-d6b2-4012-b834-72030849a37d")
_GUID_MT_TIPO_MAYOR = _guid("48eba18e-f8c9-4687-bf11-0a74c9f96a8f")
_GUID_VIDEO = _guid("73646976-0000-0010-8000-00aa00389b71")
_GUID_RGB32 = _guid("00000016-0000-0010-8000-00aa00389b71")
_GUID_MT_PASO = _guid("644b4e48-1e02-4516-b0eb-c01ca9d49ac6")

def _cuatrocc(texto):
    return str(uuid.UUID(bytes_le=texto.encode("ascii") +
                           bytes.fromhex("00001000800000aa00389b71")))

_FORMATOS_CAMARA = {
    _cuatrocc("MJPG"): "mjpg",
    _cuatrocc("YUY2"): "yuy2",
    _cuatrocc("NV12"): "nv12",
    _cuatrocc("UYVY"): "uyvy",
    _cuatrocc("I420"): "i420",
    _cuatrocc("YV12"): "yv12",
    _cuatrocc("RGB "): "rgb24",
    str(uuid.UUID("00000016-0000-0010-8000-00aa00389b71")): "rgb32",
    str(uuid.UUID("773c9ac0-3274-11d0-b724-00aa006c1a01")): "rgb32",
    str(uuid.UUID("e436eb7b-524f-11ce-9f53-0020af0ba770")): "rgb32",
    str(uuid.UUID("e436eb7d-524f-11ce-9f53-0020af0ba770")): "rgb24",
}

def _clamp255(v):
    return 0 if v < 0 else 255 if v > 255 else v

def _yuv_a_rgb(y, u, v):
    # BT.601 de rango limitado, el habitual en cámaras.
    c = y - 16
    d = u - 128
    e = v - 128
    return (_clamp255((298 * c + 409 * e + 128) >> 8),
            _clamp255((298 * c - 100 * d - 208 * e + 128) >> 8),
            _clamp255((298 * c + 516 * d + 128) >> 8))

def _png_rgb(ancho, alto, filas_rgb):
    filas = [b"\x00" + bytes(fila) for fila in filas_rgb]
    def chunk(tipo, datos):
        c = struct.pack(">I", len(datos)) + tipo + datos
        return c + struct.pack(">I", zlib.crc32(tipo + datos) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(b"".join(filas), 6)) + chunk(b"IEND", b""))

def _parece_bloqueada(filas, paso_pixel=3):
    """True si la imagen es casi toda negra con algo blanco en el
    centro: el icono de cámara bloqueada que ponen algunas cámaras
    virtuales o sin permiso. Solo se usa para probar otra cámara
    cuando hay más de una; nunca para descartar la única foto."""
    total = negros = blancos = 0
    for fila in filas[::max(1, len(filas) // 60)]:
        for i in range(0, len(fila) - paso_pixel + 1, paso_pixel * 7):
            r, g, b = fila[i], fila[i + 1], fila[i + 2]
            total += 1
            if r < 24 and g < 24 and b < 24:
                negros += 1
            elif r > 200 and g > 200 and b > 200:
                blancos += 1
    return bool(total) and negros > total * 0.94 and 0 < blancos < total * 0.05

def _convertir_fotograma(datos, formato, ancho, alto, paso_fila=0):
    """Devuelve (bytes de imagen, mime, parece_bloqueada)."""
    if formato == "mjpg":
        inicio = datos.find(b"\xff\xd8")
        fin = datos.rfind(b"\xff\xd9")
        if inicio < 0 or fin <= inicio:
            raise ErrorCamara("La cámara devolvió una fotografía que no "
                              "pude leer. Inténtalo otra vez.")
        return datos[inicio:fin + 2], "image/jpeg", False
    if ancho <= 0 or alto <= 0:
        raise ErrorCamara("La cámara devolvió una fotografía sin tamaño. "
                          "Inténtalo otra vez.")
    filas = []
    if formato == "rgb32":
        paso = abs(paso_fila) if paso_fila else len(datos) // alto
        if paso < ancho * 4:
            raise ErrorCamara("La cámara devolvió una fotografía incompleta. "
                              "Inténtalo otra vez.")
        orden = range(alto - 1, -1, -1) if paso_fila < 0 else range(alto)
        for y in orden:
            filas.append(datos[y * paso:y * paso + ancho * 4])
        return (png_desde_bgra(ancho, alto, b"".join(filas)), "image/png",
                _parece_bloqueada(filas, 4))
    if formato == "rgb24":
        paso = abs(paso_fila) if paso_fila else len(datos) // alto
        if paso < ancho * 3:
            raise ErrorCamara("La cámara devolvió una fotografía incompleta. "
                              "Inténtalo otra vez.")
        orden = range(alto - 1, -1, -1) if paso_fila < 0 else range(alto)
        for y in orden:
            fila = datos[y * paso:y * paso + ancho * 3]
            rgb = bytearray(ancho * 3)
            rgb[0::3] = fila[2::3]; rgb[1::3] = fila[1::3]; rgb[2::3] = fila[0::3]
            filas.append(rgb)
        return _png_rgb(ancho, alto, filas), "image/png", _parece_bloqueada(filas)
    if formato in ("yuy2", "uyvy"):
        paso = abs(paso_fila) if paso_fila else len(datos) // alto
        if paso < ancho * 2:
            raise ErrorCamara("La cámara devolvió una fotografía incompleta. "
                              "Inténtalo otra vez.")
        for y in range(alto):
            fila = datos[y * paso:y * paso + ancho * 2]
            rgb = bytearray(ancho * 3)
            for x in range(0, ancho - 1, 2):
                i = x * 2
                if formato == "uyvy":
                    u, y0, v, y1 = fila[i], fila[i + 1], fila[i + 2], fila[i + 3]
                else:
                    y0, u, y1, v = fila[i], fila[i + 1], fila[i + 2], fila[i + 3]
                r, g, b = _yuv_a_rgb(y0, u, v)
                rgb[x * 3:x * 3 + 3] = bytes((r, g, b))
                r, g, b = _yuv_a_rgb(y1, u, v)
                rgb[x * 3 + 3:x * 3 + 6] = bytes((r, g, b))
            filas.append(rgb)
        return _png_rgb(ancho, alto, filas), "image/png", _parece_bloqueada(filas)
    if formato == "nv12":
        if len(datos) < ancho * alto * 3 // 2:
            raise ErrorCamara("La cámara devolvió una fotografía incompleta. "
                              "Inténtalo otra vez.")
        paso = abs(paso_fila) if paso_fila else (len(datos) * 2) // (3 * alto)
        if paso < ancho:
            paso = ancho
        base_uv = paso * alto
        for y in range(alto):
            rgb = bytearray(ancho * 3)
            fila_y = y * paso
            fila_uv = base_uv + (y // 2) * paso
            for x in range(ancho):
                i_uv = fila_uv + (x // 2) * 2
                r, g, b = _yuv_a_rgb(datos[fila_y + x], datos[i_uv],
                                     datos[i_uv + 1])
                rgb[x * 3:x * 3 + 3] = bytes((r, g, b))
            filas.append(rgb)
        return _png_rgb(ancho, alto, filas), "image/png", _parece_bloqueada(filas)
    if formato in ("i420", "yv12"):
        paso = abs(paso_fila) if paso_fila else ancho
        if paso < ancho or len(datos) < paso * alto * 3 // 2:
            raise ErrorCamara("La cámara devolvió una fotografía incompleta. "
                              "Inténtalo otra vez.")
        paso_c = paso // 2
        base1 = paso * alto
        base2 = base1 + paso_c * (alto // 2)
        for y in range(alto):
            rgb = bytearray(ancho * 3)
            for x in range(ancho):
                c1 = datos[base1 + (y // 2) * paso_c + x // 2]
                c2 = datos[base2 + (y // 2) * paso_c + x // 2]
                u, v = (c1, c2) if formato == "i420" else (c2, c1)
                r, g, b = _yuv_a_rgb(datos[y * paso + x], u, v)
                rgb[x * 3:x * 3 + 3] = bytes((r, g, b))
            filas.append(rgb)
        return _png_rgb(ancho, alto, filas), "image/png", _parece_bloqueada(filas)
    raise ErrorCamara("La cámara usa un formato de imagen que no pude "
                      "convertir (%s). Inténtalo otra vez." % formato)

def _nombre_subtipo(subtipo):
    if not subtipo:
        return "desconocido"
    try:
        crudo = uuid.UUID(subtipo).bytes_le[:4]
        texto = crudo.decode("ascii")
        if all(32 <= ord(c) < 127 for c in texto):
            return texto.strip() or texto
    except Exception:
        pass
    return subtipo

def _elegir_tipo_camara(lector):
    """Elige el formato nativo más conveniente. Devuelve
    (elegido o None, lista de formatos vistos para el diagnóstico)."""
    _etapa_camara("al revisar los formatos de la cámara")
    mejor = None
    mejor_puntos = None
    vistos = []
    preferencia = {"mjpg": 0, "rgb32": 1, "yuy2": 2, "nv12": 3, "rgb24": 4,
                   "uyvy": 5, "i420": 6, "yv12": 6}
    for indice in range(256):
        tipo = ctypes.c_void_p(0)
        hr = _metodo_com(lector, 5, ctypes.c_long,
                         [ctypes.c_uint32, ctypes.c_uint32,
                          ctypes.POINTER(ctypes.c_void_p)])(
                             lector, 0xfffffffc, indice, ctypes.byref(tipo))
        if hr < 0 or not tipo.value:
            if indice == 0 and hr < 0:
                log.info("Leo Descriptor: GetNativeMediaType falló "
                         "0x%08X" % (hr & 0xffffffff))
            break
        subtipo = _atributo_guid(tipo.value, _GUID_MT_SUBTIPO)
        formato = _FORMATOS_CAMARA.get(subtipo or "")
        tamano = _atributo_uint64(tipo.value, _GUID_MT_TAMANO)
        ancho = (tamano >> 32) if tamano else 0
        alto = (tamano & 0xffffffff) if tamano else 0
        vistos.append("%s %sx%s" % (_nombre_subtipo(subtipo), ancho, alto))
        if not formato or ancho <= 0 or alto <= 0:
            _liberar_com(tipo.value)
            continue
        puntos = (preferencia[formato] * 1000000
                  + abs(ancho - 1280) + abs(alto - 720) * 2
                  + (500000 if ancho > 1920 else 0)
                  + (300000 if ancho < 640 else 0))
        if mejor_puntos is None or puntos < mejor_puntos:
            if mejor:
                _liberar_com(mejor[0])
            mejor = (tipo.value, formato, ancho, alto)
            mejor_puntos = puntos
        else:
            _liberar_com(tipo.value)
    log.info("Leo Descriptor: formatos de cámara: %s" % ", ".join(vistos[:20]))
    return mejor, vistos

def _tipo_salida(formato, ancho=0, alto=0):
    """Tipo de salida genérico para pedirle al lector que convierta."""
    subtipos = {"rgb32": _GUID_RGB32}
    crear_tipo = _funcion_media_foundation("mfplat.dll",
                                           "MFCreateMediaType")
    crear_tipo.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
    tipo = ctypes.c_void_p(0)
    hr = crear_tipo(ctypes.byref(tipo))
    if hr < 0 or not tipo.value:
        raise _error_camara(hr, "al preparar el formato de la cámara")
    if formato in subtipos:
        sub = subtipos[formato]
    else:
        nombre = {"nv12": "NV12", "yuy2": "YUY2"}[formato]
        sub = _guid(_cuatrocc(nombre))
    pares = [(_GUID_MT_TIPO_MAYOR, _GUID_VIDEO), (_GUID_MT_SUBTIPO, sub)]
    for clave, valor in pares:
        hr = _metodo_com(tipo.value, 24, ctypes.c_long,
                         [ctypes.POINTER(_GUID), ctypes.POINTER(_GUID)])(
                             tipo.value, ctypes.byref(clave),
                             ctypes.byref(valor))
        if hr < 0:
            _liberar_com(tipo.value)
            raise _error_camara(hr, "al preparar el formato de la cámara")
    if ancho > 0 and alto > 0:
        hr = _metodo_com(tipo.value, 22, ctypes.c_long,
                         [ctypes.POINTER(_GUID), ctypes.c_uint64])(
                             tipo.value, ctypes.byref(_GUID_MT_TAMANO),
                             (ancho << 32) | alto)
        if hr < 0:
            log.info("Leo Descriptor: no se pudo fijar el tamaño "
                     "0x%08X" % (hr & 0xffffffff))
    return tipo.value

def _leer_fotograma(lector, formato, ancho, alto):
    """Lee fotogramas un momento para que la cámara ajuste la luz y
    se queda con el último. Devuelve (datos, formato, ancho, alto, paso)."""
    _etapa_camara("al leer la imagen de la cámara")
    limite_primero = time.time() + 8.0
    limite_luz = None
    ultimo = None
    paso_fila = 0
    while True:
        flujo = ctypes.c_uint32(0)
        banderas = ctypes.c_uint32(0)
        marca = ctypes.c_int64(0)
        muestra = ctypes.c_void_p(0)
        hr = _metodo_com(lector, 9, ctypes.c_long,
                         [ctypes.c_uint32, ctypes.c_uint32,
                          ctypes.POINTER(ctypes.c_uint32),
                          ctypes.POINTER(ctypes.c_uint32),
                          ctypes.POINTER(ctypes.c_int64),
                          ctypes.POINTER(ctypes.c_void_p)])(
                             lector, 0xfffffffc, 0, ctypes.byref(flujo),
                             ctypes.byref(banderas), ctypes.byref(marca),
                             ctypes.byref(muestra))
        if hr < 0:
            if ultimo:
                break
            raise _error_camara(hr, "al leer la cámara")
        if banderas.value & 0x30:
            tipo = ctypes.c_void_p(0)
            hr2 = _metodo_com(lector, 6, ctypes.c_long,
                              [ctypes.c_uint32,
                               ctypes.POINTER(ctypes.c_void_p)])(
                                  lector, 0xfffffffc, ctypes.byref(tipo))
            if hr2 >= 0 and tipo.value:
                subtipo = _atributo_guid(tipo.value, _GUID_MT_SUBTIPO)
                formato = _FORMATOS_CAMARA.get(subtipo or "", formato)
                tamano = _atributo_uint64(tipo.value, _GUID_MT_TAMANO)
                if tamano:
                    ancho, alto = tamano >> 32, tamano & 0xffffffff
                paso = _atributo_uint32(tipo.value, _GUID_MT_PASO)
                if paso is not None:
                    paso_fila = paso - 0x100000000 if paso >= 0x80000000 else paso
                _liberar_com(tipo.value)
        if muestra.value:
            bufer = ctypes.c_void_p(0)
            hr2 = _metodo_com(muestra.value, 41, ctypes.c_long,
                              [ctypes.POINTER(ctypes.c_void_p)])(
                                  muestra.value, ctypes.byref(bufer))
            if hr2 < 0 or not bufer.value:
                _liberar_com(muestra.value)
                if not ultimo:
                    raise _error_camara(hr2, "al obtener la imagen de la cámara")
                break
            puntero = ctypes.c_void_p(0)
            maximo = ctypes.c_uint32(0)
            largo = ctypes.c_uint32(0)
            hr3 = _metodo_com(bufer.value, 3, ctypes.c_long,
                              [ctypes.POINTER(ctypes.c_void_p),
                               ctypes.POINTER(ctypes.c_uint32),
                               ctypes.POINTER(ctypes.c_uint32)])(
                                  bufer.value, ctypes.byref(puntero),
                                  ctypes.byref(maximo), ctypes.byref(largo))
            if hr3 >= 0 and puntero.value and largo.value:
                if maximo.value and largo.value > maximo.value:
                    largo.value = maximo.value
                ultimo = ctypes.string_at(puntero.value, largo.value)
                if limite_luz is None:
                    limite_luz = time.time() + 1.2
            _metodo_com(bufer.value, 4, ctypes.c_long, [])(bufer.value)
            _liberar_com(bufer.value)
            _liberar_com(muestra.value)
            if hr3 < 0 and not ultimo:
                raise _error_camara(hr3, "al obtener la imagen de la cámara")
        if ultimo and limite_luz is not None and time.time() >= limite_luz:
            break
        if not ultimo:
            if banderas.value & 0x1:
                raise ErrorCamara(
                    "La cámara cerró la imagen antes de dar una fotografía. "
                    "Detalle técnico: fin de la transmisión al leer la cámara.",
                    etapa="al leer la cámara")
            if time.time() >= limite_primero:
                raise ErrorCamara(
                    "La cámara no devolvió ninguna fotografía en ocho "
                    "segundos. Revisa que no la esté usando otra aplicación "
                    "e inténtalo otra vez. Detalle técnico: espera agotada "
                    "al leer la cámara.", etapa="al leer la cámara")
            time.sleep(0.05)
    return ultimo, formato, ancho, alto, paso_fila

def _fotografiar_con(dispositivo):
    """Intenta tomar la foto con una cámara. Devuelve (datos, mime)."""
    _etapa_camara("al abrir la cámara")
    fuente = ctypes.c_void_p(0)
    hr = _metodo_com(dispositivo, 33, ctypes.c_long,
                     [ctypes.POINTER(_GUID),
                      ctypes.POINTER(ctypes.c_void_p)])(
                         dispositivo, ctypes.byref(_GUID_IID_FUENTE),
                         ctypes.byref(fuente))
    if hr < 0 or not fuente.value:
        raise _error_camara(hr, "al abrir la cámara")
    lector = ctypes.c_void_p(0)
    try:
        _etapa_camara("al crear el lector de la cámara")
        crear_lector = _funcion_media_foundation(
            "mfreadwrite.dll", "MFCreateSourceReaderFromMediaSource")
        crear_lector.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                 ctypes.POINTER(ctypes.c_void_p)]
        hr = crear_lector(fuente.value, None, ctypes.byref(lector))
        if hr < 0 or not lector.value:
            raise _error_camara(hr, "al crear el lector de la cámara")
        # Solo el flujo de video.
        _metodo_com(lector.value, 4, ctypes.c_long,
                    [ctypes.c_uint32, ctypes.c_int32])(
                        lector.value, 0xfffffffc, 1)
        elegido, vistos = _elegir_tipo_camara(lector.value)
        candidatos = []
        if elegido:
            candidatos.append(elegido)
            ancho0, alto0 = elegido[2], elegido[3]
        else:
            ancho0, alto0 = 1280, 720
        for formato_alt in ("rgb32", "nv12", "yuy2"):
            if not elegido or elegido[1] != formato_alt:
                candidatos.append((None, formato_alt, ancho0, alto0))
        errores = []
        for tipo, formato, ancho, alto in candidatos:
            propio = tipo is None
            if propio:
                try:
                    tipo = _tipo_salida(formato, ancho, alto)
                except ErrorCamara as ex:
                    errores.append(str(ex))
                    continue
            try:
                _etapa_camara("al preparar el formato %s de la cámara" % formato)
                hr = _metodo_com(lector.value, 7, ctypes.c_long,
                                 [ctypes.c_uint32, ctypes.c_void_p,
                                  ctypes.c_void_p])(
                                     lector.value, 0xfffffffc, None, tipo)
                if hr < 0:
                    errores.append(str(_error_camara(
                        hr, "al preparar el formato %s de la cámara" % formato)))
                    continue
                vigente = ctypes.c_void_p(0)
                hr2 = _metodo_com(lector.value, 6, ctypes.c_long,
                                  [ctypes.c_uint32,
                                   ctypes.POINTER(ctypes.c_void_p)])(
                                      lector.value, 0xfffffffc,
                                      ctypes.byref(vigente))
                paso_fila = 0
                if hr2 >= 0 and vigente.value:
                    subtipo = _atributo_guid(vigente.value, _GUID_MT_SUBTIPO)
                    formato = _FORMATOS_CAMARA.get(subtipo or "", formato)
                    tamano = _atributo_uint64(vigente.value, _GUID_MT_TAMANO)
                    if tamano:
                        ancho, alto = tamano >> 32, tamano & 0xffffffff
                    paso = _atributo_uint32(vigente.value, _GUID_MT_PASO)
                    if paso is not None:
                        paso_fila = (paso - 0x100000000
                                     if paso >= 0x80000000 else paso)
                    _liberar_com(vigente.value)
                datos, formato, ancho, alto, paso_leido = _leer_fotograma(
                    lector.value, formato, ancho, alto)
                if paso_leido:
                    paso_fila = paso_leido
                _etapa_camara("al convertir la fotografía")
                return _convertir_fotograma(datos, formato, ancho, alto,
                                            paso_fila)
            finally:
                _liberar_com(tipo)
        detalle = errores[-1] if errores else (
            "La cámara no ofrece un formato de imagen que pueda usar. "
            "Formatos que ofrece: %s." % (", ".join(vistos[:10]) or "ninguno"))
        raise ErrorCamara(detalle, etapa="al preparar la cámara")
    finally:
        if lector.value:
            _liberar_com(lector.value)
        if fuente.value:
            try:
                _metodo_com(fuente.value, 12, ctypes.c_long, [])(fuente.value)
            except Exception:
                pass
            _liberar_com(fuente.value)
        try:
            _metodo_com(dispositivo, 34, ctypes.c_long, [])(dispositivo)
        except Exception:
            pass

def _dispositivos_camara():
    """Enumera las cámaras. Devuelve (cámaras, cerrar): cada cámara
    es un dict con dispositivo, nombre y enlace; hay que llamar
    cerrar() al terminar para liberar todo."""
    _etapa_camara("al cargar las bibliotecas de la cámara")
    ole32 = ctypes.WinDLL("ole32.dll")
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    ole32.CoUninitialize.restype = None
    ole32.CoUninitialize.argtypes = []
    ole32.CoTaskMemFree.restype = None
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    iniciar = _funcion_media_foundation("mfplat.dll", "MFStartup")
    iniciar.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    cerrar_mf = _funcion_media_foundation("mfplat.dll", "MFShutdown")
    cerrar_mf.argtypes = []
    crear_atributos = _funcion_media_foundation("mfplat.dll",
                                                "MFCreateAttributes")
    crear_atributos.argtypes = [ctypes.POINTER(ctypes.c_void_p),
                                ctypes.c_uint32]
    enumerar_camaras = _funcion_media_foundation("mf.dll",
                                                 "MFEnumDeviceSources")
    enumerar_camaras.argtypes = [ctypes.c_void_p,
                                 ctypes.POINTER(ctypes.c_void_p),
                                 ctypes.POINTER(ctypes.c_uint32)]
    _etapa_camara("al iniciar el sistema de cámaras de Windows")
    hr_com = ole32.CoInitializeEx(None, 0)
    if hr_com < 0 and (hr_com & 0xffffffff) != 0x80010106:
        raise _error_camara(hr_com, "al iniciar el sistema de cámaras")
    iniciado = False
    camaras = []
    arreglo = ctypes.c_void_p(0)
    def cerrar():
        for camara in camaras:
            _liberar_com(camara["dispositivo"])
        if arreglo.value:
            ole32.CoTaskMemFree(arreglo.value)
        if iniciado:
            try:
                cerrar_mf()
            except Exception:
                pass
        if hr_com >= 0:
            ole32.CoUninitialize()
    try:
        hr = iniciar(0x00020070, 0)
        if hr < 0:
            raise _error_camara(hr, "al iniciar la cámara")
        iniciado = True
        _etapa_camara("al buscar cámaras en la computadora")
        atributos = ctypes.c_void_p(0)
        hr = crear_atributos(ctypes.byref(atributos), 1)
        if hr < 0 or not atributos.value:
            raise _error_camara(hr, "al buscar la cámara")
        try:
            hr = _metodo_com(atributos.value, 24, ctypes.c_long,
                             [ctypes.POINTER(_GUID),
                              ctypes.POINTER(_GUID)])(
                                 atributos.value,
                                 ctypes.byref(_GUID_TIPO_FUENTE),
                                 ctypes.byref(_GUID_CAMARA))
            if hr < 0:
                raise _error_camara(hr, "al buscar la cámara")
            cantidad = ctypes.c_uint32(0)
            hr = enumerar_camaras(atributos.value,
                                  ctypes.byref(arreglo),
                                  ctypes.byref(cantidad))
            if hr < 0:
                raise _error_camara(hr, "al buscar la cámara")
            if arreglo.value and cantidad.value:
                punteros = ctypes.cast(
                    arreglo.value,
                    ctypes.POINTER(ctypes.c_void_p * cantidad.value))[0]
                for indice, puntero in enumerate(punteros):
                    if not puntero:
                        continue
                    nombre = _atributo_texto(puntero, _GUID_NOMBRE_CAMARA)
                    enlace = _atributo_texto(puntero, _GUID_ENLACE_CAMARA)
                    camaras.append({
                        "dispositivo": puntero,
                        "nombre": nombre or "Cámara %d" % (indice + 1),
                        "enlace": enlace})
        finally:
            _liberar_com(atributos.value)
    except Exception:
        cerrar()
        raise
    log.info("Leo Descriptor: cámaras encontradas: %s" % len(camaras))
    return camaras, cerrar

def listar_camaras():
    """Nombres de las cámaras disponibles, reales primero, para
    elegir en la configuración. Lista vacía si no se puede."""
    try:
        camaras, cerrar = _dispositivos_camara()
    except Exception:
        log.exception("Leo Descriptor: listar cámaras")
        return []
    try:
        return [{"nombre": c["nombre"], "enlace": c["enlace"],
                 "virtual": _es_camara_virtual(c["nombre"])}
                for c in _orden_camaras(camaras)]
    finally:
        cerrar()

def tomar_fotografia():
    """Toma una fotografía con la cámara, en memoria, sin guardar
    ningún archivo. Devuelve (datos, mime). Prueba primero la
    cámara elegida en configuración o, en automático, las reales
    antes que las virtuales; si una devuelve el icono de cámara
    bloqueada y hay otra, prueba la siguiente."""
    camaras, cerrar = _dispositivos_camara()
    try:
        if not camaras:
            raise ErrorCamara(
                "No encontré ninguna cámara en esta computadora. Revisa "
                "que la cámara esté conectada y que Windows permita "
                "usarla en Configuración, Privacidad y seguridad, Cámara. "
                "Detalle técnico: Windows enumeró cero cámaras.",
                etapa="al buscar la cámara")
        ordenadas = _orden_camaras(camaras)
        ultimo_error = None
        bloqueada = None
        for camara in ordenadas:
            try:
                datos, mime, parece = _fotografiar_con(camara["dispositivo"])
            except ErrorCamara as ex:
                ultimo_error = ex
                log.info("Leo Descriptor: una cámara no respondió: %s" % ex)
                continue
            except Exception as ex:
                log.exception("Leo Descriptor: cámara")
                ultimo_error = ErrorCamara(
                    "No pude tomar la fotografía con la cámara. Detalle "
                    "técnico: %s; error interno %s: %s."
                    % (_ETAPA_CAMARA[0], type(ex).__name__, ex),
                    etapa=_ETAPA_CAMARA[0])
                continue
            if parece and len(ordenadas) > 1:
                # Icono de cámara bloqueada: probablemente una
                # cámara virtual o sin permiso. Se guarda por si
                # ninguna otra responde, y se prueba la siguiente.
                log.info("Leo Descriptor: %s devolvió imagen de "
                         "cámara bloqueada; pruebo otra."
                         % camara["nombre"])
                if bloqueada is None:
                    bloqueada = (datos, mime)
                continue
            return datos, mime
        if bloqueada is not None:
            return bloqueada
        raise ultimo_error or ErrorCamara(
            "No pude tomar la fotografía con la cámara. Detalle técnico: "
            "ninguna cámara respondió.", etapa="al abrir la cámara")
    finally:
        cerrar()

def fotografiar_y_describir(entrada=None, dialogo=None, texto=TEXTO_FOTOGRAFIA,
                            documento=False):
    """Toma la foto en un hilo y la manda a un chat nuevo, o al chat
    indicado si se adjunta a una conversación abierta. En modo
    documento lee ordenado una hoja, un billete o un recibo."""
    decir("Abriendo la cámara para leer el documento." if documento
          else "Abriendo la cámara.")
    def trabajo():
        try:
            datos, mime = tomar_fotografia()
        except ErrorCamara as ex:
            wx.CallAfter(decir, str(ex))
            return
        except Exception as ex:
            log.exception("Leo Descriptor: cámara")
            codigo = 0
            try:
                codigo = ctypes.get_last_error()
            except Exception:
                pass
            detalle = "Detalle técnico: %s; error interno %s: %s." % (
                _ETAPA_CAMARA[0], type(ex).__name__, ex)
            if codigo:
                detalle += " Código de Windows: %s." % codigo
            wx.CallAfter(
                decir,
                "No pude tomar la fotografía con la cámara. Revisa que "
                "esté conectada, que ninguna otra aplicación la esté "
                "usando y que Windows dé permiso en Configuración, "
                "Privacidad y seguridad, Cámara. " + detalle)
            return
        def listo():
            if dialogo is not None and getattr(dialogo, "cerrado", False):
                decir("Tomé la fotografía, pero el chat ya estaba cerrado, "
                      "así que la borré sin guardarla.")
                return
            decir("Documento fotografiado." if documento
                  else "Fotografía tomada.")
            token = registrar_imagen_memoria(datos, mime)
            if entrada is None:
                nueva = {"id": uuid.uuid4().hex, "titulo": "Nueva imagen",
                         "creado": datetime.now().isoformat(timespec="seconds"),
                         "detalle": "detallado" if documento else config().get("detalle", "normal"),
                         "mensajes": [{"rol": "usuario",
                                       "texto": texto,
                                       "imagenes": [],
                                       "imagenes_memoria": [token],
                                       "oculto": True}]}
                h = historial(); h.append(nueva); guardar_historial(h)
                dlg = abrir_chat(nueva)
                pedir_respuesta(nueva, dlg, pedir_titulo=True)
            else:
                if documento:
                    entrada["detalle"] = "detallado"
                    if dialogo is not None:
                        try:
                            dialogo.detalle.SetSelection(
                                DETALLES.index("detallado"))
                        except Exception:
                            pass
                entrada["mensajes"].append(
                    {"rol": "usuario", "texto": texto,
                     "imagenes": [], "imagenes_memoria": [token],
                     "oculto": True})
                dialogo.guardar(); dialogo.refrescar()
                pedir_respuesta(entrada, dialogo)
        wx.CallAfter(listo)
    threading.Thread(target=trabajo, daemon=True).start()



# ------------------------------------------------------------------ voz
# Preguntar por voz dentro del chat: se graba con el micrófono usando
# la entrada de audio de Windows (winmm), sin guardar ningún archivo,
# y Gemini transcribe el audio a texto. Al terminar, la pregunta
# se envía directamente a Leo, sin pasar por el cuadro del chat.
TEXTO_TRANSCRIPCION = (
    "Transcribe este audio tal cual, en español, solo con las palabras "
    "que se dicen. No agregues explicaciones, comillas ni comentarios. "
    "Si no se entiende nada, responde únicamente: SIN_AUDIO"
)

class ErrorMicrofono(Exception):
    pass

class _FormatoAudio(ctypes.Structure):
    _fields_ = [("wFormatTag", ctypes.c_ushort),
                ("nChannels", ctypes.c_ushort),
                ("nSamplesPerSec", ctypes.c_uint32),
                ("nAvgBytesPerSec", ctypes.c_uint32),
                ("nBlockAlign", ctypes.c_ushort),
                ("wBitsPerSample", ctypes.c_ushort),
                ("cbSize", ctypes.c_ushort)]

class _BloqueAudio(ctypes.Structure):
    _fields_ = [("lpData", ctypes.c_void_p),
                ("dwBufferLength", ctypes.c_uint32),
                ("dwBytesRecorded", ctypes.c_uint32),
                ("dwUser", ctypes.c_void_p),
                ("dwFlags", ctypes.c_uint32),
                ("dwLoops", ctypes.c_uint32),
                ("lpNext", ctypes.c_void_p),
                ("reserved", ctypes.c_void_p)]

_WHDR_DONE = 0x00000001
_MMSYSERR_NOERROR = 0

class GrabadoraVoz:
    """Graba del micrófono en memoria: 16 kHz, un canal, 16 bits."""

    def __init__(self, segundos_maximos=60):
        self.segundos_maximos = segundos_maximos
        self._winmm = None
        self._dispositivo = ctypes.c_void_p()
        self._bloques = []
        self._partes = []
        self._grabando = False
        self._hilo = None
        self.al_terminar = None

    def iniciar(self):
        try:
            self._winmm = ctypes.windll.winmm
        except Exception:
            raise ErrorMicrofono(
                "No pude abrir el micrófono. Revisa que esté conectado "
                "y que Windows dé permiso en Configuración, Privacidad "
                "y seguridad, Micrófono.")
        formato = _FormatoAudio(1, 1, 16000, 32000, 2, 16, 0)
        resultado = self._winmm.waveInOpen(
            ctypes.byref(self._dispositivo), ctypes.c_uint32(0xFFFFFFFF),
            ctypes.byref(formato), None, None, 0)
        if resultado != _MMSYSERR_NOERROR:
            raise ErrorMicrofono(
                "No pude abrir el micrófono. Revisa que esté conectado, "
                "que ninguna otra aplicación lo esté usando y que Windows "
                "dé permiso en Configuración, Privacidad y seguridad, "
                "Micrófono.")
        try:
            for _ in range(20):
                datos = ctypes.create_string_buffer(16000)
                bloque = _BloqueAudio()
                bloque.lpData = ctypes.cast(datos, ctypes.c_void_p).value
                bloque.dwBufferLength = 16000
                self._preparar(bloque)
                self._bloques.append((datos, bloque))
            resultado = self._winmm.waveInStart(self._dispositivo)
            if resultado != _MMSYSERR_NOERROR:
                raise ErrorMicrofono("No pude empezar a grabar con el micrófono.")
        except Exception:
            self._cerrar()
            raise
        self._grabando = True
        self._hilo = threading.Thread(target=self._recoger, daemon=True)
        self._hilo.start()

    def _preparar(self, bloque):
        bloque.dwFlags = 0
        bloque.dwBytesRecorded = 0
        self._winmm.waveInPrepareHeader(
            self._dispositivo, ctypes.byref(bloque),
            ctypes.sizeof(_BloqueAudio))
        self._winmm.waveInAddBuffer(
            self._dispositivo, ctypes.byref(bloque),
            ctypes.sizeof(_BloqueAudio))

    def _recoger(self):
        limite = time.time() + self.segundos_maximos
        while self._grabando and time.time() < limite:
            recogio = False
            for datos, bloque in self._bloques:
                if bloque.dwFlags & _WHDR_DONE:
                    if bloque.dwBytesRecorded:
                        self._partes.append(
                            datos.raw[:bloque.dwBytesRecorded])
                    self._winmm.waveInUnprepareHeader(
                        self._dispositivo, ctypes.byref(bloque),
                        ctypes.sizeof(_BloqueAudio))
                    if self._grabando:
                        self._preparar(bloque)
                    recogio = True
            if not recogio:
                time.sleep(0.05)
        if self._grabando and self.al_terminar:
            # Se cumplió el tiempo máximo: el chat detiene y transcribe.
            try:
                wx.CallAfter(self.al_terminar)
            except Exception:
                pass

    def _cerrar(self):
        if self._winmm and self._dispositivo:
            try:
                self._winmm.waveInReset(self._dispositivo)
            except Exception:
                pass
            for datos, bloque in self._bloques:
                try:
                    self._winmm.waveInUnprepareHeader(
                        self._dispositivo, ctypes.byref(bloque),
                        ctypes.sizeof(_BloqueAudio))
                except Exception:
                    pass
            try:
                self._winmm.waveInClose(self._dispositivo)
            except Exception:
                pass
        self._dispositivo = ctypes.c_void_p()
        self._bloques = []

    def detener(self):
        """Detiene y devuelve el audio como WAV en memoria, o None."""
        if not self._grabando:
            return None
        self._grabando = False
        try:
            self._winmm.waveInStop(self._dispositivo)
        except Exception:
            pass
        if self._hilo:
            self._hilo.join(timeout=2)
        for datos, bloque in self._bloques:
            if bloque.dwBytesRecorded:
                self._partes.append(datos.raw[:bloque.dwBytesRecorded])
                bloque.dwBytesRecorded = 0
        self._cerrar()
        pcm = b"".join(self._partes)
        self._partes = []
        if len(pcm) < 3200:  # menos de una décima de segundo
            return None
        encabezado = (
            b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt "
            + struct.pack("<IHHIIHH", 16, 1, 1, 16000, 32000, 2, 16)
            + b"data" + struct.pack("<I", len(pcm)))
        return encabezado + pcm

    def cancelar(self):
        if self._grabando:
            self._grabando = False
            try:
                self._winmm.waveInStop(self._dispositivo)
            except Exception:
                pass
            if self._hilo:
                self._hilo.join(timeout=2)
            self._cerrar()
            self._partes = []

def transcribir_audio(c, wav):
    """Manda el audio a Gemini y devuelve solo el texto transcrito."""
    cuerpo = {"contents": [{"role": "user", "parts": [
        {"inline_data": {"mime_type": "audio/wav",
                         "data": base64.b64encode(wav).decode("ascii")}},
        {"text": TEXTO_TRANSCRIPCION}]}],
        "generationConfig": {"maxOutputTokens": 1000, "temperature": 0}}
    datos = peticion("/models/%s:generateContent" % c["modelo"],
                     c["clave"], cuerpo, timeout=60)
    try:
        partes = datos["candidates"][0]["content"]["parts"]
        texto = "".join(p.get("text", "") for p in partes).strip()
    except Exception:
        raise RuntimeError(
            "No pude transcribir tu voz. Puede ser el modelo o el "
            "límite gratuito.")
    if not texto or texto.strip().upper() == "SIN_AUDIO":
        return ""
    return texto.strip().strip('"')

# ------------------------------------------------------------------ Gemini
def peticion(ruta, clave, cuerpo=None, timeout=120):
    req = urllib.request.Request(API_BASE + ruta,
        data=json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None,
        headers={"Content-Type":"application/json", "x-goog-api-key": clave},
        method="POST" if cuerpo is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError("Gemini respondió con error %s. %s" % (e.code, detalle))
    except Exception as e:
        raise RuntimeError("No pude conectar con Gemini. Revisa tu internet. (%s)" % e)

def marcar_modelo(nombre):
    n = nombre.lower()
    sirve = ("gemini" in n or "gemma" in n) and not any(
        x in n for x in ("embedding","tts","image","imagen","video","veo","audio","live","lyria","robotics"))
    gratis = any(x in n for x in ("flash","gemma")) and "pro" not in n
    marcas = []
    marcas.append("sirve para describir" if sirve else "no sirve para describir")
    marcas.append("gratuito" if gratis else "puede cobrar")
    return ", ".join(marcas)

def listar_modelos(clave):
    datos = peticion("/models?pageSize=1000", clave, timeout=30)
    salida = []
    for m in datos.get("models", []):
        metodos = m.get("supportedGenerationMethods") or m.get("supportedActions") or []
        if metodos and "generateContent" not in metodos: continue
        nombre = m.get("name","").replace("models/","")
        if nombre: salida.append(nombre)
    return sorted(salida)

def preguntar_gemini(c, mensajes, detalle, pedir_titulo=False):
    """mensajes: lista de diccionarios con rol, texto e imágenes."""
    nivel = detalle_valido(detalle)
    sistema = ("Eres Leo, un asistente que describe imágenes en español mexicano, "
               "claro y natural, para una persona ciega que usa NVDA. "
               "Observa la imagen con mucho cuidado y sé preciso: no "
               "inventes nada que no se vea; si algo no se distingue, "
               "dilo. Sin salirte de lo que se te pidió describir. La "
               "extensión y la cantidad de detalle de tu respuesta las "
               "manda el nivel elegido, y debes cumplirlo tal cual, sin "
               "imitar la extensión de respuestas anteriores de la "
               "conversación. "
               + REGLA_REFERENCIA_INTERNA + " "
               + PROMPT_DETALLE[nivel])
    if pedir_titulo:
        sistema += (" Empieza tu respuesta con una primera línea exacta: TÍTULO: "
                    "seguido de un título súper cortito de lo que se ve, máximo cinco palabras, "
                    "por ejemplo 'Mujer joven con vestido'. Después, en la siguiente línea, la descripción.")
    contenidos = []
    for m in mensajes:
        partes = []
        for nombre in m.get("imagenes", []):
            ruta = os.path.join(carpeta_datos(), "imagenes", nombre)
            try:
                with open(ruta, "rb") as f: datos = f.read()
            except Exception: continue
            mime = MIMES.get(os.path.splitext(nombre)[1].lower(), "image/png")
            partes.append({"inline_data": {"mime_type": mime,
                           "data": base64.b64encode(datos).decode("ascii")}})
        for token in m.get("imagenes_memoria", []):
            guardada = IMAGENES_MEMORIA.get(token)
            if not guardada: continue
            datos, mime = guardada
            partes.append({"inline_data": {"mime_type": mime,
                           "data": base64.b64encode(datos).decode("ascii")}})
        if m.get("texto"): partes.append({"text": m["texto"]})
        if partes:
            contenidos.append({"role": "model" if m["rol"] == "leo" else "user", "parts": partes})
    # Refuerzos al final de cada petición, sin guardarlos en el
    # historial ni mostrarlos en el chat: la referencia interna solo
    # si hay imagen, y el nivel elegido siempre, para que mande
    # sobre la extensión de las respuestas anteriores.
    refuerzos = []
    if any(m.get("imagenes") or m.get("imagenes_memoria") for m in mensajes):
        refuerzos.append(RECORDATORIO_REFERENCIA_INTERNA)
    refuerzos.append(RECORDATORIO_DETALLE[nivel])
    if contenidos and contenidos[-1].get("role") == "user":
        for texto_refuerzo in refuerzos:
            contenidos[-1]["parts"].append({"text": texto_refuerzo})
    else:
        contenidos.append({"role": "user",
                           "parts": [{"text": t} for t in refuerzos]})
    cuerpo = {"systemInstruction": {"parts": [{"text": sistema}]},
              "contents": contenidos,
              # Techo de salida según el nivel: Corto queda breve,
              # Normal no alcanza a Detallado y Detallado tiene
              # espacio de sobra para no cortarse. Temperatura baja
              # para precisión.
              "generationConfig": {"maxOutputTokens": TOKENS_DETALLE[nivel],
                                   "temperature": 0.4}}
    datos = peticion("/models/%s:generateContent" % c["modelo"], c["clave"], cuerpo)
    try:
        partes = datos["candidates"][0]["content"]["parts"]
        texto = "".join(p.get("text","") for p in partes).strip()
    except Exception:
        raise RuntimeError("Gemini no devolvió una descripción. Puede ser el modelo o el límite gratuito.")
    if not texto: raise RuntimeError("Gemini devolvió una respuesta vacía.")
    return texto

def separar_titulo(texto):
    lineas = texto.splitlines()
    if lineas and lineas[0].strip().upper().startswith(("TÍTULO:", "TITULO:")):
        titulo = lineas[0].split(":",1)[1].strip().strip('"')[:60] or "Imagen"
        resto = "\n".join(lineas[1:]).strip()
        return titulo, resto or texto
    return "Imagen", texto

def fecha_hora(iso):
    try:
        f = datetime.fromisoformat(iso)
        return f.strftime("%d/%m/%Y, %I:%M %p").replace("AM","de la mañana").replace("PM","de la tarde")
    except Exception:
        return iso

# Estado de adjuntar: {'chat': entrada, 'dialogo': ChatDialog, 'modo': 'pantalla'|'enfocado'}
PENDIENTE = {"chat": None, "dialogo": None, "modo": None}

# ------------------------------------------------------------------ interfaz
if wx:
    def selector_solo_opcion(control, al_cambiar):
        """Mueve un selector cerrado sin que NVDA repita la opción.

        Con el manejo normal de Windows, al cambiar un wx.Choice cerrado
        con las flechas NVDA anuncia primero la etiqueta con el valor
        («Tipo de descripción por defecto, Detallado») y después repite
        el valor («Detallado»). Aquí las flechas cambian la selección
        directamente, sin disparar ese doble anuncio, y se anuncia una
        sola vez la opción elegida: Corto, Normal o Detallado. La
        etiqueta sigue ahí y NVDA la lee al llegar al selector con Tab.
        """
        estado = {"temporizador": None}

        def anunciar(texto):
            if estado["temporizador"] is not None:
                estado["temporizador"].Stop()
            # Una espera brevísima: si Windows alcanzara a anunciar el
            # cambio por su cuenta, este anuncio lo sustituye en vez de
            # sumarse como repetición.
            estado["temporizador"] = wx.CallLater(60, decir, texto)

        def al_tecla(e):
            if e.AltDown() or e.ControlDown() or e.ShiftDown():
                # Alt más flecha abre la lista desplegable como siempre.
                e.Skip()
                return
            codigo = e.GetKeyCode()
            actual = control.GetSelection()
            total = control.GetCount()
            if actual < 0 or total == 0:
                e.Skip()
                return
            destino = None
            if codigo == wx.WXK_DOWN:
                destino = min(actual + 1, total - 1)
            elif codigo == wx.WXK_UP:
                destino = max(actual - 1, 0)
            elif codigo in (wx.WXK_LEFT, wx.WXK_RIGHT):
                # Lista normal: solo se mueve con flecha arriba y
                # flecha abajo. Izquierda y derecha no hacen nada.
                return
            elif codigo in (wx.WXK_HOME, wx.WXK_PAGEUP):
                destino = 0
            elif codigo in (wx.WXK_END, wx.WXK_PAGEDOWN):
                destino = total - 1
            elif 32 < codigo < 127:
                letra = chr(codigo).lower()
                for paso in range(1, total + 1):
                    i = (actual + paso) % total
                    if control.GetString(i).lower().startswith(letra):
                        destino = i
                        break
            if destino is None:
                e.Skip()
                return
            if destino == actual:
                # Tope de la lista: ya está en la primera o en la
                # última opción, así que no se mueve ni se repite
                # el anuncio.
                return
            control.SetSelection(destino)
            al_cambiar()
            anunciar(control.GetString(destino))

        control.Bind(wx.EVT_KEY_DOWN, al_tecla)

    class ChatDialog(wx.Dialog):
        def __init__(self, padre, entrada):
            super().__init__(padre, title="Leo Descriptor: " + entrada["titulo"],
                             size=(720, 560), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
            self.entrada = entrada
            self.cerrado = False
            self.esperando_respuesta = 0
            panel = wx.Panel(self); s = wx.BoxSizer(wx.VERTICAL)
            s.Add(wx.StaticText(panel, label="Conversación con Leo"), 0, wx.ALL, 6)
            self.lista = wx.ListBox(panel, style=wx.LB_SINGLE)
            s.Add(self.lista, 1, wx.EXPAND | wx.ALL, 6)
            s.Add(wx.StaticText(panel, label="Pregunta sobre la imagen"), 0, wx.ALL, 6)
            self.pregunta = wx.TextCtrl(panel, style=wx.TE_PROCESS_ENTER)
            s.Add(self.pregunta, 0, wx.EXPAND | wx.ALL, 6)
            fila = wx.BoxSizer(wx.HORIZONTAL)
            self.btn_enviar = wx.Button(panel, label="Enviar pregunta (Control+T)")
            self.btn_voz = wx.Button(panel, label="Preguntar por voz (Control+R)")
            self.btn_adjuntar = wx.Button(panel, label="Adjuntar imagen (Control+B)")
            fila.Add(self.btn_enviar, 0, wx.ALL, 6)
            fila.Add(self.btn_voz, 0, wx.ALL, 6)
            fila.Add(self.btn_adjuntar, 0, wx.ALL, 6)
            self.grabadora = None
            self.escuchando = False
            self.transcribiendo = False
            s.Add(fila, 0)
            s.Add(wx.StaticText(panel, label="Respuestas"), 0, wx.ALL, 6)
            self.detalle = wx.Choice(panel, choices=["Corto", "Normal", "Detallado"])
            self.detalle.SetSelection(DETALLES.index(detalle_valido(entrada.get("detalle"))))
            s.Add(self.detalle, 0, wx.ALL, 6)
            self.btn_cerrar = wx.Button(panel, wx.ID_CLOSE, "Cerrar")
            s.Add(self.btn_cerrar, 0, wx.ALL, 6)
            panel.SetSizer(s)
            self.btn_enviar.Bind(wx.EVT_BUTTON, self.al_enviar)
            self.pregunta.Bind(wx.EVT_TEXT_ENTER, self.al_enviar)
            self.btn_voz.Bind(wx.EVT_BUTTON, self.al_voz)
            self.btn_adjuntar.Bind(wx.EVT_BUTTON, self.al_adjuntar)
            self.btn_cerrar.Bind(wx.EVT_BUTTON, lambda e: self.Close())
            self.Bind(wx.EVT_CLOSE, self.al_cerrar)
            self.Bind(wx.EVT_CHAR_HOOK, self.al_atajo)
            self.detalle.Bind(wx.EVT_CHOICE, self.al_detalle)
            selector_solo_opcion(self.detalle, self.al_detalle)
            self.refrescar()

        def al_atajo(self, e):
            # Atajos dentro del chat, desde cualquier control:
            # Control+R preguntar por voz (o terminar y enviar),
            # Control+Shift+R cancelar la grabación sin enviar nada,
            # Control+B adjuntar imagen y Control+T enviar la pregunta.
            if e.ControlDown() and e.ShiftDown() and not e.AltDown():
                if e.GetKeyCode() in (ord("R"), ord("r")):
                    self.cancelar_voz()
                    return
                e.Skip()
                return
            if e.ControlDown() and not e.AltDown() and not e.ShiftDown():
                codigo = e.GetKeyCode()
                if codigo in (ord("R"), ord("r")):
                    self.al_voz(e)
                    return
                if codigo in (ord("B"), ord("b")):
                    self.al_adjuntar(e)
                    return
                if codigo in (ord("T"), ord("t")):
                    self.al_enviar(e)
                    return
            e.Skip()

        def al_cerrar(self, e):
            self.cerrado = True
            if self.grabadora is not None:
                try: self.grabadora.cancelar()
                except Exception: pass
                self.grabadora = None
            self.escuchando = False
            if PENDIENTE.get("dialogo") is self:
                PENDIENTE.update({"chat": None, "dialogo": None, "modo": None})
            if not self.esperando_respuesta:
                # La fotografía de la cámara solo vive en memoria
                # mientras el chat está abierto.
                borrar_imagenes_memoria(self.entrada)
            self.Destroy()

        def refrescar(self, anunciar=None):
            self.lista.Clear()
            for m in mensajes_visibles(self.entrada):
                quien = "Leo" if m["rol"] == "leo" else "Tú"
                self.lista.Append("%s: %s" % (quien, m["texto"]))
            if self.lista.GetCount():
                self.lista.SetSelection(self.lista.GetCount()-1)
            if anunciar: decir(anunciar)

        def guardar(self):
            h = historial()
            for i, e in enumerate(h):
                if e["id"] == self.entrada["id"]: h[i] = self.entrada; break
            else: h.append(self.entrada)
            guardar_historial(h)

        def al_detalle(self, e=None):
            seleccion = self.detalle.GetSelection()
            if not 0 <= seleccion < len(DETALLES):
                return
            # Solo esta conversación: no toca el tipo por defecto de
            # la configuración ni las demás conversaciones.
            self.entrada["detalle"] = DETALLES[seleccion]
            # Sin anuncio aquí: con las flechas anuncia una sola vez
            # selector_solo_opcion, y desde la lista desplegable
            # anuncia NVDA. Solo se guarda la elección.
            self.guardar()

        def al_enviar(self, e):
            texto = self.pregunta.GetValue().strip()
            if not texto:
                decir("Escribe tu pregunta primero.")
                return
            self.pregunta.Clear()
            self.enviar_texto(texto)

        def enviar_texto(self, texto):
            self.entrada["mensajes"].append({"rol":"usuario","texto":texto,"imagenes":[]})
            self.guardar(); self.refrescar()
            pedir_respuesta(self.entrada, self)

        def al_voz(self, e):
            if self.transcribiendo:
                decir("Espera, estoy transcribiendo tu voz.")
                return
            if self.escuchando:
                self._terminar_voz()
                return
            c = config()
            if not c["clave"]:
                decir("Pon tu clave de Google en la configuración: "
                      "NVDA más Control más Shift más A.")
                return
            self.escuchando = True
            self.btn_voz.SetLabel("Terminar y enviar (Control+R)")
            reproducir_sonido("inicio.wav")
            decir("Escuchando. Pulsa Control más R para enviar.")
            # Una espera breve para que el anuncio no quede grabado.
            wx.CallLater(900, self._empezar_voz)

        def _empezar_voz(self):
            if not self.escuchando or self.cerrado:
                return
            grabadora = GrabadoraVoz()
            grabadora.al_terminar = self._terminar_voz
            try:
                grabadora.iniciar()
            except Exception as ex:
                self.escuchando = False
                self.btn_voz.SetLabel("Preguntar por voz (Control+R)")
                decir(str(ex))
                return
            self.grabadora = grabadora

        def cancelar_voz(self):
            if self.transcribiendo:
                decir("Espera, estoy transcribiendo tu voz.")
                return
            if not self.escuchando:
                decir("No estás grabando.")
                return
            self.escuchando = False
            self.btn_voz.SetLabel("Preguntar por voz (Control+R)")
            grabadora, self.grabadora = self.grabadora, None
            if grabadora is not None:
                try: grabadora.cancelar()
                except Exception: pass
            reproducir_sonido("cancelar.wav")
            decir("Grabación cancelada.")

        def _terminar_voz(self):
            if not self.escuchando:
                return
            self.escuchando = False
            reproducir_sonido("terminar.wav")
            self.btn_voz.SetLabel("Preguntar por voz (Control+R)")
            grabadora, self.grabadora = self.grabadora, None
            if grabadora is None:
                decir("No grabé nada. Inténtalo otra vez.")
                return
            wav = None
            try:
                wav = grabadora.detener()
            except Exception:
                log.exception("Leo Descriptor: micrófono")
            if not wav:
                decir("No te escuché. Inténtalo otra vez.")
                return
            self.transcribiendo = True
            decir("Transcribiendo tu voz.")
            c = config()
            def trabajo():
                try:
                    texto = transcribir_audio(c, wav)
                except Exception as ex:
                    def fallo():
                        self.transcribiendo = False
                        if not self.cerrado:
                            decir(str(ex))
                    wx.CallAfter(fallo)
                    return
                def listo():
                    self.transcribiendo = False
                    if self.cerrado:
                        return
                    if not texto:
                        decir("No entendí lo que dijiste. Inténtalo otra vez.")
                        return
                    self.enviar_texto(texto)
                    decir("Pregunta enviada: %s" % texto)
                wx.CallAfter(listo)
            threading.Thread(target=trabajo, daemon=True).start()

        def al_adjuntar(self, e):
            dlg = wx.Dialog(self, title="Adjuntar imagen", size=(420, 260))
            p = wx.Panel(dlg); s = wx.BoxSizer(wx.VERTICAL)
            botones = [("Describir pantalla completa","pantalla"),
                       ("Describir imagen enfocada","enfocado"),
                       ("Cargar una imagen de la biblioteca","biblioteca"),
                       ("Tomar una fotografía con la cámara","camara"),
                       ("Leer un documento o billete con la cámara","documento")]
            primero = None
            for etiqueta, modo in botones:
                b = wx.Button(p, label=etiqueta)
                if primero is None: primero = b
                b.Bind(wx.EVT_BUTTON, lambda ev, m=modo: (dlg.EndModal(wx.ID_OK), diferir(self.adjuntar_modo, m)))
                s.Add(b, 0, wx.EXPAND | wx.ALL, 8)
            p.SetSizer(s)
            def al_escape(ev):
                if ev.GetKeyCode() == wx.WXK_ESCAPE:
                    dlg.EndModal(wx.ID_CANCEL)
                    return
                ev.Skip()
            dlg.Bind(wx.EVT_CHAR_HOOK, al_escape)
            try: mostrar_modal(dlg, primero)
            finally: dlg.Destroy()

        def adjuntar_modo(self, modo):
            if modo == "camara":
                fotografiar_y_describir(self.entrada, self)
                return
            if modo == "documento":
                fotografiar_y_describir(self.entrada, self,
                                        texto=TEXTO_DOCUMENTO,
                                        documento=True)
                return
            if modo == "biblioteca":
                ruta = elegir_imagen(self)
                if ruta: adjuntar_archivo(self.entrada, ruta, self)
                return
            PENDIENTE.update({"chat": self.entrada, "dialogo": self, "modo": modo})
            self.Iconize(True)
            decir("Enfócate donde quieras y presiona NVDA más Control más Shift más E para mandar la imagen al chat.")

    class ConfigDialog(wx.Dialog):
        def __init__(self, padre):
            super().__init__(padre, title="Leo Descriptor: configuración", size=(640, 560),
                             style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
            self.c = config()
            p = wx.Panel(self); s = wx.BoxSizer(wx.VERTICAL)
            s.Add(wx.StaticText(p, label="Clave de Google AI Studio"), 0, wx.ALL, 6)
            self.clave = wx.TextCtrl(p, value=self.c["clave"], style=wx.TE_PASSWORD)
            s.Add(self.clave, 0, wx.EXPAND | wx.ALL, 6)
            self.copiar = wx.CheckBox(p, label="Copiar la descripción al portapapeles automáticamente")
            self.copiar.SetValue(bool(self.c["copiar"])); s.Add(self.copiar, 0, wx.ALL, 6)
            s.Add(wx.StaticText(p, label="Tipo de descripción por defecto (ajustable en cada chat)"),
                  0, wx.ALL, 6)
            self.detalle_defecto = wx.Choice(p, choices=["Corto", "Normal", "Detallado"])
            self.detalle_defecto.SetSelection(DETALLES.index(detalle_valido(self.c.get("detalle"))))
            s.Add(self.detalle_defecto, 0, wx.ALL, 6)
            s.Add(wx.StaticText(p, label="Cámara para fotografías"), 0, wx.ALL, 6)
            self.camaras = []
            self.camara = wx.Choice(p, choices=["Automática (recomendada)"])
            self.camara.SetSelection(0); s.Add(self.camara, 0, wx.EXPAND | wx.ALL, 6)
            s.Add(wx.StaticText(p, label="Modelo de Gemini"), 0, wx.ALL, 6)
            self.modelos = [self.c["modelo"]]
            self.choice = wx.Choice(p, choices=["%s (%s)" % (self.c["modelo"], marcar_modelo(self.c["modelo"]))])
            self.choice.SetSelection(0); s.Add(self.choice, 0, wx.EXPAND | wx.ALL, 6)
            fila = wx.BoxSizer(wx.HORIZONTAL)
            self.btn_cargar = wx.Button(p, label="Cargar modelos disponibles")
            self.btn_probar = wx.Button(p, label="Probar modelo")
            fila.Add(self.btn_cargar,0,wx.ALL,6); fila.Add(self.btn_probar,0,wx.ALL,6); s.Add(fila,0)
            self.btn_historial = wx.Button(p, label="Ver historial de conversaciones")
            s.Add(self.btn_historial, 0, wx.ALL, 6)
            fila2 = wx.BoxSizer(wx.HORIZONTAL)
            self.btn_guardar = wx.Button(p, wx.ID_OK, "Guardar")
            self.btn_cancelar = wx.Button(p, wx.ID_CANCEL, "Cancelar")
            fila2.Add(self.btn_guardar,0,wx.ALL,6); fila2.Add(self.btn_cancelar,0,wx.ALL,6); s.Add(fila2,0)
            p.SetSizer(s)
            self.btn_cargar.Bind(wx.EVT_BUTTON, self.al_cargar)
            self.btn_probar.Bind(wx.EVT_BUTTON, self.al_probar)
            self.btn_historial.Bind(wx.EVT_BUTTON, self.al_historial)
            self.btn_guardar.Bind(wx.EVT_BUTTON, self.al_guardar)
            self.btn_cancelar.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CANCEL))
            self.detalle_defecto.Bind(wx.EVT_CHOICE, self.al_detalle_defecto)
            selector_solo_opcion(self.detalle_defecto, lambda: None)
            self.camara.Bind(wx.EVT_CHOICE, self.al_camara)
            selector_solo_opcion(self.camara, lambda: None)
            self._cargar_camaras()

        def al_detalle_defecto(self, e):
            # Sin anuncio aquí: con las flechas anuncia una sola vez
            # selector_solo_opcion, y desde la lista desplegable
            # anuncia NVDA. El valor se lee al guardar.
            pass

        def al_camara(self, e):
            pass

        def _cargar_camaras(self):
            def trabajo():
                lista = listar_camaras()
                def listo():
                    try:
                        self.camaras = lista
                        etiquetas = ["Automática (recomendada)"]
                        for camara in lista:
                            etiqueta = camara["nombre"]
                            if camara.get("virtual"):
                                etiqueta += " (virtual)"
                            etiquetas.append(etiqueta)
                        self.camara.Set(etiquetas)
                        elegida = str(self.c.get("camara") or "")
                        seleccion = 0
                        for i, camara in enumerate(lista):
                            if elegida and elegida in (camara["enlace"],
                                                       camara["nombre"]):
                                seleccion = i + 1
                                break
                        self.camara.SetSelection(seleccion)
                    except Exception:
                        pass
                wx.CallAfter(listo)
            threading.Thread(target=trabajo, daemon=True).start()

        def camara_elegida(self):
            i = self.camara.GetSelection()
            if 1 <= i <= len(self.camaras):
                camara = self.camaras[i - 1]
                return camara["enlace"] or camara["nombre"]
            return str(self.c.get("camara") or "") if not self.camaras else ""

        def modelo_elegido(self):
            i = self.choice.GetSelection()
            return self.modelos[i] if 0 <= i < len(self.modelos) else self.c["modelo"]

        def al_cargar(self, e):
            clave = self.clave.GetValue().strip()
            if not clave: decir("Primero pon tu clave de Google."); return
            decir("Cargando modelos de Gemini.")
            def trabajo():
                try: lista = listar_modelos(clave)
                except Exception as ex: wx.CallAfter(decir, str(ex)); return
                def listo():
                    actual = self.modelo_elegido()
                    self.modelos = lista or [actual]
                    self.choice.Set(["%s (%s)" % (m, marcar_modelo(m)) for m in self.modelos])
                    self.choice.SetSelection(self.modelos.index(actual) if actual in self.modelos else 0)
                    decir("Se cargaron %d modelos. Elige el que quieras." % len(self.modelos))
                wx.CallAfter(listo)
            threading.Thread(target=trabajo, daemon=True).start()

        def al_probar(self, e):
            clave = self.clave.GetValue().strip(); modelo = self.modelo_elegido()
            if not clave: decir("Primero pon tu clave de Google."); return
            decir("Probando el modelo %s." % modelo)
            def trabajo():
                try:
                    c = dict(self.c, clave=clave, modelo=modelo)
                    r = preguntar_gemini(c, [{"rol":"usuario","texto":"Responde solo: listo.","imagenes":[]}], "corto")
                    wx.CallAfter(decir, "El modelo %s respondió: %s" % (modelo, r[:80]))
                except Exception as ex: wx.CallAfter(decir, str(ex))
            threading.Thread(target=trabajo, daemon=True).start()

        def al_historial(self, e):
            self.guardar_silencioso()
            dlg = HistorialDialog(self)
            try:
                mostrar_modal(dlg, dlg.lista)
                # La elección se recoge antes de destruir el diálogo:
                # después de Destroy, el objeto de wx ya no es válido
                # y la conversación elegida puede perderse.
                entrada = dlg.chat_pendiente
            finally: dlg.Destroy()
            # Si eligió un chat, hay que cerrar también la
            # configuración modal antes de abrirlo: un chat no
            # modal abierto bajo un diálogo modal queda deshabilitado
            # y NVDA no lo lee, como trabado.
            if entrada is not None:
                self.EndModal(wx.ID_OK)
                diferir(abrir_chat, entrada)

        def guardar_silencioso(self):
            self.c.update({"clave": self.clave.GetValue().strip(),
                           "copiar": self.copiar.GetValue(), "modelo": self.modelo_elegido(),
                           "camara": self.camara_elegida(),
                           "detalle": DETALLES[self.detalle_defecto.GetSelection()]})
            guardar_config(self.c)

        def al_guardar(self, e):
            self.guardar_silencioso(); decir("Configuración guardada."); self.EndModal(wx.ID_OK)

    class HistorialDialog(wx.Dialog):
        def __init__(self, padre):
            super().__init__(padre, title="Historial de conversaciones", size=(680, 560),
                             style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
            p = wx.Panel(self); s = wx.BoxSizer(wx.VERTICAL)
            s.Add(wx.StaticText(p, label="Buscar en el historial"), 0, wx.ALL, 6)
            self.buscar = wx.TextCtrl(p); s.Add(self.buscar, 0, wx.EXPAND | wx.ALL, 6)
            s.Add(wx.StaticText(p, label="Conversaciones"), 0, wx.ALL, 6)
            self.lista = wx.ListBox(p); s.Add(self.lista, 1, wx.EXPAND | wx.ALL, 6)
            self.btn_vaciar = wx.Button(p, label="Vaciar historial")
            s.Add(self.btn_vaciar, 0, wx.ALL, 6)
            self.btn_volver = wx.Button(p, wx.ID_CANCEL, "Volver")
            s.Add(self.btn_volver, 0, wx.ALL, 6)
            p.SetSizer(s)
            self.buscar.Bind(wx.EVT_TEXT, lambda e: self.refrescar())
            self.lista.Bind(wx.EVT_LISTBOX_DCLICK, lambda e: self.abrir())
            self.lista.Bind(wx.EVT_KEY_DOWN, self.al_tecla)
            # En un diálogo modal de Windows, Enter lo intercepta el
            # propio diálogo para buscar el botón predeterminado y
            # puede no llegar nunca como EVT_KEY_DOWN a la lista.
            # EVT_CHAR_HOOK se procesa antes que esa navegación, así
            # que aquí sí se recibe Enter y se abre la conversación.
            self.Bind(wx.EVT_CHAR_HOOK, self.al_tecla_global)
            self.lista.Bind(wx.EVT_CONTEXT_MENU, lambda e: self.menu())
            self.btn_vaciar.Bind(wx.EVT_BUTTON, self.al_vaciar)
            self.btn_volver.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CANCEL))
            self.chat_pendiente = None
            self._abriendo = False
            self.refrescar()

        def visibles(self):
            q = self.buscar.GetValue().strip().lower()
            h = sorted(historial(), key=lambda e: e.get("creado",""), reverse=True)
            return [e for e in h if not q or q in e["titulo"].lower()]

        def refrescar(self):
            self.entradas = self.visibles(); self.lista.Clear()
            for e in self.entradas:
                self.lista.Append("%s. %s" % (e["titulo"], fecha_hora(e["creado"])))
            if self.lista.GetCount(): self.lista.SetSelection(0)

        def elegida(self):
            i = self.lista.GetSelection()
            return self.entradas[i] if 0 <= i < len(self.entradas) else None

        def al_tecla(self, e):
            if e.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER): self.abrir()
            elif e.GetKeyCode() == wx.WXK_F10 and e.ShiftDown(): self.menu()
            elif e.GetKeyCode() == wx.WXK_MENU: self.menu()
            else: e.Skip()

        def al_tecla_global(self, e):
            # Solo cuando el foco está en la lista: Enter en el cuadro
            # de búsqueda o en un botón sigue haciendo lo suyo.
            if (e.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)
                    and wx.Window.FindFocus() is self.lista):
                self.abrir()
                return
            e.Skip()

        def menu(self):
            if not self.elegida(): return
            m = wx.Menu()
            i1 = m.Append(wx.ID_ANY, "Eliminar historial")
            i2 = m.Append(wx.ID_ANY, "Renombrar historial")
            self.Bind(wx.EVT_MENU, lambda e: self.eliminar(), i1)
            self.Bind(wx.EVT_MENU, lambda e: self.renombrar(), i2)
            self.lista.PopupMenu(m); m.Destroy()

        def abrir(self):
            if self._abriendo: return
            entrada = self.elegida()
            if not entrada:
                decir("No hay ninguna conversación elegida.")
                return
            self._abriendo = True
            # No abrir el chat aquí: este historial es modal y el
            # chat quedaría deshabilitado debajo. Se cierra el
            # historial (y la configuración) y el chat se abre ya
            # sin ningún modal encima.
            self.chat_pendiente = entrada
            self.EndModal(wx.ID_OK)

        def eliminar(self):
            entrada = self.elegida()
            if not entrada: return
            guardar_historial([e for e in historial() if e["id"] != entrada["id"]])
            decir("Historial eliminado: " + entrada["titulo"]); self.refrescar()

        def renombrar(self):
            entrada = self.elegida()
            if not entrada: return
            dlg = wx.TextEntryDialog(self, "Nuevo nombre. La fecha y hora no cambian.",
                                     "Renombrar historial", entrada["titulo"])
            if mostrar_modal(dlg) == wx.ID_OK and dlg.GetValue().strip():
                h = historial()
                for e in h:
                    if e["id"] == entrada["id"]: e["titulo"] = dlg.GetValue().strip()
                guardar_historial(h); decir("Historial renombrado.")
            dlg.Destroy(); self.refrescar()

        def al_vaciar(self, e):
            dlg = wx.MessageDialog(self, "¿Seguro que quieres vaciar todo el historial?",
                                   "Vaciar historial", wx.YES_NO | wx.ICON_QUESTION)
            try: respuesta = mostrar_modal(dlg)
            finally: dlg.Destroy()
            if respuesta == wx.ID_YES:
                guardar_historial([]); decir("Historial vaciado."); self.refrescar()

def elegir_imagen(padre):
    if padre is None: padre = ventana_principal()
    dlg = wx.FileDialog(padre, "Cargar una imagen de la biblioteca",
        wildcard="Imágenes (*.png;*.jpg;*.jpeg;*.webp;*.gif;*.bmp)|*.png;*.jpg;*.jpeg;*.webp;*.gif;*.bmp|Todos los archivos (*.*)|*.*",
        style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST)
    try:
        ruta = dlg.GetPath() if mostrar_modal(dlg) == wx.ID_OK else None
    finally:
        dlg.Destroy()
    return ruta

def abrir_chat(entrada, padre=None):
    dlg = ChatDialog(padre, entrada)
    try: dlg.CentreOnScreen()
    except Exception: pass
    dlg.Show(); dlg.Raise(); dlg.lista.SetFocus()
    decir("Chat con Leo: " + entrada["titulo"])
    return dlg

def pedir_respuesta(entrada, dialogo=None, pedir_titulo=False):
    c = config()
    if not c["clave"]:
        decir("Pon tu clave de Google en la configuración: NVDA más Control más Shift más A.")
        return
    decir("Leo está describiendo la imagen.")
    # El nivel de esta conversación se fija al pedir la respuesta:
    # es el elegido en este chat, que al nacer el chat vino del tipo
    # por defecto de la configuración. Cambiarlo en el chat solo
    # afecta a esta conversación, nunca a las demás ni al defecto.
    nivel = detalle_valido(entrada.get("detalle"))
    entrada["detalle"] = nivel
    if dialogo is not None:
        dialogo.esperando_respuesta = getattr(dialogo, "esperando_respuesta", 0) + 1
    def terminar():
        if dialogo is not None:
            dialogo.esperando_respuesta = max(
                0, getattr(dialogo, "esperando_respuesta", 1) - 1)
            if getattr(dialogo, "cerrado", False) and not dialogo.esperando_respuesta:
                borrar_imagenes_memoria(entrada)
    def trabajo():
        try:
            texto = preguntar_gemini(c, entrada["mensajes"], nivel, pedir_titulo)
        except Exception as ex:
            def fallo():
                terminar(); decir(str(ex))
            wx.CallAfter(fallo); return
        def listo():
            titulo, respuesta = separar_titulo(texto) if pedir_titulo else (None, texto)
            if titulo and entrada.get("titulo") in ("Nueva imagen", "Imagen"):
                entrada["titulo"] = titulo
                if dialogo: dialogo.SetTitle("Leo Descriptor: " + titulo)
            entrada["mensajes"].append({"rol":"leo","texto":respuesta,"imagenes":[]})
            h = historial()
            for i, e in enumerate(h):
                if e["id"] == entrada["id"]: h[i] = entrada; break
            else: h.append(entrada)
            guardar_historial(h)
            if c.get("copiar") and api:
                try: api.copyToClip(respuesta)
                except Exception: pass
            if dialogo and not getattr(dialogo, "cerrado", False):
                dialogo.refrescar("Leo: " + respuesta)
            else: decir("Leo: " + respuesta)
            terminar()
        wx.CallAfter(listo)
    threading.Thread(target=trabajo, daemon=True).start()

def nueva_entrada(datos, mime, texto):
    nombre = guardar_imagen(datos, mime)
    entrada = {"id": uuid.uuid4().hex, "titulo": "Nueva imagen",
               "creado": datetime.now().isoformat(timespec="seconds"),
               "detalle": config().get("detalle","normal"),
               "mensajes": [{"rol":"usuario","texto":texto,"imagenes":[nombre],"oculto":True}]}
    h = historial(); h.append(entrada); guardar_historial(h)
    return entrada

def describir_nuevo(datos, mime, texto):
    entrada = nueva_entrada(datos, mime, texto)
    dlg = abrir_chat(entrada)
    pedir_respuesta(entrada, dlg, pedir_titulo=True)

def adjuntar_archivo(entrada, ruta, dialogo):
    try: datos, mime = leer_imagen(ruta)
    except Exception as ex: decir(str(ex)); return
    nombre = guardar_imagen(datos, mime)
    entrada["mensajes"].append({"rol":"usuario","texto":"Describe esta imagen que acabo de adjuntarte.","imagenes":[nombre],"oculto":True})
    dialogo.guardar(); dialogo.refrescar()
    pedir_respuesta(entrada, dialogo)

# ------------------------------------------------------------------ plugin
if globalPluginHandler:
    class GlobalPlugin(globalPluginHandler.GlobalPlugin):
        def __init__(self):
            super().__init__()
            self._config_abierta = False

        def terminate(self):
            PENDIENTE.update({"chat": None, "dialogo": None, "modo": None})
            IMAGENES_MEMORIA.clear()
            try: super().terminate()
            except Exception: pass

        def _con_clave(self):
            if config()["clave"]: return True
            decir("Primero pon tu clave gratuita de Google en la configuración.")
            self.script_configuracion(None); return False

        # Ningún script abre diálogos ni captura directamente: el
        # script solo anuncia y difiere con wx.CallAfter, para que
        # termine antes de que se abra cualquier ventana. Abrir el
        # modal dentro del script puede trabar a NVDA.
        @_script(description="Leo describe toda la pantalla",
                 gesture="kb:NVDA+control+shift+x")
        def script_pantalla(self, gesture):
            if not self._con_clave(): return
            decir("Capturando pantalla.")
            diferir(self._describir_pantalla)

        def _describir_pantalla(self):
            try: datos, mime = capturar_pantalla()
            except Exception as ex:
                log.exception("Leo Descriptor: captura de pantalla")
                decir("No pude capturar la pantalla. %s" % ex); return
            describir_nuevo(datos, mime, "Describe toda mi pantalla.")

        @_script(description="Leo describe la imagen o zona enfocada",
                 gesture="kb:NVDA+control+shift+c")
        def script_enfocado(self, gesture):
            if not self._con_clave(): return
            # La posición se congela en este instante, antes de
            # anunciar nada: si la persona se mueve con las flechas
            # mientras se captura, Leo describe donde estaba al
            # pulsar el comando, no donde terminó.
            try: zona = _zona_enfocada()
            except Exception: zona = None
            decir("Capturando lo enfocado.")
            diferir(self._describir_enfocado, zona)

        def _describir_enfocado(self, zona=None):
            try: datos, mime, texto = capturar_enfocado(zona)
            except Exception as ex:
                log.exception("Leo Descriptor: captura de lo enfocado")
                decir("No pude capturar lo enfocado. %s" % ex); return
            describir_nuevo(datos, mime, texto)

        @_script(description="Leo describe una imagen de la biblioteca",
                 gesture="kb:NVDA+control+shift+v")
        def script_biblioteca(self, gesture):
            if not self._con_clave(): return
            decir("Abriendo tu biblioteca.")
            diferir(self._describir_biblioteca)

        def _describir_biblioteca(self):
            try:
                ruta = elegir_imagen(None)
                if not ruta:
                    decir("No elegiste ninguna imagen."); return
                datos, mime = leer_imagen(ruta)
            except Exception as ex:
                log.exception("Leo Descriptor: cargar de la biblioteca")
                decir(str(ex)); return
            describir_nuevo(datos, mime, "Describe esta imagen de mi biblioteca.")

        @_script(description="Leo toma una fotografía con la cámara y la describe",
                 gesture="kb:NVDA+control+shift+b")
        def script_camara(self, gesture):
            if not self._con_clave(): return
            diferir(fotografiar_y_describir)

        @_script(description="Leo lee un documento, hoja, billete o recibo con la cámara",
                 gesture="kb:NVDA+control+shift+s")
        def script_documento(self, gesture):
            if not self._con_clave(): return
            diferir(fotografiar_y_describir, None, None,
                    TEXTO_DOCUMENTO, True)

        @_script(description="Abrir la configuración de Leo Descriptor",
                 gesture="kb:NVDA+control+shift+a")
        def script_configuracion(self, gesture):
            if self._config_abierta:
                decir("La configuración ya está abierta. Búscala con Alt más Tabulador.")
                return
            decir("Abriendo configuración.")
            diferir(self._abrir_configuracion)

        def _abrir_configuracion(self):
            if self._config_abierta: return
            self._config_abierta = True
            dlg = None
            try:
                dlg = ConfigDialog(ventana_principal())
                mostrar_modal(dlg, dlg.clave)
            except Exception as ex:
                log.exception("Leo Descriptor: configuración")
                decir("No pude abrir la configuración. %s" % ex)
            finally:
                self._config_abierta = False
                if dlg is not None:
                    try: dlg.Destroy()
                    except Exception: pass

        @_script(description="Mandar la imagen enfocada o la pantalla al chat de Leo que está esperando",
                 gesture="kb:NVDA+control+shift+e")
        def script_adjuntar(self, gesture):
            if not PENDIENTE["chat"] or not PENDIENTE["dialogo"]:
                return  # sin chat esperando, no responde
            zona = None
            if PENDIENTE["modo"] == "enfocado":
                try: zona = _zona_enfocada()
                except Exception: zona = None
            diferir(self._adjuntar_pendiente, zona)

        def _adjuntar_pendiente(self, zona=None):
            if not PENDIENTE["chat"] or not PENDIENTE["dialogo"]:
                return
            entrada, dialogo, modo = PENDIENTE["chat"], PENDIENTE["dialogo"], PENDIENTE["modo"]
            PENDIENTE.update({"chat": None, "dialogo": None, "modo": None})
            texto = "Describe toda mi pantalla."
            try:
                if modo == "pantalla":
                    datos, mime = capturar_pantalla()
                else:
                    datos, mime, texto = capturar_enfocado(zona)
            except Exception as ex:
                log.exception("Leo Descriptor: adjuntar captura")
                decir("No pude capturar la imagen. %s" % ex)
                try:
                    dialogo.Iconize(False); dialogo.Show(); dialogo.Raise()
                except Exception: pass
                return
            nombre = guardar_imagen(datos, mime)
            entrada["mensajes"].append({"rol":"usuario","texto":texto,"imagenes":[nombre],"oculto":True})
            dialogo.Iconize(False); dialogo.Show(); dialogo.Raise()
            dialogo.guardar(); dialogo.refrescar(); dialogo.lista.SetFocus()
            pedir_respuesta(entrada, dialogo)
