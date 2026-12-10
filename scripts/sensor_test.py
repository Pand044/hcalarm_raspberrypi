from gpiozero import MotionSensor
from datetime import datetime
import time

pir = MotionSensor(17)
print("Warming up for 30 s. Stay away from the sensor...")
time.sleep(30)
print("Ready. Move in front of the sensor. Ctrl+C to stop.")
pir.when_motion = lambda: print(datetime.now().strftime("%H:%M:%S"), "MOTION")
pir.when_no_motion = lambda: print(datetime.now().strftime("%H:%M:%S"), "no motion")
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    pass
