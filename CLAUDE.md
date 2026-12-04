# CLAUDE.md — Relatório de Captação Nobel Capital

## O que este projeto faz

Gera e envia **automaticamente por e-mail** o relatório diário de captação e custódia da Nobel Capital. O e-mail é enviado às 17h para `timenobel@nobelcapital.com.br` com:

- Resumo de captação do dia (escritório + equipes)
- Rankings de times e assessores (positivos/negativos)
- Gráfico de captação diária do mês
- **Seção de Movimentação de Base**: Ativação, Habilitação e Evasão de contas por faixa patrimonial
- Rankings e resumo de custódia

## Repositório GitHub

`rciaravolo/nobel-captacao` (privado)

## Arquitetura — Pipeline (main.py)

```
1️⃣  ETL Captação       → etl_bases.py   (lê BASES ONE PAGE + ONE PAGE ATUAL_V2)
2️⃣  Resumo escritório  → consolidacao.py
3️⃣  Rankings captação  → ranking_generator.py
4️⃣  Gráfico captação   → chart_generator.py  (barras diárias do mês)
5️⃣  Contas (mov. base) → contas_etl.py  (ativacao/evasao/habilitacao/positivador)
    └─ Gráfico contas   → chart_generator.gerar_grafico_contas()
6️⃣  ETL Custódia       → etl_bases.py   (TB_DIVERSIFICADOR, agregado por assessor)
7️⃣  Envio e-mail       → email_sender.py (Outlook ou SMTP)
```

## Arquivos principais

| Arquivo | Função |
|---------|--------|
| `main.py` | Orquestrador do pipeline |
| `config.py` | Todas as configurações centralizadas |
| `etl_bases.py` | Leitura e merge das bases Excel |
| `consolidacao.py` | Cálculo de resumos |
| `ranking_generator.py` | Geração de rankings |
| `chart_generator.py` | Gráficos (captação diária e movimentação de contas) |
| `email_sender.py` | Montagem do HTML e envio do e-mail |
| `contas_etl.py` | ETL de Ativação / Habilitação / Evasão de contas |
| `cloudflare_d1.py` | Cliente da API Cloudflare D1 |
| `push_cloudflare_d1.py` | Push local → Cloudflare D1 |
| `assessor.json` | Lista de assessores ativos por equipe |
| `consolidacao.py` | Cálculo de totais e resumos |

## Caminhos críticos (config.py)

```python
CAMINHO_BASE = r'C:\Users\Usuário\vBox\ONE PAGE'
# Base 1: arquivo *BASES ONE PAGE*.xlsx    sheet=TB_CAP, TB_DIVERSIFICADOR
# Base 2: arquivo ONE PAGE - ATUAL_V2.xlsm sheet=CAPTAÇÃO ATUAL, HISTÓRICO CAP
```

### Movimentação de Contas (contas_etl.py)

```python
_CONTAS_DIR = r'C:\Users\Usuário\vBox\ONE PAGE\TESTE'
```

> ⚠️ **ATENÇÃO — NÃO ALTERAR ESTE CAMINHO:** O diretório correto é `ONE PAGE\TESTE`.
> A pasta `3. DIARIO DE BASE` **não deve ser usada** aqui — houve tentativas de "correção" que quebraram o pipeline.
> Arquivos necessários dentro de `TESTE\`: `ativacao.xlsx`, `evasao.xlsx`, `habilitacao.xlsx`.
> O "Net Em M" por cliente vem do TB_DIVERSIFICADOR (via `ARQUIVO_1`), não mais de um arquivo Positivador separado.

### Assessores

```python
ARQUIVO_ASSESSORES = r'...\relatorio-captacao\assessor.json'
```

> O `assessor.json` fica **dentro** do repositório (pasta `relatorio-captacao`), não na raiz de CAPTACAO.

## Modo teste

Quando o usuário pedir "modo teste" / "disparar em teste" / similar, sempre redirecionar o e-mail para **`rafael.brandao@nobelcapital.com.br`** (nunca para o `timenobel@` e nunca para `bi@`):

```powershell
$env:EMAIL_DESTINATARIO = "rafael.brandao@nobelcapital.com.br"; python main.py
```

## Modos de execução

### Fonte de dados (`FONTE_DADOS`)
| Valor | Quando usar |
|-------|-------------|
| `excel` | **Padrão** (voltou em 2026-12-04): lê a planilha direto do vBox |
| `d1` | Alternativa (`FONTE_DADOS=d1` no `.env`): lê do `nobel-performance-db` (intranet), somente leitura. Foi padrão de 02 a 04/12/2026; o D1 costuma atrasar alguns dias em relação à planilha |

> `postgres` foi descontinuado (2026-09) — não há mais VPS/Docker em produção. Scripts arquivados em `_arquivo_morto/deploy_postgres/`.

### Modo e-mail (`EMAIL_MODO`)
| Valor | Quando usar |
|-------|-------------|
| `outlook` | Local/Windows com Outlook aberto (padrão) |
| `smtp` | Nuvem / GitHub Actions (sem Outlook) |

## Como rodar localmente

```bat
:: Opção 1 — bat simples
rodar_relatorio.bat

