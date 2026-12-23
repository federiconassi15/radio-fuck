#pragma once
#include <GxEPD2_BW.h>
#include <Fonts/FreeSansBold24pt7b.h>
#include <Fonts/FreeSansBold9pt7b.h>
static GxEPD2_BW<GxEPD2_154_D67,200> paper(GxEPD2_154_D67(11,10,9,8));
static int8_t samples[60]={};
static unsigned refreshCount;
static uint32_t lastRefresh,lastSample;
static int oldState=-1;
static void panelInit(){
  pinMode(6,OUTPUT);digitalWrite(6,LOW); // Waveshare EPD3V3 enable
  delay(60);
  SPI.begin(12,-1,13,11);
  paper.init(115200,true,2,false);
  paper.setRotation(PAPER_ROTATION);
  paper.setTextWrap(false);
}
static void small(int x,int y,const String &s,int size=1){
  paper.setFont(nullptr);paper.setTextSize(size);paper.setCursor(x,y);paper.print(s);
}
static void panelUpdate(int r,bool ok,int ch,int csi){
  uint32_t ms=millis();
  int state=(csi==-2)?3:(!r?0:ok?2:1);
  if(ms-lastSample>=1000){
    lastSample=ms;
    memmove(samples,samples+1,59);
    samples[59]=r;
  }
  if(oldState==state && ms-lastRefresh<15000)return;
  if(oldState!=-1 && ms-lastRefresh<4000)return;
  lastRefresh=ms;oldState=state;
  bool full=(refreshCount++%10)==0;
  if(full)paper.setFullWindow();else paper.setPartialWindow(0,0,200,200);
  paper.firstPage();
  do{
    paper.fillScreen(GxEPD_WHITE);
    paper.fillRect(0,0,200,30,GxEPD_BLACK);
    paper.setTextColor(GxEPD_WHITE);
    small(8,8,"RFuck",2);
    small(107,11,state==3?"CHECK CONFIG":state==2?"HUB ONLINE":state==1?"NO HUB ACK":"WI-FI DOWN");
    paper.setTextColor(GxEPD_BLACK);
    small(8,40,"LINK SIGNAL");
    small(131,40,String("CH ")+(ch?String(ch):String("--")));
    paper.setFont(&FreeSansBold24pt7b);paper.setCursor(6,94);paper.print(r?String(r):String("--"));
    paper.setFont(&FreeSansBold9pt7b);paper.setCursor(145,91);paper.print("dBm");
    paper.drawFastHLine(8,107,184,GxEPD_BLACK);
    small(8,115,"RECENT SIGNAL"); small(136,115,"-90 / -30");
    for(int i=1;i<60;i++){
      if(!samples[i]||!samples[i-1])continue;
      int y1=165-constrain((int)samples[i-1]+90,0,60)*35/60;
      int y2=165-constrain((int)samples[i]+90,0,60)*35/60;
      for(int d=0;d<2;d++)paper.drawLine(10+3*(i-1),y1+d,10+3*i,y2+d,GxEPD_BLACK);
    }
    paper.drawFastHLine(8,173,184,GxEPD_BLACK);
    small(8,182,csi>=0?"RSSI + CSI":"RSSI");
    small(106,182,String("ID ")+String(NODE_ID).substring(0,8));
  }while(paper.nextPage());
  paper.powerOff();
}
