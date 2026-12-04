# Guia Interno da Equipe — CardioIA Fase 4 (Coração em Imagens)

> **Aviso Interno:** Este documento é um **guia de apoio exclusivo para os integrantes do grupo** revisarem o que já foi implementado na Fase 4 e finalizarem a entrega no Portal da FIAP. Caso a equipe prefira manter o repositório apenas com os artefatos oficiais da disciplina, este arquivo (`GUIA_EQUIPE_FASE4.md`) pode ser removido antes do fechamento final.

---

## 1. Mapa do que Já Está Pronto (Entregáveis da Parte 1 e Parte 2)

Todos os requisitos técnicos do enunciado foram implementados, executados e validados em `fase-4/cardioia-coracao-em-imagens/`:

| Etapa | Requisito do Enunciado | Arquivo / Pasta no Repositório | Estado |
|---|---|---|---|
| **Parte 1** | Pipeline de pré-processamento (`224×224`, RGB, normalização, CLAHE e augmentation sem flip horizontal) | [`src/preprocessing.py`](src/preprocessing.py) | Pronto e testado |
| **Parte 1** | Dataset público (NIH ChestX-ray14 via `ChestMNIST`) balanceado e sem *data leakage* (`980` treino / `210` val / `210` teste) | [`data/processed/`](data/processed/) (`1.400` PNGs + `metadata.csv`) | Pronto e versionado |
| **Parte 1** | Notebook Python (compatível com Google Colab) executado com gráficos e tabelas | [`notebooks/01_preprocessamento_imagens.ipynb`](notebooks/01_preprocessamento_imagens.ipynb) | Executado com outputs salvos |
| **Parte 1** | Relatório técnico curto (1–2 páginas) com justificativas e governança | [`docs/relatorio_preprocessamento.md`](docs/relatorio_preprocessamento.md) | Pronto |
| **Parte 2** | Arquiteturas PyTorch (`SimpleCardioCNN` do zero + `ResNet18` Transfer Learning) | [`src/models.py`](src/models.py) | Pronto e testado |
| **Parte 2** | Treinamento comparativo em CPU, *early stopping*, métricas e gráficos no teste (`210` imgs) | [`src/train_and_eval.py`](src/train_and_eval.py) | Executado e validado |
| **Parte 2** | Pesos do melhor modelo selecionado (`ResNet18`) e metadados | [`artifacts/best_model.pth`](artifacts/best_model.pth) e [`artifacts/model_metadata.json`](artifacts/model_metadata.json) | Salvo e versionado |
| **Parte 2** | Notebook 2 (CNN vs. ResNet18, curvas, matrizes de confusão, acertos/erros) | [`notebooks/02_classificacao_cnn_transfer_learning.ipynb`](notebooks/02_classificacao_cnn_transfer_learning.ipynb) | Executado com outputs salvos |
| **Parte 2** | Prints/gráficos de avaliação (`distribuicao_splits.png`, `amostras_preprocessamento.png`, `curvas_treinamento.png`, `matrizes_confusao.png`, `comparacao_metricas_e_roc.png`) e CSV/JSON de métricas | [`evidencias/`](evidencias/) | Todos gerados |
| **Parte 2** | Protótipo de interface web simples em Flask | [`app/app.py`](app/app.py) e [`app/templates/index.html`](app/templates/index.html) | Pronto e testado |
| **Qualidade** | Suíte automatizada de testes unitários e de integração (`preprocessing`, modelos e rotas Flask) | [`tests/`](tests/) (`test_preprocessing.py`, `test_models_and_app.py`) | **12/12 aprovados (`pytest`)** |
| **Docs** | Documentação principal da Fase 4 e índice geral na raiz do repositório | [`README.md`](README.md) e [`../../README.md`](../../README.md) | Atualizados |

