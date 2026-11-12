# Especificação de Design: Renderização Visual de Diagramas de Arquitetura em Relatórios Word (.docx) e Imagens Autônomas

**Data:** 2026-11-12  
**Autor:** Antigravity & Time Técnico Multicanais  
**Ambiente Inicial:** Contas AWS Multicanais  
**Status:** Validado e Aprovado pelo Usuário  

---

## 1. Visão Geral e Contexto

No pipeline de auditoria e governança multicanais, o subsistema de topologia de aplicações (`src/topology_analyzer.py` e `src/exporters/topology_report.py`) mapeia componentes em camadas funcionais e gera definições estruturadas de diagramas no formato textual Mermaid (`flowchart LR`).

No entanto, ao converter os relatórios Markdown para documentos executivos Word (`.docx`) por meio de `src/exporters/docx_report.py`, o Microsoft Word não possui suporte nativo para interpretar a sintaxe textual do Mermaid. Como resultado, o diagrama é exibido como um bloco de texto monoespaçado em fonte Consolas (ex: `flowchart LR ... subgraph Ingress ... end`), sem apresentar o desenho gráfico da arquitetura.

Esta especificação define o design técnico para solucionar esse problema, introduzindo a renderização visual dos diagramas de arquitetura como imagens de alta resolução (PNG) incorporadas diretamente no Word (`.docx`), além de exportar os arquivos de imagem avulsos para uma pasta dedicada (`output/diagrams/`).

---

## 2. Objetivos e Requisitos

### 2.1 Requisitos Funcionais

1. **Renderização Visual no Word (.docx):**
   - O conversor de relatórios Word (`src/exporters/docx_report.py`) deve detectar blocos de código Mermaid (` ```mermaid ... ``` `) e substituir a exibição textual crua por uma imagem renderizada em PNG centralizada no documento.
   - Cada diagrama deve conter uma legenda corporativa discreta e padronizada (*Figura: Diagrama de Topologia & Arquitetura — [Nome da Aplicação]*).

2. **Geração de Imagens Autônomas (`output/diagrams/`):**
   - Os diagramas compilados em PNG devem ser persistidos no diretório `output/diagrams/` com nomenclaturas contextuais (ex: `diagrama_arquitetura_<conta>_<nome_app>.png`), viabilizando seu uso direto em apresentações executivas (PowerPoint), wikis corporativas (Confluence) ou chamados técnicos.

3. **Mecanismo de Renderização Híbrido e Resiliente (`src/exporters/diagram_renderer.py`):**
   - **Camada 1 (Local):** Se a ferramenta Mermaid CLI (`mmdc`) estiver instalada no sistema operacional, a imagem é gerada localmente via linha de comando (100% offline).
   - **Camada 2 (Web API Nativa):** Se `mmdc` não estiver disponível e o acesso web estiver habilitado, a imagem é obtida via requisição HTTP padronizada (`https://kroki.io/mermaid/png` com fallback para `https://mermaid.ink/img/<base64>`) usando exclusivamente a biblioteca padrão do Python (`urllib.request`). Nenhuma dependência externa de `pip` é requerida.
   - **Camada 3 (Fallback Seguro):** Caso a máquina esteja sem conexão à internet e sem `mmdc` local (ou ocorra timeout/erro), o pipeline não falha: mantém o bloco de texto Consolas no documento Word e emite um aviso no console.

4. **Controle via Linha de Comando:**
   - Adicionar o parâmetro `--no-diagram-images` na CLI (`src/main.py`) para permitir a execução forçada em modo 100% offline sem tentativas de rede.

---

## 3. Arquitetura e Estrutura dos Módulos

```
src/
├── exporters/
│   ├── diagram_renderer.py     # [NOVO] Módulo independente de compilação Mermaid -> PNG
│   ├── docx_report.py          # [ATUALIZADO] Detecção de mermaid, inserção de imagem e legenda
│   ├── topology_report.py      # Geração do relatório Markdown de topologia
│   └── excel.py                # Geração da pasta de trabalho Excel
└── main.py                     # [ATUALIZADO] Parâmetro --no-diagram-images e pasta diagrams/
```

### 3.1 Módulo `src/exporters/diagram_renderer.py`

#### Interface Pública
```python
def render_mermaid_to_png(
    mermaid_code: str,
    output_png_path: Union[str, Path],
    timeout_seconds: int = 10,
    allow_web: bool = True
) -> Optional[Path]:
    """
    Renderiza código Mermaid para um arquivo PNG.
    
    Tenta primeiramente via Mermaid CLI local (`mmdc`).
    Se indisponível e allow_web=True, consulta Kroki (com fallback para mermaid.ink).
    Em caso de falha de todos os métodos ou timeout, retorna None.
    """
```

#### Fluxo Interno
1. **Sanitização de Entrada:** Remove marcadores de bloco de código (` ```mermaid `, ` ``` `) e espaços em branco excedentes. Se o código resultante estiver vazio, retorna `None`.
2. **Estratégia Local (`mmdc`):**
   - Usa `shutil.which("mmdc")` para checar presença no PATH.
   - Se encontrado, grava arquivo temporário `.mmd` e executa:
     `mmdc -i <temp.mmd> -o <output.png> -b transparent -t default`
   - Valida existência e tamanho do arquivo gerado.
