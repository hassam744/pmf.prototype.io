"""Central configuration. Credentials only ever come from the environment (.env or host secrets)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
SOURCES_DIR = DATA_DIR / "sources"


@dataclass(frozen=True)
class MongoSettings:
    username: str | None
    password: str | None
    cluster: str | None
    database: str
    hosts: str | None = None          # "h1:27017,h2:27017,h3:27017" -> no DNS SRV lookup needed
    replica_set: str | None = None
    full_uri: str | None = None       # MONGODB_URI overrides everything

    @property
    def configured(self) -> bool:
        return bool(self.full_uri or (self.username and self.password and (self.cluster or self.hosts)))

    def uri(self) -> str:
        if self.full_uri:
            return self.full_uri
        if not self.configured:
            raise RuntimeError("MongoDB settings missing: set MONGODB_USERNAME/PASSWORD and MONGODB_CLUSTER "
                               "(or MONGODB_HOSTS + MONGODB_REPLICA_SET) in .env")
        cred = f"{quote_plus(self.username)}:{quote_plus(self.password)}"
        if self.hosts:
            # Standard (non-SRV) connection string: works where the network's DNS cannot answer SRV/TXT queries.
            rs = f"&replicaSet={self.replica_set}" if self.replica_set else ""
            return (f"mongodb://{cred}@{self.hosts}/?tls=true&authSource=admin{rs}"
                    f"&retryWrites=true&w=majority&appName=ancient-word-research")
        return (f"mongodb+srv://{cred}@{self.cluster}/?retryWrites=true&w=majority"
                f"&appName=ancient-word-research")

    def describe(self) -> str:
        """Safe-to-log description (never includes the password)."""
        where = self.hosts.split(",")[0] + ",…" if self.hosts else self.cluster
        return f"{self.username}@{where}/{self.database}"


def mongo_settings() -> MongoSettings:
    return MongoSettings(
        username=os.getenv("MONGODB_USERNAME"),
        password=os.getenv("MONGODB_PASSWORD"),
        cluster=os.getenv("MONGODB_CLUSTER"),
        database=os.getenv("MONGODB_DATABASE", "ancient_word_research"),
        hosts=os.getenv("MONGODB_HOSTS") or None,
        replica_set=os.getenv("MONGODB_REPLICA_SET") or None,
        full_uri=os.getenv("MONGODB_URI") or None,
    )
