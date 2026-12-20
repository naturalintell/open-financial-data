"""SDMX 2.1 REST data APIs as served by the ECB Data Portal (``data-api.ecb.europa.eu``), keyless, CSV output.

    from ofd.kit import sdmx

    sdmx.fetch_by_area(out_dir, limit, api, ndims, areas, prefix)   # one CSV per reporting area of one dataflow
    sdmx.fetch_flows(out_dir, limit, api, flows)                    # one CSV per dataflow

Only the parts that are the same across publishers live here: building a series key from a reporting area, listing
the areas of a dataflow from its series keys, and the two download loops the ECB fetchers share. Fetchers with their
own windowing or authentication keep their own code. ``area_key`` and ``areas_from_csv`` are pure.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import http


def area_key(area: str, ndims: int) -> str:
    """Series key selecting one ``REF_AREA`` (dimension 2) of a flow with ``ndims`` key dimensions: ``.AT.......``."""
    return "." + area + "." * (ndims - 2)


def areas_from_csv(text: str) -> List[str]:
    """Sorted distinct ``REF_AREA`` values of a ``detail=serieskeysonly`` CSV response."""
    rows = csv.DictReader(io.StringIO(text))
    return sorted({r["REF_AREA"] for r in rows if r.get("REF_AREA")})


def list_areas(api: str, fallback: List[str]) -> List[str]:
    """Areas of the dataflow read from its own series keys; ``fallback`` when the request fails or finds none."""
    try:
        resp = http.get(api, params={"detail": "serieskeysonly", "format": "csvdata"}, timeout=300)
        return areas_from_csv(resp.content.decode("utf-8-sig")) or fallback
    except (http.FetchError, KeyError):
        return fallback


def fetch_by_area(out_dir: Any, limit: Optional[int], api: str, ndims: int, areas: List[str], prefix: str) -> Dict[str, Any]:
    """Every reporting area of one dataflow as ``<prefix>_<area>.csv`` (full history; existing files skipped).

    Sample mode reads the latest observation of each series for the first ``limit`` areas that have data.
    ``areas`` is only the fallback list when the dataflow's own areas cannot be read.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: List[str] = []
    got = rows = 0
    for area in list_areas(api, areas):
        if limit is not None and got >= limit:
            break
        dest = out_dir / ("%s_%s.csv" % (prefix, area))
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        params: Dict[str, Any] = {"format": "csvdata"}
        if limit is not None:
            params["lastNObservations"] = 1
        try:
            resp = http.get(api + "/" + area_key(area, ndims), params=params, timeout=300)
        except http.FetchError as e:
            if e.status in (404, 400):
                continue
            raise
        text = resp.content
        if not text.strip():
            continue
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(text)
        tmp.replace(dest)
        files.append(str(dest))
        got += 1
        rows += text.count(b"\n") - 1
    return {"files": files, "records": rows, "notes": "records = observations; areas with data: %d" % got}


def fetch_flows(out_dir: Any, limit: Optional[int], api: str, flows: List[str]) -> Dict[str, Any]:
    """Each dataflow in full as ``<flow>.csv`` (existing files skipped); sample mode cuts the body after ``limit`` KB
    at a line boundary. ``api`` ends in ``/service/data/``."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = None if limit is None else max(1, limit) * 1024
    files: List[str] = []
    lines = 0
    for flow in flows:
        dest = out_dir / (flow + ".csv")
        if not dest.exists():
            resp = http.get(api + flow, params={"format": "csvdata"}, headers={"Accept": "text/csv"}, max_bytes=cap, timeout=300)
            body = resp.content
            if resp.truncated:
                body = body[: body.rfind(b"\n") + 1]
            if not body.startswith(b"KEY"):
                raise RuntimeError("unexpected ECB response for %s: %r" % (flow, body[:80]))
            dest.write_bytes(body)
        files.append(str(dest))
        with open(dest, "rb") as fh:
            lines += max(0, sum(1 for _ in fh) - 1)
    return {"files": files, "records": lines, "notes": "%d flows, %d observations" % (len(files), lines)}
