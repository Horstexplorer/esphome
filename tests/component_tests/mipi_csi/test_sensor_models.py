"""Tests for Python-defined MIPI-CSI sensors."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pytest

from esphome import config_validation as cv
from esphome.components.esp32 import (
    KEY_COMPONENTS,
    KEY_EXTRA_BUILD_FILES,
    KEY_SDKCONFIG_OPTIONS,
)
from esphome.components.esp32.const import KEY_ESP32, KEY_SRC_CMAKE
from esphome.components.mipi_csi import (
    CONF_SENSOR_OPTIONS,
    _add_idf_config,
    _resolve_sensor,
    _sensor_driver_cpp,
    _validate_ipa_configuration,
    _validate_resolution,
    _validate_sensor_options,
)
from esphome.components.mipi_csi.const import (
    CONF_IPA_CONFIGURATION_FILE,
    CONF_SENSOR_DRIVER,
)
from esphome.components.mipi_csi.sensors import (
    SENSOR_FORMATS,
    SENSORS,
    load_sensor_models,
)
from esphome.const import CONF_RESOLUTION, CONF_SENSOR
from esphome.core import CORE


def test_python_sensor_definition_codegen(tmp_path: Path, monkeypatch) -> None:
    """Discover a Python sensor definition without requiring per-model source files."""
    sensors_dir = tmp_path / "sensors"
    sensors_dir.mkdir()
    module_name = "python_sensor_fixture"
    (sensors_dir / f"{module_name}.py").write_text(
        """\
from esphome.components.mipi_csi.sensors import (
    IpaConfiguration,
    SensorDefinition,
    SensorConfig,
    SensorMode,
    register_sensor,
)

