# Especificação de Design: Auditoria de Defasagem Tecnológica (EOL) e Guia de Modernização

**Data:** 2026-11-19  
**Autor:** Antigravity & Time Técnico Multicanais  
**Ambiente:** Contas AWS Multicanais (`accounts.json` / `contas/`)  
**Status:** Validado e Aprovado pelo Usuário  

---

## 1. Visão Geral e Contexto

O pipeline **AWS Resource Mapping & FinOps** já consolida o inventário canônico de recursos AWS por conta, infere a topologia de aplicações, identifica oportunidades FinOps, detecta recursos órfãos e correlaciona vulnerabilidades da planilha corporativa PLA.

Para atender à nova demanda de **modernização tecnológica e gestão de ciclo de vida (EOL)**:
- O sistema deve identificar componentes, serviços gerenciados AWS, sistemas operacionais e softwares/runtimes internos em uso que estejam defasados ou próximos do fim de suporte.
- Deve sugerir **caminhos de atualização ou modernização**, informando sempre a **versão recomendada mais adequada** (priorizando LTS / *Standard Support* ou política corporativa homologada) **e** sinalizando quando existir uma **versão estável posterior** à frente da recomendada.
- Quando não for possível inferir a versão em uso (ou a versão recomendada) a partir dos arquivos disponíveis, o sistema **não deve adivinhar**: deve registrar o ativo para investigação e fornecer **playbooks práticos de investigação manual** (Console AWS, AWS CLI e comandos de inspeção dentro do SO).

---

## 2. Objetivos e Requisitos

### 2.1 Requisitos Funcionais

1. **Catálogo EOL Híbrido Multi-Fonte com Fallback Gracioso:**
   - Consultar online duas fontes públicas gratuitas (sem necessidade de credenciais AWS):
     1. **Fonte Primária:** API JSON pública do `endoflife.date` (`https://endoflife.date/api/<produto>.json`).
     2. **Fonte Secundária:** Páginas estáticas oficiais de ciclo de vida da AWS (*AWS Lambda Runtimes*, *Amazon EKS Kubernetes Release Calendar*, *Amazon RDS PostgreSQL / MySQL / MariaDB*).
   - **Detecção de Discrepâncias:** Quando ambas as fontes retornam dados para o mesmo produto/ciclo e houver divergência relevante (diferença > 7 dias na data de EOL ou divergência na versão suportada mais recente), marcar `discrepancy_detected = True`, registrar os dois valores e adotar o critério oficial da AWS (ou a data de EOL mais conservadora/antecipada quando aplicável).
   - **Degradação Graciosa (Zero Interrupção):** Se uma fonte online falhar (timeout, erro HTTP, ausência de rede, mudança de layout HTML), emitir `[WARNING]` no console e nos relatórios e utilizar a outra fonte. Se ambas falharem (ou se `--offline-eol` for informado), emitir `[WARNING]` e cair para `catalog/eol_cache.json` → `catalog/eol_baseline.json`.

2. **Extração Multi-Fonte de Versões em Uso:**
   - **Snapshots Locais AWS (Opcionais):** Auto-detectar arquivos JSON do AWS CLI em `<input_dir>/snapshots/` (ou `<input_dir>/`) para RDS, Lambda, ElastiCache/MemoryDB, EKS, EC2/SSM e OpenSearch.
   - **Planilha PLA (quando informada via `--vulnerabilities-file`):** Extrair `Sistema Operacional` e tecnologias de alto impacto (`Pacote`, `Versão da aplicacao`, `Nome da Vulnerabilidade`, `Evidência`) para SOs, runtimes, webservers, cripto e bancos; agrupar pacotes secundários do SO preservando a coluna `Solução` da PLA.
   - **Inventário CSV (Tag Editor):** Identificar todos os recursos de serviços sensíveis a versão (`rds:db`, `lambda:function`, `ec2:instance`, `eks:cluster`, `elasticache:cluster`, `memorydb:cluster`, `es:domain`/`opensearch`, `ecs:cluster`) sem versão confirmada por Snapshot ou PLA e marcá-los como `[INVESTIGAR MANUALMENTE]`.

3. **Cruzamento com Recursos Órfãos:**
   - Cruzar todos os achados com `OrphanAnalysisResult`. Se um ativo defasado ou sem versão inferida for `[CONFIRMADO ÓRFÃO]` ou `[CANDIDATO A ÓRFÃO]`, priorizar a recomendação de **avaliar descomissionamento antes de modernizar**.

