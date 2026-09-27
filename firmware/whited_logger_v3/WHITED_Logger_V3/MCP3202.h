#pragma once
#include <Arduino.h>
#include <SPI.h>
// Minimal explicit MCP3202 transactions; avoids an unspecified external library.
class MCP3202 {
  uint8_t cs;
public:
  explicit MCP3202(uint8_t pin):cs(pin){}
  void begin(){pinMode(cs,OUTPUT);digitalWrite(cs,HIGH);}
  uint16_t readChannel(uint8_t channel) {
    SPI.beginTransaction(SPISettings(500000,MSBFIRST,SPI_MODE0));
    digitalWrite(cs,LOW);
    SPI.transfer(0x01);
    uint8_t hi=SPI.transfer(channel?0xE0:0xA0);
    uint8_t lo=SPI.transfer(0);
    digitalWrite(cs,HIGH);SPI.endTransaction();
    return ((hi&0x0F)<<8)|lo;
  }
};
