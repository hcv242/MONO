# MONO

Sintetizador de baixo (basslines), monofónico ou com até 8 vozes: um oscilador (doze formas de onda, os 24 modelos Plaits e instrumentos SFZ) com sub-oscilador, dois filtros e oito LFOs desenhados à mão.
Feito com o [DPF](https://github.com/DISTRHO/DPF), por isso é leve: um único `.cpp` de invólucro + um header de DSP.
Formato gerado: **VST3** (só VST3; se tiver instalado um `MONO.vst`, `.clap` ou `.lv2` antigo, apague-o, porque o Max pode carregar o VST2 em vez do VST3).

## Fluxo do sinal

```
Osc + Sub ─► [Amp Env] ─(D1)─► [Filtro 1 ► Filtro 2, ou 1 + 2] ─(D2)─► Velocity ─► Output

Drive actua em D1 / D2   ("Drive Position")
```

## Oversampling e drive
Todo o processamento (oscilador, envelopes, filtros e drive) corre a **4x** a taxa do projecto
e é decimado com um FIR de 127 coeficientes (Kaiser). Latência: ~15 samples (0,3 ms a 44,1 kHz).

## Oscilador
Onda, LEVEL, TUNE, VEL, SUB, PHASE e a onda do sub. Os separadores OSC1 e OSC2 do módulo mostram um de cada vez.

* **OSC 2** (1.16.0): uma cópia do osc 1. Toca a mesma forma (também Plaits e SFZ) com os mesmos knobs, a mesma velocity, os mesmos LFOs e o mesmo Unison; o sub é só do osc 1. Tem de seu:
  * LEVEL (por defeito −inf: o som é o de antes), SEMI (±12 meios-tons) e CENTS (±100), contados a partir da altura do osc 1: o TUNE do osc 1 move os dois.
  * FM: a onda do osc 1 mexe na frequência do osc 2 (FM linear, também para trás: a altura fica). X-MOD: ao contrário, o osc 2 mexe na do osc 1, mesmo com o LEVEL do osc 2 em −inf; o sub fica como está. Com os dois subidos, cada um mexe no outro. AM: o osc 1 mexe no nível do osc 2. O índice do FM e do X-MOD vai de 0 a 8 com o quadrado do knob. As ondas Plaits e SFZ só correm para a frente: no fundo da modulação param em vez de voltar atrás.
  * SYNC TO OSC1 (hard sync): o ciclo do osc 2 recomeça com cada ciclo do osc 1. SEMI, CENTS e `Osc 2 Tune` na matriz mudam então o timbre e não a altura. Com o Unison, cada cópia do osc 2 segue a cópia correspondente do osc 1. Funciona também com as ondas Plaits e SFZ, onde o som corre com um atraso de menos de um ciclo do osc 2.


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

* **Plaits** (as ondas `P …`): os 24 modelos de síntese do módulo Plaits de Emilie Gillet, sem alterações.
  Com uma destas ondas os knobs VEL, SUB e PHASE passam a HARM, TIMBRE e MORPH, e aparece AUX (da saída principal do modelo
  para a segunda). LEVEL e TUNE ficam. Os três valores escondidos mantêm-se e continuam a actuar.
  Os modelos correm à taxa do módulo (48 kHz) e são convertidos para a taxa do motor. O envelope de amplitude do MONO faz o papel do low pass gate.
  As cordas, percussões, 6-Op FM, Speech e Chiptune são tocados por cada nota nova (as legato não). PHASE funciona nos modelos contínuos.
  Desde a 1.11.0 o Unison actua em todos: cada cópia é um modelo próprio. Nos modelos contínuos o PHASE do unison é a fase; nos percutidos (6-Op FM, Chiptune, Speech, cordas, percussões) é o atraso com que cada cópia começa, em partes de ciclo. Cada cópia custa CPU: a maior parte dos modelos gasta 0,1 a 1 % de um núcleo por cópia, `P Particles` e `P String` até 2 %, `P Kick`, `P Snare` e `P Modal` 2 a 4 %; estes últimos em Poly com muitas vozes e cópias podem ser demais. A onda SFZ não tem unison.
  Código com licença MIT em `plugins/MONO/eurorack`; o MONO não é feito nem apoiado pela Mutable Instruments.
* **SFZ** (a última onda): um instrumento de samples. O botão LOAD escolhe um ficheiro `.sfz`, ou um único ficheiro de áudio, que fica em todas as teclas. O nome aparece na barra do módulo e por baixo do botão o resultado (`12 LOADED`, `10 OF 12`, `NOT FOUND`…).
  * Samples em WAV, AIFF, FLAC, MP3 e OGG, em mono (o stereo é somado). Limite: 1 GB por instrumento depois de descodificado; tudo fica na memória.
  * Do formato SFZ: `sample`, `default_path`, `#define`, `#include`, teclas e velocities (`lokey`…`hivel`), crossfades, `pitch_keycenter`, `pitch_keytrack`, `tune`, `transpose`, `volume`, `amplitude`, `offset`, `end`, loops (também os do ficheiro WAV), round robin (`seq_*`), aleatório (`lorand`, `hirand`), key switches (`sw_*`) e regiões por CC na posição inicial. Até 8 camadas por nota.
  * Fica de fora: os envelopes, filtros, LFOs, pan e efeitos do ficheiro (usam-se os do MONO), as amostras de release (`trigger=release`), os `*sine` / `*silence` e o streaming do disco. O Unison não actua.
  * O knob PHASE chama-se START: em que parte do sample a nota começa (1 ou FREE = o início, 360 = o fim). Quando sai de 0 a meio de uma nota, o sample recomeça. O LFO 4, `Osc Phase` na matriz e a automação mexem no mesmo.
  * Os ficheiros ficam em memória (até 1 GB) quando a onda ou o preset muda, por isso voltar a um não o carrega outra vez; os dos presets são carregados ao abrir o set. O ficheiro escolhido é lido e copiado mesmo com outra onda activa.
  * **Cópia própria**: ao carregar, o MONO guarda uma cópia de todos os ficheiros do instrumento em `~/Library/Application Support/MONO/Samples` (Windows: `%APPDATA%\MONO\Samples`), um `.monosfz` por instrumento. Se os originais mudarem de sítio ou forem apagados, usa a cópia. A cópia fica neste computador, não dentro do set: num outro computador é preciso ter lá os ficheiros. Os `.monosfz` que já não sirvam podem ser apagados à mão.
  * O ficheiro escolhido fica guardado com o set e com cada preset. Um preset gravado antes de escolher um ficheiro não o muda.
* **Sub**: quadrado ou seno uma oitava abaixo do oscilador (`Sub Wave`, botão que alterna SQR / SINE), com o seu próprio nível (`Sub Level`, desligado por defeito).
  Está sempre em fase com o oscilador principal.
* **Modulação à vista** (1.17.0): enquanto uma nota soa, cada knob que a matriz, os LFOs ou os envelopes mexem mostra uma faixa até onde a modulação o pôs (até à 1.21.0 também uma segunda agulha). Mostra a nota mais recente. No CUTOFF contam também ENV, VEL e KEYTRK; no TUNE o envelope de pitch. É só desenho: não escreve nos parâmetros, na automação nem no undo do Live. As curvas e o menu das ondas não a têm.
* **Cores** (1.18.0): cada envelope tem uma cor suave, e os LFOs partilham essas quatro (1.19.4), no separador, no editor ou nas curvas, e no knob que move: enquanto é modulado, uma faixa da cor corre pela borda do disco, do valor do knob até onde a modulação o pôs (1.19.2). Se vários movem o mesmo knob, conta o que tem a quantidade maior. Velocity, Key, Random, Mod Wheel, Pressure e Slide ficam laranja. O device e o plugin têm de ser ambos 1.18.0.
* **Unison** (módulo UNISON): até 7 cópias do osc 1 e outras tantas do osc 2 (a mesma onda e o mesmo nível), 8 vozes no total. A fase de cada cópia é calculada a partir da fase
  do osc 1, por isso segue o glide, o bend e o envelope de pitch sem se soltar. PHASE é o ângulo de cada cópia para a seguinte; BLEND o nível das cópias.
  O nível total é compensado. Com `Off` o som é exactamente o de antes.
  * `Phase Lock`: todas na mesma altura, presas ao osc 1. PHASE muda o timbre (2 saws a 180° = uma oitava acima); com um envelope em `Uni Phase` na mod matrix soa a PWM. Com vozes e fase que se cancelam (2 a 180° num seno, 3 a 120°) o som desaparece ou fica fino.
  * `Detune`: cópias espalhadas até ±DETUNE cents. PHASE é a fase com que começam. Com o PHASE do oscilador a 0 (FREE) continuam de nota para nota.
  * `Drift`: cada cópia vagueia devagar até ±DETUNE cents, como VCOs antigos.
  * `Beat Sync`: cópias a um número fixo de Hz umas das outras: o som repete-se uma vez por RATE, em qualquer nota, preso à posição da música.
  * `Octaves`, `Fifths`, `Harmonics`: razões exactas (oitavas acima e abaixo; quintas e oitavas; harmónicos 2 a 8), presas em fase ao osc 1.
* **Fase** (knob PHASE, parâmetro `Osc Phase`): **0 = FREE**, o oscilador corre livre e cada nota apanha-o onde ele estiver. **1 = 0°, 2 = 1°, … 360 = 359°**: cada nota começa nessa fase.
  (Até à 1.9.0 havia um botão RESET; os presets antigos são convertidos, a automação da fase não: precisa de mais 1.)
  * **Recomeçar com o kick**: sempre que o valor (knob, automação, LFO 4 ou matriz, tudo somado) sai de 0, o oscilador recomeça nesse instante, também a meio de uma nota, com o sub, o unison, o modelo Plaits ou o sample. Enquanto não volta a 0, mudar o valor roda a onda; de volta a 0 a onda continua de onde está, sem salto.
  * Com o LFO 4 em `Sync`: PHASE a 0 e um impulso desenhado em cima de cada kick; a fase é DEPTH × 360 − 1 graus. Para uma fase exacta: PHASE no valor desejado (1 = 0°, 91 = 90°), DEPTH a −100 % e a forma no máximo, caindo a 0 em cima do kick. O recomeço não espera pelo SMOOTH.
  * Os LFOs em `Sync` seguem a posição da música atrasada os mesmos 3 ms das notas do device (parâmetro `Song Delay`, enviado pelo device), para que o recomeço caia em cima do kick depois da compensação de latência do Live.
  Para automatizar a fase nota a nota: no plugin VST3, uma mudança de parâmetro no mesmo bloco de áudio da nota (ou antes) é sempre aplicada antes da nota. No device Max for Live, as notas esperam 3 ms antes de chegar ao plugin, para que a automação enviada pelo Live ao mesmo tempo chegue primeiro (0 ms falhava, e buffers de áudio maiores precisavam de mais de 1 ms); o device declara esse atraso ao Live como latência (Defined Latency, em amostras), por isso a Delay Compensation do Live alinha o MONO com as outras pistas automaticamente.
  0° = passagem por zero a subir.
* **Play Mode** (menu do módulo PLAY): `Legato` (por defeito) e `Retrig` tocam uma nota de cada vez; `Poly` toca acordes.
  * `Retrig`: cada nota recomeça os envelopes e o oscilador, mesmo com teclas sobrepostas, e desliza a partir do pitch que se ouve. Ao largar a última tecla com outras em baixo, volta à anterior sem recomeçar.
  * `Poly`: até `Poly Voices` (2 a 8) notas. Cada tecla acaba a sua nota, com o seu release. Quando faltam vozes, sai primeiro a mais antiga das que já foram largadas, depois a mais antiga. A mesma tecla outra vez substitui a sua nota.
    Cada voz tem os seus envelopes, filtro, drive, oscilador (Plaits e SFZ também), bend, pressão, slide e, com Retrig ou Envelope, LFOs. O nível não é compensado: um acorde soa mais alto do que uma nota. O CPU sobe com as vozes.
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
  desliza a partir do pitch que se ouve, com o bend da nota anterior) e o
  key tracking do filtro, e passa pelo mesmo atraso de 3 ms das notas, por isso fica alinhado com elas.
  No plugin VST3 sozinho, liga "MPE" no menu de contexto do plugin no Live.