:: Opção 2 — bat com log
executar_relatorio.bat

:: Opção 3 — direto
python main.py
```

## Automação em nuvem (GitHub Actions) — DESATIVADA em 2026-12-02

> O envio diário roda pelo Agendador do Windows ("Nobel - Relatorio Captacao", 17:45).
> O workflow foi desativado no GitHub; o texto abaixo é histórico.

**Fluxo completo:**
```
16:45 → push_excel_github.bat  (PC envia Excel para o GitHub, se ligado)
              ↓ (alternativa: push_para_cloudflare.bat envia p/ Cloudflare D1)
17:00 → GitHub Actions roda main.py com FONTE_DADOS=d1
              └─ Envia e-mail via SMTP
```

**Workflow:** `.github/workflows/relatorio_captacao.yml`
- Agenda: `cron: '0 20 * * 1-5'` (20h UTC = 17h BRT)
- Secrets necessários: `CF_ACCOUNT_ID`, `CF_API_KEY`, `CF_API_EMAIL`, `CF_D1_DATABASE_ID`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`

## Scripts de deploy

```
push_para_cloudflare.bat # BLOQUEADO no nobel-performance-db (regravaria tabelas da intranet)
```

> Deploy via VPS/Docker/PostgreSQL foi descontinuado (2026-09). Os scripts (`Dockerfile`,
> `deploy_vps.sh`, `crontab`, `init_captacao.sql`, `push_para_postgres.py/bat`) ficam
> arquivados em `_arquivo_morto/deploy_postgres/` como referência histórica.

## Equipes ativas

`PRIVATE`, `ANYWHERE`, `SMART`

> ANYWHERE substituiu BRAVO (a base passou a trazer `ANYWHERE` no `Núcleo`). Em 2026-10-15 o relatório saiu sem a equipe porque o filtro ainda listava `BRAVO`.

> RIO PRETO foi dissolvida em 2026-07. Cristiane Mellote e Evandro Delduque migraram para BRAVO; Marcelo Almeida para PRIVATE; Elise Okayama e Viviane Fabbri saíram.

> ⚠️ O campo `Núcleo` no Excel usa `SMART` para todos os sub-times (Global/Unique/Alfa). Os assessores continuam com sub-time em `assessor.json`, mas o filtro ETL usa `SMART`.

Limite custódia: `>=50MM` (grandes) vs `<50MM` (pequenos)

## Variáveis de ambiente relevantes

```env
CAMINHO_BASE         # Raiz do vBox ONE PAGE (default local)
CONTAS_DIR           # Diretório com planilhas de contas (default: ONE PAGE\TESTE) ← NÃO MUDAR
FONTE_DADOS          # excel | d1
EMAIL_MODO           # outlook | smtp
EMAIL_DESTINATARIO   # Override do destinatário (modo teste)
ARQUIVO_ASSESSORES   # Path do assessor.json
CF_ACCOUNT_ID / CF_API_TOKEN / CF_D1_DATABASE_ID
SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASSWORD / SMTP_FROM
```

> `PG_HOST / PG_PORT / PG_DB / PG_USER / PG_PASSWORD / PG_SSLMODE` não são mais usados
> (Postgres descontinuado, ver acima).

## Convenções de desenvolvimento

- Sempre criar branch + PR antes de mergear no master
- Nunca commitar direto no master
- Scripts de diagnóstico/verificação pontual ficam em `_arquivo_morto/diagnostico/`
- Scripts de setup do agendador Windows ficam em `_arquivo_morto/setup_agendador/`
- `preview_*.html` são gerados e ignorados pelo .gitignore (não commitar)

## Histórico de decisões relevantes

| Decisão | Motivo |
|---------|--------|
| `_CONTAS_DIR` → `ONE PAGE\TESTE` | Esta é a pasta correta com os arquivos atualizados de contas |
| `assessor.json` dentro do repo (`relatorio-captacao/`) | Antes apontava para pasta pai incorreta |
| GitHub Actions com FONTE_DADOS=d1 | Não depende de o PC estar ligado às 17h |
| SMTP_PORT tolerante a string vazia | Secrets do GitHub Actions podem retornar vazio |
| Postgres/VPS/Docker descontinuados (2026-09) | Sem uso em produção; scripts arquivados em `_arquivo_morto/deploy_postgres/` |
