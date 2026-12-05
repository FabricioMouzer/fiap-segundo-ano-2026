# CardioIA — Fase 4: Coração em Imagens (Diagnóstico com Visão Computacional)

Protótipo acadêmico de **Assistente Cardiológico Virtual** baseado em Visão Computacional e Redes Neurais Convolucionais (CNNs) para triagem simulada de **Cardiomegalia** em radiografias torácicas (`Normal` vs. `Cardiomegalia`).

> **Aviso de escopo acadêmico e ética:** Este projeto tem finalidade exclusivamente educacional, utiliza dados públicos anonimizados (NIH ChestX-ray14 via `ChestMNIST`) e **não realiza diagnóstico médico real nem substitui avaliação clínica profissional**.

## Entregáveis Principais

- **Relatório Técnico (Parte 1 — Pré-processamento):** [`docs/relatorio_preprocessamento.md`](docs/relatorio_preprocessamento.md)
- **Notebook 1 (Pré-processamento — compatível com Google Colab, executado):** [`notebooks/01_preprocessamento_imagens.ipynb`](notebooks/01_preprocessamento_imagens.ipynb)
- **Notebook 2 (CNN do Zero vs. ResNet18 — compatível com Google Colab, executado):** [`notebooks/02_classificacao_cnn_transfer_learning.ipynb`](notebooks/02_classificacao_cnn_transfer_learning.ipynb)
- **Código Modular:** [`src/preprocessing.py`](src/preprocessing.py), [`src/models.py`](src/models.py), [`src/train_and_eval.py`](src/train_and_eval.py)
- **Protótipo Web Clínico (Flask):** [`app/app.py`](app/app.py) e [`app/templates/index.html`](app/templates/index.html)
- **Modelo Treinado (CPU):** [`artifacts/best_model.pth`](artifacts/best_model.pth) (`42,71 MB`) e [`artifacts/model_metadata.json`](artifacts/model_metadata.json)
- **Testes Automatizados (`pytest`):** [`tests/test_preprocessing.py`](tests/test_preprocessing.py) e [`tests/test_models_and_app.py`](tests/test_models_and_app.py) (`12/12` aprovados)

---

## 1. Dataset Público e Pré-processamento sem Data Leakage

Utilizamos o dataset oficial **`ChestMNIST` (`size=224`)** da biblioteca `medmnist`, derivado diretamente do **NIH ChestX-ray14**. Para garantir que a equipe e o tutor possam reproduzir o projeto sem baixar os `3,71 GB` originais do Zenodo, o subconjunto balanceado de **1.400 imagens (`40,47 MB`)** encontra-se versionado em `data/processed/`, preservando rigorosamente as partições oficiais por paciente (**0 sobreposições** verificadas por hash `SHA-256` em [`data/processed/metadata.csv`](data/processed/metadata.csv)):

| Split | Normal (`No Finding`) | Cardiomegalia (`Cardiomegaly`) | Total | Proporção | Balanceamento |
|---|---:|---:|---:|---:|---:|
| **`train`** | 490 | 490 | **980** | 70,0% | 50% / 50% |
| **`val`** | 105 | 105 | **210** | 15,0% | 50% / 50% |
| **`test`** | 105 | 105 | **210** | 15,0% | 50% / 50% |
| **Total** | **700** | **700** | **1.400** | **100%** | **50% / 50%** |

- **Padronização:** `224 × 224` pixels, 3 canais `RGB` (`.png` sem perdas), normalização `[0, 1]` e padronização ImageNet (`mean=[0.485, 0.456, 0.406]`, `std=[0.229, 0.224, 0.225]`), com suporte opcional a realce local **CLAHE**.
- **Data Augmentation clínico (somente treino):** rotação leve (`±7°`) e ajuste sutil de brilho/contraste (`±10%`), **sem flip horizontal** para preservar a assimetria anatômica cardíaca (*situs solitus*).

![Distribuição dos Splits](evidencias/distribuicao_splits.png)

![Amostras de Pré-processamento](evidencias/amostras_preprocessamento.png)

---

## 2. Comparação de Modelos no Conjunto de Teste (`210` imagens)

Comparamos lado a lado duas abordagens em PyTorch sobre o mesmo conjunto de teste inédito (`105` Normais + `105` Cardiomegalia):

| Abordagem | Arquitetura | Acurácia | Precisão | Recall | F1-Score | ROC-AUC | Parâmetros (Treináveis) |
|---|---|---:|---:|---:|---:|---:|---:|
| **CNN do Zero** | `SimpleCardioCNN` (4 blocos conv) | 62,38% | 64,13% | 56,19% | 59,90% | 0,6837 | 97.938 (97.938) |
| **Transfer Learning** | **`ResNet18` (`layer4` + `fc`)** | **75,24%** | **74,77%** | **76,19%** | **75,47%** | **0,8268** | 11.177.538 (8.394.754) |

