# CardioIA — Fase 4: Assistente Cardiológico Virtual (Visão Computacional)

Protótipo de **Assistente Cardiológico Virtual** desenvolvido no contexto do projeto integrador **CardioIA (FIAP)**, aplicando técnicas de **Visão Computacional** e **Redes Neurais Convolucionais (CNNs)** para pré-processamento, classificação e apresentação interpretável de imagens médicas simuladas de Eletrocardiograma (ECG).

> **Aviso de uso responsável:** Este projeto tem finalidade estritamente acadêmica e demonstrativa. Os resultados gerados pelo modelo são simulados e **não substituem laudo, diagnóstico ou conduta médica**.
> **Link Github:** https://github.com/FabricioMouzer/fiap-segundo-ano-2026/tree/main

## Equipe e Divisão de Tarefas

| Integrante | RM | Responsabilidades Principais | 
| ----- | ----- | ----- | 
| **Fabrício Mouzer Brito** | RM566777 | Arquitetura do repositório, pipeline de pré-processamento (Parte 1) e auditoria de integridade/duplicatas do dataset. | 
| **Enzo Nunes Castanheira Gloria da Silva** | RM567599 | Implementação da CNN simples do zero, configuração de hiperparâmetros e validação das curvas de treinamento. | 
| **Larissa Nunes Moreira Reis** | RM568280 | Implementação do Transfer Learning com VGG16 + Fine-Tuning, análise comparativa de métricas e protótipo interativo (Gradio). | 
| **Gabriel Rapozo Guimarães Soares** | RM568480 | Relatório técnico da Parte 1, consolidação das evidências visuais, documentação final (`README.md`) e revisão de entrega. | 

## Estrutura do Repositório

```
CardioIA-Fase4-Visao-Computacional/
├── data/
│   └── manifesto_preprocessamento.csv               # Registro auditável de todas as imagens e splits
├── docs/
│   └── relatorios/
│       └── RELATORIO_PREPROCESSAMENTO_ECG.md        # Relatório técnico da Parte 1
├── evidencias/
│   ├── parte-1/
│   │   ├── distribuicao_splits.png
│   │   ├── comparacao_antes_depois.png
│   │   └── resumo_pipeline_parte1.json
│   └── parte-2/
│       ├── matriz_confusao_CNN_Simples_Zero.png
│       ├── matriz_confusao_VGG16_Transfer_Learning.png
│       ├── curvas_comparacao_modelos.png
│       ├── comparacao_modelos_parte2.csv
│       ├── prototipo_gradio_normal.png
│       └── prototipo_gradio_arritmia.png
├── models/
│   └── class_names.json                             # Mapeamento das 4 classes clínicas
├── notebooks/
│   ├── 01_preprocessamento_ecg.ipynb                # Parte 1: Ingestão, limpeza, padronização e splits
│   └── 02_classificacao_cnn_transfer_learning.ipynb # Parte 2: CNN do zero, VGG16 e protótipo Gradio
├── .gitignore
└── README.md

```

## Download do Modelo Treinado (`.keras`)

Por ultrapassar o limite de 100 MB por arquivo do GitHub, o modelo vencedor salvo (`melhor_modelo_ecg.keras`) está hospedado externamente no Google Drive (e ignorado no `.gitignore`):

* **Modelo VGG16 (Transfer Learning + Fine-Tuning):** `[https://drive.google.com/drive/folders/1RniMMh7w61rudtIWC_HiPDqRs-5m3yWl?usp=drive_link]`

## Parte 1 — Pré-processamento e Organização das Imagens

* **Dataset público utilizado:** *ECG Images Dataset of Cardiac Patients* (`jirathp/ecg-images-dataset-of-cardiac-patients`, Kaggle — 194 MB).

* **Auditoria de integridade e deduplicação (MD5):** das **928 imagens brutas** (0 arquivos corrompidos), foram identificadas e removidas **437 duplicatas exatas (47,1%)**, evitando vazamento de dados (*data leakage*) entre treino, validação e teste. Restaram **491 imagens únicas válidas** (originalmente `JPEG`, `RGB`, `2213 x 1572`).

* **Padronização aplicada:**

  * Conversão de formato para **PNG** (sem perdas) e modo **RGB (3 canais)**.

  * Redimensionamento para **`224 x 224` pixels** com filtro `LANCZOS` (compatível com arquiteturas VGG16/ResNet).

  * Normalização validada no intervalo **`[0.0000, 1.0000]`** (média global `0.9436`).

  * Divisão estratificada **70% Treino / 15% Validação / 15% Teste** (`SEED = 42`).

### Distribuição Final por Classe e Conjunto

