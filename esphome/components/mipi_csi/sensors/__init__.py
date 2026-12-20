"""MIPI-CSI sensor definitions and their ESP-IDF configuration."""

from dataclasses import dataclass
import importlib
from pathlib import Path
import pkgutil
import re

_RESOLUTION = re.compile(r"_(\d+)X(\d+)_")


@dataclass(frozen=True)
class IpaConfiguration:
    """Verified custom IPA interface of a sensor driver."""

    json_key: str
    kconfig_prefix: str
    presets: tuple[tuple[str, str], ...] = ()

    def preset_path(self, name: str) -> Path | None:
        for preset, filename in self.presets:
            if name == preset:
                return Path(__file__).parent.parent / "cfg" / filename
        return None


@dataclass(frozen=True)
class SensorOption:
    """A Python-validated setting exposed by a sensor definition."""

    name: str
    default: bool | int | str
    choices: tuple[bool | int | str, ...] = ()
    minimum: int | None = None
    maximum: int | None = None
    resolutions: tuple[tuple[str, int, int], ...] = ()


@dataclass(frozen=True)
class SensorIspInfo:
    """ISP timing and Bayer metadata for one sensor mode."""

    pixel_clock_hz: int
    vertical_total_size: int
    horizontal_total_size: int
    line_time_ns: int
    default_gain: int
    default_exposure: int
    bayer_type: str


@dataclass(frozen=True)
class SensorMode:
    """A selectable capture mode and its sensor register sequence."""

    key: str
    name: str
    pixel_format: str
    width: int
    height: int
    fps: int
    xclk_hz: int
    mipi_clock_hz: int
    lane_count: int
    registers: tuple[tuple[int, int], ...]
    crop_registers: tuple[tuple[int, int], ...] = ()
    option_values: tuple[tuple[str, bool | int | str], ...] = ()
    isp: SensorIspInfo | None = None
    line_sync_enabled: bool = False


@dataclass(frozen=True)
class SensorConfig:
    """Sensor-specific data consumed by the reusable MIPI-CSI driver."""

    sccb_address: int
    product_id: int
    product_id_high_register: int
    product_id_low_register: int
    software_reset_register: int
    software_reset_value: int
    stream_on_registers: tuple[tuple[int, int], ...]
    stream_off_registers: tuple[tuple[int, int], ...]
    horizontal_mirror_register: int
    horizontal_mirror_bit: int
    vertical_flip_register: int
    vertical_flip_bit: int
    horizontal_offset_register: int
    horizontal_offset_normal: int
    horizontal_offset_mirrored: int
    vertical_offset_register: int
    vertical_offset_normal: int
    vertical_offset_flipped: int
    modes: tuple[SensorMode, ...]


@dataclass(frozen=True)
class SensorDefinition:
    """Formats, aliases, and optional sensor and IPA metadata."""

    formats: tuple[str, ...]
    aliases: tuple[str, ...] = ()
    ipa: IpaConfiguration | None = None
    idf_builtin: bool = True
    sensor_config: SensorConfig | None = None
    options: tuple[SensorOption, ...] = ()
    option_constraints: tuple[
        tuple[str, bool | int | str, str, bool | int | str], ...
    ] = ()


