"""Upload seguro de fotos: valida de verdade com Pillow, remove EXIF e redimensiona."""
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from ..errors import RegraNegocio

FORMATOS_OK = {"JPEG", "PNG", "WEBP"}
LADO_MAX = 1200


def salvar_foto(arquivo, pasta: Path, lado: int = LADO_MAX) -> str | None:
    """Salva a foto enviada e devolve o nome do arquivo (ou None se nenhum arquivo)."""
    if arquivo is None or not arquivo.filename:
        return None
    try:
        img = Image.open(arquivo.stream)
        if img.format not in FORMATOS_OK:
            raise RegraNegocio("Formato de imagem não suportado. Use JPG, PNG ou WebP.")
        img = ImageOps.exif_transpose(img)
        if img.width * img.height > 40_000_000:
            raise RegraNegocio("Imagem grande demais. Reduza a resolução e tente novamente.")
        img = img.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise RegraNegocio("O arquivo enviado não é uma imagem válida.")
    img.thumbnail((lado, lado))
    pasta.mkdir(parents=True, exist_ok=True)
    nome = f"{uuid.uuid4().hex}.jpg"
    img.save(pasta / nome, "JPEG", quality=85, optimize=True)
    return nome


def remover_foto(nome: str | None, pasta: Path) -> None:
    if not nome:
        return
    alvo = (pasta / nome).resolve()
    if alvo.parent == pasta.resolve() and alvo.exists():
        alvo.unlink()
