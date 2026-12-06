"""
Settings shared by every Dr. Simi service, read from environment variables.

Where values come from (first one wins):
  1. real environment variables (e.g. `DRSIMI_MQTT_HOST=10.0.0.5 python3 hands.py`)
  2. dr-simi/.env  (git-ignored, copy .env.example to start)
  3. the defaults below

  DRSIMI_MQTT_HOST      broker address               default: localhost
  DRSIMI_MQTT_PORT      broker port                  default: 1883
  DRSIMI_MQTT_USERNAME  broker login, if it needs one
  DRSIMI_MQTT_PASSWORD
  DRSIMI_TOPIC_PREFIX   start of every topic         default: drsimi  (use IDD/drsimi on the class broker)
"""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional

DRSIMI_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = DRSIMI_DIR / ".env"


def load_env_file(path: Path = ENV_FILE) -> dict:
    """Read KEY=VALUE lines into os.environ. Variables that are already set win.
    Returns the values it set."""
    path = Path(path)
    loaded = {}
    if not path.exists():
        return loaded
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:                      # inline comment:  KEY=value   # note
            value = value.split(" #", 1)[0].rstrip()
        if key and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded


@dataclass(frozen=True)
class MqttSettings:
    host: str = "localhost"
    port: int = 1883
    username: Optional[str] = None
    password: Optional[str] = field(default=None, repr=False)   # never printed in logs
    prefix: str = "drsimi"

    def topic(self, *parts: str) -> str:
        """topic("hands", "dispense") -> "drsimi/hands/dispense" """
        return "/".join([self.prefix, *(p.strip("/") for p in parts)])


def mqtt_settings(env: Optional[Mapping[str, str]] = None, env_file: Path = ENV_FILE) -> MqttSettings:
    """Settings from the environment (and dr-simi/.env). Pass `env` to skip both (tests)."""
    if env is None:
        load_env_file(env_file)
        env = os.environ
    raw_port = env.get("DRSIMI_MQTT_PORT") or "1883"
    try:
        port = int(raw_port)
    except ValueError:
        raise ValueError(f"DRSIMI_MQTT_PORT must be a number, got {raw_port!r}") from None
    return MqttSettings(
        host=env.get("DRSIMI_MQTT_HOST") or "localhost",
        port=port,
        username=env.get("DRSIMI_MQTT_USERNAME") or None,
        password=env.get("DRSIMI_MQTT_PASSWORD") or None,
        prefix=(env.get("DRSIMI_TOPIC_PREFIX") or "drsimi").strip("/"),
    )
