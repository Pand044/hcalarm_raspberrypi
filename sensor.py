import time

pir = None
WARMUP = 45  # seconds to ignore the sensor after start

def start(mode, on_motion):
    """simulated: nothing to start (motion comes from the dashboard button).
    pir: HC-SR501 on GPIO17."""
    global pir
    if mode != "pir":
        return
    from gpiozero import MotionSensor
    t0 = time.time()

    def handler():
        if time.time() - t0 >= WARMUP:
            on_motion()

    pir = MotionSensor(17)
    pir.when_motion = handler
