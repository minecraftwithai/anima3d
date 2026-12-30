# SPEC-000 — Bootstrap do projeto

- **Status:** Done
- **Fase:** 0
- **Depende de:** —
- **Pacotes afetados:** raiz do repositório, `src/anima3d/`, `tests/`

## Contexto
O projeto começa do zero, com as mesmas regras de qualidade do texture-gen.

## Objetivo
Um projeto Python que instala, testa e valida com um comando cada, com as camadas do [PLAN §3](../PLAN.md#3-arquitetura) já
protegidas por teste.

## Escopo
- `pyproject.toml` com `uv_build`, Python 3.15, dependências do PLAN §2 e licença MIT.
- Configuração de Ruff (100 colunas), `mypy --strict`, pytest com cobertura, Hypothesis e pre-commit, igual à do texture-gen.
- Pacotes vazios: `domain`, `core`, `application`, `infra` e `adapters`, e `anima3d.errors` com a exceção base.
- `tests/test_architecture.py`: `core` não importa `infra`, `application` nem `adapters`, e não faz I/O; `adapters` só usa
  `application` e `domain`.
- `CLAUDE.md` com o fluxo de trabalho por SPEC, os comandos e as regras de arquitetura.
- `README.md` curto, `.gitignore`, `.gitattributes` e `.python-version`.

## Fora de escopo
- CI, documentação em site e publicação no PyPI.

## Regras e comportamento
- Se o repositório já tiver `README.md`, `LICENSE` ou `.gitignore`, eles são completados, e não substituídos.
- As versões das bibliotecas são confirmadas antes de gerar o `uv.lock`.
- Código e identificadores em inglês; SPECs e documentação em português.

## Critérios de aceite
- [x] CA1 `uv sync --all-groups` e `uv run pytest` funcionam num clone novo.
- [x] CA2 `ruff check`, `ruff format --check` e `mypy src` passam sem avisos.
- [x] CA3 Um import proibido entre camadas faz o teste de arquitetura falhar.

## Testes
Teste de fumaça (o pacote importa) e teste de arquitetura, este com um caso proposital de violação.

## Notas
- Decisão: sem CLI. O uso principal é pelo Chat, e a CLI do texture-gen ainda não fez falta.
