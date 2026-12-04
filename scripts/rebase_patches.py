#!/usr/bin/env python3
"""Rebase a file-grouped fork patch stack onto upstream and auto-resolve safe diff3 conflicts.

Subcommands:
  apply   --patches DIR [--write-patches DIR]
          Run inside an already-checked-out upstream git repo at TARGET HEAD.
          Exits 0 on clean/auto-resolved rebase (writes auto_resolved=true/false to GITHUB_OUTPUT),
          exits 2 if an unresolvable semantic conflict remains (after aborting cleanly),
          exits 1 on invalid BASE / patch mismatch.

  refresh --upstream-url URL [--upstream-branch BRANCH] --patches DIR
          Clone upstream to a temporary directory, rebase patches onto upstream HEAD,
          and update BASE + *.patch in DIR if anything changed or resolved cleanly.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CONFLICT_RE = re.compile(
    r"<<<<<<< [^\n]*\n(.*?)\|\|\|\|\|\|\| [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n",
    re.S,
)


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def _split_lines_keep(block: str) -> list[str]:
    return block.splitlines() if block else []


def _join_lines(lines: list[str]) -> str:
    return ("\n".join(lines) + "\n") if lines else ""


def _brace_balance(lines: list[str]) -> tuple[bool, int, int]:
    """Return (never_negative, net_curly, net_paren) ignoring // comments and string literals."""
    curly = 0
    paren = 0
    for ln in lines:
        code = ln.split("//", 1)[0]
        in_str = False
        esc = False
        for ch in code:
            if esc:
                esc = False
                continue
            if ch == "\\":
                esc = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if in_str:
                continue
            if ch == "{":
                curly += 1
            elif ch == "}":
                curly -= 1
                if curly < 0:
                    return False, curly, paren
            elif ch == "(":
                paren += 1
            elif ch == ")":
                paren -= 1
                if paren < 0:
                    return False, curly, paren
    return True, curly, paren


def _is_balanced(lines: list[str]) -> bool:
    ok, curly, paren = _brace_balance(lines)
    return ok and curly == 0 and paren == 0


def _param_labels(lines: list[str]) -> set[str]:
    labels: set[str] = set()
    for ln in lines:
        m = re.match(r"^\s*([A-Za-z_]\w*)\s*:", ln)
        if m:
            labels.add(m.group(1))
    return labels


