---
Disciplina: "[[TI0148_Sistemas_Embarcados]]"
Data: "2026-11-28"
Tipo: Pesquisa
---

# Pesquisa: o modelo 3D da caixa segue as boas práticas documentadas?

**Contexto:** o Marcos pediu para revisar a caixa do nó contra as boas práticas e as recomendações de usabilidade publicadas pela comunidade e por empresas. A caixa está em `docs/02-planejamento/caixa_no/` (gerador `caixa_no.py`).

**Alcance:** 7 buscas na web e leitura de 3 páginas (guia FDM da Hubs, guia de caixas da Hubs, artigo de insertos da CNC Kitchen). Os valores vêm em sua maioria de **guias de fabricantes e de blogs**, não de testes controlados; por isso a própria literatura manda imprimir peças de teste antes da caixa inteira (a pasta tem três). O que não confirmei está na seção 4.

## 1. Resultado da auditoria

Método: cada regra foi comparada com o modelo. Para pontes e overhangs, escrevi o `verifica_impressao.py`, que fatia a peça em camadas de 0,2 mm na posição de impressão (como o fatiador) e mede o vão sem apoio de cada região. Testei o verificador com o projeto antigo: ele achou os problemas conhecidos.

| Regra documentada | Fonte | Antes | Agora |
|---|---|---|---|
| Overhang até ~45° sem suporte | Hubs, Protolabs, Prusa | sem verificação | **0 regiões fora do limite** nas 3 peças |
| Ponte (vão sem apoio) de até ~5 mm | Hubs (guia FDM) | **3 violações:** teto da abertura do USB (~12 mm) e 2 bolsos de ímã na face de fora (~9,5 mm) | **corrigido:** teto com telhado de 45°; bolsos abrem para dentro, com pele de 0,6 mm |
| Chanfro de 45° (ou raio) em todas as arestas que tocam a mesa (elephant foot) | Hubs (guia FDM) | não tinha | **0,6 mm** na base, na tampa e na aba do cabo |
| Cantos com raio; raio externo = raio interno + parede | Stratasys, Hubs | cantos vivos | raio externo 3 mm, interno 1 mm |
| Parede mínima 0,8 mm (impressão) e 2 mm (caixa) | Protolabs, Hubs | 2,0 mm nas paredes; aba de 1,2 mm | mantido; **traço do texto tem ~1,3 mm** (>= 0,8) |
| Pinos finos (< 5 mm) são fracos | Hubs (guia FDM) | pilares do sensor de 3,5 mm e do apoio de 3 mm | pilares do sensor **presos às paredes** (viram nervuras); apoios da tampa em 4,5 mm (**parcial**: ainda < 5 mm) |
| Parede ao redor do furo do parafuso >= 1 diâmetro do furo | Hubs (caixas) | 1,4 mm de parede ao redor do inserto | **2,4 mm** (**parcial**: pela regra seriam 4,2 mm, que não cabe na caixa) |
| Furo passante = parafuso + 0,25 mm | Hubs (caixas) | 3,4 mm para M3 (+0,4) | mantido |
| Inserto M3: furo 4,0 a 4,4 mm (testar), fundo = inserto + ~1 mm | CNC Kitchen | 4,2 mm de furo, 7 mm de fundo (inserto de 5,7 mm) | mantido; **novo teste `teste_inserto.stl`** (5 furos de 4,0 a 4,4) |
| Folga de 0,5 mm ao redor dos componentes internos | Hubs (caixas) | não verificado | **verificação automática**: mínimo de 0,5 mm (placa e sensor ficam exatamente em 0,5) |
| Folga de 2 mm (1 mm por lado) para plugues e portas | Hubs (caixas) | abertura de 14,0 mm (0,83 mm por lado) | **14,5 mm** (1,07 mm por lado) |
| Folga de 0,2 a 0,3 mm entre tampa e corpo em PETG | Qidi (blog), Formlabs | 0,3 mm | mantido (ajustar pelo teste) |
| Texto gravado: profundidade ~0,5 mm, traço >= 2 larguras de bico, fonte sans bold, de preferência na face da mesa | Xometry e outros guias de fabricantes | 0,6 mm, DejaVu Sans Bold, na face da mesa | mantido |
| Inserto roscado para abrir e fechar várias vezes | Hubs, CNC Kitchen | já usava | mantido |
| Imprimir peças de teste antes da caixa inteira | CNC Kitchen, guias de caixas | `teste_sensor` e `teste_usb` | + `teste_inserto` |

## 2. O que mudou por causa da revisão
- **Bolsos dos ímãs para dentro.** A pele de 0,6 mm entre o ímã e a máquina é uma troca: o ímã perde um pouco de força, mas a face de fora fica lisa (mais fácil de limpar) e a impressão não precisa de ponte.
- **Abertura do USB com "telhado" de 45°.** A abertura passou a medir 14,5 × 14,0 mm no total (retângulo mais o telhado). A Prusa recomenda um chanfro no lugar de um overhang íngreme, e o telhado aplica isso ao teto da abertura.
- **Fixação por velcro (paliativa):** em vez de um rebaixo para a tira (que exigiria uma ponte de 30 × 20 mm na primeira camada, pois a face de fora fica na mesa), gravei **4 cantos em L** de 0,4 mm de profundidade para alinhar a tira de 30 × 20 mm. Escolha minha, não de uma fonte.
- **Lateralidade da placa** (corrigida mais cedo no dia por uma foto): documentada em `ESPELHAR_Y`.

