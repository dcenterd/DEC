"""Check the sources of the product list again ("Update sources" in the design wizard).

For every product of the current design the source page is opened once.  Schneider products listed by
part number also have their datasheet read: end-of-sale date and airflow.  The result is kept in the
user's cache folder.  Ratings in :mod:`dccalc.products` are never changed: a changed source is reported so
that a person can compare it.  No answer from a site is reported as "not checked", never as a fault
of the product.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Iterable

from . import products
from .core.parts import TIMEOUT_S, USER_AGENT, LookupError_, cache_path, pdf_to_text

DATASHEET = "https://www.se.com/us/en/product/download-pdf/{part}"
SECOND = ("/us/en/", "/ww/en/")  # some parts are only on the world-wide site
MAX_BYTES = 15_000_000
OK, CHANGED, BROKEN, UNKNOWN = "ok", "changed", "broken", "unknown"
MARK = {OK: "✓", CHANGED: "!", BROKEN: "✗", UNKNOWN: "?"}
_ENDS = re.compile(r"discontinued on:\s*([A-Z][a-z]{2} \d{1,2}, \d{4})", re.I)
_AIR = re.compile(r"^\s*Air ?flow\s+([\d.,]+)\s*ft", re.I | re.M)


def store_path() -> Path:
    return cache_path().with_name("sources.json")


def load(path: Path | None = None) -> dict[str, dict]:
    """Saved results by address."""
    try:
        data = json.loads((path or store_path()).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data: dict, path: Path | None = None) -> None:
    p = path or store_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def apply(data: dict) -> None:
    """Use the end-of-sale dates read from the datasheets in the product list."""
    products.UPDATED_ENDS.clear()
    products.UPDATED_ENDS.update({r["part"]: r["ends"] for r in data.values() if r.get("part") and r.get("ends")})


def addresses(p: products.Product) -> list[tuple[str, str]]:
    """(address, part number or "") to check for a product."""
    sheet = DATASHEET.format(part=p.part)
    return ([(p.url, "")] if p.url != sheet else []) + ([(sheet, p.part)] if p.part else [])


def _get(url: str, opener: Callable) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener(req, timeout=TIMEOUT_S) as resp:
        return resp.read(MAX_BYTES + 1)


def _pdf_text(data: bytes) -> str:
    fd, name = tempfile.mkstemp(suffix=".pdf")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        return pdf_to_text(name)
    finally:
        os.unlink(name)


def check(url: str, part: str, old: dict, opener: Callable = urllib.request.urlopen) -> dict[str, Any]:
    """Check one address. ``old`` is the saved result of the last successful check."""
    keep = {k: old[k] for k in ("sha", "ends", "air") if k in old}
    out: dict[str, Any] = {**keep, "part": part, "date": _dt.date.today().isoformat()}

    def result(state: str, text: str) -> dict:
        return {**out, "state": state, "text": text}
    try:
        try:
            data = _get(url, opener)
        except urllib.error.HTTPError as e:
            if not part or e.code != 404:
                raise
            data = _get(url.replace(*SECOND), opener)
    except urllib.error.HTTPError as e:
        if part and e.code == 404:  # says nothing about the product: some current parts have no file there
            return result(UNKNOWN, "The maker has no datasheet file at the usual address for this part.")
        if e.code in (404, 410):
            return result(BROKEN, f"The page no longer exists (HTTP {e.code}). Search for the model at the maker.")
        return result(UNKNOWN, f"The site refused the automatic check (HTTP {e.code}). Open it in your browser.")
    except Exception as e:  # no network, timeout, bad certificate, broken answer …
        return result(UNKNOWN, f"No answer from the site ({getattr(e, 'reason', None) or type(e).__name__}).")
    if data[:5] != b"%PDF-":
        if part:
            return result(UNKNOWN, "The site did not send the datasheet.")
        return result(OK, "The page is online.")  # web pages change all the time: no comparison
    if len(data) > MAX_BYTES:
        return result(OK, "The document is online (too large to compare).")
    changes = []
    if part:
        try:
            text = _pdf_text(data)
        except (LookupError_, OSError, ValueError) as e:
            return result(UNKNOWN, f"The datasheet could not be read: {e}")
        if part not in text.upper():
            return result(UNKNOWN, f"The datasheet does not mention {part}.")
        m, air = _ENDS.search(text), _AIR.search(text)
        new = {"ends": _dt.datetime.strptime(m[1], "%b %d, %Y").date().isoformat() if m else "",
               "air": air[1].replace(",", "") if air else ""}
        if "ends" in old and new["ends"] != old["ends"]:
            changes.append(f"end of sale is now {new['ends'] or 'not given'}")
        if old.get("air") and new["air"] and new["air"] != old["air"]:
            changes.append(f"airflow is now {new['air']} CFM, was {old['air']}")
        out.update(new)
    else:
        out["sha"] = hashlib.sha256(data).hexdigest()
        if old.get("sha") and old["sha"] != out["sha"]:
            changes.append("the document was replaced since the last check: compare the rating")
    if changes:
        return result(CHANGED, "Changed: " + "; ".join(changes) + ".")
    known = "air" in old or "ends" in old if part else "sha" in old
    return result(OK, ("Datasheet read" if part else "The document is online")
                  + (", no change." if known else ". First check: later checks are compared with this one."))


def update(items: Iterable[products.Product], opener: Callable = urllib.request.urlopen, path: Path | None = None,
           progress: Callable[[int, int], None] = lambda done, total: None) -> dict[str, dict]:
    """Check every address of the products once, save and return the results of this run."""
    todo = dict(a for p in items for a in addresses(p))
    saved, run = load(path), {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = {pool.submit(check, url, part, saved.get(url, {}), opener): url for url, part in todo.items()}
        for n, job in enumerate(as_completed(jobs), 1):
            run[jobs[job]] = job.result()
            progress(n, len(jobs))
    save({**saved, **run}, path)
    return run


def result_for(p: products.Product, data: dict) -> dict | None:
    """The most important saved result for a product: worst state first."""
    got = [data[url] for url, _part in addresses(p) if url in data]
    order = [BROKEN, CHANGED, UNKNOWN, OK]
    return min(got, key=lambda r: order.index(r["state"])) if got else None


def summary(run: dict) -> str:
    n = {s: sum(r["state"] == s for r in run.values()) for s in (OK, CHANGED, BROKEN, UNKNOWN)}
    return (f"{len(run)} sources checked: {n[OK]} OK, {n[CHANGED]} changed, {n[BROKEN]} no longer online, "
            f"{n[UNKNOWN]} could not be checked. Point at the mark behind \"Source\" for details.")
