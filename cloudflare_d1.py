"""
cloudflare_d1.py
Cliente para o Cloudflare D1 — push e pull das tabelas TB_CAP e TB_DIVERSIFICADOR.

Usa a API REST do D1:
  POST /client/v4/accounts/{account_id}/d1/database/{database_id}/query

Credenciais via variáveis de ambiente (ou arquivo .env):
  CF_ACCOUNT_ID  — ID da conta Cloudflare (f88f9d5c...)
  CF_API_TOKEN   — API Token (Bearer), preferido
  CF_API_KEY + CF_API_EMAIL — Global API Key (legado, usado só sem CF_API_TOKEN)
  CF_D1_DATABASE_ID — ID do banco D1
"""

import os
import logging
import requests
import pandas as pd
from datetime import datetime

logger = logging.getLogger(__name__)

# ── Credenciais (preenchidas em tempo de execução via env ou .env) ──────────
CF_ACCOUNT_ID     = ''
CF_API_TOKEN      = ''
CF_API_KEY        = ''
CF_API_EMAIL      = ''
CF_D1_DATABASE_ID = ''

_BASE_URL = ''

# Banco da intranet (nobel-performance-db): SOMENTE LEITURA para este projeto.
# O push apaga e regrava tb_cap/tb_diversificador, que aqui pertencem à intranet.
_BANCOS_SOMENTE_LEITURA = {'26c63032-95a4-465a-ace8-f01742fa0aa6'}


def _init():
    """Lê credenciais do ambiente (chamado uma vez antes do primeiro uso)."""
    global CF_ACCOUNT_ID, CF_API_TOKEN, CF_API_KEY, CF_API_EMAIL, CF_D1_DATABASE_ID, _BASE_URL
    CF_ACCOUNT_ID     = os.environ.get('CF_ACCOUNT_ID', '')
    CF_API_TOKEN      = os.environ.get('CF_API_TOKEN', '').strip()
    CF_API_KEY        = os.environ.get('CF_API_KEY', '')
    CF_API_EMAIL      = os.environ.get('CF_API_EMAIL', '')
    CF_D1_DATABASE_ID = os.environ.get('CF_D1_DATABASE_ID', '').strip()
    _BASE_URL = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{CF_ACCOUNT_ID}/d1/database/{CF_D1_DATABASE_ID}"
    )


def is_configured() -> bool:
    """True se as credenciais CF estão definidas no ambiente."""
    _init()
    return bool(CF_ACCOUNT_ID and CF_D1_DATABASE_ID and (CF_API_TOKEN or (CF_API_KEY and CF_API_EMAIL)))


def _headers() -> dict:
    if CF_API_TOKEN:
        return {
            "Authorization": f"Bearer {CF_API_TOKEN}",
            "Content-Type": "application/json",
        }
    return {
        "X-Auth-Key":   CF_API_KEY,
        "X-Auth-Email": CF_API_EMAIL,
        "Content-Type": "application/json",
    }


def _query(sql: str, params: list = None) -> dict:
    """Executa uma query SQL no D1 e retorna o resultado."""
    _init()
    if CF_D1_DATABASE_ID.lower() in _BANCOS_SOMENTE_LEITURA and not sql.lstrip().upper().startswith('SELECT'):
        raise RuntimeError("Gravação bloqueada: o nobel-performance-db é somente leitura para este projeto.")
    url = f"{_BASE_URL}/query"
    body = {"sql": sql, "params": params or []}
    try:
        resp = requests.post(url, headers=_headers(), json=body, timeout=60)
        resp.raise_for_status()
    except requests.RequestException as e:
        raise RuntimeError(f"Erro na chamada D1 HTTP: {e}") from e
    data = resp.json()
    if not data.get('success'):
        raise RuntimeError(f"D1 query falhou: {data.get('errors')}")
    return data


# ── Schema ───────────────────────────────────────────────────────────────────

