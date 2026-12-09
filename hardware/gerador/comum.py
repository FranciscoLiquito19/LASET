"""Footprints e atalhos partilhados pelas folhas."""

R0603 = 'Resistor_SMD:R_0603_1608Metric'
C0603 = 'Capacitor_SMD:C_0603_1608Metric'
C0805 = 'Capacitor_SMD:C_0805_2012Metric'
C1206 = 'Capacitor_SMD:C_1206_3216Metric'
FB0603 = 'Inductor_SMD:L_0603_1608Metric'
LED0603 = 'LED_SMD:LED_0603_1608Metric'
XTAL3225 = 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm'
SOT23 = 'Package_TO_SOT_SMD:SOT-23'
SOT23_5 = 'Package_TO_SOT_SMD:SOT-23-5'
# Placa só com peças SMD (pedido do docente): pontes de solda em vez de barras de pinos,
# conectores JST PH e Micro-Fit de montagem em superfície, RJ45 SMD com magnéticos.
JP2 = 'Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm'
JP3 = 'Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm'
JP2_SIM = 'Jumper:SolderJumper_2_Open'
JP3_SIM = 'Jumper:SolderJumper_3_Bridged12'
# Molex Micro-Fit 3.0 vertical SMD com patilhas soldadas (0436500224): 2 vias, 8,5 A, 600 V
MICROFIT2 = 'Connector_Molex:Molex_Micro-Fit_3.0_43650-0224_1x02-1MP_P3.00mm_Vertical'
SWD_SMD = 'Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical_SMD_Pin1Left'


def jst_ph(n):
    """JST PH vertical SMD (BxB-PH-SM4-TB): n vias + 2 patilhas (MP) sem ligação."""
    return f'Connector_JST:JST_PH_B{n}B-PH-SM4-TB_1x{n:02d}-1MP_P2.00mm_Vertical'


def conn_mp(n):
    """Símbolo genérico de n vias com patilhas de fixação (MP)."""
    return f'Connector_Generic_MountingPin:Conn_01x{n:02d}_MountingPin'


R, C, CP, FB = 'Device:R', 'Device:C', 'Device:C_Polarized', 'Device:FerriteBead'


def desacoplamento(f, refs, valores, rede, gnd, x, y, passo=12, fp=C0603):
    """Fila de condensadores de desacoplamento entre rede e gnd."""
    for i, (ref, v) in enumerate(zip(refs, valores)):
        f.comp(ref, C, v, x + i * passo, y, {1: rede, 2: gnd}, C1206 if 'uF' in v and float(v.split()[0].replace(',', '.')) >= 10 else fp)