4. **Recomendação Dupla de Versões e Caminho de Upgrade:**
   - Priorizar versão homologada definida em `catalog/tech_policy.json` (quando configurada); caso contrário, selecionar a versão **LTS / AWS Standard Support** vigente com maior janela de suporte.
   - Exibir explicitamente o campo **`latest_stable_version`** informando se há uma versão estável posterior além da recomendada.
   - Indicar caminhos de upgrade (saltos de múltiplas *major versions*, estratégia *Blue/Green*, migração imutável de SO via nova AMI em casos como *Amazon Linux 2 → AL2023*).

5. **Playbooks de Investigação Manual:**
   - Gerar playbooks executáveis (Console AWS, AWS CLI com instrução de exportação para `snapshots/`, e comandos internos de SO Linux/Windows) para todo ativo ou tecnologia cujo estado não possa ser inferido automaticamente.

6. **Entregáveis Dedicados por Conta:**
   - `output/markdowns/<conta>/relatorio_modernizacao_<conta>.md`
   - `output/docs/<conta>/relatorio_modernizacao_<conta>.docx`
   - `output/spreadsheets/<conta>/relatorio_modernizacao_<conta>.xlsx`

### 2.2 Requisitos Não Funcionais

- **Offline-first resiliente:** O pipeline nunca pode falhar por indisponibilidade de internet ou erro de scraping. Timeouts de rede curtos (máximo 5 segundos por requisição) e cache em memória por execução (evitando requisições duplicadas entre contas no modo `--accounts-dir`).
- **Isolamento estrito por conta:** Dados de snapshots e PLA nunca devem vazar entre contas.
- **Compatibilidade com dependências existentes:** Utilizar apenas biblioteca padrão (`urllib.request`, `html.parser`, `json`, `re`, `datetime`) para coleta e parsing, evitando novas dependências externas pesadas.

---

## 3. Arquitetura e Estrutura de Módulos

```text
catalog/
├── applications.json                 # [EXISTENTE] Catálogo de aplicações e ownership
├── eol_baseline.json                 # [NOVO] Base versionada de ciclos EOL (AWS, SO, runtimes, DBs)
├── eol_cache.json                    # [GERADO EM RUNTIME] Cache atualizado das consultas online
└── tech_policy.json                  # [NOVO] Política corporativa (janela EOL, versões homologadas, aliases)

src/
├── modernization_models.py           # [NOVO] Dataclasses e enums de status/recomendação/playbooks
├── eol_catalog.py                    # [NOVO] Provedores online (endoflife.date + AWS Docs), reconciliação e fallback
├── version_extractors.py             # [NOVO] Extratores de snapshots AWS CLI JSON, PLA e gaps do CSV
├── modernization_analyzer.py         # [NOVO] Motor de classificação, recomendação dupla, upgrade path e playbooks
├── exporters/
│   ├── modernization_report.py       # [NOVO] Exportador Markdown (convertido para .docx via docx_report)
│   └── modernization_excel.py        # [NOVO] Exportador Excel de 3 ou 4 abas (relatorio_modernizacao_<conta>.xlsx)
└── main.py                           # [ATUALIZADO] Integração no run_pipeline, flags --offline-eol e --eol-policy

tests/
├── test_eol_catalog.py               # [NOVO] Coleta online mockada, divergências e fallbacks
├── test_version_extractors.py        # [NOVO] Extração de snapshots JSON, normalização PLA e gaps CSV
├── test_modernization_analyzer.py    # [NOVO] Status EOL, dupla recomendação, órfãos e playbooks
├── test_modernization_exporters.py   # [NOVO] Validação dos arquivos MD, DOCX e XLSX gerados
└── test_e2e.py                       # [ATUALIZADO] Verificação dos novos artefatos e retorno de run_pipeline
```

---

## 4. Catálogo EOL Multi-Fonte e Reconciliação (`src/eol_catalog.py`)

### 4.1 Estrutura do Catálogo Normalizado

