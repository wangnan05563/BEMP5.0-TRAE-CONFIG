#!/usr/bin/env python3
"""通用多轮测试证据台账：校验、评审合并与 Markdown 渲染。

仅使用 Python 标准库。所有状态、字段映射、标题、正则和模板均来自
config/test-ledger.json；命令行只接收运行时路径和版本号。
"""

import argparse
import copy
import hashlib
import json
import os
import re
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "test-ledger.json"
XML_WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


class LedgerError(Exception):
    """可预期的输入、合并或写入错误，CLI 退出码为 2。"""


class CheckCollector:
    def __init__(self):
        self.checks = []

    def add(self, status, name, message):
        self.checks.append({"status": status, "check": name, "message": message})

    def passed(self, name, message):
        self.add("PASS", name, message)

    def failed(self, name, message):
        self.add("FAIL", name, message)

    def warned(self, name, message):
        self.add("WARN", name, message)

    def counts(self):
        result = {"PASS": 0, "FAIL": 0, "WARN": 0}
        for item in self.checks:
            result[item["status"]] += 1
        return result


def load_json(path):
    try:
        with Path(path).open("r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        raise LedgerError("读取 JSON 失败 %s: %s" % (path, exc))


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise LedgerError("读取文本失败 %s: %s" % (path, exc))


def deep_merge(base, override):
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(path=None):
    config = load_json(DEFAULT_CONFIG_PATH)
    if path:
        custom = load_json(path)
        if not isinstance(custom, dict):
            raise LedgerError("配置根节点必须是对象: %s" % path)
        if Path(path).resolve() != DEFAULT_CONFIG_PATH.resolve():
            config = deep_merge(config, custom)
    return config


def get_path(data, dotted, default=None):
    current = data
    for part in str(dotted).split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return default
    return current


def set_path(data, dotted, value):
    parts = str(dotted).split(".")
    current = data
    for part in parts[:-1]:
        child = current.get(part)
        if not isinstance(child, dict):
            child = {}
            current[part] = child
        current = child
    current[parts[-1]] = value


def case_field(case, field, mapping, default=None):
    return get_path(case, mapping[field], default)


def as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def nonblank(value):
    return value is not None and str(value).strip() != ""


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def unique_values(values):
    result = []
    seen = set()
    for value in values:
        key = canonical_json(value)
        if key not in seen:
            seen.add(key)
            result.append(copy.deepcopy(value))
    return result


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def old_ledger_version(data, config):
    version_config = config["versioning"]
    raw_value = get_path(data, version_config["ledgerVersionField"], "") if isinstance(data, dict) else ""
    if not nonblank(raw_value):
        raw_value = version_config.get("defaultOldVersion", "0.0")
    return safe_version(raw_value)


def safe_version(value):
    text = str(value or "")
    if not text or text in (".", "..") or "/" in text or "\\" in text:
        raise LedgerError("版本号必须是非空且不含路径分隔符的文件名片段")
    if any(ord(char) < 32 for char in text):
        raise LedgerError("版本号包含非法控制字符")
    return text


def compile_patterns(patterns, label):
    compiled = []
    for pattern in patterns:
        try:
            compiled.append(re.compile(pattern, re.MULTILINE))
        except re.error as exc:
            raise LedgerError("%s 正则无效 %r: %s" % (label, pattern, exc))
    return compiled


def expected_compare_mode(config):
    expected_config = config["validation"]["expectedIds"]
    compare_mode = expected_config.get("compare", "exactSet")
    supported = {"exactSet", "expectedSubsetOfLedger", "ledgerSubsetOfExpected"}
    documented = set(expected_config.get("_compareValues", {}))
    if compare_mode not in supported or (documented and compare_mode not in documented):
        allowed = sorted(supported & documented) if documented else sorted(supported)
        raise LedgerError(
            "validation.expectedIds.compare 非法值 %r；允许: %s" % (compare_mode, ", ".join(allowed))
        )
    return compare_mode


def extract_expected_ids(markdown, config):
    patterns = compile_patterns(config["validation"]["expectedIds"]["headingPatterns"], "expectedIds")
    ids = set()
    for pattern in patterns:
        for match in pattern.finditer(markdown):
            case_id = match.groupdict().get("id") if match.groupdict() else None
            if case_id is None and match.groups():
                case_id = match.group(1)
            if case_id:
                ids.add(case_id)
    return ids


def build_stats(cases, config):
    statuses = config["schema"]["allowedStatuses"]
    priorities = [item["priority"] for item in config["schema"]["priorityStats"]]

    def count_group(group):
        counts = dict((status, 0) for status in statuses)
        for case in group:
            status = case_field(case, "status", config["schema"]["fields"])
            if status in counts:
                counts[status] += 1
        result = {"total": len(group)}
        result.update(counts)
        return result

    stats = {"ALL": count_group(cases)}
    for priority in priorities:
        stats[priority] = count_group([
            case for case in cases
            if case_field(case, "priority", config["schema"]["fields"]) == priority
        ])
    return stats


def compare_count_object(collector, name, actual, expected, total=None, require_all=True):
    if not isinstance(actual, dict):
        collector.failed("summary." + name, "%s 必须是对象" % name)
        return
    if total is not None and actual.get("total") != total:
        collector.failed(
            "summary.%s.total" % name,
            "总数不一致：JSON=%r，重算=%r" % (actual.get("total"), total),
        )
    for status, expected_count in expected.items():
        if status == "total":
            continue
        if status not in actual:
            if require_all:
                collector.failed("summary.%s.%s" % (name, status), "缺少状态计数 %s" % status)
            continue
        if actual[status] != expected_count:
            collector.failed(
                "summary.%s.%s" % (name, status),
                "计数不一致：JSON=%r，重算=%r" % (actual[status], expected_count),
            )
    allowed = set(expected)
    for key in actual:
        if key != "total" and key not in allowed:
            collector.failed("summary.%s.unknown" % name, "存在未配置的状态计数 %r" % key)


def split_table_row(line):
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        slash_count = 0
        index = len(text) - 2
        while index >= 0 and text[index] == "\\":
            slash_count += 1
            index -= 1
        if slash_count % 2 == 0:
            text = text[:-1]
    cells = []
    buffer = []
    escaped = False
    for char in text:
        if char == "|" and not escaped:
            cells.append("".join(buffer).strip())
            buffer = []
            continue
        if char == "\\" and not escaped:
            escaped = True
            buffer.append(char)
            continue
        if char == "|" and escaped:
            buffer.append(char)
            escaped = False
            continue
        escaped = False
        buffer.append(char)
    cells.append("".join(buffer).strip())
    return cells


def is_separator_row(cells):
    return bool(cells) and all(
        re.fullmatch(r":?-{3,}:?", cell.replace(" ", "").strip()) is not None
        for cell in cells
    )


def iter_markdown_tables(lines):
    index = 0
    while index + 1 < len(lines):
        if "|" in lines[index] and "|" in lines[index + 1]:
            headers = split_table_row(lines[index])
            separators = split_table_row(lines[index + 1])
            if len(separators) == len(headers) and is_separator_row(separators):
                rows = []
                cursor = index + 2
                while cursor < len(lines) and lines[cursor].strip() and "|" in lines[cursor]:
                    rows.append((cursor + 1, split_table_row(lines[cursor])))
                    cursor += 1
                yield index + 1, headers, rows
                index = cursor
                continue
        index += 1


def clean_cell(value):
    text = "" if value is None else str(value)
    text = text.replace("\\|", "|")
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    return text.strip()


def normalized_cell(value):
    return re.sub(r"\s+", " ", clean_cell(value)).strip()


def header_key(value):
    return normalized_cell(value).casefold()


def map_headers(headers, aliases):
    normalized = [header_key(cell) for cell in headers]
    result = {}
    for logical, names in aliases.items():
        lookup = {str(name).casefold() for name in names}
        for index, value in enumerate(normalized):
            if value in lookup:
                result[logical] = index
                break
    return result


def cell_at(row, index):
    if index is None or index < 0 or index >= len(row):
        return None
    return row[index]


def validate_markdown(markdown, cases_by_id, stats, config, collector, active_priority_scopes=None):
    md_config = config["markdown"]
    stat_config = md_config["statistics"]
    case_config = md_config["caseTable"]
    statuses = config["schema"]["allowedStatuses"]

    stat_aliases = {"scope": stat_config["scopeAliases"], "total": stat_config["totalAliases"]}
    status_aliases = {}
    for status in statuses:
        names = stat_config["statusAliases"].get(status, [status])
        status_aliases[status] = names
    all_scope_names = {name.casefold() for name in stat_config["allScopeAliases"]}
    priority_names = {item["priority"].casefold(): item["priority"] for item in config["schema"]["priorityStats"]}

    seen_scopes = set()
    case_rows = {}
    case_table_count = 0
    case_table_candidate = False

    for line_no, headers, rows in iter_markdown_tables(markdown.splitlines()):
        stat_columns = map_headers(headers, stat_aliases)
        for status, aliases in status_aliases.items():
            mapped = map_headers(headers, {status: aliases})
            if status in mapped:
                stat_columns[status] = mapped[status]

        if "scope" in stat_columns and "total" in stat_columns and any(s in stat_columns for s in statuses):
            missing_status_columns = [status for status in statuses if status not in stat_columns]
            if missing_status_columns:
                collector.failed(
                    "markdown.statistics.columns",
                    "第%d行统计表缺少状态列: %s" % (line_no, ", ".join(missing_status_columns)),
                )
            for row_line, row in rows:
                scope_raw = clean_cell(cell_at(row, stat_columns["scope"]))
                scope_key = scope_raw.casefold()
                if scope_key in all_scope_names:
                    scope = "ALL"
                elif scope_key in priority_names:
                    scope = priority_names[scope_key]
                else:
                    continue
                seen_scopes.add(scope)
                expected = stats.get(scope)
                if expected is None:
                    continue
                total_raw = normalized_cell(cell_at(row, stat_columns["total"]))
                try:
                    actual_total = int(total_raw)
                except (TypeError, ValueError):
                    collector.failed("markdown.statistics.total", "第%d行 %s 总数不是整数: %r" % (row_line, scope, total_raw))
                    actual_total = None
                if actual_total is not None and actual_total != expected["total"]:
                    collector.failed(
                        "markdown.statistics.total",
                        "第%d行 %s 总数不一致：MD=%r，JSON重算=%r" % (row_line, scope, actual_total, expected["total"]),
                    )
                for status in statuses:
                    if status not in stat_columns:
                        continue
                    raw = normalized_cell(cell_at(row, stat_columns[status]))
                    try:
                        actual_count = int(raw)
                    except (TypeError, ValueError):
                        collector.failed("markdown.statistics.count", "第%d行 %s %s 不是整数: %r" % (row_line, scope, status, raw))
                        continue
                    if actual_count != expected[status]:
                        collector.failed(
                            "markdown.statistics.count",
                            "第%d行 %s %s 不一致：MD=%r，JSON重算=%r" % (row_line, scope, status, actual_count, expected[status]),
                        )

        aliases = dict(case_config["headerAliases"])
        columns = map_headers(headers, aliases)
        if "id" not in columns:
            continue
        case_table_candidate = True
        missing_columns = [name for name in case_config["requiredColumns"] if name not in columns]
        if missing_columns:
            collector.failed(
                "markdown.caseTable.columns",
                "第%d行用例表缺少列: %s" % (line_no, ", ".join(missing_columns)),
            )
            continue
        case_table_count += 1
        for row_line, row in rows:
            raw_id = normalized_cell(cell_at(row, columns["id"]))
            if not raw_id:
                continue
            if raw_id not in cases_by_id:
                if raw_id.startswith("TC-"):
                    collector.failed("markdown.caseTable.unknownId", "第%d行存在JSON中没有的用例ID: %s" % (row_line, raw_id))
                continue
            if raw_id in case_rows:
                collector.failed(
                    "markdown.caseTable.duplicate",
                    "用例 %s 在MD第%d行和第%d行重复出现" % (raw_id, case_rows[raw_id], row_line),
                )
                continue
            case_rows[raw_id] = row_line
            case = cases_by_id[raw_id]
            for field in case_config.get("compareFields", []):
                if field == "id" or field not in columns:
                    continue
                expected_value = case_field(case, field, config["schema"]["fields"])
                actual_value = normalized_cell(cell_at(row, columns[field]))
                if actual_value != normalized_cell(expected_value):
                    collector.failed(
                        "markdown.caseTable.field",
                        "第%d行 %s 的 %s 与JSON不一致：MD=%r，JSON=%r" % (
                            row_line, raw_id, field, actual_value, expected_value
                        ),
                    )

    required_scopes = set(stat_config.get("requiredScopes", ["ALL"]))
    for item in config["schema"]["priorityStats"]:
        if item.get("required"):
            required_scopes.add(item["priority"])
    required_scopes.update(active_priority_scopes or [])
    missing_scopes = sorted(scope for scope in required_scopes if scope not in seen_scopes)
    if missing_scopes:
        collector.failed("markdown.statistics.scope", "MD缺少统计范围行: %s" % ", ".join(missing_scopes))

    if not case_table_candidate or case_table_count == 0:
        collector.failed("markdown.caseTable", "未找到包含规定列的用例结果表；正文重复编号不会作为用例行")
        return
    missing_ids = sorted(set(cases_by_id) - set(case_rows))
    if missing_ids:
        preview = ", ".join(missing_ids[:20])
        suffix = " ..." if len(missing_ids) > 20 else ""
        collector.failed("markdown.caseTable.missingRows", "MD缺少%d个用例行: %s%s" % (len(missing_ids), preview, suffix))


def validate_ledger_data(data, config, ledger_path, markdown=None, expected_ids=None, expected_source=None,
                         strict_evidence=False, check_evidence=True, evidence_root=None,
                         unmarked_signoff_severity=None):
    collector = CheckCollector()
    compare_mode = expected_compare_mode(config)
    schema = config["schema"]
    fields = schema["fields"]
    cases = get_path(data, schema["casesPath"]) if isinstance(data, dict) else None
    if not isinstance(data, dict):
        collector.failed("ledger.root", "JSON根节点必须是对象")
        return collector, None
    if not isinstance(cases, list):
        collector.failed("ledger.cases", "casesPath=%s 的值必须是数组" % schema["casesPath"])
        return collector, None

    id_patterns = compile_patterns(schema["idPatterns"], "schema.idPatterns")
    allowed_statuses = set(schema["allowedStatuses"])
    allowed_priorities = set(schema["allowedPriorities"])
    priority_paths = {item["priority"]: item["path"] for item in schema["priorityStats"]}
    evidence_config = config["validation"]["evidence"]
    evidence_root_config = evidence_config.get("evidenceRoot")
    evidence_root_value = evidence_root or evidence_root_config
    evidence_root_path = Path(evidence_root_value) if evidence_root_value else None
    evidence_root_warned = False
    missing_severity = "FAIL" if strict_evidence else evidence_config.get("missingSeverity", "WARN")
    if strict_evidence:
        missing_severity = evidence_config.get("strictMissingSeverity", "FAIL")

    cases_by_id = {}
    duplicate_ids = set()
    for index, case in enumerate(cases):
        label = "第%d个case" % (index + 1)
        if not isinstance(case, dict):
            collector.failed("case.type", "%s 不是对象" % label)
            continue
        raw_id = case_field(case, "id", fields)
        case_id = str(raw_id) if raw_id is not None else "<缺少ID:%d>" % (index + 1)
        label = case_id
        for field in schema.get("requiredFields", []):
            value = case_field(case, field, fields)
            if field in ("evidence", "defects"):
                if not isinstance(value, list):
                    collector.failed("case.required", "%s 的必填字段 %s 必须是数组" % (label, field))
            elif value is None or (isinstance(value, str) and not value.strip()):
                collector.failed("case.required", "%s 缺少必填字段 %s" % (label, field))

        if not nonblank(raw_id):
            continue
        if not any(pattern.fullmatch(str(raw_id)) for pattern in id_patterns):
            collector.failed("case.idFormat", "%s 不符合配置的ID格式" % case_id)
        if raw_id in cases_by_id:
            duplicate_ids.add(str(raw_id))
            collector.failed("case.uniqueId", "用例ID重复: %s" % raw_id)
        else:
            cases_by_id[str(raw_id)] = case

        priority = case_field(case, "priority", fields)
        if priority not in allowed_priorities:
            collector.failed("case.priority", "%s 优先级非法: %r" % (case_id, priority))
        elif priority not in priority_paths:
            collector.add(
                config["validation"].get("unmappedPrioritySeverity", "WARN"),
                "case.priorityStats",
                "%s 的优先级 %s 未配置独立统计路径" % (case_id, priority),
            )

        status = case_field(case, "status", fields)
        if status not in allowed_statuses:
            collector.failed("case.status", "%s 状态非法: %r" % (case_id, status))
        note = case_field(case, "note", fields)
        evidence = case_field(case, "evidence", fields)
        if status == config["validation"].get("passStatus", "PASS") and config["validation"].get("passRequiresEvidence", True):
            if not isinstance(evidence, list) or not evidence:
                collector.failed("case.passEvidence", "PASS用例 %s 必须至少有一条证据" % case_id)
        if status != config["validation"].get("passStatus", "PASS") and config["validation"].get("nonPassRequiresNote", True):
            if not nonblank(note):
                collector.failed("case.note", "非PASS用例 %s 必须有说明" % case_id)
        acceptance_config = config.get("requirementAcceptance", {})
        acceptance_value = get_path(case, acceptance_config.get("valueField", "requirementAcceptance"))
        if acceptance_value == acceptance_config.get("blockedValue", "BLOCKED_SIGNOFF"):
            blocks_field = acceptance_config.get("blocksCaseField", "requirementAcceptanceBlocksCase")
            unmarked = blocks_field not in case or case.get(blocks_field) is None
            blocks_value = get_path(case, blocks_field)
            if unmarked:
                blocks_value = acceptance_config.get("defaultBlocksCase", True)
            if not isinstance(blocks_value, bool):
                collector.failed("case.requirementAcceptanceScope", "%s 的 %s 必须是布尔值" % (case_id, blocks_field))
            elif blocks_value:
                if status == config["validation"].get("passStatus", "PASS"):
                    severity = "FAIL"
                    if unmarked:
                        severity = unmarked_signoff_severity or acceptance_config.get(
                            "unmarkedMissingBlocksCaseSeverity", "FAIL",
                        )
                        allowed = acceptance_config.get("allowedUnmarkedSeverities", ["FAIL", "WARN"])
                        if severity not in allowed:
                            raise LedgerError("unmarked signoff severity 非法: %r" % severity)
                    collector.add(
                        severity,
                        "case.requirementAcceptanceBlocksCase",
                        "%s 的签认仍为 %s 且 %s=%s，不得判 PASS%s" % (
                            case_id, acceptance_value, blocks_field,
                            "未标注（默认true）" if unmarked else "true",
                            "；历史未标注记录仅在本次只读校验中降级，需补评审scope/blocksCase" if unmarked and severity == "WARN" else "",
                        ),
                    )
            elif blocks_value is False:
                explicit_false = blocks_field in case
                if explicit_false or acceptance_config.get("checkImplicitFalse", False):
                    scope_found = any(
                        nonblank(get_path(case, field))
                        for field in acceptance_config.get("scopeFields", ["requirementAcceptanceScope"])
                    )
                    if not scope_found:
                        severity = acceptance_config.get(
                            "explicitFalseMissingScopeSeverity" if explicit_false else "implicitFalseMissingScopeSeverity",
                            "FAIL" if explicit_false else "WARN",
                        )
                        collector.add(
                            severity,
                            "case.requirementAcceptanceScope",
                            "%s 的 %s=%s 表示仅局部/附加项受阻，但缺少 scope 或 reason 说明影响边界" % (
                                case_id, blocks_field, str(False).lower(),
                            ),
                        )
        if status == config["validation"].get("blockedStatus", "BLOCKED"):
            reason_found = False
            for reason_field in config["validation"].get("blockedReasonFields", ["note"]):
                mapped = fields.get(reason_field, reason_field)
                if nonblank(get_path(case, mapped)):
                    reason_found = True
                    break
            if not reason_found:
                collector.failed("case.blockedReason", "BLOCKED用例 %s 必须有阻塞原因" % case_id)

        if isinstance(evidence, list) and check_evidence and evidence_config.get("checkExistence", True):
            resolution = evidence_config.get("resolveRelativeTo", "ledgerDirectory")
            allowed_resolutions = set(evidence_config.get("_resolveRelativeToValues", [])) or {
                "ledgerDirectory", "cwd", "evidenceRoot",
            }
            if resolution not in allowed_resolutions:
                raise LedgerError("validation.evidence.resolveRelativeTo 非法值: %r" % resolution)
            for evidence_item in evidence:
                if not isinstance(evidence_item, str):
                    collector.failed("case.evidenceType", "%s 的证据项必须是路径或URL字符串" % case_id)
                    continue
                if any(evidence_item.lower().startswith(scheme.lower()) for scheme in evidence_config.get("urlSchemes", [])):
                    continue
                evidence_path = Path(evidence_item)
                if not evidence_path.is_absolute():
                    if resolution == "cwd":
                        base_dir = Path.cwd()
                    elif resolution == "evidenceRoot":
                        if evidence_root_path is None:
                            if not evidence_root_warned:
                                collector.add(
                                    evidence_config.get("missingEvidenceRootSeverity", "WARN"),
                                    "case.evidenceRoot",
                                    "resolveRelativeTo=evidenceRoot 但未配置 evidenceRoot 或传入 --evidence-root；本次回退 ledgerDirectory",
                                )
                                evidence_root_warned = True
                            base_dir = Path(ledger_path).resolve().parent if ledger_path else Path.cwd()
                        else:
                            base_dir = evidence_root_path
                    else:
                        base_dir = Path(ledger_path).resolve().parent if ledger_path else Path.cwd()
                    evidence_path = base_dir / evidence_path
                if not evidence_path.exists():
                    collector.add(
                        missing_severity,
                        "case.evidenceMissing",
                        "%s 的证据路径不存在: %s" % (case_id, evidence_item),
                    )

    stats = build_stats([case for case in cases if isinstance(case, dict)], config)
    summary = get_path(data, schema["summaryPath"])
    if not isinstance(summary, dict):
        collector.failed("summary", "summaryPath=%s 的值必须是对象" % schema["summaryPath"])
    else:
        total_field = schema["summaryTotalField"]
        if summary.get(total_field) != stats["ALL"]["total"]:
            collector.failed(
                "summary.total",
                "总数不一致：JSON=%r，重算=%r" % (summary.get(total_field), stats["ALL"]["total"]),
            )
        status_counts = summary.get(schema["summaryStatusCountsField"])
        compare_count_object(
            collector, "statusCounts", status_counts, stats["ALL"],
            require_all=True,
        )
        for item in schema["priorityStats"]:
            priority = item["priority"]
            path = item["path"]
            actual = get_path(summary, path)
            if actual is None and not item.get("required", False):
                continue
            priority_total_field = schema.get("priorityTotalField", "total")
            check_total = bool(schema.get("requirePriorityTotal", False))
            if isinstance(actual, dict) and priority_total_field in actual:
                check_total = True
            compare_count_object(
                collector, path, actual, stats[priority],
                total=stats[priority]["total"] if check_total else None, require_all=True,
            )

    if expected_ids is not None:
        expected_config = config["validation"]["expectedIds"]
        if len(expected_ids) < expected_config.get("minCount", 1):
            collector.failed("expectedIds.empty", "未从 %s 提取到任何用例标题ID，停止以空集合冒充通过" % expected_source)
        else:
            actual_ids = set(cases_by_id)
            missing = sorted(expected_ids - actual_ids)
            extra = sorted(actual_ids - expected_ids)
            extra_is_failure = compare_mode in ("exactSet", "ledgerSubsetOfExpected")
            if missing and compare_mode in ("exactSet", "expectedSubsetOfLedger", "ledgerSubsetOfExpected"):
                collector.failed("expectedIds.missingInLedger", "台账缺少期望用例: %s" % ", ".join(missing[:30]))
            if extra and extra_is_failure:
                collector.failed("expectedIds.extraInLedger", "台账存在期望集合之外的用例: %s" % ", ".join(extra[:30]))
            if not missing and (not extra or not extra_is_failure):
                message = "期望ID校验通过，模式=%s，期望%d条，台账%d条" % (
                    compare_mode, len(expected_ids), len(actual_ids),
                )
                if extra and not extra_is_failure:
                    message += "；台账额外%d条，按模式允许存在" % len(extra)
                collector.passed("expectedIds", message)

    active_priority_scopes = set()
    if isinstance(summary, dict):
        for item in schema["priorityStats"]:
            if get_path(summary, item["path"]) is not None:
                active_priority_scopes.add(item["priority"])
    if markdown is not None:
        validate_markdown(markdown, cases_by_id, stats, config, collector, active_priority_scopes)

    return collector, stats


def normalize_report_text(text):
    text = text.replace("**", "").replace("__", "").replace("`", "")
    return re.sub(r"\s+", " ", text)


def render_template(template, context):
    def replace(match):
        value = context
        for part in match.group(1).split("."):
            if isinstance(value, dict):
                value = value.get(part, "")
            else:
                value = getattr(value, part, "")
        return str(value)
    return re.sub(r"\{([^{}]+)\}", replace, template)


def enabled_report_scopes(data, stats, config):
    """只把台账实际使用或显式要求的优先级纳入报告 token 校验。"""
    enabled = {"ALL"}
    summary = get_path(data, config["schema"]["summaryPath"])
    for item in config["schema"]["priorityStats"]:
        priority = item["priority"]
        if item.get("required", False) or stats.get(priority, {}).get("total", 0) > 0:
            enabled.add(priority)
        elif isinstance(summary, dict) and get_path(summary, item["path"]) is not None:
            enabled.add(priority)
    return enabled


def parse_markdown_report_tables(text):
    lines = text.splitlines()
    headings = []
    section_starts = []
    current_heading = ""
    current_heading_index = 0
    for index, line in enumerate(lines):
        if re.match(r"^#{1,6}\s+", line):
            current_heading = line
            current_heading_index = index
        headings.append(current_heading)
        section_starts.append(current_heading_index)
    tables = []
    for header_line, headers, rows in iter_markdown_tables(lines):
        line_index = header_line - 1
        start = section_starts[line_index]
        tables.append({
            "headers": headers,
            "rows": rows,
            "line": header_line,
            "heading": headings[line_index],
            "context": "\n".join(lines[start:line_index]),
        })
    return tables


def report_case_aliases(config):
    aliases = copy.deepcopy(config["markdown"]["caseTable"]["headerAliases"])
    extra = config["reportChecks"].get("caseTable", {}).get("headerAliases", {})
    for field, names in extra.items():
        combined = list(names) + list(aliases.get(field, []))
        aliases[field] = unique_values(combined)
    return aliases


def validate_report_case_rows(report_tables, cases_by_id, config, collector, report_label):
    case_config = config["reportChecks"]["caseTable"]
    aliases = report_case_aliases(config)
    required = case_config.get("requiredColumns", ["id", "name", "priority", "status"])
    compare_fields = case_config.get("compareFields", ["name", "priority", "status", "evidenceLevel"])
    seen = {}
    table_count = 0
    candidate_count = 0

    for table in report_tables:
        columns = map_headers(table["headers"], aliases)
        if "id" not in columns:
            continue
        candidate_count += 1
        missing_columns = [field for field in required if field not in columns]
        if missing_columns:
            collector.failed(
                "report.caseTable.columns",
                "%s 第%s行用例表缺少列: %s" % (report_label, table["line"], ", ".join(missing_columns)),
            )
            continue
        table_count += 1
        for row_line, row in table["rows"]:
            raw_id = normalized_cell(cell_at(row, columns["id"]))
            if not raw_id:
                continue
            if raw_id not in cases_by_id:
                if raw_id.startswith("TC-"):
                    collector.failed(
                        "report.caseTable.unknownId",
                        "%s 第%d行存在台账未知TC ID: %s" % (report_label, row_line, raw_id),
                    )
                continue
            if raw_id in seen:
                collector.failed(
                    "report.caseTable.duplicate",
                    "%s 用例 %s 在第%s行和第%d行重复出现" % (
                        report_label, raw_id, seen[raw_id], row_line,
                    ),
                )
                continue
            seen[raw_id] = row_line
            case = cases_by_id[raw_id]
            for field in compare_fields:
                if field not in columns:
                    if field in required:
                        # 缺列已在表级报告，避免逐行重复刷屏。
                        pass
                    continue
                expected = case_field(case, field, config["schema"]["fields"])
                actual = normalized_cell(cell_at(row, columns[field]))
                if actual != normalized_cell(expected):
                    collector.failed(
                        "report.caseTable.field",
                        "%s 第%d行 %s 的 %s 与台账不一致：报告=%r，台账=%r" % (
                            report_label, row_line, raw_id, field, actual, expected,
                        ),
                    )

    if table_count == 0:
        collector.failed(
            "report.caseTable",
            "%s 未找到包含 id/name/priority/status 的用例结果表；不能用正文ID提及替代表格逐行校验" % report_label,
        )
        return []
    missing_ids = sorted(set(cases_by_id) - set(seen))
    if missing_ids:
        collector.failed(
            "report.caseTable.missingRows",
            "%s 用例结果表缺少%d个ID: %s" % (
                report_label, len(missing_ids), ", ".join(missing_ids[:20]),
            ),
        )
    elif candidate_count > 0 and not missing_ids:
        collector.passed(
            "report.caseTable.rows",
            "%s 用例结果表逐行核对通过，共%d条" % (report_label, len(seen)),
        )
    return [table for table in report_tables if "id" in map_headers(table["headers"], aliases)]


def parse_report_stat_table(table, stats, config):
    stat_config = config["markdown"]["statistics"]
    aliases = {"scope": stat_config["scopeAliases"], "total": stat_config["totalAliases"]}
    for status in config["schema"]["allowedStatuses"]:
        aliases[status] = stat_config["statusAliases"].get(status, [status])
    columns = map_headers(table["headers"], aliases)
    if "scope" not in columns or "total" not in columns or not any(s in columns for s in config["schema"]["allowedStatuses"]):
        return None
    all_names = {name.casefold() for name in stat_config["allScopeAliases"]}
    priority_names = {item["priority"].casefold(): item["priority"] for item in config["schema"]["priorityStats"]}
    observations = {}
    errors = []
    for row_line, row in table["rows"]:
        raw_scope = clean_cell(cell_at(row, columns["scope"]))
        scope_key = raw_scope.casefold()
        if scope_key in all_names:
            scope = "ALL"
        elif scope_key in priority_names:
            scope = priority_names[scope_key]
        else:
            continue
        expected = stats.get(scope)
        if expected is None:
            continue
        observations[scope] = row_line
        for field in ["total"] + config["schema"]["allowedStatuses"]:
            if field not in columns:
                continue
            raw_value = normalized_cell(cell_at(row, columns[field]))
            try:
                actual = int(raw_value)
            except (TypeError, ValueError):
                errors.append("第%d行 %s %s 不是整数: %r" % (row_line, scope, field, raw_value))
                continue
            if actual != expected[field]:
                errors.append("第%d行 %s %s 不一致：报告=%d，台账重算=%d" % (
                    row_line, scope, field, actual, expected[field],
                ))
    status_complete = all(status in columns for status in config["schema"]["allowedStatuses"])
    return {
        "table": table,
        "columns": columns,
        "scopes": observations,
        "errors": errors,
        "statusComplete": status_complete,
        "hasAll": "ALL" in observations,
    }


def version_token_present(text, version, templates, boundary=True):
    for template in templates:
        token = render_template(template, {"ledgerVersion": version})
        if not boundary:
            if token in text:
                return True
            continue
        pattern = r"(?<![A-Za-z0-9._-])" + re.escape(token) + r"(?![A-Za-z0-9._-])"
        if re.search(pattern, text):
            return True
    return False


def validate_report_statistics_tables(report_tables, stats, config, collector, report_label,
                                      enabled_scopes, ledger_version, case_tables):
    observations = []
    for table in report_tables:
        observation = parse_report_stat_table(table, stats, config)
        if observation is not None:
            observations.append(observation)
    if not observations:
        collector.failed("report.statisticsTable", "%s 未找到可识别的统计表" % report_label)
        return

    report_config = config["reportChecks"]
    markers = [str(item).casefold() for item in report_config.get("currentTableMarkers", [])]
    templates = report_config.get("ledgerVersionTokenTemplates", ["v{ledgerVersion}", "{ledgerVersion}"])
    boundary = report_config.get("ledgerVersionTokenBoundary", True)

    def is_current(observation):
        context = observation["table"].get("context", "") + "\n" + observation["table"].get("heading", "")
        folded = context.casefold()
        if any(marker.casefold() in folded for marker in markers):
            return True
        if report_config.get("currentVersionInHeading", True) and nonblank(ledger_version):
            return version_token_present(context, ledger_version, templates, boundary)
        return False

    def report_errors(observation):
        table = observation["table"]
        if not observation["statusComplete"]:
            missing = [s for s in config["schema"]["allowedStatuses"] if s not in observation["columns"]]
            collector.failed(
                "report.statisticsTable.columns",
                "%s 第%s行当前统计表缺少状态列: %s" % (report_label, table["line"], ", ".join(missing)),
            )
        if not observation["hasAll"]:
            collector.failed(
                "report.statisticsTable.allRow",
                "%s 第%s行当前统计表缺少 ALL/全部 行" % (report_label, table["line"]),
            )
        if report_config.get("requireAllEnabledPriorityRows", False) and enabled_scopes:
            missing_scopes = sorted(
                scope for scope in enabled_scopes
                if scope != "ALL" and scope not in observation["scopes"]
            )
            if missing_scopes:
                collector.failed(
                    "report.statisticsTable.priorityRows",
                    "%s 第%s行当前统计表缺少已启用优先级行: %s" % (
                        report_label, table["line"], ", ".join(missing_scopes),
                    ),
                )
        for message in observation["errors"]:
            collector.failed("report.statisticsTable.value", "%s %s" % (report_label, message))
        if observation["statusComplete"] and observation["hasAll"] and not observation["errors"]:
            collector.passed(
                "report.statisticsTable.current",
                "%s 第%s行当前统计表 ALL 及已出现优先级行核对通过" % (report_label, table["line"]),
            )

    current = [item for item in observations if is_current(item)]
    complete_current = [item for item in current if item["statusComplete"] and item["hasAll"]]
    validated = set()
    if current and report_config.get("compareAllCurrentMarkedTables", True):
        for observation in current:
            report_errors(observation)
            validated.add(observation["table"]["line"])
    elif complete_current:
        selected = complete_current[-1]
        report_errors(selected)
        validated.add(selected["table"]["line"])

    if not complete_current:
        case_lines = [table["line"] for table in case_tables]
        before_case = [
            item for item in observations
            if item["statusComplete"] and item["hasAll"]
            and (not case_lines or item["table"]["line"] < min(case_lines))
        ]
        if before_case:
            selected = before_case[-1]
            if selected["table"]["line"] not in validated:
                report_errors(selected)
        else:
            collector.failed(
                "report.statisticsTable.current",
                "%s 未找到当前完整统计表，也未找到用例表之前可回退的最后完整统计表" % report_label,
            )


def validate_report_text(text, stats, config, collector, report_label, basic_info=None,
                         enabled_scopes=None, ledger_version=None, report_tables=None,
                         cases_by_id=None):
    report_config = config["reportChecks"]
    if report_config.get("checkEveryCaseId", True):
        missing = [case_id for case_id in stats["_caseIds"] if case_id not in text]
        if missing:
            collector.failed(
                "report.caseIds",
                "%s 缺少%d个用例ID: %s" % (report_label, len(missing), ", ".join(missing[:20])),
            )
        else:
            collector.passed("report.caseIds", "%s 包含全部用例ID" % report_label)
    case_tables = []
    if report_config.get("checkCaseTableRows", True):
        if report_tables is None or cases_by_id is None:
            collector.failed("report.caseTable", "%s 未提供可解析的结构化表格" % report_label)
        else:
            case_tables = validate_report_case_rows(report_tables, cases_by_id, config, collector, report_label)
    if report_config.get("checkStatisticsTokens", True):
        normalized_text = normalize_report_text(text)
        context = {}
        for scope, values in stats.items():
            if scope == "_caseIds":
                continue
            context[scope] = values
        for token_template in report_config.get("statisticsTokens", []):
            placeholders = re.findall(r"\{([^{}]+)\}", token_template)
            optional_scopes = []
            for placeholder in placeholders:
                scope = placeholder.split(".", 1)[0]
                if scope != "ALL" and scope in stats:
                    optional_scopes.append(scope)
            if enabled_scopes is not None and any(scope not in enabled_scopes for scope in optional_scopes):
                skipped = ",".join(scope for scope in optional_scopes if scope not in enabled_scopes)
                collector.passed("report.statistic.skipped", "%s 未启用优先级 %s，跳过可选统计token: %s" % (
                    report_label, skipped, token_template,
                ))
                continue
            token = render_template(token_template, context)
            if token in text or normalize_report_text(token) in normalized_text:
                collector.passed("report.statistic", "%s 统计token存在: %s" % (report_label, token))
            else:
                collector.failed("report.statistic", "%s 缺少统计token: %s" % (report_label, token))
    if report_config.get("checkCurrentStatisticsTable", True) and report_tables is not None:
        validate_report_statistics_tables(
            report_tables, stats, config, collector, report_label,
            enabled_scopes, ledger_version, case_tables,
        )
    if report_config.get("checkLedgerVersionToken", True):
        if not nonblank(ledger_version):
            collector.failed("report.version", "已启用报告版本检查，但台账缺少 ledgerVersion")
        else:
            version_context = {"ledgerVersion": ledger_version}
            templates = report_config.get("ledgerVersionTokenTemplates", ["v{ledgerVersion}", "{ledgerVersion}"])
            boundary = report_config.get("ledgerVersionTokenBoundary", True)
            if version_token_present(text, ledger_version, templates, boundary):
                collector.passed("report.version", "%s 包含台账版本token: %s" % (report_label, ledger_version))
            else:
                expected_tokens = [render_template(template, version_context) for template in templates]
                collector.failed("report.version", "%s 缺少台账版本token（任一即可）: %s" % (
                    report_label, " / ".join(expected_tokens),
                ))
    if basic_info:
        collector.passed(
            "report.basicInfo",
            "%s 段落=%s，表格=%s" % (report_label, basic_info.get("paragraphs"), basic_info.get("tables")),
        )


def read_docx_document(path):
    """返回 paragraphs、结构化 tables 和全文 text；表格行号使用文档内逻辑序号。"""
    try:
        with zipfile.ZipFile(path) as archive:
            xml_bytes = archive.read("word/document.xml")
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        raise LedgerError("读取DOCX失败 %s: %s" % (path, exc))
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise LedgerError("解析DOCX XML失败 %s: %s" % (path, exc))

    namespace = {"w": XML_WORD_NAMESPACE}
    body = root.find("w:body", namespace)
    if body is None:
        body = root
    paragraphs = []
    tables = []
    text_lines = []
    paragraph_count = 0
    table_count = 0
    logical_line = 0

    def paragraph_text(paragraph):
        return "".join(node.text or "" for node in paragraph.findall(".//w:t", namespace))

    for child in list(body):
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            paragraph_count += 1
            logical_line += 1
            value = paragraph_text(child)
            if value:
                paragraphs.append(value)
                text_lines.append(value)
        elif tag == "tbl":
            table_count += 1
            rows = []
            for row in child.findall("w:tr", namespace):
                cells = []
                for cell in row.findall("w:tc", namespace):
                    values = [paragraph_text(p) for p in cell.findall(".//w:p", namespace)]
                    cells.append(" ".join(value.strip() for value in values if value and value.strip()))
                rows.append(cells)
            if not rows:
                continue
            logical_line += 1
            header_line = logical_line
            headers = rows[0]
            structured_rows = []
            for cells in rows[1:]:
                logical_line += 1
                structured_rows.append((logical_line, cells))
            tables.append({
                "headers": headers,
                "rows": structured_rows,
                "line": header_line,
                "heading": paragraphs[-1] if paragraphs else "",
                "context": "\n".join(paragraphs[-8:]),
            })
            for cells in rows:
                text_lines.append("| " + " | ".join(cells) + " |")

    return {
        "paragraphs": paragraphs,
        "tables": tables,
        "text": "\n".join(text_lines),
        "basicInfo": {"paragraphs": paragraph_count, "tables": table_count},
    }


def read_docx(path):
    document = read_docx_document(path)
    return document["text"], document["basicInfo"]


def md_escape(value, config, newline=True):
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    if config["markdown"].get("escapePipe", True):
        text = text.replace("|", "\\|")
    if newline:
        replacement = config["markdown"].get("noteNewline", "<br>")
        text = text.replace("\n", replacement)
    return text


def md_table(headers, rows, alignments=None):
    lines = ["| " + " | ".join(headers) + " |"]
    if alignments:
        lines.append("| " + " | ".join(alignments) + " |")
    else:
        lines.append("|" + "|".join(["---"] * len(headers)) + "|")
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def render_markdown(data, config):
    render_config = config["render"]
    schema = config["schema"]
    fields = schema["fields"]
    stats = build_stats(data.get(schema["casesPath"], []), config)
    title = get_path(data, render_config.get("titleField", "title")) or render_config.get("defaultTitle", "测试结果台账")
    lines = ["# %s" % title, ""]

    for item in render_config.get("metadata", []):
        value = get_path(data, item["path"])
        if value is None or value == "":
            continue
        if item.get("bold"):
            value = "**%s**" % value
        lines.append("- %s：%s" % (item["label"], md_escape(value, config)))
    lines.append("")

    headings = render_config["headings"]
    labels = render_config["labels"]
    lines.extend([headings["statistics"], ""])
    statuses = schema["allowedStatuses"]
    headers = [labels["scope"], labels["total"]] + statuses
    rows = []
    all_row = [labels["allScope"], str(stats["ALL"]["total"])] + [str(stats["ALL"][status]) for status in statuses]
    rows.append(all_row)
    for item in schema["priorityStats"]:
        priority = item["priority"]
        if get_path(data, schema["summaryPath"] + "." + item["path"]) is None and not item.get("required"):
            continue
        values = stats[priority]
        rows.append([priority, str(values["total"])] + [str(values[status]) for status in statuses])
    lines.extend(md_table(headers, rows))
    lines.append("")

    ac_path = render_config.get("acMatrixPath", "acMatrix")
    ac_matrix = get_path(data, ac_path)
    if ac_matrix:
        lines.extend([headings["acMatrix"], ""])
        ac_rows = []
        if isinstance(ac_matrix, dict):
            items = sorted(ac_matrix.items())
        else:
            items = [(item.get("id") or item.get("ac"), item) for item in ac_matrix]
        ac_columns = render_config["columns"]["acMatrix"]
        ac_headers = [{"ac": labels["ac"], "status": labels["status"], "conclusion": labels["conclusion"]}.get(col, col)
                      for col in ac_columns]
        for ac_key, value in items:
            if not isinstance(value, dict):
                value = {"status": value, "conclusion": ""}
            values = dict(value)
            values["ac"] = ac_key
            ac_rows.append([md_escape(values.get(col, ""), config) for col in ac_columns])
        lines.extend(md_table(ac_headers, ac_rows))
        lines.append("")

    defects_path = render_config.get("defectsPath", "defects")
    defects = get_path(data, defects_path)
    if defects:
        lines.extend([headings["defects"], ""])
        defect_columns = render_config["columns"]["defects"]
        defect_headers = [{
            "id": labels["defectId"], "severity": labels["defectSeverity"],
            "status": labels["defectStatus"], "detail": labels["defectDetail"],
        }.get(col, col) for col in defect_columns]
        defect_rows = []
        for defect in defects:
            if not isinstance(defect, dict):
                values = {"id": defect}
            else:
                values = dict(defect)
                detail = defect.get(render_config.get("defectDetailField", "detail"))
                if not detail:
                    detail = defect.get(render_config.get("defectTitleField", "title"), "")
                values["detail"] = detail
            defect_rows.append([md_escape(values.get(col, ""), config) for col in defect_columns])
        lines.extend(md_table(defect_headers, defect_rows))
        lines.append("")

    blockers_path = render_config.get("externalBlockersPath", "externalBlockers")
    blockers = get_path(data, blockers_path)
    if blockers:
        lines.extend([headings["externalBlockers"], ""])
        for index, blocker in enumerate(blockers, 1):
            if isinstance(blocker, dict):
                text = blocker.get("text") or blocker.get("detail") or blocker.get("conclusion") or canonical_json(blocker)
            else:
                text = blocker
            lines.append("%d. %s" % (index, md_escape(text, config, newline=False)))
        lines.append("")

    case_heading = headings["cases"].format(total=stats["ALL"]["total"])
    lines.extend([case_heading, ""])
    aliases = config["markdown"]["caseTable"]["headerAliases"]
    case_columns = render_config["columns"]["cases"]
    case_headers = [aliases.get(col, [col])[0] for col in case_columns]
    case_rows = []
    for case in data.get(schema["casesPath"], []):
        row = []
        for col in case_columns:
            value = case_field(case, col, fields)
            if col == "status" and config["markdown"].get("statusBold", True):
                value = "**%s**" % value
                row.append(str(value))
            else:
                row.append(md_escape(value, config))
        case_rows.append(row)
    lines.extend(md_table(case_headers, case_rows))
    lines.append("")

    artifacts_path = render_config.get("artifactsPath")
    artifacts = get_path(data, artifacts_path) if artifacts_path else None
    if artifacts:
        lines.extend([headings["artifacts"], ""])
        artifact_rows = []
        if isinstance(artifacts, dict):
            items = artifacts.items()
        else:
            items = [(str(index + 1), value) for index, value in enumerate(artifacts)]
        artifact_columns = render_config["columns"]["artifacts"]
        artifact_headers = [{"key": labels["artifact"], "value": labels["artifactValue"]}.get(col, col)
                            for col in artifact_columns]
        for key, value in items:
            values = {"key": key, "value": value}
            artifact_rows.append([md_escape(values.get(col, ""), config) for col in artifact_columns])
        lines.extend(md_table(artifact_headers, artifact_rows))
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def write_json_atomic(path, data):
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    atomic_write_bytes(path, content.encode("utf-8"))


def stage_bytes(target, content):
    target = Path(target)
    fd, temp_name = tempfile.mkstemp(prefix="." + target.name + ".", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise
    return Path(temp_name)


def atomic_write_bytes(path, content):
    path = Path(path)
    temp_path = stage_bytes(path, content)
    try:
        os.replace(str(temp_path), str(path))
    except Exception:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise


def add_note(case, entry, config):
    if not entry:
        return
    note_field = config["schema"]["fields"]["note"]
    separator = config["merge"]["noteAppend"].get("separator", "\n")
    old_note = get_path(case, note_field)
    if nonblank(old_note):
        set_path(case, note_field, str(old_note).rstrip() + separator + entry)
    else:
        set_path(case, note_field, entry)


def decision_note(decision, section, envelope_reason, config):
    note_config = config["merge"]["noteAppend"]
    segments = []
    note = decision.get("note")
    reason = decision.get("reason", envelope_reason)
    if nonblank(note):
        segments.append(str(note).strip())
    append_reason = config["merge"]["noteAppend"].get("appendDecisionReason", True)
    reason_fallback = not nonblank(note) and note_config.get("useReasonWhenNoteEmpty", True)
    if nonblank(reason) and (reason_fallback or append_reason):
        if str(reason).strip() not in str(note or ""):
            segments.append("裁决理由：%s" % str(reason).strip())
    limitations = decision.get("limitations")
    if isinstance(limitations, list):
        limitations = note_config.get("limitationsJoin", "；").join(str(item) for item in limitations)
    if nonblank(limitations):
        segments.append(note_config.get("limitationsPrefix", "限制：") + str(limitations).strip())
    if not segments:
        return ""
    template = note_config.get("entryTemplate", "【{section}】{note}")
    return template.format(section=section, note="；".join(segments))


def review_history_entries(data, config):
    field = config["merge"]["reviewHistoryField"]
    entries = data.get(field, [])
    if entries is None:
        entries = []
    if not isinstance(entries, list):
        raise LedgerError("台账 %s 必须是数组" % field)
    return entries


def check_review_idempotency(data, decisions, decision_hash, config):
    review_ref = decisions["reviewRef"]
    hash_field = config["merge"]["inputHashField"]
    for entry in review_history_entries(data, config):
        if not isinstance(entry, dict) or entry.get("reviewRef") != review_ref:
            continue
        previous_hash = entry.get(hash_field)
        if previous_hash == decision_hash:
            return True
        raise LedgerError("reviewRef=%s 已存在但裁决内容不同；禁止重复追加同一复核轮次" % review_ref)
    return False


def validate_decisions(decisions, config):
    if not isinstance(decisions, dict):
        raise LedgerError("decisions 根节点必须是对象")
    required = ["reviewRef", "section"]
    if config["merge"].get("reasonRequired", True):
        required.append("reason")
    for field in required:
        if not nonblank(decisions.get(field)):
            raise LedgerError("裁决文件缺少必填字段: %s" % field)
    if not isinstance(decisions.get("decisions"), list):
        raise LedgerError("decisions.decisions 必须是数组")
    allowed_top = {
        "reviewRef", "section", "reason", "decisions", "acUpdates", "defectUpserts",
        "externalBlockersAppend", "externalBlockersReplace", "overallConclusion",
    }
    unknown = sorted(set(decisions) - allowed_top)
    if unknown:
        raise LedgerError("裁决文件包含未支持字段: %s" % ", ".join(unknown))
    if "overallConclusion" in decisions and not isinstance(decisions["overallConclusion"], str):
        raise LedgerError("overallConclusion 必须是字符串")
    if "externalBlockersAppend" in decisions and "externalBlockersReplace" in decisions:
        raise LedgerError("externalBlockersAppend 与 externalBlockersReplace 互斥，不能在同一裁决中同时出现")
    if "externalBlockersReplace" in decisions:
        if not isinstance(decisions["externalBlockersReplace"], list):
            raise LedgerError("externalBlockersReplace 必须是数组；空数组也必须显式提供")
        if not nonblank(decisions.get("reason")):
            raise LedgerError("使用 externalBlockersReplace 时必须在顶层 reason 说明整体替换依据")


def recalculate_summary(data, config):
    cases = data[config["schema"]["casesPath"]]
    stats = build_stats(cases, config)
    summary = data.get(config["schema"]["summaryPath"])
    if not isinstance(summary, dict):
        summary = {}
        set_path(data, config["schema"]["summaryPath"], summary)
    summary[config["schema"]["summaryTotalField"]] = stats["ALL"]["total"]
    summary[config["schema"]["summaryStatusCountsField"]] = dict(
        (status, stats["ALL"][status]) for status in config["schema"]["allowedStatuses"]
    )
    for item in config["schema"]["priorityStats"]:
        path = item["path"]
        existing = get_path(summary, path)
        values = stats[item["priority"]]
        if existing is None and not item.get("required", False) and values["total"] == 0:
            continue
        updated = dict(existing) if isinstance(existing, dict) else {}
        for status in config["schema"]["allowedStatuses"]:
            updated[status] = values[status]
        total_field = config["schema"].get("priorityTotalField", "total")
        if total_field and (config["schema"].get("requirePriorityTotal", False) or total_field in updated):
            updated[total_field] = values["total"]
        set_path(summary, path, updated)
    return stats


def apply_decisions(data, decisions, config):
    # 返回 (caseChanges, externalBlockersBefore)；后者供评审历史追溯整体替换。
    merge_config = config["merge"]
    fields = config["schema"]["fields"]
    cases_path = config["schema"]["casesPath"]
    cases = get_path(data, cases_path)
    case_map = {}
    for case in cases:
        case_id = case_field(case, "id", fields)
        case_map[str(case_id)] = case

    section = decisions["section"]
    envelope_reason = decisions.get("reason", "")
    allowed_fields = set(merge_config["allowedCaseFields"])
    control_fields = set(merge_config.get("decisionControlFields", []))
    changes = []

    for decision in decisions["decisions"]:
        if not isinstance(decision, dict) or not nonblank(decision.get("id")):
            raise LedgerError("每个裁决项必须是含 id 的对象")
        unknown = sorted(set(decision) - allowed_fields - control_fields)
        if unknown:
            raise LedgerError("裁决项 %s 试图更新非白名单字段: %s" % (decision["id"], ", ".join(unknown)))
        case_id = str(decision["id"])
        if case_id not in case_map:
            raise LedgerError("裁决项引用了不存在的用例: %s" % case_id)
        case = case_map[case_id]
        old_status = case_field(case, "status", fields)
        new_status = decision.get("status", old_status)
        status_changed = "status" in decision and new_status != old_status
        if status_changed and merge_config.get("decisionReasonRequiredForStatusChange", True):
            if not nonblank(decision.get("reason", envelope_reason)):
                raise LedgerError("用例 %s 状态从 %s 变为 %s 时必须提供 reason" % (case_id, old_status, new_status))

        for logical_field in merge_config["allowedCaseFields"]:
            if logical_field not in decision or logical_field in ("evidence", "defects", "note"):
                continue
            set_path(case, fields.get(logical_field, logical_field), copy.deepcopy(decision[logical_field]))

        for logical_field in merge_config.get("appendArrays", []):
            if logical_field not in decision:
                continue
            incoming = decision[logical_field]
            if not isinstance(incoming, list):
                raise LedgerError("用例 %s 的 %s 必须是数组" % (case_id, logical_field))
            target_field = fields.get(logical_field, logical_field)
            old_values = as_list(get_path(case, target_field))
            set_path(case, target_field, unique_values(old_values + incoming))

        entry = decision_note(decision, section, envelope_reason, config)
        if entry:
            add_note(case, entry, config)
        if status_changed:
            changes.append({"id": case_id, "field": "status", "from": old_status, "to": new_status})

    boundary = merge_config.get("passBoundary", {})
    if boundary.get("enabled", True):
        marker = boundary.get("marker", "【PASS边界】")
        text = boundary.get("text", "")
        for decision in decisions["decisions"]:
            case_id = str(decision["id"])
            case = case_map[case_id]
            old_status = case_field(case, "status", fields)
            # 旧状态从变更记录取回，避免多轮追加后无法识别“新增PASS”。
            change = next((item for item in changes if item["id"] == case_id), None)
            previous_status = change["from"] if change else old_status
            current_status = case_field(case, "status", fields)
            pass_status = boundary.get("passStatus", "PASS")
            only_new_pass = boundary.get("appendOnNewPassOnly", True)
            should_append_boundary = current_status == pass_status and (not only_new_pass or previous_status != pass_status)
            if should_append_boundary:
                note = case_field(case, "note", fields) or ""
                if marker not in str(note):
                    add_note(case, marker + text, config)

    ac_updates = decisions.get("acUpdates")
    if ac_updates:
        ac_config = merge_config["acUpdates"]
        target_path = ac_config["targetPath"]
        ac_matrix = get_path(data, target_path)
        if ac_matrix is None:
            ac_matrix = {}
            set_path(data, target_path, ac_matrix)
        if isinstance(ac_updates, dict):
            update_items = list(ac_updates.items())
        else:
            update_items = [(item.get("id") or item.get("ac"), item) for item in ac_updates]
        for ac_key, update in update_items:
            if not nonblank(ac_key) or not isinstance(update, dict):
                raise LedgerError("acUpdates 每项必须包含 AC 键和更新对象")
            unknown = sorted(set(update) - set(ac_config["allowedFields"]))
            if unknown:
                raise LedgerError("acUpdates.%s 包含不允许字段: %s" % (ac_key, ", ".join(unknown)))
            if isinstance(ac_matrix, dict):
                current = ac_matrix.get(ac_key)
                if not isinstance(current, dict):
                    current = {}
                current.update(copy.deepcopy(update))
                ac_matrix[ac_key] = current
            else:
                raise LedgerError("acMatrix 当前不是对象，无法按 AC 键合并")

    defect_updates = decisions.get("defectUpserts") or []
    if isinstance(defect_updates, dict):
        defect_updates = [dict(value, id=key) for key, value in defect_updates.items()]
    if defect_updates:
        defect_config = merge_config["defectUpserts"]
        target_path = defect_config["targetPath"]
        defects = get_path(data, target_path)
        if not isinstance(defects, list):
            defects = []
            set_path(data, target_path, defects)
        id_field = defect_config["idField"]
        for update in defect_updates:
            if not isinstance(update, dict) or not nonblank(update.get(id_field)):
                raise LedgerError("defectUpserts 每项必须含 id")
            defect_id = update[id_field]
            existing = next((item for item in defects if isinstance(item, dict) and item.get(id_field) == defect_id), None)
            if existing is None:
                defects.append(copy.deepcopy(update))
                continue
            old_status = existing.get("status")
            old_detail = existing.get("detail")
            new_status = update.get("status", old_status)
            if defect_config.get("preservePreviousOnStatusChange", True) and new_status != old_status:
                existing[defect_config["previousStatusField"]] = old_status
                existing[defect_config["previousDetailField"]] = old_detail
            existing.update(copy.deepcopy(update))

    blockers = decisions.get("externalBlockersAppend")
    blockers_before = None
    blocker_config = merge_config["externalBlockers"]
    target_path = blocker_config["targetPath"]
    if "externalBlockersReplace" in decisions:
        blockers_before = copy.deepcopy(get_path(data, target_path, []))
        set_path(data, target_path, copy.deepcopy(decisions["externalBlockersReplace"]))
    elif blockers:
        current = get_path(data, target_path)
        if not isinstance(current, list):
            current = []
            set_path(data, target_path, current)
        incoming = as_list(blockers)
        merged = unique_values(current + incoming)
        current[:] = merged

    if "overallConclusion" in decisions:
        set_path(data, merge_config["overallConclusionField"], decisions["overallConclusion"])

    return changes, blockers_before


def resolve_merge_paths(ledger_path, markdown_path, config):
    ledger_path = Path(ledger_path).resolve()
    if markdown_path:
        markdown_path = Path(markdown_path).resolve()
        markdown_explicit = True
    else:
        markdown_path = ledger_path.with_suffix(".md")
        markdown_explicit = False

    version_config = config["versioning"]
    old_version = old_ledger_version(load_json(ledger_path), config)
    snapshot_json_name = version_config["snapshotJsonTemplate"].format(oldVersion=old_version)
    snapshot_md_name = version_config["snapshotMarkdownTemplate"].format(oldVersion=old_version)
    snapshot_json = ledger_path.parent / snapshot_json_name
    snapshot_md = markdown_path.parent / snapshot_md_name

    ledger_collision = snapshot_json == ledger_path
    markdown_collision = snapshot_md == markdown_path
    mode = version_config.get("outputMode", "auto")
    versioned = mode == "versioned" or (mode == "auto" and (ledger_collision or markdown_collision))
    if mode == "inPlace" and (ledger_collision or markdown_collision):
        raise LedgerError("当前文件与旧版本快照同名，原地合并会覆盖历史；请使用 auto/versioned 输出模式")

    if versioned:
        new_version = "{newVersion}"
        # 新版本名由调用方在后续传入，这里先返回名称模板标记。
        output_json_name = version_config["outputJsonTemplate"]
        output_md_name = version_config["outputMarkdownTemplate"]
        output_json = ledger_path.parent / output_json_name
        output_md = markdown_path.parent / output_md_name
    else:
        output_json = ledger_path
        output_md = markdown_path

    return {
        "ledger": ledger_path,
        "markdown": markdown_path,
        "markdownExplicit": markdown_explicit,
        "oldVersion": old_version,
        "snapshotJson": snapshot_json,
        "snapshotMarkdown": snapshot_md,
        "outputJson": output_json,
        "outputMarkdown": output_md,
        "versioned": versioned,
    }


def merge_files(ledger_path, decisions_path, new_version, markdown_path, config):
    ledger_path = Path(ledger_path)
    data = load_json(ledger_path)
    if not isinstance(data, dict):
        raise LedgerError("当前台账根节点必须是对象")
    decisions = load_json(decisions_path)
    validate_decisions(decisions, config)
    new_version = safe_version(new_version)

    version_config = config["versioning"]
    old_version = old_ledger_version(data, config)
    decision_hash = hashlib.sha256(canonical_json(decisions).encode("utf-8")).hexdigest()
    if check_review_idempotency(data, decisions, decision_hash, config):
        return {
            "changed": False,
            "reviewRef": decisions["reviewRef"],
            "ledgerVersion": old_version,
            "message": "相同 reviewRef 与裁决内容已合并，未重复写入",
        }
    if new_version == old_version:
        raise LedgerError("--version 必须不同于当前 ledgerVersion，避免覆盖历史版本")

    paths = resolve_merge_paths(ledger_path, markdown_path, config)
    if paths["oldVersion"] != old_version:
        raise LedgerError("版本解析不一致")
    if paths["markdownExplicit"] and not paths["markdown"].is_file():
        raise LedgerError("--markdown 指定的文件不存在: %s" % paths["markdown"])

    current_md = None
    if paths["markdown"].is_file():
        current_md = read_text(paths["markdown"])
    before_collector, _ = validate_ledger_data(
        data, config, paths["ledger"], markdown=current_md, check_evidence=True,
    )
    before_failures = [item for item in before_collector.checks if item["status"] == "FAIL"]
    if before_failures:
        preview = "; ".join(item["message"] for item in before_failures[:8])
        raise LedgerError("合并前台账校验失败，已停止: %s" % preview)

    output_json = paths["outputJson"]
    output_md = paths["outputMarkdown"]
    if paths["versioned"]:
        output_json = output_json.with_name(output_json.name.format(newVersion=new_version))
        output_md = output_md.with_name(output_md.name.format(newVersion=new_version))
        if output_json.exists():
            existing_output = load_json(output_json)
            if check_review_idempotency(existing_output, decisions, decision_hash, config):
                return {
                    "changed": False,
                    "reviewRef": decisions["reviewRef"],
                    "ledgerVersion": existing_output.get(version_config["ledgerVersionField"]),
                    "outputJson": str(output_json),
                    "outputMarkdown": str(output_md),
                    "message": "相同 reviewRef 与裁决内容已写入新版本，未重复执行",
                }
        for output_path in (output_json, output_md):
            if output_path.exists():
                raise LedgerError("新版本输出已存在且不是同一次裁决，禁止覆盖: %s" % output_path)

    original_json_bytes = paths["ledger"].read_bytes()
    original_md_bytes = paths["markdown"].read_bytes() if paths["markdown"].is_file() else None
    snapshot_json = paths["snapshotJson"]
    snapshot_md = paths["snapshotMarkdown"]
    for snapshot_path, original_bytes in ((snapshot_json, original_json_bytes), (snapshot_md, original_md_bytes)):
        if original_bytes is None:
            continue
        if snapshot_path.exists():
            if snapshot_path.read_bytes() != original_bytes:
                raise LedgerError("历史快照已存在且内容不同，禁止覆盖: %s" % snapshot_path)
        elif snapshot_path == paths["ledger"] or snapshot_path == paths["markdown"]:
            raise LedgerError("快照路径与源文件冲突: %s" % snapshot_path)

    working = copy.deepcopy(data)
    changes, blockers_before = apply_decisions(working, decisions, config)
    recalculate_summary(working, config)
    timestamp = now_iso()
    set_path(working, version_config["generatedAtField"], timestamp)
    set_path(working, version_config["ledgerVersionField"], new_version)
    set_path(working, version_config["previousVersionField"], old_version)
    set_path(working, config["merge"]["reviewRefField"], decisions["reviewRef"])

    history = review_history_entries(working, config)
    history.append({
        "reviewRef": decisions["reviewRef"],
        "section": decisions["section"],
        "reason": decisions.get("reason", ""),
        "mergedAt": timestamp,
        config["merge"]["inputHashField"]: decision_hash,
        config["merge"]["changesField"]: changes,
        "previousReviewRef": data.get(config["merge"]["reviewRefField"]),
    })
    if blockers_before is not None:
        before_field = config["merge"]["externalBlockers"].get("beforeHistoryField", "externalBlockersBefore")
        history[-1][before_field] = blockers_before
    set_path(working, config["merge"]["reviewHistoryField"], history)

    rendered_md = render_markdown(working, config)
    after_collector, _ = validate_ledger_data(
        working, config, paths["ledger"], markdown=rendered_md, check_evidence=True,
    )
    after_failures = [item for item in after_collector.checks if item["status"] == "FAIL"]
    if after_failures:
        preview = "; ".join(item["message"] for item in after_failures[:10])
        raise LedgerError("合并后校验失败，未写入台账: %s" % preview)

    new_json_bytes = (json.dumps(working, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    new_md_bytes = rendered_md.encode("utf-8")
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_md.parent.mkdir(parents=True, exist_ok=True)

    created_snapshots = []
    staged = []
    replaced = []
    try:
        for snapshot_path, original_bytes in ((snapshot_json, original_json_bytes), (snapshot_md, original_md_bytes)):
            if original_bytes is not None and not snapshot_path.exists():
                atomic_write_bytes(snapshot_path, original_bytes)
                created_snapshots.append(snapshot_path)

        staged.append((output_json, stage_bytes(output_json, new_json_bytes)))
        staged.append((output_md, stage_bytes(output_md, new_md_bytes)))
        for target, temp_path in staged:
            os.replace(str(temp_path), str(target))
            replaced.append((target, original_json_bytes if target == output_json else original_md_bytes))
    except Exception as exc:
        # 已替换的源文件尽力恢复；新版本输出只有在全部临时文件就绪后才开始替换。
        for target, old_bytes in reversed(replaced):
            try:
                if old_bytes is not None:
                    atomic_write_bytes(target, old_bytes)
                else:
                    # 新版本文件此前不存在，回滚时不能留下只写了一半的新文件。
                    target.unlink()
            except OSError:
                pass
        for _, temp_path in staged:
            try:
                if temp_path.exists():
                    temp_path.unlink()
            except OSError:
                pass
        for snapshot_path in created_snapshots:
            try:
                snapshot_path.unlink()
            except OSError:
                pass
        if isinstance(exc, LedgerError):
            raise
        raise LedgerError("合并写入失败，已尝试回滚: %s" % exc)

    return {
        "changed": True,
        "reviewRef": decisions["reviewRef"],
        "section": decisions["section"],
        "oldVersion": old_version,
        "ledgerVersion": new_version,
        "previousVersion": old_version,
        "versioned": paths["versioned"],
        "sourceJson": str(paths["ledger"]),
        "sourceMarkdown": str(paths["markdown"]) if paths["markdown"].is_file() else None,
        "outputJson": str(output_json),
        "outputMarkdown": str(output_md),
        "snapshotJson": str(snapshot_json),
        "snapshotMarkdown": str(snapshot_md) if original_md_bytes is not None else None,
        "changes": changes,
        "summary": working[config["schema"]["summaryPath"]],
        "validation": after_collector.counts(),
    }


def write_json_out(path, result):
    if not path:
        return
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_bytes(output, (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def execute_validate(args, config):
    data = load_json(args.ledger)
    markdown = read_text(args.markdown) if args.markdown else None
    expected_ids = None
    expected_source = None
    if args.expected_ids:
        expected_source = str(args.expected_ids)
        expected_text = read_text(args.expected_ids)
        expected_ids = extract_expected_ids(expected_text, config)

    collector, stats = validate_ledger_data(
        data, config, args.ledger, markdown=markdown, expected_ids=expected_ids,
        expected_source=expected_source, strict_evidence=args.strict_evidence,
        evidence_root=args.evidence_root,
        unmarked_signoff_severity=args.unmarked_signoff_severity,
    )

    report_scopes = enabled_report_scopes(data, stats or {}, config)
    report_version = get_path(data, config["versioning"]["ledgerVersionField"])
    report_cases_by_id = {
        str(case_field(case, "id", config["schema"]["fields"])): case
        for case in data.get(config["schema"]["casesPath"], [])
        if isinstance(case, dict) and nonblank(case_field(case, "id", config["schema"]["fields"]))
    } if isinstance(data, dict) and isinstance(data.get(config["schema"]["casesPath"]), list) else {}
    if args.report_md:
        report_text = read_text(args.report_md)
        report_tables = parse_markdown_report_tables(report_text)
        stats_for_report = dict(stats or {})
        stats_for_report["_caseIds"] = [
            case_field(case, "id", config["schema"]["fields"])
            for case in data.get(config["schema"]["casesPath"], [])
            if isinstance(case, dict)
        ] if isinstance(data, dict) and isinstance(data.get(config["schema"]["casesPath"]), list) else []
        validate_report_text(
            report_text, stats_for_report, config, collector, "Markdown报告",
            enabled_scopes=report_scopes, ledger_version=report_version,
            report_tables=report_tables, cases_by_id=report_cases_by_id,
        )
    if args.report_docx:
        docx_document = read_docx_document(args.report_docx)
        report_text = docx_document["text"]
        info = docx_document["basicInfo"]
        stats_for_report = dict(stats or {})
        stats_for_report["_caseIds"] = [
            case_field(case, "id", config["schema"]["fields"])
            for case in data.get(config["schema"]["casesPath"], [])
            if isinstance(case, dict)
        ] if isinstance(data, dict) and isinstance(data.get(config["schema"]["casesPath"]), list) else []
        validate_report_text(
            report_text, stats_for_report, config, collector, "DOCX报告", info,
            enabled_scopes=report_scopes, ledger_version=report_version,
            report_tables=docx_document["tables"], cases_by_id=report_cases_by_id,
        )

    counts = collector.counts()
    result = {
        "ok": counts["FAIL"] == 0,
        "ledger": str(Path(args.ledger).resolve()),
        "markdown": str(Path(args.markdown).resolve()) if args.markdown else None,
        "counts": counts,
        "checks": collector.checks,
    }
    write_json_out(args.json_out, result)
    print("VALIDATION %s: PASS=%d FAIL=%d WARN=%d" % (
        "PASS" if counts["FAIL"] == 0 else "FAIL", counts["PASS"], counts["FAIL"], counts["WARN"]
    ))
    for check in collector.checks:
        print("[%s] %s: %s" % (check["status"], check["check"], check["message"]))
    return 0 if counts["FAIL"] == 0 else 1


def execute_merge(args, config):
    result = merge_files(args.ledger, args.decisions, args.version, args.markdown, config)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def execute_render(args, config):
    data = load_json(args.ledger)
    if not isinstance(data, dict):
        raise LedgerError("台账根节点必须是对象")
    rendered = render_markdown(data, config)
    if args.markdown:
        output = Path(args.markdown)
        output.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_bytes(output, rendered.encode("utf-8"))
        print("RENDERED: %s" % output.resolve())
    else:
        sys.stdout.write(rendered)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="通用多轮测试证据台账工具（仅标准库）")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate", help="校验JSON、MD、期望ID集合、证据与报告")
    validate.add_argument("--ledger", required=True)
    validate.add_argument("--markdown")
    validate.add_argument("--expected-ids")
    validate.add_argument("--report-md")
    validate.add_argument("--report-docx")
    validate.add_argument("--strict-evidence", action="store_true")
    validate.add_argument("--evidence-root", help="证据相对路径根目录；覆盖 config.validation.evidence.evidenceRoot")
    validate.add_argument(
        "--unmarked-signoff-severity", choices=["FAIL", "WARN"],
        help="仅历史未标注 requirementAcceptanceBlocksCase 的PASS可降为WARN；merge不支持此参数",
    )
    validate.add_argument("--config")
    validate.add_argument("--json-out")
    validate.set_defaults(handler=execute_validate)

    merge = subparsers.add_parser("merge", help="按显式评审裁决合并台账并保留版本快照")
    merge.add_argument("--ledger", required=True)
    merge.add_argument("--decisions", required=True)
    merge.add_argument("--version", required=True)
    merge.add_argument("--markdown")
    merge.add_argument("--config")
    merge.set_defaults(handler=execute_merge)

    render = subparsers.add_parser("render", help="由JSON渲染完整Markdown，不修改JSON")
    render.add_argument("--ledger", required=True)
    render.add_argument("--markdown")
    render.add_argument("--config")
    render.set_defaults(handler=execute_render)
    return parser


def main(argv=None):
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        parser = build_parser()
        args = parser.parse_args(argv)
        config = load_config(args.config)
        return args.handler(args, config)
    except LedgerError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("ERROR: 用户中断", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
