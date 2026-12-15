// ESP32 저항 전등 (11/22 추가, 선택 장치)
// 내담자 마음 상태(신뢰 게이지)를 회기 내내 색과 켜진 칸 수로 보여 준다. 숫자·글자는 없다.
// 서버 계산: lab/rules/lamp.py (단계 경계 0·33·50·67·83은 내담자 말투 단계와 같은 값)
//
// 부품: ESP32 DevKit, WS2812(NeoPixel) LED 링 12구(또는 띠 12구), USB 전원
//       피드백 장치(feedback_device)와 따로 두는 것을 권한다. 신호(위기·긴장·질문)와 상태 표시가 한 링에서 섞이지 않게
// 배선: LED DIN → GPIO 5 (330Ω 직렬 권장), 5V → VIN(또는 5V), GND → GND. 링과 ESP32의 GND를 꼭 같이 묶는다
// 라이브러리: WiFiManager(tzapu), PubSubClient, ArduinoJson 7, Adafruit NeoPixel
//
// 토픽
//   구독: lab/{desk}/state   {"stage":"guarded","rgb":[230,40,20],"lit":9,"ring":12,"blink":false,...} (retained)
//         lab/{desk}/session {"state":"idle|check|baseline|running|ended"} (retained)
//   발행: lab/{desk}/status/lamp {"online":true,"fw":"0.1.0"} (retained, LWT = online:false)
//
// 표시
//   running 중: state의 rgb로 lit칸을 켠다(저항이 클수록 많이 켜짐). 바뀔 때 0.8초 동안 부드럽게 바뀐다
//   blink=true(내담자가 마음을 닫음): 1초 간격으로 깜빡임
//   check: 단계 색 다섯 개를 차례로 보여 준다(장치 점검)
//   idle / ended: 끈다. 브로커 연결 중: 보라 희미하게

#include <WiFi.h>
#include <WiFiManager.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Adafruit_NeoPixel.h>
#include <Preferences.h>

#define FW_VERSION "0.1.0"
#define PIN_LED 5
#define PIN_BTN 0              // 보드의 BOOT 버튼. 누른 채 켜면 설정 포털을 연다
#define LED_COUNT 12
#define LED_BRIGHT 30          // 눈부시지 않게(0~255). 상담 화면 옆에서 계속 켜져 있으므로 피드백 장치보다 낮게
#define FADE_MS 800

Adafruit_NeoPixel ring(LED_COUNT, PIN_LED, NEO_GRB + NEO_KHZ800);
WiFiClient net;
PubSubClient mqtt(net);
Preferences prefs;

char brokerHost[40] = "192.168.0.10";
char brokerPort[6] = "1883";
char brokerUser[24] = "lab";
char brokerPass[40] = "";
char deskId[8] = "d01";

String tState, tSession, tStatus;
String sessionState = "idle";

// 목표 상태와 지금 보이는 상태(부드럽게 바꾸기용)
uint8_t tgt[3] = {0, 0, 0}, cur[3] = {0, 0, 0}, from[3] = {0, 0, 0};
int tgtLit = 0, curLit = 0;
bool blinkOn = false;
unsigned long fadeStart = 0;

void paint(const uint8_t c[3], int lit, bool dark) {
  for (int i = 0; i < LED_COUNT; i++) {
    bool on = !dark && i < lit;
    ring.setPixelColor(i, on ? ring.Color(c[0], c[1], c[2]) : 0);
  }
  ring.show();
}

void fillAll(uint8_t r, uint8_t g, uint8_t b) {
  for (int i = 0; i < LED_COUNT; i++) ring.setPixelColor(i, ring.Color(r, g, b));
  ring.show();
}

void setTarget(uint8_t r, uint8_t g, uint8_t b, int lit, bool blink) {
  for (int k = 0; k < 3; k++) from[k] = cur[k];
  tgt[0] = r; tgt[1] = g; tgt[2] = b;
  tgtLit = constrain(lit, 0, LED_COUNT);
  blinkOn = blink;
  fadeStart = millis();
}

void checkPattern() {
  // lab/rules/lamp.py COLORS 순서: 경계 → 망설임 → 조금씩 참여 → 솔직해짐 → 깊이 엶
  const uint8_t cs[5][3] = {{230, 40, 20}, {255, 110, 0}, {200, 200, 0}, {40, 200, 60}, {0, 190, 150}};
  for (int s = 0; s < 5; s++) { paint(cs[s], LED_COUNT, false); delay(500); }
  fillAll(0, 0, 0);
  setTarget(0, 0, 0, 0, false);
  for (int k = 0; k < 3; k++) cur[k] = 0;
  curLit = 0;
}

