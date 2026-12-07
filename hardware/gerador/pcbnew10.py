"""pcbnew do KiCad 10, com uma correção para o SWIG recente.

Com SWIG 4.3 ou mais recente (ex.: KiCad 10 do Ubuntu 26.10, Python 3.14) o iterador do
SWIG já não tem o método next(), que o pcbnew.py ainda usa ao percorrer board.Tracks(),
board.Drawings() e afins ("'SwigPyIterator' object has no attribute 'next'"). Onde o
método existe (ex.: KiCad 10 no Windows) isto não muda nada.

Uso nos scripts:  from pcbnew10 import pcbnew
"""
import pcbnew

if not hasattr(pcbnew.SwigPyIterator, 'next'):
    pcbnew.SwigPyIterator.next = pcbnew.SwigPyIterator.__next__

__all__ = ['pcbnew']
