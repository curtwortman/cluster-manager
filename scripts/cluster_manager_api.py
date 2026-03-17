#!/usr/bin/env python3
"""Lightweight HTTP API server for the Cluster Manager dashboard.

Mirrors the im-benchmark regression_queue_api.py pattern: stdlib http.server
with ThreadingHTTPServer, single-origin serving of static files + REST API.
"""

from __future__ import annotations

import argparse
import configparser
import json
import logging
import os
import re
import subprocess
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

log = logging.getLogger("cluster-manager-api")

# Runner scripts and their valid modes
_RUNNERS: Dict[str, Dict[str, Any]] = {
    "install": {
        "script": "install.sh",
        "modes": ["update", "grub", "packages", "server", "nvme", "user",
                  "rocm", "networking", "ainic", "metrics", "perf", "rap", "all"],
    },
    "network": {
        "script": "network.sh",
        "modes": ["info", "discovery", "config", "metrics", "debug", "all"],
    },
    "test": {
        "script": "test.sh",
        "modes": ["cpu", "gpu", "net", "agfhc", "ib", "rccl", "primus", "grok", "all"],
    },
    "monitor": {
        "script": "monitor.sh",
        "modes": ["sys", "gpu", "ipmi", "net", "switch", "logs", "all"],
    },
    "debug": {
        "script": "debug.sh",
        "modes": ["cpu", "gpu", "nic", "switch", "fabric", "all"],
    },
}

# Active jobs: domain:mode -> {status, start_time, output, exit_code}
_jobs: Dict[str, Dict[str, Any]] = {}
_jobs_lock = threading.Lock()


def _run_script(repo_root: Path, domain: str, mode: str) -> None:
    """Execute a runner script in a background thread, streaming output."""
    key = f"{domain}:{mode}"
    script = repo_root / _RUNNERS[domain]["script"]
    cmd = ["bash", str(script), mode]

    with _jobs_lock:
        _jobs[key] = {
            "status": "running",
            "start_time": time.time(),
            "output": "",
            "exit_code": None,
            "domain": domain,
            "mode": mode,
        }

    try:
        proc = subprocess.Popen(
            cmd, cwd=repo_root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1,
        )
        buf: List[str] = []
        for line in proc.stdout:  # type: ignore[union-attr]
            buf.append(line)
            if len(buf) > 2000:
                buf = buf[-1500:]
            with _jobs_lock:
                _jobs[key]["output"] = "".join(buf)
        proc.wait(timeout=3600)
        with _jobs_lock:
            _jobs[key]["output"] = "".join(buf)
            _jobs[key]["status"] = "done" if proc.returncode == 0 else "error"
            _jobs[key]["exit_code"] = proc.returncode
    except subprocess.TimeoutExpired:
        proc.kill()
        with _jobs_lock:
            _jobs[key]["status"] = "error"
            _jobs[key]["exit_code"] = -1
            _jobs[key]["output"] += "\nTimed out after 3600s"
    except Exception as exc:
        with _jobs_lock:
            _jobs[key]["status"] = "error"
            _jobs[key]["exit_code"] = -1
            _jobs[key]["output"] += f"\n{exc}"


def _parse_inventory(repo_root: Path) -> Dict[str, Any]:
    """Parse config/inventory.ini to extract host group counts."""
    inv_path = repo_root / "config" / "inventory.ini"
    result: Dict[str, Any] = {
        "file": str(inv_path.relative_to(repo_root)) if inv_path.exists() else None,
        "node_servers": [],
        "switch_servers": [],
        "bmc_servers": [],
    }
    if not inv_path.exists():
        return result

    try:
        cp = configparser.ConfigParser(allow_no_value=True)
        cp.read(str(inv_path))
        for section in cp.sections():
            key = section.replace(":", "_").replace(" ", "_").lower()
            if key in result and isinstance(result[key], list):
                result[key] = [h for h in cp.options(section) if h and not h.startswith("#")]
            elif "node" in key:
                result["node_servers"] = [h for h in cp.options(section) if h and not h.startswith("#")]
            elif "switch" in key:
                result["switch_servers"] = [h for h in cp.options(section) if h and not h.startswith("#")]
            elif "bmc" in key:
                result["bmc_servers"] = [h for h in cp.options(section) if h and not h.startswith("#")]
    except Exception:
        pass
    return result