Cada produto canônico (ex.: `amazon-rds-postgresql`, `aws-lambda`, `amazon-eks`, `ubuntu`, `amazon-linux`, `windows-server`, `python`, `nodejs`, `java`, `dotnet`, `nginx`, `postgresql`, `mysql`, `redis`, `openssl`) possui uma lista de `ReleaseCycle`:
- `cycle`: string da versão/ramo (ex.: `"16"`, `"3.12"`, `"24.04"`, `"python3.9"`, `"2"`).
- `release_date`: data ISO opcional.
- `eol_date`: data ISO (`YYYY-MM-DD`), `None` (ativo sem EOL definido) ou booleano convertido (`eol=True` tratado como já expirado).
- `extended_support_date`: data ISO opcional (relevante para RDS/EKS *Extended Support* pago).
- `lts`: booleano indicando se é ciclo LTS / *Standard Support* de longa duração.
- `latest_patch`: última versão patch conhecida no ciclo (opcional).
- `source`: origem consolidada (`"endoflife.date"`, `"aws-docs"`, `"reconciled"`, `"cache"`, `"baseline"`).
- `discrepancy_note`: descrição textual quando `endoflife.date` e `aws-docs` divergirem.

### 4.2 Provedores Online e Regras de Reconciliação

1. **`EndoflifeDateProvider`**:
   - Consulta `GET https://endoflife.date/api/<product>.json` com `User-Agent` explícito e timeout de 5s.
   - Mapeia os campos padrão (`cycle`, `eol`, `lts`, `latest`, `extendedSupport`).
2. **`AwsDocsLifecycleProvider`**:
   - Consulta exclusivamente páginas HTML tabulares estáticas oficiais da AWS (configuráveis em um mapa de URLs no próprio módulo):
     - Lambda Runtimes (documentação oficial de *Lambda runtimes*)
     - Amazon EKS Release Calendar (documentação oficial de *EKS Kubernetes versions*)
     - Amazon RDS Release Calendars para PostgreSQL, MySQL e MariaDB (seções de *Supported DB engine versions* / *Release calendar*)
   - Utiliza `html.parser` para extrair tabelas contendo colunas de versão, *Standard Support End / Deprecation* e *Extended Support*.
   - Se a estrutura esperada da tabela não for encontrada (ex.: alteração de layout da AWS), lança exceção capturada pelo orquestrador, gerando `[WARNING]` sem interromper a execução.
3. **Reconciliador (`reconcile_product_cycles`)**:
   - Quando ambos os provedores retornam o mesmo `(product, cycle)`:
     - Compara `eol_date` (tolerância de **7 dias** para diferenças de fuso/formatação mês-dia).
     - Se a diferença for > 7 dias ou um marcar EOL e outro ativo, marca `discrepancy_detected = True`, preenche `discrepancy_note` (ex.: `"AWS Docs: 2026-06-30 vs endoflife.date: 2026-09-30"`) e adota a data **oficial da AWS Docs** (ou a mais antecipada caso a AWS Docs não informe data exata).
   - Compara também a versão mais recente ativa entre os dois provedores; se diferirem, registra em `catalog_discrepancies`.
4. **Cadeia de Fallback e Warnings**:
   - Todas as mensagens de aviso são acumuladas em `CatalogLoadMetadata.warnings` (além de impressas no stdout com prefixo `[!] Warning EOL:`) para aparecerem na aba executiva do Excel e no cabeçalho do relatório Markdown.
   - Em execuções `--accounts-dir`, o catálogo é carregado **uma única vez** no `main()` (ou passado pré-carregado para `run_pipeline`) para evitar repetição de chamadas HTTP.

### 4.3 Política Corporativa (`catalog/tech_policy.json`)

Arquivo JSON versionado e editável pelo usuário contendo:
- `approaching_eol_days`: inteiro (padrão `180`).
- `approved_versions`: mapa `<product_id> -> { "recommended_cycle": "...", "reason": "..." }` para fixar versões homologadas internamente.
- `product_aliases`: mapa extensível de strings normalizadas para IDs canônicos.

---

## 5. Extração Multi-Fonte de Versões em Uso (`src/version_extractors.py`)

### 5.1 Snapshots Locais AWS (Auto-Descoberta)

