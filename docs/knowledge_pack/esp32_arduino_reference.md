# ESP32 & Arduino Uno Quick Engineering Reference

## 1. Logic Voltage & Power Safety
- **Arduino Uno (ATmega328P):** 5V logic, 5V/3.3V rails (3.3V max ~50 mA). External Vin: 7–12V recommended.
- **ESP32 (DevKit V1 / WROOM-32):** **3.3V logic ONLY** — **do NOT feed 5V directly into any GPIO**. Power via 5V USB or 3.3V regulated rail (peak Wi-Fi TX current ~300–500 mA).
- When connecting a 5V sensor/UART to ESP32, use a voltage divider or bidirectional logic level shifter.

## 2. Common Bus Pinouts
| Bus | Arduino Uno | ESP32 (Default) |
|---|---|---|
| I2C SDA | A4 | GPIO 21 |
| I2C SCL | A5 | GPIO 22 |
| SPI MOSI | D11 | GPIO 23 |
| SPI MISO | D12 | GPIO 19 |
| SPI SCK | D13 | GPIO 18 |
| SPI CS | D10 | GPIO 5 |
| UART TX/RX | D1 / D0 | GPIO 1 / GPIO 3 (UART0) or GPIO 17 / GPIO 16 (UART2) |

## 3. ESP32 Safe GPIO Rules
- **Safe general I/O:** GPIO 4, 13, 14, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33.
- **Input-ONLY (no pull-up/pull-down):** GPIO 34, 35, 36 (VP), 39 (VN).
- **Avoid for general loads (flash/strapping):** GPIO 6–11 (SPI flash), GPIO 0 (boot mode), GPIO 2 (onboard LED/boot), GPIO 12 (boot fails if pulled HIGH), GPIO 15.
- **ADC with Wi-Fi ON:** Prefer **ADC1** (GPIO 32–39). **ADC2** cannot be used while Wi-Fi is active.

## 4. Common Sensor Wiring Notes
- **BME280 (Temp/Humidity/Pressure, I2C):** `0x76` (SDO=GND) or `0x77` (SDO=3.3V). VCC = 3.3V on ESP32.
- **DHT22:** Use 4.7k–10k pull-up resistor between DATA and VCC (3.3V–5V). Minimum read interval: 2 seconds.
- **SSD1306 OLED (128x64, I2C):** Usually `0x3C` (sometimes `0x3D`).
- **Relay Module (5V Coil):** Drive via optocoupler/transistor; watch active-LOW vs active-HIGH trigger jumpers. Always isolate AC mains properly.
- **Servo / Motor:** Power externally (5V–6V separate supply) with **common GND** to MCU. Never power high-current motors directly from MCU 5V/3.3V pins.

## 5. Fast Debug Checklist
1. Check `GND` continuity (common ground across MCU + sensor + external supply).
2. Run an I2C scanner sketch to confirm device addresses (`0x3C`, `0x76`, `0x77`).
3. Measure actual rail voltage under load (ESP32 browns out below ~3.0V).
4. Check baud rate match (`115200` typical on ESP32, `9600`/`115200` on Arduino).
