#!/usr/bin/env python3
"""Extract user prompts and completed work summaries from Codex or ZCode sessions."""

import argparse
import datetime
import json
import sqlite3
import sys
from pathlib import Path
from typing import Iterable, List, Optional, Tuple


def _extract_content_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                t = item.get("type")
                if t in ("input_text", "output_text", "text") and isinstance(item.get("text"), str):
                    parts.append(item["text"])
                elif isinstance(item.get("text"), str):
                    parts.append(item["text"])
        return "\n".join(parts)
    return ""


def _is_synthetic_user_prompt(text: str) -> bool:
    prefixes = (
        "<environment_context>",
        "# AGENTS.md",
        "<INSTRUCTIONS>",
        "Called the ",
        "Note: ",
        "The TodoWrite tool",
        "This session is being continued",
        "Available agent types for the Agent tool:",
    )
    return text.startswith(prefixes)


def find_codex_files(codex_id: str, codex_root: Path) -> List[Path]:
    sessions_dir = codex_root / "sessions"
    if not sessions_dir.exists():
        return []
    matches = sorted(sessions_dir.rglob(f"*{codex_id}*.jsonl"))
    return matches


def extract_codex(
    files: Iterable[Path],
    since: Optional[str] = None,
    user_only: bool = False,
    max_chars: int = 1200,
) -> List[Tuple[str, str, str]]:
    results: List[Tuple[str, str, str]] = []
    for path in files:
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                ts = (obj.get("timestamp") or "")[:19]
                if since and ts and ts < since:
                    continue
                t = obj.get("type")
                payload = obj.get("payload") or {}
                if t == "response_item" and payload.get("type") == "message" and payload.get("role") == "user":
                    txt = _extract_content_text(payload.get("content", "")).strip()
                    if txt and not _is_synthetic_user_prompt(txt):
                        results.append((ts, "USER", txt[:max_chars]))
                elif not user_only and t == "event_msg" and payload.get("type") == "task_complete":
                    txt = (payload.get("last_agent_message") or "").strip()
                    if txt:
                        results.append((ts, "DONE", txt[:max_chars]))
    return results


def extract_zcode_sqlite(
    session_id: str,
    db_path: Path,
    since: Optional[str] = None,
    user_only: bool = False,
    max_chars: int = 1200,
) -> List[Tuple[str, str, str]]:
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    rows = cur.execute(
        """
        SELECT m.id, m.sequence, m.time_created, m.data, p.data
        FROM message m
        JOIN part p ON p.message_id = m.id
        WHERE m.session_id = ?
        ORDER BY m.sequence ASC, p.sequence ASC
        """,
        (session_id,),
    ).fetchall()
    conn.close()

    by_msg = {}
    order = []
    for mid, seq, tc, mdata, pdata in rows:
        if mid not in by_msg:
            md = json.loads(mdata)
            by_msg[mid] = {"seq": seq, "time": tc, "role": md.get("role"), "texts": []}
            order.append(mid)
        pd = json.loads(pdata)
        if pd.get("type") == "text" and pd.get("text"):
            by_msg[mid]["texts"].append(pd["text"])

    results: List[Tuple[str, str, str]] = []
    for mid in order:
        info = by_msg[mid]
        role = info["role"]
        if role not in ("user", "assistant"):
            continue
        if user_only and role != "user":
            continue
        txt = "\n".join(info["texts"]).strip()
        if not txt:
            continue
        if role == "user" and _is_synthetic_user_prompt(txt):
            continue
        ts = ""
        if info["time"]:
            ts = datetime.datetime.fromtimestamp(info["time"] / 1000).strftime("%Y-%m-%dT%H:%M:%S")
        if since and ts and ts < since:
            continue
        label = "USER" if role == "user" else "ASSISTANT"
        results.append((ts, label, txt[:max_chars]))
    return results


def extract_zcode_rollout(
    rollout_path: Path,
    since: Optional[str] = None,
    user_only: bool = False,
    max_chars: int = 1200,
) -> List[Tuple[str, str, str]]:
    seen = set()
    results: List[Tuple[str, str, str]] = []
    with rollout_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = (entry.get("startedAt") or "")[:19]
            if since and ts and ts < since:
                continue
            for m in entry.get("request", {}).get("messages", []):
                role = m.get("role")
                if role not in ("user", "assistant"):
                    continue
                if user_only and role != "user":
                    continue
                txt = _extract_content_text(m.get("content", "")).strip()
                if not txt or txt in seen:
                    continue
                if role == "user" and _is_synthetic_user_prompt(txt):
                    continue
                seen.add(txt)
                results.append((ts, role.upper(), txt[:max_chars]))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex-id", help="Codex thread UUID (strip codex://threads/ prefix if present)")
    parser.add_argument("--codex-file", action="append", help="Explicit path to Codex rollout .jsonl file")
    parser.add_argument("--zcode-id", help="ZCode session id (e.g. sess_xxxxxxxx-...)")
    parser.add_argument("--since", help="Filter entries at or after ISO timestamp prefix (e.g. 2026-11-16T13:00:00)")
    parser.add_argument("--user-only", action="store_true", help="Emit only user messages")
    parser.add_argument("--max-chars", type=int, default=1200, help="Max characters per message (default 1200)")
    parser.add_argument("--codex-home", default=str(Path.home() / ".codex"))
    parser.add_argument("--zcode-home", default=str(Path.home() / ".zcode"))
    args = parser.parse_args()

    items: List[Tuple[str, str, str]] = []

    if args.codex_id or args.codex_file:
        files: List[Path] = []
        if args.codex_file:
            files.extend(Path(p).expanduser() for p in args.codex_file)
        if args.codex_id:
            cid = args.codex_id.replace("codex://threads/", "").strip()
            files.extend(find_codex_files(cid, Path(args.codex_home).expanduser()))
        if not files:
            print("No matching Codex session rollout files found.", file=sys.stderr)
            return 1
        print(f"# Codex rollout files ({len(files)}):", file=sys.stderr)
        for f in files:
            print(f"#   {f}", file=sys.stderr)
        items = extract_codex(files, since=args.since, user_only=args.user_only, max_chars=args.max_chars)
    elif args.zcode_id:
        sid = args.zcode_id.strip()
        if sid.endswith(".zcode-session"):
            sid = Path(sid).stem
        zhome = Path(args.zcode_home).expanduser()
        db_path = zhome / "cli" / "db" / "db.sqlite"
        rollout_path = zhome / "cli" / "rollout" / f"model-io-{sid}.jsonl"
        if db_path.exists():
            items = extract_zcode_sqlite(sid, db_path, since=args.since, user_only=args.user_only, max_chars=args.max_chars)
        if not items and rollout_path.exists():
            items = extract_zcode_rollout(rollout_path, since=args.since, user_only=args.user_only, max_chars=args.max_chars)
        if not items:
            print(f"No messages found for ZCode session {sid}.", file=sys.stderr)
            return 1
    else:
        parser.error("Provide --codex-id/--codex-file or --zcode-id")

    for idx, (ts, role, text) in enumerate(items):
        print(f"\n[{idx:03d}] {ts} {role}")
        print(text)
    print(f"\n# Total extracted messages: {len(items)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