O extrator procura arquivos `*.json` em `<input_dir>/snapshots/` (e também aceita arquivos nomeados por convenção diretamente em `<input_dir>/`). A detecção do tipo de snapshot é feita pela **estrutura das chaves JSON** (independente do nome exato do arquivo):
- `DBInstances` → RDS (`DBInstanceIdentifier`, `DBInstanceArn`, `Engine`, `EngineVersion`, `MultiAZ`)
- `Functions` → Lambda (`FunctionName`, `FunctionArn`, `Runtime`, `PackageType`)
- `CacheClusters` → ElastiCache (`CacheClusterId`, `ARN`, `Engine`, `EngineVersion`)
- `Clusters` (MemoryDB `describe-clusters`, lista de objetos com `Name` e `EngineVersion` / `ARN`)
- `cluster` (EKS `describe-cluster`, objeto contendo `name`, `arn`, `version`, `platformVersion`) ou lista de objetos EKS `{ "cluster": ... }`
- `InstanceInformationList` → AWS SSM (`InstanceId`, `PlatformName`, `PlatformVersion`, `PlatformType`, `AgentVersion`)
- `Reservations` → EC2 (`InstanceId`, `ImageId`, `PlatformDetails`, `Tags`)
- `DomainStatusList` → OpenSearch / Elasticsearch (`DomainName`, `ARN`, `EngineVersion`)

Cada item extraído é vinculado ao `ResourceRecord` correspondente do inventário da conta (por ARN, identificador ou nome) para herdar `inferred_app` e `region`. Registros de snapshot cujo identificador não esteja nos CSVs são preservados com `source_hint = "Snapshot AWS (fora do CSV)"`.

### 5.2 Extração da Planilha PLA

Quando `VulnerabilityAccountReport` (ou `List[VulnerabilityRecord]`) estiver disponível para a conta:
1. **Sistema Operacional por Ativo:** Consolida `operating_system` por ativo único (`asset_key`), aplicando normalizador por regex + `product_aliases` para extrair `(product_id, version_cycle, raw_os_string)` (ex.: `"Ubuntu 22.04.3 LTS"` → `("ubuntu", "22.04")`; `"Red Hat Enterprise Linux 7.9"` → `("rhel", "7")`; `"Microsoft Windows Server 2019 Standard"` → `("windows-server", "2019")`).
2. **Tecnologias/Runtimes Principais:** Analisa `raw_fields["Pacote"]`, `raw_fields["Versão da aplicacao"]`, `vulnerability_name` e `raw_fields["Evidência"]` com padrões específicos para tecnologias centrais (`java`, `python`, `nodejs`, `dotnet`, `php`, `nginx`, `apache-httpd`, `tomcat`, `openssl`, `docker`, `containerd`, `postgresql`, `mysql`, `mariadb`, `redis`).
3. **Agrupamento de Pacotes Secundários:** Demais pacotes de SO presentes na PLA que não correspondam a tecnologias centrais do catálogo são agregados em `OsPackageFinding` por `(asset_key, package_name)`, mantendo versão detectada (se presente), contagem de CVEs, severidade máxima e texto consolidado da coluna `Solução` da PLA.

### 5.3 Lacunas do Inventário CSV (Gaps)

Recursos presentes no inventário CSV pertencentes a tipos sensíveis a versão (`ec2:instance`, `rds:db`, `lambda:function`, `eks:cluster`, `elasticache:cluster`, `memorydb:cluster`, `es:domain`, `opensearch:domain`, `ecs:cluster`) que **não** receberam versão confirmada nem de Snapshot AWS nem da PLA geram automaticamente um `ManualInvestigationItem` associado ao playbook correspondente.

---

## 6. Motor de Decisão, Modernização e Playbooks (`src/modernization_analyzer.py`)

### 6.1 Status e Priorização

Constantes canônicas de status:
- `EOL / Sem Suporte` (inclui versões já em *Extended Support* pago da AWS)
- `EOL Próximo` (expira em `<= approaching_eol_days`, padrão 180 dias)
- `Suportado (Upgrade Recomendado)` (versão suportada, mas inferior à recomendada LTS/política)
- `Atualizado (LTS / Standard)` (já na versão recomendada)
- `Investigar Manualmente` (sem versão inferida ou sem correspondência no catálogo)

Se o componente estiver ligado a um recurso marcado no `OrphanAnalysisResult` como `[CONFIRMADO ÓRFÃO]` ou `[CANDIDATO A ÓRFÃO]`, o campo `is_orphan_candidate = True` é ativado e a recomendação passa a destacar **"Avaliar Descomissionamento (Órfão) antes de Modernizar"**.

### 6.2 Regra de Recomendação Dupla

