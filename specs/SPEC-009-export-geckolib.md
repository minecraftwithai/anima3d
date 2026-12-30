# SPEC-009 — Exportar para o GeckoLib

- **Status:** Todo
- **Fase:** 4
- **Depende de:** SPEC-007
- **Pacotes afetados:** `src/anima3d/core/export/geckolib.py`, `src/anima3d/application/`, `src/anima3d/adapters/mcp/`

## Contexto
O GeckoLib é uma biblioteca de mods que toca animações em arquivos, sem escrever cada movimento em Java. Usa o formato do
Minecraft Bedrock: um arquivo de geometria e um de animação.

## Objetivo
Gerar os dois arquivos e a textura, nas pastas que o GeckoLib espera.

## Escopo
- `<nome>.geo.json`, `<nome>.animation.json` e a textura.
- Ferramenta MCP `export_geckolib`, com `modid` e pasta de saída.

## Fora de escopo
- Código Java do mod (registro da entidade, renderizador, controlador de animação).
- Partículas, sons e recursos próprios do GeckoLib.

## Interface
```python
def to_geckolib(model: Model, animations: Sequence[AnimationSpec], modid: str) -> dict[PurePosixPath, bytes]: ...
```

## Regras e comportamento
- **Antes de implementar, confirmar** na documentação e no código do GeckoLib para a versão do Minecraft em uso: pastas, versão
  do formato, sinais dos eixos e nome da interpolação suave. Registrar a versão conferida nas Notas.
- Ponto de partida: o formato Bedrock inverte `x` e `y` da rotação e `x` da posição em relação ao Blockbench 5.
- `modid` inválido, fora de `^[a-z0-9_.-]+$`: erro.
- Arquivo existente e diferente não é sobrescrito sem pedido.

## Critérios de aceite
- [ ] CA1 Os arquivos têm os valores certos para um modelo e uma animação conferidos à mão.
- [ ] CA2 A mesma animação, exportada pelo Blockbench e por aqui, tem os mesmos tempos e valores.
- [ ] CA3 `modid` inválido e arquivo existente são tratados como acima.
- [ ] CA4 (manual) O mob toca a animação num mod de teste com o GeckoLib.

## Testes
Unit, golden dos arquivos e integração.

## Notas
- Em 2026-12-30, a página do GeckoLib no CurseForge listava versões para o Minecraft 26.4.1.
- As notas do GeckoLib 5 citam `assets/<modid>/geckolib/animations/`. Falta confirmar na versão atual.
- Até esta SPEC existir, dá para exportar abrindo o `.bbmodel` no Blockbench.