def _resolve_hunk(ours: str, base: str, theirs: str, filename: str, _depth: int = 0) -> tuple[str | None, str | None]:
    """Return (resolved_block_with_trailing_newline, rule_name) or (None, None) if unsafe."""
    if ours == theirs:
        return ours, "identical"
    if theirs == base:
        return ours, "theirs-noop"
    if ours == base:
        return theirs, "ours-noop"

    # Pure whitespace / re-indentation on one side.
    if base.strip() and _norm_ws(ours) == _norm_ws(base) and _norm_ws(theirs) != _norm_ws(base):
        return theirs, "whitespace-ours"
    if base.strip() and _norm_ws(theirs) == _norm_ws(base) and _norm_ws(ours) != _norm_ws(base):
        return ours, "whitespace-theirs"

    # Pure dual-insertion at an identical empty base boundary (e.g. .equatable() + .overlay(...),
    # non-overlapping properties, or strings.xml entries).
    if base == "":
        o_stripped = ours.rstrip("\n")
        t_stripped = theirs.rstrip("\n")
        if o_stripped and t_stripped:
            return o_stripped + "\n" + t_stripped + "\n", "dual-insertion"
        return (o_stripped or t_stripped) + "\n", "dual-insertion"

    # Swift `if <cond> {` extended on both sides with `} else if <cond> {` (or `else if`) guard branches.
    base_lines = [ln for ln in _split_lines_keep(base) if ln.strip()]
    if len(base_lines) == 1 and re.match(r"^\s*if\s+.+\{\s*$", base_lines[0]):
        orig_cond = base_lines[0].strip()
        ours_lines = _split_lines_keep(ours.rstrip("\n"))
        theirs_lines = _split_lines_keep(theirs.rstrip("\n"))
        valid_tails = (f"}} else {orig_cond}", f"else {orig_cond}")
        if (
            ours_lines
            and theirs_lines
            and ours_lines[-1].strip() in valid_tails
            and theirs_lines[-1].strip() in valid_tails
            and re.match(r"^\s*if\s+.+\{\s*$", ours_lines[0])
            and re.match(r"^\s*if\s+.+\{\s*$", theirs_lines[0])
        ):
            lead_ws = re.match(r"^(\s*)", ours_lines[0]).group(1)
            prefix = "} else " if ours_lines[-1].strip().startswith("}") else "else "
            chained_ours = [lead_ws + prefix + ours_lines[0].lstrip()] + ours_lines[1:]
            merged = "\n".join(theirs_lines[:-1] + chained_ours) + "\n"
            return merged, "swift-else-if-chain"

    # strings.xml additive entries with slightly overlapping context.
    if filename.endswith("strings.xml") and base.strip().startswith("<string ") and ours.strip().startswith("<string ") and theirs.strip().startswith("<string "):
        seen = set()
        combined: list[str] = []
        for ln in _split_lines_keep(ours) + _split_lines_keep(theirs):
            key = ln.strip()
            if key and key not in seen:
                seen.add(key)
                combined.append(ln)
        if combined:
            return "\n".join(combined) + "\n", "strings-xml-union"

    if _depth == 0:
        o_lines = _split_lines_keep(ours)
        b_lines = _split_lines_keep(base)
        t_lines = _split_lines_keep(theirs)

        # Peel shared leading and trailing lines across all three sides.
        lead = 0
        min_len = min(len(o_lines), len(b_lines), len(t_lines))
        while lead < min_len and o_lines[lead] == b_lines[lead] == t_lines[lead]:
            lead += 1
        trail = 0
        rem_min = min(len(o_lines) - lead, len(b_lines) - lead, len(t_lines) - lead)
        while trail < rem_min and o_lines[-1 - trail] == b_lines[-1 - trail] == t_lines[-1 - trail]:
            trail += 1
        if lead > 0 or trail > 0:
            o_end = len(o_lines) - trail
            b_end = len(b_lines) - trail
            t_end = len(t_lines) - trail
            mid_res, mid_rule = _resolve_hunk(
                _join_lines(o_lines[lead:o_end]),
                _join_lines(b_lines[lead:b_end]),
                _join_lines(t_lines[lead:t_end]),
                filename,
                _depth=1,
            )
            if mid_res is not None:
                merged_lines = o_lines[:lead] + _split_lines_keep(mid_res) + (o_lines[o_end:] if trail else [])
                return _join_lines(merged_lines), mid_rule

        # Disjoint sub-hunk edits: one side left base prefix intact, the other left base suffix intact.
        for k in range(1, len(b_lines)):
            b_head, b_tail = b_lines[:k], b_lines[k:]
            if len(o_lines) >= k and len(t_lines) >= len(b_tail) and o_lines[:k] == b_head and t_lines[-len(b_tail):] == b_tail:
                o_tail = o_lines[k:]
                t_head = t_lines[: len(t_lines) - len(b_tail)]
                if _is_balanced(t_head) and _is_balanced(o_tail):
                    return _join_lines(t_head + o_tail), "disjoint-subhunk"
            if len(t_lines) >= k and len(o_lines) >= len(b_tail) and t_lines[:k] == b_head and o_lines[-len(b_tail):] == b_tail:
                t_tail = t_lines[k:]
                o_head = o_lines[: len(o_lines) - len(b_tail)]
                if _is_balanced(o_head) and _is_balanced(t_tail):
                    return _join_lines(o_head + t_tail), "disjoint-subhunk"

        # Pure balanced prefix/suffix insertion on one side while the other side modifies base.
        b_ok, b_curly, b_paren = _brace_balance(b_lines)
        if b_lines and b_ok:
            # ours inserted prefix before base
            if len(o_lines) > len(b_lines) and o_lines[-len(b_lines):] == b_lines:
                ins = o_lines[: len(o_lines) - len(b_lines)]
                t_ok, t_curly, t_paren = _brace_balance(t_lines)
                if _is_balanced(ins) and t_lines and t_ok and (t_curly, t_paren) == (b_curly, b_paren):
                    return _join_lines(ins + t_lines), "prefix-insertion"
            # theirs inserted prefix before base
            if len(t_lines) > len(b_lines) and t_lines[-len(b_lines):] == b_lines:
                ins = t_lines[: len(t_lines) - len(b_lines)]
                o_ok, o_curly, o_paren = _brace_balance(o_lines)
                if _is_balanced(ins) and o_lines and o_ok and (o_curly, o_paren) == (b_curly, b_paren):
                    return _join_lines(ins + o_lines), "prefix-insertion"
            # ours appended suffix after base
            if len(o_lines) > len(b_lines) and o_lines[: len(b_lines)] == b_lines:
                ins = o_lines[len(b_lines):]
                t_ok, t_curly, t_paren = _brace_balance(t_lines)
                if _is_balanced(ins) and t_lines and t_ok and (t_curly, t_paren) == (b_curly, b_paren):
                    return _join_lines(t_lines + ins), "suffix-insertion"
            # theirs appended suffix after base
            if len(t_lines) > len(b_lines) and t_lines[: len(b_lines)] == b_lines:
                ins = t_lines[len(b_lines):]
                o_ok, o_curly, o_paren = _brace_balance(o_lines)
                if _is_balanced(ins) and o_lines and o_ok and (o_curly, o_paren) == (b_curly, b_paren):
                    return _join_lines(o_lines + ins), "suffix-insertion"

        # Trailing-comma parameter / argument list dual-append.
        if b_lines and len(o_lines) > len(b_lines) and len(t_lines) > len(b_lines) and not b_lines[-1].rstrip().endswith(","):
            comma_prefix = b_lines[:-1] + [b_lines[-1].rstrip() + ","]
            if o_lines[: len(b_lines)] == comma_prefix and t_lines[: len(b_lines)] == comma_prefix:
                o_add = o_lines[len(b_lines):]
                t_add = t_lines[len(b_lines):]
                o_labels = _param_labels(o_add)
                t_labels = _param_labels(t_add)
                if (
                    o_labels
                    and t_labels
                    and o_labels.isdisjoint(t_labels)
                    and _is_balanced(o_add)
                    and _is_balanced(t_add)
                    and not o_add[-1].rstrip().endswith(")")
                    and not t_add[-1].rstrip().endswith(")")
                ):
                    if not o_add[-1].rstrip().endswith(","):
                        o_add = o_add[:-1] + [o_add[-1].rstrip() + ","]
                    return _join_lines(comma_prefix + o_add + t_add), "param-list-dual-append"

    return None, None


