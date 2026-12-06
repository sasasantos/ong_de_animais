"""Vocabulário do domínio: status, perfis, permissões e transições permitidas."""

ESPECIES = ("Cachorro", "Gato", "Outro")
SEXOS = ("Macho", "Fêmea", "Não informado")
PORTES = ("Pequeno", "Médio", "Grande")

STATUS_ANIMAL = {
    "disponivel": "Disponível",
    "em_processo": "Em processo de adoção",
    "em_tratamento": "Em tratamento",
    "adotado": "Adotado",
}

STATUS_SOLICITACAO = {
    "pendente": "Pendente",
    "em_analise": "Em análise",
    "aprovada": "Aprovada",
    "concluida": "Concluída",
    "recusada": "Recusada",
    "cancelada": "Cancelada",
}
SOLICITACAO_ATIVA = ("em_analise", "aprovada")          # "prende" o animal
SOLICITACAO_ABERTA = ("pendente", "em_analise", "aprovada")

# Máquina de estados da solicitação: estado atual -> estados permitidos.
TRANSICOES_SOLICITACAO = {
    "pendente": {"em_analise", "recusada", "cancelada"},
    "em_analise": {"aprovada", "recusada", "cancelada"},
    "aprovada": {"concluida", "recusada", "cancelada"},
}
# Permissão exigida para cada destino.
PERMISSAO_TRANSICAO = {
    "em_analise": "adocoes:escrever",
    "cancelada": "adocoes:escrever",
    "aprovada": "adocoes:decidir",
    "recusada": "adocoes:decidir",
    "concluida": "adocoes:decidir",
}

STATUS_TRATAMENTO = {
    "em_andamento": "Em andamento",
    "concluido": "Concluído",
    "suspenso": "Suspenso",
}

TIPOS_REGISTRO_SAUDE = {
    "vermifugacao": "Vermifugação",
    "exame": "Exame",
    "medicamento": "Medicamento",
    "observacao": "Observação clínica",
}

PERFIS = {
    "admin": "Administrador",
    "veterinario": "Veterinário",
    "voluntario": "Voluntário",
    "comum": "Comum (somente leitura)",
}

PERMISSOES = {
    "animais:escrever": {"admin", "voluntario"},
    "animais:arquivar": {"admin"},
    "saude:escrever": {"admin", "veterinario"},
    "profissionais:gerenciar": {"admin", "veterinario"},
    "adocoes:escrever": {"admin", "voluntario"},
    "adocoes:decidir": {"admin"},
    "usuarios:gerenciar": {"admin"},
}


def tem_permissao(tipo: str | None, permissao: str) -> bool:
    return tipo in PERMISSOES.get(permissao, set())

DOSES = ("Dose única", "1ª dose", "2ª dose", "3ª dose", "Reforço anual", "Reforço")

VACINAS_SUGERIDAS = {
    "Cachorro": ["V8 (óctupla)", "V10 (déctupla)", "Antirrábica", "Gripe canina", "Giárdia", "Leishmaniose"],
    "Gato": ["V3 (tríplice felina)", "V4 (quádrupla felina)", "V5 (quíntupla felina)", "Antirrábica", "FeLV (leucemia felina)"],
    "Outro": ["Antirrábica"],
}

# Referência geral para orientar a equipe; o protocolo final é sempre do veterinário.
CALENDARIO_VACINAL = {
    "Cachorro": "Múltipla (V8/V10): 3 doses com 21–30 dias de intervalo a partir de 6–8 semanas, depois reforço anual. Antirrábica: a partir de 12 semanas, reforço anual.",
    "Gato": "Felina (V3/V4/V5): 3 doses com 21–30 dias de intervalo a partir de 8 semanas, depois reforço anual. Antirrábica: a partir de 12 semanas, reforço anual.",
    "Outro": "Consulte o veterinário sobre o protocolo adequado para a espécie.",
}
