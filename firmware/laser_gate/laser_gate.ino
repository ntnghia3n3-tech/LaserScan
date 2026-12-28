/*
  laser_gate.ino  -  Arduino Mega 2560
  Bat/tat laser 532 nm qua cong TTL theo lenh tu PC.
  PC dieu khien toan bo thoi gian. Arduino KHONG dem thoi gian bat laser,
  chi thuc hien lenh ON/OFF va tu tat laser khi mat lien lac (watchdog).

  Giao thuc: 115200 baud, 8N1, moi lenh ket thuc bang '\n' (bo qua '\r').
    ID?          -> ID LASERGATE 1.0
    ON           -> OK ON        (hoac ERR INTERLOCK)
    OFF          -> OK OFF
    STATE?       -> STATE ON|OFF IL OK|OPEN WD <ms>
    PING         -> PONG
    WD <ms>      -> OK WD <ms>   (0 = tat watchdog; 100..60000 ms)
  Thong bao tu phat:
    BOOT LASERGATE 1.0           (sau khi khoi dong)
    EVT WDOFF                    (watchdog da tat laser)
    EVT ILOFF                    (interlock da tat laser)

  Phan cung:
    - Chan LASER_PIN noi vao cong TTL cua bo nguon laser.
    - BAT BUOC: dien tro keo xuong 10 kOhm tu LASER_PIN xuong GND
      (neu TTL muc cao = laser bat). Khi Mega reset (moi lan PC mo cong COM,
      chan DTR se reset board), cac chan o trang thai tha noi khoang 1-2 s
      trong bootloader. Dien tro keo xuong giu laser tat trong luc do.
    - Interlock (tuy chon): cong tac thuong dong noi giua IL_PIN va GND.
      Cong tac ho mach = loi = laser tat.
*/

#include <avr/wdt.h>

// ---------------- Cau hinh ----------------
const uint8_t LASER_PIN         = 8;     // chan ra TTL
const bool    LASER_ACTIVE_HIGH = true;  // true: muc cao = laser bat
const bool    IL_ENABLED        = false; // bat interlock khi da noi cong tac
const uint8_t IL_PIN            = 2;     // chan vao interlock (INPUT_PULLUP)
const uint8_t LED_PIN           = 13;    // LED bao laser bat
const uint32_t WD_DEFAULT_MS    = 2000;  // watchdog mac dinh
const char*   FW_ID             = "LASERGATE 1.0";
// ------------------------------------------

bool     laserOn  = false;
uint32_t wdMs     = WD_DEFAULT_MS;
uint32_t lastRxMs = 0;
char     buf[40];
uint8_t  blen = 0;

inline void writeLaser(bool on) {
  digitalWrite(LASER_PIN, (on == LASER_ACTIVE_HIGH) ? HIGH : LOW);
  digitalWrite(LED_PIN, on ? HIGH : LOW);
  laserOn = on;
}

inline bool interlockOk() {
  if (!IL_ENABLED) return true;
  return digitalRead(IL_PIN) == LOW;   // cong tac dong -> keo xuong GND -> OK
}

void setup() {
  // Dat muc TAT truoc khi chuyen chan sang OUTPUT, tranh xung bat ngan.
  digitalWrite(LASER_PIN, LASER_ACTIVE_HIGH ? LOW : HIGH);
  pinMode(LASER_PIN, OUTPUT);
  pinMode(LED_PIN, OUTPUT);
  writeLaser(false);
  if (IL_ENABLED) pinMode(IL_PIN, INPUT_PULLUP);

  wdt_enable(WDTO_250MS);              // vi dieu khien treo -> reset -> laser tat
  Serial.begin(115200);
  Serial.print(F("BOOT "));
  Serial.println(FW_ID);
  lastRxMs = millis();
}

void handle(char* cmd) {
  if (strcmp(cmd, "ID?") == 0) {
    Serial.print(F("ID ")); Serial.println(FW_ID);
  } else if (strcmp(cmd, "ON") == 0) {
    if (!interlockOk()) { writeLaser(false); Serial.println(F("ERR INTERLOCK")); return; }
    writeLaser(true);  Serial.println(F("OK ON"));
  } else if (strcmp(cmd, "OFF") == 0) {
    writeLaser(false); Serial.println(F("OK OFF"));
  } else if (strcmp(cmd, "PING") == 0) {
    Serial.println(F("PONG"));
  } else if (strcmp(cmd, "STATE?") == 0) {
    Serial.print(F("STATE "));  Serial.print(laserOn ? F("ON") : F("OFF"));
    Serial.print(F(" IL "));    Serial.print(interlockOk() ? F("OK") : F("OPEN"));
    Serial.print(F(" WD "));    Serial.println(wdMs);
  } else if (strncmp(cmd, "WD ", 3) == 0) {
    long v = atol(cmd + 3);
    if (v == 0 || (v >= 100 && v <= 60000)) {
      wdMs = (uint32_t)v;
      Serial.print(F("OK WD ")); Serial.println(wdMs);
    } else {
      Serial.println(F("ERR RANGE"));
    }
  } else {
    writeLaser(false);                 // lenh la -> an toan truoc
    Serial.println(F("ERR CMD"));
  }
}

void loop() {
  wdt_reset();

  while (Serial.available()) {
    char c = (char)Serial.read();
    lastRxMs = millis();               // bat ky byte nao cung nuoi watchdog
    if (c == '\r') continue;
    if (c == '\n') {
      buf[blen] = 0;
      if (blen) handle(buf);
      blen = 0;
    } else if (blen < sizeof(buf) - 1) {
      buf[blen++] = c;
    } else {
      blen = 0;                        // tran bo dem -> bo dong nay
    }
  }

  if (laserOn && wdMs && (millis() - lastRxMs > wdMs)) {
    writeLaser(false);
    Serial.println(F("EVT WDOFF"));
  }
  if (laserOn && !interlockOk()) {
    writeLaser(false);
    Serial.println(F("EVT ILOFF"));
  }
}
