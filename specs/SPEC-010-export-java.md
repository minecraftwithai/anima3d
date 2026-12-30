# SPEC-010 — Exportar para Java (`AnimationDefinition`)

- **Status:** Todo
- **Fase:** 4
- **Depende de:** SPEC-007
- **Pacotes afetados:** `src/anima3d/core/export/java.py`, `src/anima3d/application/`, `src/anima3d/adapters/mcp/`

## Contexto
O próprio jogo tem animação por keyframes, usada em mobs como o warden e o sniffer. Serve para quem não quer depender do
GeckoLib. O Blockbench já exporta esse código, mas exige abrir o programa e não trata a emenda da repetição.

## Objetivo
Uma classe Java com as animações, pronta para colar no mod, que toca no jogo igual à prévia.

## Escopo
- Classe com um `AnimationDefinition` por animação, com os nomes oficiais da Mojang.
- Correção da emenda do `loop`.
- Ferramenta MCP `export_java`.

## Fora de escopo
- Classe do modelo (`LayerDefinition`): o Blockbench já exporta.
- Registro da entidade e código que inicia a animação.
- Nomes do Yarn.

## Interface
```python
def to_java(model: Model, animations: Sequence[AnimationSpec], *, package: str, class_name: str) -> str: ...
```

## Regras e comportamento
- Usa `AnimationDefinition.Builder`, `AnimationChannel`, `Keyframe` e `KeyframeAnimations.degreeVec`, `posVec` e `scaleVec`.
- Inverte `x` e `y` da rotação e `x` da posição (PLAN §4.3).
- As trilhas passam antes pelo `bake` da SPEC-003. Os grupos novos precisam existir na classe do modelo: ela deve ser exportada
  do `.bbmodel` animado, e um comentário no arquivo avisa.
- `step` não existe no jogo: vira dois keyframes lineares separados por 0,001 s.
- **Emenda do `loop`:** o jogo não usa o começo da animação para suavizar o fim. Quando a diferença para a prévia passa de 0,5° ou
  0,1 px, a trilha recebe keyframes extras perto da emenda até ficar dentro do limite.
- `hold` e `once` saem iguais, sem `looping()`: a diferença está no código que toca a animação, e um comentário avisa.

## Critérios de aceite
- [ ] CA1 A classe gerada compila contra o jar do Minecraft em uso (teste local, pulado sem o jogo instalado).
- [ ] CA2 Sinais, tempos e interpolação certos em um caso conferido à mão.
- [ ] CA3 Com as regras do jogo, a animação exportada fica dentro dos limites acima em toda a duração, inclusive na emenda.
- [ ] CA4 (manual) O mob toca a animação num mod de teste.

## Testes
Unit, golden da classe e propriedade (diferença máxima para a prévia).

## Notas
- Conferido no Minecraft 26.4.1 em 2026-12-30: `AnimationDefinition` tem duração, repetição e canais por nome de parte; só
  existem `LINEAR` e `CATMULLROM`; vale a interpolação do keyframe seguinte, e os vizinhos param nas pontas.
- Nenhum código da Mojang entra no repositório.
