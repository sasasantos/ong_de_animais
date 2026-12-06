"""Funções puras de validação/normalização de entrada."""
import re
import unicodedata
from datetime import date, datetime

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
SENHAS_FRACAS = {
    "12345678", "123456789", "1234567890", "password", "senha123", "senha1234",
    "qwertyui", "abc12345", "11111111", "00000000", "admin123", "mudar123",
}


def texto(valor, maximo: int = 200) -> str:
    """Remove caracteres de controle, apara espaços e limita o tamanho."""
    if valor is None:
        return ""
    s = "".join(ch for ch in str(valor) if ch == "\n" or unicodedata.category(ch)[0] != "C")
    return s.strip()[:maximo]


def so_digitos(valor) -> str:
    return re.sub(r"\D", "", str(valor or ""))


def email_valido(email: str) -> bool:
    return len(email) <= 120 and bool(EMAIL_RE.match(email))


def cpf_valido(cpf: str) -> bool:
    d = so_digitos(cpf)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if int(d[n]) != (soma * 10 % 11) % 10:
            return False
    return True


def telefone_valido(tel: str) -> bool:
    return len(so_digitos(tel)) in (10, 11)


def parse_data(valor: str) -> date | None:
    try:
        return datetime.strptime((valor or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def senha_forte(senha: str) -> str | None:
    """Retorna mensagem de erro ou None se a senha for aceitável."""
    if len(senha) < 8:
        return "A senha precisa ter pelo menos 8 caracteres."
    if len(senha) > 128:
        return "A senha pode ter no máximo 128 caracteres."
    if senha.lower() in SENHAS_FRACAS or senha.isdigit():
        return "Essa senha é muito comum. Misture letras e números."
    return None


def normalizar(valor: str) -> str:
    """Minúsculas sem acentos — usado para mapear dados legados."""
    s = unicodedata.normalize("NFKD", str(valor or ""))
    return "".join(c for c in s if not unicodedata.combining(c)).strip().lower()