3. **Estratégia Web (Kroki API com Fallback):**
   - Endpoint primário: `POST https://kroki.io/mermaid/png`
     - Headers: `{"Content-Type": "text/plain; charset=utf-8", "User-Agent": "AWS-FinOps-Pipeline"}`
     - Body: Código Mermaid codificado em UTF-8.
     - Timeout: `timeout_seconds` (padrão: 10s).
   - Endpoint secundário (se Kroki retornar status != 200 ou falhar):
     - `GET https://mermaid.ink/img/<base64_url>`
   - Validação de integridade: Garante que os bytes retornados iniciam com a assinatura PNG (`\x89PNG`) ou JPEG (`\xff\xd8`).
   - Gravação atômica do arquivo de imagem no caminho especificado.
4. **Tratamento de Exceções:** Captura `urllib.error.URLError`, `urllib.error.HTTPError`, `TimeoutError`, `subprocess.SubprocessError` e registra avisos pontuais no console, retornando `None`.

---

### 3.2 Atualização em `src/exporters/docx_report.py`

O parser de Markdown que compila o documento Word será aprimorado:

1. **Rastreamento de Contexto:**
   - Durante o percurso das linhas, armazena o último título de nível 2 ou 3 processado (ex: `Aplicação: app-vdo` ou `Arquitetura: multicanais-dev`).
2. **Tratamento do Bloco Mermaid:**
   - Ao detectar fechamento de um bloco com linguagem `mermaid`:
     - Determina o nome do arquivo da imagem:
       `output/diagrams/diagrama_arquitetura_<contexto_sanitizado>.png`
     - Invoca `render_mermaid_to_png(...)`.
     - **Caso de Sucesso:**
       - Cria um parágrafo centralizado.
       - Insere a imagem com largura fixa de 6.0 polegadas (`doc.add_picture(str(png_path), width=Inches(6.0))`).
       - Insere parágrafo de legenda centralizado em itálico e fonte cinza.
     - **Caso de Falha ou Fallback:**
       - Executa o tratamento padrão anterior: cria bloco monoespaçado em Consolas 8.5pt com fundo cinza.

---

### 3.3 Atualização em `src/main.py` e CLI

1. **Criação da Pasta de Diagramas:**
   - Define `diagrams_dir = out_dir / "diagrams"` e garante sua criação (`mkdir(parents=True, exist_ok=True)`).
2. **Novo Argumento na CLI:**
   - `--no-diagram-images`: Flag booleana (padrão `False`). Quando ativada, desabilita requisições web para renderização de diagramas, operando em modo estritamente local/texto.
3. **Encaminhamento no Pipeline:**
   - Passa `diagrams_dir` e `allow_web_diagrams=not args.no_diagram_images` para `convert_markdown_to_docx`.

---

## 4. Estrutura de Diretórios de Saída

```
output/
├── docs/
│   ├── relatorio_<conta>.docx
│   ├── relatorio_oportunidades_finops_<conta>.docx
│   ├── relatorio_recursos_orfaos_<conta>.docx
│   └── relatorio_arquitetura_aplicacoes_<conta>.docx  # [COM DIAGRAMAS EMBUTIDOS]
├── diagrams/                                           # [NOVO DIRETÓRIO]
│   ├── diagrama_arquitetura_<conta>_<app_1>.png
│   └── diagrama_arquitetura_<conta>_<app_2>.png
├── markdowns/
│   └── relatorio_arquitetura_aplicacoes_<conta>.md
└── planilhas/
    └── inventario_recursos_<conta>.xlsx
```

---

## 5. Estratégia de Testes

1. **Testes Unitários (`tests/test_diagram_renderer.py`):**
   - Sanitização de sintaxe Mermaid.
   - Validação de magic bytes de imagens (rejeição de payloads de erro e aceitação de PNG).
   - Mocking de sucesso HTTP via Kroki (escrita e retorno de `Path`).
   - Mocking de falha HTTP Kroki com fallback bem-sucedido para Mermaid.ink.
   - Mocking de falha total de rede com retorno gracioso de `None`.
   - Execução local via `mmdc` com mock de subprocess.
   - Comportamento com `allow_web=False`.

2. **Testes de Integração (`tests/test_docx_exporter.py`):**
   - Conversão de Markdown contendo bloco ````mermaid` com renderizador gerando PNG: valida que `doc.inline_shapes` contém a imagem inserida e a legenda existe.
   - Conversão de Markdown com renderizador desativado: valida que o fallback de texto Consolas permanece funcional.

3. **Testes End-to-End (`tests/test_e2e.py`):**
   - Execução da CLI completa com a flag `--no-diagram-images`.
   - Garantia de que a suíte completa (87+ testes) continua passando sem qualquer quebra de contrato.