- **Ganho do Transfer Learning:** a `ResNet18` pré-treinada na ImageNet superou a CNN treinada do zero em todas as métricas (**+12,86 p.p.** em Acurácia, **+20,00 p.p.** em Recall — reduzindo falsos negativos de `46` para `25` —, **+15,57 p.p.** em F1-Score e **+0,1431** em ROC-AUC) e foi selecionada como `artifacts/best_model.pth`.
- Métricas brutas registradas em [`evidencias/metrics_comparison.csv`](evidencias/metrics_comparison.csv) e [`evidencias/metrics_comparison.json`](evidencias/metrics_comparison.json).

![Curvas de Treinamento](evidencias/curvas_treinamento.png)

![Matrizes de Confusão](evidencias/matrizes_confusao.png)

![Comparação de Métricas e Curva ROC](evidencias/comparacao_metricas_e_roc.png)

---

## 3. Como Executar Localmente

### 3.1. Preparação do ambiente virtual

```bash
cd fase-4/cardioia-coracao-em-imagens
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 3.2. Rodar testes automatizados

```bash
pytest -v
```

### 3.3. Executar o protótipo web em Flask

```bash
python app/app.py
```

Acesse `http://127.0.0.1:5000` no navegador. O painel permite enviar qualquer radiografia (`.png`/`.jpg`) ou clicar nos **4 botões de amostras prontas** do conjunto de teste (2 de Cardiomegalia e 2 Normais) para inferência instantânea em CPU.

### 3.4. Reproduzir os Notebooks (Local ou Google Colab)

- [`notebooks/01_preprocessamento_imagens.ipynb`](notebooks/01_preprocessamento_imagens.ipynb): reutiliza `data/processed/metadata.csv` automaticamente se já existir localmente (evitando novo download de 3,71 GB).
- [`notebooks/02_classificacao_cnn_transfer_learning.ipynb`](notebooks/02_classificacao_cnn_transfer_learning.ipynb): exibe os resultados salvos ou executa o treinamento completo definindo `RETRAIN = True`.

---

## 4. Estrutura de Pastas

```text
fase-4/cardioia-coracao-em-imagens/
├── README.md
├── .gitignore
├── requirements.txt
├── app/
│   ├── app.py
│   └── templates/index.html
├── artifacts/
│   ├── best_model.pth
│   └── model_metadata.json
├── data/
│   └── processed/
│       ├── metadata.csv
│       ├── preprocessing_summary.json
│       └── {train,val,test}/{normal,cardiomegalia}/*.png
├── docs/
│   └── relatorio_preprocessamento.md
├── evidencias/
│   ├── distribuicao_splits.png
│   ├── amostras_preprocessamento.png
│   ├── curvas_treinamento.png
│   ├── matrizes_confusao.png
│   ├── comparacao_metricas_e_roc.png
│   ├── metrics_comparison.csv
│   ├── metrics_comparison.json
│   └── test_predictions.csv
├── notebooks/
│   ├── 01_preprocessamento_imagens.ipynb
│   └── 02_classificacao_cnn_transfer_learning.ipynb
├── src/
│   ├── preprocessing.py
│   ├── models.py
│   └── train_and_eval.py
└── tests/
    ├── test_preprocessing.py
    └── test_models_and_app.py
```

---

## 5. Governança, Limitações e Ética em IA na Saúde

- **Privacidade e dados públicos:** o dataset NIH ChestX-ray14 / ChestMNIST é público e desidentificado, sem informações pessoais identificáveis (PII) ou prontuários reais.
- **Limitações técnicas:** o subconjunto de 1.400 imagens em resolução `224×224` é adequado para demonstração acadêmica e execução em CPU, mas não captura a resolução diagnóstica de radiografias DICOM originais (`1024×1024+`) nem substitui validação clínica multicêntrica. Além disso, os rótulos do NIH são minerados por NLP e podem apresentar ruído ou comorbidades concomitantes.
- **Supervisão humana obrigatória:** a presença de `25` falsos negativos e `27` falsos positivos no conjunto de teste evidencia que sistemas de IA em saúde devem operar exclusivamente como apoio à triagem sob supervisão médica rigorosa.

## Equipe e Divisão de Tarefas

| Integrante | RM | Responsabilidades na Fase 4 |
|---|---|---|
| **Fabrício Mouzer Brito** | RM566777 | Arquitetura geral, seleção do dataset `ChestMNIST (224×224)` / NIH, pipeline de pré-processamento sem *data leakage* (`src/preprocessing.py`) e integração do repositório. |
| **Enzo Nunes Castanheira Gloria da Silva** | RM567599 | Implementação e treinamento comparativo dos modelos em PyTorch (`SimpleCardioCNN` e `ResNet18` via Transfer Learning em `src/models.py` e `src/train_and_eval.py`). |
| **Larissa Nunes Moreira Reis** | RM568280 | Desenvolvimento dos notebooks compatíveis com Google Colab (`01_preprocessamento_imagens.ipynb` e `02_classificacao_cnn_transfer_learning.ipynb`), avaliação de métricas/Curva ROC e evidências visuais. |
| **Gabriel Rapozo Guimarães Soares** | RM568480 | Protótipo web clínico em Flask (`app/app.py`), suíte de testes automatizados (`tests/`), relatório técnico (`docs/relatorio_preprocessamento.md`) e revisão de governança/ética. |
