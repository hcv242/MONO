# MONO

Sintetizador de baixo (basslines), monofónico ou com até 8 vozes: um oscilador com seis formas de onda e um sub-oscilador. Não usa samples nem ficheiros externos.
Feito com o [DPF](https://github.com/DISTRHO/DPF), por isso é leve: um único `.cpp` de invólucro + um header de DSP.
Formato gerado: **VST3** (só VST3; se tiver instalado um `MONO.vst`, `.clap` ou `.lv2` antigo, apague-o, porque o Max pode carregar o VST2 em vez do VST3).

## Fluxo do sinal

```
Osc + Sub ─► [Amp Env] ─(D1)─► [Filtro] ─(D2)─► Velocity ─► Output

Drive actua em D1 / D2   ("Drive Position")
```

## Oversampling e drive
Todo o processamento (oscilador, envelopes, filtros e drive) corre a **4x** a taxa do projecto
e é decimado com um FIR de 127 coeficientes (Kaiser). Latência: ~15 samples (0,3 ms a 44,1 kHz).

## Oscilador
Doze formas de onda, todas com limitação de banda (PolyBLEP, a correr a 4x), por isso não há aliasing audível mesmo com o envelope de pitch a subir muito:

| Onda | Carácter |
|---|---|
| Moog Saw / Moog Square | Moog (Minimoog): arestas ligeiramente arredondadas e um pouco de saturação |
| TB-303 Saw / TB-303 Square | Roland TB-303: rampa curva (carga de condensador); o quadrado tem arestas suaves e topos que descaem |
| Juno-60 Saw / Juno-60 Square | Roland Juno-60 (DCO): formas limpas e exactas |
| SH-101 Saw / SH-101 Square | Roland SH-101 (VCO): rampa ascendente com o reset do integrador ligeiramente arredondado; o quadrado sai de um comparador sobre a mesma rampa; ambos com o acoplamento AC do VCO. Estrutura do `Vco101` do [palmereta/audio_tools](https://github.com/palmereta/audio_tools) at101v (AGPL-3.0) |
| MS-20 Saw / MS-20 Square | Korg MS-20 (VCO): rampa com um reset um pouco mais lento que o do SH-101; quadrado de um comparador sobre a rampa. Acoplamento AC a 25 Hz, que inclina o topo do quadrado nas notas graves. Escrito para o MONO |
| 808 Sine | Seno ao estilo do bombo da TR-808: cada nota começa uma oitava acima e cai até à nota (exponencial, constante de tempo de 20 ms, chega à nota aos 160 ms). Picos ligeiramente arredondados. As notas legato não reiniciam a queda. Escrito para o MONO |
| Sine | Seno puro à altura da nota, sem harmónicos e sem a queda de pitch do 808 Sine. Com o filtro aberto não há nada para o filtro cortar: o Drive é que lhe dá harmónicos |

* **Plaits** (as ondas `P …`): os 24 modelos de síntese do módulo Plaits de Emilie Gillet, sem alterações, no osc 1 (`Wave`) e no osc 2 (`Osc 2 Wave`).
  Com uma destas ondas no osc 1, os knobs TUNE, VEL, PHASE e SUB do módulo OSC passam a HARM, TIMBRE, MORPH e AUX (da saída principal do modelo
  para a segunda). Os quatro valores escondidos mantêm-se e continuam a actuar. No OSC 2, com uma onda Plaits própria, TUNE e BEAT passam a HARM e TIMBRE e aparecem AUX e MORPH ao lado do DETUNE; as origens da mod matrix
  chegam aos três primeiros. Os modelos correm à taxa do módulo (48 kHz) e são convertidos para a taxa do motor. O envelope de amplitude do MONO faz o papel do low pass gate.
  As cordas, percussões, 6-Op FM, Speech e Chiptune são tocados por cada nota nova (as legato não). RESET, Osc Phase e o PHASE SEQ funcionam nos modelos contínuos.
  O Unison e o SYNC não actuam nas ondas Plaits. Código com licença MIT em `plugins/MONO/eurorack`; o MONO não é feito nem apoiado pela Mutable Instruments.
* **Sub**: quadrado ou seno uma oitava abaixo do oscilador (`Sub Wave`, botão que alterna SQR / SINE), com o seu próprio nível (`Sub Level`, desligado por defeito).
  Está sempre em fase com o oscilador principal.
* **Osc 2 (Reese)**: uma cópia da forma de onda escolhida, no módulo OSC 2, ao lado do OSC: o knob LEVEL (`Osc 2 Level`, −60 dB = desligado, por defeito),
  o menu de desafino (`Osc 2 Detune`), o knob BEAT (`Osc 2 Beat`) e o botão +1 OCT (`Osc 2 Octave`). O desafino não é em cents: o osc 2 fica um número fixo de Hz acima do osc 1, por isso os dois batem
  (e a onda combinada repete-se) sempre ao mesmo ritmo, em qualquer nota. Esse ritmo é uma divisão do tempo do projecto
  (4 Bars … 1/32, com pontuadas D e tercinas T; 1/4 = bpm / 60 Hz), lido do host (no Live, através do vst~, que segue o transporte do Live).
  Com o transporte a tocar, o batimento fica preso à posição da música: os dois osciladores estão em fase (o ponto mais forte) em cada divisão da grelha.
  Parado, corre livre ao mesmo ritmo; com RESET ligado cada nota começa com os dois em fase. `Off` = sem desafino (o osc 2 só reforça o osc 1).
  `Osc 2 Beat` (0–100 % da divisão) move o ponto mais forte do batimento dentro de cada divisão: 0 % = em cima da linha da grelha,
  50 % = a meio (com RESET e o transporte parado, conta a partir do início da nota). Com `Off` não faz nada.
  `Osc 2 Octave` sobe o osc 2 uma oitava: corre a 2 × a frequência + o desafino, e bate contra o 2.º harmónico do osc 1 ao mesmo ritmo
  (nas ondas sem 2.º harmónico, os quadrados e os senos, o volume quase não pulsa: muda o timbre ao mesmo ritmo).
  `Osc 2 Tune` (o knob TUNE, −24 … +24 semitons, com os cents nas casas decimais: 7,25 = 7 semitons e 25 cents) muda a altura do osc 2 em relação ao osc 1; o +1 OCT soma-lhe 12.
  Até à 1.2.0 eram dois parâmetros, Osc 2 Semi e Osc 2 Cents, que os sets antigos convertem ao abrir. Sem cents, em 0, −12, +12 e +24 o osc 2 fica preso em fase ao osc 1 e o batimento segue o tempo (em −12 bate duas vezes por divisão, em +24 bate contra o
  4.º harmónico). Nos outros intervalos os dois não têm um ciclo comum: o desafino só soma esses Hz à altura do osc 2, sem pulsar com o tempo.
  Com RESET ligado, todas as notas começam iguais.
  `Osc 2 Sync` (botão SYNC) é hard sync: o osc 2 recomeça o ciclo sempre que o osc 1 completa o seu. A nota ouvida passa a ser a do osc 1, e SEMI / CENTS
  mudam o timbre em vez da altura. Para o sweep clássico, liga um envelope ou LFO ao destino `Osc 2 Pitch` da mod matrix. Com sync, o desafino move o ponto
  onde o osc 2 recomeça, e o timbre dá uma volta por divisão do tempo.
  O osc 2 segue o glide, o envelope de pitch e a queda do 808 Sine (o batimento mantém-se durante o glide e a queda); o sub segue só o osc 1.
* **Unison** (módulo UNISON): até 7 cópias do osc 1 (a mesma onda e o mesmo nível), 8 vozes no total. A fase de cada cópia é calculada a partir da fase
  do osc 1, por isso segue o glide, o bend e o envelope de pitch sem se soltar. PHASE é o ângulo de cada cópia para a seguinte; BLEND o nível das cópias.
  O nível total é compensado. Com `Off` o som é exactamente o de antes.
  * `Phase Lock`: todas na mesma altura, presas ao osc 1. PHASE muda o timbre (2 saws a 180° = uma oitava acima); com um LFO em `Uni Phase` na mod matrix soa a PWM. Com vozes e fase que se cancelam (2 a 180° num seno, 3 a 120°) o som desaparece ou fica fino.
  * `Detune`: cópias espalhadas até ±DETUNE cents. PHASE é a fase com que começam. Com RESET desligado continuam de nota para nota.
  * `Drift`: cada cópia vagueia devagar até ±DETUNE cents, como VCOs antigos.
  * `Beat Sync`: cópias a um número fixo de Hz umas das outras: o som repete-se uma vez por RATE, em qualquer nota, preso à posição da música.
  * `Octaves`, `Fifths`, `Harmonics`: razões exactas (oitavas acima e abaixo; quintas e oitavas; harmónicos 2 a 8), presas em fase ao osc 1.
* **Fase**: por defeito o oscilador corre livre, ou seja, cada nota apanha-o onde ele estiver (o início de cada nota varia um pouco).
  Com `Phase Reset` ligado (botão RESET), cada nota recomeça na fase do knob `Osc Phase` (0–360°): todas as notas começam iguais.
  Para automatizar a fase nota a nota: no plugin VST3, uma mudança de parâmetro no mesmo bloco de áudio da nota (ou antes) é sempre aplicada antes da nota. No device Max for Live, as notas esperam 3 ms antes de chegar ao plugin, para que a automação enviada pelo Live ao mesmo tempo chegue primeiro (0 ms falhava, e buffers de áudio maiores precisavam de mais de 1 ms); o device declara esse atraso ao Live como latência (Defined Latency, em amostras), por isso a Delay Compensation do Live alinha o MONO com as outras pistas automaticamente.
  0° = passagem por zero a subir.
* **Phase Seq** (módulo PHASE SEQ do device, aberto pelo botão SEQ): 1 a 32 passos (16 por defeito), cada um com a sua fase de arranque (0–360°). Com ON ligado,
  cada nota começa na fase do passo em que cai, mesmo com RESET desligado; o knob PHASE soma-se a todos os passos.
  LENGTH (`Seq Rate`, 1 Bar … 1/64, com D e T) é a duração de cada passo e STEPS (`Seq Steps`, 1–32) o número de passos antes de repetir.
  O passo vem da posição da música: o passo 1 cai no início do compasso 1. Uma nota até 10 ms adiantada (no máximo 1/4 do passo) já conta para o passo seguinte.
  Em `Per Note` cada nota tocada avança um passo, a partir do passo 1 quando o transporte arranca. Parado não há posição da música, por isso avança também um passo por nota.
  As notas legato não reiniciam o oscilador, por isso não mudam de fase (mas em `Per Note` gastam o seu passo).
  No device, desenha as barras com o rato (saltos de 5°) ou escolhe um passo em STEP e escreve a fase exacta em PHASE. O menu PRESETS preenche os passos com um padrão (rampas, 0 180, Tresillo, Son Clave, Random…).
* **Play Mode** (menu do módulo PLAY): `Legato` (por defeito) e `Retrig` tocam uma nota de cada vez; `Poly` toca acordes.
  * `Retrig`: cada nota recomeça os envelopes e o oscilador, mesmo com teclas sobrepostas, e desliza a partir do pitch que se ouve. Ao largar a última tecla com outras em baixo, volta à anterior sem recomeçar.
  * `Poly`: até `Poly Voices` (2 a 8) notas. Cada tecla acaba a sua nota, com o seu release. Quando faltam vozes, sai primeiro a mais antiga das que já foram largadas, depois a mais antiga. A mesma tecla outra vez substitui a sua nota.
    Cada voz tem os seus envelopes, filtro, drive, osciladores (Plaits também), bend, pressão, slide e, com Retrig, LFOs e lanes. O nível não é compensado: um acorde soa mais alto do que uma nota. O CPU sobe com as vozes.
  * `Spread` (knob SPREAD, 0 … 100 %, só em `Poly`): espalha as notas do acorde no estéreo, por ordem de altura: a mais grave à esquerda, a do meio ao centro, a mais aguda à direita, as outras entre elas em passos iguais. A 100 % as pontas ficam só num lado. Uma nota sozinha fica ao centro.
    Contam as teclas em baixo. Uma nota nova reposiciona as outras (em cerca de 30 ms); largar uma tecla não mexe em nada.
  * Botão GLIDE ALL (`Glide Mode`): desligado, só deslizam as notas sobrepostas; ligado (`Always`), todas deslizam a partir da última nota, no tempo do knob GLIDE, no mesmo módulo.
* **Legato e glide** (Play Mode `Legato`): uma nota tocada enquanto outra tecla ainda está em baixo
  não reinicia os envelopes nem o oscilador: o pitch desliza até à nova nota no tempo do knob `Glide` (0 = salto imediato).
  Notas separadas (sem sobreposição) disparam sempre uma nota nova, sem glide (com GLIDE ALL ligado, deslizam).
  Ao largar a última tecla com outras ainda em baixo, volta (com glide) à anterior.
* **MPE e pitch bend**: o device Max for Live vem com MPE ligado, por isso os envelopes de pitch por nota
  do Live (Note Expression > Pitch Bend nos clips) e os controladores MPE dobram a nota que está a tocar.
  Os canais MIDI 2–16 (um por nota) dobram ±48 meios-tons (o padrão MPE); o canal 1 (canal mestre) dobra
  ±2 meios-tons e mexe em todas as notas. O RPN 0 muda estas gamas. O bend segue o glide (uma nota legato
  desliza a partir do pitch que se ouve, com o bend da nota anterior), o osc 2 (o batimento mantém-se) e o
  key tracking do filtro, e passa pelo mesmo atraso de 3 ms das notas, por isso fica alinhado com elas.
  No plugin VST3 sozinho, liga "MPE" no menu de contexto do plugin no Live.
* **Monofónico** (`Legato` e `Retrig`): só soa uma nota de cada vez (a última tocada). Ao largar a última tecla começa o release dos três envelopes; com Amp Release a 0 a nota acaba logo (fade de 3 ms para não dar clique).
* **Envelopes** (botão ENV): AMP, FILTER, PITCH e MOD são ADSR, um em cada separador. O MOD tem o seu próprio destino e quantidade no separador (qualquer destino da mod matrix, como HARM, TIMBRE, MORPH e AUX dos dois osciladores) e é também a origem `Mod Env` da mod matrix, para chegar a mais destinos. Cada voz tem o seu. Por defeito Sustain e Release do amp estão a 0, por isso os sons antigos ficam iguais. O release usa a curva do decay.
* **Ignore Note Off** (botão 1-SHOT): com ele ligado, largar a tecla não faz nada e é o decay do envelope de amplitude que acaba cada nota (como num bombo). Com Sustain acima de 0, o release começa sozinho no fim do decay. Uma nota nova continua a cortar a anterior; o legato só acontece com teclas sobrepostas. Com o Amp Decay em **inf**, a nota fica a soar até à próxima nota.

`Drive Type`: Tanh, Diode, Tube, Tape, Fuzz, Screamer, Transformer, Hard Clip, Fold, Rectify.

## Mod matrix
Módulo MOD MATRIX do device, aberto pelo botão MOD: seis linhas, cada uma com uma origem, um destino e uma quantidade (−100…+100 %).
Várias linhas podem ir para o mesmo destino: somam-se. Tudo é calculado dentro do plugin, uma vez por sample; o device só envia as definições
quando mudam, por isso a modulação não gasta CPU no Live como a automação. Sem nenhuma linha ligada o som é exactamente o de antes.

| Origem | Valor |
|---|---|
| LFO 1, LFO 2 | −1…1 |
| Amp Env, Filter Env, Pitch Env | 0…1, o envelope da nota |
| Velocity | 0…1 |
| Key | meios-tons acima do G1 / 60 (com glide e bend): Key → Cutoff a 100 % segue o teclado 1:1 |
| Random | −1…1, um valor novo em cada nota |
| Mod Wheel, Pressure, Slide | 0…1: CC 1, aftertouch (de canal ou polifónico) e CC 74; por nota com MPE |
| Lane 1, Lane 2, Lane 3 | 0…1, os envelopes multiponto (ver Lanes) |
| Mod Env | 0…1, o quarto envelope (ver Envelopes) |

| Destino | O que faz uma origem a 1 com 100 % |
|---|---|
| Pitch | +12 meios-tons |
| Osc Level, Osc 2 Level, Sub Level | +1 de ganho (0 dB), entre silêncio e +6 dB |
| Cutoff | +5 oitavas |
| Resonance, Filter Drive, Drive, Filter Env | a gama inteira do knob (100 %, 24 dB, 36 dB, 96 st) |
| Drive Tone | +100 |
| Filter Decay, Amp Decay | 16 vezes mais longo (negativo: mais curto); um Amp Decay em **inf** fica em inf |
| Volume | o dobro (+6 dB); −1 = silêncio |
| Uni Phase, Uni Detune, Uni Blend | +180°, +50 cents, +100 % |
| Osc 2 Pitch | +24 meios-tons, só no osc 2 |
| O1 / O2 Harmonics, Timbre, Morph, Aux | a gama inteira do knob (só nas ondas Plaits) |
| Osc 2 Phase | +360° entre o osc 2 e o osc 1 |
| Glide, Amp / Flt / Pit Attack, Sustain e Release, Pit Decay | o knob do princípio ao fim |
| Filter Key, Filter Vel | +100 % |
| Mud | +24 dB (negativo: mais corte) |
| Pitch Depth | +48 meios-tons |
| Spread | +100 % |
| Amp / Flt / Pit A Curve e D Curve | do meio ao fim do knob |

**LFOs**: Sine, Triangle, Saw Up, Saw Down, Square ou Random (um valor novo em cada ciclo). O ritmo é uma divisão do tempo (8 Bars … 1/32) ou fixo
(0,1 … 10 Hz). As divisões ficam presas à posição da música com o transporte a tocar. Com RETRIG ligado, o LFO recomeça em cada nota nova (não nas legato).

## Lanes: três envelopes multiponto
Por baixo dos passos do PHASE SEQ (botão SEQ), alinhadas com eles, há três lanes, cada uma um envelope desenhado à mão com até 32 pontos, com o seu destino e quantidade
(−100…+100 %). O destino pode ser qualquer um da mod matrix, e as lanes também são origens da matriz. Tudo corre dentro do plugin.
* **Desenhar**: clicar junta um ponto e arrastar move-o, shift-clique apaga, alt-arrastar (option no Mac) uma linha dobra-a. SNAP prende os pontos à grelha (um passo, 1/4 da altura).
* **Largura**: cada lane tem tantos passos como STEPS (até 32), alinhados com as barras. Com menos passos, os pontos à direita ficam guardados sem se verem nem ouvirem, e voltam ao subir STEPS; desenhar numa lane apaga os que estão fora da vista.
* **Duração** (`Lane Length`): `Seq` (por defeito) dura o mesmo que os passos do PHASE SEQ (LENGTH × STEPS; em `Per Note`, 1/16 por passo), por isso cada nota do padrão cai por cima do seu passo. Ou 8 Bars … 1/32 ou 0,1 … 10 Hz.
* **Modo**: `Loop` repete, preso à posição da música; `Retrig` recomeça em cada nota nova; `Once` toca uma vez por nota e fica no último ponto (as legato não recomeçam).
* **RHYTHM**: 25 formas prontas (4 on the Floor, Offbeats, Tresillo, claves, Gallop, Acid, Pump, Gate, Stairs, rampas…), pensadas para 16 passos de 1/16. Os ritmos repetem-se nos passos 17 a 32; Stairs, Ramp, Triangle e Swell ocupam a largura toda.
* No destino `Volume` a lane é um gate: a +100 % a nota soa tão alto como a linha, a −100 % a linha baixa-a (ducking).

As fases de início de nota (Osc Phase) e o Vel Sens só contam no começo de cada nota, por isso não são destinos.

## Bell (EQ)
Um filtro de pico (RBJ) no fim da cadeia, depois do filtro e do drive: `Bell Freq` (20 Hz–20 kHz),
`Bell Gain` (−24…+12 dB, 0 = desligado) e `Bell Q` (0,3–10). Serve para tirar a "lama" que a distorção cria
(ex.: 250–400 Hz, −6 a −12 dB, Q ≈ 1–2).

## Afinação

A referência é **G1 = nota MIDI 31** (49 Hz; com C4 = 60, no Ableton aparece como G0, no FL Studio como G2).
O oscilador toca sempre a nota MIDI recebida (a nota 31 dá 49 Hz).

## Parâmetros

| Grupo | Parâmetro | Intervalo | Notas |
|---|---|---|---|
| Osc | Wave | Moog / TB-303 / Juno-60 / SH-101 / MS-20, Saw / Square; 808 Sine; Sine | |
| | Osc Level | −60 … +6 dB | |
| | Sub Level | −60 … +6 dB | −60 = desligado (por defeito) |
| | Osc 2 Level | −60 … +6 dB | cópia da onda do osc; −60 = desligado (por defeito) |
| | Osc 2 Detune | Off, 4 Bars … 1/32 | batimento osc 1 / osc 2 sincronizado com o tempo do host |
| | Osc 2 Beat | 0 … 100 % | onde cai o ponto mais forte do batimento dentro da divisão |
| | Osc 2 Octave | on/off | on = osc 2 uma oitava acima |
| | Osc 2 Tune | −24 … +24 st | altura do osc 2 em relação ao osc 1, em semitons e cents (casas decimais) |
| | Osc 2 Wave | As Osc 1, as 12 ondas do MONO, os 24 modelos Plaits | As Osc 1 = cópia do osc 1, com os mesmos controlos Plaits |
| | O1 / O2 Harmonics, Timbre, Morph, Aux | 0 … 100 % | controlos das ondas Plaits de cada oscilador |
| | Osc 2 Sync | on/off | hard sync do osc 2 ao osc 1 |
| | Sub Wave | Square / Sine | uma oitava abaixo do oscilador; por defeito Sine |
| | Phase Reset | on/off | off = corre livre (por defeito) |
| | Ignore Note Off | on/off | botão 1-SHOT; on = o decay do amp acaba as notas (no plugin: `Ignore Off`, o último parâmetro) |
| | Osc Phase | 0 … 360° | fase de arranque quando o Phase Reset está ligado |
| | Glide | 0 … 2000 **ms** | só nas notas sobrepostas; em todas com `Glide Mode` em Always |
| | Tune | ±24 st | |
| | Velocity Sens | 0 … 100 % | |
| Amp Env | Amp Attack | 0 … 2000 **ms** | knob com curva: mais resolução nos tempos curtos |
| | Amp Decay | 1 … 10000 **ms** | por defeito 2000 ms; no máximo (10 s) mostra **inf**: o envelope não desce e a nota fica a soar como um sustain, até largar a tecla |
| | Amp Sustain, Release | 0 … 100 %, 0 … 10000 **ms** | por defeito 0 e 0 |
| | Amp Attack Curve / Decay Curve | −100 … +100 % | ver "Curvas" |
| Filtro | Filter Mode | Moog 12, Moog 24, TB-303, TB-303 JC, Juno-60 12, Juno-60 24, Juno-106, SH-101, MS-20, cada um em LP, BP e HP (27 no total: primeiro os LP, depois os BP, depois os HP) | ver "Filtros"; por defeito Moog 12 LP |
| | Cutoff | 0 … 100 % do knob | exponencial, com a gama do painel do sintetizador original de cada filtro (ver "Knob do cutoff"); por defeito 25 % (112 Hz no Moog 12). Só conta com `Cutoff Hz` em Off |
| | Cutoff Hz | Off, 5 Hz … 20 kHz | o cutoff em Hz, igual em todos os filtros. É o que o knob CUTOFF do device usa desde a 1.0.8, para a automação do Live mostrar Hz |
| | Resonance | 0 … 100 % | por defeito 50 % |
| | Drive | 0 … 36 dB | tanh; 0 dB = desligado |
| | Drive Position | Pre Filter / Post Filter | por defeito Post Filter |
| | Filter Key Track | 0 … 100 % | 100 % = o cutoff segue a nota (referência G1) |
| | Filter Env Amount | 0 … 96 st | quanto o envelope abre o cutoff acima do valor do knob (por defeito 48 st = 4 oitavas); com o cutoff no máximo não há nada para abrir |
| Filter Env | Filter Attack / Decay | 0 … 2000 / 1 … 10000 **ms** | |
| | Filter Sustain, Release | 0 … 100 %, 0 … 10000 **ms** | por defeito 0 e 200 ms; o release só se ouve com Amp Release acima de 3 ms |
| | Filter Attack Curve / Decay Curve | ±100 % | |
| Pitch Env | Pitch Attack / Decay | 0 … 2000 / 1 … 5000 **ms** | |
| | Pitch Sustain, Release | 0 … 100 %, 0 … 5000 **ms** | por defeito 0 e 60 ms |
| | Pitch Attack Curve / Decay Curve | ±100 % | |
| | Pitch Env Depth | ±48 **semitons** | por defeito 0 (desligado) |
| Mod Env | Mod Attack / Decay / Sustain / Release | 0 … 2000 / 1 … 10000 **ms** / 0 … 100 % / 0 … 10000 **ms** | |
| | Mod A Curve / D Curve | ±100 % | |
| | Mod Env Dst, Mod Env Amt | destino, ±100 % | por defeito Off e 50 % |
| Saída | Output | −24 … +12 dB | |
| Phase Seq | Phase Seq | on/off | o sequenciador dá a fase de arranque de cada nota |
| | Seq Rate | Per Note, 1 Bar … 1/64 | duração de um passo; por defeito 1/16 |
| | Seq Steps | 1 … 32 | número de passos; por defeito 16. Também a largura das lanes |
| | Seq 01 … Seq 32 | 0 … 360° | fase de cada passo (no device guardadas com o set e os presets, sem automação) |
| Unison | Unison | Off, Phase Lock, Detune, Drift, Beat Sync, Octaves, Fifths, Harmonics | por defeito Off |
| | Uni Voices | 2 … 8 | com o osc 1 incluído |
| | Uni Phase | 0 … 360° | ângulo de cada cópia para a seguinte |
| | Uni Detune | 0 … 50 cents | só em Detune e Drift |
| | Uni Rate | 4 Bars … 1/32 | só em Beat Sync |
| | Uni Blend | 0 … 100 % | nível das cópias em relação ao osc 1 |
| Play | Play Mode | Legato, Retrig, Poly | por defeito Legato |
| | Poly Voices | 2 … 8 | só em Poly; por defeito 8 |
| | Spread | 0 … 100 % | acorde espalhado no estéreo; por defeito 0 |
| | Glide Mode | Legato, Always | Always = todas as notas deslizam |
| Mod matrix | LFO1/2 Shape, Rate, Retrig | | ver Mod matrix |
| | Mod1 … Mod6 Src, Dst, Amt | origem, destino, ±100 % | por defeito Off |
| Lanes | Lane1 … Lane3 Dst, Amt, Rate, Mode | destino, ±100 %, duração, Loop / Retrig / Once | por defeito Off |
| | L1 … L3 P01 … P32 X, Y, C | −1 (sem ponto), 0 … 32 passos; 0 … 1; −1 … 1 | posição, altura e curva de cada ponto |
| Presets (plugin) | Save Slot | 1 … 32 | slot onde o Save Preset grava (não faz parte dos presets) |
| | Save Preset | botão | guarda o som actual no Save Slot |

### Curvas
Os envelopes sobem de 0 a 1 no attack, descem até ao sustain no decay e daí a 0 no release, ao largar a tecla.
* **0 %**: linear.
* **positivo**: arranque rápido e fim lento (exponencial). No decay, cai depressa e deixa uma cauda.
* **negativo**: arranque lento e fim rápido. No decay, "segura" o corpo e corta no fim (punch).

### Filtros
Todos são modelados de circuitos analógicos e correm a 4x. O circuito original é passa-baixo (LP); cada um tem também versões passa-banda (BP) e passa-alto (HP), ver abaixo:

| Filtro | Modelo | Origem do código |
|---|---|---|
| **Juno-60 12 / 24** | Juno-60 (IR3109): quatro andares OTA em cascata, cada um com saturação tanh à entrada e um pouco de ruído analógico; ressonância a partir do 4.º andar, com o feedback resolvido sem atraso (zero-delay) para ficar afinada e auto-oscilar no mesmo ponto (~91 %) em toda a gama. | portado do VCF de [jpcima/Hera](https://github.com/jpcima/Hera) `Source/VCF/JpcVCF.dsp`, de Jean Pierre Cimalando, licença ISC (o resto do Hera é GPL e não foi usado) |
| **Moog 12 / 24** | Moog (transistor ladder) com tanh à entrada e em cada andar, resolvido sem atraso (zero-delay) para a ressonância ficar afinada com o cutoff e auto-oscilar só no fim do knob, em toda a gama. Mais quente, satura mais. | segue o ladder "cheap non-linear zero-delay" de Teemu Voipio (mystran), fórum KVR Audio, 2012 |
| **TB-303** | TB-303 (diode ladder) com passa-alto de 150 Hz no feedback, como no original: a ressonância não auto-oscila e corta menos os graves. O mais "sujo". | adaptado do modo TB_303 de [RobinSchmidt/Open303](https://github.com/RobinSchmidt/Open303) `rosic_TeeBeeFilter`, © 2009 Robin Schmidt, licença MIT |
| **SH-101** | SH-101 (IR3109 com a ressonância limitada pelos díodos D30/D31 e a compensação de nível do 101). Os níveis, o joelho dos díodos e a curva da ressonância foram ajustados por optimização a capturas medidas. Acima de ~72 % de ressonância "canta" alto. | portado de [bk40-home/sh101-vcf](https://github.com/bk40-home/sh101-vcf) `sh101_vcf.h`, © 2026 Kris Bishop, GPL-3.0-only |
| **MS-20** | Korg MS-20 (Korg 35, o low pass do MS-10 e dos primeiros MS-20): Sallen-Key com a ressonância a voltar por um high pass, e os díodos no laço da ressonância (limitam o pico, não o sinal, por isso com DRIVE continua a ressoar) e um andar de entrada que satura. Resolvido sem atraso (zero-delay): afinado e a auto-oscilar a partir de ~84 % de ressonância em toda a gama; o knob está curvado para o pico crescer ao longo do curso (cerca de +19 dB a 90 %). Como o Korg 35 não perde graves com a ressonância (as ladders perdem 7–9 dB) e o andar de entrada levanta as partes baixas com o drive, a saída é compensada (até −10 dB com a ressonância, até −3.5 dB com o Filter Drive) para ficar ao nível dos outros filtros; o squelch e a auto-oscilação não mudam. | escrito para o MONO a partir da descrição de Will Pirkle, "Virtual Analog (VA) Korg35 Lowpass Filter", App Note AN-5 |
| **Juno-106** | Juno-106 (IR3109 + BA662), calibrado com medições de um Juno-6/Juno-106 real: curva da ressonância, compensação do cutoff, níveis de entrada e de auto-oscilação. Auto-oscila afinado a partir de ~80 % de ressonância, com o feedback ajustado para esse ponto não descer com o cutoff alto. | portado de [Ultramaster KR-106](https://github.com/kayrockscreenprinting/ultramaster_kr106) `Source/DSP/KR106VCF.h`, GPL-3.0 |
| **TB-303 JC** | TB-303 (diode ladder) calibrado contra um modelo SPICE do VCF do 303: rede de acoplamento do feedback de Stinchcombe, lei do potenciómetro de ressonância, cada par de díodos com o seu tanh resolvido amostra a amostra, e a rede de saída do 303 a seguir. Como no original, não auto-oscila. O cutoff desce até 120 Hz (no JC303 original o mínimo era 200 Hz). O DRIVE usa a saturação do próprio modelo. | portado de [midilab/jc303](https://github.com/midilab/jc303) `src/dsp/open303/dfl_DiodeLadderFilter`, © 2026 David Lowenfels, AGPL-3.0-or-later (em `plugins/MONO/jc303/`) |

**LP / BP / HP** (parte do `Filter Mode`): o núcleo do modelo é o mesmo nos três (mesma afinação, ressonância, auto-oscilação e saturação); muda só o ponto
de onde o som sai, como nos filtros multimodo do Oberheim Xpander. O LP é exactamente o de antes.
* **HP**: o sinal à entrada do primeiro andar (com o feedback da ressonância), seguido de tantos pólos passa-alto como o LP tem de passa-baixo: 12 dB/oct nos `12`, 24 dB/oct nos restantes.
* **BP**: a saída de metade dos andares, seguida de outros tantos pólos passa-alto: 6 dB/oct de cada lado nos `12`, 12 dB/oct nos restantes. No TB-303 é o ladder inteiro seguido de dois pólos passa-alto.
* **TB-303 JC**: usa o modo BP / HP do próprio modelo do jc303.
* **MS-20**: o HP é o segundo filtro do MS-20 (Korg 35 passa-alto, 6 dB/oct como o original, com a mesma ressonância); o BP é o LP seguido de um pólo passa-alto, ou seja, os dois filtros do MS-20 no mesmo cutoff.

O nível do BP e do HP foi ajustado com uma saw para ficar perto do LP. O HP tira o fundamental quando o cutoff passa da nota: para manter o peso, baixa o cutoff ou o Env.

Nos 12 dB a saída vem do 2.º andar e o feedback continua a vir do 4.º.
Como no hardware, nos Juno-60 e Moog a ressonância alta tira graves (cerca de −13 dB a 90 %).
`Filter Drive` empurra o sinal para dentro das não-linearidades do próprio modelo.

## Presets: 32 slots e Program Change
O MONO tem **32 slots de preset guardados dentro dele** (no device e no plugin). Todos começam com o som por defeito;
guarda o som actual em qualquer slot. Um **Program Change MIDI 0–31 chama o slot 1–32**, por isso um sequenciador
(ou o Pgm de um clip) pode mudar de som. Program Changes acima de 31 são ignorados.

* **Device Max for Live**: módulo **PRESET**, entre o DRIVE e o OUT.
  * o menu de cima lista os 32 presets (`01 Init` … `32 Init`); escolher um carrega-o;
  * **NAME**: o nome com que o próximo SAVE grava (mostra o nome do preset carregado);
  * **SAVE TO**: escolher um preset nesse menu guarda lá o som actual, com o nome do campo NAME;
  * uma linha de estado confirma cada LOADED / SAVED durante um momento.

  Um Program Change carrega o preset e mostra-o no menu. O som muda logo, no thread de MIDI do Max (os valores vão
  direitos ao plugin, antes da nota, que espera os 3 ms do Note Delay), por isso dá para usar um Program Change por
  nota, como parameter locks, sem atrasar as notas. Os knobs, menus e o nome acompanham uns ms depois, no thread
  principal (essa actualização não volta a enviar nada ao plugin). Os presets ficam guardados com o Live Set (e nos presets
  `.adv` do device); o abrir/fechar do ENV e o Note Delay não fazem parte deles.
  Os Program Changes não chegam ao plugin dentro do device (é o device que muda os seus controlos).
* **Plugin VST3**: os slots são os programas do plugin (`Slot 01` … `Slot 32`, parâmetro `Current Program`).
  Para guardar: escolhe o slot em `Save Slot` (1–32) e liga `Save Preset` (volta sozinho a off). Os slots gravados
  ficam no estado do plugin, ou seja, com o projecto. O Program Change MIDI chega ao plugin pelo mapeamento MIDI do
  VST3 (`kCtrlProgramChange`, acrescentado ao DPF por `tools/patch_dpf.py`); depende de o host o usar.
  Nota: ligar os programas mudou os IDs VST3 dos parâmetros do plugin (+1), por isso automação gravada no plugin
  VST3 sozinho em sets antigos perde a ligação (o device Max for Live não é afectado: endereça os parâmetros pelo nome).

Os presets normais do host continuam a funcionar: no VST3 o formato é `.vstpreset`.

## Compilar

Pré-requisitos: `make`, um compilador C++17, `git` e `python3`.

```
make          # descarrega o DPF, aplica o patch e compila tudo para bin/
make test     # gera WAVs de teste em build/renders (sem precisar de DAW)
```

* **Linux**: `sudo apt install build-essential git python3`, depois `make`.
  Copia `bin/MONO.vst3` para `~/.vst3/`.
* **macOS**: instala as Xcode Command Line Tools (`xcode-select --install`), depois `make`.
  Copia `bin/MONO.vst3` para `~/Library/Audio/Plug-Ins/VST3/`.
* **Windows**: instala o [MSYS2](https://www.msys2.org/), abre o terminal **MINGW64** e corre
  `pacman -S make git mingw-w64-x86_64-gcc mingw-w64-x86_64-python`, depois `make`.
  Copia `bin/MONO.vst3` para `C:\Program Files\Common Files\VST3\`.

**Sem instalar nada:** se puseres esta pasta num repositório do GitHub, o workflow em `.github/workflows/build.yml`
compila automaticamente para Windows, macOS (Intel + Apple Silicon) e Linux.
Os ficheiros aparecem no separador *Actions*, em *Artifacts*.
No macOS, um plugin descarregado assim pode precisar de `xattr -dr com.apple.quarantine ~/Library/Audio/Plug-Ins/VST3/MONO.vst3`.

## Número de versão
O número está só em `plugins/MONO/MonoVersion.hpp`. **Tem de subir em cada build entregue**, mude o device ou o plugin;
depois corre `python3 m4l/make_amxd.py m4l/MONO.amxd`. `python3 tools/check_version.py` confirma que isso foi feito (também corre no GitHub).
* **Device**: o módulo PRESET mostra `DEVICE` (a versão do próprio device) e `PLUGIN` (a versão do plugin que ele carregou). Devem ser iguais;
  `PLUGIN ?` = plugin anterior à 1.0.1, ou plugin não encontrado.
* **Plugin VST3**: não tem painel próprio, por isso o número aparece no nome do último parâmetro (por exemplo `MONO 1.0.1`), que não faz nada.

## Ficheiros
* `plugins/MONO/MonoVersion.hpp`: o número de versão.
* `plugins/MONO/MonoDSP.hpp`: todo o áudio (oscilador, envelopes, filtros, drive, voices). Não depende do DPF.
* `plugins/MONO/MonoPlugin.cpp`: invólucro DPF (parâmetros, MIDI e programas).
* `plugins/MONO/MonoPresets.hpp`: os 32 slots de preset (guardar, chamar, gravar no estado do plugin).
* `tools/patch_dpf.py`: pequeno patch ao DPF que dá curva logarítmica/exponencial aos knobs (o DPF não o faz em VST3) e liga o Program Change MIDI aos programas no VST3.
* `tools/render_test.cpp`: renderização offline para testes (inclui verificação de aliasing e do Phase Reset).
* `THIRD_PARTY_NOTICES.md`: licenças do código de terceiros usado nos filtros.

O VST3 passou os 47 testes do validador oficial da Steinberg (Linux).

## Knob do cutoff

Desde a 1.0.8 o knob CUTOFF do device vai de 5 Hz a 20 kHz em todos os filtros, e a automação do Live mostra Hz (`Cutoff Hz`). As gamas abaixo são as do
parâmetro `Cutoff` do plugin, que o device usava até à 1.0.7; os sons guardados são convertidos para os mesmos Hz.
Cada filtro usa a gama e a curva exponencial do knob/slider do original, por isso o centro do knob cai onde cai no hardware:

| Filtro | 0 % | 50 % (centro) | 100 % | Fonte |
|---|---|---|---|---|
| Moog 12 / 24 | 20 Hz | 632 Hz | 20 kHz | sem dados medidos do Minimoog: varrimento exponencial clássico 20 Hz–20 kHz |
| Juno-60 12 / 24 | 28 Hz | 1,06 kHz | 20 kHz | ajuste do slider do Juno-60 do Ultramaster KR-106 |
| Juno-106 | 5,8 Hz | 753 Hz | 20 kHz | tabela medida do slider do Juno-106 do KR-106 (curva ajustada, erro < 0,3 semitom) |
| TB-303 / TB-303 JC | 120 Hz | 536 Hz | 2,39 kHz | topo do knob do Open303 / JC303, mínimo 120 Hz |
| SH-101 | 7 Hz | 268 Hz | 11,5 kHz | slider FREQ do SH-101 do sh101-vcf (1,2464 oitavas por divisão) |
| MS-20 | 50 Hz | 866 Hz | 15 kHz | gama do LPF do MS-20 mini (50 Hz – 15 kHz, especificação da Korg), exponencial |

O envelope, o key track e a velocity somam-se em oitavas a partir deste valor (até 20 kHz).

## Licença
O MONO é distribuído sob a **AGPL-3.0** (ver `LICENSE`), porque o filtro TB-303 JC e o oscilador SH-101 vêm de código AGPL-3.0. Os ficheiros com código GPL-3.0 (filtros SH-101 e Juno-106, em `MonoDSP.hpp`) mantêm a GPL-3.0-only (texto em `LICENSE-GPL-3.0`) e são combinados com o código AGPL ao abrigo da secção 13 da GPL-3.0. Na prática: quem distribuir o MONO, ou o oferecer a utilizadores através de uma rede, tem de disponibilizar o código fonte.
O código de terceiros com licenças permissivas (ISC, MIT) mantém os avisos em `THIRD_PARTY_NOTICES.md`.
