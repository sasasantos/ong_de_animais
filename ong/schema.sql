-- Esquema v3 do banco da ONG. Datas em texto ISO (AAAA-MM-DD / AAAA-MM-DD HH:MM:SS).
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS usuarios (
    id_usuario     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome           TEXT NOT NULL CHECK (length(trim(nome)) >= 2),
    email          TEXT NOT NULL UNIQUE COLLATE NOCASE,
    senha_hash     TEXT NOT NULL,
    tipo           TEXT NOT NULL DEFAULT 'comum'
                   CHECK (tipo IN ('admin','veterinario','voluntario','comum')),
    cargo          TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo','inativo')),
    sessao_versao  INTEGER NOT NULL DEFAULT 1,   -- incrementar invalida todas as sessões
    exigir_troca_senha INTEGER NOT NULL DEFAULT 0 CHECK (exigir_troca_senha IN (0,1)),
    criado_em      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    ultimo_login   TEXT,
    foto           TEXT                         -- foto de perfil (aparece no menu)
);

CREATE TABLE IF NOT EXISTS animais (
    id_animal      INTEGER PRIMARY KEY AUTOINCREMENT,
    nome           TEXT NOT NULL CHECK (length(trim(nome)) >= 1),
    especie        TEXT NOT NULL CHECK (especie IN ('Cachorro','Gato','Outro')),
    raca           TEXT NOT NULL DEFAULT 'SRD',
    sexo           TEXT NOT NULL DEFAULT 'Não informado'
                   CHECK (sexo IN ('Macho','Fêmea','Não informado')),
    data_nasc      TEXT,
    porte          TEXT NOT NULL CHECK (porte IN ('Pequeno','Médio','Grande')),
    -- Derivado dos registros (ver ong/services/status.py). Não edite manualmente.
    status         TEXT NOT NULL DEFAULT 'disponivel'
                   CHECK (status IN ('disponivel','em_processo','em_tratamento','adotado')),
    data_cadastro  TEXT NOT NULL DEFAULT (date('now','localtime')),
    foto           TEXT,
    observacoes    TEXT NOT NULL DEFAULT '',
    arquivado      INTEGER NOT NULL DEFAULT 0 CHECK (arquivado IN (0,1))
);
CREATE INDEX IF NOT EXISTS ix_animais_status  ON animais (arquivado, status);
CREATE INDEX IF NOT EXISTS ix_animais_especie ON animais (especie);

