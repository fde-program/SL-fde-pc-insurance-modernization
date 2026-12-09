from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True, slots=True)
class Settings:
    database_path: Path = PROJECT_ROOT / ".local" / "loss-desk.db"
    session_secret: str = "local-dev-session-secret"  # noqa: S105
    environment_name: str = "local"
    seed_on_start: bool = True
    bridge_key: str = "local-dev-bridge-key"
    outbox_ledger_path: Path = PROJECT_ROOT / ".local" / "outbox-dispatch.log"
    # Whether a Bedrock key is present. The key itself is never stored in settings.
    bedrock_enabled: bool = False
    bedrock_region: str = "us-east-1"
    bedrock_model_id: str = "us.amazon.nova-lite-v1:0"

    @classmethod
    def from_env(cls) -> Settings:
        database_path = Path(
            os.getenv("LOSS_DESK_DB", str(PROJECT_ROOT / ".local" / "loss-desk.db"))
        )
        return cls(
            database_path=database_path,
            session_secret=os.getenv("LOSS_DESK_SESSION_SECRET", "local-dev-session-secret"),
            environment_name=os.getenv("LOSS_DESK_ENV", "local"),
            seed_on_start=os.getenv("LOSS_DESK_SEED", "1") != "0",
            bridge_key=os.getenv("LOSS_DESK_BRIDGE_KEY", "local-dev-bridge-key"),
            outbox_ledger_path=Path(
                os.getenv(
                    "LOSS_DESK_OUTBOX_LEDGER",
                    str(PROJECT_ROOT / ".local" / "outbox-dispatch.log"),
                )
            ),
            bedrock_enabled=bool(os.getenv("AWS_BEARER_TOKEN_BEDROCK", "").strip()),
            bedrock_region=os.getenv("AWS_REGION", "").strip() or "us-east-1",
        )


TEMPLATES_DIR = PROJECT_ROOT / "app" / "templates"
STATIC_DIR = PROJECT_ROOT / "app" / "static"
FIXTURES_DIR = PROJECT_ROOT / "fixtures"
