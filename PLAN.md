# PLAN — anima3d

> Ferramenta para a **IA animar os modelos 3D** feitos no [texture-gen](https://github.com/minecraftwithai/texture-gen).
> A IA escreve as **poses** no tempo, vê uma **tira de quadros**, corrige, e o resultado fica dentro do próprio `.bbmodel`,
> que abre no Blockbench com a animação pronta para tocar.

Documento de arquitetura e roadmap. O desenvolvimento é dividido em [SPECs](specs/README.md): uma por unidade entregável.

---

## 1. Visão geral

### 1.1 Problema
- O Blockbench já anima, mas à mão: alguém precisa arrastar cada parte na linha do tempo.
- A IA sabe descrever um movimento ("a perna direita vai para a frente enquanto a esquerda volta"), mas não vê vídeo. Sem um
  retorno visual, ela anima às cegas e erra eixo, sentido e chão.
- Os modelos do texture-gen têm todas as partes soltas na raiz: se o corpo inclina, a cabeça e os braços ficam para trás.

### 1.2 Solução

```
 pedido ──► a IA escreve a AnimationSpec (poses no tempo) ──► calcula os quadros ──► valida o movimento
                    ▲                                                                       │
                    │                                                                       ▼
                    └──── a IA olha a tira de quadros e o report, e corrige ◄──── tira de quadros + GIF
                                                                                            │
                                                                                            ▼
                                                                          .bbmodel animado ──► Blockbench ──► mod
```

A **IA decide o movimento**. A ferramenta calcula o que fica entre as poses, desenha, mede e grava. Ela não tem animações
prontas ("andar", "atacar"): essa é a lição da SPEC-022 do texture-gen, em que os geradores prontos decidiam no lugar da IA.

**Movimento livre.** O pedido é uma descrição em palavras, e vale qualquer uma: "espirra e cai sentado", "dança girando",
"se sacode como cachorro molhado". Disso saem quatro regras para todas as SPECs:
1. Não existe lista de tipos de animação. O nome é só um nome.
2. A IA pode mover qualquer parte, em qualquer eixo, em qualquer instante, e também o corpo inteiro ou um grupo de partes.
3. Avisos informam, nunca impedem. Se o pedido é atravessar o chão, está certo.
4. Guia e exemplos ensinam o método. Se discordarem da descrição do usuário, vale a descrição.

### 1.3 O que não é
- Não substitui o Blockbench. O ajuste fino à mão continua lá.
- Não cria modelos nem texturas: isso é do texture-gen.

### 1.4 Requisitos

**Funcionais**
- RF01. Ler um `.bbmodel` do texture-gen ou salvo pelo Blockbench.
- RF02. Ligar as partes entre si (cabeça e braços no corpo) sem mudar a aparência do modelo parado.
- RF03. Criar qualquer animação descrita pelo usuário, a partir de poses: girar, mover e mudar o tamanho de cada parte, de
  grupos de partes ou do corpo inteiro.
- RF04. Devolver uma tira de quadros que a IA enxerga e um GIF para a pessoa.
- RF05. Avisar sobre erros de movimento: pé no chão, tranco na repetição, parte que se solta.
- RF06. Gravar as animações no `.bbmodel`, prontas para o Blockbench.
- RF07. Ser usada pela aba Chat do app do Claude, por MCP. É o uso principal.
- RF08. Exportar para o GeckoLib e para o código Java do jogo (depois do MVP).

**Não funcionais**
- RNF01. **Determinismo**: mesmo modelo e mesma spec = mesmos bytes.
- RNF02. Núcleo puro: sem I/O nem estado global em `core/`.
- RNF03. Dependências leves: Pillow, NumPy, Pydantic e mcp. Sem GPU, sem OpenGL e sem o Blockbench aberto.
- RNF04. Uma animação de 1 s de um mob do tamanho de um zumbi, com tira e GIF, em menos de 5 s.
- RNF05. `mypy --strict` e cobertura de pelo menos 85% em `core/`.
- RNF06. Nunca alterar o arquivo de modelo original nem apagar ajustes feitos à mão no Blockbench.

### 1.5 Fora de escopo (v1)
- Interface gráfica e CLI.
- Física, cinemática inversa (IK) e captura de movimento.
- Expressões Molang, partículas, sons e controladores de animação.
- Animação de textura (`.mcmeta`), de itens e de blocos.
- Minecraft Bedrock.

---

## 2. Linguagem e stack

**Python**, como o texture-gen. O centro da ferramenta é um ciclo de tentativa e revisão da IA, e o método de desenho 3D e
de MCP já foi provado lá.

| Alternativa | Por que não |
|---|---|
| TypeScript, como plugin do Blockbench | Exige o programa aberto, e a prévia para a IA teria de ser refeita |
| Java, dentro do jogo | Ciclo lento: cada tentativa precisa do jogo rodando |
| MCPs da comunidade para o Blockbench | Existem e animam, mas dependem do programa aberto e, em geral, não têm revisão de movimento |

Versões consultadas no PyPI em **2026-12-30**; confirmar na SPEC-000 antes de travar o `uv.lock`.

| Item | Versão | Uso |
|---|---|---|
| Python | 3.15 | Runtime |
| uv | mais recente | Instalação, venv e lock |
| NumPy | 2.6.0 | Matrizes e pontos do desenho 3D |
| Pillow | 13.0.0 | Textura do modelo, tira de quadros e GIF |
| Pydantic | 2.14.4 | `AnimationSpec` e JSON Schema |
| mcp (SDK oficial) | 2.4.1 | Servidor MCP |
| pytest, Hypothesis, Ruff, mypy, pre-commit | as do texture-gen | Qualidade |

---

## 3. Arquitetura

```
adapters/mcp ──► application (AnimationService) ──► core (puro) ──► domain
                          │
                          └──► infra (ler e gravar arquivos)
```

| Camada | Conteúdo |
|---|---|
| `domain/` | `Model`, `Bone`, `Cube`, `AnimationSpec`, `Pose`, `Report` (Pydantic, imutáveis) |
| `core/bbmodel/` | Converter o JSON do Blockbench em `Model` e gravar as animações nele |
| `core/motion/` | Trilhas, interpolação, espelhamento e matrizes de cada parte |
| `core/render/` | Desenho 3D de um quadro, tira de quadros e quadros do GIF |
| `core/validation/` | Regras de movimento, por registry |
| `core/export/` | GeckoLib e Java (depois do MVP) |
| `application/` | `AnimationService` e o guia de animação |
| `infra/` | Arquivos, pasta de trabalho |
| `adapters/mcp/` | Ferramentas MCP, sem regra de negócio |

### 3.1 O contrato com o texture-gen é o arquivo
O anima3d lê o `.bbmodel` e **não importa** código do texture-gen. Assim, um modelo ajustado no Blockbench também funciona, e
um projeto pode mudar sem quebrar o outro. O custo é repetir um desenho 3D pequeno.

---

## 4. Convenções

### 4.1 Espaço
É o do Blockbench, o mesmo do texture-gen: 1 unidade = 1 pixel de textura, `y` para cima, chão em `y = 0`. O mob olha para
`-z`, e `+x` é o lado **direito dele**.

### 4.2 Sentido das rotações
Em graus, somadas à rotação da parte em repouso, na ordem X, depois Y, depois Z (matriz `Rz · Ry · Rx`).

| Valor positivo | Parte pendurada (braço, perna) | Parte apoiada embaixo (cabeça, corpo) |
|---|---|---|
| `x` | vai para a **frente** | inclina para **trás** (a cabeça olha para cima) |
| `y` | vira para a **esquerda** do mob | vira para a **esquerda** do mob |
| `z` | vai para a **direita** do mob | inclina para a **esquerda** do mob |

É o erro mais fácil de cometer. Por isso a tabela vira teste (SPEC-003) e entra no guia da IA (SPEC-008).

### 4.3 Formato do Blockbench
Conferido no código do Blockbench **5.2.4** em 2026-12-30:

- As animações ficam em `animations`, uma lista no `.bbmodel`. Cada uma tem `uuid`, `name`, `loop` (`once`, `hold` ou
  `loop`), `override`, `length`, `snapping` e `animators`.
- `animators` é um mapa do `uuid` do grupo para `{name, type: "bone", keyframes}`. Cada keyframe tem `channel` (`rotation`,
  `position` ou `scale`), `time`, `interpolation` (`linear`, `catmullrom`, `bezier` ou `step`) e `data_points` com `x`, `y`, `z`.
- No formato **5.0**, os sinais são os da tabela acima. Antes do 5.0, `x` e `y` da rotação e `x` da posição eram invertidos.
- O Blockbench 5 grava os grupos na lista `groups` e só a árvore em `outliner`. O texture-gen grava os grupos dentro do
  `outliner`, forma que o Blockbench ainda lê. O anima3d precisa ler as duas.
- O que o anima3d grava foi conferido no próprio programa, com as mesmas posições (SPEC-006).
- O formato `modded_entity`, usado pelo texture-gen, tem modo de animação e já exporta animações em Java pelo próprio Blockbench.
- Ao exportar para Java, o Blockbench inverte `x` e `y` da rotação e `x` da posição.

> O Blockbench é GPL-3.0. O formato pode ser lido e gravado por qualquer programa, mas **nenhum código dele entra aqui**.

### 4.4 Interpolações misturadas
Quando keyframes vizinhos têm interpolações diferentes, o Blockbench e o jogo discordam: o jogo usa a do keyframe **seguinte**, e
o Blockbench suaviza se **qualquer um** dos dois for suave. A IA pode misturar à vontade, mas a trilha misturada é gravada só com
keyframes lineares, com extras nas curvas (SPEC-003). Assim, os dois mostram o mesmo movimento.

---

## 5. Roadmap

| Fase | SPECs | Resultado |
|---|---|---|
| 0 — Base | 000 | Projeto instalável, com lint, tipos e testes |
| 1 — Movimento | 001, 002, 003 | Ler um modelo e calcular qualquer instante de uma animação |
| 2 — Ver e corrigir | 004, 005 | Tira de quadros, GIF e avisos |
| 3 — Usar | 006, 007, 008 | **MVP**: pedir uma animação na aba Chat e abrir no Blockbench |
| 4 — Levar para o jogo | 009, 010 | GeckoLib e Java |
| 5 — Mais expressão | 011 | Caudas, serpentes e tentáculos |

---

## 6. Riscos

| Risco | Como tratar |
|---|---|
| A IA não perceber um movimento ruim só pela tira de quadros | Report com medidas e revisão com o usuário na SPEC-008. É a hipótese principal do projeto |
| O movimento calculado aqui ser diferente do Blockbench | Regras de interpolação conferidas no código dele e teste manual lado a lado (SPEC-006) |
| O tranco na repetição aparecer só no jogo | O jogo não usa o começo da animação para suavizar o fim. Tratado na SPEC-010 |
| O formato do Blockbench mudar | Versão registrada no plano e leitura que preserva o que não conhece |
| Um ajuste feito à mão ser apagado | A gravação detecta mudanças externas e recusa (SPEC-006) |
