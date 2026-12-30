# SPEC-005 — Avisos de movimento

- **Status:** Done
- **Fase:** 2
- **Depende de:** SPEC-003
- **Pacotes afetados:** `src/anima3d/domain/report.py`, `src/anima3d/core/validation/`

## Contexto
Alguns erros são difíceis de ver numa tira de oito quadros: o pé que entra 1 pixel no chão, o tranco no fim da repetição, o
braço que se afasta do ombro entre duas poses.

## Objetivo
Um report curto que diz o que está errado, em que parte e em que instante.

## Escopo
Regras por registry, medidas em toda a animação, e não só nas poses:

| Código | Gravidade | Quando |
|---|---|---|
| `BELOW_GROUND` | aviso | Algum ponto fica mais de 0,5 px abaixo do chão (e mais do que no repouso) |
| `FLOATING` | info | O ponto mais baixo do mob passa a animação inteira acima do chão, mas no repouso encostava |
| `LOOP_JUMP` | aviso | Com `loop`, a pose escrita em `length` é diferente da pose em 0 |
| `LOOP_HITCH` | info | Com `loop`, a velocidade de uma parte muda de repente na emenda, e não muda assim no resto |
| `DETACHED` | aviso | Uma parte se afasta do pai mais de 1 px além do que já se afastava no repouso |
| `UNLINKED` | aviso | O corpo se move, e uma parte que encosta nele fica para trás; ou uma camada (chapéu, jaqueta) não segue o que cobre |
| `BARELY_MOVES` | info | O maior movimento da animação é menor que 1 px |
| `FAST_SPIN` | info | Uma parte gira mais de 180° entre duas poses: o caminho pode não ser o esperado |

## Fora de escopo
- Escorregão do pé em relação à velocidade de andar do mob: depende do código do mod.
- Atravessar outra parte: comum e aceito no Minecraft.
- Nota de "qualidade" da animação.

## Interface
```python
class Issue(DomainModel):
    code: str
    severity: Severity
    message: str            # o que é, onde, quando e uma sugestão
    bone: str | None
    time: float | None

class Report(DomainModel):
    issues: tuple[Issue, ...]
    lowest_point: float     # menor altura na animação
    rotation_range: dict[str, Vec3]  # quanto cada parte girou, por eixo

def check(motion: Motion) -> Report: ...
```

## Regras e comportamento
- Amostras a 50 por segundo, mais o instante de cada pose.
- Uma ocorrência por parte e código, no pior instante. A mensagem traz a medida: "o pé direito entra 1,8 px no chão em 0,25 s".
- Nenhum aviso impede a gravação. Um mob que voa ou que sai do chão ao atacar está certo.
- Modelo que no repouso já fica abaixo do chão não gera aviso por isso.

## Critérios de aceite
- [x] CA1 Cada código tem um caso que o dispara e um parecido que não dispara.
- [x] CA2 Um pé que só atravessa o chão entre duas poses é encontrado, com o instante certo.
- [x] CA3 A mensagem cita parte, instante e medida.
- [x] CA4 Uma regra nova entra pelo registry sem mudar código existente.

## Testes
Unit por regra, com modelos de duas ou três caixas.

## Notas
- A regra da camada nasceu do teste com o zumbi do texture-gen: o `hat` ficava parado quando a cabeça girava, sem aviso.
- `LOOP_JUMP` aceita voltas completas: de 0° a 360° não há salto.
- Os limites são um ponto de partida. A revisão da SPEC-008 pode mudá-los; registrar aqui o motivo.
