"""Configuração central da aplicação. Valores sensíveis vêm do ambiente."""
import os
import secrets
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"


def _carregar_secret_key() -> str:
    """SECRET_KEY do ambiente ou, se ausente, uma chave aleatória persistida em instance/."""
    chave = os.environ.get("SECRET_KEY")
    if chave:
        return chave
    INSTANCE_DIR.mkdir(exist_ok=True)
    arquivo = INSTANCE_DIR / "secret.key"
    if not arquivo.exists():
        arquivo.write_text(secrets.token_hex(32))
        try:
            arquivo.chmod(0o600)
        except OSError:
            pass
    return arquivo.read_text().strip()


class Config:
    ONG_NOME = os.environ.get("ONG_NOME", "PetZEN")
    ONG_SUBTITULO = "ONG de Animais"
    DATABASE = os.environ.get("ONG_DATABASE", str(INSTANCE_DIR / "ong.db"))
    UPLOAD_DIR = BASE_DIR / "static" / "uploads" / "animais"
    UPLOAD_USUARIOS_DIR = BASE_DIR / "static" / "uploads" / "usuarios"
    MAX_CONTENT_LENGTH = 6 * 1024 * 1024  # 6 MB por requisição
    ITENS_POR_PAGINA = 12

    SECRET_KEY = _carregar_secret_key()
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("ONG_COOKIE_SECURE") == "1"  # ligue em produção (HTTPS)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    LOGIN_MAX_TENTATIVAS = 5
    LOGIN_JANELA_SEGUNDOS = 10 * 60
