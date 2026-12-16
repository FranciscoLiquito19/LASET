# Ferramentas do avaliador (só leitura; correr com o Python do KiCad, dentro de hardware/)

- `dif.py ANTES DEPOIS`: pistas, vias, peças, redes dos pads e zonas que mudaram entre duas placas.
- `regras.py REAL PLANO PROVA`: regras 1, 2, 3 e 6; se todo o cobre do plano está na prova; o que saiu do real.
- `isolamento_camadas.py PLACA N`: distância entre lados isolados em camadas diferentes.
- `u1v.py ANTES DEPOIS`: distância de SW/HB/HO/LO e CSA/CSB às redes sensíveis do U1, e ligações do U2.
- `u2v.py PLACA`: folgas das redes de 60 V (linhas HV).
- `ruid.py PLACA`: distância dos sinais da garganta do U6 a nós de comutação, redes sensíveis e cristais.
- `cam.py PLACA "{'U5':[(19,(18,20))]}"`: caminho real de cobre de cada pino de alimentação ao condensador, e da massa.
- `lug.py "[('nome','U4.24','REDE1','REDE2',5)]" IGNORAR`: lugares livres para uma 0402 ou 0603 junto a um pino (lê a placa real).
- `near.py PLACA x1 y1 x2 y2`: pistas, vias e pads numa janela.
- `larg2.py PLACA` e `larg3.py "(x,y)" PLACA`: largura dos planos +5V e +3V3 por um método independente.
- Datasheets: no ramo temporário `datasheets-temp` (`pdf/` e `textos/`). Descarregar para uma pasta **fora** do projeto: `git clone -b datasheets-temp --single-branch https://github.com/FranciscoLiquito19/LASET.git laset-datasheets`

Polígonos cheios do KiCad: fazer Unfracture() antes de Deflate.
