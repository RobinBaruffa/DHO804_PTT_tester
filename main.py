import sys, os
sys.path.insert(0, os.path.expanduser('~/.local/lib/python3.10/site-packages'))

from pydho800.pydho800 import PYDHO800
from labdevices.oscilloscope import OscilloscopeTriggerMode, OscilloscopeRunMode
import matplotlib.pyplot as plt
import numpy as np
import time
from datetime import datetime


# Monkey-patch to fix a bug in pydho800: library sends ":WAV:POIN 1000 NORM" which is invalid SCPI.
# Correct form is two separate commands: ":WAV:MODE NORM" and ":WAV:POIN 1000".
import pydho800.pydho800 as _mod
from labdevices.oscilloscope import OscilloscopeRunMode
from pydho800.pydho800 import CommunicationError_ProtocolViolation
def _fixed_query_waveform(self, channel, stats=None):
    if isinstance(channel, (list, tuple)):
        resp = None
        for ch in channel:
            resp_next = _fixed_query_waveform(self, ch)
            if resp is None:
                resp = {'x': resp_next['x'], f"y{ch}": resp_next['y']}
            else:
                resp[f"y{ch}"] = resp_next['y']
        return resp
    if (channel < 0) or (channel >= self._nchannels):
        raise ValueError(f"Channel {channel} is out of range")
    self._scpi.scpiCommand(":WAV:MODE NORM")
    self._scpi.scpiCommand(f":WAV:POIN {self._samplePoints}")  # fixed: was ":WAV:POIN 1000 NORM"
    self._scpi.scpiCommand(f":WAV:SOUR CHAN{channel+1}")
    self._scpi.scpiCommand(":WAV:FORM ASCII")
    resppre  = self._scpi.scpiQuery(":WAV:PRE?")
    respdata = self._scpi.scpiQuery(":WAV:DATA?")
    if (resppre is None) or (respdata is None):
        raise CommunicationError_ProtocolViolation("Failed to query trace from DHO800")
    pre = resppre.split(",")
    xinc, xorigin = float(pre[4]), float(pre[5])
    wavedata = [float(x) for x in respdata.split(",")]
    dpoints = len(wavedata)
    xdata = [xorigin + i * xinc for i in range(dpoints)]
    return {'x': xdata, 'y': wavedata}
_mod.PYDHO800._query_waveform = _fixed_query_waveform


class DHO804:
    def __init__(self, ip):
        self.dho = PYDHO800(address=ip)
        self.dho.__enter__()
        print("Connected:", self.dho.identify())

    def setup(self):
        dho = self.dho
        dho._scpi.scpiCommand(":CHANnel1:DISPlay 1")
        dho._scpi.scpiCommand(":CHANnel2:DISPlay 1")
        dho._scpi.scpiCommand(":CHANnel1:PROBe 10")
        dho._scpi.scpiCommand(":CHANnel2:PROBe 10")
        dho._scpi.scpiCommand(":CHANnel1:SCALe 0.5")   # V/div
        dho._scpi.scpiCommand(":CHANnel2:SCALe 0.5")   # V/div
        dho._scpi.scpiCommand(":TIMebase:SCALe 0.0002") # s/div
        # Trigger mode via library
        dho.set_trigger_mode(OscilloscopeTriggerMode.EDGE)
        dho._scpi.scpiCommand(":TRIGger:EDGE:SOURce CHANnel2")
        dho._scpi.scpiCommand(":TRIGger:EDGE:SLOPe POSitive")
        dho._scpi.scpiCommand(":TRIGger:EDGE:LEVel 1.0") # V
        dho._scpi.scpiCommand(":CHANnel1:OFFSet -1.5")  # V
        dho._scpi.scpiCommand(":CHANnel2:OFFSet -1.5")  # V
        dho._scpi.scpiCommand(":TIMebase:OFFSet 800e-6")  # S
        
        dho.set_run_mode(OscilloscopeRunMode.SINGLE)
        print("Setup done, waiting for trigger...")

    def read_waveform(self, channel=0):
        while self.dho._scpi.scpiQuery(":TRIG:STAT?") != "STOP":
            time.sleep(0.5)
        data = self.dho.query_waveform((channel,))
        self.dho.set_run_mode(OscilloscopeRunMode.STOP)
        t = np.array(data["x"])
        v = np.array(data[f"y{channel}"])
        return t, v

    def measure_integral(self):
        result = self.dho._scpi.scpiQuery(":MEAS:ITEM? MAREA,CHAN1")
        return float(result)

    def plot(self, t, v1, v2):
        plt.figure(figsize=(10, 4), facecolor="black")
        plt.gca().set_facecolor("black")
        plt.plot(t * 1e3, v1, color="yellow", linewidth=2., label="CH1")
        plt.plot(t * 1e3, v2, color="dodgerblue", linewidth=2., label="CH2 (trigger)")
        plt.axhline(0, color="gray", linewidth=0.5, linestyle="--")
        plt.xlabel("Time (ms)")
        plt.ylabel("Voltage (V)")
        plt.title(f"Rigol DHO804  |  CH1 Vpp={v1.max()-v1.min():.3f} V  |  CH2 Vpp={v2.max()-v2.min():.3f} V")
        plt.legend()
        plt.grid(True, alpha=0.3)
        plt.gca().tick_params(colors="white")
        plt.gca().xaxis.label.set_color("white")
        plt.gca().yaxis.label.set_color("white")
        plt.gca().title.set_color("white")
        plt.tight_layout()
        plt.savefig(f"plots/{datetime.now().strftime('%Y-%m-%d_%Hh%M')}.png", dpi=150)
        plt.show()

    def close(self):
        self.dho.__exit__(None, None, None)


if __name__ == "__main__":
    scope = DHO804("192.168.1.2")
    scope.setup()
    
    t, v1 = scope.read_waveform(channel=0)
    _, v2 = scope.read_waveform(channel=1)
    
    print("Successfully triggered !")
    
    integral = scope.measure_integral()
    print(f"Integral: {integral:.6f} V·s")
    
    scope.plot(t, v1, v2)
    scope.close()