## 3. Usabilidade (o que o modelo oferece e o que falta)

Não encontrei normas com números para a usabilidade de caixas de eletrônica; abaixo estão práticas gerais, marcadas como tal.

| Aspecto | Situação |
|---|---|
| Acesso ao USB-C para energia e gravação, sem abrir | **Sim** (abertura lateral) |
| Alívio de tração do cabo USB | **Sim** (aba com 2 fendas para abraçadeira) |
| Identificação do nó | **Sim** (N01 e N02 gravados) |
| Montagem sem erro (poka-yoke) | **Sim**: os 3 parafusos em posições assimétricas só deixam a tampa entrar de um jeito |
| Um único tipo de fixador | **Sim**: M3 × 6 mm |
| Cantos arredondados (segurança e manuseio) | **Sim** |
| Limpeza: sem reentrâncias na face de fora | Melhorou (bolsos dos ímãs passaram para dentro). Restam os 3 rebaixos de parafuso. |
| **Feedback de estado (LED visível por fora)** | **Falta, e hoje o firmware não acende nenhum LED.** A ESP tem um LED RGB WS2812 (GPIO8), um LED de status (GPIO15, nem toda placa tem) e um LED verde de carga de bateria (sem GPIO). Pela foto da placa do Marcos, o RGB fica perto da borda longa do lado dos pinos de baixo (GPIO0 a GPIO7), a ~10 mm da ponta do USB-C. A tampa fica contra a máquina (ímã e velcro), então uma janela nela não seria vista. O Marcos confirmou na placa: o LED **forte** (RGB) fica à esquerda do CI central com o USB-C para cima; os dois fracos ficam um de cada lado do USB-C, e o da direita pisca em verde quando o cabo é ligado (é o LED de carga da bateria, que pisca sem bateria, o que é normal). A saída viável é um **furo de 3,5 mm na parede da ponta da caixa**, a 8,4 mm do LED, **já incluído no modelo** (`LED_JANELA`), com a linha de visada conferida. A posição do LED tem ±1,5 mm de incerteza (vem da foto). Só mostra algo depois que o firmware usar o LED. GPIO8 e GPIO15 são pinos de boot do ESP32-C6, e o firmware os evita de propósito. |
| Acesso a botões BOOT e RESET da ESP | Só abrindo a tampa (3 parafusos). A gravação por USB normalmente dispensa os botões. |
| Proteção contra suor, poeira e produtos de limpeza | **Sem classe IP.** A abertura do USB é larga. Não encontrei regra aplicável; a fonte da PCBWay (guia de caixas com classes IP) não foi lida. |
| Cabo do sensor | O cabo atual tem ~10 cm; o trajeto na caixa é de ~5 a 6 cm. A sobra precisa ser encurtada ou enrolada na faixa lateral. |

## 4. Não verificado
- **Valores numéricos para furos de LED, botões, ventilação e alívio de tração:** as páginas lidas não trazem.
- **Espessura mínima de parede ao redor do inserto M3 e diâmetro externo recomendado do pilar:** estão no pôster em imagem da CNC Kitchen, que não consegui ler. A regra da Hubs (parede >= diâmetro do furo) é para parafusos autoatarraxantes.
- **Altura e profundidade mínimas de texto:** as fontes divergem (0,3 a 1,0 mm); usei 0,6 mm e o traço de 1,3 mm.
- **Orientação e resistência das camadas** (peça mais fraca ao longo das camadas): as fontes só dizem que existe; não calculei carga.
- **Material:** não testei o PETG real; as folgas devem ser ajustadas com as peças de teste.
- **Sensibilidade do HC-SR04 à proximidade da parede da caixa** (reflexões na borda do furo): não pesquisei.
- **Classe IP** e normas de usabilidade de produtos (ISO 9241 e similares): não li.

## Fontes
- [Hubs: considerações de projeto para impressão 3D](https://www.hubs.com/knowledge-base/key-design-considerations-3d-printing/) e [guia de projeto FDM](https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/)
- [Hubs: guia de caixas impressas em 3D](https://hubs.com/knowledge-base/enclosure-design-3d-printing-extensive-guide)
- [Protolabs: 7 erros ao projetar peças impressas em 3D](https://protolabs.com/resources/design-tips/7-mistakes-to-avoid-when-designing-3d-printed-parts)
- [Prusa: modelando com a impressão 3D em mente](https://help.prusa3d.com/en/article/modeling-with-3d-printing-in-mind_164135/)
- [Stratasys: guia de projeto FDM](https://www.stratasys.com/siteassets/sdm/content---website-storage/design-guides/dg_sdm_fdm_0725a.pdf)
- [CNC Kitchen: dicas para insertos roscados](https://cnckitchen.com/blog/tipps-amp-tricks-fr-gewindeeinstze-im-3d-druck-3awey?format=amp)
- [Xometry: guia de texto impresso em 3D](https://www.xometry.com/resources/3d-printing/ultimate-guide-to-3d-printed-text/)
- [Formlabs: encaixes snap-fit para caixas](https://formlabs.com/blog/designing-3d-printed-snap-fit-enclosures)
- [Qidi: folga em encaixes impressos](https://us.qidi3d.com/blogs/print-lab/3d-printed-snap-fit-joints-clearance-guide)
- [All About Circuits: seis passos para caixas eletrônicas impressas](https://www.allaboutcircuits.com/industry-articles/six-steps-for-designing-a-custom-3d-printed-electronics-enclosure/)