def resolve_diff3_text(text: str, filename: str = "") -> tuple[str, list[str], int]:
    """Attempt safe resolution of all diff3 conflict blocks in `text`.

    Returns (new_text, applied_rule_names, unresolved_count).
    """
    applied: list[str] = []
    unresolved = 0
    out: list[str] = []
    pos = 0
    for match in CONFLICT_RE.finditer(text):
        out.append(text[pos : match.start()])
        ours, base, theirs = match.group(1), match.group(2), match.group(3)
        resolved, rule = _resolve_hunk(ours, base, theirs, filename)
        if resolved is not None:
            out.append(resolved)
            applied.append(rule or "resolved")
        else:
            out.append(match.group(0))
            unresolved += 1
        pos = match.end()
    out.append(text[pos:])
    return "".join(out), applied, unresolved


def _git(repo: Path, *args: str, check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        text=True,
        capture_output=True,
        check=check,
        env=merged_env,
    )


def _write_github_output(values: dict[str, str]) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        for k, v in values.items():
            f.write(f"{k}={v}\n")


def _export_patches(repo: Path, target: str, patches_dir: Path, expected_names: list[str]) -> list[str]:
    """Write updated *.patch files from `target..HEAD` and verify clean `git apply --index --check`."""
    commits_raw = _git(repo, "rev-list", "--reverse", f"{target}..HEAD").stdout.strip()
    commits = commits_raw.splitlines() if commits_raw else []
    written: list[str] = []
    seen_names: set[str] = set()
    for c in commits:
        name = _git(repo, "log", "-1", "--format=%s", c).stdout.strip()
        if not name.endswith(".patch"):
            continue
        parent = _git(repo, "rev-parse", f"{c}^").stdout.strip()
        diff = _git(repo, "diff", "--binary", parent, c).stdout
        if not diff.strip():
            continue
        out_path = patches_dir / name
        out_path.write_text(diff, encoding="utf-8")
        written.append(name)
        seen_names.add(name)
    # Remove any patch upstream completely adopted and dropped.
    for old_name in expected_names:
        if old_name not in seen_names:
            old_path = patches_dir / old_name
            if old_path.exists():
                old_path.unlink()
    (patches_dir / "BASE").write_text(target + "\n", encoding="utf-8")

    # Verify fresh apply onto clean `target` before returning.
    head_sha = _git(repo, "rev-parse", "HEAD").stdout.strip()
    try:
        _git(repo, "checkout", "-q", "--detach", target)
        for p in sorted(patches_dir.glob("*.patch")):
            res = _git(repo, "apply", "--index", str(p), check=False)
            if res.returncode != 0:
                raise RuntimeError(f"Freshly exported {p.name} failed clean apply check:\n{res.stderr}")
    finally:
        _git(repo, "reset", "-q", "--hard", head_sha, check=False)
        _git(repo, "checkout", "-q", "-B", "patched", head_sha, check=False)
    return written


