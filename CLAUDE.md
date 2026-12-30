# CLAUDE.md — anima3d

Ferramenta para a IA animar modelos 3D de Minecraft (`.bbmodel`). Arquitetura em `PLAN.md`; escopo em `specs/`.

## Como trabalhar neste repo
- O trabalho é feito **por SPEC** (`specs/SPEC-XXX-*.md`). Implemente apenas o escopo da SPEC pedida.
- Se a implementação precisar divergir da SPEC, **proponha a mudança na SPEC** antes de codar.
- TDD: escreva primeiro os testes dos critérios de aceite, depois implemente.
- Ao terminar: rode os comandos abaixo e atualize o status em `specs/README.md` e na SPEC.

## Comandos
- Instalar: `uv sync --all-groups`
- Testes: `uv run pytest -n 6` (perf: `uv run pytest -m perf`)
- Lint/format: `uv run ruff check . --fix` e `uv run ruff format .`
- Tipos: `uv run mypy src`
- Atualizar goldens (só após olhar a imagem): `uv run pytest --update-golden`
- Nunca use `pip` diretamente. Dependências entram com `uv add` / `uv add --group dev`.

## Regras obrigatórias
- **Movimento livre** (PLAN §1.2): nenhum tipo de animação é especial e nenhum aviso impede a gravação. Quem anima é a IA, na
  spec. Não crie animações prontas.
- Camadas: `domain` ← `core` ← `application` ← `adapters`; `infra` é usada por `application`. `core/` é **puro**: sem I/O, sem
  estado global. `tests/test_architecture.py` protege isso; não o desabilite.
- Adapters chamam **somente** `application.AnimationService`.
- Determinismo: mesmo modelo e mesma spec = mesmos bytes.
- O contrato com o texture-gen é o arquivo `.bbmodel`. Não importe código dele.
- As curvas e os sinais seguem o Blockbench (PLAN §4). Se mudar algo em `core/motion`, confira de novo no programa.
- O Blockbench é GPL-3.0: leia para entender o formato, mas **não copie código dele**.
- Avisos novos entram pelo **registry** (`core/validation/registry.py`), sem alterar código existente.
- O modelo original nunca é gravado, e ajustes feitos à mão no Blockbench nunca são apagados sem pedido.

## Estilo de código
- Python 3.15, `mypy --strict`, Ruff (100 colunas). Código em inglês; documentação e SPECs em português.
- Docstrings estilo Google nas APIs públicas. Modelos Pydantic `frozen=True, extra="forbid"`.
- Exceções de `anima3d.errors`, com mensagens que dizem o que fazer: a IA lê e corrige.

## Testes
- `tests/unit/` por camada, `tests/integration/` para serviço e MCP. Modelos criados por código em `tests/helpers/`.
- Todo exemplo do guia (`application/animation_guide.md`) é executado nos testes e não pode gerar avisos.

## Commits
- Conventional Commits, citando a SPEC: `feat(core): add smooth tracks (SPEC-003)`. Uma branch por SPEC.