> **Importante — Sem downloads pesados nem retreinamento:**  
> A pasta `data/processed/` (**40,47 MB**) e o modelo treinado `artifacts/best_model.pth` (**42,71 MB**) **já estão versionados no Git**. Nenhum integrante precisa baixar os `3,71 GB` originais do Zenodo (`chestmnist_224.npz`) nem retreinar os modelos para rodar os notebooks, os testes ou o aplicativo Flask.

---

## 2. Como Rodar o Projeto no PC em 3 Minutos

### Windows (PowerShell)

```powershell
git pull origin main
cd fase-4\cardioia-coracao-em-imagens
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -v
python app\app.py
```

### Linux / macOS

```bash
git pull origin main
cd fase-4/cardioia-coracao-em-imagens
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -v
python app/app.py
```

Após subir o servidor Flask, abra **`http://127.0.0.1:5000`** no navegador.
- O painel conta com **4 botões de amostras prontas do conjunto de teste** (2 de *Cardiomegalia* e 2 *Normais*) para demonstração imediata em 1 clique, além do **upload manual** de qualquer radiografia (`.png`, `.jpg`, `.jpeg`).

---

## 3. Pontos-Chave para Apresentação / Defesa do Projeto

Caso o grupo apresente ou grave um vídeo demonstrando a solução, vale destacar estes três argumentos técnicos:

1. **Recorte Clínico e Decisões de Pré-processamento:**
   - Utilizamos o **`ChestMNIST (224×224)`** (derivado diretamente do **NIH ChestX-ray14** citado no enunciado), estruturando um problema binário cardiológico claro: **Normal (`No Finding`)** vs. **Cardiomegalia (`Cardiomegaly`)**, com `1.400` imagens balanceadas (`50% / 50%`) e separação oficial sem *data leakage* verificada por hash `SHA-256`.
   - **Por que NÃO usamos flip horizontal no Data Augmentation?** Porque a anatomia cardíaca é assimétrica (*situs solitus*, com o ápice do coração voltado para a esquerda). Espelhar a radiografia simularia uma *dextrocardia* artificial e confundiria o modelo. Usamos apenas rotação leve (`±7°`) e ajuste sutil de brilho/contraste (`±10%`) exclusivamente no treino.

2. **Ganho Comprovado do Transfer Learning (`ResNet18`) sobre a CNN do Zero (`SimpleCardioCNN`):**
   - No mesmo conjunto de teste inédito (`210` imagens):
     - **Acurácia:** `62,38%` → **`75,24%`** (`+12,86 p.p.`)
     - **Recall (sensibilidade para Cardiomegalia):** `56,19%` → **`76,19%`** (`+20,00 p.p.`, reduzindo falsos negativos de `46` para `25`)
     - **F1-Score:** `59,90%` → **`75,47%`** (`+15,57 p.p.`)
     - **ROC-AUC:** `0,6837` → **`0,8268`** (`+0,1431`)

3. **Protótipo Flask e Governança / Ética em IA na Saúde:**
   - A interface Flask carrega `artifacts/best_model.pth` em CPU, exibe a radiografia, a classe prevista, as probabilidades por classe e um **aviso ético destacado** reforçando que se trata de um protótipo acadêmico de apoio à decisão e **não substitui diagnóstico médico**.

---

## 4. Checklist Final de Pendências do Grupo

- [ ] Revisar e preencher/conferir os nomes e a divisão de tarefas dos integrantes no [`README.md`](README.md) (importante para garantir o **ponto extra de trabalho em equipe** previsto no enunciado).
- [ ] Conferir se todos os gráficos de `evidencias/` e os outputs dos dois notebooks (`01_preprocessamento_imagens.ipynb` e `02_classificacao_cnn_transfer_learning.ipynb`) estão renderizando corretamente no GitHub.
- [ ] Testar o protótipo Flask localmente (`python app/app.py` em `http://127.0.0.1:5000`).
- [ ] Remover este arquivo `GUIA_EQUIPE_FASE4.md` antes da entrega final (opcional).
- [ ] Realizar a submissão oficial no Portal do Aluno conforme as instruções da turma.