def apply_and_rebase(repo: Path, patches_dir: Path, write_patches_dir: Path | None = None, max_steps: int = 30) -> int:
    """Apply `patches_dir/*.patch` on BASE inside `repo` and rebase onto current HEAD.

    Returns 0 on success, 2 on unresolvable conflict, 1 on fatal patch/BASE mismatch.
    """
    _git(repo, "config", "user.name", "fork-ci")
    _git(repo, "config", "user.email", "fork-ci@users.noreply.github.com")
    _git(repo, "config", "merge.conflictStyle", "diff3")

    target = _git(repo, "rev-parse", "HEAD").stdout.strip()
    base_file = patches_dir / "BASE"
    base = base_file.read_text(encoding="utf-8").strip() if base_file.exists() else ""
    if not base or _git(repo, "cat-file", "-e", f"{base}^{{commit}}", check=False).returncode != 0:
        print(f"::warning::{patches_dir.name}/BASE is missing or unknown; applying patches directly.")
        base = target

    patch_files = sorted(patches_dir.glob("*.patch"))
    patch_names = [p.name for p in patch_files]
    _git(repo, "checkout", "-q", "-B", "patched", base)
    for patch in patch_files:
        res = _git(repo, "apply", "--index", str(patch), check=False)
        if res.returncode != 0:
            print(f"::error::{patch.name} does not apply to its own base {base[:10]}:\n{res.stderr}", file=sys.stderr)
            return 1
        _git(repo, "commit", "-q", "--allow-empty", "-m", patch.name)

    auto_resolved = False
    resolved_notes: list[str] = []
    if base != target:
        rb = _git(repo, "rebase", "-q", "--empty=drop", "--onto", target, base, "patched", check=False)
        steps = 0
        while rb.returncode != 0:
            steps += 1
            if steps > max_steps:
                _git(repo, "rebase", "--abort", check=False)
                _write_github_output({"conflict_commit": "max-steps", "conflict_files": ""})
                return 2
            conflict_commit = _git(repo, "log", "-1", "--format=%s", "REBASE_HEAD", check=False).stdout.strip() or "unknown"
            unmerged_raw = _git(repo, "diff", "--name-only", "--diff-filter=U").stdout.strip()
            unmerged = [line for line in unmerged_raw.splitlines() if line]
            if not unmerged:
                _git(repo, "rebase", "--abort", check=False)
                _write_github_output({"conflict_commit": conflict_commit, "conflict_files": ""})
                return 2

            still_conflicted: list[str] = []
            for rel in unmerged:
                fpath = repo / rel
                if not fpath.is_file():
                    still_conflicted.append(rel)
                    continue
                content = fpath.read_text(encoding="utf-8", errors="replace")
                new_content, rules, unresolved = resolve_diff3_text(content, rel)
                if unresolved == 0 and "<<<<<<< " not in new_content:
                    fpath.write_text(new_content, encoding="utf-8")
                    _git(repo, "add", rel)
                    auto_resolved = True
                    resolved_notes.append(f"{conflict_commit}:{rel} ({','.join(rules)})")
                else:
                    still_conflicted.append(rel)

            if still_conflicted:
                _git(repo, "rebase", "--abort", check=False)
                _write_github_output({
                    "auto_resolved": "false",
                    "conflict_commit": conflict_commit,
                    "conflict_files": " ".join(still_conflicted),
                })
                print(
                    f"Unresolved conflict in {conflict_commit}: {' '.join(still_conflicted)}",
                    file=sys.stderr,
                )
                return 2

            rb = _git(repo, "rebase", "--continue", check=False, env={"GIT_EDITOR": "true"})

        print(f"Rebased patches from {base[:10]} onto {target[:10]}" + (" (with auto-resolution)." if auto_resolved else "."))
        for note in resolved_notes:
            print(f"  auto-resolved: {note}")
        # Fork: hand the auto-resolved spots to the workflow so they land in the commit message and
        # the release notes, where a surprise in the app can be traced back to them.
        notes_file = os.environ.get("REBASE_NOTES_FILE")
        if notes_file and resolved_notes:
            with open(notes_file, "a", encoding="utf-8") as f:
                for note in resolved_notes:
                    f.write(note + "\n")

    if write_patches_dir is not None and base != target:
        written = _export_patches(repo, target, write_patches_dir, patch_names)
        print(f"Exported {len(written)} patch(es) to {write_patches_dir} at BASE {target[:10]}.")

    _write_github_output({
        "auto_resolved": "true" if auto_resolved else "false",
        "rebased": "true" if base != target else "false",
        "target_sha": target,
    })
    return 0


