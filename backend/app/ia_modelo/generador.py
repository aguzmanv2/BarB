"""Generación de la imagen del corte con `black-forest-labs/flux-3-image` (Replicate).

Portado de la celda "Motor" del cuaderno de Colab. Cada imagen cuesta dinero y tarda 25-50 s: el servicio llama a
`generar_imagen` en un hilo y en paralelo (una por corte). No tiene semilla: la misma petición da imágenes distintas.
"""
import io
import time

LADO_MAX = 640   # lado largo de trabajo (múltiplo de 16); el cuaderno se probó con este valor
MODELO_REPLICATE = 'black-forest-labs/flux-3-image'
CALIDAD_JPEG = 90
# Fallos pasajeros de Replicate que sí vale la pena reintentar. «Prediction interrupted; please retry (code: PA)» es el
# caso en que Replicate corta la predicción por su lado (por ejemplo, al mover el trabajo de máquina).
_TRANSITORIOS = ('429', 'disconnected', 'timed out', 'timeout', 'temporarily', '502', '503', '504', 'unavailable',
                 'overloaded', 'interrupted', 'please retry')
REINTENTOS_MODELO = 2   # veces que se repite una predicción que el modelo dio por fallida (cada intento tarda 25-50 s)


def preparar(datos: bytes):
    """Foto de entrada -> imagen RGB con el lado largo en LADO_MAX y lados múltiplos de 16."""
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(datos))).convert('RGB')
    e = LADO_MAX / max(im.size)
    w, h = max(16, int(round(im.width * e / 16)) * 16), max(16, int(round(im.height * e / 16)) * 16)
    return im.resize((w, h), Image.LANCZOS)


def a_jpeg(im) -> bytes:
    buf = io.BytesIO()
    im.convert('RGB').save(buf, 'JPEG', quality=CALIDAD_JPEG)
    return buf.getvalue()


def _llamar_replicate(imagen, prompt: str, token: str, reintentos: int = 6):
    """Llama a flux-3-image. Reintenta si Replicate limita la tasa (429) o el servidor se cae un momento."""
    import replicate
    from PIL import Image
    cliente = replicate.Client(api_token=token)
    png = io.BytesIO()
    imagen.convert('RGB').save(png, 'PNG')
    fallos_modelo = 0
    for intento in range(reintentos):
        try:
            png.seek(0)
            salida = cliente.run(MODELO_REPLICATE, input={'images': [png], 'prompt': prompt,
                                                          'grounding': False, 'output_format': 'png'})
            o = salida[0] if isinstance(salida, (list, tuple)) else salida
            return Image.open(io.BytesIO(o.read())).convert('RGB').resize(imagen.size, Image.LANCZOS)
        except Exception as err:   # noqa: BLE001
            if intento == reintentos - 1 or not any(s in str(err).lower() for s in _TRANSITORIOS):
                raise
            if type(err).__name__ == 'ModelError':      # la predicción empezó y falló: pocos reintentos, sin espera larga
                fallos_modelo += 1
                if fallos_modelo > REINTENTOS_MODELO:
                    raise
                time.sleep(3)
            else:                                        # límite de tasa o caída breve del servidor
                time.sleep(12)


def generar_imagen(foto: bytes, prompt: str, token: str) -> bytes:
    """Foto original + prompt -> JPEG con el corte generado, del mismo tamaño que la foto preparada."""
    return a_jpeg(_llamar_replicate(preparar(foto), prompt, token))