Para cada componente com produto mapeado no catálogo:
1. **`recommended_version` (Alvo Seguro Recomendado):**
   - Se existir entrada em `tech_policy.approved_versions[product]`, seleciona o ciclo homologado (rótulo de origem: `"Política Corporativa"`).
   - Caso contrário, entre os ciclos não expirados na data de referência da análise (`reference_date`, padrão `date.today()`), escolhe o ciclo `lts=True` mais recente (ou, em produtos sem flag LTS como Python/EKS/RDS, o ciclo ativo mais recente dentro de *Standard Support* que não esteja a menos de 180 dias do EOL, quando houver alternativa com janela maior).
2. **`latest_stable_version` (Versão Estável Posterior):**
   - Identifica o maior ciclo estável não expirado no catálogo para aquele produto.
   - Se `latest_stable_version != recommended_version` e for numericamente superior, informa explicitamente (ex.: `"3.13 (estável mais recente disponível)"`); se forem iguais, informa `"Mesma (já é a mais recente)"`.
3. **Caminho de Atualização (`upgrade_path`):**
   - Calcula distância de *major versions* entre `current_cycle` e `recommended_version`.
   - Para bancos de dados (RDS/PostgreSQL/MySQL/MariaDB) com salto > 1 *major version*: recomenda upgrade em etapas intermediárias ou *AWS Blue/Green Deployment* com validação de compatibilidade de queries/extensões.
   - Para EKS: recomenda atualização incremental de 1 versão *minor* por vez respeitando compatibilidade de *add-ons* e *node groups*.
   - Para SOs sem upgrade *in-place* suportado na AWS (*Amazon Linux 2*, *Ubuntu* entre múltiplas LTS, *RHEL* major): recomenda provisionamento imutável via nova Golden AMI / IaC em substituição à instância atual.
   - Para Lambda: recomenda atualização de `Runtime`, testes de compatibilidade de dependências/Lambda Layers e validação de *AWS SDK* embarcado.

### 6.3 Playbooks de Investigação Manual

Playbooks estruturados (`ModernizationPlaybookGuide`) cobrindo no mínimo:
- `PLAY-MOD-RDS`: Inspeção de Engine/Versão no RDS (`aws rds describe-db-instances --query "DBInstances[*].{ID:DBInstanceIdentifier,Engine:Engine,Version:EngineVersion}"`)
- `PLAY-MOD-LAMBDA`: Inspeção de Runtimes no Lambda (`aws lambda list-functions --query "Functions[*].{Name:FunctionName,Runtime:Runtime}"`)
- `PLAY-MOD-EC2-SSM`: Inspeção de SO/AMI via SSM & EC2 (`aws ssm describe-instance-information`, `aws ec2 describe-instances`)
- `PLAY-MOD-CACHE`: Inspeção de Engine ElastiCache / MemoryDB (`aws elasticache describe-cache-clusters`, `aws memorydb describe-clusters`)
- `PLAY-MOD-EKS`: Inspeção de versão Kubernetes no EKS (`aws eks list-clusters` + `aws eks describe-cluster`)
- `PLAY-MOD-OPENSEARCH`: Inspeção de versão OpenSearch/Elasticsearch (`aws opensearch list-domain-names` + `describe-domains`)
- `PLAY-MOD-OS-INTERNO`: Comandos de verificação direta dentro do SO Linux (`/etc/os-release`, `java -version`, `python3 --version`, `node -v`, `nginx -v`, `openssl version`, `systemctl list-units --type=service --state=running`) e Windows (`systeminfo`, `dotnet --list-runtimes`, `Get-Service`) para ativos sem SSM ou sem cobertura detalhada da PLA.

Cada playbook AWS CLI inclui a instrução explícita do arquivo JSON de saída em `contas/<conta>/snapshots/` para que a próxima execução do pipeline faça a detecção automaticamente.

---

## 7. Entregáveis e Integração no Pipeline

### 7.1 Relatório Markdown e Word (`.md` + `.docx`)

Gerado por `src/exporters/modernization_report.py` em `output/markdowns/<conta>/relatorio_modernizacao_<conta>.md` e convertido para `output/docs/<conta>/relatorio_modernizacao_<conta>.docx` via `convert_markdown_to_docx`:
1. Cabeçalho executivo (conta, data de análise, status das fontes online/cache/baseline e eventuais *warnings* ou divergências detectadas).
2. Resumo quantitativo (total analisado, EOL críticos, EOL próximos, upgrade recomendado, atualizados, investigação manual e candidatos a órfão).
3. Matriz de Prioridades e Roadmap de Modernização (agrupado por criticidade e aplicação/cluster).
4. Seção de Divergências entre Fontes (`endoflife.date` vs `AWS Docs`), quando houver.
5. Seção de Ativos Pendentes de Investigação Manual e Playbooks Executáveis (Console, AWS CLI e inspeção interna de SO).