void onMessage(char* topic, byte* payload, unsigned int len) {
  JsonDocument doc;
  if (deserializeJson(doc, payload, len)) return;
  String t(topic);
  if (t == tSession) {
    sessionState = doc["state"] | "idle";
    if (sessionState == "check") checkPattern();
    if (sessionState == "idle" || sessionState == "ended") setTarget(0, 0, 0, 0, false);
    return;
  }
  if (t == tState) {
    if (sessionState != "running") return;          // 회기 밖의 retained 상태는 보이지 않는다
    JsonArray rgb = doc["rgb"];
    if (rgb.isNull() || rgb.size() < 3) return;
    int lit = doc["lit"] | 0;
    int n = doc["ring"] | LED_COUNT;
    if (n != LED_COUNT && n > 0) lit = (lit * LED_COUNT + n / 2) / n;   // 서버 링 크기와 다르면 비율로 맞춘다
    setTarget(rgb[0], rgb[1], rgb[2], lit, doc["blink"] | false);
  }
}

void saveParams() {
  prefs.begin("lamp", false);
  prefs.putString("host", brokerHost); prefs.putString("port", brokerPort);
  prefs.putString("user", brokerUser); prefs.putString("pass", brokerPass);
  prefs.putString("desk", deskId);
  prefs.end();
}

void loadParams() {
  prefs.begin("lamp", true);
  prefs.getString("host", brokerHost, sizeof(brokerHost));
  prefs.getString("port", brokerPort, sizeof(brokerPort));
  prefs.getString("user", brokerUser, sizeof(brokerUser));
  prefs.getString("pass", brokerPass, sizeof(brokerPass));
  prefs.getString("desk", deskId, sizeof(deskId));
  prefs.end();
}

bool shouldSave = false;

void setupWifi() {
  WiFiManager wm;
  WiFiManagerParameter pHost("host", "MQTT 브로커 주소(실습실 PC IP)", brokerHost, 40);
  WiFiManagerParameter pPort("port", "MQTT 포트", brokerPort, 6);
  WiFiManagerParameter pUser("user", "MQTT 아이디", brokerUser, 24);
  WiFiManagerParameter pPass("pass", "MQTT 비밀번호", brokerPass, 40);
  WiFiManagerParameter pDesk("desk", "책상 ID", deskId, 8);
  wm.addParameter(&pHost); wm.addParameter(&pPort); wm.addParameter(&pUser);
  wm.addParameter(&pPass); wm.addParameter(&pDesk);
  wm.setSaveParamsCallback([]() { shouldSave = true; });
  if (digitalRead(PIN_BTN) == LOW) wm.startConfigPortal("LAB-LAMP");
  else wm.autoConnect("LAB-LAMP");
  if (shouldSave) {
    strlcpy(brokerHost, pHost.getValue(), sizeof(brokerHost));
    strlcpy(brokerPort, pPort.getValue(), sizeof(brokerPort));
    strlcpy(brokerUser, pUser.getValue(), sizeof(brokerUser));
    strlcpy(brokerPass, pPass.getValue(), sizeof(brokerPass));
    strlcpy(deskId, pDesk.getValue(), sizeof(deskId));
    saveParams();
  }
}

void connectMqtt() {
  String willMsg = "{\"online\":false,\"fw\":\"" FW_VERSION "\"}";
  while (!mqtt.connected()) {
    String cid = String("lamp-") + deskId;
    if (mqtt.connect(cid.c_str(), brokerUser, brokerPass, tStatus.c_str(), 1, true, willMsg.c_str())) {
      String online = "{\"online\":true,\"fw\":\"" FW_VERSION "\"}";
      mqtt.publish(tStatus.c_str(), online.c_str(), true);
      mqtt.subscribe(tSession.c_str(), 1);     // session을 먼저: retained state보다 먼저 받아야 회기 밖 상태를 거른다
      mqtt.subscribe(tState.c_str(), 1);
    } else {
      fillAll(20, 0, 20);
      delay(2000);
    }
  }
  fillAll(0, 0, 0);
}

void setup() {
  pinMode(PIN_BTN, INPUT_PULLUP);
  ring.begin();
  ring.setBrightness(LED_BRIGHT);
  fillAll(0, 0, 0);
  loadParams();
  setupWifi();
  String base = String("lab/") + deskId + "/";
  tState = base + "state"; tSession = base + "session"; tStatus = base + "status/lamp";
  mqtt.setServer(brokerHost, atoi(brokerPort));
  mqtt.setCallback(onMessage);
  mqtt.setKeepAlive(15);
  mqtt.setBufferSize(512);   // state 페이로드가 기본 256바이트보다 길 수 있다
  connectMqtt();
}

void loop() {
  if (!mqtt.connected()) connectMqtt();
  mqtt.loop();

  unsigned long now = millis();
  float a = min(1.0f, (now - fadeStart) / (float)FADE_MS);
  for (int k = 0; k < 3; k++) cur[k] = from[k] + (int)((tgt[k] - from[k]) * a);
  if (a >= 1.0f) curLit = tgtLit;
  else curLit = max(curLit, tgtLit);           // 바뀌는 동안 칸이 갑자기 꺼지지 않게
  bool dark = blinkOn && ((now / 1000) % 2 == 1);
  static unsigned long lastPaint = 0;
  if (now - lastPaint > 30) { lastPaint = now; paint(cur, curLit, dark); }
}
