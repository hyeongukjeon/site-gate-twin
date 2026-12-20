"""Hold a queued job until the GPU is free: under 1.5 GB in use for two minutes in a row. After 40 minutes of
waiting it also accepts a shared GPU, as long as 5 GB are free for two minutes."""
import subprocess
import time

t0, calm, shared = time.time(), 0, 0
while calm < 8 and shared < 8:
    used, total = map(int, subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split(","))
    calm = calm + 1 if used < 1500 else 0
    shared = shared + 1 if time.time() - t0 > 2400 and total - used > 5000 else 0
    time.sleep(15)
print("GPU free" if calm >= 8 else "GPU shared", time.strftime("%H:%M"), flush=True)
