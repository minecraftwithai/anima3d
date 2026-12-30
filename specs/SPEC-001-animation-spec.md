# SPEC-001 — `AnimationSpec`: poses no tempo

- **Status:** Done
- **Fase:** 1
- **Depende de:** SPEC-000
- **Pacotes afetados:** `src/anima3d/domain/`

## Contexto
O Blockbench guarda uma lista de keyframes por parte e por canal. Para a IA, isso separa o que pertence ao mesmo instante:
ela pensa em **poses** ("no meio do passo, a perna direita está na frente e o corpo, mais baixo").

## Objetivo
Um formato que a IA escreve com facilidade, em poses, e que se converte sem perda nos keyframes do Blockbench.

## Escopo
- Modelos do domínio da animação e a validação do que não depende do modelo 3D.
- JSON Schema com descrições, usado pelo MCP.

## Fora de escopo
- Conferir se as partes existem no modelo (SPEC-003) e calcular quadros (SPEC-003).
- Animações prontas. Quem decide o movimento é a IA.
- Interpolação `bezier` e expressões Molang.

## Interface
```python
Vec3 = tuple[float, float, float]
Interpolation = Literal["smooth", "linear", "step"]
Ease = Literal["smooth", "linear", "step", "ease_in", "ease_out"]

class BonePose(DomainModel):
    rotation: Vec3 | None = None   # graus, somados ao repouso (sentidos no PLAN §4.2)
    position: Vec3 | None = None   # pixels, somados ao repouso
    scale: Vec3 | float | None = None   # 1 = tamanho normal

class Pose(DomainModel):
    time: float                    # segundos
    bones: dict[str, BonePose]     # só o que essa pose define; partes ou grupos
    ease: Ease | None = None       # como o movimento sai desta pose até a próxima
    label: str | None = None       # "contato", "passagem"... aparece na prévia

class AnimationSpec(DomainModel):
    name: str                      # snake_case, livre: 'walk', 'sneeze_and_sit'
    length: float                  # segundos, > 0 e <= 30
    loop: Literal["loop", "once", "hold"] = "loop"
    interpolation: Interpolation = "smooth"
    overrides: dict[str, Ease] = {}   # por parte
    mirror_half: bool = False
    poses: tuple[Pose, ...]        # >= 1

class BoneGroup(DomainModel):
    origin: Vec3                   # ponto de giro, em qualquer lugar do espaço
    children: tuple[str, ...]      # partes ou outros grupos

class AnimationSet(DomainModel):
    model: Path                    # o .bbmodel de origem
    name: str | None = None        # nome do resultado (SPEC-007)
    parents: dict[str, str] = {}   # filho -> pai (SPEC-002)
    groups: dict[str, BoneGroup] = {}   # pontos de giro novos (SPEC-002)
    animations: tuple[AnimationSpec, ...]
```

## Regras e comportamento
- Uma parte que não aparece numa pose **não tem keyframe ali**: segue o caminho entre as poses vizinhas que a definem.
- Uma parte sem valor em 0 **começa no repouso** ali, em qualquer `loop`. Sem isso, ela já nasceria na primeira pose que a cita.
- Os tempos são únicos, vão de 0 a `length` e podem vir fora de ordem. São arredondados para 1/1000 s.
- **Repetição fechada:** com `loop="loop"`, cada trilha ganha em `length` uma cópia do seu valor em 0. A IA não precisa repetir a primeira pose. Se ela mesma escreve uma pose em `length`, essa
  pose vale, e a diferença vira aviso (SPEC-005).
- **`mirror_half`:** as poses descrevem a primeira metade (`0 <= time < length/2`), e a segunda metade é a mesma, com os lados
  trocados. Serve para andar e correr. Exige `loop="loop"`; pose na segunda metade é erro.
- Os lados são reconhecidos pela palavra `left`/`right` no nome: `left_arm`, `front_left_leg`, `wing_right`, `leftWing`. Partes sem par são espelhadas nelas mesmas.
- Espelhar troca o sinal de `y` e `z` na rotação e de `x` na posição.
- **Ritmo:** `ease` da pose vale mais que `overrides` da parte, que vale mais que `interpolation`. Assim, a mesma parte pode
  subir devagar, parar no alto e descer de uma vez.
- `ease_in` começa devagar e acelera (queda, golpe); `ease_out` começa rápido e freia (chegada, pouso).
- `scale` com um número só vale para os três eixos. Zero ou negativo é erro.
- Nomes de animação repetidos no mesmo conjunto são erro.

## Critérios de aceite
- [x] CA1 Um `walk` com `mirror_half` e duas poses valida e, na segunda metade, tem as pernas trocadas e os sinais certos.
- [x] CA2 Aplicar o espelhamento duas vezes devolve a pose original (propriedade).
- [x] CA3 Com `loop`, o valor de cada trilha em `length` é igual ao valor em 0, mesmo quando a pose 0 não define a parte.
- [x] CA4 Tempo fora do intervalo, tempo repetido, escala zero e nome repetido dão erro que aponta o campo e diz como corrigir.
- [x] CA5 Qualquer nome de animação em snake_case é aceito: nenhum tem comportamento especial.
- [x] CA6 O JSON Schema tem descrição em todos os campos e nos sentidos das rotações.

## Testes
Unit e propriedade (Hypothesis: espelhamento, ida e volta do JSON).

## Notas
- Decisão: poses, e não keyframes por canal. A conversão para trilhas é mecânica e fica na SPEC-003.
- Decisão: `mirror_half` só repete o que a IA escreveu. Não é uma animação pronta.
