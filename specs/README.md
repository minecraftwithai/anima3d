# SPECs — anima3d

Cada SPEC é uma unidade entregável: escopo fechado, interface definida e critérios de aceite que viram testes.
**A SPEC é a fonte da verdade**: se a implementação precisar divergir, atualize a SPEC primeiro.

Arquitetura geral: [`../PLAN.md`](../PLAN.md).

## Índice e status

| SPEC | Título | Fase | Depende de | MVP | Status |
|---|---|---|---|---|---|
| [000](SPEC-000-bootstrap.md) | Bootstrap do projeto | 0 | — | ✅ | Done |
| [001](SPEC-001-animation-spec.md) | `AnimationSpec`: poses no tempo | 1 | 000 | ✅ | Done |
| [002](SPEC-002-read-bbmodel.md) | Ler o `.bbmodel` e ligar as partes | 1 | 000 | ✅ | Done |
| [003](SPEC-003-motion.md) | Movimento: trilhas, interpolação e hierarquia | 1 | 001, 002 | ✅ | Done |
| [004](SPEC-004-preview.md) | Prévia: tira de quadros e GIF | 2 | 003 | ✅ | Done |
| [005](SPEC-005-motion-checks.md) | Avisos de movimento | 2 | 003 | ✅ | Done |
| [006](SPEC-006-write-bbmodel.md) | Gravar as animações no `.bbmodel` | 3 | 002, 003 | ✅ | Done |
| [007](SPEC-007-service.md) | `AnimationService` | 3 | 004, 005, 006 | ✅ | Done |
| [008](SPEC-008-mcp-guide.md) | Servidor MCP e guia de animação | 3 | 007 | ✅ | Review |
| [009](SPEC-009-export-geckolib.md) | Exportar para o GeckoLib | 4 | 007 | — | Todo |
| [010](SPEC-010-export-java.md) | Exportar para Java (`AnimationDefinition`) | 4 | 007 | — | Todo |
| [011](SPEC-011-chains.md) | Correntes: caudas, serpentes e tentáculos | 5 | 008 | — | Todo |

Status possíveis: `Todo` → `In progress` → `Review` → `Done` (ou `Blocked`, com motivo; `Superseded`, com a SPEC que substitui).

## Ordem sugerida
`000 → 001 → 002 → 003 → 004 → 005 → 006 → 007 → 008` (**MVP**) `→ 009 → 010 → 011`

A 001 e a 002 podem andar em paralelo, e também a 004, a 005 e a 006.

## Template

```markdown
# SPEC-XXX — Título

- **Status:** Todo
- **Fase:** N
- **Depende de:** SPEC-YYY
- **Pacotes afetados:** `src/anima3d/...`

## Contexto
## Objetivo
## Escopo
## Fora de escopo
## Interface
## Regras e comportamento
## Critérios de aceite
- [ ] CA1 …  (cada critério vira pelo menos um teste)
## Testes
## Notas
```

## Definição de pronto (vale para toda SPEC)
- [ ] Critérios de aceite cobertos por testes que passam. Os marcados como *manual* têm o resultado registrado nas Notas.
- [ ] `uv run ruff check .`, `uv run ruff format --check .` e `uv run mypy src` limpos.
- [ ] Docstrings nas APIs públicas novas.
- [ ] Status atualizado nesta tabela e na SPEC.
- [ ] Sem quebrar `tests/test_architecture.py`.