* **Monofónico** (`Legato` e `Retrig`): só soa uma nota de cada vez (a última tocada). Ao largar a última tecla começa o release dos três envelopes; com Amp Release a 0 a nota acaba logo (fade de 3 ms para não dar clique).
* **Envelopes** (botão ENV): AMP, FILTER, PITCH e MOD são ADSR, um em cada separador. O MOD tem o seu próprio destino e quantidade no separador (qualquer destino da mod matrix, como HARM, TIMBRE, MORPH e AUX) e é também a origem `Mod Env` da mod matrix, para chegar a mais destinos. Cada voz tem o seu. Por defeito Sustain e Release do amp estão a 0, por isso os sons antigos ficam iguais. O release tem a sua própria curva desde a 1.20.0.
* **Ignore Note Off** (botão 1-SHOT): com ele ligado, largar a tecla não faz nada e é o decay do envelope de amplitude que acaba cada nota (como num bombo). Com Sustain acima de 0, o release começa sozinho no fim do decay. Uma nota nova continua a cortar a anterior; o legato só acontece com teclas sobrepostas. Com o Amp Decay em **inf**, a nota fica a soar até à próxima nota.

`Drive Type`: Tanh, Diode, Tube, Tape, Fuzz, Screamer, Transformer, Hard Clip, Fold, Rectify, Decapitator.
O **Decapitator** é a distorção do device `DRIVE_Decapitator`: passa-alto a 28 Hz, ganho, bias, tanh, passa-alto a 17 Hz e nível. O DRIVE de 0 a 36 dB percorre o DRIVE de 0 a 100 desse device.

