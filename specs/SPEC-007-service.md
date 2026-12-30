# SPEC-007 — `AnimationService`

- **Status:** Done
- **Fase:** 3
- **Depende de:** SPEC-004, SPEC-005, SPEC-006
- **Pacotes afetados:** `src/anima3d/application/`, `src/anima3d/infra/`

## Contexto
O MCP precisa de uma porta única, que junte leitura, cálculo, prévia, avisos e gravação.

## Objetivo
Uma classe com poucas operações, sem regra de negócio espalhada nos adapters.

## Escopo
- Descrever um modelo, ver uma pose e gerar um conjunto de animações.
- Guardar a spec junto do resultado, para continuar o trabalho em outra conversa.
- Pasta de trabalho e nomes de arquivo.

## Fora de escopo
- Exportações para o jogo (SPEC-009 e SPEC-010).

## Interface
```python
class AnimationService:
    def __init__(self, workdir: Path) -> None: ...
    def models(self) -> list[ModelFile]: ...              # os .bbmodel mais novos
    def describe(self, model: Path) -> DescribeResult: ...   # com imagem e "saved_as"
    def preview_pose(
        self,
        model: Path,
        bones: Mapping[str, BonePose],
        parents: Mapping[str, str] | None = None,        # None: os que foram salvos
        groups: Mapping[str, BoneGroup] | None = None,
    ) -> PoseResult: ...
    def animate(self, spec: AnimationSet, *, overwrite: bool = False) -> AnimationResult: ...
    def load_spec(self, name: str) -> AnimationSet: ...

class AnimationResult(DomainModel):
    model_path: Path                  # <nome>_animated.bbmodel
    spec_path: Path                   # <nome>.anim.json
    filmstrips: dict[str, tuple[Path, ...]]   # por animação, em ordem
    gifs: dict[str, Path]
    reports: dict[str, Report]
```

## Regras e comportamento
- Tudo de um modelo fica em `<workdir>/<nome>/`: `.bbmodel` animado, `.anim.json`, tiras, GIFs e `.report.json`.
- **Nome:** o do arquivo do modelo, ou `name`. Se outro modelo já usa esse nome, ou se o modelo é o próprio arquivo animado, o
  resultado vai para `<nome>_v2`, `_v3`... Um resultado nunca é gravado por cima do seu modelo.
- Animação que não mudou não é desenhada de novo, a menos que a hierarquia ou o modelo tenham mudado.
- `animate` recebe só as animações que mudaram: as outras do `.anim.json` são mantidas, com a hierarquia salva. Mudar `parents`
  ou `groups` recalcula todas.
- Um erro em uma animação não grava nada: ou o conjunto inteiro sai, ou a pasta fica como estava.
- Erros dizem o campo e o que fazer. Nenhum traceback chega ao usuário.
- Gerar de novo a partir do `.anim.json` dá os mesmos bytes.

## Critérios de aceite
- [x] CA1 `animate` com duas animações grava todos os arquivos e devolve os caminhos.
- [x] CA2 Um segundo `animate` só com `attack` mantém `walk`.
- [x] CA3 Um erro na segunda animação não deixa arquivo novo nem alterado.
- [x] CA4 `load_spec` seguido de `animate` repete os mesmos bytes.
- [x] CA5 `preview_pose` não grava animação nem altera a spec salva.

## Testes
Integração em pasta temporária, com um modelo criado por código.

## Notas
- `preview_pose` existe porque acertar as poses paradas antes do movimento deve economizar tentativas. Conferir na SPEC-008.
