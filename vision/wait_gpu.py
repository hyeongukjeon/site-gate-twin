"""Hold a queued job until the GPU has room: `need` MB free for two minutes in a row. Prints the MB that are free."""
import subprocess
import sys
import time

need, calm = int(sys.argv[1]), 0
while calm < 8:
    used, total = map(int, subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split(","))
    calm = calm + 1 if total - used >= need else 0
    time.sleep(15)
print(total - used, time.strftime("%H:%M"), flush=True)
