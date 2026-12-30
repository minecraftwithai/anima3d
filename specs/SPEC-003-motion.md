# SPEC-003 — Movimento: trilhas, interpolação e hierarquia

- **Status:** Done
- **Fase:** 1
- **Depende de:** SPEC-001, SPEC-002
- **Pacotes afetados:** `src/anima3d/core/motion/`

## Contexto
A prévia, os avisos e as exportações precisam da mesma resposta: onde está cada parte no instante `t`. Se essa conta for
diferente da do Blockbench, a IA corrige um movimento que a pessoa não vê.

## Objetivo
Calcular a transformação de cada parte em qualquer instante, igual à do Blockbench.

## Escopo
- Converter as poses em trilhas por parte e canal, já com a repetição fechada e o espelhamento da SPEC-001.
- Interpolação `smooth`, `linear`, `step`, `ease_in` e `ease_out`, misturadas na mesma trilha se a IA quiser.
- Matriz de cada parte no espaço do modelo, somando a dos pais.

## Fora de escopo
- IK, física e mistura de duas animações.

## Interface
```python
class Keyframe(DomainModel):
    time: float
    value: Vec3
    ease: Ease              # do trecho que começa aqui

class Track(DomainModel):
    bone: str
    channel: Literal["rotation", "position", "scale"]
    keyframes: tuple[Keyframe, ...]    # em ordem de tempo

def build_tracks(spec: AnimationSpec, model: Model) -> tuple[Track, ...]: ...
def sample(track: Track, time: float, *, loop: bool) -> Vec3: ...
def bake(track: Track, *, loop: bool) -> Track: ...

class Motion:                            # um modelo e uma animação, juntos
    model: Model
    spec: AnimationSpec
    tracks: tuple[Track, ...]
    def at(self, time: float) -> dict[str, Matrix]: ...    # cada parte, no espaço do modelo
```

## Regras e comportamento
- Parte da pose que não existe no modelo nem nos grupos: erro com a lista das que existem.
- **Rotação** em graus, somada à de repouso eixo por eixo, e só então transformada em matriz `Rz · Ry · Rx`.
- **Posição** somada ao ponto de giro. **Escala** aplicada em volta do ponto de giro, antes da rotação. Filhos herdam as três.
- `linear`: reta entre os dois keyframes. `step`: mantém o valor até o próximo.
- `ease_in`: a reta com o avanço `a` trocado por `a²`. `ease_out`: por `1 - (1 - a)²`.
- `smooth`: Catmull-Rom uniforme com os keyframes vizinhos. Nas pontas, o vizinho que falta é o próprio keyframe da ponta. Com
  `loop` e três keyframes ou mais, os vizinhos dão a volta: antes do primeiro vem o penúltimo, e depois do último, o segundo.
- **`bake`:** uma trilha toda `smooth`, toda `linear` ou toda `step` sai como está. Qualquer outra vira keyframes lineares, com
  extras nas curvas até a diferença ficar em no máximo 0,5°, 0,1 px ou 0,01 de escala. Trechos `step` continuam `step`.
- Antes do primeiro keyframe vale o primeiro; depois do último, o último.
- `loop`: o tempo dá a volta em `length`. `hold` e `once` ficam na última pose: quem
  devolve o mob ao repouso depois de um `once` é o programa que toca a animação.

## Critérios de aceite
- [x] CA1 A tabela de sentidos do PLAN §4.2 vale, eixo por eixo, para uma parte pendurada e uma apoiada.
- [x] CA2 Girar o corpo leva a cabeça e os braços junto quando estão ligados, e não leva quando não estão.
- [x] CA3 Em cada keyframe, o valor calculado é exatamente o escrito (propriedade, nas cinco interpolações).
- [x] CA4 `smooth` com valores conferidos à mão, no meio, na ponta e com a volta do `loop`.
- [x] CA5 Com `loop`, o instante `t` e o instante `t + length` dão a mesma pose (propriedade).
- [x] CA6 Com poses que não definem nenhuma parte, o modelo fica igual ao repouso.
- [x] CA7 `bake` de uma trilha misturada fica dentro dos limites em toda a duração (propriedade).

## Testes
Unit com casos calculados à mão e propriedade (Hypothesis).

## Notas
- `Motion` junta modelo e animação e responde a qualquer instante. A prévia, os avisos e a gravação usam só ela.
- As regras de `smooth` foram lidas no Blockbench 5.2.4 (`interpolate` e `getCatmullromLerp`) e reescritas aqui: ele é GPL-3.0.
- O jogo não dá a volta nos vizinhos do `loop`. A diferença é tratada na exportação para Java (SPEC-010).
