# SPEC-006 — Gravar as animações no `.bbmodel`

- **Status:** Done
- **Fase:** 3
- **Depende de:** SPEC-002, SPEC-003
- **Pacotes afetados:** `src/anima3d/core/bbmodel/`, `src/anima3d/infra/`

## Contexto
O `.bbmodel` é o que a pessoa abre para assistir, ajustar e exportar. Ela pode mexer nele à mão entre um pedido e outro, e
isso não pode se perder.

## Objetivo
Um `.bbmodel` que abre no Blockbench com as partes ligadas e as animações tocando igual à prévia.

## Escopo
- Gravar as trilhas em `animations` e a hierarquia da SPEC-002 em `outliner` e `groups`.
- Trocar uma animação de mesmo nome e manter as outras.
- Proteger o modelo original e os ajustes feitos à mão.

## Fora de escopo
- Ler animações feitas no Blockbench para a IA editar.
- Juntar um ajuste manual com uma mudança da IA na mesma animação.

## Interface
```python
def write_animations(
    source: dict[str, Any], model: Model, animations: Sequence[tuple[AnimationSpec, Sequence[Track]]]
) -> dict[str, Any]: ...

class ModelStore:
    def save(self, data: dict[str, Any], path: Path, *, overwrite: bool = False) -> None: ...
```

## Regras e comportamento
- O modelo de origem **nunca** é alterado. A saída é `<nome>_animated.bbmodel` na pasta de trabalho.
- Tudo o que o anima3d não conhece no arquivo é copiado como está.
- As trilhas passam antes pelo `bake` da SPEC-003. `smooth` é gravado como `catmullrom`; `linear` e `step`, com o mesmo
  nome. `loop` usa os mesmos três valores.
- As partes mantêm o `uuid` que já têm no arquivo: é ele que liga cada trilha à sua parte. Os das animações e dos keyframes saem
  dos nomes (UUID v5), e gerar de novo dá os mesmos bytes.
- Os grupos novos viram grupos de verdade no Blockbench, com `uuid` tirado do nome, e podem ser ajustados à mão lá.
- Números sem ruído de ponto flutuante (até 4 casas).
- **Ajuste manual:** o anima3d guarda o hash do último arquivo que gravou. Se o arquivo atual for diferente, a gravação é recusada,
  e a mensagem explica: usar `overwrite`, salvar com outro nome ou partir do arquivo ajustado.
- Partindo do arquivo ajustado (como `model`), as animações que a spec não cita são mantidas.
- A gravação é atômica: um erro no meio não deixa arquivo pela metade.

## Critérios de aceite
- [x] CA1 Ler o arquivo gravado devolve o mesmo `Model`, com a hierarquia nova.
- [x] CA2 As trilhas gravadas têm tempos, valores, canais e interpolação certos.
- [x] CA3 Trocar `walk` mantém `idle` e campos desconhecidos intactos.
- [x] CA4 Arquivo mudado por fora não é sobrescrito sem `overwrite`.
- [x] CA5 O arquivo de origem continua com os mesmos bytes.
- [x] CA6 (manual) No Blockbench, o modelo abre sem erro, e três instantes da animação batem com a prévia lado a lado.

## Testes
Unit, ida e volta e integração em pasta temporária.

## Notas
- **CA6 feito em 2026-12-30**, no Blockbench 5.2.4 (web), com dois mobs do texture-gen e três animações: tudo abriu sem erro. A
  posição e a rotação de cada parte foram comparadas em 13 instantes de cada animação (403 comparações). Diferença máxima: 0,05
  px com ritmos misturados (`bake`) e 0,0005 px com `smooth` puro.
- O CA6 é o que prova que as contas da SPEC-003 são as do Blockbench. Fazer antes de seguir para a SPEC-008.
