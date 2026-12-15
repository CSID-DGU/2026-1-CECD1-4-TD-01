// ESP32 피드백 장치 (설계서 5장, 7장)
// 부품: ESP32 DevKit, 진동 모터 + 드라이버(트랜지스터/DRV2605 아님, 단순 on/off), WS2812 LED 링(12구),
//       택트 버튼, BH1750 조도 센서(I2C)
// 라이브러리: WiFiManager(tzapu), PubSubClient, ArduinoJson 7, Adafruit NeoPixel, BH1750(claws)
//
// 토픽
//   구독: lab/{desk}/nudge   {"type":"crisis|tension|question|test","on":true}
//         lab/{desk}/session {"state":"idle|check|baseline|running|ended"} (retained)
//   발행: lab/{desk}/mark    {"ts":..,"src":"button"}   (PubSubClient는 QoS 0 발행만 지원. 설계서의 QoS 1은
//         버튼 표시가 성찰용 참고 자료라 0으로 낮춘다. 꼭 필요하면 AsyncMqttClient로 바꾼다)
//         lab/{desk}/lux     {"ts":..,"lux":..}          (10초마다)
//         lab/{desk}/status/feedback {"online":true,"fw":"0.3.0"} (retained, LWT = online:false)
//
// 신호 표시(글자 없음). 진동 여부는 서버 페이로드의 "vibrate"를 따른다(기본: 위기만 진동, docs/research/05 §5)
//   crisis   : 빨강 점등 + 진동 2회(각 300ms, 간격 200ms). 서버가 on:false를 보내거나 60초가 지나면 끔
//   tension  : 파랑 2초 뒤 자동으로 끔(vibrate:true면 진동 1회 200ms)
//   question : 노랑 점등(진동 없음). 서버가 on:false를 보내면 끔
//   test     : 세 신호를 차례로 한 번씩(장치 점검 단계)

#include <WiFi.h>
#include <WiFiManager.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Adafruit_NeoPixel.h>
#include <Wire.h>
#include <BH1750.h>
#include <Preferences.h>
#include <time.h>

#define FW_VERSION "0.3.0"
#define PIN_LED 5
#define PIN_VIB 18
#define PIN_BTN 19
#define LED_COUNT 12
#define LED_BRIGHT 40          // 눈부시지 않게(0~255)

Adafruit_NeoPixel ring(LED_COUNT, PIN_LED, NEO_GRB + NEO_KHZ800);
BH1750 lux;
WiFiClient net;
PubSubClient mqtt(net);
Preferences prefs;

char brokerHost[40] = "192.168.0.10";
char brokerPort[6] = "1883";
char brokerUser[24] = "lab";
char brokerPass[40] = "";
char deskId[8] = "d01";
char ntpHost[40] = "192.168.0.10";   // 실습실 PC가 NTP 서버

String tNudge, tSession, tMark, tLux, tStatus;
String sessionState = "idle";

enum Signal { NONE, CRISIS, TENSION, QUESTION };
Signal current = NONE;
unsigned long signalStart = 0;
unsigned long lastLux = 0;
bool btnPrev = HIGH;
unsigned long btnDebounce = 0;

uint64_t epochMs() {
  struct timeval tv;
  gettimeofday(&tv, nullptr);
  return (uint64_t)tv.tv_sec * 1000ULL + tv.tv_usec / 1000ULL;
}

void fill(uint8_t r, uint8_t g, uint8_t b) {
  for (int i = 0; i < LED_COUNT; i++) ring.setPixelColor(i, ring.Color(r, g, b));
  ring.show();
}

void vibrate(int ms) {
  digitalWrite(PIN_VIB, HIGH);
  delay(ms);
  digitalWrite(PIN_VIB, LOW);
}

void showSignal(Signal s, bool vib = true) {
  current = s;
  signalStart = millis();
  switch (s) {
    case CRISIS:
      fill(255, 0, 0);
      if (vib) { vibrate(300); delay(200); vibrate(300); }
      break;
    case TENSION:
      fill(0, 60, 255);
      if (vib) vibrate(200);   // 기본은 진동 없음(서버가 vibrate:false를 보냄)
      break;
    case QUESTION:
      fill(255, 180, 0);
      break;
    default:
      fill(0, 0, 0);
  }
}

void testPattern() {
  showSignal(CRISIS);  delay(1500);
  showSignal(TENSION); delay(2000);
  showSignal(QUESTION); delay(1500);
  showSignal(NONE);
}

void onMessage(char* topic, byte* payload, unsigned int len) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, len)) return;
  String t(topic);
  if (t == tSession) {
    sessionState = doc["state"] | "idle";
    if (sessionState == "check") testPattern();
    if (sessionState == "ended" || sessionState == "idle") showSignal(NONE);
    return;
  }
  if (t == tNudge) {
    String type = doc["type"] | "";
    bool on = doc["on"] | true;
    if (type == "test") { testPattern(); return; }
    if (!on) {
      if ((type == "crisis" && current == CRISIS) || (type == "question" && current == QUESTION)) showSignal(NONE);
      return;
    }
    // 우선순위: 위기 > 긴장 > 질문. 낮은 신호가 높은 신호를 덮지 않는다
    Signal s = type == "crisis" ? CRISIS : type == "tension" ? TENSION : type == "question" ? QUESTION : NONE;
    if (current == CRISIS && s != CRISIS) return;
    showSignal(s, doc["vibrate"] | (s == CRISIS));
  }
}

