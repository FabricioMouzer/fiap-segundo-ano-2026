# FIAP — Projeto Integrador CardioIA (Fase 4: Visão Computacional)

## Relatório Técnico — Parte 1: Pré-processamento e Organização de Imagens de ECG

**Projeto:** Assistente Cardiológico Virtual  
**Dataset:** ECG Images Dataset of Cardiac Patients (`jirathp/ecg-images-dataset-of-cardiac-patients`)  
**Ambiente:** Google Colab (Python)  
**Reprodutibilidade:** `SEED = 42`  

### Equipe

| Integrante | RM |
| :--- | :--- |
| Fabrício Mouzer Brito | RM566777 |
| Enzo Nunes Castanheira Gloria da Silva | RM567599 |
| Larissa Nunes Moreira Reis | RM568280 |
| Gabriel Rapozo Guimarães Soares | RM568480 |

---

## 1. Contexto e Seleção do Dataset

Para construir o protótipo do Assistente Cardiológico Virtual com Redes Neurais Convolucionais (CNNs), selecionou-se o conjunto público **ECG Images Dataset of Cardiac Patients** (194 MB no Kaggle). A escolha mantém continuidade clínica direta com o domínio cardiológico do CardioIA, apresenta quatro classes diagnósticas bem definidas — *Normal*, *Batimentos Anormais*, *Histórico de Infarto* e *Infarto do Miocárdio* — e possui volume adequado para execução reprodutível em ambiente de nuvem (Google Colab).

---

## 2. Auditoria de Qualidade e Remoção de Duplicatas

Na ingestão inicial, o pipeline identificou **928 imagens brutas** e **0 arquivos corrompidos**, todas originalmente em formato `JPEG`, espaço de cor `RGB` (3 canais) e resolução uniforme de `2213 × 1572` pixels. Entretanto, a auditoria de integridade por hash `MD5` revelou um achado crítico: **437 arquivos (47,1% do total) eram cópias exatas** em nível de bytes, restando **491 imagens únicas válidas**.

> **Impacto metodológico da deduplicação:** Sem a remoção prévia por hash MD5, cópias idênticas seriam distribuídas simultaneamente entre treino, validação e teste (*data leakage*), inflando artificialmente a acurácia das CNNs na Parte 2. Também descartou-se a hipótese de complementar a classe minoritária (`infarto_miocardio`) com imagens de outra fonte externa para evitar viés de domínio (*shortcut learning* por diferenças de grade ou cabeçalho do exame).

---

## 3. Particionamento Estratificado (Treino, Validação e Teste)

As 491 imagens únicas foram divididas de forma estratificada na proporção **70% treino / 15% validação / 15% teste** com semente fixa (`SEED = 42`), preservando a distribuição relativa das quatro classes em todos os subconjuntos e garantindo zero sobreposição de hashes entre partições.

| Classe Clínica | Brutas | Únicas | Treino (70%) | Validação (15%) | Teste (15%) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `batimentos_anormais` | 233 | 233 | 163 | 35 | 35 |
| `normal` | 284 | 142 | 99 | 21 | 22 |
| `historico_infarto` | 172 | 86 | 60 | 13 | 13 |
| `infarto_miocardio` | 239 | 30 | 21 | 5 | 4 |
| **Total** | **928** | **491** | **343** | **74** | **74** |

---

## 4. Etapas do Pipeline de Pré-processamento e Justificativas

* **Padronização de canais (RGB — 3 canais):** embora todas as imagens originais já fossem RGB, a conversão explícita via `img.convert("RGB")` garante blindagem contra eventuais entradas em escala de cinza ou RGBA e assegura compatibilidade direta com os pesos pré-treinados no ImageNet (VGG16 e ResNet) na Parte 2.
* **Redimensionamento para `224 × 224` pixels com filtro LANCZOS:** reduz o custo computacional de `2213 × 1572` para a dimensão padrão de entrada das arquiteturas de Transfer Learning. O filtro `LANCZOS` foi escolhido por preservar melhor a nitidez de traçados finos de alta frequência do eletrocardiograma em comparação à interpolação bilinear simples.
* **Conversão de formato (JPEG → PNG):** a exportação das imagens processadas em `PNG` (compressão sem perdas) evita artefatos de recompressão sobre as linhas do traçado cardíaco e da grade milimetrada.
* **Normalização de pixels (`[0, 255] → [0.0, 1.0]` em `float32`):** estabiliza os gradientes durante o treinamento da CNN do zero. A validação numérica sobre o conjunto processado confirmou intervalo exato `[0.0000, 1.0000]` e média global de `0.9436`, coerente com a predominância do fundo branco do papel de ECG.

---

## 5. Evidências Visuais e Validação Automatizada

O pipeline executou testes automatizados de integridade ao final do processamento, confirmando:
* **0 duplicatas** entre os conjuntos de treino, validação e teste (`assert` por hash MD5);
* Dimensões exatas de **`224 × 224`** e modo **`RGB`** em amostras auditadas;
* Geração dos artefatos de rastreabilidade (`manifesto_preprocessamento.csv` e `resumo_pipeline_parte1.json`).

### Distribuição Estratificada dos Conjuntos
![Distribuição dos Splits](../../evidencias/parte-1/distribuicao_splits.png)

### Comparação Visual (Antes e Depois do Pré-processamento)
![Comparação Antes e Depois](../../evidencias/parte-1/comparacao_antes_depois.png)

---

## 6. Implicações e Próximos Passos (Parte 2)

Com a base higienizada e livre de vazamento de dados, o principal desafio identificado para a etapa de modelagem é o desbalanceamento da classe `infarto_miocardio` (30 imagens únicas). Na Parte 2, esse cenário será mitigado com:
1. **Pesos de classe (`class_weight`)** na função de perda;
2. **Data Augmentation** restrito exclusivamente ao conjunto de treino;
3. **Avaliação rigorosa** por matriz de confusão, precisão, recall e F1-score por classe, comparando uma **CNN treinada do zero** com **Transfer Learning (VGG16/ResNet)**.