"""Análisis de la selfie con MediaPipe: forma del rostro (Face Landmarker) y si hay pelo sobre la frente (HairSegmenter).
Portado de la celda "Análisis" del cuaderno de Colab; los umbrales U están SIN CALIBRAR.

MediaPipe se importa al primer uso (pesa y no se necesita en modo simulado ni en pruebas). Las funciones son síncronas y
pesadas: el servicio las corre en un hilo (`asyncio.to_thread`).
"""
import io
import threading
import urllib.request
from pathlib import Path

LADO_ANALISIS = 1024  # lado largo para analizar (más grande = más detalle)

# Umbrales (sin calibrar)
U = dict(alargado_len=1.38,     # largo/ancho de pómulos  >= esto -> alargado
         redondo_len=1.20,      # largo/ancho de pómulos  <= esto -> redondo
         cuadrado_jaw=0.86,     # ancho mandíbula/pómulos >= esto -> cuadrado
         corazon_fore_jaw=1.18,  # ancho frente/mandíbula  >= esto -> corazón
         calvo_frac=0.12)       # fracción de pelo sobre la frente < esto -> calvo

# Índices de la malla de 478 puntos
I = dict(frente_sup=10, menton=152, pomulo_i=234, pomulo_d=454, mand_i=172, mand_d=397,
         frente_i=54, frente_d=284, ojo_i=33, ojo_d=263)

MODELOS = {
    'face_landmarker.task': 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task',
    'hair_segmenter.tflite': 'https://storage.googleapis.com/mediapipe-models/image_segmenter/hair_segmenter/float32/latest/hair_segmenter.tflite',
}

_lock = threading.Lock()
_modelos = None


def _cargar_modelos(carpeta: str):
    """Baja (una sola vez) y abre los dos modelos de MediaPipe."""
    global _modelos
    with _lock:
        if _modelos is not None:
            return _modelos
        from mediapipe.tasks.python import BaseOptions, vision
        base = Path(carpeta)
        base.mkdir(parents=True, exist_ok=True)
        for nombre, url in MODELOS.items():
            ruta = base / nombre
            if not ruta.exists() or ruta.stat().st_size < 100_000:
                urllib.request.urlretrieve(url, ruta)
        landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(base / 'face_landmarker.task')), num_faces=1))
        segmenter = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=str(base / 'hair_segmenter.tflite')), output_confidence_masks=True))
        _modelos = (landmarker, segmenter)
        return _modelos


def _cargar_imagen(datos: bytes, lado: int = LADO_ANALISIS):
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(datos))).convert('RGB')
    e = lado / max(im.size)
    return im.resize((int(im.width * e), int(im.height * e)), Image.LANCZOS) if e < 1 else im


def _landmarks(landmarker, im):
    import mediapipe as mp
    import numpy as np
    a = np.ascontiguousarray(np.asarray(im))
    r = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=a))
    if not r.face_landmarks:
        return None
    return np.array([[p.x * im.width, p.y * im.height] for p in r.face_landmarks[0]])


def _mascara_pelo(segmenter, im):
    import mediapipe as mp
    import numpy as np
    from PIL import Image
    a = np.ascontiguousarray(np.asarray(im))
    ms = segmenter.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=a)).confidence_masks
    m = np.array(ms[1 if len(ms) > 1 else 0].numpy_view(), dtype=np.float32).squeeze()
    if m.shape != (im.height, im.width):
        m = np.asarray(Image.fromarray(m).resize(im.size, Image.BILINEAR))
    return m   # 0..1, probabilidad de pelo


def forma_rostro(P):
    """P = (478, 2) en píxeles. Corrige la inclinación de la cabeza y mide proporciones."""
    import numpy as np
    a = P[I['ojo_d']] - P[I['ojo_i']]
    ang = -np.arctan2(a[1], a[0])
    R = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]])
    Q = (P - P.mean(0)) @ R.T
    d = lambda i, j: float(np.linalg.norm(Q[I[i]] - Q[I[j]]))  # noqa: E731
    wc = d('pomulo_i', 'pomulo_d')
    r = dict(largo=d('frente_sup', 'menton') / wc, mand=d('mand_i', 'mand_d') / wc, frente=d('frente_i', 'frente_d') / wc)
    r['frente_mand'] = r['frente'] / r['mand']
    if r['largo'] >= U['alargado_len']:
        forma = 'alargado'
    elif r['frente_mand'] >= U['corazon_fore_jaw']:
        forma = 'corazon'
    elif r['largo'] <= U['redondo_len']:
        forma = 'redondo'
    elif r['mand'] >= U['cuadrado_jaw']:
        forma = 'cuadrado'
    else:
        forma = 'ovalado'
    return forma, r


def analizar_pelo(P, m):
    """Fracción de pelo sobre la frente (calvo si es muy baja) y aviso si la cabeza sale cortada arriba."""
    ff = P[[I['frente_i'], I['frente_d'], I['frente_sup']], 0]
    x0, x1 = int(max(0, ff.min())), int(min(m.shape[1], ff.max()))
    yf, ym = P[I['frente_sup'], 1], P[I['menton'], 1]
    L = ym - yf
    y0 = max(0, int(yf - 0.45 * L))
    y1 = max(y0 + 1, int(yf))
    zona = m[y0:y1, x0:x1] > 0.5
    frac = float(zona.mean()) if zona.size else 0.0
    cortado = y0 == 0 and yf - 0.45 * L < -0.05 * L
    return dict(frac_frente=frac, calvo=frac < U['calvo_frac'], cabeza_cortada=bool(cortado))


def analizar(datos: bytes, carpeta_modelos: str) -> dict:
    """Devuelve {ok, forma, calvo, cabeza_cortada, ...}. forma en minúscula; ok=False si no se ve un rostro."""
    landmarker, segmenter = _cargar_modelos(carpeta_modelos)
    im = _cargar_imagen(datos)
    P = _landmarks(landmarker, im)
    if P is None:
        return dict(ok=False)
    forma, r = forma_rostro(P)
    return dict(ok=True, forma=forma, proporciones=r, **analizar_pelo(P, _mascara_pelo(segmenter, im)))
