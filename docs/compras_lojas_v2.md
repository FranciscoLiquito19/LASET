# Ponto 10, segunda volta: Mouser, DigiKey e Farnell

Para o avaliador, com as decisões finais do Francisco. Resumo e lista do que falta em `docs/passagem_pcb_v2.md`, secção 5, ponto 10.

Com as trocas propostas, a DigiKey cobre tudo, exceto o **U3** e o **U7**. A R11/R12 (10 Ω) chega lá a 21/12/2026. A Mouser e a Farnell não abriram à leitura automática e ficam todas por confirmar à mão.

Os valores da DigiKey são de 16/12/2026 e vêm de um resumo automático das páginas de produto.

**Ficheiros novos:**
- [lojas.csv](../hardware/bom/lojas.csv): 81 originais, 43 propostas, 3 embalagens diferentes e 7 reservas.
- [carregar_mouser.csv](../hardware/bom/carregar_mouser.csv), [carregar_digikey.csv](../hardware/bom/carregar_digikey.csv) e [carregar_farnell.csv](../hardware/bom/carregar_farnell.csv).

## 1. Stock das 81 referências originais

| Loja | Com stock | Sem stock | Por confirmar | Total |
|---|---|---|---|---|
| DigiKey | 37 | 12 | 32 | 81 |
| Mouser | 0 | 0 | 81 (8 com indicação em cache) | 81 |
| Farnell | 0 | 0 | 81 (5 com indicação em cache) | 81 |

- **Sem stock na DigiKey:** U3, U7, U14, C7, C14, C15, C25/C43, C28 e outros de 1 µF, C60 e outros de 10 µF, C107/C108, D7/D8 e D9/D10.
- **Os 32 por confirmar na DigiKey:** 25 são de marcas que não encontrei lá (21 resistências UNI-ROYAL, 3 condensadores Fenghua e o J2). Nos outros 7 não encontrei a página: C1/C2, C4, C5, C9, D2, R3 e Y3.

## 2. Problemas novos, do mais grave para o menos grave

1. **U3 (STM32H563VIT6):** não vi stock em nenhuma loja. A VIT6TR e a VGT6 também estão a zero na DigiKey, sem data. A JLCPCB tem 1894 un. da VGT6.
2. **U7 (ADM2582EBRWZ):** zero na DigiKey, em tubo e em fita, até fevereiro de 2027. A Mouser e a Farnell mostram algum stock em cache. A LCSC tem 7991 un.
3. **U14 (ADUM6401ARWZ):** zero; a DigiKey espera 37 un. a 28/12/2026. A CRWZ tem 1171 un.
4. **D7/D8 e D9/D10:** as originais só voltam à DigiKey no fim de 2027. Há versões equivalentes com stock.
5. **Y3 (cristal NDK de 7 pF, MU00746):** não o encontrei em nenhuma das três lojas.
6. **Condensadores Samsung** (C7, C15, C25/C43, 1 µF e C107/C108): zero até 24/05/2027. O de 10 µF 1206 está a zero, sem data.
7. **C14:** zero até 28/12/2026. A alternativa só tem 52 un.
8. **D2 (MB510):** não a encontrei nas três lojas com esta referência.
9. **J2:** o Harwin M20-8770442 e o Samtec TSM-104-01-L-SV são a versão espelhada e **não servem**.
10. **NRND (não recomendada para projetos novos):** C34/C35 (CL21B225KAFNNNE), ainda com 658 920 un. Também são NRND as propostas para C4, C5 e C25/C43.
11. **Prazos de fábrica longos:** 52 semanas em vários circuitos integrados, 55 no C14 e 57 no NUP2105L. Só conta se o stock acabar.
12. **Stock curto:** L1 com 255 un. na DigiKey; chega para as 2 placas.

Na DigiKey não há problemas de quantidade mínima. Na Farnell, a variante 3267828RL do BSC070N10LS5 tem mínimo de 100.

**Boa notícia:** o U8 original (MAX3227EEAE+) tem 262 un. na DigiKey. Já não é preciso trocá-lo pelo TRS3227.

## 3. Trocas propostas

### Precisam do professor

