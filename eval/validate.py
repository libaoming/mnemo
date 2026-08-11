#!/usr/bin/env python3
"""校验 eval 三件套的内部一致性。改题、加题、改 claim 之后都跑一遍。

判定：全部 PASS 则 exit 0，任一 FAIL 则 exit 1（可直接当 features.json 的 verify 命令）。
用法: <python> validate.py
"""
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).parent
M = yaml.safe_load((HERE / "meetings.yaml").read_text())
C = yaml.safe_load((HERE / "claims.yaml").read_text())
Q = yaml.safe_load((HERE / "recall_set.yaml").read_text())

meetings = {m["id"]: m for m in M["meetings"]}
speakers = set(M["speakers"])
claims = {c["id"]: c for c in C["claims"]}
questions = Q["questions"]

fails = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  — ' + detail if detail else ''}")
    if not ok:
        fails.append(name)


# 1. speaker 引用
bad = [
    (m["id"], i + 1, t["speaker"])
    for m in M["meetings"]
    for i, t in enumerate(m["turns"])
    if t["speaker"] not in speakers
]
check("meetings: speaker 都已定义", not bad, str(bad[:3]))

# 2. claim → meeting/turn 落点存在
bad = []
for c in claims.values():
    m = meetings.get(c["meeting"])
    if m is None:
        bad.append(f"{c['id']}→缺失会议{c['meeting']}")
        continue
    for t in c["turns"]:
        if not (1 <= t <= len(m["turns"])):
            bad.append(f"{c['id']}→{c['meeting']}/turn{t} 越界(共{len(m['turns'])})")
check("claims: 落点 (meeting, turn) 都存在", not bad, str(bad[:3]))

# 3. claim 之间的关系指向存在的 id
REL = ["supersedes", "superseded_by", "contradicts", "contradicted_by", "rationale", "resolved_by"]
bad = [
    f"{c['id']}.{r}→{c[r]}" for c in claims.values() for r in REL if c.get(r) and c[r] not in claims
]
check("claims: 关系字段指向的 claim 都存在", not bad, str(bad[:3]))

# 4. supersedes / superseded_by 双向一致
bad = []
for c in claims.values():
    if c.get("supersedes") and claims[c["supersedes"]].get("superseded_by") != c["id"]:
        bad.append(f"{c['id']} supersedes {c['supersedes']}，但对方没回指")
    if c.get("superseded_by") and claims[c["superseded_by"]].get("supersedes") != c["id"]:
        bad.append(f"{c['id']} superseded_by {c['superseded_by']}，但对方没回指")
check("claims: supersedes 双向一致", not bad, str(bad[:3]))

# 5. 被推翻的 claim 状态必须是 superseded
bad = [c["id"] for c in claims.values() if c.get("superseded_by") and c["status"] != "superseded"]
check("claims: 被推翻的 status 标成 superseded", not bad, str(bad[:3]))

# 6. 召回集引用的 claim 都存在
CITE = ["must_cite", "must_not_cite", "bonus_cite"]
bad = [
    f"{q['id']}.{k}→{cid}"
    for q in questions
    for k in CITE
    for cid in (q.get(k) or [])
    if cid not in claims
]
check("recall_set: 引用的 claim 都存在", not bad, str(bad[:3]))

# 7. must_cite 与 must_not_cite 不能重叠
bad = [
    q["id"] for q in questions if set(q.get("must_cite") or []) & set(q.get("must_not_cite") or [])
]
check("recall_set: must_cite 与 must_not_cite 不重叠", not bad, str(bad))

# 8. 拒答题不能有 must_cite
bad = [q["id"] for q in questions if q["type"] == "refusal" and q.get("must_cite")]
check("recall_set: refusal 题没有 must_cite", not bad, str(bad))

# 9. split 与题型分布
train = [q["id"] for q in questions if q["split"] == "train"]
held = [q["id"] for q in questions if q["split"] == "held_out"]
check("recall_set: 共 20 题", len(questions) == 20, f"实际 {len(questions)}")
check("recall_set: split 13/7", (len(train), len(held)) == (13, 7), f"实际 {len(train)}/{len(held)}")

types = sorted({q["type"] for q in questions})
held_types = {q["type"] for q in questions if q["split"] == "held_out"}
check(
    "recall_set: held_out 覆盖全部题型",
    held_types == set(types),
    f"缺 {set(types) - held_types}",
)

# 10. id 唯一
check("id 唯一", len(claims) == len(C["claims"]) and len({q["id"] for q in questions}) == 20)

print()
print(f"会议 {len(meetings)} 场 / turn {sum(len(m['turns']) for m in M['meetings'])} 句")
print(f"claim {len(claims)} 条：", end="")
print(
    ", ".join(
        f"{t} {sum(1 for c in claims.values() if c['type'] == t)}"
        for t in ["decision", "commitment", "fact", "open_question"]
    )
)
print(f"  其中被推翻 {sum(1 for c in claims.values() if c['status'] == 'superseded')} 条")
print(f"题目 {len(questions)} 道：", end="")
print(", ".join(f"{t} {sum(1 for q in questions if q['type'] == t)}" for t in types))

print()
if fails:
    print(f"RESULT=FAIL  失败 {len(fails)} 项: {fails}")
    sys.exit(1)
print("RESULT=OK  全部一致")