# Keys are canonical Espressif driver identifiers, not module names.
# Keep the existing format table and add capabilities alongside each driver.
# IPA metadata verified against esp_cam_sensor 2.7.0 (f9414be3aad7):
# project_include.cmake, the driver Kconfig and its version-1 JSON files.
SENSORS: dict[str, SensorDefinition] = {
    "GC2053": SensorDefinition(
        (
            "RAW10_1920X1080_30FPS",
            "RAW8_1920X1080_25FPS",
        ),
        ipa=IpaConfiguration("GC2053", "CONFIG_CAMERA_GC2053"),
    ),
    "GC2145": SensorDefinition(
        (
            "RGB565_640X480_15FPS",
            "RGB565_800X600_30FPS",
            "RGB565_1600X1200_7FPS",
        )
    ),
    "GC2607": SensorDefinition(
        ("RAW10_1920X1080_25FPS",),
        ipa=IpaConfiguration("GC2607", "CONFIG_CAMERA_GC2607"),
    ),
    "GC4053": SensorDefinition(
        ("RAW10_1440X1440_25FPS",),
        ipa=IpaConfiguration("GC4053", "CONFIG_CAMERA_GC4053"),
    ),
    "LT6911": SensorDefinition(
        (
            "YUV422_1280X720_60FPS",
            "YUV422_1920X1080_48FPS",
        )
    ),
    "MIRA220": SensorDefinition(
        ("RAW8_1024X600_15FPS",),
        ipa=IpaConfiguration("MIRA220", "CONFIG_CAMERA_MIRA220"),
    ),
    "MIT245": SensorDefinition(
        (
            "RAW8_1920X1080_30FPS",
            "RAW10_1920X1080_30FPS",
        ),
        ipa=IpaConfiguration("MIT245", "CONFIG_CAMERA_MIT245"),
    ),
    "OS02N10": SensorDefinition(
        (
            "RAW8_960X540_25FPS",
            "RAW8_1280X720_50FPS",
            "RAW8_1920X1080_25FPS",
            "RAW10_1280X720_50FPS",
            "RAW10_1920X1080_25FPS",
        ),
        ipa=IpaConfiguration("OS02N10", "CONFIG_CAMERA_OS02N10"),
    ),
    "OS04C10": SensorDefinition(
        (
            "RAW10_810X1080_30FPS",
            "RAW10_960X1280_30FPS",
            "RAW10_1280X720_25FPS",
        ),
        ipa=IpaConfiguration("OS04C10", "CONFIG_CAMERA_OS04C10"),
    ),
    "OV2710": SensorDefinition(
        (
            "RAW10_1280X720_25FPS",
            "RAW10_1920X1080_25FPS",
        ),
        ipa=IpaConfiguration("OV2710", "CONFIG_CAMERA_OV2710"),
    ),
    "OV5640": SensorDefinition(("RGB565_1280X720_14FPS",)),
    "OV5645": SensorDefinition(
        (
            "RGB565_1280X960_30FPS",
            "YUV420_1280X960_30FPS",
            "YUV422_640X480_24FPS",
            "YUV422_1280X960_30FPS",
            "YUV422_1920X1080_15FPS",
            "YUV422_2592X1944_15FPS",
        )
    ),
    "OV5647": SensorDefinition(
        (
            "RAW8_800X640_50FPS",
            "RAW8_800X800_50FPS",
            "RAW8_800X1280_50FPS",
            "RAW10_1920X1080_30FPS",
            "RAW10_1280X960_BINNING_45FPS",
        ),
        ipa=IpaConfiguration("OV5647", "CONFIG_CAMERA_OV5647"),
    ),
    "OV9281": SensorDefinition(
        (
            "RAW8_640X400_100FPS",
            "RAW8_1280X720_50FPS",
        ),
        ipa=IpaConfiguration("OV9281", "CONFIG_CAMERA_OV9281"),
    ),
    "SC035HGS": SensorDefinition(
        (
            "RAW8_640X480_50FPS",
            "RAW8_640X480_100FPS",
            "RAW10_640X480_48FPS",
            "RAW10_640X480_120FPS",
        ),
        ipa=IpaConfiguration("SC035HGS", "CONFIG_CAMERA_SC035HGS"),
    ),
    "SC121AT": SensorDefinition(
        (
            "YUV422_1280X800_25FPS",
            "YUV422_1280X960_30FPS",
        )
    ),
    "SC132GS": SensorDefinition(
        (
            "RAW10_544X640_60FPS",
            "RAW10_1080X1280_60FPS",
        ),
        ipa=IpaConfiguration("SC132GS", "CONFIG_CAMERA_SC132GS"),
    ),
    "SC1346": SensorDefinition(
        (
            "RAW10_1280X720_25FPS",
            "RAW10_1280X720_30FPS",
            "RAW8_1280X720_30FPS",
        ),
        ipa=IpaConfiguration("SC1346", "CONFIG_CAMERA_SC1346"),
    ),
    "SC202CS": SensorDefinition(
        formats=(
            "RAW8_1280X720_30FPS",
            "RAW8_1600X1200_30FPS",
            "RAW10_1600X900_30FPS",
            "RAW10_1600X1200_30FPS",
        ),
        aliases=("SC2356",),
        ipa=IpaConfiguration(
            json_key="SC202CS",
            kconfig_prefix="CONFIG_CAMERA_SC202CS",
            presets=(("sc202cs_calibrated", "sc202cs.json"),),
        ),
    ),
    "SC2331": SensorDefinition(
        (
            "RAW8_1280X720_25FPS",
            "RAW8_1280X720_30FPS",
            "RAW8_1920X1080_5FPS",
            "RAW8_1920X1080_25FPS",
            "RAW10_1920X1080_25FPS",
            "RAW8_1920X1080_30FPS",
        ),
        ipa=IpaConfiguration("SC2331", "CONFIG_CAMERA_SC2331"),
    ),
    "SC2336": SensorDefinition(
        (
            "RAW8_800X800_30FPS",
            "RAW8_1024X600_30FPS",
            "RAW8_1280X720_30FPS",
            "RAW8_1920X1080_30FPS",
            "RAW10_640X480_50FPS",
            "RAW10_800X800_30FPS",
            "RAW10_1280X720_30FPS",
            "RAW10_1280X720_50FPS",
            "RAW10_1280X720_60FPS",
            "RAW10_1920X1080_25FPS_1_LANE",
            "RAW10_1920X1080_25FPS_2_LANE",
            "RAW10_1920X1080_30FPS",
        ),
        ipa=IpaConfiguration("SC2336", "CONFIG_CAMERA_SC2336"),
    ),
    "SC2337P": SensorDefinition(
        (
            "RAW10_1088X1080_30FPS",
            "RAW10_1920X1080_30FPS",
            "RAW8_1920X1080_30FPS",
        ),
        ipa=IpaConfiguration("SC2337P", "CONFIG_CAMERA_SC2337P"),
    ),
    # 2.7.0 selects a custom IPA file but does not define its Kconfig path.
    "STI2250": SensorDefinition(("RAW8_800X600_50FPS",)),
    "TC358743": SensorDefinition(
        (
            "RGB888_1920X1080_30FPS",
            "YUV422_1920X1080_30FPS",
        )
    ),
}

