# Relatório Técnico — Pré-processamento e Organização de Imagens Médicas

**Projeto:** CardioIA — Fase 4: Coração em Imagens (Diagnóstico com Visão Computacional)  
**Instituição:** FIAP — Tecnólogo em Inteligência Artificial (2º Ano — 2026)  
**Equipe:** Fabrício Mouzer Brito (RM566777), Enzo Nunes Castanheira Gloria da Silva (RM567599), Larissa Nunes Moreira Reis (RM568280), Gabriel Rapozo Guimarães Soares (RM568480)

> **Aviso de escopo acadêmico:** Este protótipo utiliza dados públicos anonimizados com finalidade exclusivamente educacional e experimental. Ele não substitui avaliação médica, laudo radiológico ou tomada de decisão clínica real.

---

## 1. Contexto Clínico e Origem do Dataset

Na evolução do ecossistema **CardioIA**, após a governança de dados multimodais (Fase 1), o diagnóstico textual com NLP/ML (Fase 2) e o monitoramento contínuo via IoT/Edge Computing (Fase 3), a **Fase 4** introduz a **Visão Computacional** aplicada à triagem simulada de exames de imagem torácica.

O foco clínico escolhido para esta etapa é a identificação da **Cardiomegalia** — o aumento anormal da silhueta cardíaca em radiografias de tórax (frequentemente avaliado pelo índice cardiotorácico superior a 0,50). A cardiomegalia é um marcador radiológico relevante associado à insuficiência cardíaca, hipertensão arterial crônica e cardiomiopatias.

Como fonte pública e reprodutível, adotamos o dataset **`ChestMNIST` (resolução `224×224`)** disponibilizado pela biblioteca científica `medmnist` (Yang et al., 2023). O `ChestMNIST` é derivado diretamente do repositório público **NIH ChestX-ray14** (National Institutes of Health Clinical Center), expressamente recomendado no enunciado da atividade. Essa escolha proporciona duas vantagens práticas essenciais:
1. **Rastreabilidade clínica e científica:** mantém os rótulos originais do NIH ChestX-ray14 (14 achados torácicos) e suas partições oficiais por paciente.
2. **Reprodutibilidade universal:** dispensa autenticação/tokens manuais do Kaggle, executando de forma idêntica tanto em ambiente local quanto no Google Colab.

Para alinhar o problema ao domínio cardiológico e viabilizar treinamento comparativo rápido e interpretável de Redes Neurais Convolucionais (CNNs) na Parte 2, extraímos um subconjunto **binário, balanceado e estratificado de 1.400 imagens**:
- **Classe `0` (`normal`):** 700 radiografias sem nenhum achado patológico (`No Finding`, onde todos os 14 rótulos do ChestMNIST são `0`).
- **Classe `1` (`cardiomegalia`):** 700 radiografias com diagnóstico positivo para a label `Cardiomegaly`.

---

## 2. Decisões Técnicas do Pipeline de Pré-processamento

O pipeline implementado em [`src/preprocessing.py`](../src/preprocessing.py) e documentado no notebook [`notebooks/01_preprocessamento_imagens.ipynb`](../notebooks/01_preprocessamento_imagens.ipynb) aplica cinco decisões técnicas fundamentadas:

