#include "sensor_driver.h"

#ifdef USE_ESP32_VARIANT_ESP32P4

#include <algorithm>

#include <driver/gpio.h>
#include <esp_cam_sensor.h>
#include <esp_check.h>
#include <esp_err.h>
#include <esp_log.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

#include "esphome/core/helpers.h"
#include "esphome/core/log.h"

namespace esphome::mipi_csi {

ESPHOME_LOG_TAG(TAG, "mipi_csi.sensor");

struct SensorInstance {
  esp_cam_sensor_device_t device;
  const SensorConfig *config;
  RAMUniquePtr<esp_cam_sensor_format_t[]> formats;
  RAMUniquePtr<esp_cam_sensor_isp_info_t[]> isp_info;
};

static SensorInstance *instance(esp_cam_sensor_device_t *device) { return reinterpret_cast<SensorInstance *>(device); }

static esp_err_t read_register(esp_sccb_io_handle_t handle, uint16_t address, uint8_t *value) {
  return esp_sccb_transmit_receive_reg_a16v8(handle, address, value);
}

static esp_err_t write_register(esp_sccb_io_handle_t handle, uint16_t address, uint8_t value) {
  return esp_sccb_transmit_reg_a16v8(handle, address, value);
}

static esp_err_t write_registers(esp_sccb_io_handle_t handle, const SensorRegister *registers, size_t count) {
  for (size_t i = 0; i < count; i++) {
    esp_err_t err = write_register(handle, registers[i].address, registers[i].value);
    if (err != ESP_OK) {
      ESP_LOGE(TAG, "Register write failed at 0x%04x", registers[i].address);
      return err;
    }
  }
  return ESP_OK;
}

static esp_err_t set_register_bit(esp_cam_sensor_device_t *device, uint16_t address, uint8_t bit, bool enabled) {
  uint8_t value;
  esp_err_t err = read_register(device->sccb_handle, address, &value);
  if (err != ESP_OK) {
    return err;
  }
  value = (value & ~(1U << bit)) | ((enabled ? 1U : 0U) << bit);
  return write_register(device->sccb_handle, address, value);
}

static esp_err_t pulse_reset(esp_cam_sensor_device_t *device) {
  if (device->reset_pin < 0) {
    return ESP_OK;
  }
  gpio_set_level(device->reset_pin, 0);
  vTaskDelay(pdMS_TO_TICKS(10));
  gpio_set_level(device->reset_pin, 1);
  vTaskDelay(pdMS_TO_TICKS(10));
  return ESP_OK;
}

static esp_err_t power_on(esp_cam_sensor_device_t *device) {
  if (device->pwdn_pin >= 0) {
    gpio_config_t config = {.pin_bit_mask = 1ULL << device->pwdn_pin, .mode = GPIO_MODE_OUTPUT};
    ESP_RETURN_ON_ERROR(gpio_config(&config), TAG, "configure power-down pin failed");
    gpio_set_level(device->pwdn_pin, 1);
    vTaskDelay(pdMS_TO_TICKS(10));
    gpio_set_level(device->pwdn_pin, 0);
    vTaskDelay(pdMS_TO_TICKS(10));
  }
  if (device->reset_pin >= 0) {
    gpio_config_t config = {.pin_bit_mask = 1ULL << device->reset_pin, .mode = GPIO_MODE_OUTPUT};
    ESP_RETURN_ON_ERROR(gpio_config(&config), TAG, "configure reset pin failed");
    gpio_set_level(device->reset_pin, 0);
    vTaskDelay(pdMS_TO_TICKS(10));
    gpio_set_level(device->reset_pin, 1);
    vTaskDelay(pdMS_TO_TICKS(10));
  }
  return ESP_OK;
}

static esp_err_t set_stream(esp_cam_sensor_device_t *device, bool enabled) {
  const SensorConfig *config = instance(device)->config;
  const auto *registers = enabled ? config->stream_on_registers : config->stream_off_registers;
  const size_t count = enabled ? config->stream_on_register_count : config->stream_off_register_count;
  esp_err_t err = write_registers(device->sccb_handle, registers, count);
  if (err == ESP_OK) {
    device->stream_status = enabled;
  }
  return err;
}

static esp_err_t get_sensor_id(esp_cam_sensor_device_t *device, esp_cam_sensor_id_t *id) {
  const SensorConfig *config = instance(device)->config;
  uint8_t high, low;
  esp_err_t err = read_register(device->sccb_handle, config->product_id_high_register, &high);
  if (err == ESP_OK) {
    err = read_register(device->sccb_handle, config->product_id_low_register, &low);
  }
  if (err == ESP_OK) {
    id->pid = (static_cast<uint16_t>(high) << 8) | low;
  }
  return err;
}

esp_cam_sensor_device_t *SensorDriver::detect(esp_cam_sensor_config_t *config, const SensorConfig *sensor) {
  if (config == nullptr || sensor == nullptr || config->sensor_port != ESP_CAM_SENSOR_MIPI_CSI ||
      sensor->mode_count == 0) {
    return nullptr;
  }

  auto context = RAMAllocator<SensorInstance>().make_unique();
  if (context == nullptr) {
    ESP_LOGE(TAG, "No memory for sensor device");
    return nullptr;
  }
  context->formats = RAMAllocator<esp_cam_sensor_format_t>().make_unique_array_for_overwrite(sensor->mode_count);
  context->isp_info = RAMAllocator<esp_cam_sensor_isp_info_t>().make_unique_array_for_overwrite(sensor->mode_count);
  if (context->formats == nullptr || context->isp_info == nullptr) {
    ESP_LOGE(TAG, "No memory for sensor formats");
    return nullptr;
  }
  std::fill_n(context->formats.get(), sensor->mode_count, esp_cam_sensor_format_t{});
  std::fill_n(context->isp_info.get(), sensor->mode_count, esp_cam_sensor_isp_info_t{});

  context->config = sensor;
  auto *device = &context->device;
  device->name = const_cast<char *>(sensor->name);
  device->sccb_handle = config->sccb_handle;
  device->xclk_pin = config->xclk_pin;
  device->reset_pin = config->reset_pin;
  device->pwdn_pin = config->pwdn_pin;
  device->sensor_port = config->sensor_port;

  for (size_t i = 0; i < sensor->mode_count; i++) {
    const SensorMode &mode = sensor->modes[i];
    auto &format = context->formats[i];
    format.name = mode.name;
    format.format = static_cast<decltype(format.format)>(mode.pixel_format);
    format.port = ESP_CAM_SENSOR_MIPI_CSI;
    format.xclk = mode.xclk_hz;
    format.width = mode.width;
    format.height = mode.height;
    format.regs = const_cast<SensorRegister *>(mode.registers);
    format.regs_size = mode.register_count;
    format.fps = mode.fps;
    format.isp_info = nullptr;
    format.mipi_info = {
        .mipi_clk = mode.mipi_clock_hz,
        .lane_num = mode.lane_count,
        .line_sync_en = mode.line_sync_enabled,
    };
    format.reserved = nullptr;
    if (mode.has_isp) {
      auto &isp_info = context->isp_info[i];
      isp_info.isp_v1_info.version = SENSOR_ISP_INFO_VERSION_DEFAULT;
      isp_info.isp_v1_info.pclk = mode.pixel_clock_hz;
      isp_info.isp_v1_info.vts = mode.vertical_total_size;
      isp_info.isp_v1_info.hts = mode.horizontal_total_size;
      isp_info.isp_v1_info.tline_ns = mode.line_time_ns;
      isp_info.isp_v1_info.gain_def = mode.default_gain;
      isp_info.isp_v1_info.exp_def = mode.default_exposure;
      isp_info.isp_v1_info.bayer_type = static_cast<decltype(isp_info.isp_v1_info.bayer_type)>(mode.bayer_type);
      format.isp_info = &isp_info;
    }
  }

  static const esp_cam_sensor_ops_t ops{
      .query_support_formats = SensorDriver::query_formats_,
      .query_support_capability = SensorDriver::query_capability_,
      .set_format = SensorDriver::set_format_,
      .get_format = SensorDriver::get_format_,
      .priv_ioctl = SensorDriver::ioctl_,
      .del = SensorDriver::delete_,
  };
  device->ops = &ops;
  device->cur_format = &context->formats[0];

  if (power_on(device) != ESP_OK || get_sensor_id(device, &device->id) != ESP_OK ||
      device->id.pid != sensor->product_id) {
    ESP_LOGW(TAG, "Probe failed for %s (PID 0x%04x)", sensor->name, device->id.pid);
    return nullptr;
  }
  ESP_LOGI(TAG, "Detected %s (PID 0x%04x)", sensor->name, device->id.pid);
  context.release();
  return device;
}

esp_err_t SensorDriver::query_formats_(esp_cam_sensor_device_t *device, esp_cam_sensor_format_array_t *formats) {
  if (device == nullptr || formats == nullptr) {
    return ESP_ERR_INVALID_ARG;
  }
  const auto *context = instance(device);
  formats->count = context->config->mode_count;
  formats->format_array = context->formats.get();
  return ESP_OK;
}

esp_err_t SensorDriver::query_capability_(esp_cam_sensor_device_t *device, esp_cam_sensor_capability_t *capability) {
  if (device == nullptr || capability == nullptr) {
    return ESP_ERR_INVALID_ARG;
  }
  capability->fmt_raw = 1;
  return ESP_OK;
}

esp_err_t SensorDriver::set_format_(esp_cam_sensor_device_t *device, const esp_cam_sensor_format_t *format) {
  if (device == nullptr) {
    return ESP_ERR_INVALID_ARG;
  }
  auto *context = instance(device);
  size_t index = 0;
  if (format != nullptr) {
    bool found = false;
    for (size_t i = 0; i < context->config->mode_count; i++) {
      if (format->width == context->formats[i].width && format->height == context->formats[i].height) {
        index = i;
        found = true;
        break;
      }
    }
    if (!found) {
      return ESP_ERR_INVALID_ARG;
    }
  }

  const SensorConfig *sensor = context->config;
  const SensorMode &mode = sensor->modes[index];
  esp_err_t err = write_registers(device->sccb_handle, mode.registers, mode.register_count);
  if (err == ESP_OK) {
    err = write_registers(device->sccb_handle, mode.crop_registers, mode.crop_register_count);
  }
  if (err == ESP_OK && sensor->horizontal_mirror_register != 0xFFFF) {
    err = set_register_bit(device, sensor->horizontal_mirror_register, sensor->horizontal_mirror_bit,
                           sensor->horizontal_mirror_enabled);
  }
  if (err == ESP_OK && sensor->vertical_flip_register != 0xFFFF) {
    err = set_register_bit(device, sensor->vertical_flip_register, sensor->vertical_flip_bit,
                           sensor->vertical_flip_enabled);
  }
  if (err == ESP_OK && sensor->horizontal_offset_register != 0xFFFF) {
    const uint8_t value = sensor->horizontal_offset_value;
    err = write_register(device->sccb_handle, sensor->horizontal_offset_register, value);
  }
  if (err == ESP_OK && sensor->vertical_offset_register != 0xFFFF) {
    const uint8_t value = sensor->vertical_offset_value;
    err = write_register(device->sccb_handle, sensor->vertical_offset_register, value);
  }
  if (err == ESP_OK) {
    device->cur_format = &context->formats[index];
  }
  return err;
}

esp_err_t SensorDriver::get_format_(esp_cam_sensor_device_t *device, esp_cam_sensor_format_t *format) {
  if (device == nullptr || format == nullptr || device->cur_format == nullptr) {
    return ESP_ERR_INVALID_ARG;
  }
  *format = *device->cur_format;
  return ESP_OK;
}

esp_err_t SensorDriver::ioctl_(esp_cam_sensor_device_t *device, uint32_t command, void *argument) {
  if (device == nullptr) {
    return ESP_ERR_INVALID_ARG;
  }
  switch (command) {
    case ESP_CAM_SENSOR_IOC_HW_RESET:
      return pulse_reset(device);
    case ESP_CAM_SENSOR_IOC_SW_RESET: {
      const auto *sensor = instance(device)->config;
      return write_register(device->sccb_handle, sensor->software_reset_register, sensor->software_reset_value);
    }
    case ESP_CAM_SENSOR_IOC_S_STREAM:
      return argument == nullptr ? ESP_ERR_INVALID_ARG : set_stream(device, *static_cast<int *>(argument) != 0);
    case ESP_CAM_SENSOR_IOC_G_CHIP_ID:
      return argument == nullptr ? ESP_ERR_INVALID_ARG
                                 : get_sensor_id(device, static_cast<esp_cam_sensor_id_t *>(argument));
    case ESP_CAM_SENSOR_IOC_S_REG: {
      const auto *reg = static_cast<esp_cam_sensor_reg_val_t *>(argument);
      return reg == nullptr ? ESP_ERR_INVALID_ARG : write_register(device->sccb_handle, reg->regaddr, reg->value);
    }
    case ESP_CAM_SENSOR_IOC_G_REG: {
      auto *reg = static_cast<esp_cam_sensor_reg_val_t *>(argument);
      return reg == nullptr ? ESP_ERR_INVALID_ARG : read_register(device->sccb_handle, reg->regaddr, &reg->value);
    }
    default:
      return ESP_ERR_NOT_SUPPORTED;
  }
}

esp_err_t SensorDriver::delete_(esp_cam_sensor_device_t *device) {
  if (device == nullptr) {
    return ESP_ERR_INVALID_ARG;
  }
  auto *context = instance(device);
  RAMUniquePtr<SensorInstance> owned_context(context);
  return ESP_OK;
}

}  // namespace esphome::mipi_csi

#endif  // USE_ESP32_VARIANT_ESP32P4
