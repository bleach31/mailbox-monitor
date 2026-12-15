#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <esp_camera.h>
#include <esp_sleep.h>
#include <esp_timer.h>
#include <driver/gpio.h>
#include <esp_sntp.h>
#include <atomic>
#include <algorithm>
#include <time.h>
#include <sys/time.h>
#include "schedule.h"
#include "cycle.h"
#include "rtc_codec.h"
#include "esp32_ports.h"
#if __has_include("local_config.h")
#include "local_config.h"
#else
#include "local_config.example.h"
#endif

namespace {
constexpr int HOLD=33, RTC=0x51, BAT=38, GROVE_LED=13;
constexpr int JST_SECONDS=9*3600;
constexpr uint32_t BUDGET_MS=mailbox::active_budget_ms;
constexpr int MAX_JPEG=512*1024;
#if defined(MAILBOX_TEST_MODE) && MAILBOX_TEST_MODE
constexpr bool test_mode=true;
#else
constexpr bool test_mode=false;
#endif
constexpr uint32_t recovery_minutes=test_mode ? 1 : 15;
constexpr uint32_t recovery_seconds=recovery_minutes*60;
uint64_t fallback_us=uint64_t(recovery_seconds)*1000000ULL;
bool rtc_armed=false;
time_t wake_at=0;
esp_timer_handle_t deadline_timer=nullptr;
std::atomic<bool> sleep_claimed{false};
uint32_t forced_sleep_seconds=recovery_seconds;
uint32_t deadline_started_ms=0;

uint8_t bcd(int n){return mailbox::bcd_encode(n);}
int dec(uint8_t n){return mailbox::bcd_decode(n);}
bool read_reg(uint8_t reg,uint8_t* data,size_t count){
  Wire.beginTransmission(RTC); Wire.write(reg);
  if(Wire.endTransmission(false)!=0) return false;
  if(Wire.requestFrom(uint8_t(RTC),uint8_t(count))!=count) return false;
  for(size_t i=0;i<count;i++) data[i]=Wire.read();
  return true;
}
bool write_reg(uint8_t reg,const uint8_t* data,size_t count){
  Wire.beginTransmission(RTC);Wire.write(reg);Wire.write(data,count);
  return Wire.endTransmission()==0;
}
bool reg(uint8_t address,uint8_t val){return write_reg(address,&val,1);}

bool rtc_time(time_t& out){
  uint8_t r[7];
  if(!read_reg(2,r,7)||!mailbox::rtc_registers_valid(r)) return false;
  tm t{};
  t.tm_sec=dec(r[0]&0x7f);t.tm_min=dec(r[1]&0x7f);t.tm_hour=dec(r[2]&0x3f);
  t.tm_mday=dec(r[3]&0x3f);t.tm_mon=dec(r[5]&0x1f)-1;t.tm_year=100+dec(r[6]);
  if((r[5]&0x80)||t.tm_year<124||t.tm_mon<0||t.tm_mon>11||t.tm_mday<1||t.tm_mday>31||
     t.tm_hour>23||t.tm_min>59||t.tm_sec>59) return false;
  const tm requested=t;
  out=mktime(&t);
  tm check{};gmtime_r(&out,&check);
  return check.tm_year==requested.tm_year && check.tm_mon==requested.tm_mon &&
         check.tm_mday==requested.tm_mday && check.tm_hour==requested.tm_hour &&
         check.tm_min==requested.tm_min && check.tm_sec==requested.tm_sec;
}
bool write_clock(time_t now){
  tm t{};
  if(!gmtime_r(&now,&t)||t.tm_year<124||t.tm_year>199) return false;
  uint8_t r[]={bcd(t.tm_sec),bcd(t.tm_min),bcd(t.tm_hour),bcd(t.tm_mday),
              uint8_t(t.tm_wday),bcd(t.tm_mon+1),bcd(t.tm_year%100)};
  if(!write_reg(2,r,sizeof(r))) return false;
  time_t observed=0;
  return rtc_time(observed)&&observed>=now&&observed-now<=2;
}
bool arm_relative(){
  // BM8563 1-minute countdown, used only for invalid RTC recovery.
  rtc_armed=false;wake_at=0;fallback_us=uint64_t(recovery_seconds)*1000000ULL;
  uint8_t verify=0;
  rtc_armed=reg(1,0)&&reg(0x0e,0)&&reg(0x0f,uint8_t(recovery_minutes))&&reg(1,1)&&reg(0x0e,0x83)&&
            read_reg(0x0e,&verify,1)&&verify==0x83;
  return rtc_armed;
}
time_t next_capture(time_t now){
  if(test_mode) return mailbox::next_test_capture(now);
  time_t local=now+JST_SECONDS;tm t{};gmtime_r(&local,&t);
  int minutes=t.tm_hour*60+t.tm_min;
  return now-t.tm_sec+60*mailbox::next_slot_minutes(minutes);
}
bool arm_next(time_t now){
  time_t next=next_capture(now);tm t{};gmtime_r(&next,&t);
  // Date and weekday disabled: the next matching HH:MM is <24h away.
  uint8_t alarm[]={bcd(t.tm_min),bcd(t.tm_hour),0x80,0x80}, verify[4];
  fallback_us=uint64_t(next-now)*1000000ULL;
  wake_at=next;rtc_armed=false;
  uint8_t status=0;
  rtc_armed=reg(1,0)&&reg(0x0e,0)&&write_reg(9,alarm,4)&&
         read_reg(9,verify,4)&&memcmp(alarm,verify,4)==0&&reg(1,2)&&
         read_reg(1,&status,1)&&(status&2);
  return rtc_armed;
}
void enter_sleep(uint64_t delay_us,bool release){
  // Also extinguish the lamp if the asynchronous deadline interrupts capture.
  digitalWrite(GROVE_LED,LOW);
  // Only the winning path may change the latch or sleep configuration.
  esp_sleep_enable_timer_wakeup(delay_us);
  if(release){
    digitalWrite(HOLD,LOW);
  }else{
    digitalWrite(HOLD,HIGH);
    gpio_hold_en(GPIO_NUM_33);
    gpio_deep_sleep_hold_en();
  }
  esp_deep_sleep_start();
}
void sleep_now(){
  if(sleep_claimed.exchange(true)){
    // The deadline callback owns power; never compete with it.
    for(;;) delay(10);
  }
  uint64_t delay_us=fallback_us;
  const time_t now=time(nullptr);
  if(wake_at && now>0 && wake_at>now) delay_us=uint64_t(wake_at-now)*1000000ULL;
  enter_sleep(delay_us,rtc_armed);
}
void deadline(void*){
  if(sleep_claimed.exchange(true)) return;
  // RTC may be half-programmed, so the deadline must NEVER release power.
  // Only use a monotonic snapshot made before arming this callback.
  const uint32_t elapsed=(millis()-deadline_started_ms)/1000;
  const uint32_t seconds=forced_sleep_seconds>elapsed ? forced_sleep_seconds-elapsed : 1;
  enter_sleep(uint64_t(seconds)*1000000ULL,false);
}
bool start_deadline(){
  // Capture a stable fallback before any concurrent deadline can fire.
  const time_t now=time(nullptr);
  forced_sleep_seconds=(wake_at>now && now>0) ? uint32_t(wake_at-now) : recovery_seconds;
  deadline_started_ms=millis();
  esp_timer_create_args_t args{};
  args.callback=deadline;args.name="capture_budget";
  return esp_timer_create(&args,&deadline_timer)==ESP_OK &&
         esp_timer_start_once(deadline_timer,uint64_t(BUDGET_MS)*1000)==ESP_OK;
}
void stop_deadline(){
  if(deadline_timer){esp_timer_stop(deadline_timer);esp_timer_delete(deadline_timer);deadline_timer=nullptr;}
}
int battery_mv(){
  int samples[5];
  for(auto& mv:samples){mv=int(analogReadMilliVolts(BAT)/0.661);delay(5);}
  std::sort(samples,samples+5);
  return samples[2];
}
void low_battery_shutdown_now(){
  if(sleep_claimed.exchange(true)){for(;;) delay(10);}
  stop_deadline();
  digitalWrite(GROVE_LED,LOW);
  // Independent attempts: stop countdown and clear interrupt enables/flags.
  const bool timer_ok=reg(0x0e,0);
  const bool status_ok=reg(1,0);
  uint8_t timer=0xff,status=0xff;
  const bool timer_read=read_reg(0x0e,&timer,1);
  const bool status_read=read_reg(1,&status,1);
  const bool disarmed=timer_ok&&status_ok&&timer_read&&status_read&&!(timer&0x80)&&!(status&0x1f);
  rtc_armed=false;wake_at=0;
  Serial.println(disarmed ? "LOW BATTERY: RTC disabled; charge and restart" :
                            "LOW BATTERY: RTC disable unconfirmed; sleeping without ESP wake");
  esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_ALL);
  digitalWrite(HOLD,LOW);
  gpio_hold_en(GPIO_NUM_33);
  gpio_deep_sleep_hold_en();
  esp_deep_sleep_start();
}
bool valid_slot(time_t now,char* slot,size_t size){
  time_t local=now+JST_SECONDS;tm t{};gmtime_r(&local,&t);
  if(!mailbox::scheduled_second(t.tm_hour*3600+t.tm_min*60+t.tm_sec)) return false;
  t.tm_min=0;t.tm_sec=0;
  char date[32];strftime(date,sizeof(date),"%Y-%m-%dT%H:%M:%S",&t);
  snprintf(slot,size,"%s+09:00",date);
  return true;
}