## Mod matrix
Módulo MOD MATRIX do device (o último, desde a 1.18.3), aberto pelo botão MOD: seis linhas, cada uma com uma origem, um destino e uma quantidade (−100…+100 %).
Várias linhas podem ir para o mesmo destino: somam-se. Tudo é calculado dentro do plugin, uma vez por sample; o device só envia as definições
quando mudam, por isso a modulação não gasta CPU no Live como a automação. Sem nenhuma linha ligada o som é exactamente o de antes.

| Origem | Valor |
|---|---|
| Amp Env, Filter Env, Pitch Env | 0…1, o envelope da nota |
| Velocity | 0…1 |
| Key | meios-tons acima do G1 / 60 (com glide e bend): Key → Cutoff a 100 % segue o teclado 1:1 |
| Random | −1…1, um valor novo em cada nota |
| Mod Wheel, Pressure, Slide | 0…1: CC 1, aftertouch (de canal ou polifónico) e CC 74; por nota com MPE |
| Mod Env | 0…1, o quarto envelope (ver Envelopes) |

| Destino | O que faz uma origem a 1 com 100 % |
|---|---|
| Pitch | +12 meios-tons |
| Osc 2 Level | +1 de ganho (0 dB), entre silêncio e +6 dB |
| Osc 2 FM, Osc X-Mod, Osc 2 AM | +100 % |
| Osc 2 Tune | +24 meios-tons, só no osc 2 |
| Osc Level, Sub Level | +1 de ganho (0 dB), entre silêncio e +6 dB |
| Cutoff, Cutoff 2 | +5 oitavas |
| Resonance, Filter Drive, Filter Env (e Resonance 2, Flt 2 Drive, Flt 2 Env), Drive | a gama inteira do knob (100 %, 24 dB, 36 dB, 96 st) |
| Drive Tone | +100 |
| Filter Decay, Amp Decay | 16 vezes mais longo (negativo: mais curto); um Amp Decay em **inf** fica em inf |
| Volume | o dobro (+6 dB); −1 = silêncio |
| Uni Phase, Uni Detune, Uni Blend | +180°, +50 cents, +100 % |
| Harmonics, Timbre, Morph, Aux | a gama inteira do knob (só nas ondas Plaits) |
| Wave | a lista toda das ondas (36 passos; 1 % ≈ 0,36 de passo), contada a partir da onda escolhida no menu e parada nas pontas. Cada nota tem a sua: com Random ou Velocity muda de nota para nota, com um envelope muda durante a nota. Os knobs à vista seguem o menu |
| Osc Phase | +360 (somado ao knob: 0 = livre, 1 = 0°; na onda SFZ: onde o sample começa) |
| Glide, Amp / Flt / Pit Attack, Sustain e Release, Pit Decay | o knob do princípio ao fim |
| Filter Key, Filter Vel, Flt 2 Key, Flt 2 Vel | +100 % |
| Mud | +24 dB (negativo: mais corte) |
| Pitch Depth | +48 meios-tons |
| Spread | +100 % |
| Amp / Flt / Pit A Curve, D Curve e R Curve | do meio ao fim do knob |
| Env Time | todos os decays e releases (amp, filter, pitch e mod) 16 vezes mais longos ao mesmo tempo (negativo: mais curtos), até ao máximo de cada knob. Os attacks não mudam, um Amp Decay em **inf** fica em inf e um release a 0 conta como os 3 ms que dura. Desde a 1.21.0 |
| LFO Time | o ciclo dos 8 LFOs 16 vezes mais longo ao mesmo tempo, ou seja, mais lento (negativo: mais curto e mais rápido). +25 % = o dobro, −25 % = metade. Vale nos três modos; Delay, Rise e Smooth não mudam. Em Sync cada nota começa onde um LFO dessa duração estaria na música, a partir daí muda só a velocidade, sem saltos, e quando volta a 0 o LFO desliza para o seu lugar na música. Desde a 1.23.0 |

