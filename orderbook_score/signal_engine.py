#signal_engine.py
import time
from collections import deque
from config import (
    WINDOW, SMOOTH_ALPHA,
    UPPER_ON, UPPER_OFF,
    LOWER_ON, LOWER_OFF,
    COOLDOWN_SEC
)

class SignalEngine:
    def __init__(self):
        self.scores = deque(maxlen=WINDOW)
        self.ema = None
        self.last_signal = "HOLD"
        self.last_signal_time = 0

    def smooth(self, value: float) -> float:
        if self.ema is None:
            self.ema = value
        else:
            self.ema = SMOOTH_ALPHA * value + (1 - SMOOTH_ALPHA) * self.ema
        return round(self.ema, 2)

    def generate(self, new_score: float) -> str:
        now = time.time()
        self.scores.append(new_score)
        smoothed = self.smooth(new_score)

        if now - self.last_signal_time < COOLDOWN_SEC:
            return self.last_signal

        signal = "HOLD"
        if self.last_signal != "BUY" and smoothed >= UPPER_ON:
            signal = "BUY"
        elif self.last_signal == "BUY" and smoothed < UPPER_OFF:
            signal = "HOLD"
        elif self.last_signal != "SELL" and smoothed <= LOWER_ON:
            signal = "SELL"
        elif self.last_signal == "SELL" and smoothed > LOWER_OFF:
            signal = "HOLD"

        if signal != self.last_signal:
            self.last_signal = signal
            self.last_signal_time = now

        return signal

# ✅ Bu kısmı EKLE — dışarıdan `get_signal(score)` ile erişim sağlar
_engine = SignalEngine()

def get_signal(score: float):
    signal = _engine.generate(score)
    confidence = _engine.ema if _engine.ema is not None else score
    return signal, confidence