CREATE TABLE IF NOT EXISTS profissionais_saude (
    id_profissional INTEGER PRIMARY KEY AUTOINCREMENT,
    nome             TEXT NOT NULL CHECK (length(trim(nome)) >= 2),
    especialidade    TEXT NOT NULL,
    tipo_registro    TEXT NOT NULL DEFAULT 'CRMV',
    registro         TEXT NOT NULL DEFAULT '',
    telefone         TEXT NOT NULL DEFAULT '',
    disponibilidade  TEXT NOT NULL DEFAULT 'Disponível'
                     CHECK (disponibilidade IN ('Disponível','Parcial','Indisponível')),
    status           TEXT NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo','inativo')),
    criado_em        TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_profissionais_nome ON profissionais_saude (nome COLLATE NOCASE);
CREATE UNIQUE INDEX IF NOT EXISTS ux_profissionais_registro
    ON profissionais_saude (tipo_registro, registro) WHERE registro <> '';

CREATE TABLE IF NOT EXISTS resgates (
    id_resgate       INTEGER PRIMARY KEY AUTOINCREMENT,
    id_animal        INTEGER NOT NULL REFERENCES animais (id_animal),
    data_resgate     TEXT NOT NULL,
    local_resgate    TEXT NOT NULL,
    responsavel      TEXT NOT NULL DEFAULT '',
    condicao_inicial TEXT NOT NULL DEFAULT '',
    observacoes      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_resgates_animal ON resgates (id_animal);
CREATE INDEX IF NOT EXISTS ix_resgates_data   ON resgates (data_resgate);

CREATE TABLE IF NOT EXISTS consultas (
    id_consulta   INTEGER PRIMARY KEY AUTOINCREMENT,
    id_animal     INTEGER NOT NULL REFERENCES animais (id_animal),
    id_profissional INTEGER REFERENCES profissionais_saude (id_profissional) ON DELETE SET NULL,
    data_consulta TEXT NOT NULL,
    veterinario   TEXT NOT NULL DEFAULT '',
    motivo        TEXT NOT NULL DEFAULT '',
    diagnostico   TEXT NOT NULL DEFAULT '',
    observacoes   TEXT NOT NULL DEFAULT '',
    peso_kg       REAL CHECK (peso_kg IS NULL OR (peso_kg > 0 AND peso_kg <= 120)),
    retorno_em    TEXT
);
CREATE INDEX IF NOT EXISTS ix_consultas_animal ON consultas (id_animal, data_consulta);

CREATE TABLE IF NOT EXISTS vacinas (
    id_vacina      INTEGER PRIMARY KEY AUTOINCREMENT,
    id_animal      INTEGER NOT NULL REFERENCES animais (id_animal),
    id_profissional INTEGER REFERENCES profissionais_saude (id_profissional) ON DELETE SET NULL,
    nome_vacina    TEXT NOT NULL,
    data_aplicacao TEXT NOT NULL,
    proxima_dose   TEXT,
    dose           TEXT NOT NULL DEFAULT '',
    lote           TEXT NOT NULL DEFAULT '',
    veterinario    TEXT NOT NULL DEFAULT '',
    observacoes    TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_vacinas_animal ON vacinas (id_animal, data_aplicacao);
CREATE INDEX IF NOT EXISTS ix_vacinas_proxima ON vacinas (proxima_dose);

CREATE TABLE IF NOT EXISTS tratamentos (
    id_tratamento INTEGER PRIMARY KEY AUTOINCREMENT,
    id_animal     INTEGER NOT NULL REFERENCES animais (id_animal),
    id_profissional INTEGER REFERENCES profissionais_saude (id_profissional) ON DELETE SET NULL,
    descricao     TEXT NOT NULL,
    medicamento   TEXT NOT NULL DEFAULT '',
    dosagem       TEXT NOT NULL DEFAULT '',
    frequencia    TEXT NOT NULL DEFAULT '',
    data_inicio   TEXT NOT NULL,
    data_fim      TEXT,
    status        TEXT NOT NULL DEFAULT 'em_andamento'
                  CHECK (status IN ('em_andamento','concluido','suspenso')),
    observacoes   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_tratamentos_animal ON tratamentos (id_animal, status);

CREATE TABLE IF NOT EXISTS registros_saude (
    id_registro   INTEGER PRIMARY KEY AUTOINCREMENT,
    id_animal     INTEGER NOT NULL REFERENCES animais (id_animal),
    id_profissional INTEGER REFERENCES profissionais_saude (id_profissional) ON DELETE SET NULL,
    tipo          TEXT NOT NULL CHECK (tipo IN ('vermifugacao','exame','medicamento','observacao')),
    titulo        TEXT NOT NULL,
    data_registro TEXT NOT NULL,
    detalhes      TEXT NOT NULL DEFAULT '',
    produto       TEXT NOT NULL DEFAULT '',
    dosagem       TEXT NOT NULL DEFAULT '',
    frequencia    TEXT NOT NULL DEFAULT '',
    resultado     TEXT NOT NULL DEFAULT '',
    proxima_data  TEXT
);
CREATE INDEX IF NOT EXISTS ix_registros_saude_animal ON registros_saude (id_animal, data_registro DESC);

CREATE TABLE IF NOT EXISTS solicitacoes_adocao (
    id_solicitacao   INTEGER PRIMARY KEY AUTOINCREMENT,
    id_animal        INTEGER NOT NULL REFERENCES animais (id_animal),
    nome_adotante    TEXT NOT NULL,
    cpf              TEXT NOT NULL DEFAULT '',
    telefone         TEXT NOT NULL DEFAULT '',
    email            TEXT NOT NULL DEFAULT '',
    endereco         TEXT NOT NULL DEFAULT '',
    observacoes      TEXT NOT NULL DEFAULT '',   -- mensagem do adotante
    parecer          TEXT NOT NULL DEFAULT '',   -- anotação da equipe
    origem           TEXT NOT NULL DEFAULT 'interno' CHECK (origem IN ('site','interno')),
    data_solicitacao TEXT NOT NULL DEFAULT (date('now','localtime')),
    status           TEXT NOT NULL DEFAULT 'pendente'
                     CHECK (status IN ('pendente','em_analise','aprovada','concluida','recusada','cancelada')),
    atualizado_em    TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    id_usuario       INTEGER REFERENCES usuarios (id_usuario) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_solic_animal ON solicitacoes_adocao (id_animal, status);
CREATE INDEX IF NOT EXISTS ix_solic_status ON solicitacoes_adocao (status, data_solicitacao);
-- Garante no banco: no máximo UMA solicitação ativa por animal.
CREATE UNIQUE INDEX IF NOT EXISTS ux_solic_ativa
    ON solicitacoes_adocao (id_animal) WHERE status IN ('em_analise','aprovada');

CREATE TABLE IF NOT EXISTS adocoes (
    id_adocao           INTEGER PRIMARY KEY AUTOINCREMENT,
    id_animal           INTEGER NOT NULL UNIQUE REFERENCES animais (id_animal),
    id_solicitacao      INTEGER NOT NULL UNIQUE REFERENCES solicitacoes_adocao (id_solicitacao),
    data_adocao         TEXT NOT NULL,
    responsavel_entrega TEXT NOT NULL DEFAULT '',
    observacoes         TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS atividades (
    id_atividade INTEGER PRIMARY KEY AUTOINCREMENT,
    id_usuario   INTEGER REFERENCES usuarios (id_usuario) ON DELETE SET NULL,
    acao         TEXT NOT NULL,
    entidade     TEXT NOT NULL,
    id_entidade  INTEGER,
    descricao    TEXT NOT NULL,
    criado_em    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_atividades_data ON atividades (criado_em DESC);

-- Tabelas preservadas do banco original (sem tela ainda).
CREATE TABLE IF NOT EXISTS doacoes (
    id_doacao   INTEGER PRIMARY KEY AUTOINCREMENT,
    nome_doador TEXT NOT NULL,
    tipo        TEXT NOT NULL,
    valor       REAL NOT NULL DEFAULT 0 CHECK (valor >= 0),
    data_doacao TEXT NOT NULL,
    descricao   TEXT NOT NULL DEFAULT '',
    observacoes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS responsaveis (
    id_responsavel INTEGER PRIMARY KEY AUTOINCREMENT,
    nome     TEXT NOT NULL,
    cpf      TEXT NOT NULL DEFAULT '',
    telefone TEXT NOT NULL DEFAULT '',
    email    TEXT NOT NULL DEFAULT '',
    endereco TEXT NOT NULL DEFAULT '',
    tipo     TEXT NOT NULL DEFAULT '',
    status   TEXT NOT NULL DEFAULT ''
);

PRAGMA user_version = 3;