Os LFOs não são origens da matriz: têm um painel e destinos próprios (ver LFOs).

## LFOs
Oito LFOs, um em cada separador do painel LFO (botão LFO). Tudo corre dentro do plugin.
* **Desenhar**: a forma tem até 32 pontos. Clicar junta um ponto e arrastar move-o, shift-clique apaga, alt-arrastar (option no Mac) uma linha dobra-a. SNAP prende os pontos à grelha; GRID escolhe as divisões (4 … 32).
* **SHAPES**: 27 ritmos para um ciclo de um compasso (4 on the Floor, Offbeats, 8ths, 16ths, Tresillo, claves, Gallop, Acid, Pump, Gate, Trance Gate, Wobble, Stairs…) e 7 formas simples (Sine, Triangle, Saw, Square, Swell, Pluck). Só mudam a forma, não o RATE nem as quantidades.
* **RATE**: 8 Bars … 1/32 (com D e T) ou 0,1 … 10 Hz.
* **MODE**: `Sync` prende a fase à posição da música (o ciclo de 1 Bar começa sempre no início do compasso); com o transporte parado corre livre. `Retrig` recomeça em cada nota nova (as legato não). `Envelope` toca uma vez por nota e fica no último ponto.
* **◀ ▶** rodam a forma, uma divisão da grelha (GRID) de cada vez; o que sai de um lado entra do outro, e uma volta inteira devolve exactamente a forma desenhada. Se a forma rodada precisasse de mais de 32 pontos, esse passo não a muda. (Substituem o PHASE que os LFOs tinham até à 1.8.0.)
* **DEPTH**: a quantidade do LFO. **DELAY** e **RISE** (ms, por nota) atrasam a entrada e fazem-na crescer. **SMOOTH** (ms) arredonda os saltos. **BIPOLAR**: desligado, a forma vai de 0 até à quantidade; ligado, metade para baixo e metade para cima.
* **Cada LFO tem o seu destino fixo**:

| LFO | Destino | Quantidade |
|---|---|---|
| 1 | Level do oscilador | ±100 % |
| 2, 3, 5 | Harm, Timbre, Aux (só nas ondas Plaits) | ±100 % |
| 4 | Morph nas ondas Plaits, fase nas outras (100 % = 360°), START na onda SFZ | ±100 % |
| 6 | Cutoff do filtro 1 | ±96 st |
| 7 | Resonance do filtro 1 | ±100 % |
| 8 | Env do filtro 1 (quanto o envelope abre o cutoff) | ±96 st |

* Com `Sync`, uma forma em degraus (Stairs, Random Steps) no LFO 4 dá a cada passo a sua fase; a nota começa na fase do knob PHASE mais a do LFO, e quando a soma sai de 0 o oscilador recomeça.
* As quantidades e as definições são parâmetros do Live (automatizáveis). As formas ficam guardadas com o set e com os presets.

