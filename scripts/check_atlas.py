"""Verify connectivity and read/write permissions on the existing MongoDB Atlas cluster.

Usage (from the PMF folder):
    python -m pip install "pymongo[srv]" python-dotenv
    python scripts/check_atlas.py

Reads MONGODB_USERNAME, MONGODB_PASSWORD, MONGODB_CLUSTER, MONGODB_DATABASE from .env.
Never prints the password or the connection string.
"""
import os
import sys
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

REQUIRED = ["MONGODB_USERNAME", "MONGODB_PASSWORD", "MONGODB_DATABASE"]
CHECK_COLLECTION = "_connectivity_check"


def main() -> int:
    load_dotenv()
    missing = [k for k in REQUIRED if not os.getenv(k)]
    if missing:
        print(f"FAIL  missing in .env: {', '.join(missing)}")
        return 1

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from config import mongo_settings
    settings = mongo_settings()
    user = settings.username
    cluster = settings.describe()
    db_name = settings.database
    uri = settings.uri()   # SRV, or direct host list when MONGODB_HOSTS is set

    print(f"Cluster: {cluster}   user: {user}   database: {db_name}")
    client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    marker = {"_id": f"check-{uuid.uuid4()}", "at": datetime.now(timezone.utc)}
    steps = []
    try:
        client.admin.command("ping"); steps.append("ping")
        coll = client[db_name][CHECK_COLLECTION]
        coll.insert_one(marker); steps.append("write")
        if coll.find_one({"_id": marker["_id"]}) is None:
            raise RuntimeError("document written but not read back")
        steps.append("read")
        coll.delete_one({"_id": marker["_id"]}); steps.append("delete")
        print("OK    " + " -> ".join(steps))
        print("Atlas connectivity and read/write permissions confirmed.")
        return 0
    except (PyMongoError, RuntimeError) as e:
        done = " -> ".join(steps) or "nothing"
        # Error text from the driver does not include the password; still, keep it short.
        print(f"FAIL  after: {done}\n      {type(e).__name__}: {str(e)[:300]}")
        print("Hints: check the password in .env, Atlas > Network Access (your IP), "
              "and that the DB user has readWrite on this database.")
        return 2
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
