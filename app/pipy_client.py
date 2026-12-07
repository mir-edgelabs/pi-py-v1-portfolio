"""Historical TCP sensor client superseded by the unified Pi-Py runtime."""

import os
import socket
import time
import glob
import threading
import queue
import board
import adafruit_bme280.basic as adafruit_bme280
from datetime import datetime

print("RUNNING ON:", socket.gethostname())

HOST = os.getenv("PIPY_CENTRAL_SERVER_HOST", "").strip()
PORT = 5000

if not HOST:
    raise SystemExit("Set PIPY_CENTRAL_SERVER_HOST before running the historical TCP client.")

SIM_HEARTBEAT_DROP = False
SIM_BAD_TEMP1 = False
SIM_STUCK_TEMP2 = False

SEND_OP_RESET_AFTER_SEC = None

device_folders = glob.glob("/sys/bus/w1/devices/28-*")
if not device_folders:
    raise RuntimeError(
        "DS18B20 not detected. Check wiring and run: "
        "ls /sys/bus/w1/devices/"
    )

device_file = device_folders[0] + "/w1_slave"


def read_ds18b20():
    with open(device_file, "r") as sensor_file:
        lines = sensor_file.readlines()

    if not lines or not lines[0].strip().endswith("YES"):
        return None

    if len(lines) < 2 or "t=" not in lines[1]:
        return None

    temp_string = lines[1].split("t=")[1]
    return float(temp_string) / 1000.0


i2c = board.I2C()
bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=0x76)

print("DS18B20: Detected at", device_file)
print("BME280: Connected over I2C")


def read_bme280():
    return (
        bme280.temperature,
        bme280.pressure,
        bme280.relative_humidity,
    )


command_queue = queue.Queue()


def keyboard_input_worker():
    while True:
        try:
            command = input().strip().lower()
            command_queue.put(command)
        except EOFError:
            return


input_thread = threading.Thread(
    target=keyboard_input_worker,
    daemon=True,
)
input_thread.start()

client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
client_socket.connect((HOST, PORT))
client_socket.settimeout(0.2)

print("CLIENT: Connected")
print("CLIENT: Type reset and press Enter to send OP:RESET")
print("CLIENT: Press Ctrl+C to stop")

cooling_on = False
last_heartbeat_sent = 0.0
start_time = time.time()
sent_reset = False
temp2_fixed = None


def send_line(message: str):
    client_socket.sendall((message + "\n").encode())


try:
    while True:
        now = time.time()

        while not command_queue.empty():
            command = command_queue.get_nowait()

            if command in {"reset", "op:reset"}:
                send_line("OP:RESET")
                print("CLIENT: Sent OP:RESET manually")
            elif command:
                print("CLIENT: Unknown command. Type reset and press Enter.")

        if not SIM_HEARTBEAT_DROP and now - last_heartbeat_sent >= 2:
            send_line("TOOL_ALIVE")
            last_heartbeat_sent = now

        ts = datetime.now().strftime("%H:%M:%S")

        if SIM_BAD_TEMP1:
            send_temp1 = 999.0
        else:
            real_temp1 = read_ds18b20()
            if real_temp1 is None:
                print("CLIENT WARNING: Invalid DS18B20 reading")
                time.sleep(1)
                continue
            send_temp1 = real_temp1

        try:
            bme_temp, bme_press, bme_humidity = read_bme280()
        except Exception as error:
            print("CLIENT WARNING: BME280 read failed:", error)
            time.sleep(1)
            continue

        if SIM_STUCK_TEMP2:
            if temp2_fixed is None:
                temp2_fixed = bme_temp
            send_temp2 = temp2_fixed
        else:
            send_temp2 = bme_temp
            temp2_fixed = bme_temp

        send_press = bme_press
        send_humidity = bme_humidity

        send_line(
            f"TEMP1={send_temp1:.2f} "
            f"TEMP2={send_temp2:.2f} "
            f"PRESS={send_press:.2f} "
            f"HUMIDITY={send_humidity:.2f} "
            f"TS={ts}"
        )

        print(
            f"CLIENT SENT: TEMP1={send_temp1:.2f} "
            f"TEMP2={send_temp2:.2f} "
            f"PRESS={send_press:.2f} "
            f"HUMIDITY={send_humidity:.2f}% "
            f"TS={ts}"
        )

        if (
            SEND_OP_RESET_AFTER_SEC is not None
            and not sent_reset
            and now - start_time >= SEND_OP_RESET_AFTER_SEC
        ):
            send_line("OP:RESET")
            sent_reset = True
            print("CLIENT: Sent automatic OP:RESET")

        try:
            data = client_socket.recv(1024)

            if data:
                text = data.decode(errors="ignore")

                for line in text.splitlines():
                    msg = line.strip()
                    if not msg:
                        continue

                    print("CLIENT RECEIVED:", msg)

                    if msg == "CMD:COOLING_ON":
                        if not cooling_on:
                            cooling_on = True
                            send_line("STATUS:COOLING=ON")

                    elif msg == "CMD:COOLING_OFF":
                        if cooling_on:
                            cooling_on = False
                            send_line("STATUS:COOLING=OFF")

                    elif msg.startswith("FAULT:"):
                        send_line("ACK:" + msg)

        except socket.timeout:
            pass

        time.sleep(2)

except KeyboardInterrupt:
    print("\nCLIENT: Stopped by user")

except (
    ConnectionResetError,
    ConnectionAbortedError,
    BrokenPipeError,
    OSError,
) as error:
    print("CLIENT: Connection stopped:", error)

finally:
    client_socket.close()