O Vel Sens só conta no começo de cada nota, por isso não é um destino.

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
| | O1 Harmonics, Timbre, Morph, Aux | 0 … 100 % | controlos das ondas Plaits |
| | Sub Wave | Square / Sine | uma oitava abaixo do oscilador; por defeito Sine |
| | Ignore Note Off | on/off | botão 1-SHOT; on = o decay do amp acaba as notas (no plugin: `Ignore Off`, o último parâmetro) |
| | Osc Phase | 0 … 360 | 0 = corre livre (por defeito); 1 = 0°, 2 = 1°, … 360 = 359° |
| | Glide | 0 … 2000 **ms** | só nas notas sobrepostas; em todas com `Glide Mode` em Always |
| | Tune | ±12 st | semitons; as casas decimais são cents (7,25 = 7 semitons e 25 cents) |
| | Velocity Sens | 0 … 100 % | |
| Osc 2 | O2 Level | −60 … +6 dB | −60 = desligado (por defeito) |
| | O2 Semi | ±12 st | acima ou abaixo do osc 1 |
| | O2 Cents | ±100 ct | |
| | O2 FM, O2 X-Mod, O2 AM | 0 … 100 % | osc 1 → frequência do osc 2; osc 2 → frequência do osc 1; osc 1 → nível do osc 2 |
| | O2 Sync | on/off | hard sync ao osc 1 |
| Amp Env | Amp Attack | 0 … 2000 **ms** | knob com curva: mais resolução nos tempos curtos |
| | Amp Decay | 1 … 10000 **ms** | por defeito 2000 ms; no máximo (10 s) mostra **inf**: o envelope não desce e a nota fica a soar como um sustain, até largar a tecla |
| | Amp Sustain, Release | 0 … 100 %, 0 … 10000 **ms** | por defeito 0 e 0 |
| | Amp Attack / Decay / Release Curve | −100 … +100 % | ver "Curvas" |
| Filtro | Filter Mode | Off (o primeiro desde a 1.9.0), Moog 12, Moog 24, TB-303, TB-303 JC, Juno-60 12, Juno-60 24, Juno-106, SH-101, MS-20, cada um em LP, BP e HP (27 no total: primeiro os LP, depois os BP, depois os HP), e mais 13 desde a 1.8.0: Flanger + e -, Phaser 4 e 8, Comb + e -, Vowel Low e High, Notch, Peak, Ring Mod, Bitcrush e Disperser (40 no total) | ver "Filtros"; por defeito Moog 12 LP |
| | Cutoff | 0 … 100 % do knob | exponencial, com a gama do painel do sintetizador original de cada filtro (ver "Knob do cutoff"); por defeito 25 % (112 Hz no Moog 12). Só conta com `Cutoff Hz` em Off |
| | Cutoff Hz | Off, 5 Hz … 20 kHz | o cutoff em Hz, igual em todos os filtros. É o que o knob CUTOFF do device usa desde a 1.0.8, para a automação do Live mostrar Hz |
| | Resonance | 0 … 100 % | por defeito 50 % |
| | Drive | 0 … 36 dB | tanh; 0 dB = desligado |
| | Drive Position | Pre Filter / Post Filter | por defeito Post Filter |
| | Filter Key Track | 0 … 100 % | 100 % = o cutoff segue a nota (referência G1) |
| | Filter Env Amount | 0 … 96 st | quanto o envelope abre o cutoff acima do valor do knob (por defeito 48 st = 4 oitavas); com o cutoff no máximo não há nada para abrir |
| Filtro 2 | F2 Mode, Cutoff, Resonance, Drive, Env, Vel, Key | como no filtro 1 (Cutoff 20 Hz … 20 kHz) | por defeito Off; usa o mesmo envelope |
| | Filt Route | Serial / Parallel | em série o filtro 1 entra no 2; em paralelo somam-se. Um filtro em Off não muda nada |
| Escala | Scale Key, F1 Scale, F2 Scale | C … B; Snap Off e 59 escalas | por defeito Snap Off; ver "Escala no cutoff" |
| Filter Env | Filter Attack / Decay | 0 … 2000 / 1 … 10000 **ms** | |
| | Filter Sustain, Release | 0 … 100 %, 0 … 10000 **ms** | por defeito 0 e 200 ms; o release só se ouve com Amp Release acima de 3 ms |
| | Filter Attack / Decay / Release Curve | ±100 % | |
| Pitch Env | Pitch Attack / Decay | 0 … 2000 / 1 … 5000 **ms** | |
| | Pitch Sustain, Release | 0 … 100 %, 0 … 5000 **ms** | por defeito 0 e 60 ms |
| | Pitch Attack / Decay / Release Curve | ±100 % | |
| | Pitch Env Depth | ±48 **semitons** | por defeito 0 (desligado) |
| Mod Env | Mod Attack / Decay / Sustain / Release | 0 … 2000 / 1 … 10000 **ms** / 0 … 100 % / 0 … 10000 **ms** | |
| | Mod A / D / R Curve | ±100 % | |
| | Mod Env Dst, Mod Env Amt | destino, ±100 % | por defeito Off e 50 % |
| Saída | Output | −24 … +12 dB | |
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
| Mod matrix | Mod1 … Mod6 Src, Dst, Amt | origem, destino, ±100 % | por defeito Off |
| LFO 1 … 8 (`L1` … `L8`) | Rate, Mode, Rise, Delay, Smooth, Bipolar | ver LFOs | por defeito 1 Bar, Sync, tudo o resto a 0 |
| | L1 Level, L2 Harm, L3 Timbre, L4 Morph / fase, L5 Aux (O1) | ±100 % | por defeito 0 |
| | L6 F1 Cutoff, L7 F1 Reso, L8 F1 Env | ±96 st, ±100 %, ±96 st | por defeito 0 |
| | P01 … P32 | número inteiro | os pontos da forma: 0 = sem ponto, senão 1 + x·2121 + y·21 + curva + 10 (x em 1/768 do ciclo, y em %, curva −10 … 10) |
| SFZ | SFZ 000 … SFZ 119 | número inteiro | o caminho do ficheiro em UTF-8, dois bytes em cada (escondidos) |
| | Preset Write, Preset Load | 0 … 66, 0 … 64 | os presets do device dentro do plugin (escondidos, sempre 0) |
| | SFZ State | só de leitura | como correu o carregamento: 0 nada, 1 a carregar, 2 não encontrado, 3 sem samples, senão 10 + samples do ficheiro + 1000 · lidos + 1000000 se há cópia |
| Presets (plugin) | Save Slot | 1 … 32 | slot onde o Save Preset grava (não faz parte dos presets) |
| | Save Preset | botão | guarda o som actual no Save Slot |