### 7.2 Planilha Excel (`relatorio_modernizacao_<conta>.xlsx`)

Gerada por `src/exporters/modernization_excel.py` em `output/spreadsheets/<conta>/relatorio_modernizacao_<conta>.xlsx` seguindo a identidade visual de `src/exporters/excel.py` e `src/exporters/vulnerability_excel.py`:
- **Aba 1 (`Resumo Executivo`):** Cards de KPI, tabela de distribuição por Status EOL, quebra por Serviço/Camada, registro de Warnings da coleta e tabela de Divergências de Fonte.
- **Aba 2 (`Componentes e Versões`):** 1 linha por componente/recurso com versão identificada (`Recurso/Ativo`, `Aplicação`, `Serviço/Camada`, `Fonte da Versão`, `Tecnologia`, `Versão Atual`, `Status EOL`, `Data EOL`, `Versão Recomendada (Alvo)`, `Versão Estável Posterior`, `Caminho de Modernização`, `Candidato a Órfão?`, `Divergência de Fonte`). Auto-filtro, freeze panes e formatação condicional semântica por status.
- **Aba 3 (`Investigação Manual`):** Recursos AWS sem versão inferida e tecnologias sem match automático no catálogo, com `Playbook ID`, `Caminho no Console`, `Comando AWS CLI / SO` e `Arquivo Snapshot Esperado`.
- **Aba 4 (`Pacotes SO (PLA)`):** Criada quando houver achados de pacotes secundários vindos da PLA, agrupados por ativo e pacote com `Sistema Operacional`, `Severidade Máxima`, `Qtd CVEs`, `CVEs` e `Solução Recomendada (PLA)`.

### 7.3 Integração no `src/main.py`

- `run_pipeline` passa a aceitar `offline_eol: bool = False`, `eol_policy: str = ""` e `preloaded_eol_catalog: Optional[EolCatalog] = None` (para reuso em `--accounts-dir`).
- Executa `load_eol_catalog(...)` -> `extract_version_signals(...)` -> `analyze_modernization(...)` -> exportadores Markdown, DOCX e Excel.
- **Assinatura de retorno de `run_pipeline`:** Estender a tupla de retorno atual (7 elementos) para incluir `modernization_md_path` e `modernization_excel_file` (9 elementos), atualizando o desempacotamento em `tests/test_e2e.py`.
- **Novas flags CLI:** `--offline-eol` e `--eol-policy`.

---

## 8. Estratégia de Testes e Critérios de Aceite

1. **`tests/test_eol_catalog.py`:**
   - Sucesso combinado (`endoflife.date` + `AWS Docs`) sem divergência e com detecção explícita de divergência (> 7 dias / versão diferente).
   - Falha parcial (uma fonte cai → warning + uso da outra) e falha total (ambas caem → warning + fallback para `eol_cache.json` e `eol_baseline.json`).
   - Sobrescrita de versão homologada via `tech_policy.json` preservando `latest_stable_version`.
2. **`tests/test_version_extractors.py`:**
   - Parsing de snapshots JSON de RDS, Lambda, ElastiCache, EKS, EC2/SSM e OpenSearch.
   - Normalização de SOs e runtimes da PLA + agrupamento de pacotes secundários mantendo `Solução`.
   - Geração de itens `[INVESTIGAR MANUALMENTE]` quando apenas CSVs do Tag Editor estão presentes.
3. **`tests/test_modernization_analyzer.py`:**
   - Classificação exata nos 5 status usando `reference_date` determinística nos testes.
   - Recomendação dupla (`recommended_version` LTS/Standard + `latest_stable_version` posterior), caminhos multi-major/imutáveis e prioridade de descomissionamento para candidatos a órfão.
4. **`tests/test_modernization_exporters.py` e `tests/test_e2e.py`:**
   - Verificação estrutural do `.md`, `.docx` e das abas/colunas do `.xlsx`.
   - Execução completa E2E garantindo funcionamento mesmo sem internet (`offline_eol=True` e fallback com erro simulado de rede).
