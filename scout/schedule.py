import json
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen

from scout.run_control import INTERVAL_SEC, catchup_if_due, status, try_start


WAIT = 60
IDLE = 5 * 60
_PROBE = "https://www.google.com/generate_204"


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def online():
    try:
        request = Request(_PROBE, headers={"User-Agent": "job-search-scout"})
        with urlopen(request, timeout=6) as response:
            return response.status in (200, 204)
    except Exception:
        return False


def _tick():
    st = status()
    if st.get("running"):
        return IDLE
    if not st.get("due"):
        return IDLE
    if not online():
        print(json.dumps({"at": _now(), "wait": "offline"}), flush=True)
        return WAIT
    result = try_start("schedule")
    print(json.dumps({"at": _now(), "started": result.get("started"), "reason": result.get("reason")}, flush=True))
    return IDLE


def main():
    print(json.dumps({"at": _now(), "ready": True, "every_hours": INTERVAL_SEC // 3600}), flush=True)
    catchup_if_due()
    while True:
        time.sleep(_tick())


if __name__ == "__main__":
    main()
