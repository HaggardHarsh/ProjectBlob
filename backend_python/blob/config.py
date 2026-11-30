import os
import json
from pathlib import Path
from typing import Literal
import yaml
from pydantic import BaseModel, Field

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def default_resource(filename):
    # Retain existing customized defaults in source checkouts; installed wheels
    # own their resources inside the package, never in a generic site-packages/data.
    legacy = Path(__file__).resolve().parents[1] / "data" / filename
    checkout = Path(__file__).resolve().parents[1] / "pyproject.toml"
    return str(legacy if checkout.is_file() and legacy.is_file() else Path(__file__).resolve().parent / "data" / filename)


def user_data_path(relative):
    if os.environ.get("BLOB_DATA_DIR"):
        return str(Path(os.environ["BLOB_DATA_DIR"]).expanduser() / relative)
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "ProjectBlob"
    else:
        base = Path.home() / ".blob"
    return str(base / relative)


class BlobConfig(BaseModel):
    ipc_address: str = Field(default="localhost:50051")
    ipc_token_path: str = Field(default_factory=lambda: user_data_path("private/ipc.token" if os.name == "nt" else "ipc.token"))
    privacy_settings_path: str = Field(default_factory=lambda: user_data_path("private/privacy.json" if os.name == "nt" else "privacy.json"))
    model_name: str = Field(default="nvidia/nemotron-3-super-120b-a12b")
    memory_model_name: str = Field(default="nvidia/Nemotron-3_5-Lightning", min_length=1)
    nebius_api_key: str = Field(default=os.environ.get("NEBIUS_API_KEY", ""))
    nebius_base_url: str = Field(default="https://api.studio.nebius.ai/v1")
    max_prompt_bytes: int = Field(default=32000, ge=4096)
    vision_model_name: str = "zai-org/GLM-5.3-Flash"  # Super is text-only; "auto" discovers, "off" uses OCR.
    vision_fallback_model_name: str = "openbmb/MiniCPM-V-4_5"  # Same-provider backup; "off" disables failover.
    agent_runtime: Literal["classic", "hermes"] = "classic"
    hermes_transport: Literal["local", "openshell"] = "local"
    openshell_cli: str = "openshell"
    openshell_gateway: str = Field(default="blob", pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")
    openshell_workspace: str = Field(default="default", pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")
    openshell_config_dir: str = ""
    openshell_image: str = "localhost/blob-hermes:783637e3"
    openshell_policy_path: str = Field(default_factory=lambda: default_resource("openshell_policy.yaml"))
    hermes_python: str = Field(default_factory=lambda: str(Path(__file__).resolve().parents[2] / ".runtime/hermes-venv/bin/python"))
    hermes_source_path: str = Field(default_factory=lambda: str(Path(__file__).resolve().parents[2] / ".runtime/hermes"))
    agent_timeout_seconds: int = Field(default=120, ge=5, le=600)
    agent_max_iterations: int = Field(default=12, ge=1, le=30)
    web_search_provider: Literal["duckduckgo", "brave"] = "duckduckgo"
    brave_search_api_key: str = Field(default="", repr=False)
    memory_db_path: str = Field(default_factory=lambda: user_data_path("memory/chromadb"))
    blacklist_path: str = Field(default_factory=lambda: default_resource("blacklist.yaml"))
    personality_path: str = Field(default_factory=lambda: default_resource("blob_personality.yaml"))
    camera_enabled: bool = True
    camera_device_index: int = 0
    face_db_path: str = Field(default_factory=lambda: user_data_path("faces"))
    skills_dir_path: str = Field(default_factory=lambda: user_data_path("skills"))
    reminders_db_path: str = Field(default_factory=lambda: user_data_path("reminders.sqlite3"))
    documents_dir_path: str = Field(default_factory=lambda: user_data_path("documents"))
    screen_sample_interval_sec: int = Field(default=30, ge=5, le=300)
    screen_context_ttl_sec: int = Field(default=90, ge=10, le=300)
    screen_capture_mode: str = Field(default="active_window") # "full_screen" or "active_window"
    privacy_poll_interval_ms: int = Field(default=500)
    energy_decay_rate: float = Field(default=0.01)

    @classmethod
    def load(cls, config_path: str = "config.yaml") -> "BlobConfig":
        data = {}
        if os.path.exists(config_path):
            with open(config_path, "r") as f:
                data = yaml.safe_load(f) or {}
        pinned = Path(config_path).absolute().parent / ".runtime/desktop/runtime-paths.json"
        if pinned.is_file():
            paths = json.loads(pinned.read_text())
            allowed = {"memory_db_path", "privacy_settings_path", "reminders_db_path", "documents_dir_path",
                       "face_db_path", "skills_dir_path", "blacklist_path", "personality_path", "ipc_address", "ipc_token_path"}
            if not isinstance(paths, dict) or set(paths) - allowed or any(not isinstance(value, str) for value in paths.values()):
                raise ValueError("Invalid managed runtime path settings")
            for key, value in paths.items():
                data.setdefault(key, value)
        if "memory_db_path" not in data and "BLOB_MEMORY_DB_PATH" not in os.environ:
            # Keep installations that used the original working-directory path readable.
            legacy = Path(__file__).resolve().parents[1] / "data/chroma_db"
            if legacy.exists() and any(legacy.iterdir()):
                data["memory_db_path"] = str(legacy)
        if "BLOB_MEMORY_DB_PATH" in os.environ:
            data["memory_db_path"] = os.environ["BLOB_MEMORY_DB_PATH"]
        if "BLOB_MODEL_NAME" in os.environ:
            data["model_name"] = os.environ["BLOB_MODEL_NAME"]
        if "BLOB_MEMORY_MODEL_NAME" in os.environ:
            data["memory_model_name"] = os.environ["BLOB_MEMORY_MODEL_NAME"]
        for variable, field in (("BLOB_IPC_ADDRESS", "ipc_address"), ("BLOB_IPC_TOKEN_PATH", "ipc_token_path"),
                                ("BLOB_PRIVACY_SETTINGS_PATH", "privacy_settings_path")):
            if variable in os.environ:
                data[field] = os.environ[variable]
        if "BLOB_MAX_PROMPT_BYTES" in os.environ:
            data["max_prompt_bytes"] = int(os.environ["BLOB_MAX_PROMPT_BYTES"])
        if "BLOB_VISION_MODEL" in os.environ:
            data["vision_model_name"] = os.environ["BLOB_VISION_MODEL"]
        if "BLOB_VISION_FALLBACK_MODEL" in os.environ:
            data["vision_fallback_model_name"] = os.environ["BLOB_VISION_FALLBACK_MODEL"]
        for variable, field in (("BLOB_WEB_SEARCH_PROVIDER", "web_search_provider"),
                                ("BRAVE_SEARCH_API_KEY", "brave_search_api_key")):
            if variable in os.environ:
                data[field] = os.environ[variable]
        for variable, field in (("BLOB_AGENT_RUNTIME", "agent_runtime"),
                                ("BLOB_HERMES_TRANSPORT", "hermes_transport"),
                                ("BLOB_OPENSHELL_CLI", "openshell_cli"),
                                ("BLOB_OPENSHELL_GATEWAY", "openshell_gateway"),
                                ("BLOB_OPENSHELL_WORKSPACE", "openshell_workspace"),
                                ("BLOB_OPENSHELL_CONFIG_DIR", "openshell_config_dir"),
                                ("BLOB_OPENSHELL_IMAGE", "openshell_image"),
                                ("BLOB_OPENSHELL_POLICY", "openshell_policy_path"),
                                ("BLOB_HERMES_PYTHON", "hermes_python"),
                                ("BLOB_HERMES_SOURCE", "hermes_source_path"),
                                ("BLOB_AGENT_TIMEOUT_SECONDS", "agent_timeout_seconds"),
                                ("BLOB_AGENT_MAX_ITERATIONS", "agent_max_iterations")):
            if variable in os.environ:
                data[field] = os.environ[variable]
        if "BLOB_CAMERA_ENABLED" in os.environ:
            data["camera_enabled"] = os.environ["BLOB_CAMERA_ENABLED"].lower() in {"1", "true", "yes", "on"}
        for variable, field in (("BLOB_SCREEN_SAMPLE_INTERVAL_SEC", "screen_sample_interval_sec"),
                                ("BLOB_SCREEN_CONTEXT_TTL_SEC", "screen_context_ttl_sec")):
            if variable in os.environ:
                data[field] = int(os.environ[variable])
        if "BLOB_CAMERA_DEVICE_INDEX" in os.environ:
            data["camera_device_index"] = int(os.environ["BLOB_CAMERA_DEVICE_INDEX"])
        if "BLOB_FACE_DB_PATH" in os.environ:
            data["face_db_path"] = os.environ["BLOB_FACE_DB_PATH"]
        if "BLOB_SKILLS_DIR_PATH" in os.environ:
            data["skills_dir_path"] = os.environ["BLOB_SKILLS_DIR_PATH"]
        if "BLOB_REMINDERS_DB_PATH" in os.environ:
            data["reminders_db_path"] = os.environ["BLOB_REMINDERS_DB_PATH"]
        if "BLOB_DOCUMENTS_DIR_PATH" in os.environ:
            data["documents_dir_path"] = os.environ["BLOB_DOCUMENTS_DIR_PATH"]
        for variable, field in (("BLOB_BLACKLIST_PATH", "blacklist_path"), ("BLOB_PERSONALITY_PATH", "personality_path")):
            if variable in os.environ:
                data[field] = os.environ[variable]
        config = cls(**data)
        config.memory_db_path = str(Path(config.memory_db_path).expanduser().resolve())
        config.face_db_path = str(Path(config.face_db_path).expanduser().resolve())
        config.skills_dir_path = str(Path(config.skills_dir_path).expanduser().resolve())
        config.reminders_db_path = str(Path(config.reminders_db_path).expanduser().resolve())
        config.documents_dir_path = str(Path(config.documents_dir_path).expanduser().resolve())
        return config
