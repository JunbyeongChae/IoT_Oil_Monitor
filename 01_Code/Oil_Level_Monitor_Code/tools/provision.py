"""센서에 비밀값(Wi-Fi, 텔레그램)을 USB로 저장한다. 펌웨어 업로드 후 1회, 또는 값을 바꿀 때 실행.

src/secrets.h의 값을 센서의 NVS에 저장한다. 펌웨어에는 비밀값이 없으므로 firmware.bin은 공개해도 된다.
원격 업데이트(/update)는 NVS를 건드리지 않아 다시 실행할 필요가 없다.

사용법 (PlatformIO의 Python 사용):
  %USERPROFILE%\\.platformio\\penv\\Scripts\\python.exe tools\\provision.py [COM포트]
"""
import re
import subprocess
import sys
import time
from pathlib import Path

import serial
from serial.tools import list_ports

KEYS = {"ssid": "WIFI_SSID", "pass": "WIFI_PASS", "token": "BOT_TOKEN", "chat": "CHAT_ID"}
ROOT = Path(__file__).resolve().parent.parent
ESPTOOL = Path.home() / ".platformio/packages/tool-esptoolpy/esptool.py"
USB_SERIAL_VIDS = (0x10C4, 0x1A86, 0x0403)


def main():
    text = (ROOT / "src/secrets.h").read_text(encoding="utf-8")
    values = {}
    for key, name in KEYS.items():
        m = re.search(rf'^\s*#define\s+{name}\s+"([^"]+)"', text, re.M)
        if not m:
            sys.exit(f"secrets.h에 {name} 값이 없습니다.")
        values[key] = m.group(1)

    port = sys.argv[1] if len(sys.argv) > 1 else next(
        (p.device for p in list_ports.comports() if p.vid in USB_SERIAL_VIDS), None)
    if not port:
        sys.exit("USB로 연결된 센서를 찾지 못했습니다.")

    # 기존 설정(NVS 파티션)을 지우면 펌웨어가 설정 대기 모드로 부팅한다
    subprocess.run([sys.executable, str(ESPTOOL), "--chip", "esp32", "--port", port, "--baud", "115200",
                    "erase_region", "0x9000", "0x5000"], check=True, stdout=subprocess.DEVNULL)

    s = serial.Serial()
    s.port, s.baudrate, s.timeout, s.dtr, s.rts = port, 115200, 0.5, False, False
    s.open()

    def wait_for(token, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if token in s.readline():
                return True
        return False

    if not wait_for(b"[CONFIG] waiting", 15):
        sys.exit("센서가 설정 대기 상태가 아닙니다. 새 펌웨어가 올라가 있는지 확인하세요.")
    for key, value in values.items():
        s.write(f"{key}={value}\n".encode("utf-8"))
        if not wait_for(f"[CONFIG] ok {key} {len(value.encode('utf-8'))}".encode(), 5):
            sys.exit(f"{key} 전송 실패. 다시 실행하세요.")
    s.write(b"save\n")
    if not wait_for(b"[CONFIG] saved", 5):
        sys.exit("저장 실패. 다시 실행하세요.")
    print("저장 완료. 센서가 재시작합니다.")


if __name__ == "__main__":
    main()
