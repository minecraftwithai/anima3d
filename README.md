# anima3d

Deixa a IA **animar os modelos 3D** de mobs de Minecraft a partir da sua descrição, em palavras livres: "espirra, perde o
equilíbrio e cai sentado". Funciona com os `.bbmodel` do [texture-gen](https://github.com/minecraftwithai/texture-gen) ou do
Blockbench 5.

A IA escreve as poses, olha uma tira de quadros, corrige e entrega:
- um **GIF** para você assistir;
- um **`.bbmodel` animado**, que abre no [Blockbench](https://www.blockbench.net) para ajustar e exportar.

O modelo original nunca é alterado.

## Instalar

Precisa do [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

### Aba Chat do app do Claude
Em Configurações → Desenvolvedor → Editar configuração, junte ao `mcpServers`:

```json
{
  "mcpServers": {
    "anima3d": {
      "command": "/caminho/para/anima3d/.venv/bin/anima3d-mcp",
      "env": {"ANIMA3D_WORKDIR": "/caminho/para/anima3d-out"}
    }
  }
}
```

Feche o app por completo e abra de novo.

### Claude Code

```bash
claude mcp add anima3d -- /caminho/para/anima3d/.venv/bin/anima3d-mcp
```

## Usar

> Anima o meu golem: ele bate no peito duas vezes e ruge para cima.

Os resultados ficam em uma pasta por modelo, dentro de `ANIMA3D_WORKDIR` (padrão: `~/anima3d-out`).

| Variável | Para quê | Padrão |
|---|---|---|
| `ANIMA3D_WORKDIR` | Onde gravar | `~/anima3d-out` |
| `ANIMA3D_MODEL_DIRS` | Onde procurar os seus modelos | `~/texture-gen-out` |
| `ANIMA3D_ALLOWED_DIRS` | Pastas que a ferramenta pode ler | a sua pasta pessoal |

## Limites
- As partes não dobram: um braço feito de uma caixa só não tem cotovelo.
- Cada animação tem até 30 segundos.
- Para levar ao jogo, exporte pelo Blockbench. A exportação direta está nas [SPECs](specs/README.md) 009 e 010.

## Desenvolver
O projeto anda por [SPECs](specs/README.md); a arquitetura está no [PLAN.md](PLAN.md) e as regras no [CLAUDE.md](CLAUDE.md).
Licença [MIT](LICENSE).
