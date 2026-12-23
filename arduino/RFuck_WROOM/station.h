#pragma once
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_wifi.h>
#include <psa/crypto.h>
#include "settings.h"

static WiFiUDP udp;
static IPAddress hub;
static psa_key_id_t signingKey;
static const uint16_t port = 7433;
static uint32_t lastAck, lastJoin, lastReport;
static bool acknowledged, wasUp;
static int txLimit=-1, lastCsi=-1;

static String signature(const String &message) {
  uint8_t bytes[32];
  size_t len=0;
  if (psa_mac_compute(signingKey,PSA_ALG_HMAC(PSA_ALG_SHA_256),
      (const uint8_t*)message.c_str(),message.length(),bytes,sizeof bytes,&len)!=PSA_SUCCESS || len!=32) return "";
  const char *hex="0123456789abcdef";
  char out[65]={};
  for (int i=0;i<32;i++) {out[i*2]=hex[bytes[i]>>4];out[i*2+1]=hex[bytes[i]&15];}
  return String(out);
}
static bool initKey() {
  if (psa_crypto_init()!=PSA_SUCCESS) return false;
  psa_key_attributes_t a=PSA_KEY_ATTRIBUTES_INIT;
  psa_set_key_type(&a,PSA_KEY_TYPE_HMAC);
  psa_set_key_usage_flags(&a,PSA_KEY_USAGE_SIGN_MESSAGE);
  psa_set_key_algorithm(&a,PSA_ALG_HMAC(PSA_ALG_SHA_256));
  bool ok=psa_import_key(&a,(const uint8_t*)NODE_KEY,strlen(NODE_KEY),&signingKey)==PSA_SUCCESS;
  psa_reset_key_attributes(&a);
  return ok;
}

// Only the associated AP's link. No promiscuous mode or raw frames are stored.
#if CONFIG_ESP_WIFI_CSI_ENABLED
static portMUX_TYPE mux=portMUX_INITIALIZER_UNLOCKED;
static uint8_t bssid[6];
static int prevLevel[24];
static bool prior=false;
static unsigned totalDelta=0,frames=0;
static void csiReceived(void*,wifi_csi_info_t *info) {
  if(!info || !info->buf || info->len<64 || memcmp(info->mac,bssid,6)!=0) return;
  int level[24],norm=0,delta=0;
  for(int j=0;j<24;j++){
    int i=8+j*2;
    level[j]=abs((int)info->buf[i])+abs((int)info->buf[i+1]);
    norm+=level[j];
  }
  if(norm<24)return;
  for(int j=0;j<24;j++){
    int scaled=level[j]*2400/norm;
    delta+=abs(scaled-prevLevel[j]); prevLevel[j]=scaled;
  }
  if(prior){
    portENTER_CRITICAL(&mux);
    totalDelta+=min(10000,delta*100/24);frames++;
    portEXIT_CRITICAL(&mux);
  }
  prior=true;
}
static void startCsi(){
  wifi_ap_record_t ap={};
  if(esp_wifi_sta_get_ap_info(&ap)!=ESP_OK)return;
  esp_wifi_set_csi(false);
  memcpy(bssid,ap.bssid,6);
  prior=false;
  wifi_csi_config_t cfg={};
#if CONFIG_IDF_TARGET_ESP32C5 || CONFIG_IDF_TARGET_ESP32C6
  cfg.enable=1;cfg.acquire_csi_legacy=1;cfg.acquire_csi_ht20=1;cfg.acquire_csi_ht40=1;
#else
  cfg.lltf_en=true;cfg.channel_filter_en=true;
#endif
  bool ok=esp_wifi_set_csi_config(&cfg)==ESP_OK &&
          esp_wifi_set_csi_rx_cb(csiReceived,nullptr)==ESP_OK && esp_wifi_set_csi(true)==ESP_OK;
  Serial.println(ok?"CSI enabled":"RSSI only (CSI unavailable)");
}
static int readCsi(){
  portENTER_CRITICAL(&mux);
  int result=frames>=2 ? int(totalDelta/frames) : -1;
  frames=totalDelta=0;
  portEXIT_CRITICAL(&mux);
  return result;
}
#else
static void startCsi(){Serial.println("RSSI only (core has CSI disabled)");}
static int readCsi(){return -1;}
#endif

