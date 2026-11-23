# AWS Resource Mapping & FinOps Pipeline

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/Tests-188%20passed-brightgreen.svg)]()
[![License](https://img.shields.io/badge/License-MIT-lightgrey.svg)]()
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-informational.svg)]()

Pipeline automatizado em Python para auditoria de inventário de infraestrutura AWS, desduplicação canônica de recursos, inferência de topologia de aplicações e geração de relatórios estratégicos de governança e oportunidades de FinOps.

A ferramenta opera em modelo **offline-first**, processando exportações CSV geradas pelo AWS Resource Groups / Tag Editor e consoles de serviços AWS sem necessidade de credenciais ativas de nuvem ou execução remota no momento da análise.

---

## Índice

- [Visão Geral e Propósito](#visão-geral-e-propósito)
- [Principais Funcionalidades](#principais-funcionalidades)
- [Arquitetura e Fluxo do Pipeline](#arquitetura-e-fluxo-do-pipeline)
- [Estrutura do Repositório](#estrutura-do-repositório)
- [Pré-requisitos e Instalação](#pré-requisitos-e-instalação)
- [Como Utilizar](#como-utilizar)
  - [Parâmetros de Linha de Comando](#parâmetros-de-linha-de-comando)
  - [Exemplos de Execução](#exemplos-de-execução)
  - [Formato dos Arquivos de Entrada](#formato-dos-arquivos-de-entrada)
- [Entregáveis Gerados](#entregáveis-gerados)
- [Metodologia, Coleta de Dados e Guia de Defesa dos Resultados](#metodologia-coleta-de-dados-e-guia-de-defesa-dos-resultados)
- [Modelo de Inferência e Cálculo de Valores Monetários](#modelo-de-inferência-e-cálculo-de-valores-monetários)
- [Plano de Ação FinOps Unificado e Governança Operacional](#plano-de-ação-finops-unificado-e-governança-operacional)
- [Playbooks Práticos de Investigação FinOps](#playbooks-práticos-de-investigação-finops)
- [Identificação de Recursos Órfãos e Playbooks de Limpeza](#identificação-de-recursos-órfãos-e-playbooks-de-limpeza)
- [Topologia de Arquitetura de Aplicações e Governança (Ownership)](#topologia-de-arquitetura-de-aplicações-e-governança-ownership)
- [Auditoria e Correlação de Vulnerabilidades (PLA)](#auditoria-e-correlação-de-vulnerabilidades-pla)
- [Auditoria de Defasagem Tecnológica (EOL) e Modernização](#auditoria-de-defasagem-tecnológica-eol-e-modernização)
- [Relatório Executivo Consolidado e Controle por Recurso](#relatório-executivo-consolidado-e-controle-por-recurso)
- [Execução de Testes Automatizados](#execução-de-testes-automatizados)
- [Licença e Governança](#licença-e-governança)

---

## Visão Geral e Propósito

Em ambientes AWS em expansão, o desalinhamento entre o que foi provisionado e a documentação técnica gera sobrecustos invisíveis e riscos de governança. Devido ao limite de 1.000 itens por consulta do AWS Tag Editor, equipes frequentemente exportam múltiplos arquivos CSV (globais, regionais ou divididos por serviço).

Este projeto resolve esse desafio de ponta a ponta:
1. **Consolida e desduplica** múltiplos relatórios CSV em uma única base canônica.
2. **Isola o ruído** de componentes de governança corporativa mandatória (AWS Control Tower, GuardDuty, AWS Config, Prisma Cloud, etc.).
3. **Infere automaticamente a topologia** das aplicações agrupando recursos correlatos (ALB ➔ Target Groups ➔ EC2 ➔ RDS ➔ Secrets Manager ➔ S3).
4. **Calcula oportunidades financeiras (FinOps)** com estimativas de economia (USD/mês e USD/ano) e matriz de priorização (Quick Wins vs. Projetos Estruturais).
5. **Fornece Playbooks de Investigação** com comandos prontos do AWS CLI para validar métricas no Amazon CloudWatch e Compute Optimizer antes de qualquer ação destrutiva.

---

## Principais Funcionalidades

### 1. Ingestão e Desduplicação Canônica Inteligente
- Varre dinamicamente todos os arquivos `*.csv` de um diretório de entrada (`--input-dir`).
- Detecta e normaliza automaticamente codificações (`UTF-8`, `UTF-8-SIG`, `ISO-8859-1`) e delimitadores.
- Desduplica registros utilizando o **ARN canônico** como chave primária, com fallback para `Serviço:Tipo:Região:Identificador`.
- Registra a rastreabilidade completa de arquivos de origem (`source_files`) e a data mais recente (`LastReportedAt`).

### 2. Segregação de Governança Corporativa
- Detecta e segrega de forma automatizada componentes de segurança e conformidade da organização (AWS Control Tower, AWS Config, Security Hub, Prisma Cloud, CrowdStrike, IAM básico, SSM documents padrão).
- Separa esses recursos em abas e seções próprias para não sobrecarregar as equipes de sustentação de produto.

### 3. Inferência Topológica e Agrupamento de Aplicações
- Analisa tokens semânticos, prefixos, sufixos e relacionamentos estruturais para agrupar recursos em clusters de aplicação (ex.: *Canais Digitais*, *WordPress / Blog*, *Docker-dev*, *VDO / Promoção Digital*, *Elastic Beanstalk / Legado*).
- Mapeia o encadeamento arquitetural:
  $$\text{Application Load Balancers (ALBs)} \longrightarrow \text{Target Groups} \longrightarrow \text{Instâncias EC2} \longrightarrow \text{RDS / Subnets} \longrightarrow \text{Secrets / S3}$$
- Identifica instâncias e recursos não correlacionados para auditoria detalhada.

### 4. Motor de Regras e Recomendações FinOps
Avalia cada recurso contra heurísticas de custo e ociosidade, atribuindo uma sugestão consultiva fundamentada:
- **`Manter (Governança)`**: Componentes corporativos essenciais de segurança e auditoria.
- **`Manter (Em Operação)`**: Cargas ativas em produção ou desenvolvimento com aplicação mapeada.
- **`Investigar (Possível Órfão / Ocioso)`**: Recursos sem associação ativa (ex.: ALBs com proporção anormal, snapshots manuais residuais, Elastic IPs sem instância).
- **`Investigar (Possível Teste / Temporário)`**: Itens contendo tokens como `teste`, `temp`, `tmp`, `poc`, `demo` ou `lab`.

### 5. Análise Estratégica de Oportunidades FinOps
O módulo analítico dedicado estrutura os achados em três pilares estratégicos:
- **Pilar A (Padrões de Consumo & Agendamento):** Dispersão de recursos em regiões secundárias fora do escopo principal e identificação de cargas 24x7 elegíveis para desligamento programado em horários não úteis (*Instance Scheduler*).
- **Pilar B (Right-sizing & Superdimensionamento):** Diagnóstico de desproporção arquitetural (ex.: excesso de ALBs para poucas instâncias de computação) e oportunidades de redimensionamento de instâncias EC2 e bancos RDS.
- **Pilar C (Redução Direta de Custos):** Liberação de Elastic IPs desassociados, higienização de snapshots manuais antigos e descarte seguro de recursos temporários.

### 6. Detecção de Recursos Órfãos e Higienização de Nuvem
Auditoria aprofundada orientada a SRE, DevOps e Engenharia de Infraestrutura para detecção de resíduos técnicos e ativos desvinculados em 5 domínios críticos:
- **Armazenamento:** Volumes EBS desanexados (`status=available`) e snapshots manuais residuais (EBS e RDS) sem ciclo de expiração.
- **Rede & Conectividade:** Elastic IPs não associados gerando cobrança horária contínua, interfaces de rede (ENIs) soltas e Security Groups manuais sem vínculo.
- **Balanceamento de Carga:** Application Load Balancers (ALBs) ociosos e Target Groups vazios sem instâncias operacionais saudáveis.
- **Cache & Dados In-Memory:** Usuários IAM e ACLs do Amazon ElastiCache e MemoryDB residuais em regiões onde não há clusters ativos.
- **Segurança, Logs & Certificados:** Certificados digitais ACM sem associação e Log Groups do CloudWatch sem retenção de serviços desativados.

Apresenta metodologia clara de status:
- **`[CONFIRMADO ÓRFÃO]`**: Recursos com comprovação conclusiva de ausência de vínculo ou dependência ativa no inventário.
- **`[CANDIDATO A ÓRFÃO]`**: Recursos com forte evidência de ociosidade que requerem validação prévia de telemetria ou estado via playbook antes do descarte.

Cada categoria conta com **Playbooks de Higienização Executáveis (Playbooks 1 a 9)** com passos de validação (`Passo 1: Validação e Inspeção`), recomendações de segurança/backup (*guardrails*) e comandos de descarte seguro (`Passo 2: Remoção Segura`).

### 7. Auditoria e Correlação de Vulnerabilidades (PLA)
- Ingestão automatizada da planilha corporativa de Gestão de Vulnerabilidades (PLA) com validação das 52 colunas oficiais.
- Segregação estrita por conta AWS via normalização de IDs de 12 dígitos e resolução de aliases através do `accounts.json`, prevenindo vazamento de dados entre contas.
- Algoritmo de matching em cascata em 3 etapas (`asset_id` ➔ `arn_suffix` ➔ `name_or_hostname` ➔ `unmatched`) para correlação precisa com o inventário AWS.
- Cruzamento automático com a análise de recursos órfãos, sinalizando com alta prioridade ativos vulneráveis que são simultaneamente candidatos a descarte (remediação imediata por eliminação).
- Geração da pasta de trabalho analítica `output/spreadsheets/<conta>/relatorio_vulnerabilidades_<conta>.xlsx` composta por 3 abas executivas e operacionais (`Dashboard Executivo`, `Correlação Inventário AWS`, `Vulnerabilidades Detalhadas`).

---

## Arquitetura e Fluxo do Pipeline

```mermaid
flowchart TD
    A["Exportações CSV (*.csv)"] --> B["Ingestão e Desduplicação<br/>(src/ingestion.py)"]
    B --> C["Correlação e Topologia<br/>(src/correlator.py)"]
    C --> D["Motor de Regras FinOps<br/>(src/finops.py)"]
    D --> E["InventoryReportData<br/>(Modelo Canônico)"]
    
    E --> F["Planilha Geral Inventário (.xlsx)<br/>(src/exporters/excel.py)"]
    E --> G["Relatório Técnico (.md)<br/>(src/exporters/markdown.py)"]
    E --> H["Análise Estratégica FinOps<br/>(src/finops_analyzer.py)"]
    E --> M["Detecção de Recursos Órfãos<br/>(src/orphan_analyzer.py)"]
    E --> R["Topologia de Aplicações & Ownership<br/>(src/topology_analyzer.py)"]
    
    PLA["Relatório PLA (*.xlsx)"] --> VULN["Correlação de Vulnerabilidades<br/>(src/vulnerability_analyzer.py)"]
    E & M --> VULN
    VULN --> VX["Planilha de Vulnerabilidades (.xlsx)<br/>(src/exporters/vulnerability_excel.py)"]

    SNAP["Snapshots JSON + Catálogo EOL"] --> MOD["Auditoria EOL & Modernização<br/>(src/modernization_analyzer.py)"]
    E & M & VULN --> MOD
    MOD --> MR["Relatório Modernização (.md)<br/>(src/exporters/modernization_report.py)"]
    MOD --> MX["Planilha Modernização (.xlsx)<br/>(src/exporters/modernization_excel.py)"]

    H & M & E --> AP["Compilador Plano de Ação FinOps<br/>(src/finops_action_plan.py)"]
    AP --> F
    AP --> F2["Planilha Plano de Ação FinOps (.xlsx)<br/>(src/exporters/excel.py)"]

    H --> I["Relatório de Oportunidades FinOps (.md)<br/>(src/exporters/finops_report.py)"]
    M --> N["Relatório de Recursos Órfãos (.md)<br/>(src/exporters/orphan_report.py)"]
    R --> S["Relatório de Arquitetura de Aplicações (.md)<br/>(src/exporters/topology_report.py)"]
    R -.-> F

    E & R & H & M & AP & MOD & VULN --> CONS["Consolidador Multi-Fonte<br/>(src/consolidated_analyzer.py)"]
    CONS --> CR["Relatório Consolidado (.md)<br/>(src/exporters/consolidated_report.py)"]
    CONS --> CE["Planilha de Controle (.xlsx)<br/>(src/exporters/consolidated_excel.py)"]

    F --> J["output/spreadsheets/<conta>/inventario_<conta>.xlsx"]
    F2 --> J2["output/spreadsheets/<conta>/plano_acao_finops_<conta>.xlsx"]
    VX --> J3["output/spreadsheets/<conta>/relatorio_vulnerabilidades_<conta>.xlsx"]
    MX --> J4["output/spreadsheets/<conta>/relatorio_modernizacao_<conta>.xlsx"]
    CE --> J5["output/spreadsheets/<conta>/controle_recursos_<conta>.xlsx"]
    G --> K["output/markdowns/<conta>/relatorio_<conta>.md"]
    I --> L["output/markdowns/<conta>/relatorio_oportunidades_finops_<conta>.md"]
    N --> O["output/markdowns/<conta>/relatorio_recursos_orfaos_<conta>.md"]
    S --> T["output/markdowns/<conta>/relatorio_arquitetura_aplicacoes_<conta>.md"]
    MR --> KM["output/markdowns/<conta>/relatorio_modernizacao_<conta>.md"]
    CR --> KC["output/markdowns/<conta>/relatorio_consolidado_<conta>.md"]

    K & L & O & T & KM & KC --> P["Conversor Word (.docx)<br/>(src/exporters/docx_report.py)"]
    P --> Q["output/docs/<conta>/relatorio_*.docx<br/>(incl. relatorio_consolidado_<conta>.docx)"]
    P -.-> U["Renderizador de Diagramas<br/>(src/exporters/diagram_renderer.py)"]
    U -.-> V["output/diagrams/<conta>/*.png"]
```

---

## Estrutura do Repositório

```text
resources multicanais/
├── accounts.json                  # Mapeamento oficial de IDs de conta AWS -> Nomes amigáveis
├── catalog/                       # Catálogo declarativo de aplicações e governança
│   └── applications.json          # Squads, tech leads/owners, criticidade e match patterns
├── contas/
│   └── multicanais-dev/           # CSVs exportados da conta AWS analisada
├── docs/
│   └── superpowers/
│       ├── plans/                 # Planos de implementação detalhados
│       └── specs/                 # Especificações técnicas e funcionais
├── output/                        # Artefatos gerados pelo pipeline (organizados por tipo e conta)
│   ├── spreadsheets/<conta>/      # Planilhas Excel geradas (.xlsx)
│   │   ├── inventario_<conta>.xlsx
│   │   ├── plano_acao_finops_<conta>.xlsx  # Planilha dedicada de Plano de Ação FinOps & Descarte
│   │   ├── relatorio_vulnerabilidades_<conta>.xlsx # Auditoria e correlação de vulnerabilidades PLA (3 abas)
│   │   ├── relatorio_modernizacao_<conta>.xlsx     # Auditoria de defasagem tecnológica (EOL) e modernização
│   │   └── controle_recursos_<conta>.xlsx          # Planilha consolidada de controle por recurso com dropdowns (4 abas)
│   ├── markdowns/<conta>/         # Relatórios executivos e técnicos em Markdown (.md)
│   │   ├── relatorio_<conta>.md
│   │   ├── relatorio_oportunidades_finops_<conta>.md
│   │   ├── relatorio_recursos_orfaos_<conta>.md
│   │   ├── relatorio_arquitetura_aplicacoes_<conta>.md
│   │   ├── relatorio_modernizacao_<conta>.md
│   │   └── relatorio_consolidado_<conta>.md
│   ├── docs/<conta>/              # Relatórios formatados para Word (.docx)
│   │   ├── relatorio_<conta>.docx
│   │   ├── relatorio_oportunidades_finops_<conta>.docx
│   │   ├── relatorio_recursos_orfaos_<conta>.docx
│   │   ├── relatorio_arquitetura_aplicacoes_<conta>.docx
│   │   ├── relatorio_modernizacao_<conta>.docx
│   │   └── relatorio_consolidado_<conta>.docx
│   └── diagrams/<conta>/          # Diagramas de arquitetura renderizados em imagem (.png)
│       └── diagrama_arquitetura_<conta>_<app>.png
├── src/
│   ├── __init__.py
│   ├── main.py                    # Entrypoint CLI do pipeline
│   ├── account_resolver.py        # Resolução e inferência de IDs e nomes de conta
│   ├── consolidated_analyzer.py   # Consolidação multi-fonte de uso vs. remoção, risco, impacto e prioridade
│   ├── consolidated_models.py     # Modelos e constantes canônicas do relatório consolidado e controle
│   ├── models.py                  # Modelos de dados e Dataclasses
│   ├── ingestion.py               # Leitura, parsing e deduplicação canônica
│   ├── correlator.py              # Extração de tokens, agrupamento e topologia
│   ├── finops.py                  # Heurísticas de classificação FinOps por recurso
│   ├── finops_action_plan.py      # Compilação unificada do plano de ação FinOps e cálculo de economia individual
│   ├── finops_analyzer.py         # Análise de oportunidades, estimativas e playbooks
│   ├── orphan_analyzer.py         # Auditoria de recursos órfãos nos 5 domínios e playbooks
│   ├── topology_analyzer.py       # Motor de classificação em camadas, resolução de ownership e grafo de conexões
│   ├── vulnerability_models.py    # Dataclasses, PLA_OFFICIAL_HEADERS (52 colunas) e helpers de severidade/booleanos
│   ├── vulnerability_analyzer.py  # Ingestão do PLA, filtro por conta e correlação em cascata
│   └── exporters/
│       ├── __init__.py
│       ├── consolidated_excel.py  # Geração da planilha de controle consolidado por recurso com dropdowns
│       ├── consolidated_report.py # Geração do relatório executivo consolidado em Markdown
│       ├── diagram_renderer.py    # Compilação e renderização híbrida de diagramas Mermaid -> PNG (mmdc / Kroki / fallback)
│       ├── excel.py               # Geração de workbooks Excel estilizados (Inventário completo e Plano de Ação autônomo)
│       ├── finops_report.py       # Geração do relatório executivo de FinOps
│       ├── markdown.py            # Geração do relatório técnico de inventário
│       ├── orphan_report.py       # Geração do relatório de recursos órfãos
│       ├── topology_report.py     # Geração do relatório executivo/técnico de topologia com diagramas Mermaid
│       ├── docx_report.py         # Conversão e estilização executiva em Word (.docx) com diagramas visuais
│       └── vulnerability_excel.py # Geração do workbook de correlação de vulnerabilidades PLA (3 abas)
├── tests/                         # Suite de testes unitários e de integração (188 testes)
│   ├── fixtures/
│   │   ├── __init__.py
│   │   └── pla_synthetic.py       # Gerador de planilhas PLA sintéticas (create_synthetic_pla_xlsx) para testes
│   ├── test_account_resolver.py
│   ├── test_consolidated_analyzer.py
│   ├── test_consolidated_exporters.py
│   ├── test_consolidated_models.py
│   ├── test_correlator.py
│   ├── test_diagram_renderer.py
│   ├── test_docx_exporter.py
│   ├── test_e2e.py
│   ├── test_excel_exporter.py
│   ├── test_finops.py
│   ├── test_finops_action_plan.py
│   ├── test_finops_analyzer.py
│   ├── test_finops_report_exporter.py
│   ├── test_ingestion.py
│   ├── test_markdown_exporter.py
│   ├── test_models.py
│   ├── test_orphan_analyzer.py
│   ├── test_orphan_report_exporter.py
│   ├── test_topology_analyzer.py
│   ├── test_topology_models.py
│   ├── test_topology_report_exporter.py
│   ├── test_vulnerability_analyzer.py
│   ├── test_vulnerability_excel.py
│   └── test_vulnerability_models.py
└── README.md
```

---

## Pré-requisitos e Instalação

### Pré-requisitos
- **Python 3.10 ou superior** (compatível e testado até Python 3.15).
- Gerenciador de pacotes `pip`.

### Instalação

1. Clone ou acesse o diretório do repositório:
   ```bash
   cd "resources multicanais-dev"
   ```

2. (Opcional, porém recomendado) Crie e ative um ambiente virtual:
   ```bash
   # Windows (PowerShell)
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1

   # Linux / macOS
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Instale as dependências necessárias:
   ```bash
   pip install openpyxl python-docx pytest
   ```

> [!NOTE]
> O projeto utiliza prioritariamente a biblioteca padrão do Python (`csv`, `re`, `pathlib`, `argparse`, `dataclasses`, `datetime`). As dependências externas para execução do pipeline são o `openpyxl` (geração de planilhas Excel formatadas) e o `python-docx` (geração de documentos Word `.docx`). O `pytest` é utilizado para execução da suite de testes.

---

## Como Utilizar

### Parâmetros de Linha de Comando

A ferramenta é executada via módulo Python através do comando:

```bash
python -m src.main [opções]
```

| Parâmetro | Tipo | Padrão | Descrição |
| :--- | :--- | :--- | :--- |
| `--input-dir` | String | `./` | Caminho do diretório contendo os arquivos CSV exportados da AWS (para execução em conta única). |
| `--accounts-dir` | String | `""` | Diretório raiz contendo subpastas de contas AWS (cada uma com seus CSVs) para processamento em lote de múltiplas contas. |
| `--output-dir` | String | `./output` | Diretório raiz onde os relatórios e planilhas gerados serão gravados, organizados em subpastas por tipo e conta (`output/<tipo>/<conta>/`). |
| `--account` | String | `""` | Identificador ou apelido da conta AWS. Se omitido, é detectado automaticamente a partir da coluna `Conta da AWS` dos CSVs. |
| `--catalog` | String | `""` | Caminho para o catálogo declarativo de aplicações e governança (ex.: `catalog/applications.json`). Se omitido, o pipeline busca automaticamente por `catalog/applications.json` ou `applications.json`. |
| `--vulnerabilities-file` | String | `""` | Caminho para o arquivo XLSX de vulnerabilidades da PLA (Planilha de Levantamento de Vulnerabilidades) para correlação cruzada com o inventário AWS. |
| `--offline-eol` | Flag | `False` | Executa a auditoria de defasagem tecnológica (EOL) em modo estritamente offline, utilizando apenas o cache local (`catalog/eol_cache.json`) e o baseline embutido (`catalog/eol_baseline.json`). |
| `--eol-policy` | String | `""` | Caminho para o arquivo JSON de política tecnológica e versões corporativas homologadas (padrão: `catalog/tech_policy.json`). |
| `--no-diagram-images` | Flag | `False` | Desabilita a renderização de imagens para os diagramas de arquitetura, preservando a sintaxe textual Mermaid em modo estritamente offline. |

---

### Exemplos de Execução

#### Exemplo 1: Execução Padrão com Diretório de Conta
Processa todos os CSVs da pasta `contas/multicanais-dev` e salva os relatórios na pasta padrão `output/`:

```bash
python -m src.main --input-dir "./contas/multicanais-dev"
```

#### Exemplo 2: Personalizando Diretório de Saída e Nome da Conta
Permite especificar um diretório de saída customizado e forçar a identificação da conta para titulação dos relatórios:

```bash
python -m src.main --input-dir "./contas/multicanais-dev" --output-dir "./output/relatorios-nov" --account "multicanais-dev"
```

#### Exemplo 3: Auditoria em Nova Conta AWS
Para processar outra conta AWS, basta colocar os CSVs exportados em uma nova pasta (ex.: `contas/conta-producao`) e executar:

```bash
python -m src.main --input-dir "./contas/conta-producao" --output-dir "./output" --account "conta-producao"
```

#### Exemplo 4: Auditoria Enriquecida com Catálogo de Aplicações
Permite especificar explicitamente um arquivo de catálogo de governança para enriquecimento de squads, tech leads/owners e criticidade:

```bash
python -m src.main --input-dir "./contas/multicanais-dev" --catalog "./catalog/applications.json"
```

#### Exemplo 5: Execução em Modo Estritamente Offline (Sem Renderização de Imagens)
Para ambientes corporativos isolados sem conexão à internet ou para acelerar execuções locais sem geração de imagens gráficas:

```bash
python -m src.main --input-dir "./contas/multicanais-dev" --no-diagram-images
```

#### Exemplo 6: Auditoria e Correlação de Vulnerabilidades PLA (Conta Única)
Correlaciona as vulnerabilidades da planilha corporativa PLA (mantida em diretório **externo** ao repositório Git) com o inventário da conta selecionada:

```bash
python -m src.main --input-dir "./contas/multicanais-dev" --vulnerabilities-file "C:\caminho\externo\pla-vulnerabilidades.xlsx"
```

#### Exemplo 7: Processamento em Lote para Todas as Contas com Vulnerabilidades PLA
Processa sequencialmente todas as contas presentes no diretório raiz de contas (`contas/`), filtrando as vulnerabilidades de cada conta com isolamento estrito a partir de um arquivo PLA armazenado **fora** do repositório:

```bash
python -m src.main --accounts-dir "./contas" --vulnerabilities-file "C:\caminho\externo\pla-vulnerabilidades.xlsx" --no-diagram-images
```

#### Exemplo 8: Auditoria de Defasagem Tecnológica (EOL) em Modo Offline com Política Customizada
Executa a auditoria de versões e EOL sem chamadas HTTP externas, aplicando uma política corporativa de versões aprovadas:

```bash
python -m src.main --input-dir "./contas/multicanais-dev" --offline-eol --eol-policy "./catalog/tech_policy.json" --no-diagram-images
```

---

### Formato dos Arquivos de Entrada

A ferramenta processa automaticamente qualquer exportação CSV oriunda de:
- **AWS Resource Groups & Tag Editor** (exportações completas ou parciais por região).
- **Consoles de Serviços Específicos** (ex.: listagem de EC2, RDS, ElastiCache, Secrets Manager, CloudFormation, CloudWatch, S3, MemoryDB, ACM).

Colunas padrão reconhecidas automaticamente:
- `Identificador` ou `Identifier`
- `Nome` ou `Name`
- `ARN`
- `Tipo de recurso` ou `Resource type`
- `Região` ou `Region`
- `Conta da AWS` ou `AWS Account`
- `Relatado pela última vez` ou `Last reported at`
- `Tags`

---

## Entregáveis Gerados

Após a execução, o pipeline entrega os seguintes artefatos estruturados na hierarquia `output/<tipo>/<conta>/`:

| Arquivo | Formato | Público-Alvo | Conteúdo Principal |
| :--- | :--- | :--- | :--- |
| `spreadsheets/<conta>/inventario_<conta>.xlsx` | Planilha Excel | Engenharia & Operações | Pasta de trabalho interativa com formatação visual, filtros automáticos e abas estruturadas:<br>• **Resumo Executivo** (Métricas consolidadas de inventário e governança)<br>• **Plano de Ação FinOps** (Aba prioritária inserida como aba 2 logo após o Resumo Executivo com a lista compilada de recursos para otimização e descarte, ordenada por economia mensal USD/mês, cards de KPI no topo e colunas editáveis para governança de squad)<br>• **Topologia & Arquitetura** (Mapeamento de componentes por camada funcional, squads, owners, criticidade e relações upstream/downstream)<br>• **Aplicações Mapeadas** (Agrupamento por aplicação)<br>• **Inventário Completo** (Todos os recursos com colunas editáveis: *Decisão do Time*, *Responsável*, *Observações*)<br>• **Governança e Segurança** (Isolamento de Control Tower, Prisma, etc.)<br>• **Oportunidades FinOps** (Itens sinalizados para auditoria) |
| `spreadsheets/<conta>/plano_acao_finops_<conta>.xlsx` | Planilha Excel | FinOps, Gestão & Squads | Planilha Executiva e Operacional de Plano de Ação FinOps com lista compilada de recursos (órfãos + oportunidades), ordenados por maior economia mensal (USD/mês), KPIs executivos no cabeçalho e colunas editáveis para governança da squad (*Decisão do Time*, *Responsável Técnico / Squad*, *Status da Ação*, *Observações & Justificativas*). |
| `spreadsheets/<conta>/relatorio_vulnerabilidades_<conta>.xlsx` | Planilha Excel | Segurança da Informação, SecOps & Liderança Técnica | Planilha dedicada de Auditoria de Vulnerabilidades PLA composta por 3 abas:<br>• **Dashboard Executivo** (Cards de KPIs, distribuição percentual por Severidade GV, status de correlação no inventário, Top 10 vulnerabilidades e Top serviços AWS)<br>• **Correlação Inventário AWS** (Visão consolidada por ativo único com 18 colunas, severidade máxima, ativos expostos e responsáveis técnicos)<br>• **Vulnerabilidades Detalhadas** (Todas as ocorrências individuais da conta preservando as 52 colunas oficiais do PLA enriquecidas com 5 colunas analíticas no início da tabela). |
| `spreadsheets/<conta>/relatorio_modernizacao_<conta>.xlsx` | Planilha Excel | Arquitetura, Engenharia, SRE & Liderança Técnica | Planilha de Auditoria de Defasagem Tecnológica (EOL) e Modernização composta por até 4 abas:<br>• **Resumo Executivo** (Cards de KPIs e distribuição por status EOL)<br>• **Componentes e Versões** (Matriz consolidada com versão atual, data EOL, alvo recomendado LTS/Política, versão estável posterior, caminho de upgrade e sobreposição com recursos órfãos)<br>• **Investigação Manual** (Ativos sensíveis sem versão inferida associados a playbooks `PLAY-MOD-*`)<br>• **Pacotes SO (PLA)** *(condicional, quando houver pacotes secundários via PLA)* (Agrupamento de pacotes vulneráveis do sistema operacional detectados via PLA). |
| `spreadsheets/<conta>/controle_recursos_<conta>.xlsx` | Planilha Excel | Squads, Arquitetura, FinOps, SecOps & Diretoria | Planilha de Controle Consolidado por Recurso para governança operacional e validação com equipes, composta por 4 abas:<br>• **Dashboard Executivo** (Cards de KPI e fórmulas dinâmicas `COUNTIF`/`COUNTA` acompanhando o % validado com as equipes)<br>• **Controle de Recursos** (24 colunas unificando inventário, topologia/squad, status de uso vs. remoção, prioridade P1–P4, risco, impacto, economia mensal, EOL, PLA e colunas editáveis com dropdowns de validação: `Validado com a Equipe?` [`Sim`/`Não`] e `Decisão Final`)<br>• **Recomendações Priorizadas** (Iniciativas consolidadas ordenadas por prioridade, risco e economia)<br>• **Governança Corporativa** (Baseline segregado de segurança/auditoria). |
| `markdowns/<conta>/relatorio_<conta>.md` | Markdown | Liderança Técnica & Arquitetura | Relatório técnico com sumário executivo, tabela de topologia por aplicação, distribuição geográfica de recursos e catálogo de cargas de computação. |
| `markdowns/<conta>/relatorio_oportunidades_finops_<conta>.md` | Markdown | FinOps, Gestão & Diretoria | Relatório executivo com scorecards de economia estimada (mensal e anual), matriz de priorização (*Quick Wins* vs. *Projetos Estruturais*), detalhamento por pilar e playbooks copiáveis do AWS CLI. |
| `markdowns/<conta>/relatorio_recursos_orfaos_<conta>.md` | Markdown | SRE, DevOps & Infraestrutura | Relatório executivo de higienização de nuvem contendo Scorecard de desperdício mensal e anualizado, matriz de esforço x impacto, tabelas de recursos órfãos segregadas pelos 5 domínios e playbooks operacionais executáveis em Bash/AWS CLI (Playbooks 1 a 9). |
| `markdowns/<conta>/relatorio_arquitetura_aplicacoes_<conta>.md` | Markdown | Arquitetura, Liderança Técnica & Squads | Relatório executivo e técnico de arquitetura com scorecard de cobertura de governança, matriz consolidada de squads/owners/criticidade, diagramas visuais Mermaid (`flowchart LR`) por aplicação e matriz de dependências upstream/downstream. |
| `markdowns/<conta>/relatorio_modernizacao_<conta>.md` | Markdown | Arquitetura, Engenharia & Gestão | Relatório consultivo de defasagem tecnológica (EOL) e caminhos de modernização, incluindo status da coleta EOL, divergências entre fontes, matriz de componentes, ativos pendentes de investigação e playbooks de coleta AWS CLI. |
| `markdowns/<conta>/relatorio_consolidado_<conta>.md` | Markdown | Diretoria, Arquitetura, FinOps, SecOps & Squads | Relatório Executivo Consolidado de Discovery & Governança com scorecard unificado, separação explícita entre recursos em uso vs. elegíveis para remoção/desativação, recomendações priorizadas (P1–P4) por risco/impacto/economia e guia de validação com squads. |
| `docs/<conta>/relatorio_*.docx` | Documento Word (.docx) | Gestão, Chamados & E-mails | Versões formatadas em `.docx` de todos os 6 relatórios executivos e técnicos salvos na subpasta `output/docs/<conta>/` (Inventário Técnico, Oportunidades FinOps, Recursos Órfãos, Topologia de Arquitetura, Modernização/EOL e Relatório Consolidado de Discovery `relatorio_consolidado_<conta>.docx`), com tabelas estilizadas, títulos corporativos e diagramas de arquitetura incorporados visualmente como imagens em alta resolução centralizadas com legendas padronizadas (utilizando motor híbrido de resolução: local `mmdc` ➔ Kroki / Mermaid.ink via `urllib` ➔ fallback textual gracioso). |
| `diagrams/<conta>/diagrama_arquitetura_<conta>_<app>.png` | Imagem PNG | Arquitetura, Wikis & Diretoria | Imagens em PNG de alta resolução dos fluxos e topologias de arquitetura por aplicação, prontas para inclusão em apresentações executivas (PowerPoint), documentações corporativas (Confluence/Notion) ou anexos em chamados técnicos. |

---

## Metodologia, Coleta de Dados e Guia de Defesa dos Resultados

Esta seção documenta a rastreabilidade metodológica do pipeline, fornecendo justificativas técnicas e respostas diretas para apoiar discussões com pares técnicos, arquitetos, auditores e liderança financeira.

### 1. De onde vêm os dados brutos e por que o modelo é Offline-First?

- **Fonte dos Dados:** O pipeline processa arquivos CSV gerados pelo **AWS Resource Groups & Tag Editor** (exportações globais ou segmentadas por região) e por consoles de serviços nativos (EC2, RDS, ElastiCache, Secrets Manager, etc.).
- **Por que Offline-First?**
  1. **Segurança Máxima e Sem Permissões de IAM:** A análise não exige credenciais ativas de nuvem (`AWS_ACCESS_KEY_ID`), chaves de API ou permissões de leitura/escrita na infraestrutura durante a execução.
  2. **Sem Custos Adicionais de API:** Não gera chamadas de API tarifadas nem concorrência com limites de *throttling* do AWS CloudTrail ou AWS Config.
  3. **Auditabilidade e Reprodutibilidade:** Como os arquivos de entrada são estáticos e versionáveis, a análise pode ser reproduzida a qualquer momento, servindo como evidência temporal de conformidade.
- **Fusão e Desduplicação Canônica:**
  - O Tag Editor possui limitação de 1.000 itens por consulta, forçando equipes a exportar múltiplos arquivos CSV.
  - O pipeline varre todos os CSVs da pasta (`--input-dir`) sob múltiplos encodings (`utf-8-sig`, `utf-8`, `iso-8859-1`, `cp1252`).
  - Utiliza o `ARN` (ou a chave composta `serviço:tipo_de_recurso:região:identificador`) como chave primária de desduplicação.
  - Funde atributos mantendo a data mais recente (`LastReportedAt`), recuperando tags ausentes em exports parciais e extraindo o nome amigável do recurso (`resource_name`), ocultando hashes opacos (ex.: `i-090...`).

### 2. De onde saem os valores monetários (USD) e como defendê-los?

> [!IMPORTANT]
> A ferramenta **não** se conecta ao AWS Cost Explorer em tempo de execução. Os valores monetários representam um **modelo de inferência paramétrica**, calibrado com os preços públicos de lista da AWS para as regiões primárias (`ca-central-1` e `sa-east-1`) e premissas conservadoras de ambientes de desenvolvimento.

Ao ser questionado sobre como os valores foram obtidos, utilize os seguintes fundamentos:
- **Tarifas Fixas Oficiais da AWS:**
  - **ALB (Application Load Balancer):** Tarifa horária fixa de $0.0225/h a $0.025/h + LCUs mínimas de baseline ≈ **$22.50 / mês**. Cada ALB extra além do pool compartilhado de redundância (2 ALBs) gera esse custo fixo independentemente do tráfego.
  - **Elastic IP (IPv4 Público):** Tarifa oficial da AWS para endereços IPv4 não associados a instâncias em execução ($0.005/h × 730h ≈ **$3.65 / mês por IP**).
- **Premissas Médias Conservadoras (Ambiente Dev/Homologação):**
  - **Volumes EBS Desanexados:** Volume padrão GP3/GP2 de desenvolvimento (~100 GB × $0.08/GB-mês ≈ **$8.00 / mês**). Na AWS, o faturamento do storage alocado é integral mesmo com o volume no estado `available` (desanexado).
  - **Snapshots Manuais EBS:** Custo de armazenamento EBS Snapshot ($0.05/GB-mês na AWS) para snapshot incremental médio de dev (~50 GB ≈ **$2.50 / mês**).
  - **Snapshots Manuais RDS:** Custo de snapshot relacional (~100 GB a $0.095/GB-mês deduzida franquia gratuita ≈ **$5.00 / mês**).
  - **Recursos Temporários e Testes Abandonados:** Média ponderada de resíduos descartáveis com termos `teste`, `tmp`, `poc`, `demo` (~**$8.00 / mês**).
  - **Dispersão em Regiões Secundárias:** Custo residual unitário de micro-recursos criados fora do escopo homologado (~**$1.50 / mês**).
- **Regime Comercial 24x7 (Instance Scheduler):**
  - Uma instância EC2 dev típica (`t3.medium`/`t4g.medium`) custa ~$35.00/mês.
  - Uma instância RDS dev típica (`db.t3.medium`) custa ~$55.00/mês.
  - Em execução contínua, são 720h/mês. O regime comercial (desligamento automático das 20h às 08h e fins de semana inteiros) reduz a operação para ~220h/mês, proporcionando **~60% de economia direta** na fração horária de computação.

### 3. Como a aplicação sabe que um recurso é Órfão?

A identificação de recursos órfãos é processada pelo módulo `src/orphan_analyzer.py` e abrange 5 domínios arquiteturais (Armazenamento, Rede & Conectividade, Balanceamento de Carga, Cache & Dados In-Memory e Segurança/Logs).

O pipeline divide o nível de certeza em duas categorias para garantir total rigor técnico:

1. **`[CONFIRMADO ÓRFÃO]` (Certeza Lógica Conclusiva):**
   - O próprio inventário estático correlacionado comprova que o recurso não possui dependências ativas.
   - *Exemplo prático:* Usuários e Listas de Controle de Acesso (ACLs) do Amazon MemoryDB ou ElastiCache criados em regiões onde o inventário canônico comprova que não existe **nenhum** cluster ativo de cache provisionado. O descarte possui risco operacional praticamente nulo.
2. **`[CANDIDATO A ÓRFÃO]` (Evidência Estrutural com Necessidade de Validação):**
   - Recursos que se encontram isolados ou em estado típico de ociosidade, mas cuja confirmação definitiva depende de telemetria em tempo de execução que não consta em CSVs estáticos do Tag Editor.
   - *Exemplos práticos:*
     - *Volumes EBS:* Constam no inventário, mas o CSV estático não expõe se o status de anexo é `in-use` ou `available`.
     - *Elastic IPs:* Endereços alocados na conta, com necessidade de checar se `NetworkInterfaceId` está nulo.
     - *Application Load Balancers & Target Groups:* Provisionados em dev, exigindo confirmação de se a métrica `RequestCount` zerou nos últimos 14 dias ou se os alvos estão saudáveis.
     - *Security Groups:* Grupos criados manualmente (excluindo o SG `default`), exigindo confirmação de ausência de ENIs vinculadas.
     - *Log Groups:* Grupos de log sem retenção definida (*Never Expire*), retendo dados perpetuamente.
   - **Por que a ferramenta não exclui nem rotula sumariamente como lixo?** Porque ambientes corporativos exigem prudência. Para cada candidato, a ferramenta anexa o comando exato de inspeção do AWS CLI no playbook para confirmação antes de qualquer exclusão.

### 4. Como são identificadas as Oportunidades de FinOps?

O módulo `src/finops_analyzer.py` avalia os recursos cruzando a topologia inferida com 3 pilares de otimização de nuvem:

| Pilar FinOps | Critério de Detecção | Justificativa Técnica e Estratégica |
| :--- | :--- | :--- |
| **Padrões de Consumo & Anomalias** | • **Dispersão Geográfica:** Recursos criados fora das regiões oficiais do projeto (`ca-central-1` e `sa-east-1`).<br>• **Execução Contínua 24x7:** Ambientes de teste/dev com instâncias EC2 e RDS ligadas ininterruptamente (720h/mês). | Ambientes de desenvolvimento não devem manter recursos ativos em regiões secundárias sem aprovação. Desligar instâncias fora do expediente comercial via AWS Instance Scheduler evita desperdício de até 60% do custo computacional. |
| **Superdimensionamento & Right-sizing** | • **Desproporção ALB vs. EC2:** Razão desbalanceada de balanceadores para instâncias (ex.: 9 ALBs para 2 EC2s).<br>• **Subutilização de Computação:** Instâncias EC2 operando em famílias legadas ou superdimensionadas. | Cada ALB possui custo fixo mensal. Várias aplicações web de menor tráfego podem compartilhar um único ALB através de regras de roteamento baseadas em Host/Path. Instâncias x86 antigas podem migrar para AWS Graviton (`t4g`). |
| **Redução Direta de Custos** | • **Resíduos e Endereços Ociosos:** Elastic IPs alocados e volumes EBS desanexados.<br>• **Nomenclatura de Teste:** Recursos contendo `teste`, `temp`, `poc`, `demo`, `dummy` ou `sample` no identificador. | Recursos descartáveis criados pontualmente para testes de engenharia tendem a ser esquecidos após o término da validação, gerando acúmulo financeiro contínuo. |

### 5. Guia Rápido de Respostas / FAQ para Alinhamentos Técnicos

Ao apresentar o relatório para outros times ou lideranças, utilize esta tabela de consulta rápida:

| Dúvida Comum / Questionamento | Resposta Oficial e Procedimento Recomendado |
| :--- | :--- |
| *"A ferramenta vai apagar ou alterar algum recurso da AWS?"* | **Não.** O pipeline é 100% analítico e opera em modelo *read-only offline*. Nenhuma modificação é feita na infraestrutura. Todas as ações dependem de aprovação humana e execução manual via playbooks. |
| *"Esses valores em dólares batem exatamente com a nossa fatura da AWS?"* | **Não necessariamente.** Os valores apresentados são estimativas paramétricas baseadas nos preços públicos de lista da AWS (*On-Demand list price*). Eles não consideram descontos de *Savings Plans*, *Reserved Instances*, créditos promocionais da AWS ou impostos locais (ex.: retenções tributárias no Brasil). Devem ser usados para priorização de esforço e cálculo de ordem de grandeza de ROI. |
| *"Como saber se um recurso com nome 'teste' realmente pode ser apagado?"* | O relatório classifica esses itens com status `[NECESSITA ANÁLISE]`. No arquivo Excel entregue (`inventario_<conta>.xlsx`), a equipe técnica tem as colunas dedicadas **Decisão do Time**, **Responsável** e **Observações** para auditar e registrar a finalidade de cada item. |
| *"Por que tantos recursos aparecem como 'Candidato a Órfão' em vez de confirmados?"* | Trata-se de um mecanismo de segurança (*guardrail*). Como a exportação CSV do Tag Editor não traz telemetria em tempo real (como métricas de CPU/rede do CloudWatch ou status de anexo em milissegundos), marcar como "candidato" evita falsos positivos e orienta o time a rodar o comando CLI fornecido antes de agir. |
| *"Como garantir que um snapshot ou volume não seja excluído por engano?"* | Todos os playbooks do pipeline incluem uma etapa mandatória de segurança (*Guardrail*), instruindo a criação de snapshot preventivo ou validação de backup antes de qualquer exclusão definitiva. |

---

## Modelo de Inferência e Cálculo de Valores Monetários

Como a ferramenta opera em modelo **offline-first** (sem conexão direta com o AWS Cost Explorer ou faturamento em tempo de execução), ela utiliza um **motor de inferência paramétrica** calibrado com a tabela pública de preços da AWS e premissas conservadoras de ambientes de desenvolvimento e homologação.

Esse modelo permite que a liderança e os engenheiros visualizem imediatamente a ordem de grandeza do desperdício financeiro e priorizem esforços com base no retorno sobre o investimento (ROI).

### 1. Tabela de Heurísticas e Fórmulas de Economia

| Oportunidade / Recurso | Pilar | Fórmula de Economia Mensal (USD) | Premissas e Justificativa de Precificação |
| :--- | :--- | :--- | :--- |
| **Consolidação de ALBs Excedentes** | Superdimensionamento | `max(0, qtd_albs - 2) × $22.50` | Na AWS, cada Application Load Balancer possui tarifa horária fixa de ~$0.0225/h a $0.025/h (~$20 a $25/mês fixo). O modelo assume redundância base de 2 ALBs compartilhados (roteamento por Host/Path). |
| **Agendamento Noturno 24x7 (Instance Scheduler)** | Padrões de Consumo | `[(qtd_ec2 × $35.00) + (qtd_rds × $55.00)] × 60%` | Considera custo médio mensal de cargas de dev (instâncias EC2 `t3/t4g` a ~$35/mês e instâncias RDS a ~$55/mês em 720h/mês). O desligamento programado em regime comercial (desligamento noturno e aos fins de semana = ~220h/mês) proporciona ~60% de redução nas horas tarifadas. |
| **Right-sizing de Computação EC2** | Superdimensionamento | `qtd_ec2 × $20.00` | Economia média projetada ao realizar o *downsizing* em um degrau de família de instância ou migrar para instâncias baseadas no processador ARM AWS Graviton (`t4g`), que entregam até 20% a 40% de redução de custo com alta performance. |
| **Elastic IPs Desassociados / Ociosos** | Redução de Custos | `qtd_eips × $3.65` | Política oficial da AWS de tarifação para endereços IPv4 públicos e EIPs não associados a instâncias em execução ($0.005/hora × 730 horas/mês ≈ $3.65/mês por IP). |
| **Snapshots Manuais e Retenção Residual** | Redução de Custos | `qtd_snapshots × $5.00` | Custo de armazenamento EBS Snapshot ($0.05/GB-mês na AWS) assumindo volumes médios incrementais de desenvolvimento de ~100 GB retidos sem política automatizada de expiração via AWS Backup. |
| **Dispersão em Regiões Secundárias** | Padrões de Consumo | `qtd_recursos_acionaveis_fora_nucleo × $1.50` | Custo residual unitário ponderado de manutenção de recursos órfãos (endpoints de VPC, pequenos volumes, security groups, logs) em regiões geográficas fora do escopo homologado do projeto. |
| **Recursos Temporários e de Teste** | Redução de Custos | `qtd_recursos_teste × $8.00` | Custo residual médio ponderado por recurso descartável abandonado identificado por convenções de nomenclatura (`teste`, `tmp`, `poc`, `demo`, `lab`). |

### 2. Projeção Anualizada e Totalização

O consolidado financeiro do scorecard executivo é calculado pela soma das oportunidades ativas:

$$\text{Economia Mensal Estimada (USD/mês)} = \sum_{i=1}^{n} \text{Economia Mensal da Oportunidade}_i$$

$$\text{Economia Anualizada Projetada (USD/ano)} = \text{Economia Mensal Estimada} \times 12$$

### 3. Rigor Metodológico: Fatos Conclusivos vs. Hipóteses

O pipeline separa rigorosamente o grau de certeza de cada valor monetário apresentado:
- **`[AÇÃO IMEDIATA]` (Evidência Conclusiva):** Recursos cujo custo fixo independe de telemetria e o inventário comprova a ineficiência (ex.: cobrança fixa de 9 ALBs para apenas 2 instâncias EC2, ou Elastic IPs desassociados).
- **`[NECESSITA ANÁLISE]` (Hipótese de Alto Potencial):** Recursos onde o inventário comprova a existência do custo, mas a viabilidade da ação requer comprovação de métricas de telemetria no CloudWatch (ex.: confirmar que o uso de CPU das EC2 é < 10% ou que conexões ao RDS zeram durante a noite). Para esses, a ferramenta fornece o comando exato do AWS CLI nos playbooks.

---

## Plano de Ação FinOps Unificado e Governança Operacional

Enquanto relatórios analíticos em Markdown e documentos corporativos em Word oferecem contexto estratégico e narrativo para a liderança técnica, a sustentabilidade da disciplina de FinOps depende de **planos de ação operacionais granulares** entregues em formato tabular diretamente para os engenheiros, arquitetos e squads proprietárias.

Para atender a essa necessidade, o pipeline incorpora o compilador de planos de ação unificado (`src/finops_action_plan.py`) e geradores especializados em Excel (`src/exporters/excel.py`), entregando tanto uma **planilha autônoma** (`output/spreadsheets/plano_acao_finops_<conta>.xlsx`) quanto uma **aba de destaque integrada** (inserida como aba 2 logo após o Resumo Executivo em `output/spreadsheets/inventario_<conta>.xlsx`).

### 1. Compilação e Fusão Unificada de Ações

O compilador cruza três fontes de dados fundamentais do pipeline:
1. **Inventário Canônico Enriquecido (`InventoryReportData`):** Mapeia nome amigável do recurso, serviço AWS, região e aplicação inferida/squad.
2. **Auditoria de Recursos Órfãos (`OrphanAnalysisResult`):** Mapeia resíduos técnicos nos 5 domínios arquiteturais (volumes EBS desanexados, Elastic IPs soltos, snapshots manuais residuais, etc.).
3. **Análise Estratégica FinOps (`FinOpsAnalysisResult`):** Mapeia oportunidades dos 3 pilares de consumo, superdimensionamento e modernização.

Os recursos são indexados em tempo constante $O(1)$ por identificador e ARN, evitando duplicidades. A lista consolidada é submetida a uma **ordenação estrita por Retorno sobre Investimento (ROI)**:
- **Critério Primário:** Maior Economia Mensal Estimada (`monthly_savings_usd` decrescente).
- **Critério de Desempate:** Prioridade operacional, favorecendo **Quick Wins** (baixo esforço de implementação) em relação a projetos estruturais.

### 2. Cálculo e Rateio de Economia Individual por Recurso

Diferente de relatórios agregados que apresentam apenas o total macro de uma recomendação, o compilador calcula o valor monetário de **cada recurso individualmente**:

- **Recursos Órfãos e Desperdício Direto:** O custo mensal é atribuído com base na tabela paramétrica oficial (ex.: $8.00/mês para volumes EBS disponíveis, $3.65/mês por Elastic IP desassociado, $5.00/mês por snapshot manual residual).
- **Oportunidades Coletivas com Recursos Identificados:** Quando um achado FinOps engloba múltiplos recursos (por exemplo, agendamento de desligamento noturno cobrindo 3 instâncias EC2 com potencial total de $63.00/mês, ou modernização de múltiplos volumes legados `gp2`), a economia estimada é **rateada proporcionalmente** entre os recursos vinculados:

$$\text{Economia Mensal Individual (USD/mês)} = \frac{\text{Economia Mensal Total da Oportunidade}}{N_{\text{recursos vinculados}}}$$

$$\text{Economia Anual Individual (USD/ano)} = \text{Economia Mensal Individual} \times 12$$

- **Oportunidades Globais sem Identificador Específico:** Para recomendações de escopo amplo (ex.: dispersão regional genérica), o item é consolidado sob o título da oportunidade mantendo a integridade matemática da soma financeira global.

### 3. Categorização Prescritiva das Ações Recomendadas

Cada item do plano de ação recebe uma diretriz técnica objetiva e padronizada, direcionando o tipo exato de intervenção:

| Ação Recomendada | Contexto e Gatilho | Exemplo Típico | Impacto e Benefício |
| :--- | :--- | :--- | :--- |
| **`Excluir / Decomissionar`** | Recursos com status órfão confirmado ou candidatos a descarte seguro sem vínculos ativos. | Volumes EBS em estado `available`, snapshots manuais legados, recursos de teste abandonados (`teste`, `poc`, `temp`). | Eliminação imediata de cobrança sem afetar a arquitetura produtiva. |
| **`Redimensionar / Rightsizing`** | Recursos de computação ou banco com capacidade provisionada desproporcional à demanda real. | Instâncias EC2 operando com média de CPU < 10% ou instâncias de banco RDS superalocadas. | Redução de faturamento horário através de *downsizing* em famílias compatíveis. |
| **`Modernizar (gp2 ➔ gp3)`** | Volumes EBS baseados na tecnologia de geração anterior `gp2`. | Discos EBS anexados ou criados como padrão de template com tipo `gp2`. | Até 20% de economia direta no custo por GB-mês com throughput e IOPS baseline garantidos (3.000 IOPS e 125 MB/s). |
| **`Modernizar / Rightsizing`** | Instâncias EC2 em famílias legadas x86 de gerações anteriores. | Instâncias da família `t2` candidatas para migração para `t3` ou processadores ARM AWS Graviton (`t4g`). | Melhoria de desempenho com redução de até 20% a 40% de custo computacional. |
| **`Implementar Instance Scheduling (Desligamento Noturno)`** | Ambientes de desenvolvimento e homologação ativos 24 horas por dia. | Ambientes não produtivos mantidos ligados durante noites e fins de semana. | Redução de até 60% nas horas faturadas de computação EC2 e RDS. |
| **`Consolidar / Redimensionar ALBs`** | Desproporção entre quantidade de Application Load Balancers e instâncias de computação. | Múltiplos ALBs atendendo poucas instâncias em ambientes de teste. | Economia do custo fixo de ~$22.50/mês por ALB excedente através de consolidação com regras de Host/Path. |
| **`Liberar Elastic IP Ocioso`** | Endereços IPv4 públicos alocados sem vínculo a instâncias ativas. | Elastic IPs com `NetworkInterfaceId` nulo. | Eliminação imediata da tarifa de US$ 0,005/h da AWS. |
| **`Investigar Ociosidade` / `Investigar Ociosidade Regional`** | Recursos isolados ou alocados fora das regiões primárias do projeto. | Recursos residuais criados pontualmente em regiões secundárias. | Higienização de resíduos e centralização da governança regional. |

### 4. Estrutura das 16 Colunas e Governança da Squad

A planilha unifica visão técnica, financeira e operacional organizada rigorosamente em **16 colunas**, distribuídas entre dados automáticos do pipeline e governança humana:

| # | Coluna | Grupo | Origem / Finalidade |
| :-: | :--- | :--- | :--- |
| 1 | **Identificador do Recurso** | Técnico | ID ou ARN canônico do recurso AWS |
| 2 | **Nome do Recurso (Tag Name)** | Técnico | Nome amigável extraído de tags ou heurística |
| 3 | **Serviço AWS** | Técnico | Serviço de origem (EC2, EBS, RDS, S3, etc.) |
| 4 | **Região** | Técnico | Região AWS (ex.: `sa-east-1`, `us-east-1`, `ca-central-1`) |
| 5 | **Aplicação / Squad** | Técnico | Cluster ou aplicação identificada na topologia |
| 6 | **Categoria da Oportunidade** | Técnico | Domínio do achado (*Recurso Órfão / Desperdício* ou *Oportunidade FinOps*) |
| 7 | **Ação Recomendada** | Técnico | Diretriz técnica prescritiva padronizada (*Excluir*, *Redimensionar*, etc.) |
| 8 | **Complexidade / Prioridade** | Técnico | Grau de esforço / ROI (*Quick Win (Baixo Esforço)*, *Médio*, *Estratégico*) |
| 9 | **Economia Estimada (USD/mês)** | Financeiro | Economia individual calculada ou rateada mensalmente (`$#,##0.00`) |
| 10 | **Economia Estimada (USD/ano)** | Financeiro | Projeção anualizada individual (`USD/mês × 12`) |
| 11 | **Justificativa / Racional Técnico** | Técnico | Contexto do achado, estado do recurso e métricas |
| 12 | **Comando CLI / Playbook Sugerido** | Técnico | Comando pronto customizado com ID e região para o terminal |
| 13 | **Decisão do Time** | Governança | *Editável:* (*Manter*, *Excluir*, *Redimensionar*, *Modernizar*, *Em Análise*) |
| 14 | **Responsável Técnico / Squad** | Governança | *Editável:* Engenheiro ou squad dona encarregada da execução |
| 15 | **Status da Ação** | Governança | *Editável:* (*Não Iniciado*, *Em Andamento*, *Concluído*, *Impedido*) |
| 16 | **Observações & Justificativas** | Governança | *Editável:* Justificativa técnica, ticket (Jira/ServiceNow) ou janela |

> As colunas técnicas (1 a 12) utilizam cabeçalho azul escuro (`#1B365D`), enquanto as 4 colunas de governança operacional (13 a 16) utilizam cabeçalho azul ardósia / steel blue (`#2C5E8A`) com preenchimento editável para a squad.

### 5. KPIs Executivos e Ergonomia da Planilha

As planilhas foram desenhadas seguindo as melhores práticas visuais e ergonômicas de engenharia:
- **5 Cards de Métricas no Topo (Linhas 2 a 5):** Cartões executivos com fonte destacada e bordas exibindo o consolidado da conta:
  - **Total Recursos Elegíveis:** Quantidade de oportunidades e recursos órfãos mapeados.
  - **Economia Mensal Estimada (USD/mês):** Potencial de redução monetária recorrente.
  - **Economia Anual Estimada (USD/ano):** Projeção de redução em 12 meses.
  - **Total Quick Wins:** Quantidade de iniciativas de baixo esforço e retorno imediato.
  - **Itens para Exclusão:** Volume de recursos candidatos a descarte direto (órfãos).
- **Painéis Congelados (`Freeze Panes`):** Congelamento a partir da linha 8 para que os cabeçalhos das colunas e os cards de KPI permaneçam visíveis durante a rolagem de centenas de linhas de recursos.
- **Comandos Prontos do AWS CLI:** A coluna *Comando CLI / Playbook Sugerido* já traz o comando do AWS CLI customizado com o ID real do recurso e a região geográfica para execução imediata no terminal.

---

## Playbooks Práticos de Investigação FinOps

Quando o inventário estático identifica um recurso com oportunidade de custo, mas sem telemetria de consumo em tempo de execução, ele não descarta o item. O relatório executivo classifica o item como `[NECESSITA ANÁLISE]` e inclui um roteiro com comandos do **AWS CLI** prontos para execução imediata.

### Exemplo: Auditoria de Right-sizing de EC2
```bash
aws cloudwatch get-metric-data \
  --region sa-east-1 \
  --metric-data-queries '[{"Id":"m1","MetricStat":{"Metric":{"Namespace":"AWS/EC2","MetricName":"CPUUtilization","Dimensions":[{"Name":"InstanceId","Value":"i-090d9b01ccf2af5ae"}]},"Period":86400,"Stat":"Average"},"ReturnData":true}]' \
  --start-time $(date -u -v-14d +%Y-%m-%dT%H:%M:%SZ) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%SZ)
```

### Exemplo: Auditoria de Tráfego de Application Load Balancers
```bash
aws cloudwatch get-metric-data \
  --region ca-central-1 \
  --metric-data-queries '[{"Id":"m1","MetricStat":{"Metric":{"Namespace":"AWS/ApplicationELB","MetricName":"RequestCount","Dimensions":[{"Name":"LoadBalancer","Value":"app/Docker-dev/6de4d3f3d608fb4c"}]},"Period":86400,"Stat":"Sum"},"ReturnData":true}]' \
  --start-time $(date -u -v-14d +%Y-%m-%dT%H:%M:%SZ) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%SZ)
```

---

## Identificação de Recursos Órfãos e Playbooks de Limpeza

Ambientes corporativos e de desenvolvimento sofrem degradação progressiva de governança gerada por testes pontuais, deploys automatizados interrompidos ou exclusão de instâncias sem a remoção em cascata dos componentes dependentes. 

Para resolver essa dor, o pipeline incorpora um motor especializado de auditoria de recursos órfãos (`src/orphan_analyzer.py`) e geração de relatório dedicado (`src/exporters/orphan_report.py`), mapeando resíduos técnicos em 5 domínios arquiteturais e oferecendo um roteiro acionável para higienização segura.

### 1. Os 5 Domínios de Auditoria de Recursos Órfãos

| Domínio | Recursos Cobertos | Problema Identificado e Risco Operacional |
| :--- | :--- | :--- |
| **1. Armazenamento** | • Volumes EBS (`ec2:volume`)<br>• Snapshots Manuais EBS (`ec2:snapshot`)<br>• Snapshots Manuais RDS (`rds:snapshot`) | Volumes EBS desanexados (`status=available`) continuam sendo faturados mês a mês pela AWS na íntegra. Snapshots manuais retidos sem ciclo de vida (LifeCycle) acumulam custos contínuos sem benefício operacional. |
| **2. Rede & Conectividade** | • Elastic IPs (`ec2:elastic-ip`)<br>• Interfaces de Rede ENI (`ec2:network-interface`)<br>• Security Groups (`ec2:security-group`) | A AWS tarifa todo IPv4 público alocado sem instância EC2 ativa vinculada ($0.005/hora). ENIs soltas podem causar exaustão de IPs da subnet e Security Groups não utilizados geram poluição de regras e sprawl. |
| **3. Balanceamento de Carga** | • Application Load Balancers (`elasticloadbalancing:loadbalancer/app`)<br>• Target Groups (`elasticloadbalancing:targetgroup`) | Cada ALB provisionado acarreta cobrança horária fixa (~$22.50/mês). Target Groups sem instâncias saudáveis ou sem listeners ativos apontam roteamento quebrado ou infraestrutura legada abandonada. |
| **4. Cache & Dados In-Memory** | • Usuários MemoryDB / ElastiCache (`elasticache:user`, `memorydb:user`)<br>• Listas de Acesso ACL (`memorydb:acl`, `memorydb:parametergroup`) | Credenciais e controles de acesso remanescentes em regiões geográficas onde não há qualquer cluster de banco em memória ativo, gerando risco de segurança e poluição de governança. |
| **5. Segurança, Logs & Certificados** | • Certificados Digitais ACM (`acm:certificate`)<br>• CloudWatch Log Groups (`logs:log-group`) | Certificados TLS sem distribuição CloudFront ou ALB vinculados podem expirar sem governança. Log Groups sem política de expiração definida (*Never Expire*) acumulam faturamento contínuo de retenção perpétua de dados de serviços desativados. |

### 2. Metodologia de Classificação: Status e Certeza Técnica

O pipeline categoriza cada recurso analisado com base no nível de evidência disponível no inventário estático:

- **`[CONFIRMADO ÓRFÃO]`**: Casos em que a ausência de componentes dependentes comprova o abandono imediato no próprio inventário canônico (ex.: credenciais de banco em memória em regiões sem nenhum cluster provisionado). Ação de higienização recomendada com risco operacional praticamente nulo.
- **`[CANDIDATO A ÓRFÃO]`**: Recursos com forte indício de ociosidade ou desvinculação, mas cujo inventário estático não fornece a telemetria em tempo real (ex.: se o volume EBS está anexado, se o Elastic IP está associado a uma ENI ou se o ALB registrou requisições nos últimos 14 dias). Para esses, o relatório fornece o status como candidato e instrui o comando exato de inspeção antes de qualquer exclusão.

### 3. Tabela Paramétrica de Custos e Fórmulas de Desperdício

Como o inventário opera em modelo *offline-first*, os valores monetários estimados utilizam valores de referência oficiais da AWS para a região primária (`ca-central-1` / `sa-east-1`):

| Categoria / Recurso Auditado | Status Padrão | Custo Unitário Mensal Estimado (USD) | Premissas e Justificativa de Precificação AWS |
| :--- | :--- | :--- | :--- |
| **Elastic IP Não Associado** | `[CANDIDATO A ÓRFÃO]` | **~$3.65 / mês** | Política oficial AWS: tarifação de US$ 0,005/hora por endereço IPv4 público não associado a uma instância em execução (730h × $0.005 ≈ $3.65/mês). |
| **Volume EBS Desanexado** | `[CANDIDATO A ÓRFÃO]` | **~$8.00 / mês** | Volume padrão GP3/GP2 (~100 GB × $0.08/GB-mês). Na AWS, volumes desanexados continuam gerando cobrança integral de capacidade provisionada. |
| **Snapshot Manual RDS** | `[CANDIDATO A ÓRFÃO]` | **~$5.00 / mês** | Retenção de snapshot de banco de dados relacional (~100 GB a ~$0.095/GB-mês deduzida a franquia gratuita de backup). |
| **Snapshot Manual EBS** | `[CANDIDATO A ÓRFÃO]` | **~$2.50 / mês** | Tarifa de armazenamento EBS Snapshot ($0.05/GB-mês) para snapshot médio incremental de desenvolvimento (~50 GB). |
| **Application Load Balancer Ocioso** | `[CANDIDATO A ÓRFÃO]` | **~$22.50 / mês** | Tarifa horária fixa base do ALB ($0.0225/h × 730h + LCU base ≈ $20 a $25/mês) independente de volume de requisições. |
| **CloudWatch Log Group Sem Retenção** | `[CANDIDATO A ÓRFÃO]` | **~$1.50 / mês** | Custo de armazenamento CloudWatch Logs ($0.03/GB-mês) para log groups com ingestão residual acumulada sem política de ciclo de vida. |
| **Target Group Vazio / Sem Alvos** | `[CANDIDATO A ÓRFÃO]` | **$0.00** | Sem custo financeiro direto; foco em higienização arquitetural e eliminação de rotas órfãs. |
| **Interface de Rede (ENI) Solta** | `[CANDIDATO A ÓRFÃO]` | **$0.00** | Sem custo direto; foco em segurança, liberação de pools de subnets e prevenção de IP leaks. |
| **Security Group Não Utilizado** | `[CANDIDATO A ÓRFÃO]` | **$0.00** | Sem custo direto; foco em não atingir o limite de 2.500 security groups por VPC e higiene de regras. |
| **Certificado Digital ACM Sem Uso** | `[CANDIDATO A ÓRFÃO]` | **$0.00** | Certificados públicos emitidos pela AWS são gratuitos; foco em governança de domínios e expiração. |
| **Usuários / ACLs de Cache Órfãos** | `[CONFIRMADO ÓRFÃO]` | **$0.00** | Sem cobrança por credencial; foco em segurança cibernética e descarte de credenciais sem cluster ativo. |

### 4. Playbooks Operacionais de Limpeza Segura (Playbooks 1 a 9)

O relatório executivo de recursos órfãos gera automaticamente playbooks executáveis estruturados no padrão de segurança em duas etapas: **Passo 1 (Validação e Inspeção)** e **Passo 2 (Remoção Segura com Guardrail)**.

| ID do Playbook | Título | Domínio | Ação Principal |
| :--- | :--- | :--- | :--- |
| `pb-orphan-ebs-volumes` | Playbook 1: Auditoria e Descarte de Volumes EBS Desanexados | Armazenamento | Identifica volumes `available`, instrui snapshot preventivo e executa exclusão. |
| `pb-orphan-snapshots` | Playbook 2: Auditoria e Descarte de Snapshots Residuais (EBS e RDS) | Armazenamento | Valida se a origem do snapshot já foi desprovisionada e remove o arquivo de imagem. |
| `pb-orphan-elastic-ips` | Playbook 3: Auditoria e Liberação de Elastic IPs Não Associados | Rede & Conectividade | Comprova campo `NetworkInterfaceId` nulo, valida DNS externo e libera o endereço. |
| `pb-orphan-enis` | Playbook 4: Auditoria e Exclusão de Interfaces de Rede (ENIs) Desanexadas | Rede & Conectividade | Filtra status `available`, descarta resíduos de VPC endpoints e remove a ENI. |
| `pb-orphan-security-groups` | Playbook 5: Auditoria e Limpeza de Security Groups Não Utilizados | Rede & Conectividade | Confirma ausência de interfaces vinculadas, exporta regras como backup e deleta o SG. |
| `pb-orphan-albs-targetgroups` | Playbook 6: Auditoria e Desativação de ALBs e Target Groups Ociosos | Balanceamento de Carga | Inspeciona métrica de requisições CloudWatch, target health, remove listeners e exclui ALB/TG. |
| `pb-orphan-cache-users` | Playbook 7: Auditoria e Remoção de Usuários e ACLs de Cache Órfãos | Cache & Dados In-Memory | Comprova ausência de clusters ativos na região e desprovisiona usuários e ACLs. |
| `pb-orphan-acm-certs` | Playbook 8: Auditoria de Certificados ACM Sem Vínculo Ativo | Segurança & Certificados | Inspeciona lista `InUseBy`, valida ausência de apontamento CNAME e remove o certificado. |
| `pb-orphan-cloudwatch-logs` | Playbook 9: Auditoria e Configuração de Retenção de Log Groups | Logs & Monitoramento | Localiza log groups com retenção nula (`retentionInDays==null`) e define expiração de 30 dias ou deleta. |

#### Exemplo Prático 1: Auditoria e Limpeza de Elastic IPs Desassociados (`pb-orphan-elastic-ips`)

```bash
# Passo 1: Inspeção via AWS CLI — Listar EIPs desassociados (NetworkInterfaceId nulo)
aws ec2 describe-addresses \
  --region ca-central-1 \
  --query 'Addresses[?NetworkInterfaceId==null].{AllocationId:AllocationId,PublicIp:PublicIp}' \
  --output table

# Guardrail: Confirmar que o IP público não consta apontado em nenhuma zona de DNS externo (Route 53, Cloudflare, etc.).

# Passo 2: Remoção Segura — Liberar o endereço de volta ao pool da AWS
aws ec2 release-address \
  --region ca-central-1 \
  --allocation-id eipalloc-08c72bcaa1fcfabcb
```

#### Exemplo Prático 2: Auditoria e Remoção Segura de Volumes EBS Desanexados (`pb-orphan-ebs-volumes`)

```bash
# Passo 1: Inspeção via AWS CLI — Listar volumes no estado 'available'
aws ec2 describe-volumes \
  --region ca-central-1 \
  --filters Name=status,Values=available \
  --query 'Volumes[*].{VolumeId:VolumeId,Size:Size,CreateTime:CreateTime}' \
  --output table

# Guardrail: Criar um snapshot manual preventivo antes da exclusão permanente
aws ec2 create-snapshot \
  --region ca-central-1 \
  --volume-id vol-077eef35e43a36d9c \
  --description "Snapshot preventivo pre-cleanup orphan volume vol-077eef35e43a36d9c"

# Passo 2: Remoção Segura — Excluir o volume desanexado
aws ec2 delete-volume \
  --region ca-central-1 \
  --volume-id vol-077eef35e43a36d9c
```

#### Exemplo Prático 3: Auditoria de Target Groups e Application Load Balancers Ociosos (`pb-orphan-albs-targetgroups`)

```bash
# Passo 1: Inspeção via AWS CLI — Validar se existem instâncias saudáveis registradas no Target Group
aws elbv2 describe-target-health \
  --region ca-central-1 \
  --target-group-arn arn:aws:elasticloadbalancing:ca-central-1:807445251352:targetgroup/tg-blog/0cf70f41002e99fc

# Passo 2: Remoção Segura — Deletar o Application Load Balancer e o Target Group correspondente
aws elbv2 delete-load-balancer \
  --region ca-central-1 \
  --load-balancer-arn arn:aws:elasticloadbalancing:ca-central-1:807445251352:loadbalancer/app/alb-blog/871e6ad2b64b9352

aws elbv2 delete-target-group \
  --region ca-central-1 \
  --target-group-arn arn:aws:elasticloadbalancing:ca-central-1:807445251352:targetgroup/tg-blog/0cf70f41002e99fc
```

---

## Topologia de Arquitetura de Aplicações e Governança (Ownership)

Ambientes em nuvem complexos frequentemente sofrem com a falta de visibilidade sobre quais componentes formam cada aplicação, quais serviços se comunicam entre si e quem são os responsáveis técnicos (*owners*) por cada ativo.

O **Subsistema de Topologia Arquitetural e Governança** do pipeline (`src/topology_analyzer.py` e `src/exporters/topology_report.py`) resolve esse desafio de forma automatizada:
1. **Classifica** os recursos em 5 camadas funcionais da arquitetura moderna.
2. **Resolve** o time responsável (*squad*), tech lead (*owner*) e nível de criticidade via catálogo declarativo, tags do CSV ou inferência semântica.
3. **Infere** o grafo direcionado de dependências e integrações (Load Balancer ➔ Target Group ➔ Computação ➔ Filas ➔ Bancos / Storage).
4. **Gera** diagramas visuais nativos em Mermaid (`flowchart LR`), imagens renderizadas em PNG de alta resolução (`output/diagrams/`), relatórios executivos em Markdown e Word (.docx) com diagramas gráficos embarcados e legendas, e a aba dedicada `"Topologia & Arquitetura"` no Excel.

---

### 1. As 5 Camadas Funcionais da Arquitetura

O motor analítico mapeia cada recurso canônico da conta para uma das 5 camadas estruturais:

| Camada Funcional | Serviços AWS Cobertos | Responsabilidade Arquitetural |
| :--- | :--- | :--- |
| **Ingresso & Endpoints** | Application Load Balancer (`elasticloadbalancing:loadbalancer/app`), NLB, Target Groups (`elasticloadbalancing:targetgroup`), API Gateway, CloudFront, Route 53 | Entrada e terminação de tráfego, roteamento HTTP/HTTPS, terminação TLS e distribuição de carga externa/interna. |
| **Computação & Lógica** | Instâncias EC2 (`ec2:instance`), Funções AWS Lambda (`lambda:function`), Serviços e Tarefas ECS (`ecs:service`, `ecs:task`), Elastic Beanstalk | Execução de microsserviços, processamento de regras de negócio, APIs de backend e workers computacionais. |
| **Mensageria & Filas** | Filas SQS (`sqs:queue`), Tópicos SNS (`sns:topic`), Barramentos e Regras Amazon EventBridge (`events:rule`, `eventbridge`) | Comunicação assíncrona, filas de processamento desacoplado, barramento de eventos pub/sub e buffers de concorrência. |
| **Banco de Dados & Cache** | Instâncias e Clusters RDS Aurora/Postgres/MySQL (`rds:db`, `rds:cluster`), Tabelas DynamoDB (`dynamodb:table`), ElastiCache Redis/Memcached (`elasticache:cluster`), MemoryDB (`memorydb:cluster`), DocumentDB | Camada de persistência relacional, NoSQL e bancos de dados em memória para cache de sessão e aceleração de leitura. |
| **Armazenamento & Apoio** | Buckets S3 (`s3:bucket`), Segredos no Secrets Manager (`secretsmanager:secret`), Sistemas de Arquivos EFS (`elasticfilesystem:file-system`) e FSx | Armazenamento persistente de arquivos, mídias estáticas, backups, credenciais seguras e ativos de configuração. |

---

### 2. Resolução de Governança e Ownership (Squads e Responsáveis)

Para atribuir a Squad responsável, o Tech Lead (*Owner*) e a Criticidade do negócio (Tier 1 a 3), o motor executa uma estratégia de **4 níveis de precedência rigorosa**:

```mermaid
flowchart TD
    A["Recurso Canônico"] --> B{"1. Match no Catálogo?<br/>(catalog/applications.json)"}
    B -- Sim --> C["Atribui Squad, Owner e Criticidade<br/>declarados no Catálogo"]
    B -- Não --> D{"2. Tags Nativas no CSV?<br/>(squad=, team=, owner=)"}
    D -- Sim --> E["Atribui Squad via Tag do CSV"]
    D -- Não --> F{"3. Cluster Semântico Identificado?<br/>(correlator.py)"}
    F -- Sim --> G["Atribui 'Squad <Nome da Aplicação>'"]
    F -- Não --> H{"4. Heurística de Domínio"}
    H -- "Governança" --> I["Squad Segurança & Governança"]
    H -- "Infra Compartilhada" --> J["Squad Infraestrutura Cloud"]
    H -- "Outros / Isolados" --> K["Squad A Definir"]
```

1. **Prioridade 1: Catálogo Declarativo (`catalog/applications.json`):**
   Se o identificador, ARN, tags ou aplicação inferida do recurso coincidir com qualquer padrão em `match_patterns`, o recurso recebe compulsoriamente a Squad, o Tech Lead e a Criticidade configurados no catálogo.
2. **Prioridade 2: Tags Nativas do CSV:**
   Caso o recurso não esteja no catálogo, o analisador extrai tags como `squad=`, `team=`, `owner=` ou `responsavel=` presentes na exportação original do AWS Tag Editor.
3. **Prioridade 3: Slug e Agrupamento Semântico (`correlator.py`):**
   Caso o recurso pertença a um agrupamento funcional já identificado por nomenclatura (ex.: *VDO / Promoção Digital*, *WordPress / Blog*, *Canais Digitais*), assume a convenção `"Squad <Nome da Aplicação>"`.
4. **Prioridade 4: Fallbacks Estruturados:**
   - Recursos de macro-domínio **Governança** (Control Tower, AWS Config, Prisma, IAM) ➔ `"Squad Segurança & Governança"`.
   - Recursos compartilhados entre múltiplas aplicações ➔ `"Squad Infraestrutura Cloud"`.
   - Recursos soltos sem qualquer correlação ➔ `"Squad A Definir"`.

---

### 3. Catálogo Declarativo de Aplicações (`catalog/applications.json`)

O pipeline oferece suporte a enriquecimento declarativo por arquivo JSON. Se novos sistemas forem criados ou reestruturações de squads ocorrerem, basta atualizar o catálogo sem alterar uma única linha de código:

#### Esquema de Configuração (`catalog/applications.json`)

```json
{
  "applications": {
    "canais-digitais": {
      "name": "Canais Digitais",
      "squad": "Squad Canais & Portais",
      "owner": "techlead-canais@empresa.com",
      "criticality": "Crítica / Tier 1",
      "match_patterns": ["canais", "multicanais", "canaisdb"],
      "description": "Plataforma central de atendimento e portais digitais"
    },
    "vdo-promocao": {
      "name": "VDO & Promoção Digital",
      "squad": "Squad Marketing & Promoções",
      "owner": "techlead-vdo@empresa.com",
      "criticality": "Alta",
      "match_patterns": ["vdo", "promo-digital", "promodb", "alb-vdo", "porto-vdo"],
      "description": "Sistema de gestão e veiculação de promoções e campanhas"
    },
    "wordpress-blog": {
      "name": "WordPress / Blog",
      "squad": "Squad Conteúdo & Institucional",
      "owner": "techlead-conteudo@empresa.com",
      "criticality": "Média",
      "match_patterns": ["wordpress", "blog"],
      "description": "Portais de conteúdo corporativo e blogs institucionais"
    }
  }
}
```

#### Uso da Flag `--catalog`
- O arquivo pode ser customizado e informado via CLI:
  ```bash
  python -m src.main --input-dir "./contas/multicanais-dev" --catalog "./meu_catalogo_corporativo.json"
  ```
- **Fallback Automático:** Caso o parâmetro `--catalog` seja omitido, o pipeline procura de forma autônoma pelos arquivos `catalog/applications.json` e `applications.json` na raiz da execução. Se nenhum for encontrado, opera com elegância em modo puramente heurístico (*graceful degradation*).

---

### 4. Diagrama de Arquitetura Visual (Exemplo Mermaid)

Para cada aplicação mapeada, o pipeline sintetiza um diagrama visual dinâmico com subgrafos por camada funcional, renderizável nativamente no GitHub, GitLab, Notion e em qualquer visualizador Markdown moderno:

```mermaid
flowchart LR
  subgraph Ingress["Camada de Entrada & Endpoints"]
    alb["alb-vdo (ALB)"]
    tg["tg-vdo-80 (TargetGroup)"]
  end
  subgraph Compute["Computação & Lógica"]
    ec2["i-0a1b2c3d (EC2 App)"]
    lambda["vdo-image-processor (Lambda)"]
  end
  subgraph Messaging["Mensageria & Filas"]
    sqs["vdo-queue (SQS)"]
  end
  subgraph Persistence["Banco de Dados & Storage"]
    rds["vdo-mysql-prd (RDS Aurora)"]
    s3["vdo-media-bucket (S3)"]
  end

  alb --> tg
  tg --> ec2
  ec2 --> sqs
  sqs --> lambda
  ec2 --> rds
  lambda --> s3
```

---

### 4.1 Renderização Visual em Relatórios Word (.docx) e Imagens PNG

O Microsoft Word não possui capacidade nativa de interpretar blocos de código textual Mermaid. Para entregar uma experiência executiva de alta fidelidade técnica, o pipeline conta com um **motor de renderização híbrido e resiliente** (`src/exporters/diagram_renderer.py` e `src/exporters/docx_report.py`):

1. **Compilação e Incorporação Visual no Word:**
   - Detecta automaticamente blocos ````mermaid` durante a conversão do relatório de topologia.
   - Converte o diagrama para uma imagem PNG em alta resolução e a incorpora centralizada no documento Word (`largura: 6.0 polegadas`).
   - Adiciona uma legenda corporativa padronizada e discreta logo abaixo da imagem (*"Figura: Diagrama de Topologia & Arquitetura — [Nome da Aplicação]"*).

2. **Estratégia de Resolução Híbrida (3 Níveis de Resiliência):**
   - **Camada 1 (Local - `mmdc`):** Se a ferramenta Mermaid CLI estiver instalada no sistema operacional (`mmdc`), compila o diagrama localmente com fundo transparente via subprocess (100% offline).
   - **Camada 2 (Web API Nativa - Kroki & Mermaid.ink):** Se `mmdc` não for encontrado e o acesso web estiver habilitado, o pipeline consulta a API Kroki (`POST https://kroki.io/mermaid/png`) com fallback automático para o serviço Mermaid.ink (`GET https://mermaid.ink/img/<base64>`). Toda a comunicação utiliza exclusivamente a biblioteca padrão do Python (`urllib.request`), garantindo **zero novas dependências externas** no `pip`.
   - **Camada 3 (Fallback Gracioso para Texto):** Caso a execução ocorra sem conexão e sem `mmdc` local (ou na presença da flag `--no-diagram-images`), o pipeline não interrompe o fluxo de trabalho: preserva elegantemente o código Mermaid formatado em bloco monoespaçado (fonte Consolas sobre fundo cinza) no documento Word.

3. **Exportação de Imagens Autônomas (`output/diagrams/`):**
   - Todos os diagramas compilados são persistidos em formato PNG no diretório `output/diagrams/` seguindo o padrão de nomenclatura `diagrama_arquitetura_<conta>_<nome_app>.png`.
   - Permite o reúso imediato das ilustrações em apresentações corporativas no PowerPoint, documentações de engenharia no Confluence/Notion e anexos em chamados técnicos.

---

### 5. Entregáveis de Topologia e Governança

A execução do pipeline consolida a análise de arquitetura em 4 entregáveis dedicados:

| Artefato Gerado | Formato | Finalidade e Conteúdo |
| :--- | :--- | :--- |
| `markdowns/<conta>/relatorio_arquitetura_aplicacoes_<conta>.md` | Markdown | **Relatório Completo de Topologia & Governança:**<br>• Scorecard executivo de aplicações, componentes e cobertura de squads.<br>• Matriz de Governança consolidada (Aplicação, Squad, Tech Lead, Criticidade, Qtd Componentes, Endpoints).<br>• Diagrama visual Mermaid (`flowchart LR`) por aplicação com nós sanitizados.<br>• Tabelas de componentes com mapeamento explícito de dependências Upstream e Downstream.<br>• Seção dedicada à infraestrutura compartilhada e componentes a classificar. |
| `docs/<conta>/relatorio_arquitetura_aplicacoes_<conta>.docx` | Documento Word | **Relatório Corporativo Formatado:**<br>• Versão `.docx` diagramada com cabeçalhos executivos, tabelas zebradas profissionais e diagramas de arquitetura incorporados visualmente como imagens PNG de alta resolução centralizadas com legendas, utilizando o motor híbrido de resolução (local `mmdc` ➔ Kroki / Mermaid.ink via `urllib` ➔ fallback textual gracioso). Pronta para homologação com gerências e diretoria técnica. |
| `diagrams/<conta>/diagrama_arquitetura_<conta>_<app>.png` | Imagem PNG | **Imagens Gráficas de Topologia:**<br>• Arquivos PNG em alta resolução salvos no diretório `output/diagrams/<conta>/` com a topologia visual de cada aplicação, prontos para inserção em apresentações executivas (PowerPoint), wikis corporativas (Confluence) ou alinhamentos de squads. |
| `spreadsheets/<conta>/inventario_<conta>.xlsx`<br>(Aba `"Topologia & Arquitetura"`) | Planilha Excel | **Matriz Operacional de Engenharia:**<br>• Aba contendo 11 colunas detalhadas: *Aplicação*, *Squad Responsável*, *Tech Lead/Owner*, *Criticidade*, *ID do Componente*, *Nome Amigável*, *Serviço AWS*, *Camada Funcional*, *Região*, *Origem (Upstream)*, *Destino (Downstream)* e *ARN*.<br>• Cabeçalho azul corporativo, linhas alternadas e auto-filtro ativado em todas as colunas. |

---

## Auditoria e Correlação de Vulnerabilidades (PLA)

A gestão corporativa de segurança frequentemente gera relatórios volumosos de varreduras de vulnerabilidades (Planilha de Levantamento e Gestão de Vulnerabilidades — PLA). Tradicionalmente, esses relatórios operam de forma desconectada da topologia real da infraestrutura em nuvem, dificultando a identificação imediata de squads responsáveis, aplicações impactadas e contexto arquitetural.

O pipeline resolve esse desafio através de um motor de **correlação cruzada offline** (`src/vulnerability_analyzer.py`), cruzando os achados de segurança do PLA com a base canônica de inventário AWS e a análise de recursos órfãos.

### 1. Como Executar a Auditoria

#### Execução para Conta Única
Para processar os CSVs de uma conta específica correlacionando com o arquivo do PLA (mantido **fora** do diretório do repositório):

```bash
python -m src.main --input-dir "./contas/multicanais-dev" --vulnerabilities-file "C:\caminho\externo\pla-vulnerabilidades.xlsx"
```

#### Execução em Lote para Múltiplas Contas (`--accounts-dir`)
Para processar sequencialmente todas as contas sob um diretório raiz, filtrando as vulnerabilidades de cada conta com estrito isolamento:

```bash
python -m src.main --accounts-dir "./contas" --vulnerabilities-file "C:\caminho\externo\pla-vulnerabilidades.xlsx" --no-diagram-images
```

O pipeline identifica automaticamente cada subpasta em `./contas` contendo arquivos `*.csv`, carrega a planilha PLA uma única vez em memória e realiza a filtragem e correlação dedicada para cada conta descoberta.

### 2. Segregação Estrita por Conta AWS

Para garantir total conformidade e impedir vazamento de dados (*data leak*) entre contas de ambientes distintos:
- **Resolução de IDs e Aliases:** O módulo cruza as colunas `"ID da Conta"` e `"Conta Cloud"` do PLA com a conta sendo processada.
- **Normalização de 12 Dígitos:** IDs numéricos de conta AWS com menos de 12 dígitos recebem preenchimento de zeros à esquerda (`zfill(12)`), prevenindo perdas causadas por truncamento em ferramentas de planilha.
- **Mapeamento Corporativo:** Utiliza o catálogo `accounts.json` para associar nomes amigáveis (ex.: `multicanais-dev`) ao ID numérico correspondente (`123456789012`).
- Registros pertencentes a outras contas são estritamente ignorados durante o processamento da conta ativa.

### 3. Regra de Matching em Cascata

A correlação entre as ocorrências do PLA e os recursos do inventário AWS adota um algoritmo em cascata de alta precisão:

```mermaid
flowchart TD
    V["Registro de Vulnerabilidade (PLA)"] --> M1{"Passo 1:<br/>Match por Asset ID?"}
    M1 -- Sim --> R1["Correlacionado por asset_id<br/>(Identifier ou ARN exato)"]
    M1 -- Não --> M2{"Passo 1b:<br/>Match por Sufixo de ARN?"}
    M2 -- Sim --> R2["Correlacionado por arn_suffix<br/>(Ex.: i-xxxx em ARN completo)"]
    M2 -- Não --> M3{"Passo 2:<br/>Match por Nome / Hostname?"}
    M3 -- Sim --> R3["Correlacionado por name_or_hostname<br/>(Nome do Ativo, Hostname ou Nome do Ativo CMDB)"]
    M3 -- Não --> R4["Não Localizado no Inventário<br/>(unmatched - Ativo legado/decomissionado)"]
```

1. **`asset_id` (Match Exato por ID do Ativo):** Compara `ID do Ativo` do PLA contra o identificador do recurso ou ARN canônico no inventário.
2. **`arn_suffix` (Match por Sufixo de ARN):** Extrai o identificador final do ARN (ex.: `instance/i-0a1b2c3d` ➔ `i-0a1b2c3d`) para casos onde o PLA reporta ARNs completos e o Tag Editor lista apenas o ID do recurso, ou vice-versa.
3. **`name_or_hostname` (Match Heurístico por Nome/Hostname/CMDB):** Busca por `Nome do Ativo`, `Hostname` ou `Nome do Ativo CMDB` contra a tag `Name`, nome amigável ou identificador do recurso.
4. **`unmatched` (Não Localizado no Inventário):** Caso nenhum critério case, o registro é preservado na planilha da conta com status `"Não Localizado no Inventário"`. Isso sinaliza ativos legados, já decomissionados ou criados sem tags obrigatórias.

### 4. Sinergia FinOps & SecOps: Sinalização de Ativos Órfãos

Um dos diferenciais estratégicos do pipeline é a integração nativa entre **FinOps** e **Segurança da Informação**:
- O motor de correlação cruza os ativos vulneráveis com os resíduos detectados pelo `orphan_analyzer` (volumes EBS desanexados, Elastic IPs soltos, snapshots manuais residuais).
- Ativos vulneráveis que se encontram órfãos são destacados com a sinalização **`Candidato a Órfão: Sim`**.
- **Ação Recomendada de Prioridade Máxima:** A remediação mais econômica, rápida e segura para essas vulnerabilidades não exige aplicação de patches de software, mas sim o **decomissionamento definitivo** do recurso ocioso, reduzindo simultaneamente a superfície de ataque da organização e o custo mensal de nuvem.

### 5. Estrutura da Planilha Gerada (`relatorio_vulnerabilidades_<conta>.xlsx`)

A planilha entregue em `output/spreadsheets/<conta>/relatorio_vulnerabilidades_<conta>.xlsx` organiza as informações em 3 abas complementares:

#### Aba 1: Dashboard Executivo
Painel consolidado para liderança técnica, diretoria e times de segurança:
- **Cards de KPI:**
  - *Total de Vulnerabilidades* (com detalhe de abertas).
  - *Críticas + Altas* (com soma ponderada dos níveis mais severos).
  - *SLAs Estourados* (com contagem de vulnerabilidades exploradas em Pentest).
  - *Em Ativos Expostos* (com contagem de vulnerabilidades passíveis de bloqueio).
  - *Ativos Correlacionados* (total de ativos únicos correlacionados vs. não localizados).
- **Tabela de Distribuição por Severidade GV:** Quantidade e percentual por faixa de severidade (*Crítica*, *Alta*, *Média*, *Baixa*, *Informativa*) com cores visuais padronizadas.
- **Tabela de Status no Inventário AWS:** Distribuição de ativos únicos (*Ativo no Inventário*, *Sinalizados como Órfãos*, *Não Localizado no Inventário*).
- **Tabela Top 10 Vulnerabilidades:** Ocorrências mais recorrentes por nome no ambiente.
- **Tabela Top Serviços AWS:** Serviços da nuvem mais afetados (EC2, RDS, EBS, etc.).

#### Aba 2: Correlação Inventário AWS
Visão agregada por **ativo único** contendo 18 colunas operacionais para priorização técnica:
1. *Ativo (PLA)*
2. *ID do Ativo (PLA)*
3. *Status no Inventário AWS*
4. *Identificador / ARN AWS*
5. *Serviço AWS*
6. *Tipo de Recurso*
7. *Região*
8. *Aplicação / Cluster*
9. *Candidato a Órfão* (`Sim` / `Não`)
10. *Ativo Exposto* (alerta vermelho com texto em negrito quando `Sim`)
11. *Portas*
12. *Total de Vulnerabilidades*
13. *Severidade Máxima* (com preenchimento de cor correspondente à severidade)
14. *Críticas*
15. *Altas*
16. *SLAs Estourados*
17. *Principais CVEs / Vulnerabilidades*
18. *Suporte 3 / Responsável*

#### Aba 3: Vulnerabilidades Detalhadas
Listagem analítica completa preservando a integridade das **52 colunas oficiais do PLA original**, antecedidas por **5 colunas analíticas do pipeline** (totalizando 57 colunas):
- **Colunas Analíticas de Enriquecimento (Cabeçalho Azul Ardósia):**
  1. *Status no Inventário AWS*
  2. *Método de Correlação* (`asset_id`, `arn_suffix`, `name_or_hostname`, `unmatched`)
  3. *Serviço AWS Correlacionado*
  4. *Aplicação / Cluster Inferido*
  5. *Candidato a Órfão* (`Sim` / `Não`)
- **Colunas Oficiais do PLA (Cabeçalho Azul Institucional):**
  Todas as 52 colunas do relatório oficial (`PLA_OFFICIAL_HEADERS`), incluindo `"ID da Vulnerabilidade"`, `"Nome da Vulnerabilidade"`, `"Status"`, `"Severidade GV"`, `"CVE"`, `"Tempo em Aberto"`, `"SLA Associado"`, `"SLA Estourado"`, `"Passivel de bloqueio"`, `"Explorada via Pentest"`, `"Suporte 3"`, entre outras.
- **Formatação Condicional:** Realce visual para células de severidade e alertas vermelhos destacados para registros com `SLA Estourado = Sim`.

### 6. Política de Compliance e Segurança da Informação

> [!CAUTION]
> Relatórios reais de vulnerabilidades (PLA) contêm dados altamente sensíveis sobre fragilidades, CVEs ativas e topologia de rede. **Nunca faça commit ou armazene dados reais de vulnerabilidades no repositório Git.**

- **Proteção no `.gitignore` e Armazenamento Externo:** O arquivo `.gitignore` ignora apenas `contas/*` e `output/` (além de `.superpowers/`, `.worktrees/`, `__pycache__/`, `*.pyc` e `.pytest_cache/`) — arquivos `.xlsx` ou subpastas arbitrárias dentro do repositório **não** são ignorados automaticamente. Por isso, mantenha os arquivos reais de vulnerabilidades PLA (`.xlsx`) sempre **fora do diretório do repositório** (por exemplo, em `C:\caminho\externo\pla-vulnerabilidades.xlsx`) e aponte para eles via `--vulnerabilities-file`.
- **Testes com Dados Sintéticos:** Todas as suites de testes automatizados utilizam fixtures sintéticas geradas em tempo de execução via `create_synthetic_pla_xlsx` no módulo `tests/fixtures/pla_synthetic.py` (consumido por `tests/test_vulnerability_models.py`, `tests/test_vulnerability_analyzer.py`, `tests/test_vulnerability_excel.py` e `tests/test_e2e.py`), sem dependência de dados reais.
- **Resiliência a Bloqueios de Arquivo (`PermissionError`):** Caso o operador tente executar o pipeline enquanto a planilha Excel de destino estiver aberta no Microsoft Excel, a ferramenta intercepta o erro graciosamente e instrui o usuário a fechar o arquivo antes de reiniciar, sem corromper os dados.

---

## Auditoria de Defasagem Tecnológica (EOL) e Modernização

Exportações padrão do AWS Tag Editor (`*.csv`) raramente incluem metadados de versão de engine, runtime ou sistema operacional. Para identificar riscos de fim de suporte (*End-of-Life* / EOL), custos ocultos de *AWS Extended Support* e oportunidades de atualização tecnológica sem quebrar o modelo **offline-first**, o pipeline integra um motor completo de análise de defasagem e modernização (`src/eol_catalog.py`, `src/version_extractors.py`, `src/modernization_analyzer.py`).

### 1. Fontes de Sinais de Versão e Convenção da Pasta `snapshots/`

O extrator (`src/version_extractors.py`) consolida sinais de versão a partir de múltiplas fontes, por ordem de riqueza:

1. **Snapshots JSON Locais (`contas/<conta>/snapshots/` ou `--input-dir`):** Caso existam arquivos `*.json` na subpasta `snapshots/` (ou no diretório de entrada da conta `--input-dir`), são lidos automaticamente nos formatos nativos da AWS CLI: `DBInstances` (`aws rds describe-db-instances`), `Functions` (`aws lambda list-functions`), `CacheClusters` (`aws elasticache describe-cache-clusters`), `Clusters` (`aws memorydb describe-clusters`), `cluster` (`aws eks describe-cluster`), `InstanceInformationList` (`aws ssm describe-instance-information`), `Reservations` (`aws ec2 describe-instances`) e `DomainStatusList` (`aws opensearch describe-domains`).
2. **Planilha de Vulnerabilidades PLA (`--vulnerabilities-file`):** Extrai sistema operacional de servidores (`Sistema Operacional`) e versões de runtimes/middlewares críticos (`OpenSSL`, `Python`, `Node.js`, `Java`, `.NET`, `PHP`, `NGINX`, `PostgreSQL`, `MySQL`, `Redis`), além de agrupar pacotes específicos de SO na aba `Pacotes SO (PLA)` da planilha Excel.
3. **Detecção de Lacunas nos CSVs e Investigação Manual:** Serviços sensíveis a versão (`rds:db`, `rds:cluster`, `lambda:function`, `ec2:instance`, `elasticache:cluster`, `elasticache:replicationgroup`, `memorydb:cluster`, `eks:cluster`, `es:domain`, `opensearch:domain`, `ecs:cluster`) sem versão inferida em snapshots ou PLA são listados em `Investigação Manual` com o playbook de coleta correspondente (`PLAY-MOD-*`).

### 2. Catálogo EOL Híbrido, Reconciliação e Modo Offline (`--offline-eol`)

- **Coleta Online + Reconciliação:** Por padrão, `load_eol_catalog` consulta a API pública `endoflife.date` (fonte primária) e páginas oficiais de ciclo de vida do `AWS Docs` (fonte secundária para RDS, Lambda e EKS), reconciliando datas de EOL e registrando eventuais divergências no relatório. Os dados atualizados são persistidos em `catalog/eol_cache.json`.
- **Fallback Gracioso:** Em caso de indisponibilidade de rede, timeout ou erro HTTP, o pipeline aciona circuit-breaker, registra avisos (`[WARNING]`) no relatório e recai automaticamente para `catalog/eol_cache.json` e para o baseline versionado `catalog/eol_baseline.json`.
- **Flag `--offline-eol`:** Ignora totalmente requisições HTTP externas, utilizando exclusivamente o cache local e `catalog/eol_baseline.json` (ideal para ambientes isolados ou pipelines CI/CD).

### 3. Política Corporativa (`--eol-policy`) e Critério Consultivo de Recomendação

- **Alvo Recomendado (LTS / Política):** Por padrão, o analisador recomenda ciclos **LTS / Standard Support** ativos ou a versão homologada definida em `catalog/tech_policy.json` (customizável via `--eol-policy <caminho.json>`).
- **Visibilidade da Versão Estável Posterior:** Quando existe uma versão estável mais recente além do alvo recomendado (ex.: PostgreSQL `17` quando o alvo recomendado é `16`), o relatório exibe ambas explicitamente (`Versão Recomendada (Alvo)` e `Versão Estável Posterior`) com nota consultiva.
- **Cruzamento com Recursos Órfãos:** Componentes cuja versão está defasada e que simultaneamente constam como candidatos a órfãos são sinalizados para priorização de descomissionamento antes de qualquer esforço de upgrade.

### 4. Entregáveis Gerados de Modernização

- `output/markdowns/<conta>/relatorio_modernizacao_<conta>.md`: Relatório consultivo em Markdown com resumo executivo, avisos de fallback, matriz de componentes e caminhos de atualização, divergências entre fontes, pendências manuais e playbooks `PLAY-MOD-*` copiáveis em AWS CLI.
- `output/docs/<conta>/relatorio_modernizacao_<conta>.docx`: Versão corporativa formatada em Word (.docx).
- `output/spreadsheets/<conta>/relatorio_modernizacao_<conta>.xlsx`: Workbook Excel estilizado com até 4 abas: **Resumo Executivo**, **Componentes e Versões**, **Investigação Manual** e (condicional, quando houver pacotes secundários via PLA) **Pacotes SO (PLA)**.

---

## Relatório Executivo Consolidado e Controle por Recurso

Para oferecer uma visão única de tomada de decisão sem precisar cruzar manualmente diversas planilhas e relatórios especialistas, o pipeline executa uma camada final de consolidação multi-fonte através de `src/consolidated_analyzer.py` (`build_consolidated_report`) e `src/consolidated_models.py`, com exportação executiva e operacional via `src/exporters/consolidated_report.py` e `src/exporters/consolidated_excel.py`.

### 1. Consolidação Multi-Fonte e Separação Uso vs. Remoção

Cada recurso canônico do inventário (`InventoryReportData`) é correlacionado com Topologia & Ownership, Plano de Ação FinOps (`action_plan`, garantindo ausência de dupla contagem de economia), Auditoria de Órfãos, Modernização/EOL e (quando informado via `--vulnerabilities-file`) Correlação PLA, recebendo uma classificação única de uso:

- **`Pode Ser Removido (Confirmado Órfão)`**: Comprovação direta no inventário de ausência de dependências ativas.
- **`Candidato a Remoção / Desativação`**: Forte evidência de ociosidade ou nomenclatura temporária (`teste`, `tmp`, `poc`), sujeito à validação do playbook correspondente.
- **`Em Uso - Requer Ação`**: Recurso ativo em operação com ação recomendada de otimização FinOps, upgrade/investigação de versão EOL ou remediação de vulnerabilidades PLA (`Média` ou superior).
- **`Em Uso (Saudável)`**: Recurso ativo sem pendências críticas identificadas nas frentes analisadas.
- **`Governança Corporativa (Baseline)`**: Recursos mandatórios de segurança/auditoria segregados na aba própria para não poluir a fila de validação das squads.

### 2. Matriz de Prioridade, Risco e Impacto

- **Prioridade (`P1 - Imediata` a `P4 - Baixa`):** Calculada a partir da combinação de risco, impacto, confirmação de recurso órfão e sobreposição entre ociosidade e risco de segurança/EOL (`has_orphan_risk_overlap` — *Quick Win Duplo*, onde remover o recurso elimina custo e risco simultaneamente).
- **Risco (`Crítico`, `Alto`, `Médio`, `Baixo`):** Considera severidade de vulnerabilidades PLA (`Crítica`, `Alta`, `Média`), status EOL vencido/iminente, criticidade da aplicação (`Alta`/`Crítica`/`Tier 1`) e exposição de superfície de rede em recursos candidatos a remoção.
- **Impacto (`Alto`, `Médio`, `Baixo`):** Pondera economia mensal estimada, categoria de impacto FinOps (`Alto`/`Médio`), criticidade da aplicação e status de uso.

### 3. Entregáveis Consolidados Gerados

- `output/markdowns/<conta>/relatorio_consolidado_<conta>.md`: Relatório executivo consolidado em Markdown contendo escopo e fontes consolidadas, scorecard executivo unificado, separação entre recursos em uso por aplicação/squad e elegíveis para remoção/desativação, recomendações priorizadas (P1–P4) e guia de validação.
- `output/docs/<conta>/relatorio_consolidado_<conta>.docx`: Versão corporativa formatada em Word (`.docx`) gerada via `convert_markdown_to_docx`.
- `output/spreadsheets/<conta>/controle_recursos_<conta>.xlsx`: Planilha de controle operacional com 4 abas:
  1. **`Dashboard Executivo`**: Cartões de KPI e tabela de acompanhamento dinâmico via fórmulas Excel (`COUNTIF`/`COUNTA`) para medir o percentual de validação com as equipes.
  2. **`Controle de Recursos`**: Tabela de 24 colunas por recurso gerenciável, incluindo colunas editáveis com listas suspensas (*dropdowns*) nativas do Excel: **`Validado com a Equipe?`** (`Sim` / `Não`) e **`Decisão Final`** (`Pendente` / `Manter` / `Remover / Desativar` / `Otimizar / Modernizar`).
  3. **`Recomendações Priorizadas`**: Iniciativas executivas consolidadas ordenadas por prioridade, risco e economia mensal/anual.
  4. **`Governança Corporativa`**: Listagem segregada dos componentes de baseline organizacional.

---

## Execução de Testes Automatizados

O projeto adota uma cobertura abrangente com testes unitários, testes de integração de exportadores e teste ponta a ponta (*E2E*).

Para rodar toda a suite de testes:

```bash
python -m pytest -v
```

Exemplo de saída esperada:
```text
============================= test session starts =============================
platform win32 -- Python 3.15.0, pytest-9.1.1, pluggy-1.7.0
rootdir: C:\Users\andre.luiz\Documents\github\resources multicanais
collected 188 items

tests/test_account_resolver.py ......                                    [  3%]
tests/test_consolidated_analyzer.py .....                                [  5%]
tests/test_consolidated_exporters.py .....                               [  8%]
tests/test_consolidated_models.py ..                                     [  9%]
tests/test_correlator.py .......                                         [ 13%]
tests/test_diagram_renderer.py ..........                                [ 18%]
tests/test_docx_exporter.py ......                                       [ 21%]
tests/test_e2e.py ...............                                        [ 29%]
tests/test_eol_catalog.py ..............                                 [ 37%]
tests/test_excel_exporter.py ..........                                  [ 42%]
tests/test_finops.py .....                                               [ 45%]
tests/test_finops_action_plan.py ....                                    [ 47%]
tests/test_finops_analyzer.py ...                                        [ 48%]
tests/test_finops_report_exporter.py ....                                [ 51%]
tests/test_ingestion.py ........                                         [ 55%]
tests/test_markdown_exporter.py .....                                    [ 57%]
tests/test_models.py .....                                               [ 60%]
tests/test_modernization_analyzer.py ........                            [ 64%]
tests/test_modernization_exporters.py ....                               [ 67%]
tests/test_modernization_models.py ...                                   [ 68%]
tests/test_orphan_analyzer.py ...........                                [ 74%]
tests/test_orphan_report_exporter.py ......                              [ 77%]
tests/test_topology_analyzer.py ......                                   [ 80%]
tests/test_topology_models.py .                                          [ 81%]
tests/test_topology_report_exporter.py .....                             [ 84%]
tests/test_version_extractors.py ..........                              [ 89%]
tests/test_vulnerability_analyzer.py ...........                         [ 95%]
tests/test_vulnerability_excel.py ....                                   [ 97%]
tests/test_vulnerability_models.py .....                                 [100%]

============================= 188 passed in 37.51s =============================
```

Para rodar apenas um arquivo de teste específico:
```bash
python -m pytest tests/test_topology_analyzer.py -v
```

---

## Licença e Governança

Este projeto é de uso interno para auditoria e otimização financeira de nuvem.

> [!WARNING]
> Todas as classificações e estimativas de FinOps constituem recomendações consultivas para priorização técnica e não devem ser executadas de maneira destrutiva sem alinhamento prévio com os responsáveis pelo negócio.
