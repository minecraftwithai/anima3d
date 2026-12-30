# SPEC-004 — Prévia: tira de quadros e GIF

- **Status:** Done
- **Fase:** 2
- **Depende de:** SPEC-003
- **Pacotes afetados:** `src/anima3d/core/render/`

## Contexto
A IA enxerga imagens paradas, não vídeo. A tira de quadros é o que permite a ela julgar e corrigir. A pessoa, ao contrário,
julga melhor vendo o movimento.

## Objetivo
Uma imagem em que dá para entender o movimento quadro a quadro, e um GIF do mesmo movimento.

## Escopo
- Desenho 3D de um quadro: projeção sem perspectiva, luz por face e buffer de profundidade, como a prévia do texture-gen.
- **Tira de quadros** (PNG): instantes lado a lado, em duas vistas.
- **GIF** em vista 3/4.
- Imagem de **uma pose só**, maior, em quatro vistas, para acertar as poses antes do movimento.

## Fora de escopo
- Visualizador interativo e cenário do jogo.

## Interface
```python
class Renderer:                    # a textura é amostrada uma vez só
    def draw(self, pose: Mapping[str, Matrix], camera: Camera) -> RGBAImage: ...
def fit_camera(model: Model, poses: Sequence[Mapping[str, Matrix]], view: View, width: int, height: int) -> Camera: ...
def filmstrip(motion: Motion, atlas: RGBAImage, frames: int = 8) -> list[RGBAImage]: ...
def pose_sheet(model: Model, atlas: RGBAImage, pose: Mapping[str, Matrix]) -> RGBAImage: ...
def gif_frames(motion: Motion, atlas: RGBAImage, fps: int = 25) -> list[RGBAImage]: ...
```

## Regras e comportamento
- **Câmera e escala fixas na animação inteira**, calculadas para caber o movimento todo. Se a câmera mudasse a cada quadro, o
  balanço do corpo sumiria.
- **Linha do chão** em `y = 0` em todos os quadros, para ver pé atravessando ou flutuando.
- Tira com as vistas `SIDE` (lado direito, com a frente do mob para a direita da imagem) e `FRONT`, uma por linha.
- Cada quadro mostra o tempo. Os que são poses escritas pela IA ficam marcados, com o `label` quando existe.
- Os quadros incluem **todas** as poses escritas; os que sobram são distribuídos nos maiores intervalos. Cada imagem tem até 12
  quadros, e uma animação com mais poses sai em mais de uma imagem, em ordem.
- Largura máxima de 1024 px, para a IA ler bem. Acima de 6 quadros, a tira quebra em duas linhas.
- Vistas de cima têm um pedaço de chão, que esconde o que está debaixo dele. Nas outras, o chão é uma linha.
- GIF com `fps` de 10, 20, 25 ou 50, que são tempos exatos no formato, e fundo opaco. Com `loop`, o último quadro não repete o
  primeiro. `once` e `hold` param meio segundo no fim.
- Os mesmos dados geram os mesmos bytes.

## Critérios de aceite
- [x] CA1 O modelo parado aparece com as faces e as cores certas nas quatro vistas (golden revisado).
- [x] CA2 Uma parte que sobe 4 pixels sobe a distância equivalente na imagem, com a linha do chão parada.
- [x] CA3 Toda pose escrita aparece na tira, marcada, também numa animação com 30 poses.
- [x] CA4 O GIF tem a duração da animação, com erro de no máximo um quadro, e não repete o quadro inicial no `loop`.
- [x] CA5 Transparência da textura mostra o que está atrás.
- [x] CA6 Animação de 1 s de um modelo do tamanho de um zumbi, com tira e GIF, em menos de 5 s (teste `perf`).

## Testes
Unit, golden (modelo parado e uma tira) e desempenho.

## Notas
- O método de desenho do texture-gen (`core/preview/model3d.py`) pode ser reaproveitado: a licença é MIT e o autor é o mesmo.
- Decisão: duas vistas na tira. O lado mostra o passo e a frente mostra braços e balanço.