// OV3660 register values, not gainceiling_t ordinal values. Preserve higher
// driver defaults rather than accidentally lowering the gain/exposure ceiling.
void raise_ceiling(sensor_t* s,int reg,int mask,int target){
  const int before=s->get_reg(s,reg,mask);
  if(before<0){Serial.printf("Camera register %04x read failed\n",reg);return;}
  const int desired=before>target ? before : target;
  if(desired!=before && s->set_reg(s,reg,mask,desired)!=0){
    Serial.printf("Camera register %04x write failed\n",reg);return;
  }
  const int after=s->get_reg(s,reg,mask);
  Serial.printf("Camera register %04x: %d -> %d (target %d)\n",reg,before,after,desired);
}
void tune_low_light(sensor_t* s){
  if(s->id.PID!=OV3660_PID) return;
  // 0xF8 = 15.5x analogue gain. Avoid the generic enum/raw-register mismatch.
  raise_ceiling(s,0x3a18,0x3ff,0xf8);
  // Allow night-mode exposure up to four normal frame periods. Keep the
  // existing sensor timing and any already-higher limits; no manual exposure.
  const int vts=s->get_reg(s,0x380e,0xffff);
  if(vts>0 && vts<=0x3000){
    const int limit=vts<=0xc00 ? vts*4 : 0x3000;
    raise_ceiling(s,0x3a02,0xffff,limit);
    raise_ceiling(s,0x3a14,0xffff,limit);
  }
  if(s->set_ae_level(s,2)!=0) Serial.println("Camera AE target unchanged");
  if(s->set_raw_gma(s,1)!=0) Serial.println("Camera gamma unchanged");
  if(s->set_bpc(s,1)!=0) Serial.println("Camera black pixel correction unavailable");
  if(s->set_wpc(s,1)!=0) Serial.println("Camera white pixel correction unavailable");
  // Keep auto noise reduction: a strong fixed filter can erase faint edges.
}
bool camera_start(){
  camera_config_t c{};
  c.pin_pwdn=-1;c.pin_reset=15;c.pin_xclk=27;c.pin_sccb_sda=25;c.pin_sccb_scl=23;
  c.pin_d7=19;c.pin_d6=36;c.pin_d5=18;c.pin_d4=39;c.pin_d3=5;c.pin_d2=34;c.pin_d1=35;c.pin_d0=32;
  c.pin_vsync=22;c.pin_href=26;c.pin_pclk=21;c.xclk_freq_hz=20000000;
  c.ledc_timer=LEDC_TIMER_0;c.ledc_channel=LEDC_CHANNEL_0;
  c.pixel_format=PIXFORMAT_JPEG;c.frame_size=FRAMESIZE_VGA;c.jpeg_quality=16;
  c.fb_count=1;c.fb_location=CAMERA_FB_IN_PSRAM;c.grab_mode=CAMERA_GRAB_WHEN_EMPTY;
  if(esp_camera_init(&c)!=ESP_OK) return false;
  sensor_t* s=esp_camera_sensor_get();
  if(!s||s->set_exposure_ctrl(s,1)||s->set_gain_ctrl(s,1)||s->set_aec2(s,1)){
    esp_camera_deinit();return false;
  }
  tune_low_light(s);
  return true;
}
bool remaining(uint32_t start,uint32_t min_ms){return mailbox::within_budget(millis()-start,min_ms);}
void upload(camera_fb_t* fb,const char* slot,uint32_t start){
  if(!fb||fb->len>MAX_JPEG||fb->len==0) return;
  for(int attempt=0;attempt<mailbox::max_attempts&&remaining(start,1000);attempt++){
    WiFiClientSecure tls;tls.setCACert(ROOT_CA);tls.setHandshakeTimeout(5);
    HTTPClient http;http.setConnectTimeout(4000);http.setTimeout(5000);
    http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
    if(!http.begin(tls,CAPTURE_URL)) return;
    http.addHeader("Authorization",String("Bearer ")+DEVICE_TOKEN);
    http.addHeader("Content-Type","image/jpeg");
    if(slot) http.addHeader("X-Capture-Slot",slot);
    else http.addHeader("X-Capture-Mode","manual");
    const int mv=battery_mv();
    if(!mailbox::battery_safe_mv(mv)){http.end();low_battery_shutdown_now();return;}
    http.addHeader("X-Battery-Mv",String(mv));
    http.addHeader("X-Rssi",String(WiFi.RSSI()));
    int code=http.POST(fb->buf,fb->len);http.end();
    Serial.printf("Capture HTTP: %d\n",code);
    if(code>=200&&code<300) return;
    if(!mailbox::retryable_http(code)) return;
    delay(100);
  }
}
}

