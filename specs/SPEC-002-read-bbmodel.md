# SPEC-002 — Ler o `.bbmodel` e ligar as partes

- **Status:** Done
- **Fase:** 1
- **Depende de:** SPEC-000
- **Pacotes afetados:** `src/anima3d/domain/`, `src/anima3d/core/bbmodel/`, `src/anima3d/infra/`

## Contexto
O texture-gen grava cada parte como um grupo solto na raiz. Para animar, a cabeça e os braços precisam acompanhar o corpo.
No Blockbench, isso é um grupo dentro do outro, e o ponto de giro (`origin`) é dado no espaço do modelo. Colocar um grupo dentro
de um pai sem rotação não muda a aparência do modelo parado.

## Objetivo
Qualquer `.bbmodel` do texture-gen ou do Blockbench 5 vira um `Model` com partes, caixas, textura e hierarquia.

## Escopo
- Ler `elements`, `outliner`, `groups`, `resolution` e `textures`, nas duas formas de guardar grupos (PLAN §4.3).
- Caixas com UV em caixa e com UV por face, `inflate`, espelhamento e rotação própria.
- Textura embutida no arquivo como PNG.
- `parents`: ligar partes que estão soltas.
- `groups`: criar pontos de giro novos, que levam junto as partes escolhidas ou o corpo inteiro.
- Descrição do modelo para a IA: partes, pontos de giro, tamanhos, pais e animações que já existem.

## Fora de escopo
- Malhas (`mesh`), localizadores e outros elementos: são ignorados na leitura, com aviso, e preservados na gravação (SPEC-006).
- Arquivos anteriores ao formato 5.0: erro que pede para abrir e salvar no Blockbench atual.
- Mais de uma textura: usa a primeira e avisa.

## Interface
```python
class Cube(DomainModel):
    start: Vec3
    end: Vec3
    origin: Vec3
    rotation: Vec3
    inflate: float
    faces: dict[CubeFace, FaceUV]     # retângulo na textura, com espelhamento e rotação

class Bone(DomainModel):
    uuid: str
    name: str
    parent: str | None
    origin: Vec3                      # ponto de giro, no espaço do modelo
    rotation: Vec3                    # rotação em repouso
    cubes: tuple[Cube, ...]

class Model(DomainModel):
    name: str
    bones: tuple[Bone, ...]           # pais antes dos filhos

def parse_bbmodel(data: dict[str, Any]) -> tuple[Model, RGBAImage]: ...
def link_bones(
    model: Model, parents: Mapping[str, str], groups: Mapping[str, BoneGroup] = {}
) -> Model: ...
def describe(model: Model) -> ModelInfo: ...
```

## Regras e comportamento
- `link_bones` só muda a hierarquia. A posição de cada caixa no modelo parado continua igual.
- Ligar a um pai que tem rotação em repouso, próprio ou herdado, mudaria a aparência: erro que diz qual é a parte.
- **Grupos** são partes sem caixas, com o ponto de giro que a IA escolher. Servem para o que o modelo não previu: o mob inteiro
  pular, cair de lado ou girar no próprio eixo (ponto em `0, 0, 0`), ou a cabeça girar em volta de um ponto fora dela.
- Primeiro valem os `parents`, depois os `groups`. Um grupo entra no lugar em que seus filhos estavam: eles precisam ter o mesmo pai. Nome já usado por uma parte é erro.
- Parte inexistente, ciclo e parte ligada a si mesma: erro com a lista de nomes válidos.
- Partes já ligadas no arquivo continuam como estão, a menos que `parents` diga outra coisa.
- Nomes repetidos no arquivo: erro, porque as poses usam o nome.
- Caixas soltas na raiz entram num grupo chamado `loose`, com ponto de giro em `0, 0, 0`, que também pode ser animado.

## Critérios de aceite
- [x] CA1 Um `.bbmodel` gerado pelo texture-gen é lido com todas as partes, pontos de giro e a textura.
- [x] CA2 O mesmo modelo salvo pelo Blockbench 5 (grupos na lista `groups`) dá o mesmo `Model`.
- [x] CA3 Ligar cabeça e braços ao corpo não move nenhum vértice do modelo parado (propriedade).
- [x] CA4 Pai com rotação, ciclo e nome inexistente dão erro que explica o que fazer.
- [x] CA5 UV em caixa e UV por face equivalentes desenham as mesmas faces.
- [x] CA6 Formato anterior ao 5.0 e arquivo sem textura dão erro claro.
- [x] CA7 Criar um grupo com o corpo inteiro não move nenhum vértice do modelo parado, e girá-lo gira o mob todo.

## Testes
Unit com modelos pequenos criados por código e um `.bbmodel` real de cada origem em `tests/fixtures/`, sem textura da Mojang.

## Notas
- Decisão: ligar as partes aqui, e não no texture-gen. Assim, os modelos que já existem funcionam sem ser refeitos. Se o
  texture-gen ganhar hierarquia própria, `parents` só deixa de ser necessário.
- Um grupo que já existe no arquivo com os mesmos filhos é aceito: acontece ao partir de um arquivo que o anima3d gravou.
- O código que carrega a árvore no Blockbench 5.2.4 foi lido em 2026-12-30: ele ainda aceita grupos dentro do `outliner`.
