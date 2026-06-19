"""Load and validate ``label.json``.

The GUI prompt from the original ``labels.py`` is replaced by this file: every
value the operator used to type or pick from a drop-down now lives in
``label.json`` so a run is fully unattended.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from paths import CONFIG_PATH

log = logging.getLogger(__name__)

# Default master-records location.  The program also keeps a local CSV mirror,
# so it keeps working even when this path is unreachable.
DEFAULT_MASTER_PATH = r"Z:\SerialNumbers\SERIAL_NUMBERS.txt"


class ConfigError(Exception):
    """Raised when label.json is missing required data or is malformed."""


@dataclass
class LabelFields:
    """The per-label content that used to be typed into the GUI."""

    customer: str = ""
    purpose: str = ""
    hardware: str = ""
    prepared_by: str = ""
    box_serial: str = ""


@dataclass
class Config:
    """Everything driveLabelPrinter.py needs for one run."""

    printer_name: str
    cage_code: str
    qr_url: str
    label: LabelFields
    master_records_path: str
    copies: int = 1
    label_media: str = '0.94" Dia'
    print_scale: str = "noscale"
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def master_path(self) -> Path:
        return Path(self.master_records_path)


def _require_str(data: dict[str, Any], key: str, *, allow_empty: bool = False) -> str:
    if key not in data:
        raise ConfigError(f"label.json is missing required key: {key!r}")
    value = data[key]
    if not isinstance(value, str):
        raise ConfigError(f"label.json key {key!r} must be a string, got {type(value).__name__}")
    if not allow_empty and not value.strip():
        raise ConfigError(f"label.json key {key!r} must not be empty")
    return value


def load_config(path: Path | None = None) -> Config:
    """Read, parse and validate ``label.json`` into a :class:`Config`."""

    config_path = Path(path) if path is not None else CONFIG_PATH
    log.debug("Loading configuration from %s", config_path)

    if not config_path.is_file():
        raise ConfigError(f"Configuration file not found: {config_path}")

    try:
        data = json.loads(config_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"label.json is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigError("label.json must contain a JSON object at the top level")

    printer_name = _require_str(data, "printer_name")
    cage_code = _require_str(data, "cage_code")
    qr_url = _require_str(data, "qr_url")

    label_raw = data.get("label")
    if not isinstance(label_raw, dict):
        raise ConfigError("label.json must contain a 'label' object")

    label = LabelFields(
        customer=str(label_raw.get("customer", "")),
        purpose=str(label_raw.get("purpose", "")),
        hardware=str(label_raw.get("hardware", "")),
        prepared_by=str(label_raw.get("prepared_by", "")),
        box_serial=str(label_raw.get("box_serial", "")),
    )

    copies = data.get("copies", 1)
    if not isinstance(copies, int) or copies < 1:
        raise ConfigError("label.json 'copies' must be an integer >= 1")

    master_records_path = data.get("master_records_path") or DEFAULT_MASTER_PATH
    if not isinstance(master_records_path, str):
        raise ConfigError("label.json 'master_records_path' must be a string")

    label_media = data.get("label_media", '0.94" Dia')
    if not isinstance(label_media, (str, int)):
        raise ConfigError("label.json 'label_media' must be a string or integer")

    print_scale = data.get("print_scale", "noscale")
    if not isinstance(print_scale, str):
        raise ConfigError("label.json 'print_scale' must be a string")

    config = Config(
        printer_name=printer_name,
        cage_code=cage_code,
        qr_url=qr_url,
        label=label,
        master_records_path=master_records_path,
        copies=copies,
        label_media=str(label_media),
        print_scale=print_scale,
        raw=data,
    )

    log.info(
        "Config loaded: printer=%r media=%r scale=%r cage=%r copies=%d customer=%r "
        "purpose=%r hardware=%r prepared_by=%r box_serial=%r master=%r",
        config.printer_name,
        config.label_media,
        config.print_scale,
        config.cage_code,
        config.copies,
        label.customer,
        label.purpose,
        label.hardware,
        label.prepared_by,
        label.box_serial,
        config.master_records_path,
    )
    return config
