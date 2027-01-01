#!/usr/bin/env python3
"""施工方案合规性审查报告输出护栏。

用法：
    python3 validate_report.py <报告文件.md>

退出码：0 通过；1 未通过；2 用法或读取错误。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REQUIRED_H2 = ["审查范围", "高风险事项", "待确认事项", "提示事项", "覆盖说明"]
SECTION_LEVEL = {
    "高风险事项": "高风险",
    "待确认事项": "待确认",
    "提示事项": "提示",
}
ALLOWED_ACTIONS = ("请工程师确认", "建议补充", "建议修正表述")
BANNED_WORDS = (
    "通过审查",
    "审查通过",
    "审查合格",
    "审批通过",
    "合格结论",
    "不满足要求",
    "验收合格",
    "评定为合格",
    "判定为合格",
)
FIELD_PATTERNS = {
    "level": re.compile(r"^-\s*级别[：:]\s*(.+)$", re.MULTILINE),
    "location": re.compile(r"^-\s*位置[：:]\s*(.+)$", re.MULTILINE),
    "evidence": re.compile(r"^\s*(?:-\s*)?证据链[：:]", re.MULTILINE),
    "conclusion": re.compile(r"^\s*(?:>\s*|-+\s*)?比对结论[：:]\s*(.+)$", re.MULTILINE),
    "action": re.compile(r"^-\s*建议动作[：:]\s*(.+)$", re.MULTILINE),
}


def _h2_positions(lines: list[str]) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m and not line.startswith("###"):
            out.append((idx, m.group(1).strip()))
    return out


def validate(text: str) -> list[str]:
    problems: list[str] = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "# 施工方案合规性审查报告":
        problems.append("首行必须为「# 施工方案合规性审查报告」")

    h2 = _h2_positions(lines)
    names = [name for _, name in h2]
    if names != REQUIRED_H2:
        problems.append("二级标题必须依次为：" + "、".join(REQUIRED_H2) + "；实际为：" + ("、".join(names) or "（无）"))

    # 各二级标题区间
    spans: dict[str, tuple[int, int]] = {}
    for i, (idx, name) in enumerate(h2):
        end = h2[i + 1][0] if i + 1 < len(h2) else len(lines)
        spans.setdefault(name, (idx + 1, end))

    for section, level in SECTION_LEVEL.items():
        if section not in spans:
            continue
        start, end = spans[section]
        section_text = "\n".join(lines[start:end])
        title_re = re.compile(r"^###\s+(\d+)\.\s+(.+?)\s*$", re.MULTILINE)
        matches = list(title_re.finditer(section_text))
        if not matches:
            if "本级别无事项" not in section_text:
                problems.append(f"「{section}」下没有 ### 编号事项，也没有写「本级别无事项。」")
            continue
        for i, m in enumerate(matches):
            num = m.group(1)
            title = m.group(2)
            block_end = matches[i + 1].start() if i + 1 < len(matches) else len(section_text)
            block = section_text[m.start():block_end]
            where = f"{section} 第 {num} 条「{title}」"

            level_m = FIELD_PATTERNS["level"].search(block)
            if not level_m:
                problems.append(f"{where}：缺少「- 级别：」")
            elif f"【{level}】" not in level_m.group(1) and level not in level_m.group(1):
                problems.append(f"{where}：级别应为【{level}】")

            loc_m = FIELD_PATTERNS["location"].search(block)
            if not loc_m or not loc_m.group(1).strip():
                problems.append(f"{where}：缺少「- 位置：」或位置为空")

            if not FIELD_PATTERNS["evidence"].search(block):
                problems.append(f"{where}：缺少「证据链：」")

            conc_m = FIELD_PATTERNS["conclusion"].search(block)
            if not conc_m or not conc_m.group(1).strip():
                problems.append(f"{where}：缺少「比对结论：」")

            act_m = FIELD_PATTERNS["action"].search(block)
            if not act_m or not act_m.group(1).strip():
                problems.append(f"{where}：缺少「- 建议动作：」")
            else:
                action = act_m.group(1).strip()
                if not any(a in action for a in ALLOWED_ACTIONS):
                    problems.append(f"{where}：建议动作必须包含 " + " / ".join(ALLOWED_ACTIONS))
                for word in BANNED_WORDS:
                    if word in action:
                        problems.append(f"{where}：建议动作含审批措辞「{word}」")

            if conc_m:
                conclusion = conc_m.group(1).strip()
                for word in BANNED_WORDS:
                    if word in conclusion:
                        problems.append(f"{where}：比对结论含审批措辞「{word}」")

            needs_inference = "推断" in title or "推断性" in block
            if needs_inference:
                if "推断性提示" not in block or "依据不足" not in block:
                    problems.append(f"{where}：推断性事项必须同时标注「推断性提示」与「依据不足」")

            if "缺失" in title or (conc_m and "缺失" in conc_m.group(1)):
                if "缺失" not in block:
                    problems.append(f"{where}：缺失事项必须标注「缺失」")

    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("用法：python3 validate_report.py <报告文件.md>", file=sys.stderr)
        return 2
    path = Path(argv[1])
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"读取报告失败：{type(exc).__name__}", file=sys.stderr)
        return 2
    problems = validate(text)
    if problems:
        print(f"未通过输出护栏校验（{len(problems)} 项问题）：")
        for item in problems:
            print(f"- {item}")
        return 1
    print("通过输出护栏校验：标题、五段式结构、事项字段、级别/动作与审批措辞检查均满足。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