namespace mailbox {
void Esp32Ports::initialize(){
  pinMode(HOLD,OUTPUT);digitalWrite(HOLD,HIGH);
  gpio_hold_dis(GPIO_NUM_33);gpio_deep_sleep_hold_dis();
  pinMode(GROVE_LED,OUTPUT);digitalWrite(GROVE_LED,LOW);
  Serial.begin(115200);
  setenv("TZ","UTC0",1);tzset();
  Wire.begin(12,14);Wire.setTimeOut(100);
  analogSetPinAttenuation(BAT,ADC_11db);
}
bool Esp32Ports::battery_safe(){
  const int mv=battery_mv();
  Serial.printf("Battery: %d mV\n",mv);
  return battery_safe_mv(mv);
}
void Esp32Ports::low_battery_shutdown(){low_battery_shutdown_now();}
bool Esp32Ports::manual_wake(){
  if(test_mode){Serial.println("TEST MODE: one-minute manual capture");return true;}
  // BM8563 AF/TF are latched until cleared by arm_next/arm_recovery.
  // GPIO37 has no reliable pull-up on this board; do not infer button state
  // from a floating pin or enable a level-triggered deep-sleep wake on it.
  uint8_t status=0;
  bool manual=esp_sleep_get_wakeup_cause()==ESP_SLEEP_WAKEUP_UNDEFINED &&
              read_reg(1,&status,1) && !(status&0x0c);
  Serial.println(manual ? "Manual capture" : "Scheduled/recovery wake");
  return manual;
}
bool Esp32Ports::read_clock(time_t& now){return rtc_time(now);}
void Esp32Ports::set_system_clock(time_t now){timeval tv{now,0};settimeofday(&tv,nullptr);}
bool Esp32Ports::arm_next(time_t now){return ::arm_next(now);}
void Esp32Ports::arm_recovery(){arm_relative();}
bool Esp32Ports::scheduled(time_t now){char slot[40];return valid_slot(now,slot,sizeof(slot));}
bool Esp32Ports::configured(){
  return WIFI_SSID[0] && strlen(DEVICE_TOKEN)>=24 && ROOT_CA[0] && strncmp(CAPTURE_URL,"https://",8)==0;
}
uint32_t Esp32Ports::monotonic_ms(){return millis();}
bool Esp32Ports::start_deadline(){return ::start_deadline();}
void Esp32Ports::stop_deadline(){::stop_deadline();}
bool Esp32Ports::connect(uint32_t start){
  WiFi.mode(WIFI_STA);WiFi.persistent(false);WiFi.begin(WIFI_SSID,WIFI_PASSWORD);
  while(WiFi.status()!=WL_CONNECTED&&remaining(start,22000)){
    if(!battery_safe_mv(battery_mv())){low_battery_shutdown_now();return false;}
    delay(100);
  }
  return WiFi.status()==WL_CONNECTED;
}
bool Esp32Ports::synchronize(bool valid,uint32_t start){
  configTime(0,0,"ntp.nict.jp","pool.ntp.org");
  const uint32_t sync_start=millis();
  bool synced=false;
  do {
    if(sntp_get_sync_status()==SNTP_SYNC_STATUS_COMPLETED){synced=true;break;}
    if(millis()-sync_start>=(valid?2000U:7000U)||!remaining(start,15000)) break;
    delay(100);
  } while(true);
  // Prevent a late asynchronous correction during slot selection or RTC commit.
  esp_sntp_stop();
  return synced || valid;
}
time_t Esp32Ports::system_clock(){return time(nullptr);}
bool Esp32Ports::write_clock(time_t now){return ::write_clock(now);}
void Esp32Ports::capture_and_upload(time_t now,uint32_t start,bool manual){
  char slot[40];
  if((!manual && !valid_slot(now,slot,sizeof(slot)))||!remaining(start,1000)) return;
  // External Grove LED (GPIO13, active high), illuminate before sensor initialization
  // so automatic exposure converges with the same light as the final frame.
  digitalWrite(GROVE_LED,HIGH);
  if(!camera_start()) {digitalWrite(GROVE_LED,LOW);return;}
  // Discard initial frames while AE/AGC converges, but preserve time for
  // TLS/upload. Use the last valid frame instead of taking an extra frame.
  const uint32_t settle_start=millis();
  constexpr uint32_t settle_ms=2500;
  constexpr uint32_t upload_reserve_ms=10000;
  camera_fb_t* fb=nullptr;
  int frames=0;
  while(remaining(start,upload_reserve_ms)){
    if(!battery_safe_mv(battery_mv())){low_battery_shutdown_now();return;}
    fb=esp_camera_fb_get();
    if(!fb) break;
    ++frames;
    if((frames>=3 && millis()-settle_start>=settle_ms) ||
       !remaining(start,upload_reserve_ms+2000)) break;
    esp_camera_fb_return(fb);fb=nullptr;
  }
  if(!fb && remaining(start,upload_reserve_ms)){
    if(!battery_safe_mv(battery_mv())){low_battery_shutdown_now();return;}
    fb=esp_camera_fb_get();
  }
  // No light is needed while logging, uploading or retrying the JPEG.
  digitalWrite(GROVE_LED,LOW);
  if(!battery_safe_mv(battery_mv())){low_battery_shutdown_now();return;}
  if(fb){
    sensor_t* s=esp_camera_sensor_get();
    if(s && s->id.PID==OV3660_PID){
      const int gain=s->get_reg(s,0x350a,0x3ff);
      const int exposure=s->get_reg(s,0x3500,0xfffff);
      Serial.printf("Camera frames=%d settle=%lu ms gain_raw=%d exposure_raw=%d JPEG=%u bytes\n",
                    frames,static_cast<unsigned long>(millis()-settle_start),gain,exposure,static_cast<unsigned>(fb->len));
    }
    upload(fb,manual ? nullptr : slot,start);
    esp_camera_fb_return(fb);
  }
  esp_camera_deinit();
}
void Esp32Ports::disconnect(){WiFi.disconnect(true);}
void Esp32Ports::sleep(){sleep_now();}
}
