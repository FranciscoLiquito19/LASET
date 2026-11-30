"""Footprints e atalhos partilhados pelas folhas."""
import os
import shutil

R0603 = 'Resistor_SMD:R_0603_1608Metric'
C0603 = 'Capacitor_SMD:C_0603_1608Metric'
C0805 = 'Capacitor_SMD:C_0805_2012Metric'
C1206 = 'Capacitor_SMD:C_1206_3216Metric'
FB0603 = 'Inductor_SMD:L_0603_1608Metric'
LED0603 = 'LED_SMD:LED_0603_1608Metric'
XTAL3225 = 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm'
SOT23 = 'Package_TO_SOT_SMD:SOT-23'
SOT23_5 = 'Package_TO_SOT_SMD:SOT-23-5'
JP2 = 'Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm'
JP3 = 'Jumper:SolderJumper-3_P1.3mm_Bridged12_Pad1.0x1.5mm'
MOLEX_2P_SMD = 'Connector_Molex:Molex_Micro-Fit_3.0_43650-0210_1x02-1MP_P3.00mm_Horizontal'
SWD_SMD = 'Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical_SMD_Pin1Left'


def jst_ph(n):
    return f'Connector_JST:JST_PH_B{n}B-PH-SM4-TB_1x{n:02d}-1MP_P2.00mm_Vertical'


def kicad_cli():
    exe = shutil.which('kicad-cli')
    if exe:
        return exe
    for p in (r'C:\Program Files\KiCad\10.0\bin\kicad-cli.exe',
              r'C:\Program Files\KiCad\9.0\bin\kicad-cli.exe',
              r'C:\Program Files\KiCad\8.0\bin\kicad-cli.exe'):
        if os.path.isfile(p):
            return p
    return 'kicad-cli'


R, C, CP, FB = 'Device:R', 'Device:C', 'Device:C_Polarized', 'Device:FerriteBead'


def desacoplamento(f, refs, valores, rede, gnd, x, y, passo=10, fp=C0603):
    """Fila de condensadores de desacoplamento entre rede e gnd."""
    for i, (ref, v) in enumerate(zip(refs, valores)):
        f.comp(ref, C, v, x + i * passo, y, {1: rede, 2: gnd}, C1206 if 'uF' in v and float(v.split()[0].replace(',', '.')) >= 10 else fp)