def refresh_patches(upstream_url: str, upstream_branch: str, patches_dir: Path) -> int:
    base_file = patches_dir / "BASE"
    current_base = base_file.read_text(encoding="utf-8").strip() if base_file.exists() else ""
    with tempfile.TemporaryDirectory(prefix="rebase-refresh-") as tmp:
        src = Path(tmp) / "src"
        subprocess.run(
            ["git", "clone", "--filter=blob:none", "--branch", upstream_branch, upstream_url, str(src)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        head = _git(src, "rev-parse", "HEAD").stdout.strip()
        if current_base == head:
            print(f"Patches already at upstream HEAD {head[:10]}.")
            _write_github_output({"changed": "false", "target_sha": head})
            return 0
        rc = apply_and_rebase(src, patches_dir, write_patches_dir=patches_dir)
        _write_github_output({"changed": "true" if rc == 0 else "false", "target_sha": head})
        return rc


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply/refresh file-grouped fork patches.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_apply = sub.add_parser("apply")
    p_apply.add_argument("--repo", default=".", help="Path to upstream working tree (default: .)")
    p_apply.add_argument("--patches", required=True, help="Directory with BASE and *.patch files")
    p_apply.add_argument("--write-patches", default=None, help="Optionally write refreshed BASE & patches here")

    p_refresh = sub.add_parser("refresh")
    p_refresh.add_argument("--upstream-url", required=True)
    p_refresh.add_argument("--upstream-branch", default="main")
    p_refresh.add_argument("--patches", required=True)

    args = parser.parse_args()
    if args.cmd == "apply":
        write_dir = Path(args.write_patches).resolve() if args.write_patches else None
        return apply_and_rebase(Path(args.repo).resolve(), Path(args.patches).resolve(), write_dir)
    if args.cmd == "refresh":
        return refresh_patches(args.upstream_url, args.upstream_branch, Path(args.patches).resolve())
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
