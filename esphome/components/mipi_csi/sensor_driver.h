#pragma once

#ifdef USE_ESP32_VARIANT_ESP32P4

#include <stddef.h>
#include <stdint.h>

#include <esp_err.h>
#include <esp_cam_sensor_types.h>

namespace esphome::mipi_csi {

struct SensorRegister {
  uint16_t address;
  uint8_t value;
};

struct SensorMode {
  const char *name;
  int pixel_format;
  uint16_t width;
  uint16_t height;
  uint8_t fps;
  uint32_t xclk_hz;
  uint32_t mipi_clock_hz;
  uint8_t lane_count;
  bool line_sync_enabled;
  const SensorRegister *registers;
  size_t register_count;
  const SensorRegister *crop_registers;
  size_t crop_register_count;
  bool has_isp;
  uint32_t pixel_clock_hz;
  uint16_t vertical_total_size;
  uint16_t horizontal_total_size;
  uint32_t line_time_ns;
  uint16_t default_gain;
  uint16_t default_exposure;
  int bayer_type;
};

struct SensorConfig {
  const char *name;
  uint8_t sccb_address;
  uint16_t product_id;
  uint16_t product_id_high_register;
  uint16_t product_id_low_register;
  uint16_t software_reset_register;
  uint8_t software_reset_value;
  const SensorRegister *stream_on_registers;
  size_t stream_on_register_count;
  const SensorRegister *stream_off_registers;
  size_t stream_off_register_count;
  uint16_t horizontal_mirror_register;
  uint8_t horizontal_mirror_bit;
  bool horizontal_mirror_enabled;
  uint16_t vertical_flip_register;
  uint8_t vertical_flip_bit;
  bool vertical_flip_enabled;
  uint16_t horizontal_offset_register;
  uint8_t horizontal_offset_value;
  uint16_t vertical_offset_register;
  uint8_t vertical_offset_value;
  const SensorMode *modes;
  size_t mode_count;
};

/// Runs a Python-defined sensor configuration through esp_cam_sensor callbacks.
class SensorDriver final {
 public:
  static esp_cam_sensor_device_t *detect(esp_cam_sensor_config_t *config, const SensorConfig *sensor);

 private:
  static esp_err_t query_formats_(esp_cam_sensor_device_t *device, esp_cam_sensor_format_array_t *formats);
  static esp_err_t query_capability_(esp_cam_sensor_device_t *device, esp_cam_sensor_capability_t *capability);
  static esp_err_t set_format_(esp_cam_sensor_device_t *device, const esp_cam_sensor_format_t *format);
  static esp_err_t get_format_(esp_cam_sensor_device_t *device, esp_cam_sensor_format_t *format);
  static esp_err_t ioctl_(esp_cam_sensor_device_t *device, uint32_t command, void *argument);
  static esp_err_t delete_(esp_cam_sensor_device_t *device);
};

}  // namespace esphome::mipi_csi

#endif  // USE_ESP32_VARIANT_ESP32P4