register_sensor(
    "PYTHON_SENSOR",
    SensorDefinition(
        formats=("RAW10_640X480_30FPS",),
        aliases=("PYTHON_MODULE",),
        ipa=IpaConfiguration("PYTHON_SENSOR", "CONFIG_CAMERA_PYTHON_SENSOR"),
        sensor_config=SensorConfig(
            sccb_address=0x30,
            product_id=0x1234,
            product_id_high_register=0x0000,
            product_id_low_register=0x0001,
            software_reset_register=0x0103,
            software_reset_value=1,
            stream_on_registers=((0x0100, 1),),
            stream_off_registers=((0x0100, 0),),
            horizontal_mirror_register=0xffff,
            horizontal_mirror_bit=0,
            vertical_flip_register=0xffff,
            vertical_flip_bit=0,
            horizontal_offset_register=0xffff,
            horizontal_offset_normal=0,
            horizontal_offset_mirrored=0,
            vertical_offset_register=0xffff,
            vertical_offset_normal=0,
            vertical_offset_flipped=0,
            modes=(SensorMode(
                key="mode",
                name="MIPI_RAW10_640x480_30fps",
                pixel_format="RAW10",
                width=640,
                height=480,
                fps=30,
                xclk_hz=24000000,
                mipi_clock_hz=400000000,
                lane_count=1,
                registers=((0x0100, 0),),
            ),),
        ),
        idf_builtin=False,
    ),
)
""",
        encoding="utf-8",
    )

    from esphome.components.mipi_csi import sensors

    monkeypatch.setattr(sensors, "__path__", [str(sensors_dir)])
    CORE.data[KEY_ESP32] = {
        KEY_COMPONENTS: {},
        KEY_EXTRA_BUILD_FILES: {},
        KEY_SDKCONFIG_OPTIONS: {},
        KEY_SRC_CMAKE: [],
    }
    CORE.build_path = tmp_path / "build"
    try:
        load_sensor_models()

        assert "PYTHON_SENSOR" in SENSORS
        assert SENSOR_FORMATS["PYTHON_SENSOR"] == ("RAW10_640X480_30FPS",)
        assert _validate_resolution(
            {CONF_SENSOR: "PYTHON_SENSOR", CONF_RESOLUTION: [640, 480]}
        )[CONF_RESOLUTION] == [640, 480]
        ipa_file = tmp_path / "ipa.json"
        ipa_file.write_text('{"version": 1, "PYTHON_SENSOR": {}}', encoding="utf-8")
        CORE.config_path = tmp_path / "camera.yaml"
        ipa_config = _validate_ipa_configuration(
            {
                CONF_SENSOR: "PYTHON_SENSOR",
                CONF_IPA_CONFIGURATION_FILE: str(ipa_file),
            }
        )
        assert ipa_config[CONF_IPA_CONFIGURATION_FILE] == ipa_file
        assert (
            _resolve_sensor(
                {
                    CONF_SENSOR: "PYTHON_MODULE",
                    CONF_SENSOR_DRIVER: "PYTHON_SENSOR",
                }
            )[CONF_SENSOR]
            == "PYTHON_SENSOR"
        )

        _add_idf_config(
            {
                CONF_SENSOR: "PYTHON_SENSOR",
                CONF_RESOLUTION: [640, 480],
                CONF_IPA_CONFIGURATION_FILE: ipa_config[CONF_IPA_CONFIGURATION_FILE],
            }
        )

        files = CORE.data[KEY_ESP32][KEY_EXTRA_BUILD_FILES]
        assert files["mipi_csi/python_sensor_ipa.json"]["path"] == ipa_file
        assert set(files) == {"mipi_csi/python_sensor_ipa.json"}
        sdkconfig = CORE.data[KEY_ESP32][KEY_SDKCONFIG_OPTIONS]
        assert sdkconfig["CONFIG_CAMERA_PYTHON_SENSOR"]
        assert sdkconfig[
            "CONFIG_CAMERA_PYTHON_SENSOR_CUSTOMIZED_IPA_JSON_CONFIGURATION_FILE"
        ]
        assert "CONFIG_CAMERA_PYTHON_SENSOR_MIPI_RAW10_640X480_30FPS" not in sdkconfig
        assert CORE.data[KEY_ESP32][KEY_SRC_CMAKE] == []
    finally:
        SENSORS.pop("PYTHON_SENSOR", None)
        SENSOR_FORMATS.pop("PYTHON_SENSOR", None)
        sys.modules.pop(f"{sensors.__name__}.{module_name}", None)


def test_ov02c10_sensor_options() -> None:
    """OV02C10 Python options select a sensor mode and orientation."""
    config = _validate_sensor_options({CONF_SENSOR: "OV02C10"})
    assert config[CONF_SENSOR_OPTIONS] == {
        "lanes": 1,
        "horizontal_mirror": False,
        "vertical_flip": False,
        "mode": "1920x1080",
    }
    assert SENSOR_FORMATS["OV02C10"] == (
        "RAW10_1288X728_30FPS",
        "RAW10_1920X1080_30FPS",
    )

    config = _validate_sensor_options(
        {
            CONF_SENSOR: "OV02C10",
            CONF_SENSOR_OPTIONS: {
                "lanes": 2,
                "horizontal_mirror": True,
                "vertical_flip": False,
                "mode": "1920x1080",
            },
        }
    )
    assert config[CONF_SENSOR_OPTIONS]["lanes"] == 2
    assert config[CONF_SENSOR_OPTIONS]["horizontal_mirror"] is True


def test_ov02c10_rejects_invalid_sensor_options() -> None:
    """Invalid values and incompatible mode/lane pairs fail during validation."""
    invalid_options = (
        {"lanes": 3},
        {"mode": "1288x728", "lanes": 2},
        {"unsupported": True},
    )
    for options in invalid_options:
        with pytest.raises(cv.Invalid):
            _validate_sensor_options(
                {CONF_SENSOR: "OV02C10", CONF_SENSOR_OPTIONS: options}
            )


def test_ov02c10_mode_must_match_capture_resolution() -> None:
    """The selected OV02C10 mode and MIPI capture resolution stay in sync."""
    config = {
        CONF_SENSOR: "OV02C10",
        CONF_RESOLUTION: [1288, 728],
    }
    assert _validate_sensor_options(config)[CONF_SENSOR_OPTIONS]["mode"] == "1288x728"

    with pytest.raises(cv.Invalid):
        _validate_sensor_options(
            {
                CONF_SENSOR: "OV02C10",
                CONF_SENSOR_OPTIONS: {"mode": "1288x728"},
                CONF_RESOLUTION: [1920, 1080],
            }
        )


@pytest.mark.parametrize(
    ("sensor_options", "expected"),
    [
        ({"lanes": 2}, ("{0x3016, 0x32}", "{0x3503,")),
        ({"mode": "1288x728"}, ("{0x3800, 0x01}", "1288, 728")),
        (
            {"horizontal_mirror": True, "vertical_flip": True},
            ("0x3811, 0x06", "0x3813, 0x03"),
        ),
    ],
)
def test_ov02c10_python_settings_generate_driver_configuration(
    sensor_options: dict, expected: tuple[str, str]
) -> None:
    """Python metadata emits mode tables and orientation values for the shared driver."""
    config = _validate_sensor_options(
        {CONF_SENSOR: "OV02C10", CONF_SENSOR_OPTIONS: sensor_options}
    )
    generated = _sensor_driver_cpp(config, SENSORS["OV02C10"])
    assert expected[0] in generated
    if sensor_options.get("lanes") == 2:
        assert expected[1] not in generated
    else:
        assert expected[1] in generated
    assert "SensorDriver::detect" in generated


def test_ov02c10_eco5_ipa_preset_uses_documented_fallback(tmp_path: Path) -> None:
    """The ECO5 preset validates and stages through esp_ipa's OV5647 JSON slot."""
    CORE.data[KEY_ESP32] = {
        KEY_COMPONENTS: {},
        KEY_EXTRA_BUILD_FILES: {},
        KEY_SDKCONFIG_OPTIONS: {},
        KEY_SRC_CMAKE: [],
    }
    CORE.build_path = tmp_path / "build"
    CORE.config_path = tmp_path / "camera.yaml"
    ipa = SENSORS["OV02C10"].ipa
    assert ipa is not None
    ipa_file = ipa.preset_path("ov02c10_p4_eco5")
    assert ipa_file is not None
    data = json.loads(ipa_file.read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert data["OV02C10"]["ian"]["luma"]["awb"]["model"] == 1
    assert data["OV02C10"]["acc"]["ccm"]["table"]

    ipa_config = _validate_ipa_configuration(
        {
            CONF_SENSOR: "OV02C10",
            CONF_IPA_CONFIGURATION_FILE: "ov02c10_p4_eco5",
        }
    )
    sensor_config = _validate_sensor_options(
        {CONF_SENSOR: "OV02C10", CONF_RESOLUTION: [1920, 1080]}
    )
    sensor_config.update(ipa_config)

    _add_idf_config(sensor_config)

    options = CORE.data[KEY_ESP32][KEY_SDKCONFIG_OPTIONS]
    assert options["CONFIG_CAMERA_OV5647"] is True
    assert options["CONFIG_CAMERA_OV5647_DEFAULT_IPA_JSON_CONFIGURATION_FILE"] is False
    assert (
        options["CONFIG_CAMERA_OV5647_CUSTOMIZED_IPA_JSON_CONFIGURATION_FILE"] is True
    )
    assert "CONFIG_CAMERA_OV02C10" not in options
    assert (
        CORE.data[KEY_ESP32][KEY_EXTRA_BUILD_FILES]["mipi_csi/ov02c10_ipa.json"]["path"]
        == ipa_file
    )


def test_ov02c10_codegen_links_detect_hook(tmp_path: Path, generate_main) -> None:
    """Python sensor data generates the reusable driver adapter without model headers."""
    yaml_path = tmp_path / "camera.yaml"
    yaml_path.write_text(
        """\
esphome:
  name: ov02c10-camera

esp32:
  board: esp32-p4-evboard
  framework:
    type: esp-idf

psram:
  speed: 100MHz

i2c:
  scl: GPIO8
  sda: GPIO7

mipi_csi:
  name: OV02C10 Camera
  sensor: OV02C10
  resolution: 1288x728
  sccb_frequency: 100kHz
  sensor_options:
    horizontal_mirror: true
""",
        encoding="utf-8",
    )

    main = generate_main(yaml_path)

    assert '#include "esphome/components/mipi_csi/sensor_driver.h"' in main
    assert "#include <esp_cam_sensor_detect.h>" in main
    assert "ESP_CAM_SENSOR_DETECT_FN(mipi_csi_ov02c10_detect" in main
    assert "SensorDriver::detect" in main
    assert "{0x3800, 0x01}" in main
    assert "SensorAnchor" not in main