_SQL_CREATE = [
    """CREATE TABLE IF NOT EXISTS tb_cap (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo_real     TEXT,
        captacao        REAL,
        nucleo          TEXT,
        assessor        TEXT,
        data_transacao  TEXT,
        status          TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS tb_diversificador (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo_real TEXT,
        assessor    TEXT,
        nucleo      TEXT,
        net         REAL
    )""",
    """CREATE TABLE IF NOT EXISTS metadata (
        chave      TEXT PRIMARY KEY,
        valor      TEXT,
        updated_at TEXT
    )""",
]


# Colunas adicionadas depois da criação original das tabelas.
# CREATE TABLE IF NOT EXISTS não altera tabela existente, então o ALTER roda sempre
# (o D1 devolve erro de coluna duplicada quando já existe — ignorado).
_SQL_MIGRACOES = [
    "ALTER TABLE tb_diversificador ADD COLUMN codigo_real TEXT",
]


def criar_tabelas():
    """Cria as tabelas no D1 se ainda não existirem e aplica migrações pendentes."""
    for sql in _SQL_CREATE:
        _query(sql)
    for sql in _SQL_MIGRACOES:
        try:
            _query(sql)
            logger.info(f"  → Migração aplicada: {sql}")
        except RuntimeError as e:
            if 'duplicate column' not in str(e).lower():
                raise
    logger.info("Tabelas D1 verificadas/criadas.")


# ── Push (PC → D1) ───────────────────────────────────────────────────────────