| Peça | Original → proposta | Igual | Muda |
|---|---|---|---|
| U3 | STM32H563VIT6 → **VGT6** | datasheet, pinos, LQFP100 | 1 MB de Flash em vez de 2 MB (p. 2) |
| U14 | ADUM6401ARWZ → **CRWZ** | pinos, corpo, 5000 V rms | 25 Mbit/s em vez de 1 (p. 27) |
| C1/C2 | CL32B475KCVZNWE → **CL32B475KCVZW6E** | 4,7 µF, 100 V, X7R, 1210 | terminação flexível; 1,31 µF a 60 V (curva Samsung) |
| C7 | CL31A476MPHNNNE → **GRM31CR61A476ME15L** | 47 µF, 10 V, X5R, 1206 | capacidade a 5 V por confirmar; a original dá 18,3 µF |
| C14 | 16SVPC100M → **APXK160ARA101MF61G** | 100 µF, 16 V, 24 mΩ, 6,3 mm | altura 5,8 mm, fuga de 320 µA (Chemi-Con, p. 30-31) |
| C15 | CL10A106MA8NRNC → **GRM188R61E106MA73D** | 10 µF, 25 V, X5R, 0603 | capacidade a 5 V por confirmar; a original dá 4,7 µF |
| C50 | 1206B102K202NT → **CC1206KKX7RDBB102** | 1 nF, 2 kV, X7R, 1206 | altura 1,25 ± 0,2 mm (Yageo, p. 8) |
| C107/C108 | CL10B104KC8NNNC → **CC0603KRX7R0BB104** | 100 nF, 100 V, X7R, 0603 | capacidade a 60 V por confirmar; a original dá 32 nF |
| D2 | MB510 → **SK510C** | 100 V, 5 A, SMC | pior: V_F 0,85 V (era 0,80), junção até 150 °C (era 175), fuga 0,3 mA (era 0,05). Melhor: pico de 120 A (era 100). Panjit p. 1, Taiwan Semi p. 1-2 |
| D7/D8 | PRTR5V0U2X,215 → **PRTR5V0U2X-QR** | pinos, SOT143B, 5,5 V, 1 pF (p. 1-2) | qualificação automóvel |
| D9/D10 | ESDA6V1-5SC6 → **ESDA6V1-5SC6Y** | pinos, corpo, V_BR, 50 pF | melhor: V_RM 5,2 V (era 3). Pior: pico de 80 W (era 100). Ambos na p. 2 |
| Y3 | NX3215SA → **ABS07-32.768KHZ-7-T** | 7 pF, ±20 ppm, 70 kΩ, 3,2 × 1,5 mm | pior: excitação máxima de 0,5 µW (era 1 µW). Abracon p. 1, NDK p. 2 |

### O Francisco decide