# Existing callers can still use the format mapping; there is one source of truth.
SENSOR_FORMATS = {name: definition.formats for name, definition in SENSORS.items()}


def register_sensor(name: str, definition: SensorDefinition) -> None:
    """Register a sensor from a model module."""
    name = name.strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
        raise ValueError(f"Invalid MIPI-CSI sensor name: {name!r}")
    if name in SENSORS:
        raise ValueError(f"MIPI-CSI sensor {name!r} is already registered")
    if not isinstance(definition, SensorDefinition):
        raise TypeError("A MIPI-CSI sensor definition must be a SensorDefinition")

    known_names = set(SENSORS)
    known_aliases = {alias for sensor in SENSORS.values() for alias in sensor.aliases}
    aliases = tuple(alias.strip().upper() for alias in definition.aliases)
    if len(set(aliases)) != len(aliases) or set(aliases) & (
        known_names | known_aliases | {name}
    ):
        raise ValueError(f"MIPI-CSI sensor {name!r} has a duplicate alias")
    if any(not re.fullmatch(r"[A-Z][A-Z0-9_]*", alias) for alias in aliases):
        raise ValueError(f"MIPI-CSI sensor {name!r} has an invalid alias")
    if not definition.formats or any(
        _RESOLUTION.search(fmt) is None for fmt in definition.formats
    ):
        raise ValueError(f"MIPI-CSI sensor {name!r} must define valid capture formats")
    if definition.idf_builtin and (
        definition.sensor_config or definition.options or definition.option_constraints
    ):
        raise ValueError(
            f"Built-in MIPI-CSI sensor {name!r} cannot specify Python sensor metadata"
        )
    if not definition.idf_builtin and definition.sensor_config is None:
        raise ValueError(
            f"MIPI-CSI sensor {name!r} must define its configuration in Python"
        )
    option_names = [option.name for option in definition.options]
    if len(set(option_names)) != len(option_names):
        raise ValueError(f"MIPI-CSI sensor {name!r} has duplicate option names")
    if any(
        source not in option_names or target not in option_names
        for source, _, target, _ in definition.option_constraints
    ):
        raise ValueError(f"MIPI-CSI sensor {name!r} has an invalid option constraint")
    for option in definition.options:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", option.name):
            raise ValueError(f"MIPI-CSI sensor {name!r} has an invalid option name")
        if option.choices and option.default not in option.choices:
            raise ValueError(
                f"MIPI-CSI sensor {name!r} option {option.name!r} has a default outside its choices"
            )
        if (option.minimum is not None or option.maximum is not None) and (
            not isinstance(option.default, int) or isinstance(option.default, bool)
        ):
            raise ValueError(
                f"MIPI-CSI sensor {name!r} range option {option.name!r} must have an integer default"
            )
        if option.minimum is not None and option.default < option.minimum:
            raise ValueError(
                f"MIPI-CSI sensor {name!r} option {option.name!r} has a default below its minimum"
            )
        if option.maximum is not None and option.default > option.maximum:
            raise ValueError(
                f"MIPI-CSI sensor {name!r} option {option.name!r} has a default above its maximum"
            )
    if definition.sensor_config is not None:
        sensor_config = definition.sensor_config
        if not 0 <= sensor_config.sccb_address <= 0x7F:
            raise ValueError(f"MIPI-CSI sensor {name!r} has an invalid SCCB address")
        for value in (
            sensor_config.product_id,
            sensor_config.product_id_high_register,
            sensor_config.product_id_low_register,
            sensor_config.software_reset_register,
        ):
            if not 0 <= value <= 0xFFFF:
                raise ValueError(
                    f"MIPI-CSI sensor {name!r} has invalid register metadata"
                )
        if not 0 <= sensor_config.software_reset_value <= 0xFF:
            raise ValueError(f"MIPI-CSI sensor {name!r} has an invalid reset value")
        if not sensor_config.modes:
            raise ValueError(f"MIPI-CSI sensor {name!r} must define at least one mode")
        mode_keys = [mode.key for mode in sensor_config.modes]
        if len(set(mode_keys)) != len(mode_keys):
            raise ValueError(f"MIPI-CSI sensor {name!r} has duplicate mode keys")
        for mode in sensor_config.modes:
            if not re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_]*", mode.key
            ) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", mode.pixel_format):
                raise ValueError(f"MIPI-CSI sensor {name!r} has invalid mode metadata")
            if (
                not mode.name
                or any(
                    value <= 0
                    for value in (
                        mode.width,
                        mode.height,
                        mode.fps,
                        mode.xclk_hz,
                        mode.mipi_clock_hz,
                        mode.lane_count,
                    )
                )
                or not mode.registers
            ):
                raise ValueError(f"MIPI-CSI sensor {name!r} has invalid mode metadata")
            if any(option not in option_names for option, _ in mode.option_values):
                raise ValueError(
                    f"MIPI-CSI sensor {name!r} mode {mode.key!r} references an unknown option"
                )
            if any(
                not isinstance(address, int)
                or isinstance(address, bool)
                or not 0 <= address <= 0xFFFF
                or not isinstance(value, int)
                or isinstance(value, bool)
                or not 0 <= value <= 0xFF
                for address, value in (*mode.registers, *mode.crop_registers)
            ):
                raise ValueError(
                    f"MIPI-CSI sensor {name!r} mode {mode.key!r} has an invalid register sequence"
                )
            if mode.isp is not None and not re.fullmatch(
                r"ESP_CAM_SENSOR_BAYER_[A-Z0-9_]+", mode.isp.bayer_type
            ):
                raise ValueError(
                    f"MIPI-CSI sensor {name!r} mode {mode.key!r} has an invalid Bayer type"
                )
        for sequence in (
            sensor_config.stream_on_registers,
            sensor_config.stream_off_registers,
        ):
            if not sequence or any(
                not isinstance(address, int)
                or isinstance(address, bool)
                or not 0 <= address <= 0xFFFF
                or not isinstance(value, int)
                or isinstance(value, bool)
                or not 0 <= value <= 0xFF
                for address, value in sequence
            ):
                raise ValueError(
                    f"MIPI-CSI sensor {name!r} has invalid stream settings"
                )

    registered = SensorDefinition(
        formats=definition.formats,
        aliases=aliases,
        ipa=definition.ipa,
        idf_builtin=definition.idf_builtin,
        sensor_config=definition.sensor_config,
        options=definition.options,
        option_constraints=definition.option_constraints,
    )
    SENSORS[name] = registered
    SENSOR_FORMATS[name] = registered.formats


def format_resolution(fmt: str) -> tuple[int, int]:
    """Width and height of a format suffix such as `RAW10_1920X1080_30FPS`."""
    width, height = _RESOLUTION.search(fmt).groups()
    return int(width), int(height)


def sensor_formats(sensor: str, resolution: list[int] | None) -> list[str]:
    """Formats of `sensor` that capture `resolution`, or all of them without one."""
    formats = SENSOR_FORMATS[sensor]
    if resolution is None:
        return list(formats)
    return [fmt for fmt in formats if format_resolution(fmt) == tuple(resolution)]


def load_sensor_models() -> None:
    """Import each sensor module so its definition is registered."""
    for module_info in sorted(
        pkgutil.iter_modules(__path__), key=lambda info: info.name
    ):
        if not module_info.name.startswith("_"):
            importlib.import_module(f"{__name__}.{module_info.name}")
