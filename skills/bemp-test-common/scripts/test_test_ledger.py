#!/usr/bin/env python3
"""test_ledger 的临时目录单元测试，不依赖任何真实业务台账。"""

import copy
import io
import json
import os
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import test_ledger


DEFAULT_MARKDOWN = object()


class LedgerTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.config = test_ledger.load_config()
        self.evidence = self.root / "evidence.txt"
        self.evidence.write_text("fixture", encoding="utf-8")
        self.data = {
            "ledgerVersion": "1.0",
            "previousVersion": "0.9",
            "generatedAt": "2026-01-01T00:00:00+08:00",
            "customTop": {"keep": True},
            "summary": {},
            "cases": [
                {
                    "id": "TC-DEMO-001",
                    "name": "演示通过用例",
                    "priority": "P0",
                    "status": "PASS",
                    "evidenceLevel": "R-DEMO",
                    "evidence": ["evidence.txt"],
                    "defects": [],
                    "note": "已执行明确场景。",
                    "customCase": "keep-me",
                },
                {
                    "id": "TC-DEMO-002",
                    "name": "演示受限用例",
                    "priority": "P1",
                    "status": "PARTIAL",
                    "evidenceLevel": "S-DEMO",
                    "evidence": ["evidence.txt"],
                    "defects": [],
                    "note": "仍有未完成分支。",
                },
            ],
            "acMatrix": {
                "AC01": {"status": "PARTIAL", "conclusion": "初始结论"}
            },
            "defects": [
                {"id": "DEF-DEMO-001", "severity": "P2", "status": "OPEN", "detail": "原说明"}
            ],
            "externalBlockers": ["外部条件待提供"],
        }
        test_ledger.recalculate_summary(self.data, self.config)
        self.ledger = self.root / "results.json"
        self.md_path = self.root / "results.md"
        self.write_ledger()
        self.md_path.write_text(test_ledger.render_markdown(self.data, self.config), encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_ledger(self, data=None):
        payload = self.data if data is None else data
        self.ledger.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def read_ledger(self, path=None):
        return json.loads((path or self.ledger).read_text(encoding="utf-8"))

    def validate(self, data=None, markdown=DEFAULT_MARKDOWN, expected_ids=None, strict=False,
                 unmarked_signoff_severity=None):
        if data is None:
            data = self.read_ledger()
        if markdown is DEFAULT_MARKDOWN and self.md_path.exists():
            markdown = self.md_path.read_text(encoding="utf-8")
        elif markdown is DEFAULT_MARKDOWN:
            markdown = None
        expected_source = "fixture.md" if expected_ids is not None else None
        collector, stats = test_ledger.validate_ledger_data(
            data, self.config, self.ledger, markdown=markdown,
            expected_ids=expected_ids, expected_source=expected_source,
            strict_evidence=strict,
            unmarked_signoff_severity=unmarked_signoff_severity,
        )
        return collector, stats

    def report_fixture(self, cases=None, include_stats=True, version="v1.0"):
        cases = cases or self.data["cases"]
        lines = ["# 当前测试报告 " + version, ""]
        if include_stats:
            lines.extend([
                "## 3 当前统计", "",
                "| 范围 | 总数 | PASS | PARTIAL | FAIL | BLOCKED | NOT_RUN |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ])
            stats = test_ledger.build_stats(cases, self.config)
            for scope in ("ALL", "P0", "P1", "P2"):
                values = stats[scope]
                lines.append("| %s | %d | %d | %d | %d | %d | %d |" % (
                    "全部" if scope == "ALL" else scope, values["total"],
                    values["PASS"], values["PARTIAL"], values["FAIL"],
                    values["BLOCKED"], values["NOT_RUN"],
                ))
            lines.append("")
        lines.extend([
            "## 附录 当前用例明细", "",
            "| 用例编号 | 名称 | 优先级 | 最终状态 | 证据级别 |",
            "|---|---|---|---|---|",
        ])
        for case in cases:
            lines.append("| %s | %s | %s | %s | %s |" % (
                case["id"], case["name"], case["priority"],
                "**%s**" % case["status"], case["evidenceLevel"],
            ))
        return "\n".join(lines)

    def validate_report_fixture(self, text, config=None):
        config = config or self.config
        stats = test_ledger.build_stats(self.data["cases"], config)
        ids = [case["id"] for case in self.data["cases"]]
        stats["_caseIds"] = ids
        cases_by_id = {case["id"]: case for case in self.data["cases"]}
        collector = test_ledger.CheckCollector()
        tables = test_ledger.parse_markdown_report_tables(text)
        test_ledger.validate_report_text(
            text, stats, config, collector, "fixture",
            enabled_scopes={"ALL", "P0", "P1"}, ledger_version="1.0",
            report_tables=tables, cases_by_id=cases_by_id,
        )
        return collector

    def assert_invalid(self, collector, fragment=None):
        failures = [item for item in collector.checks if item["status"] == "FAIL"]
        self.assertTrue(failures, "预期校验失败，但全部通过")
        if fragment:
            self.assertTrue(any(fragment in item["message"] or fragment in item["check"] for item in failures),
                            "失败信息中未找到 %r: %r" % (fragment, failures))

    def decisions(self, **overrides):
        payload = {
            "reviewRef": "review://demo-round-2",
            "section": "DEMO复核",
            "reason": "依据本轮明确裁决",
            "decisions": [
                {
                    "id": "TC-DEMO-002",
                    "status": "PASS",
                    "reason": "缺失场景已补齐",
                    "note": "本轮新增执行证据",
                    "limitations": ["仅限临时夹具"],
                    "evidence": ["evidence.txt", "evidence.txt"],
                    "evidenceLevel": "R-DEMO",
                    "defects": ["DEF-DEMO-001"],
                }
            ],
        }
        payload.update(overrides)
        return payload

    def write_decisions(self, payload, name="decisions.json"):
        path = self.root / name
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def test_valid_ledger_passes(self):
        collector, _ = self.validate()
        self.assertEqual([], [item for item in collector.checks if item["status"] == "FAIL"])

    def test_duplicate_id_fails(self):
        data = copy.deepcopy(self.data)
        data["cases"][1]["id"] = "TC-DEMO-001"
        collector, _ = self.validate(data, markdown=None)
        self.assert_invalid(collector, "重复")

    def test_summary_drift_fails(self):
        data = copy.deepcopy(self.data)
        data["summary"]["total"] += 1
        collector, _ = self.validate(data, markdown=None)
        self.assert_invalid(collector, "summary.total")
        data = copy.deepcopy(self.data)
        data["summary"]["P0"]["total"] = 999
        collector, _ = self.validate(data, markdown=None)
        self.assert_invalid(collector, "summary.P0.total")

    def test_markdown_statistics_drift_fails(self):
        text = self.md_path.read_text(encoding="utf-8")
        text = text.replace("| 全部 | 2 | 1 | 1 | 0 | 0 | 0 |",
                            "| 全部 | 2 | 2 | 0 | 0 | 0 | 0 |")
        collector, _ = self.validate(markdown=text)
        self.assert_invalid(collector, "markdown.statistics")

    def test_markdown_missing_case_row_fails(self):
        lines = self.md_path.read_text(encoding="utf-8").splitlines()
        lines = [line for line in lines if not line.startswith("| TC-DEMO-002 |")]
        collector, _ = self.validate(markdown="\n".join(lines))
        self.assert_invalid(collector, "missingRows")

    def test_pass_without_evidence_fails(self):
        data = copy.deepcopy(self.data)
        data["cases"][0]["evidence"] = []
        collector, _ = self.validate(data, markdown=None)
        self.assert_invalid(collector, "passEvidence")

    def test_expected_id_set_missing_fails_and_empty_is_error(self):
        expected = {"TC-DEMO-001", "TC-DEMO-002", "TC-DEMO-003"}
        collector, _ = self.validate(expected_ids=expected)
        self.assert_invalid(collector, "missingInLedger")
        collector, _ = self.validate(expected_ids=set())
        self.assert_invalid(collector, "expectedIds.empty")

    def test_missing_evidence_warns_by_default_and_fails_strict(self):
        data = copy.deepcopy(self.data)
        data["cases"][0]["evidence"] = ["missing/evidence.txt"]
        collector, _ = self.validate(data, markdown=None)
        self.assertFalse(any(item["status"] == "FAIL" for item in collector.checks))
        self.assertTrue(any(item["status"] == "WARN" for item in collector.checks))
        collector, _ = self.validate(data, markdown=None, strict=True)
        self.assert_invalid(collector, "evidenceMissing")

    def test_expected_subset_mode_allows_extra_ledger_ids(self):
        config = copy.deepcopy(self.config)
        config["validation"]["expectedIds"]["compare"] = "expectedSubsetOfLedger"
        collector, _ = test_ledger.validate_ledger_data(
            self.data, config, self.ledger, markdown=None,
            expected_ids={"TC-DEMO-001"}, expected_source="subset.md",
        )
        failures = [item for item in collector.checks if item["status"] == "FAIL"]
        self.assertEqual([], failures)
        self.assertTrue(any("额外1条" in item["message"] for item in collector.checks))

    def test_ledger_subset_mode_still_rejects_missing_and_extra(self):
        config = copy.deepcopy(self.config)
        config["validation"]["expectedIds"]["compare"] = "ledgerSubsetOfExpected"
        collector, _ = test_ledger.validate_ledger_data(
            self.data, config, self.ledger, markdown=None,
            expected_ids={"TC-DEMO-001", "TC-DEMO-003"}, expected_source="expected.md",
        )
        self.assert_invalid(collector, "TC-DEMO-003")
        self.assert_invalid(collector, "TC-DEMO-002")

    def test_invalid_expected_compare_mode_is_rejected(self):
        config = copy.deepcopy(self.config)
        config["validation"]["expectedIds"]["compare"] = "silentFallback"
        with self.assertRaises(test_ledger.LedgerError):
            test_ledger.validate_ledger_data(
                self.data, config, self.ledger, markdown=None, expected_ids=None,
            )

    def test_merge_promotes_appends_preserves_and_snapshots(self):
        decisions = self.decisions(
            acUpdates={"AC01": {"status": "PASS_WITH_LIMIT", "conclusion": "裁决后结论"}},
            defectUpserts=[{"id": "DEF-DEMO-001", "status": "CLOSED", "detail": "已修复并验证"}],
            externalBlockersAppend=["新增外部阻塞"],
            overallConclusion="总体结论已显式更新",
        )
        result = test_ledger.merge_files(
            self.ledger, self.write_decisions(decisions), "1.1", str(self.md_path), self.config,
        )
        self.assertTrue(result["changed"])
        merged = self.read_ledger()
        self.assertEqual("1.1", merged["ledgerVersion"])
        self.assertEqual("1.0", merged["previousVersion"])
        self.assertEqual({"keep": True}, merged["customTop"])
        self.assertEqual("keep-me", merged["cases"][0]["customCase"])
        case = merged["cases"][1]
        self.assertEqual("PASS", case["status"])
        self.assertIn("本轮新增执行证据", case["note"])
        self.assertIn("仍有未完成分支。", case["note"])
        self.assertIn("【PASS边界】", case["note"])
        self.assertEqual(["evidence.txt"], case["evidence"])
        self.assertEqual(["DEF-DEMO-001"], case["defects"])
        self.assertEqual(2, merged["summary"]["total"])
        self.assertEqual(2, merged["summary"]["statusCounts"]["PASS"])
        self.assertEqual(0, merged["summary"]["statusCounts"]["PARTIAL"])
        self.assertEqual("OPEN", merged["defects"][0]["previousStatus"])
        self.assertEqual("原说明", merged["defects"][0]["previousDetail"])
        self.assertEqual("CLOSED", merged["defects"][0]["status"])
        self.assertEqual("PASS_WITH_LIMIT", merged["acMatrix"]["AC01"]["status"])
        self.assertIn("新增外部阻塞", merged["externalBlockers"])
        self.assertTrue(Path(result["snapshotJson"]).is_file())
        self.assertTrue(Path(result["snapshotMarkdown"]).is_file())
        self.assertEqual(self.data["cases"][1]["status"],
                         self.read_ledger(Path(result["snapshotJson"]))["cases"][1]["status"])
        self.assertTrue(Path(result["outputJson"]).is_file())

        # 同 reviewRef、同载荷重复执行必须完全不变。
        before_bytes = self.ledger.read_bytes()
        second = test_ledger.merge_files(
            self.ledger, self.write_decisions(decisions, "decisions-repeat.json"),
            "1.1", str(self.md_path), self.config,
        )
        self.assertFalse(second["changed"])
        self.assertEqual(before_bytes, self.ledger.read_bytes())

        changed = self.decisions(reason="同一复核引用但理由不同")
        with self.assertRaises(test_ledger.LedgerError):
            test_ledger.merge_files(
                self.ledger, self.write_decisions(changed, "decisions-conflict.json"),
                "1.2", str(self.md_path), self.config,
            )

    def test_external_blockers_replace_is_explicit_traced_and_idempotent(self):
        decisions = self.decisions(
            externalBlockersReplace=["经复核仍然成立的新阻塞"],
            decisions=[],
        )
        result = test_ledger.merge_files(
            self.ledger, self.write_decisions(decisions), "1.1", str(self.md_path), self.config,
        )
        self.assertTrue(result["changed"])
        merged = self.read_ledger()
        self.assertEqual(["经复核仍然成立的新阻塞"], merged["externalBlockers"])
        history_entry = merged["reviewHistory"][-1]
        self.assertEqual(["外部条件待提供"], history_entry["externalBlockersBefore"])
        self.assertIn("外部条件待提供",
                      self.read_ledger(Path(result["snapshotJson"]))["externalBlockers"])

        before_bytes = self.ledger.read_bytes()
        replay = test_ledger.merge_files(
            self.ledger, self.write_decisions(decisions, "decisions-replace-repeat.json"),
            "1.1", str(self.md_path), self.config,
        )
        self.assertFalse(replay["changed"])
        self.assertEqual(before_bytes, self.ledger.read_bytes())

        conflict = self.decisions(
            externalBlockersAppend=["追加项"],
            externalBlockersReplace=["替换项"],
        )
        with self.assertRaisesRegex(test_ledger.LedgerError, "互斥"):
            test_ledger.merge_files(
                self.ledger, self.write_decisions(conflict, "decisions-blocker-conflict.json"),
                "1.2", str(self.md_path), self.config,
            )

    def test_merge_can_demote_pass_but_requires_reason(self):
        decisions = self.decisions(decisions=[{
            "id": "TC-DEMO-001", "status": "PARTIAL", "note": "复核发现覆盖不足",
        }])
        del decisions["reason"]
        # 状态变化使用单项 reason；先验证缺少单项且 envelope 也无 reason 时拒绝。
        with self.assertRaises(test_ledger.LedgerError):
            test_ledger.merge_files(
                self.ledger, self.write_decisions(decisions), "1.1", str(self.md_path), self.config,
            )
        decisions["reason"] = "复核轮次说明"
        decisions["decisions"][0]["reason"] = "评审降级依据"
        result = test_ledger.merge_files(
            self.ledger, self.write_decisions(decisions, "decisions-demote.json"),
            "1.1", str(self.md_path), self.config,
        )
        self.assertTrue(result["changed"])
        merged = self.read_ledger()
        self.assertEqual("PARTIAL", merged["cases"][0]["status"])
        self.assertIn("评审降级依据", merged["cases"][0]["note"])
        self.assertNotIn("【PASS边界】", merged["cases"][0]["note"].split("评审降级依据")[-1])

    def test_versioned_snapshot_source_does_not_overwrite_history(self):
        old_json = self.root / "results-final-v1.0.json"
        old_md = self.root / "results-final-v1.0.md"
        old_json.write_bytes(self.ledger.read_bytes())
        old_md.write_bytes(self.md_path.read_bytes())
        decisions = self.decisions()
        result = test_ledger.merge_files(
            old_json, self.write_decisions(decisions), "1.1", str(old_md), self.config,
        )
        self.assertTrue(result["versioned"])
        self.assertEqual(old_json.resolve(), Path(result["snapshotJson"]).resolve())
        self.assertEqual(old_json.resolve(), Path(result["sourceJson"]).resolve())
        self.assertTrue(Path(result["outputJson"]).name.endswith("v1.1.json"))
        self.assertTrue(old_json.read_bytes() != Path(result["outputJson"]).read_bytes())

        before_output = Path(result["outputJson"]).read_bytes()
        repeat = test_ledger.merge_files(
            old_json, self.write_decisions(decisions, "decisions-versioned-repeat.json"),
            "1.1", str(old_md), self.config,
        )
        self.assertFalse(repeat["changed"])
        self.assertEqual(before_output, Path(result["outputJson"]).read_bytes())

    def test_missing_priority_is_optional_but_present_priority_is_strict(self):
        data = copy.deepcopy(self.data)
        data["cases"][1]["priority"] = "P0"
        test_ledger.recalculate_summary(data, self.config)
        data["summary"].pop("P1", None)
        data["summary"].pop("P2", None)
        data["summary"].pop("P3", None)
        collector, _ = self.validate(data, markdown=None)
        self.assertEqual([], [item for item in collector.checks if item["status"] == "FAIL"])

        text = test_ledger.render_markdown(data, self.config)
        lines = [line for line in text.splitlines() if not line.startswith("| P1 |")]
        collector, _ = self.validate(data, markdown="\n".join(lines))
        self.assertFalse(any("P1" in item["message"] for item in collector.checks if item["status"] == "FAIL"))

        data["summary"]["P1"] = {"PASS": 0, "PARTIAL": 1, "FAIL": 0, "BLOCKED": 0, "NOT_RUN": 0}
        data["summary"]["P1"]["PARTIAL"] = 99
        collector, _ = self.validate(data, markdown=None)
        self.assert_invalid(collector, "summary.P1.PARTIAL")

    def test_report_case_rows_all_consistent_pass(self):
        collector = self.validate_report_fixture(self.report_fixture())
        self.assertEqual([], [item for item in collector.checks if item["status"] == "FAIL"])
        self.assertTrue(any(item["check"] == "report.caseTable.rows" and item["status"] == "PASS"
                            for item in collector.checks))

    def test_report_case_row_each_field_tamper_fails(self):
        replacements = [
            ("演示通过用例", "被篡改名称", "name"),
            ("| P0 | **PASS** | R-DEMO |", "| P1 | **PASS** | R-DEMO |", "priority"),
            ("| P0 | **PASS** | R-DEMO |", "| P0 | **FAIL** | R-DEMO |", "status"),
            ("| P0 | **PASS** | R-DEMO |", "| P0 | **PASS** | R-TAMPER |", "evidenceLevel"),
        ]
        for old, new, field in replacements:
            with self.subTest(field=field):
                text = self.report_fixture().replace(old, new, 1)
                collector = self.validate_report_fixture(text)
                self.assert_invalid(collector, field)

    def test_report_unknown_duplicate_and_missing_rows_fail(self):
        text = self.report_fixture()
        unknown = text.replace(
            "| TC-DEMO-002 |",
            "| TC-DEMO-999 | 未知 | P1 | PASS | X |\n| TC-DEMO-002 |",
            1,
        )
        self.assert_invalid(self.validate_report_fixture(unknown), "TC-DEMO-999")

        lines = text.splitlines()
        duplicate_line = next(line for line in lines if line.startswith("| TC-DEMO-001 |"))
        duplicate = text.replace(duplicate_line, duplicate_line + "\n" + duplicate_line, 1)
        self.assert_invalid(self.validate_report_fixture(duplicate), "重复")

        missing = "\n".join(line for line in lines if not line.startswith("| TC-DEMO-002 |"))
        self.assert_invalid(self.validate_report_fixture(missing), "missingRows")

    def test_report_without_case_table_fails_even_if_ids_in_prose(self):
        text = "# v1.0 当前报告\nTC-DEMO-001 TC-DEMO-002\n全部 | 2 | 1 | 1 | 0 | 0 | 0"
        collector = self.validate_report_fixture(text)
        self.assert_invalid(collector, "未找到")

    def test_current_statistics_table_value_tamper_fails_and_history_ignored(self):
        text = self.report_fixture()
        historical = (
            "## 0.1 历史版本\n"
            "| 范围 | 总数 | PASS | PARTIAL | FAIL | BLOCKED | NOT_RUN |\n"
            "|---|---:|---:|---:|---:|---:|---:|\n"
            "| 全部 | 2 | 2 | 0 | 0 | 0 | 0 |\n\n"
        )
        text = text.replace("## 3 当前统计", historical + "## 3 当前统计")
        self.assertEqual([], [item for item in self.validate_report_fixture(text).checks
                              if item["status"] == "FAIL"])
        tampered = text.replace("| 全部 | 2 | 1 | 1 | 0 | 0 | 0 |",
                                "| 全部 | 2 | 2 | 0 | 0 | 0 | 0 |", 1)
        self.assert_invalid(self.validate_report_fixture(tampered), "statisticsTable.value")

    def test_requirement_acceptance_scope_rules(self):
        data = copy.deepcopy(self.data)
        data["cases"][0]["requirementAcceptance"] = "BLOCKED_SIGNOFF"
        collector, _ = self.validate(data, markdown=None)
        self.assert_invalid(collector, "未标注")

        collector, _ = self.validate(data, markdown=None, unmarked_signoff_severity="WARN")
        self.assertEqual([], [item for item in collector.checks if item["status"] == "FAIL"])
        self.assertTrue(any(item["status"] == "WARN" and item["check"] == "case.requirementAcceptanceBlocksCase"
                            for item in collector.checks))

        data["cases"][0]["requirementAcceptanceBlocksCase"] = True
        collector, _ = self.validate(data, markdown=None, unmarked_signoff_severity="WARN")
        self.assert_invalid(collector, "不得判 PASS")

        data["cases"][0]["requirementAcceptanceBlocksCase"] = False
        collector, _ = self.validate(data, markdown=None)
        self.assert_invalid(collector, "requirementAcceptanceScope")

        data["cases"][0]["requirementAcceptanceScope"] = "仅独立审计行，不影响本条已执行硬断言"
        collector, _ = self.validate(data, markdown=None)
        self.assertEqual([], [item for item in collector.checks if item["status"] == "FAIL"])

    def test_merge_rejects_unmarked_blocked_signoff_pass(self):
        decisions = self.decisions(decisions=[{
            "id": "TC-DEMO-002",
            "status": "PASS",
            "reason": "评审拟升级",
            "evidence": ["evidence.txt"],
            "requirementAcceptance": "BLOCKED_SIGNOFF",
        }])
        with self.assertRaisesRegex(test_ledger.LedgerError, "未标注|requirementAcceptance"):
            test_ledger.merge_files(
                self.ledger, self.write_decisions(decisions, "decisions-signoff.json"),
                "1.1", str(self.md_path), self.config,
            )

    def test_evidence_resolution_cwd_and_root(self):
        data = copy.deepcopy(self.data)
        config = copy.deepcopy(self.config)
        config["validation"]["evidence"]["resolveRelativeTo"] = "cwd"
        old_cwd = os.getcwd()
        try:
            os.chdir(str(self.root))
            collector, _ = self.validate(data, markdown=None)
            self.assertFalse(any(item["check"] == "case.evidenceMissing" for item in collector.checks))
        finally:
            os.chdir(old_cwd)

        evidence_root = self.root / "evidence-root"
        evidence_root.mkdir()
        (evidence_root / "root-only.txt").write_text("ok", encoding="utf-8")
        data["cases"][0]["evidence"] = ["root-only.txt"]
        data["cases"][1]["evidence"] = ["root-only.txt"]
        config["validation"]["evidence"]["resolveRelativeTo"] = "evidenceRoot"
        collector, _ = test_ledger.validate_ledger_data(
            data, config, self.ledger, markdown=None, evidence_root=str(evidence_root),
        )
        self.assertFalse(any(item["check"] == "case.evidenceMissing" for item in collector.checks))

    def test_report_optional_scope_token_skipped_and_all_kept(self):
        data = copy.deepcopy(self.data)
        data["cases"][1]["priority"] = "P0"
        data["summary"].pop("P1", None)
        stats = test_ledger.build_stats(data["cases"], self.config)
        stats["_caseIds"] = ["TC-DEMO-001", "TC-DEMO-002"]
        enabled = test_ledger.enabled_report_scopes(data, stats, self.config)
        self.assertNotIn("P1", enabled)
        self.assertIn("P0", enabled)
        config = copy.deepcopy(self.config)
        config["reportChecks"]["checkCaseTableRows"] = False
        config["reportChecks"]["checkCurrentStatisticsTable"] = False
        config["reportChecks"]["checkLedgerVersionToken"] = False
        collector = test_ledger.CheckCollector()
        report_text = (
            "TC-DEMO-001 TC-DEMO-002\n"
            "全部 | 2 | 1 | 1 | 0 | 0 | 0\n"
            "P0 | 2 | 1 | 1 | 0 | 0 | 0"
        )
        test_ledger.validate_report_text(
            report_text, stats, config, collector, "fixture", enabled_scopes=enabled,
        )
        failures = [item for item in collector.checks if item["status"] == "FAIL"]
        self.assertEqual([], failures)
        self.assertTrue(any(item["check"] == "report.statistic.skipped" for item in collector.checks))

        enabled.add("P1")
        collector = test_ledger.CheckCollector()
        test_ledger.validate_report_text(
            report_text, stats, config, collector, "fixture", enabled_scopes=enabled,
        )
        self.assert_invalid(collector, "P1")

    def test_merge_legacy_ledger_without_version_uses_default(self):
        data = copy.deepcopy(self.data)
        data.pop("ledgerVersion", None)
        data["previousVersion"] = "should-be-replaced"
        legacy = self.root / "legacy.json"
        legacy.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        legacy_md = self.root / "legacy.md"
        legacy_md.write_text(test_ledger.render_markdown(data, self.config), encoding="utf-8")
        result = test_ledger.merge_files(
            legacy, self.write_decisions(self.decisions()), "1.0", str(legacy_md), self.config,
        )
        merged = self.read_ledger(legacy)
        self.assertEqual("1.0", merged["ledgerVersion"])
        self.assertEqual("0.0", merged["previousVersion"])
        self.assertTrue(Path(result["snapshotJson"]).name.endswith("v0.0.json"))
        self.assertTrue(Path(result["snapshotMarkdown"]).name.endswith("v0.0.md"))

        data["ledgerVersion"] = "../escape"
        invalid = self.root / "invalid-version.json"
        invalid.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        with self.assertRaises(test_ledger.LedgerError):
            test_ledger.old_ledger_version(data, self.config)

    def test_report_version_token_optional(self):
        stats = test_ledger.build_stats(self.data["cases"], self.config)
        stats["_caseIds"] = ["TC-DEMO-001", "TC-DEMO-002"]
        config = copy.deepcopy(self.config)
        config["reportChecks"]["checkLedgerVersionToken"] = True
        config["reportChecks"]["checkCaseTableRows"] = False
        config["reportChecks"]["checkCurrentStatisticsTable"] = False
        config["reportChecks"]["checkStatisticsTokens"] = False
        collector = test_ledger.CheckCollector()
        test_ledger.validate_report_text(
            "TC-DEMO-001 TC-DEMO-002\nv1.0\n全部 | 2 | 1 | 1 | 0 | 0 | 0",
            stats, config, collector, "fixture", enabled_scopes={"ALL"}, ledger_version="1.0",
        )
        self.assertEqual([], [item for item in collector.checks if item["status"] == "FAIL"])
        collector = test_ledger.CheckCollector()
        test_ledger.validate_report_text(
            "TC-DEMO-001 TC-DEMO-002\nv9.9\n全部 | 2 | 1 | 1 | 0 | 0 | 0",
            stats, config, collector, "fixture", enabled_scopes={"ALL"}, ledger_version="1.0",
        )
        self.assert_invalid(collector, "report.version")

    def test_render_then_validate_and_cli_render_stdout(self):
        output_md = self.root / "rendered.md"
        result = test_ledger.execute_render(
            type("Args", (), {"ledger": str(self.ledger), "markdown": str(output_md), "config": None})(),
            self.config,
        )
        self.assertEqual(0, result)
        collector, _ = self.validate(markdown=output_md.read_text(encoding="utf-8"))
        self.assertEqual([], [item for item in collector.checks if item["status"] == "FAIL"])

        stdout = io.StringIO()
        with redirect_stdout(stdout):
            test_ledger.execute_render(
                type("Args", (), {"ledger": str(self.ledger), "markdown": None, "config": None})(),
                self.config,
            )
        self.assertIn("| TC-DEMO-001 |", stdout.getvalue())

    def test_expected_id_heading_patterns_support_historical_formats(self):
        text = "### TC-DEMO-001 标题\n### TC-BM-001 历史格式\n## 3. TC-DEMO-002 另一格式\n"
        ids = test_ledger.extract_expected_ids(text, self.config)
        self.assertEqual({"TC-DEMO-001", "TC-BM-001", "TC-DEMO-002"}, ids)

    def test_docx_xml_extraction_and_report_check(self):
        document = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="%s"><w:body>'
            '<w:p><w:r><w:t>TC-DEMO-001 TC-DEMO-002</w:t></w:r></w:p>'
            '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>全部</w:t></w:r></w:p></w:tc>'
            '<w:tc><w:p><w:r><w:t>2</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
            '</w:body></w:document>' % test_ledger.XML_WORD_NAMESPACE
        )
        docx = self.root / "report.docx"
        with zipfile.ZipFile(docx, "w") as archive:
            archive.writestr("word/document.xml", document)
        text, info = test_ledger.read_docx(docx)
        self.assertIn("TC-DEMO-001", text)
        self.assertEqual(1, info["tables"])
        self.assertGreaterEqual(info["paragraphs"], 1)


    def make_docx(self, path, case_statuses=None):
        statuses = case_statuses or {}
        stats = test_ledger.build_stats(self.data["cases"], self.config)

        def cell(text):
            return "<w:tc><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:tc>" % xml_escape(str(text))

        def row(values):
            return "<w:tr>%s</w:tr>" % "".join(cell(value) for value in values)

        tables = []
        statuses_header = ["范围", "总数", "PASS", "PARTIAL", "FAIL", "BLOCKED", "NOT_RUN"]
        stat_rows = [statuses_header]
        for scope in ("ALL", "P0", "P1"):
            values = stats[scope]
            stat_rows.append(["全部" if scope == "ALL" else scope, values["total"],
                              values["PASS"], values["PARTIAL"], values["FAIL"],
                              values["BLOCKED"], values["NOT_RUN"]])
        tables.append("<w:tbl>%s</w:tbl>" % "".join(row(values) for values in stat_rows))
        case_rows = [["用例编号", "名称", "优先级", "最终状态", "证据级别"]]
        for case in self.data["cases"]:
            case_rows.append([
                case["id"], case["name"], case["priority"],
                statuses.get(case["id"], case["status"]), case["evidenceLevel"],
            ])
        tables.append("<w:tbl>%s</w:tbl>" % "".join(row(values) for values in case_rows))
        document = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="%s"><w:body>'
            '<w:p><w:r><w:t>当前报告 v1.0</w:t></w:r></w:p>'
            '%s'
            '</w:body></w:document>' % (test_ledger.XML_WORD_NAMESPACE, "".join(tables))
        )
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", document)

    def validate_docx_report(self, path):
        document = test_ledger.read_docx_document(path)
        stats = test_ledger.build_stats(self.data["cases"], self.config)
        stats["_caseIds"] = [case["id"] for case in self.data["cases"]]
        cases_by_id = {case["id"]: case for case in self.data["cases"]}
        collector = test_ledger.CheckCollector()
        test_ledger.validate_report_text(
            document["text"], stats, self.config, collector, "docx-fixture",
            basic_info=document["basicInfo"], enabled_scopes={"ALL", "P0", "P1"},
            ledger_version="1.0", report_tables=document["tables"], cases_by_id=cases_by_id,
        )
        return collector

    def test_docx_structured_case_table_detects_status_tamper(self):
        docx = self.root / "report-valid.docx"
        self.make_docx(docx)
        collector = self.validate_docx_report(docx)
        self.assertEqual([], [item for item in collector.checks if item["status"] == "FAIL"])

        tampered = self.root / "report-tampered.docx"
        self.make_docx(tampered, {"TC-DEMO-001": "FAIL"})
        collector = self.validate_docx_report(tampered)
        self.assert_invalid(collector, "TC-DEMO-001")
        self.assert_invalid(collector, "status")

    def test_version_boundary_does_not_match_prefix(self):
        self.assertFalse(test_ledger.version_token_present("v2.4.1", "2.4", ["v{ledgerVersion}"]))
        self.assertTrue(test_ledger.version_token_present("v2.4 报告", "2.4", ["v{ledgerVersion}"]))
        self.assertFalse(test_ledger.version_token_present("v2.3 报告", "2.4", ["v{ledgerVersion}"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