| Peças | Proposta | Notas |
|---|---|---|
| J2 | Würth 61000418221 | pino 1 do lado certo, confirmado no [desenho](https://www.we-online.com/components/products/datasheet/61000418221.pdf) (p. 1) |
| C4, C5 | GRM155R71H183KA12D, GRM155R71H563KE14D | mesmo valor; a do C4 é de 50 V em vez de 16 V; ambas NRND |
| C9 | CGA3E2C0G1H181J080AA (TDK) | mesmo valor, tensão e dielétrico |
| C25/C43 | CL10A475KA8NQNC | 25 V em vez de 16 V e menos perda a 3,3 V; NRND |
| 1 µF (C28…) | CC0603KRX7R8BB105 | Yageo, p. 5 |
| 10 µF 1206 (C60…) | GRM31CR71E106KA12L | capacidade a 5 V por confirmar; a original dá 7,3 µF |
| 10 nF, 4,7 nF | CC0603KRX7R9BB103, CC0603KRX7R9BB472 | Yageo, p. 5 |
| 15 resistências | Yageo RC | mesma potência; 50 V em 0402 e 75 V em 0603 (p. 5) |
| 1 kΩ, 2,2 kΩ, 33 Ω, 62 Ω, 40,2 kΩ | Panasonic ERJ | as Yageo chegam entre 18 e 22/12/2026 |
| R2 (20,5 kΩ) | Bourns CR0603-FX-2052ELF | 50 V em vez dos 75 V habituais (p. 1) |
| R3 (13,3 kΩ) | Yageo RT0402FRE0713K3L | filme fino, ±50 ppm/°C |

Os valores de C4, C5, C9 e C60 só foram comparados na página da DigiKey.

## 4. Custo para 2 placas, sem IVA e com IVA a 23 %

| | Sem IVA | Com IVA |
|---|---|---|
| **(a) Peças nas três lojas** | **386 €** | **475 €** |
| visto, com stock na DigiKey | 329 € | 405 € |
| R11/R12, chegam a 21/12 | 0,56 € | 0,69 € |
| por confirmar (U3 e U7, ao preço da DigiKey) | 56 € | 69 € |
| **(b) JLCPCB, com montagem** | **419 a 434 €** | **516 a 534 €** |
| peças da JLCPCB | 162 € | 199 € |
| comprar na DigiKey | 76 € | 94 € |
| montagem (estimativa pela tabela publicada) | 182 a 197 € | 223 a 242 € |

As duas opções não se comparam diretamente: a (a) é só peças, a (b) já inclui a montagem.

- **Em (b), a JLCPCB não tem stock suficiente de quatro referências:** J3, U8, U14 e Y1/Y2. Também conta com a VGT6 no U3 e com o BSC0805LS em Q1 a Q4, que o professor teria de aprovar.
- **Fora de (b):** o fabrico das placas, os portes da JLCPCB e o envio das peças da DigiKey para lá.

**Portes, vistos só em páginas em cache e por confirmar no carrinho:**

| Loja | Portes |
|---|---|
| DigiKey | grátis a partir de 50 € (senão 18 €) ou de 75 € (senão 25 €); as páginas da loja não coincidem |
| Mouser | [grátis acima de 75 €](https://pt.mouser.com/en/legal-information/) na maioria das encomendas |
| Farnell | [grátis acima de 75 €](https://pt.farnell.com/help-informacoes-de-entrega); abaixo disso, 11,99 €; mais 18 € se vier dos EUA |

**Menor número de encomendas em (a):** duas, a DigiKey para quase tudo e a Mouser ou a Farnell para o U7 e o U3, se tiverem. Essa segunda fica em cerca de 56 €, abaixo dos 75 €, por isso deve pagar portes.

## 5. Confirmar à mão, por ordem de importância

1. **U3:** [Farnell](https://pt.farnell.com/stmicroelectronics/stm32h563vit6/mcu-32bit-250mhz-lqfp-100/dp/4158082) e [Mouser, VIT6TR](https://www.mouser.com/ProductDetail/STMicroelectronics/STM32H563VIT6TR?qs=11PymoJGorJXdGSSf3OeBA%3D%3D). Procurar também a VGT6.
2. **U7:** [Mouser](https://www.mouser.co.uk/ProductDetail/Analog-Devices/ADM2582EBRWZ?qs=BpaRKvA4VqEUmXw45IunQg%3D%3D) e [Farnell](https://se.farnell.com/en-SE/analog-devices/adm2582ebrwz-reel7/transceiver-rs422-rs485-1tx-1rx/dp/4023805).
3. **U14:** [Mouser](https://www.mouser.com/ProductDetail/Analog-Devices/ADUM6401ARWZ?qs=WIvQP4zGangCHbDjS0Py9A%3D%3D) e [CRWZ na DigiKey](https://www.digikey.pt/en/products/detail/analog-devices-inc/ADUM6401CRWZ/2077105).
4. **U8:** [DigiKey](https://www.digikey.pt/en/products/detail/maxim-integrated/MAX3227EEAE/1513052).
5. **C7, C15, C60 e C107:** ver a capacidade à tensão de trabalho. As Murata estão no simulador SimSurfing da marca. Para a C107 é preciso pedir a curva à Yageo. Não consegui obter nenhuma.
6. **C14:** [a original](https://www.digikey.pt/en/products/detail/panasonic-industry/16SVPC100M/4204800), se der para esperar por 28/12.
7. **Portes**, no carrinho de cada loja.

## 6. Como carregar as listas, sem encomendar

1. **DigiKey:** abre o [myLists](https://www.digikey.com/en/mylists), escolhe «Upload a List» e o `carregar_digikey.csv`. Liga as colunas da referência e da quantidade.
2. **Mouser:** abre a [BOM Tool](https://www.mouser.com/en/bomtool/), carrega em «Browse», escolhe o `carregar_mouser.csv` e depois «Upload My Spreadsheet». No fim, usa «Export» e marca Stock, Lead Time, Price e Lifecycle.
3. **Farnell:** abre a [ferramenta de listas](https://uk.farnell.com/parts-list-bom), envia o `carregar_farnell.csv` e indica a coluna da referência. No fim, descarrega o resultado em Excel. O site do Reino Unido diz aceitar até três listas sem conta.
4. Guarda os ficheiros exportados. **Não passes a lista para o carrinho:** as originais e as alternativas estão em linhas separadas e ficariam compradas a dobrar.

Estes passos vêm das páginas de ajuda; não foram testados. Não se encontraram os passos para exportar do myLists, nem se a DigiKey e a Mouser pedem conta.

## 7. Verificação

- Nesta volta só apareceram os quatro ficheiros novos em `hardware/bom/`.
- Os 28 ficheiros vigiados (placa, esquema, `hardware/bom/`, `hardware/fabrico/` e docs) têm a mesma soma de controlo de antes, incluindo o `bom.csv` e o `lcsc.csv`.
- O `compara_bom.py` continua a dar 0 diferenças.
- Sem encomendas. A primeira e a segunda volta foram gravadas no git a 20/12/2026.
