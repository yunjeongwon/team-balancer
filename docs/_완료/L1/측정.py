"""LLM/원격 저장 없이 L1의 실제 팀 생성과 후보 수를 재측정한다.

실행: uv run --frozen python docs/_완료/L1/측정.py
이전 코드: 같은 명령에 --revision 3cb4c68 추가 (git show로 읽기만 한다).
고정 입력 비교: --sampling fixed 추가. 기본 shared는 원본 sim2.py의 RNG 사용법.
"""

import argparse
from collections import Counter
import hashlib
from itertools import combinations
import json
from pathlib import Path
import random
import runpy
import subprocess
import sys
import types
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import app.graph.nodes.score_fetch_node as current_fetch
import app.utils.build_balanced_teams as current_builder
from app.constants import PLACEHOLDER_MEMBER


def revision_module(revision, path, name):
    """이 저장소의 명시한 리비전만 읽는다. 체크아웃/파일 수정은 하지 않는다."""
    source = subprocess.run(
        ["git", "show", f"{revision}:{path}"], cwd=ROOT,
        check=True, capture_output=True, text=True,
    ).stdout
    module = types.ModuleType(name)
    sys.modules[name] = module
    exec(compile(source, path, "exec"), module.__dict__)
    return module


def cumulative_key(a, b, scores):
    # 검산은 제품의 키 함수를 재사용하지 않고 정의에서 직접 계산한다.
    return tuple(
        abs(sum(scores[m] >= s for m in a) - sum(scores[m] >= s for m in b))
        for s in sorted(set(scores.values()), reverse=True)
    )


def enumerate_legal(members, scores):
    best, count = None, 0
    min_high_gap, min_score_gap = len(members), sum(scores.values())
    total = sum(scores.values())
    for a in combinations(members, len(members) // 2):
        a_set = set(a)
        b = [m for m in members if m not in a_set]
        delta = abs(2 * sum(scores[m] for m in a) - total)
        high_gap = abs(sum(scores[m] >= 6 for m in a) - sum(scores[m] >= 6 for m in b))
        if delta <= 1:
            min_high_gap = min(min_high_gap, high_gap)
        if high_gap <= 1:
            min_score_gap = min(min_score_gap, delta)
        if delta > 1 or high_gap > 1:
            continue
        key = (delta, cumulative_key(a, b, scores))
        if best is None or key < best:
            best, count = key, 0
        if key == best:
            count += 1
    return best, count, min_high_gap, min_score_gap


def choose_and_count(builder, members, scores, must=None, cannot=None):
    counts = []
    original_choice = random.choice

    def choose(candidates):
        counts.append(len(candidates))
        return original_choice(candidates)

    with patch.object(builder.random, "choice", choose):
        result = builder.build_balanced_teams(members, scores, must or [], cannot or [])
    return result, counts[0]


def diversity(builder):
    fixture = runpy.run_path(str(ROOT / "tests/test_build_balanced_teams.py"))
    counter_scores = {f"m{i}": s for i, s in enumerate([3,4,4,5,5,5,1,3,4,5,6,7])}
    examples = [
        ("crowded18", fixture["_CROWDED_TIER_MEMBERS"], fixture["_CROWDED_TIER_SCORES"], fixture["_CROWDED_TIER_CANNOT_LINK"]),
        ("counterexample12", list(counter_scores), counter_scores, []),
    ]
    out = {}
    for name, members, scores, cannot in examples:
        _, count = choose_and_count(builder, members, scores, cannot=cannot)
        out[name] = {"colored_candidates": count, "uncolored_splits": count // 2}
    return out


def measure(builder, fetch, score_values, sampling, trials):
    source_scores = {f"m{i:02}": score for i, score in enumerate(score_values)}
    names = list(source_scores)
    random.seed(7)
    sampler = random if sampling == "shared" else random.Random(7)
    stats = Counter(requested=trials)
    odd_gaps = Counter()
    rejections = []
    for trial in range(trials):
        n = sampler.choice([10, 11, 12, 13, 14])
        members = sampler.sample(names, n)
        if n % 2:
            members.append(PLACEHOLDER_MEMBER)
            stats["odd_requested"] += 1
        with patch.object(fetch, "load_scores", lambda: source_scores):
            scores = fetch.score_fetch_node({"members": members, "default_score": 3})["member_scores"]
        best, legal_count, min_high, min_score = enumerate_legal(members, scores)
        try:
            result, count = choose_and_count(builder, members, scores)
        except ValueError:
            assert best is None, f"trial {trial}: 유효한 해가 있는데 거부됨"
            stats["rejected"] += 1
            rejections.append({
                "trial": trial + 1, "real_scores": sorted(source_scores[m] for m in members if m != PLACEHOLDER_MEMBER),
                "total_score": sum(scores.values()), "enumerated_colored_splits": len(list(combinations(members, len(members)//2))),
                "legal_candidates": legal_count,
                "min_high_gap_when_score_gap_le_1": min_high,
                "min_score_gap_when_high_gap_le_1": min_score,
            })
            continue
        stats["generated"] += 1
        a, b = result.team_a, result.team_b
        gap = abs(sum(scores[m] for m in a if m != PLACEHOLDER_MEMBER) - sum(scores[m] for m in b if m != PLACEHOLDER_MEMBER))
        high_gap = abs(sum(scores[m] >= 6 for m in a) - sum(scores[m] >= 6 for m in b))
        stats["display_gap_gt_1"] += gap > 1
        stats["high_skew"] += high_gap > 1
        if high_gap > 1 and best is not None:
            stats["avoidable_high_skew"] += 1
        if n % 2:
            stats["odd_generated"] += 1
            odd_gaps[gap] += 1
        if builder is current_builder:
            assert best == (result.score_diff, cumulative_key(a, b, scores)), f"trial {trial}: nonoptimal"
            assert count == legal_count, f"trial {trial}: candidate count differs"
            assert gap <= 1 and high_gap <= 1
    for key in ["generated", "rejected", "odd_requested", "odd_generated", "display_gap_gt_1", "high_skew", "avoidable_high_skew"]:
        stats[key] += 0
    return {**stats, "odd_display_gap_histogram": dict(sorted(odd_gaps.items())), "rejections": rejections}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision")
    parser.add_argument("--sampling", choices=["shared", "fixed"], default="shared")
    parser.add_argument("--scores", type=Path, default=Path(__file__).with_name("점수_스냅샷.json"))
    parser.add_argument("--trials", type=int, default=300)
    args = parser.parse_args()
    payload = json.loads(args.scores.read_text(encoding="utf-8"))
    raw_scores = payload["scores"]
    values = list(raw_scores.values()) if isinstance(raw_scores, dict) else raw_scores
    builder, fetch = current_builder, current_fetch
    if args.revision:
        builder = revision_module(args.revision, "app/utils/build_balanced_teams.py", "l1_old_builder")
        fetch = revision_module(args.revision, "app/graph/nodes/score_fetch_node.py", "l1_old_fetch")
    output = {
        "revision": args.revision or "working-tree", "seed": 7, "sampling": args.sampling,
        "source_members": len(values), "fixture_sha256": hashlib.sha256(args.scores.read_bytes()).hexdigest(),
        "source_sha256": payload.get("source_sha256"), "score_histogram": dict(sorted(Counter(values).items())),
        "diversity": diversity(builder),
        "simulation": measure(builder, fetch, values, args.sampling, args.trials),
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
