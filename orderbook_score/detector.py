#detector.py
from collections import deque
from config import (
    SURGE_WINDOW,
    SURGE_THRESHOLD_PERCENT,
    SURGE_MIN_ABS_CHANGE
)

class SurgeDetector:
    def __init__(self):
        self.buffer = deque(maxlen=SURGE_WINDOW)

    def detect(self, current_volume: float) -> bool:
        self.buffer.append(current_volume)
        if len(self.buffer) < SURGE_WINDOW:
            return False

        min_v = min(self.buffer)
        max_v = max(self.buffer)

        change_abs = abs(current_volume - self.buffer[0])
        if change_abs < SURGE_MIN_ABS_CHANGE:
            return False

        change_pct = (change_abs / self.buffer[0]) * 100 if self.buffer[0] != 0 else 0

        if change_pct >= SURGE_THRESHOLD_PERCENT:
            return True
        return False
