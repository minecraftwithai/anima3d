# SPEC-011 — Correntes: caudas, serpentes e tentáculos

- **Status:** Todo
- **Fase:** 5
- **Depende de:** SPEC-008
- **Pacotes afetados:** `src/anima3d/domain/`, `src/anima3d/core/motion/`, guia

## Contexto
Uma serpente de 11 segmentos precisa de 11 trilhas quase iguais, cada uma um pouco atrasada. Escrever isso em poses é longo, e
um erro em um segmento aparece como quebra na onda.

## Objetivo
A IA escreve o movimento de **um** segmento e diz como ele passa para os outros.

## Escopo
- `chains` na `AnimationSpec`: lista de partes, em ordem, com atraso e ganho por segmento.

## Fora de escopo
- Física, IK e ondas prontas. A forma do movimento continua sendo a que a IA escreveu.

## Interface
```python
class Chain(DomainModel):
    bones: tuple[str, ...]      # o primeiro é o que tem poses
    delay: float                # segundos entre um segmento e o próximo
    gain: float = 1.0           # multiplica a amplitude a cada segmento
```

## Regras e comportamento
- As trilhas dos seguidores são as do primeiro segmento, atrasadas em `delay × posição` e multiplicadas por `gain ** posição`.
- Com `loop`, o atraso dá a volta. Sem `loop`, o seguidor fica no primeiro valor até chegar a vez dele.
- Seguidor com poses próprias: erro, para não haver duas fontes para a mesma parte.
- O resultado vira keyframes normais no `.bbmodel`, para poder ser ajustado à mão.
- Partes da corrente que não estão ligadas em sequência geram aviso.

## Critérios de aceite
- [ ] CA1 Com atraso e ganho, cada segmento tem os valores esperados em casos conferidos à mão.
- [ ] CA2 Com `loop`, a emenda continua sem tranco em todos os segmentos.
- [ ] CA3 Poses em um seguidor dão erro que cita a parte.
- [ ] CA4 (manual) Uma serpente rasteja de forma reconhecível no GIF.

## Testes
Unit e propriedade (a emenda do `loop`).

## Notas
- É o mesmo caminho da `band` do texture-gen: a ferramenta repete com precisão o que a IA escreveu, sem decidir o desenho.