#ifdef RF_PAPER
#include "panel.h"
#else
static void panelInit(){}
static void panelUpdate(int,bool,int,int){}
#endif
static String exchange(const String &msg,int n){
  if(!udp.beginPacket(hub,port))return "";
  udp.write((const uint8_t*)msg.c_str(),msg.length());
  if(!udp.endPacket())return "";
  uint32_t started=millis();
  while(millis()-started<360){
    int len=udp.parsePacket();
    if(len){
      char buf[66]={};
      bool matches=udp.remoteIP()==hub && udp.remotePort()==port && len==n;
      int count=udp.read((uint8_t*)buf,sizeof(buf)-1);
      if(matches && count==n)return String(buf);
    }
    delay(3);
  }
  return "";
}
static void stationInit(){
  Serial.begin(115200);
  panelInit();
  if(strlen(NODE_ID)!=12 || strlen(NODE_KEY)!=64 || !hub.fromString(HUB_IP) || !initKey()){
    Serial.println("Check settings.h / pairing key");
    panelUpdate(0,false,0,-2);
    while(true)delay(1000);
  }
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.setSleep(false);
  WiFi.begin(WIFI_NAME,WIFI_PASSWORD);
  lastJoin=millis();
}
static void stationLoop(){
  delay(8);
  if(WiFi.status()!=WL_CONNECTED){
    if(wasUp){udp.stop();wasUp=false;acknowledged=false;}
    if(millis()-lastJoin>15000){lastJoin=millis();WiFi.reconnect();}
    panelUpdate(0,false,0,-1);
    return;
  }
  if(!wasUp){
    if(!udp.begin(17433)){delay(500);return;}
    wasUp=true;
    esp_wifi_set_ps(WIFI_PS_NONE);
    // Keep the associated regulatory domain and factory PHY ceiling.
    int8_t power;
    wifi_country_t country={};
    if(esp_wifi_get_country(&country)==ESP_OK && country.max_tx_power>=2){
      int ceiling=min(20,(int)country.max_tx_power);
#ifdef CONFIG_ESP_PHY_MAX_WIFI_TX_POWER
      ceiling=min(ceiling,(int)CONFIG_ESP_PHY_MAX_WIFI_TX_POWER);
#endif
      if(esp_wifi_set_max_tx_power(ceiling*4)!=ESP_OK)Serial.println("Using driver TX control");
    }
    if(esp_wifi_get_max_tx_power(&power)==ESP_OK)txLimit=power;
    startCsi();
  }
  if(millis()-lastReport<1000)return;
  lastReport=millis();
  int rssi=WiFi.RSSI(),channel=WiFi.channel();
  lastCsi=readCsi();
  String nonce=exchange(String("Q ")+NODE_ID,24);
  if(nonce.length()==24){
    String data=String(NODE_ID)+" "+nonce+" "+rssi+" "+channel+" "+lastCsi+" "+txLimit;
    String sig=signature(data);
    if(sig.length()==64){
      String reply=exchange(data+" "+sig,64);
      if(reply.length()==64 && reply==signature("ok "+nonce)){lastAck=millis();acknowledged=true;}
    }
  }
  bool online=acknowledged && millis()-lastAck<6000;
  Serial.printf("RSSI %d dBm | CH %d | CSI %d | TX ceiling %.2f dBm | %s\n",rssi,channel,lastCsi,txLimit/4.0,online?"ACK":"waiting");
  panelUpdate(rssi,online,channel,lastCsi);
}