| Etapa | Padrão Adotado | Justificativa Técnica e Clínica |
|---|---|---|
| **Redimensionamento** | `224 × 224` pixels (`BILINEAR`) | Resolução nativa do `ChestMNIST (size=224)` e padrão de entrada das arquiteturas de Transfer Learning trabalhadas em aula (`ResNet`, `VGG16`), evitando distorções geométricas na proporção cardiotorácica e mantendo baixo custo computacional. |
| **Conversão de Canais** | `RGB` (3 canais) em `.png` | Embora radiografias sejam originalmente monocromáticas (escala de cinza), a conversão padronizada para 3 canais (`RGB`) garante compatibilidade direta com os filtros convolucionais iniciais de modelos pré-treinados no ImageNet sem perda de informação luminosa. O formato `.png` (sem perdas) evita artefatos de compressão JPEG. |
| **Normalização** | Escala `[0, 1]` + Padronização ImageNet (`μ=[0.485, 0.456, 0.406]`, `σ=[0.229, 0.224, 0.225]`) | A reescala para `[0, 1]` estabiliza os gradientes na CNN treinada do zero. A padronização z-score com estatísticas do ImageNet alinha a distribuição dos tensores de entrada às camadas pré-treinadas durante o Transfer Learning. |
| **Realce de Contraste (Opcional)** | **CLAHE** (`clipLimit=2.0`, `tileGridSize=8×8`) | Implementado como utilitário opcional no pipeline (`apply_clahe` / `CLAHETransform`). Melhora a visibilidade local das bordas da silhueta cardíaca e dos campos pulmonares em exames com baixa exposição, sem amplificar excessivamente o ruído de fundo. |
| **Data Augmentation (Somente Treino)** | Rotação leve (`±7°`) + `ColorJitter` (`±10%` brilho/contraste) — **sem flip horizontal** | Simula pequenas variações reais de posicionamento do paciente e dose radiográfica. **O espelhamento horizontal (`RandomHorizontalFlip`) é explicitamente proibido**, pois a anatomia cardíaca é assimétrica (*situs solitus*, com ápice cardíaco à esquerda); espelhar a imagem geraria uma anatomia artificial equivalente à *dextrocardia*, corrompendo o aprendizado clínico. |

---

## 3. Estratégia de Divisão (`train / val / test`) e Prevenção de Data Leakage

Um dos riscos mais críticos em Visão Computacional médica é o **vazamento de dados (*data leakage*)**, que ocorre quando imagens do mesmo paciente (ou cópias exatas) aparecem simultaneamente no treino e no teste, inflando artificialmente as métricas.

Para eliminar esse risco:
1. **Respeito às partições oficiais do NIH/ChestMNIST:** todas as amostras de `train`, `val` e `test` são amostradas exclusivamente de suas respectivas partições oficiais originais (já separadas em nível de paciente pelo NIH).
2. **Proporção exata `70% / 15% / 15%` com balanceamento `50% / 50%`:**
   - **Treino (`train`):** 980 imagens (490 `normal` + 490 `cardiomegalia`) — `70,0%`
   - **Validação (`val`):** 210 imagens (105 `normal` + 105 `cardiomegalia`) — `15,0%`
   - **Teste (`test`):** 210 imagens (105 `normal` + 105 `cardiomegalia`) — `15,0%`
3. **Auditoria criptográfica por SHA-256:** durante a exportação para `data/processed/{train,val,test}/{normal,cardiomegalia}/*.png`, cada imagem recebe um hash `SHA-256` registrado no manifesto `data/processed/metadata.csv`. A função `validate_no_leakage()` confirma programaticamente **0 sobreposições** entre `train ∩ val`, `train ∩ test` e `val ∩ test`, além de 100% de unicidade entre as 1.400 imagens.

As evidências visuais dessa preparação estão salvas em [`evidencias/distribuicao_splits.png`](../evidencias/distribuicao_splits.png) e [`evidencias/amostras_preprocessamento.png`](../evidencias/amostras_preprocessamento.png).

---

## 4. Governança, Privacidade e Limites Éticos da IA na Saúde

- **Dados públicos e anonimizados:** o NIH ChestX-ray14 / ChestMNIST é um conjunto amplamente auditado e desidentificado, sem nomes, prontuários ou informações pessoais identificáveis (PII), em conformidade com os princípios da LGPD e da política de privacidade do repositório.
- **Limitações dos rótulos:** os rótulos originais do NIH foram extraídos por NLP a partir de laudos radiológicos clínicos e podem conter ruído inerente; ademais, pacientes com cardiomegalia podem apresentar comorbidades torácicas concomitantes (como derrame pleural ou infiltração).
- **Responsabilidade e supervisão humana:** qualquer modelo treinado sobre este subconjunto atua exclusivamente como ferramenta de **apoio educacional e demonstração técnica**, exigindo validação clínica externa, avaliação de viés demográfico e supervisão médica obrigatória antes de qualquer uso assistencial.