def _push_dataframe(table: str, columns: list[str], rows: list[tuple]):
    """
    Substitui todos os dados de `table` pelos novos rows.
    Usa multi-row INSERT respeitando o limite de 100 parâmetros por query do D1.
    """
    _query(f"DELETE FROM {table}")

    col_list = ','.join(columns)
    ph_row = f"({','.join(['?'] * len(columns))})"
    # Máximo de linhas por INSERT: floor(100 / num_colunas)
    max_rows = max(1, 100 // len(columns))

    total = 0
    for i in range(0, len(rows), max_rows):
        chunk = rows[i:i + max_rows]
        multi_ph = ','.join([ph_row] * len(chunk))
        params = [v for row in chunk for v in row]
        _query(
            f"INSERT INTO {table} ({col_list}) VALUES {multi_ph}",
            params
        )
        total += len(chunk)

    logger.info(f"  → {total} linhas inseridas em '{table}'.")


def push_tb_cap(df: pd.DataFrame, data_atualizacao: str = None):
    """
    Substitui TB_CAP no D1 com os dados do DataFrame.
    df deve ter as colunas do Excel (após normalizar_colunas + padronizar_dataframe,
    mas SEM filtro de equipe/assessor para preservar o total escritório).
    """
    import config as _cfg

    logger.info(f"Push TB_CAP → D1: {len(df)} registros...")
    rows = []
    for _, row in df.iterrows():
        rows.append((
            str(row.get('Codigo Real') or '').strip(),
            float(row.get(_cfg.COLUNA_VALOR) or 0),
            str(row.get(_cfg.COLUNA_TIME) or '').strip(),
            str(row.get(_cfg.COLUNA_ASSESSOR) or '').strip(),
            str(row.get(_cfg.COLUNA_DATA) or ''),
            str(row.get(_cfg.COLUNA_STATUS) or '').strip(),
        ))

    _push_dataframe(
        'tb_cap',
        ['codigo_real', 'captacao', 'nucleo', 'assessor', 'data_transacao', 'status'],
        rows,
    )

    # Salva a data de referência nos metadados
    now = datetime.now().isoformat()
    _query(
        "INSERT OR REPLACE INTO metadata (chave, valor, updated_at) VALUES (?,?,?)",
        ['tb_cap_data_ref', data_atualizacao or now, now],
    )
    logger.info("Push TB_CAP concluído.")


def push_tb_diversificador(df: pd.DataFrame):
    """Substitui TB_DIVERSIFICADOR no D1 com os dados do DataFrame (já agregado por assessor)."""
    import config as _cfg

    logger.info(f"Push TB_DIVERSIFICADOR → D1: {len(df)} registros...")
    rows = []
    for _, row in df.iterrows():
        rows.append((
            str(row.get(_cfg.CUST_CODIGO) or '').strip(),
            str(row.get(_cfg.CUST_ASSESSOR) or '').strip(),
            str(row.get(_cfg.CUST_TIME) or '').strip(),
            float(row.get(_cfg.CUST_VALOR) or 0),
        ))

    _push_dataframe(
        'tb_diversificador',
        ['codigo_real', 'assessor', 'nucleo', 'net'],
        rows,
    )

    now = datetime.now().isoformat()
    _query(
        "INSERT OR REPLACE INTO metadata (chave, valor, updated_at) VALUES (?,?,?)",
        ['tb_diversificador_updated_at', now, now],
    )
    logger.info("Push TB_DIVERSIFICADOR concluído.")


# ── Pull (nobel-performance-db → Python) ─────────────────────────────────────
# Lê as tabelas da intranet e devolve os nomes de coluna do Excel.

def pull_tb_cap() -> tuple[pd.DataFrame, str]:
    """Retorna (DataFrame no formato da TB_CAP do Excel, data de atualização dd/mm/aaaa)."""
    import config as _cfg

    logger.info("Pull TB_CAP ← D1...")
    rows = _query("SELECT * FROM tb_cap ORDER BY rowid")['result'][0]['results']
    if not rows:
        raise RuntimeError("tb_cap está vazia no D1 — relatório interrompido.")

    df = pd.DataFrame(rows).rename(columns={
        'id_assessor':   'Codigo Real',
        'captacao':      _cfg.COLUNA_VALOR,
        'equipe':        _cfg.COLUNA_TIME,
        'nome_assessor': _cfg.COLUNA_ASSESSOR,
        'data':          _cfg.COLUNA_DATA,
    })
    data_ref = pd.to_datetime(df['data_atualizacao'], errors='coerce').max()
    if pd.isna(data_ref):
        raise RuntimeError("tb_cap sem data_atualizacao válida no D1 — relatório interrompido.")
    data_str = data_ref.strftime('%d/%m/%Y')

    logger.info(f"  → {len(df)} registros TB_CAP carregados do D1 (ref: {data_str})")
    return df, data_str


def pull_tb_diversificador() -> pd.DataFrame:
    """Custódia por assessor/cliente (soma dos produtos), com os nomes de coluna do Excel."""
    import config as _cfg

    logger.info("Pull TB_DIVERSIFICADOR ← D1...")
    # Soma no banco: ~50 mil linhas por produto viram uma por cliente.
    # O cliente fica para que CLIENTES_EXCLUIDOS_CUSTODIA funcione.
    rows = _query(
        "SELECT id_assessor, nome_assessor, equipe, id_cliente, SUM(net) AS net "
        "FROM tb_diversificador GROUP BY id_assessor, nome_assessor, equipe, id_cliente"
    )['result'][0]['results']
    if not rows:
        raise RuntimeError("tb_diversificador está vazia no D1 — relatório interrompido.")

    df = pd.DataFrame(rows).rename(columns={
        'id_assessor':   _cfg.CUST_CODIGO,
        'nome_assessor': _cfg.CUST_ASSESSOR,
        'equipe':        _cfg.CUST_TIME,
        'id_cliente':    _cfg.CUST_CLIENTE,
        'net':           _cfg.CUST_VALOR,
    })
    # id numérico pode voltar com ".0" no fim
    df[_cfg.CUST_CLIENTE] = df[_cfg.CUST_CLIENTE].astype(str).str.replace(r'\.0$', '', regex=True)

    logger.info(f"  → {len(df)} registros assessor/cliente carregados do D1")
    return df
