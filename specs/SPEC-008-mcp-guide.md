# SPEC-008 — Servidor MCP e guia de animação

- **Status:** Review
- **Fase:** 3
- **Depende de:** SPEC-007
- **Pacotes afetados:** `src/anima3d/adapters/mcp/`, `src/anima3d/application/animation_guide.md`, `README.md`

## Contexto
O uso principal é a aba Chat do app do Claude. No texture-gen, o que mais melhorou o resultado foi ensinar o método, com o guia e
as instruções, e mostrar o resultado ao lado de uma comparação.

## Objetivo
Descrever um movimento no Chat, com palavras livres, e receber a tira de quadros na conversa, o GIF e o `.bbmodel` animado.

## Escopo
- Servidor MCP por stdio, `anima3d-mcp`, com as ferramentas abaixo.
- Instruções curtas do servidor e o guia completo sob demanda.
- README com a instalação no app do Claude e no Claude Code.

| Ferramenta | O que faz | Devolve |
|---|---|---|
| `get_animation_guide` | Guia com o método e exemplos completos | texto |
| `list_models` | Os `.bbmodel` do usuário, mais novos primeiro | caminhos |
| `describe_model` | Partes, pontos de giro, tamanhos, pais e animações | texto e imagem do modelo parado |
| `preview_pose` | Uma pose só, em quatro vistas | imagem |
| `animate` | Gera ou troca animações | report, tiras de quadros e caminhos |
| `get_animation_spec` | A spec salva, para continuar | JSON |

## Fora de escopo
- Skill do Claude e site de documentação.

## Interface
Configuração do app do Claude:
```json
{
  "mcpServers": {
    "anima3d": {
      "command": "<pasta do projeto>/.venv/bin/anima3d-mcp",
      "env": {"ANIMA3D_WORKDIR": "<pasta dos resultados>"}
    }
  }
}
```

## Regras e comportamento
**Arquivos**
- Grava só dentro de `ANIMA3D_WORKDIR`. Lê modelos `.bbmodel` do caminho que a pessoa informar.
- `list_models` procura em `ANIMA3D_MODEL_DIRS` (padrão: a pasta do texture-gen), porque a aba Chat não enxerga os arquivos.
- O GIF volta como caminho, não como imagem: a IA só enxergaria o primeiro quadro.

**Guia.** Em inglês, como o do texture-gen, com:
1. **Método:** ler a descrição do usuário e separar o que ela pede (ações, ordem, ritmo, humor) → olhar o modelo, ligar as
   partes e criar os grupos que faltam → decidir as poses principais → conferir com `preview_pose` → animar → olhar a
   tira e o report, comparando com **cada trecho da descrição** → corrigir.
2. **Sentido dos eixos:** a tabela do PLAN §4.2, com exemplos.
3. **Princípios:** preparar antes de golpear, acompanhar com a cauda e os braços, dar peso, evitar tudo no mesmo instante.
4. **Estilo do Minecraft:** como o jogo costuma animar, para quando o usuário não disser outra coisa. Exagero, dança e movimento
   impossível são válidos se foram pedidos.
5. **Exemplos completos** que validam e geram: `idle`, `walk` com `mirror_half`, `attack`, `death` e um movimento inventado, com
   ações em sequência, grupo do corpo inteiro e ritmos misturados.
6. **Leitura do report:** quando cada aviso é erro e quando é proposital.

Os exemplos mostram como montar um movimento, não quais movimentos existem. Amplitudes e tempos são referência: a IA parte da
descrição do usuário, e não do exemplo mais parecido. O que a descrição não diz, a IA decide e conta ao usuário em uma linha.

## Critérios de aceite
- [x] CA1 Todas as ferramentas funcionam por stdio, em teste de integração.
- [x] CA2 Todo exemplo do guia e das instruções valida e gera sem erro.
- [x] CA3 Não grava fora da pasta de trabalho, nem com `..` ou link simbólico.
- [x] CA4 Erros chegam como mensagem acionável.
- [ ] CA5 (manual) Numa conversa nova na aba Chat, só com o MCP, pedir com palavras livres: andar (duas e quatro pernas), atacar e
  **três movimentos que não estão no guia**, como "espirra, perde o equilíbrio e cai sentado", "dança girando" e "se sacode
  como cachorro molhado". Em até 3 correções, o usuário reconhece no GIF tudo o que descreveu. Registrar nas Notas.
- [ ] CA6 (manual) O arquivo do CA5 abre e toca no Blockbench.

## Testes
Integração do MCP, exemplos do guia e segurança de caminhos.

## Notas
- Ensaio em 2026-12-30, **no Claude Code e não no Chat**, com mobs do texture-gen: "espirra, perde o equilíbrio e cai sentado",
  "se sacode como cachorro molhado" e andar de quatro patas saíram reconhecíveis na primeira tentativa. Quem animou foi quem
  escreveu a ferramenta, então isso **não substitui o CA5**.
- Olhar a tira dos exemplos do guia revelou três erros que o report não acusava (mob flutuando, quadril solto e braços cruzados).
  Viraram conselhos no guia.
- O CA5 testa a hipótese principal do projeto: a IA consegue animar bem, a partir de uma descrição livre,
  olhando uma tira de quadros. Se não passar, rever a
  SPEC-004 (mais quadros, outra vista, rastro do movimento) antes de seguir para as exportações.