def _find_latest_json(directory: Path, pattern: str) -> Optional[Dict[str, Any]]:
    """Find the most recently modified JSON file matching a glob pattern."""
    if not directory.exists():
        return None
    matches = sorted(directory.rglob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    if not matches:
        return None
    try:
        return json.loads(matches[0].read_text())
    except Exception:
        return None


def _collect_debug_summaries(results_dir: Path) -> Dict[str, Any]:
    """Aggregate the latest debug summary JSONs for CPU, GPU, NIC, Switch."""
    sections: Dict[str, Any] = {}
    for domain in ("cpu", "gpu", "nic", "switch"):
        domain_dir = results_dir / f"{domain}_debug"
        if not domain_dir.exists():
            domain_dir = results_dir / "debug"

        summary = _find_latest_json(domain_dir if domain_dir.exists() else results_dir,
                                     f"*{domain}_debug_summary*.json")
        if summary:
            sections[domain] = summary
        else:
            log_pattern = f"*{domain}_debug_details*.log"
            log_files = sorted(
                (results_dir).rglob(log_pattern),
                key=lambda p: p.stat().st_mtime, reverse=True,
            ) if results_dir.exists() else []
            if log_files:
                checks = _parse_log_checks(log_files[0])
                sections[domain] = {
                    "hostname": log_files[0].parent.name,
                    "timestamp": _timestamp_from_path(log_files[0]),
                    "all_checks": checks,
                    "has_failures": any("FAIL" in c for c in checks),
                    "has_warnings": any("WARN" in c for c in checks),
                    "failed_checks": [c for c in checks if "FAIL" in c],
                    "warning_checks": [c for c in checks if "WARN" in c],
                }
            else:
                sections[domain] = None
    return sections


def _parse_log_checks(log_path: Path) -> List[str]:
    """Extract PASS/WARN/FAIL/SKIP lines from a debug detail log."""
    checks: List[str] = []
    try:
        text = log_path.read_text(errors="replace")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith(("PASS -", "FAIL -", "WARN -", "SKIP -")):
                checks.append(stripped)
            elif re.match(r"Phase \d+:", stripped):
                checks.append(stripped)
    except Exception:
        pass
    return checks


def _timestamp_from_path(path: Path) -> str:
    """Extract a timestamp string from a filename like *_details.20260315_143022.log."""
    m = re.search(r"(\d{8}_\d{6})", path.name)
    return m.group(1) if m else ""


def _scan_results(results_dir: Path, domain: str) -> Dict[str, Any]:
    """Scan a results subdirectory and return file listings + latest JSON data."""
    target = results_dir / domain
    if not target.exists():
        for d in results_dir.iterdir():
            if d.is_dir() and domain in d.name:
                target = d
                break
    if not target.exists():
        return {"domain": domain, "files": [], "data": None}

    files: List[Dict[str, str]] = []
    for f in sorted(target.rglob("*"), key=lambda p: p.stat().st_mtime, reverse=True)[:50]:
        if f.is_file():
            files.append({
                "name": str(f.relative_to(results_dir)),
                "size": f.stat().st_size,
                "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(f.stat().st_mtime)),
            })

    latest = _find_latest_json(target, "*.json")
    return {"domain": domain, "files": files, "data": latest}


class ClusterManagerApiHandler(BaseHTTPRequestHandler):
    server_version = "ClusterManagerAPI/0.1"

    def _cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._cors_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _json(self, code: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self._cors_headers()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Expected JSON object")
        return data

    def _repo_root(self) -> Path:
        return self.server.repo_root  # type: ignore[attr-defined]

    def _results_dir(self) -> Path:
        return self.server.results_dir  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args: Any) -> None:
        log.info(fmt, *args)

    _STATIC_PREFIXES = ("css/", "css/skins/", "css/fonts/", "js/")

    _MIME = {
        ".html": "text/html", ".css": "text/css", ".js": "application/javascript",
        ".json": "application/json", ".woff2": "font/woff2", ".woff": "font/woff",
        ".ttf": "font/ttf", ".svg": "image/svg+xml", ".png": "image/png",
    }

    _PAGES = {"install", "network", "test", "monitor", "debug", "fabric", "present"}

    def _serve_file(self, path: Path) -> None:
        if not path.exists():
            self._json(HTTPStatus.NOT_FOUND, {"error": f"not found: {path.name}"})
            return
        raw = path.read_bytes()
        mime = self._MIME.get(path.suffix, "application/octet-stream")
        ct = f"{mime}; charset=utf-8" if mime.startswith("text/") else mime
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    # ── GET routing ───────────────────────────────────────────────

    def do_GET(self) -> None:
        path = self.path.split("?")[0]

        if path in {"/", "/dashboard", "/index.html"}:
            self._serve_file(self._repo_root() / "pages" / "index.html")
            return

        bare = path.lstrip("/").removesuffix(".html")
        if bare in self._PAGES:
            self._serve_file(self._repo_root() / "pages" / f"{bare}.html")
            return

        clean = path.lstrip("/")
        if any(clean.startswith(p) for p in self._STATIC_PREFIXES):
            safe = Path(clean)
            if ".." not in safe.parts:
                self._serve_file(self._repo_root() / safe)
                return

        if path == "/api/health":
            self._json(HTTPStatus.OK, {"status": "ok", "uptime_s": int(time.time() - self.server.start_time)})  # type: ignore[attr-defined]
            return

        if path == "/api/inventory":
            inv = _parse_inventory(self._repo_root())
            self._json(HTTPStatus.OK, inv)
            return

        if path == "/api/status":
            with _jobs_lock:
                snapshot = dict(_jobs)
            self._json(HTTPStatus.OK, {"jobs": snapshot})
            return

        if path == "/api/install/status":
            with _jobs_lock:
                install_jobs = {k: v for k, v in _jobs.items() if k.startswith("install:")}
            self._json(HTTPStatus.OK, {"phases": install_jobs})
            return

        if path == "/api/debug/summary":
            summaries = _collect_debug_summaries(self._results_dir())
            self._json(HTTPStatus.OK, {"sections": summaries})
            return

        if path == "/api/fabric/report":
            report = _scan_results(self._results_dir(), "networking")
            self._json(HTTPStatus.OK, report)
            return

        parts = [p for p in path.split("/") if p]

        if len(parts) == 4 and parts[:2] == ["api", "jobs"] and parts[3] == "output":
            job_key = parts[2].replace("-", ":", 1)
            with _jobs_lock:
                job = _jobs.get(job_key)
            if not job:
                self._json(HTTPStatus.NOT_FOUND, {"error": f"no job: {job_key}"})
            else:
                self._json(HTTPStatus.OK, {
                    "key": job_key,
                    "status": job["status"],
                    "output": job["output"],
                    "exit_code": job["exit_code"],
                })
            return

        if len(parts) == 3 and parts[0] == "api" and parts[1] == "results":
            domain = parts[2]
            result = _scan_results(self._results_dir(), domain)
            self._json(HTTPStatus.OK, result)
            return

        self._json(HTTPStatus.NOT_FOUND, {"error": f"unknown path: {path}"})

    # ── POST routing ──────────────────────────────────────────────

    def do_POST(self) -> None:
        try:
            data = self._read_json()
        except Exception as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": f"invalid json: {exc}"})
            return

        parts = [p for p in self.path.split("/") if p]

        if len(parts) == 3 and parts[0] == "api" and parts[2] == "run":
            domain = parts[1]
            self._run_domain(domain, data)
            return

        if self.path == "/api/fabric/discover":
            self._run_domain("network", {"mode": "discovery"})
            return

        self._json(HTTPStatus.NOT_FOUND, {"error": f"unknown path: {self.path}"})

    def _run_domain(self, domain: str, data: Dict[str, Any]) -> None:
        if domain not in _RUNNERS:
            self._json(HTTPStatus.BAD_REQUEST, {"error": f"unknown domain: {domain}"})
            return

        mode = str(data.get("mode", data.get("phase", "all")))
        if mode not in _RUNNERS[domain]["modes"]:
            self._json(HTTPStatus.BAD_REQUEST, {
                "error": f"invalid mode '{mode}' for {domain}",
                "valid_modes": _RUNNERS[domain]["modes"],
            })
            return

        key = f"{domain}:{mode}"
        with _jobs_lock:
            if key in _jobs and _jobs[key].get("status") == "running":
                self._json(HTTPStatus.CONFLICT, {"error": f"{key} is already running"})
                return

        threading.Thread(
            target=_run_script,
            args=(self._repo_root(), domain, mode),
            daemon=True,
        ).start()

        self._json(HTTPStatus.ACCEPTED, {
            "status": "started",
            "domain": domain,
            "mode": mode,
            "cli": f"./{_RUNNERS[domain]['script']} {mode}",
        })


def main() -> int:
    ap = argparse.ArgumentParser(description="HTTP API for Cluster Manager dashboard")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8686)
    ap.add_argument("--repo-root", default=".")
    ap.add_argument("--results-dir", default=None,
                    help="Results directory (default: <repo-root>/results)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    repo_root = Path(args.repo_root).resolve()
    results_dir = Path(args.results_dir).resolve() if args.results_dir else repo_root / "results"

    server = ThreadingHTTPServer((args.host, args.port), ClusterManagerApiHandler)
    server.repo_root = repo_root  # type: ignore[attr-defined]
    server.results_dir = results_dir  # type: ignore[attr-defined]
    server.start_time = time.time()  # type: ignore[attr-defined]

    print(f"Cluster Manager API listening on http://{args.host}:{args.port}")
    print(f"Dashboard: http://{args.host}:{args.port}/dashboard")
    print(f"Repo root: {repo_root}")
    print(f"Results:   {results_dir}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
