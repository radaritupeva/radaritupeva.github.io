"""Fotos oficiais dos vereadores, copiadas do SAPL da Câmara e reduzidas para o site.

O site é servido por https e o SAPL só por http, então a foto não pode ser ligada direto
(o navegador bloquearia conteúdo misto). O robô copia a foto oficial, recorta um quadrado
e reduz para LADO pixels. O JSON guarda o arquivo local e o endereço original (fonte).
"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps

PASTA = Path(__file__).resolve().parent.parent / "site" / "fotos"
LADO = 192  # pixels; cerca de 10 KB por foto


def url_da_foto(base: str, cod: int) -> str:
    return f"{base}/sapl_documentos/parlamentar/fotos/{cod}_foto_parlamentar"


def reduzir(bruto: bytes) -> bytes:
    """Quadrado do alto da foto (onde fica o rosto, em fotos de retrato), em JPEG de LADO x LADO."""
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(bruto))).convert("RGB")
    w, h = img.size
    lado = min(w, h)
    esquerda = (w - lado) // 2
    topo = int((h - lado) * 0.2) if h > w else 0
    img = img.crop((esquerda, topo, esquerda + lado, topo + lado)).resize((LADO, LADO), Image.LANCZOS)
    saida = io.BytesIO()
    img.save(saida, "JPEG", quality=82, optimize=True, progressive=True)
    return saida.getvalue()


def copiar(cliente, base: str, cod: int, alertas: list[str]) -> dict | None:
    """Copia a foto do vereador. Sem foto, o site mostra as iniciais; a coleta continua com alerta."""
    url = url_da_foto(base, cod)
    try:
        dados = reduzir(cliente.get(url))
    except Exception as e:  # rede, HTTP ou arquivo que não é imagem
        alertas.append(f"Foto do vereador {cod} não copiada ({e}): {url}")
        return None
    PASTA.mkdir(parents=True, exist_ok=True)
    destino = PASTA / f"{cod}.jpg"
    if not destino.exists() or destino.read_bytes() != dados:  # evita commit sem mudança real
        destino.write_bytes(dados)
    return {"arquivo": f"fotos/{cod}.jpg", "fonte": url}