| Classe Clínica | Brutas | Únicas | Treino (70%) | Validação (15%) | Teste (15%) | 
| ----- | ----- | ----- | ----- | ----- | ----- | 
| `batimentos_anormais` | 233 | 233 | 163 | 35 | 35 | 
| `normal` | 284 | 142 | 99 | 21 | 22 | 
| `historico_infarto` | 172 | 86 | 60 | 13 | 13 | 
| `infarto_miocardio` | 239 | 30 | 21 | 5 | 4 | 
| **Total** | **928** | **491** | **343** | **74** | **74** | 

As justificativas detalhadas de cada etapa estão documentadas em [`docs/relatorios/RELATORIO_PREPROCESSAMENTO_ECG.md`](docs/relatorios/RELATORIO_PREPROCESSAMENTO_ECG.md).

## Parte 2 — Classificação com CNN e Transfer Learning

Para lidar com o tamanho reduzido e o desbalanceamento após a deduplicação, o treinamento utilizou:

* **`class_weight` balanceado** calculado apenas no treino (`batimentos_anormais`: `0.526`, `historico_infarto`: `1.429`, `infarto_miocardio`: `4.083`, `normal`: `0.866`).

* **Data Augmentation clinicamente seguro para ECG:** apenas translação leve, zoom e contraste — sem espelhamentos (*flips*), preservando a polaridade fisiológica das ondas P, QRS e T.

* **Callbacks:** `EarlyStopping` e `ReduceLROnPlateau` monitorando `val_loss`.

### Comparativo no Conjunto de Teste (74 imagens)

| Modelo | Acurácia | Precisão (Macro) | Recall (Macro) | F1-score (Macro) | F1-score (Weighted) | 
| ----- | ----- | ----- | ----- | ----- | ----- | 
| **CNN Simples (do zero)** | 29,73% | 0,0743 | 0,2500 | 0,1146 | 0,1363 | 
| **VGG16 (Transfer Learning + Fine-Tuning)** | **70,27%** | **0,6493** | **0,6649** | **0,6042** | **0,7334** | 

### Desempenho por Classe — Modelo Vencedor (VGG16)

| Classe Clínica | Precisão | Recall | F1-score | Suporte | 
| ----- | ----- | ----- | ----- | ----- | 
| `batimentos_anormais` | 0,94 | 0,86 | 0,90 | 35 | 
| `historico_infarto` | 0,75 | 0,46 | 0,57 | 13 | 
| `infarto_miocardio` | 0,19 | 0,75 | 0,30 | 4 | 
| `normal` | 0,72 | 0,59 | 0,65 | 22 | 

**Análise dos resultados:**

* A **CNN treinada do zero** (102.660 parâmetros) sofreu com a baixa quantidade de amostras de treino (343 imagens) e colapsou para a classe `normal` após o `EarlyStopping` restaurar a época 1.

* O **Transfer Learning com VGG16** (extração de características + *fine-tuning* leve no bloco 5) elevou a acurácia em **+40,5 pontos percentuais** e o F1-macro em mais de **5x**, alcançando F1 de **0,90** em `batimentos_anormais` e **75% de recall** (3 de 4 casos) em `infarto_miocardio`.

## Protótipo Interativo (Gradio)

O notebook [`notebooks/02_classificacao_cnn_transfer_learning.ipynb`](notebooks/02_classificacao_cnn_transfer_learning.ipynb) inclui uma interface interativa em **Gradio** integrada ao modelo salvo (`melhor_modelo_ecg.keras`), permitindo:

* Upload de exames de ECG ou seleção rápida de exemplos do conjunto de teste;

* Exibição das probabilidades previstas para as 4 classes clínicas;

* Cartão de interpretação simulada com nível de atenção e aviso de uso responsável.

**Exemplos validados:**

* **ECG Normal:** classificado como *Padrão Regular — ECG Normal* (`52,8%` de confiança).

* **Batimentos Anormais:** classificado como *Atenção Moderada — Batimentos Anormais (Arritmia)* (`100,0%` de confiança).

## Como Reproduzir no Google Colab

1. **Parte 1 (Pré-processamento):** abra `notebooks/01_preprocessamento_ecg.ipynb` no Google Colab e clique em **Ambiente de execução → Executar tudo**.

2. **Parte 2 (Treinamento, Avaliação e Protótipo):**

   * Abra `notebooks/02_classificacao_cnn_transfer_learning.ipynb` no Google Colab;

   * Ative a aceleração por GPU em **Ambiente de execução → Alterar tipo de ambiente de execução → GPU T4**;

   * Execute todas as células em sequência (a Célula 0 reconstrói automaticamente o dataset pré-processado caso a sessão seja nova) e utilize a interface Gradio ao final do notebook.