### Curvas
Os envelopes sobem de 0 a 1 no attack, descem até ao sustain no decay e daí a 0 no release, ao largar a tecla. Cada uma das três partes tem a sua curva; até à 1.19 o release usava a do decay.
* **0 %**: linear.
* **positivo**: arranque rápido e fim lento (exponencial). No decay e no release, cai depressa e deixa uma cauda.
* **negativo**: arranque lento e fim rápido. No decay e no release, "segura" o corpo e corta no fim (punch).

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

**Outros tipos** (desde a 1.8.0, nos dois filtros, escritos para o MONO). Usam os mesmos knobs: o DRIVE satura a entrada, e o envelope, o key tracking, a matriz e os LFOs 6, 7 e 8 (filtro 1) funcionam como nos outros.

| Tipo | CUTOFF | RES |
|---|---|---|
| Flanger + / - | a frequência do primeiro pico (+) ou do primeiro corte (-), ou seja, o atraso | feedback |
| Phaser 4 / 8 | o centro dos cortes (2 ou 4) | feedback |
| Comb + / - | a nota em que ressoa; com `Key` a 100 % segue as teclas. O - só tem harmónicos ímpares | quanto tempo ressoa |
| Vowel Low / High | a vogal: U, O, A, E, I, de 80 Hz a 5 kHz, com transição contínua. Voz de baixo ou de soprano | de uma sugestão a uma vogal nítida |
| Notch | a frequência cortada | mais estreito |
| Peak | a frequência reforçada | de +6 a +30 dB, e mais estreito |
| Ring Mod | a frequência do seno que multiplica o som (nos graves é um tremolo) | de som com bandas laterais até só as bandas laterais |
| Bitcrush | metade da nova taxa de amostragem | de 14 até 2 bits |
| Disperser | onde os graves e os agudos se separam no tempo (16 all pass): o ataque fica um "piu" e o espectro não muda | mais concentrado e mais longo |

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

### Escala no cutoff
Desde a 1.22.0 o cutoff pode saltar só para as notas de uma escala. No device, um clique na palavra **CUTOFF** por baixo do knob, ou no valor por cima dela, abre um menu: `Snap Off`, a tonalidade (uma para os dois filtros) e a escala (uma para cada filtro). O botão direito em cima do knob continua a ser do Live (automação, MIDI mapping).
* O salto é feito no plugin depois de tudo o que mexe no cutoff (knob, automação, ENV, VEL, KEYTRK, LFOs, mod matrix), por isso LFOs e envelopes andam em degraus da escala. De uma nota para a outra passa cerca de 1 ms, para não haver cliques.
* Com uma escala, o texto por baixo do knob mostra a nota (oitavas como no Live, C3 = 60) em vez de Hz. A faixa da modulação também salta.
* O que afina é a frequência de corte, com Lá = 440 Hz: ouve-se como nota com RES alto. Com RES a 90 % o pico fica a menos de 0,4 semitons da nota em quase todos os filtros; os dois TB-303 desviam-se mais, sobretudo nos graves.
* No plugin são os parâmetros `Scale Key`, `F1 Scale` e `F2 Scale`. Fazem parte dos presets. A tabela está em `plugins/MONO/MonoScales.hpp`.

* **Modes**: Chromatic, Major, Dorian, Phrygian, Lydian, Mixolydian, Minor, Locrian, Harmonic Minor, Harmonic Major
* **Jazz**: Melodic Minor, Dorian b2, Lydian Augmented, Lydian Dominant, Mixolydian b6, Half Diminished, Altered, Phrygian Dominant, Dorian #4, Lydian #2, Bebop Major, Bebop Dominant, Bebop Dorian, Bebop Minor, Dim Half-Whole, Dim Whole-Half, Whole Tone, Augmented, Tritone
* **Blues + pentatonic**: Minor Blues, Major Blues, Minor Pentatonic, Major Pentatonic, Dominant Penta, Suspended Penta
* **World**: Double Harmonic, Hungarian Minor, Neapolitan Minor, Neapolitan Major, Persian, Enigmatic, Prometheus, Hirajoshi, In Sen, Iwato, Yo, Pelog
* **Chords**: Major Triad, Minor Triad, Major 7, Dominant 7, Minor 7, Minor 7 b5, Diminished 7, Major 9, Minor 9, Dominant 7 #9, Fifths, Octaves

