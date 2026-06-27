import time
import collections
import numpy as np
import sounddevice as sd

class ClapDetector:
    def __init__(self, callback, threshold_factor=4.5, min_absolute_threshold=0.08, sample_rate=16000, chunk_size=1024):
        self.callback = callback
        self.threshold_factor = threshold_factor
        self.min_absolute_threshold = min_absolute_threshold
        self.sample_rate = sample_rate
        self.chunk_size = chunk_size
        
        # EMA (Exponential Moving Average) baseline for ambient noise
        self.ambient_baseline = min_absolute_threshold
        self.ema_alpha = 0.03 # weight for background noise history
        
        # State variables
        self.last_clap_time = 0.0
        self.clap_timestamps = collections.deque(maxlen=3)
        self.running = False
        self.stream = None
        self.start_time = 0.0
        
    def start(self):
        if self.running:
            return
        self.running = True
        self.start_time = time.time()
        self.stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32",
            blocksize=self.chunk_size,
            callback=self._audio_callback
        )
        self.stream.start()
        print("[ClapDetector] 👏 Acoustic sensor active")

    def stop(self):
        if not self.running:
            return
        self.running = False
        if self.stream:
            self.stream.stop()
            self.stream.close()
        print("[ClapDetector] 🚫 Acoustic sensor deactivated")

    def _audio_callback(self, indata, frames, time_info, status):
        if not self.running:
            return
            
        current_time = time.time()
        # Ignore initial 2 seconds of start-up microphone pop/static
        if current_time - self.start_time < 2.0:
            return

        # Get maximum amplitude of this chunk
        amplitude = np.max(np.abs(indata))
        
        # Update baseline dynamically if the sound is NOT a sudden spike (i.e. background noise)
        if (amplitude < self.ambient_baseline * 3.5) or (amplitude < self.min_absolute_threshold * 1.5):
            self.ambient_baseline = (self.ema_alpha * amplitude) + ((1.0 - self.ema_alpha) * self.ambient_baseline)
            # Ensure baseline doesn't drop to absolute zero
            self.ambient_baseline = max(self.ambient_baseline, 0.005)
            
        # Detect sudden spike
        # Must be:
        # 1. Significantly above the ambient room baseline
        # 2. Above an absolute minimum threshold (prevents triggers in complete silence)
        # 3. Passed the anti-rebound (debounce) window of 250ms since the last detected clap
        if (amplitude > self.ambient_baseline * self.threshold_factor) and \
           (amplitude > self.min_absolute_threshold) and \
           (current_time - self.last_clap_time > 0.25):
            
            self.last_clap_time = current_time
            self.clap_timestamps.append(current_time)
            print(f"[ClapDetector] 👏 Clap candidate detected! (Amp: {amplitude:.3f}, Base: {self.ambient_baseline:.3f})")
            
            # Check if we have 3 claps
            if len(self.clap_timestamps) == 3:
                t1, t2, t3 = self.clap_timestamps
                
                # Verify rhythm constraints (natural human clapping speed)
                diff1 = t2 - t1
                diff2 = t3 - t2
                total_duration = t3 - t1
                
                # Every clap should be between 0.15s and 0.8s from the previous one,
                # and total sequence must be completed under 2.2 seconds.
                if (0.15 <= diff1 <= 0.8) and (0.15 <= diff2 <= 0.8) and (total_duration <= 2.2):
                    print("[ClapDetector] 🎉 Pattern match: 3 claps registered!")
                    self.clap_timestamps.clear() # Reset to avoid double triggering
                    self.callback()
                else:
                    # If timing constraints are violated, discard the oldest clap timestamp to allow rolling check
                    self.clap_timestamps.popleft()