void saveParams() {
  prefs.begin("lab", false);
  prefs.putString("host", brokerHost); prefs.putString("port", brokerPort);
  prefs.putString("user", brokerUser); prefs.putString("pass", brokerPass);
  prefs.putString("desk", deskId); prefs.putString("ntp", ntpHost);
  prefs.end();
}

void loadParams() {
  prefs.begin("lab", true);
  prefs.getString("host", brokerHost, sizeof(brokerHost));
  prefs.getString("port", brokerPort, sizeof(brokerPort));
  prefs.getString("user", brokerUser, sizeof(brokerUser));
  prefs.getString("pass", brokerPass, sizeof(brokerPass));
  prefs.getString("desk", deskId, sizeof(deskId));
  prefs.getString("ntp", ntpHost, sizeof(ntpHost));
  prefs.end();
}

bool shouldSave = false;

void setupWifi() {
  WiFiManager wm;
  WiFiManagerParameter pHost("host", "MQTT 브로커 주소", brokerHost, 40);
  WiFiManagerParameter pPort("port", "MQTT 포트", brokerPort, 6);
  WiFiManagerParameter pUser("user", "MQTT 아이디", brokerUser, 24);
  WiFiManagerParameter pPass("pass", "MQTT 비밀번호", brokerPass, 40);
  WiFiManagerParameter pDesk("desk", "책상 ID", deskId, 8);
  WiFiManagerParameter pNtp("ntp", "NTP 서버(실습실 PC)", ntpHost, 40);
  wm.addParameter(&pHost); wm.addParameter(&pPort); wm.addParameter(&pUser);
  wm.addParameter(&pPass); wm.addParameter(&pDesk); wm.addParameter(&pNtp);
  wm.setSaveParamsCallback([]() { shouldSave = true; });
  // 버튼을 누른 채 켜면 설정 포털을 강제로 연다
  if (digitalRead(PIN_BTN) == LOW) wm.startConfigPortal("LAB-FEEDBACK");
  else wm.autoConnect("LAB-FEEDBACK");
  if (shouldSave) {
    strlcpy(brokerHost, pHost.getValue(), sizeof(brokerHost));
    strlcpy(brokerPort, pPort.getValue(), sizeof(brokerPort));
    strlcpy(brokerUser, pUser.getValue(), sizeof(brokerUser));
    strlcpy(brokerPass, pPass.getValue(), sizeof(brokerPass));
    strlcpy(deskId, pDesk.getValue(), sizeof(deskId));
    strlcpy(ntpHost, pNtp.getValue(), sizeof(ntpHost));
    saveParams();
  }
}

void connectMqtt() {
  String willMsg = "{\"online\":false,\"fw\":\"" FW_VERSION "\"}";
  while (!mqtt.connected()) {
    String cid = String("feedback-") + deskId;
    if (mqtt.connect(cid.c_str(), brokerUser, brokerPass, tStatus.c_str(), 1, true, willMsg.c_str())) {
      String online = "{\"online\":true,\"fw\":\"" FW_VERSION "\"}";
      mqtt.publish(tStatus.c_str(), online.c_str(), true);
      mqtt.subscribe(tNudge.c_str(), 1);
      mqtt.subscribe(tSession.c_str(), 1);
    } else {
      fill(20, 0, 20);   // 보라 희미하게 = 브로커 연결 중
      delay(2000);
    }
  }
  fill(0, 0, 0);
}

void setup() {
  pinMode(PIN_VIB, OUTPUT);
  pinMode(PIN_BTN, INPUT_PULLUP);
  ring.begin();
  ring.setBrightness(LED_BRIGHT);
  fill(0, 0, 0);
  Wire.begin();
  lux.begin(BH1750::CONTINUOUS_HIGH_RES_MODE);
  loadParams();
  setupWifi();
  configTime(9 * 3600, 0, ntpHost);     // KST. 실습실 PC를 NTP 서버로 쓴다(SNTP)
  String base = String("lab/") + deskId + "/";
  tNudge = base + "nudge"; tSession = base + "session"; tMark = base + "mark";
  tLux = base + "lux"; tStatus = base + "status/feedback";
  mqtt.setServer(brokerHost, atoi(brokerPort));
  mqtt.setCallback(onMessage);
  mqtt.setKeepAlive(15);
  connectMqtt();
}

void loop() {
  if (!mqtt.connected()) connectMqtt();
  mqtt.loop();

  unsigned long now = millis();
  // 신호 자동 끄기
  if (current == TENSION && now - signalStart > 2000) showSignal(NONE);
  if (current == CRISIS && now - signalStart > 60000) showSignal(NONE);

  // 버튼: "지금 긴장했다" 표시
  bool btn = digitalRead(PIN_BTN);
  if (btn != btnPrev && now - btnDebounce > 50) {
    btnDebounce = now;
    btnPrev = btn;
    if (btn == LOW && sessionState == "running") {
      char buf[64];
      snprintf(buf, sizeof(buf), "{\"ts\":%llu,\"src\":\"button\"}", epochMs());
      mqtt.publish(tMark.c_str(), buf, false);
      ring.setPixelColor(0, ring.Color(255, 255, 255)); ring.show(); delay(120);
      if (current == NONE) fill(0, 0, 0);
    }
  }

  // 조도 10초마다
  if (now - lastLux > 10000) {
    lastLux = now;
    float lx = lux.readLightLevel();
    char buf[64];
    snprintf(buf, sizeof(buf), "{\"ts\":%llu,\"lux\":%.0f}", epochMs(), lx);
    mqtt.publish(tLux.c_str(), buf);
  }
}