## Presets: 32 slots e Program Change
O MONO tem **32 slots de preset guardados dentro dele** (no device e no plugin). Todos começam com o som por defeito;
guarda o som actual em qualquer slot. Um **Program Change MIDI 0–31 chama o slot 1–32**, por isso um sequenciador
(ou o Pgm de um clip) pode mudar de som. Program Changes acima de 31 são ignorados.

* **Device Max for Live**: módulo **PRESET**, o último, depois do OUT. Em baixo tem os botões amarelos **ENV**, **MOD** e **LFO** (mais vivos com o painel aberto), que abrem e fecham esses painéis à direita.
  * o menu de cima lista os 32 presets (`01 Init` … `32 Init`); escolher um carrega-o; as setas **◀ ▶** por baixo carregam o anterior e o seguinte;
  * **NAME**: o nome com que o próximo SAVE grava (mostra o nome do preset carregado);
  * **SAVE TO**: escolher um preset nesse menu guarda lá o som actual, com o nome do campo NAME. Se não escreveste um nome novo, guardar no mesmo preset mantém o nome, e guardar noutro (ou num que ainda se chame Init) dá-lhe um feito da onda e do filtro (`TB-303 Saw - TB-303 LP`; na onda SFZ, o nome do ficheiro);
  * uma linha de estado confirma cada LOADED / SAVED durante um momento.

  Um Program Change carrega o preset e mostra-o no menu. O som muda logo, antes da nota (que espera os 3 ms do Note
  Delay), por isso dá para usar um Program Change por nota, como parameter locks. Desde a 1.13.0 o plugin guarda uma cópia
  dos presets do device: um Program Change é um único valor (`Preset Load`) em vez de umas centenas. Os knobs, o nome e as
  curvas só acompanham quando não chega nenhum Program Change durante 0,3 s; o número no menu acompanha sempre.
  A cópia é escrita (`Preset Write`) quando o set abre, quando o áudio arranca e depois de cada SAVE; nesses momentos
  (até uns 5 s com os 32 presets usados, meio segundo depois de um SAVE) mexer num knob só se ouve no fim.
  O device e o plugin têm de ser os dois da 1.13.0 ou mais recentes. Os presets ficam guardados com o Live Set (e nos presets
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
* `plugins/MONO/MonoFx.hpp`: flanger, phaser, comb, vogais e os outros filtros que não são modelos de um sintetizador.
* `plugins/MONO/MonoDSP.hpp`: todo o áudio (oscilador, envelopes, filtros, drive, voices). Não depende do DPF.
* `plugins/MONO/MonoSfz.hpp`, `MonoSfz.cpp`: a onda SFZ: ler o ficheiro e os samples, a cópia própria, tocar as regiões. `plugins/MONO/miniaudio`: descodificadores de áudio (miniaudio, stb_vorbis).
* `plugins/MONO/MonoPlugin.cpp`: invólucro DPF (parâmetros, MIDI e programas).
* `plugins/MONO/MonoPresets.hpp`: os 32 slots de preset (guardar, chamar, gravar no estado do plugin).
* `tools/patch_dpf.py`: pequeno patch ao DPF que dá curva logarítmica/exponencial aos knobs (o DPF não o faz em VST3) e liga o Program Change MIDI aos programas no VST3.
* `tools/render_test.cpp`: renderização offline para testes (inclui verificação de aliasing e da fase de arranque).
* `tools/host_test.py`: toca o plugin compilado num host VST3 a sério: escrever e chamar presets não pode deixar os knobs sem efeito.
* `tools/sfz_test.cpp`: testes da onda SFZ (afinação, camadas, loops, key switches, a cópia própria, ficheiros estragados).
* `THIRD_PARTY_NOTICES.md`: licenças do código de terceiros.

O VST3 passou os 47 testes do validador oficial da Steinberg (Linux).

## Knob do cutoff

Desde a 1.0.8 o knob CUTOFF do device vai de 5 Hz a 20 kHz em todos os filtros, e a automação do Live mostra Hz (`Cutoff Hz`). As gamas abaixo são as do
parâmetro `Cutoff` do plugin, que o device usava até à 1.0.7.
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

## POLY: o device polifónico

`m4l/POLY.amxd` é um instrumento Max for Live à parte, feito a partir do MONO: o mesmo painel, até 8 vozes, e **faz o som sozinho**, em gen~. Não precisa do VST3 nem de mais nenhum ficheiro.

* **Osciladores**: só as doze ondas clássicas, com sub, OSC 2 (FM, X-MOD, AM, sync) e Unison como no MONO. Não tem Plaits nem SFZ.
* **Filtros**: dois iguais (o segundo desde a 1.6.0), nos separadores FILTER 1 e FILTER 2, em série ou em paralelo (caixa em baixo), em vez dos filtros do MONO. O segundo vem em `None`, e assim em série não faz nada nem gasta CPU; em paralelo, `None` é o som sem filtro. Os dois usam o mesmo envelope, cada um com o seu ENV. FM: o osc 2 mexe no cutoff. Um menu escolhe o modelo e o modo, LP, BP ou HP (por exemplo `Juno LP`):
  * `Para` (por defeito): do tipo Korg35, LP de 36 dB/oitava, HP de 24.
  * `Juno`, `Jupiter-8`, `Prophet-5`, `Minimoog` (1.1.0): os filtros analógicos do [Pulp](https://github.com/Generous-Corp/pulp/blob/main/docs/guides/analog-vcf.md), de 24 dB/oitava, com as curvas de ressonância, nível e saturação medidas nesses sintetizadores. O CUTOFF continua em Hz.
  * Os esquisitos (1.3.0), por voz como os outros:
    * `Comb`, `Comb Odd`: um atraso afinado pelo CUTOFF, com todos os harmónicos ou só os ímpares. RES: quanto tempo ressoa. Com KEYTRK a 100 % segue a nota.
    * `Phaser 4`, `Phaser 8` (andares) e `Flanger`, `Flanger Neg`: o CUTOFF é o centro e RES o feedback. Movem-se devagar sozinhos (0,31 e 0,19 Hz), e a faixa do CUTOFF mostra-o.
    * `Distressor`: um passa-baixo no CUTOFF e, depois do envelope AMP, um compressor duro com distorção, no espírito do aparelho (não é uma emulação medida). RES: quanto aperta.
    * `Vowel`: o CUTOFF vai de U a I, passando por O, A e E; RES estreita os formantes.
  * `None` (1.4.0): sem filtro. O menu está por tipo: `None`, todos os LP, os BP, os HP e os esquisitos. O número antes do P é o dos pólos (6 dB/oitava cada um; um BP de 4 tem 12 dB de cada lado). Entre versões do POLY os sets e presets guardados não são convertidos.
* **SAT** (1.7.0, um por filtro): até 24 dB a mais para dentro do filtro, com o volume compensado. No Para e nos analógicos satura o próprio circuito do filtro, com a ressonância; nos esquisitos, o som que lá entra. Destinos `Flt1 Sat` e `Flt2 Sat`.
* **HP** (1.5.0, knob no módulo FILTER, comum aos dois filtros): um passa-alto simples de 6 dB/oitava, como o do Juno, no fim de cada voz, para tirar graves. De 20 Hz (desligado) a 2 kHz. Destino `HP Freq` na matriz e nos LFOs.
* **Mod Matrix**: desde a 1.4.0 também chega às profundidades da modulação: `LFO 1 Depth` a `LFO 8 Depth`, `Mod 1 Amt` a `Mod 6 Amt` (as linhas da própria matriz) e `Mod Env Amt`. Somam-se ao valor do controlo, entre -100 e 100 %. As quantidades (matriz, LFOs e Mod Env) são na unidade do destino e a caixa mostra-a (1.7.4): `st` no Pitch, Osc 2 Tune, cutoffs, HP Freq, envelopes dos filtros e Pitch Depth; `dB` no Drive e Mud; `deg` nas fases; `ct` no Uni Detune; `wav` (ondas do menu) no Wave; `%` nos outros. Vão até ±100.
* **LFOs** (1.1.0; painel com dois terços da largura desde a 1.3.0; na 1.3.1 as setas ao lado do menu das formas passam à anterior e à seguinte, o menu mostra o nome da forma, e `«` `»` rodam-na): o menu TO de cada LFO escolhe o que ele move, com os mesmos destinos e a mesma escala da Mod Matrix. Por defeito: 1 Cutoff, 2 Resonance, 3 Osc 2 FM, 4 Osc 2 X-Mod, 5 Filter FM, 6 Pitch, 7 Osc Level, 8 Filter Env.
* **Resto**: DRIVE, TONE, MUD, os quatro envelopes, os desenhos dos LFOs, a Mod Matrix, os 32 presets com Program Change e o MPE vêm do MONO. As faixas coloridas à volta dos knobs mostram, como no MONO, onde a modulação os tem: a cor é a do LFO ou do envelope mais forte (laranja para o resto), e com várias notas mostra-se a mais nova.
* **CPU**: cada voz corre a 4x a taxa do projecto; as vozes paradas desligam-se. `POLY VOICES` (módulo PLAY) limita quantas tocam.

O número de versão está em `m4l/poly_spec.py`. Gerar e testar (precisa de `python3` e de um compilador C++):

```
python3 m4l/make_poly.py m4l/POLY.amxd
python3 tools/poly_test.py              # a voz: ondas, filtro, drive, envelopes, LFOs, matriz
python3 tools/check_poly.py demo.wav    # o device inteiro em simulação, com um WAV de exemplo
```

* `m4l/poly_voice.genexpr`: o som de uma voz. `m4l/poly_spec.py`: o que a voz e o painel têm de ter em comum. `m4l/make_poly.py`: gera o device.
* `tools/genexpr.py`: traduz o código gen~ para C++, para os testes correrem sem o Max.

## Licença
O MONO é distribuído sob a **AGPL-3.0** (ver `LICENSE`), porque o filtro TB-303 JC e o oscilador SH-101 vêm de código AGPL-3.0. Os ficheiros com código GPL-3.0 (filtros SH-101 e Juno-106, em `MonoDSP.hpp`) mantêm a GPL-3.0-only (texto em `LICENSE-GPL-3.0`) e são combinados com o código AGPL ao abrigo da secção 13 da GPL-3.0. Na prática: quem distribuir o MONO, ou o oferecer a utilizadores através de uma rede, tem de disponibilizar o código fonte.
O código de terceiros com licenças permissivas (ISC, MIT) mantém os avisos em `THIRD_PARTY_NOTICES.md`.
