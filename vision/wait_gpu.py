"""Hold a queued job until nobody else is using the GPU: under 1.5 GB in use for two minutes in a row."""
import subprocess
import time

calm = 0
while calm < 8:
    mb = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split()[0])
    calm = calm + 1 if mb < 1500 else 0
    time.sleep(15)
print("GPU free", time.strftime("%H:%M"), flush=True)
