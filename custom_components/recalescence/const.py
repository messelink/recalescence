"""Constants for Recalescence."""

DOMAIN = "recalescence"

CONF_NAME = "name"
CONF_FRAME_ID = "frame_id"
CONF_TOKEN = "token"
CONF_MEDIA_FOLDER = "media_folder"

TOKEN_HEADER = "X-Frame-Token"
STORAGE_VERSION = 1
CONF_ROTATION_TIME = "rotation_time"
DEFAULT_ROTATION_TIME = "06:00:00"

DEFAULT_INTERVAL_MIN = 60
MIN_INTERVAL_MIN = 15
MAX_INTERVAL_MIN = 1440
INTERVAL_STEP_MIN = 15

NOT_SEEN_MIN_HOURS = 3
NOT_SEEN_INTERVALS = 3
NOT_SEEN_CHECK_MINUTES = 15

CONF_CONFIG_ENTRY_ID = "config_entry_id"
SERVICE_NEXT = "next"
SERVICE_PIN = "pin"
SERVICE_UNPIN = "unpin"

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024
DOWNLOAD_TIMEOUT = 30
MAX_CANDIDATES = 5
FOLDER_BROWSE_DEPTH = 4  # Immich: source / user / albums / album
FOLDER_BROWSE_LIMIT = 200  # per media source
FOLDER_BROWSE_TIMEOUT = 5  # seconds for one browse call
FOLDER_LIST_BUDGET = 15  # seconds for the whole folder list
# Media sources that never hold photo folders; browsing them is slow.
FOLDER_SKIP_SOURCES = (
    "media-source://radio_browser",
    "media-source://tts",
    "media-source://camera",
)


def signal_for(entry_id: str) -> str:
    """Dispatcher signal sent whenever a frame's state changes."""
    return f"{DOMAIN}_{entry_id}_update"
