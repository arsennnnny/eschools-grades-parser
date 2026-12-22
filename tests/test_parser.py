"""Комплексные unit- и интеграционные тесты парсера diary.e-schools.by."""

from __future__ import annotations

import base64
import csv
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

import openpyxl
import requests

from eschools_parser.auth import (
    AuthTokens,
    ESchoolsAuthError,
    InvalidCredentialsError,
    extract_login_error,
    extract_login_form,
    extract_meta_refresh,
    extract_preauth_uuid,
    login_parent,
    login_student,
    refresh_access_token,
)
from eschools_parser.client import ESchoolsClient, StudentContext
from eschools_parser.demo import build_demo_report
from eschools_parser.exporters import (
    build_csv_text,
    build_html_report,
    build_xlsx_bytes,
    export_csv,
    export_html,
    export_json,
    export_xlsx,
)
from eschools_parser.models import build_diary_report, parse_lesson_mark
from eschools_parser.verdict import VERDICT_TIERS, classify_average, summarize_subject_verdicts
from eschools_parser.web import _AppState, _make_handler


def _mock_response(
    status: int = 200,
    *,
    text: str = "",
    json_data: object = None,
    headers: dict[str, str] | None = None,
) -> MagicMock:
    resp = MagicMock(spec=requests.Response)
    resp.status_code = status
    resp.ok = 200 <= status < 300
    resp.is_redirect = status in (301, 302, 303, 307, 308)
    resp.headers = headers or {}
    if json_data is not None:
        raw = json.dumps(json_data, ensure_ascii=False)
        resp.text = raw
        resp.content = raw.encode("utf-8")
        resp.json.return_value = json_data
    else:
        resp.text = text
        resp.content = text.encode("utf-8")
        resp.json.side_effect = ValueError("not json")
    return resp


class TestAuthParsing(unittest.TestCase):
    def test_extract_meta_refresh_variants(self) -> None:
        html = (
            '<html><head><meta http-equiv="refresh" '
            'content="1;url=https://diary.e-schools.by/api/v1/admin/auth/callback?code=Abc123&amp;state=schools" />'
            "</head></html>"
        )
        self.assertEqual(
            extract_meta_refresh(html),
            "https://diary.e-schools.by/api/v1/admin/auth/callback?code=Abc123&state=schools",
        )

    def test_extract_login_form_and_error(self) -> None:
        html = """
        <form action="/Account/Login" method="post">
            <input type="hidden" name="Input.ReturnUrl" value="/connect/authorize/callback?client_id=oauth_diary_echools&amp;scope=openid" />
            <input type="hidden" name="__RequestVerificationToken" value="csrf-secret-123" />
            <div class="alert alert-danger"><ul><li>&#x41D;&#x435;&#x432;&#x435;&#x440;&#x43D;&#x44B;&#x439; &#x43F;&#x430;&#x440;&#x43E;&#x43B;&#x44C;</li></ul></div>
        </form>
        """
        action, csrf, return_url = extract_login_form(html)
        self.assertEqual(action, "/Account/Login")
        self.assertEqual(csrf, "csrf-secret-123")
        self.assertEqual(return_url, "/connect/authorize/callback?client_id=oauth_diary_echools&scope=openid")
        self.assertEqual(extract_login_error(html), "Неверный пароль")

    def test_extract_preauth_uuid(self) -> None:
        self.assertEqual(
            extract_preauth_uuid("https://diary.e-schools.by/#/preauthorized?data=uuid-123-abc&x=1"),
            "uuid-123-abc",
        )
        self.assertIsNone(extract_preauth_uuid("https://diary.e-schools.by/#/preauthorized?data=bad%00val"))


class TestAuthFlows(unittest.TestCase):
    def test_student_oauth_full_flow(self) -> None:
        mock_sess = MagicMock(spec=requests.Session)
        mock_sess.headers = {}

        r1 = _mock_response(302, headers={"Location": "https://oauth.rios.unibel.by/Account/Login?ReturnUrl=%2Fcb"})
        r2 = _mock_response(
            200,
            text='<form action="/Account/Login"><input name="Input.ReturnUrl" value="/connect/authorize/callback?x=1"><input name="__RequestVerificationToken" value="tok_csrf"></form>',
        )
        r3 = _mock_response(
            200,
            text='<meta http-equiv="refresh" content="0;url=/connect/authorize/callback?x=1&amp;ok=1">',
        )
        r4 = _mock_response(
            302,
            headers={"Location": "https://diary.e-schools.by/api/v1/admin/auth/callback?code=CODE99"},
        )
        r5 = _mock_response(
            302,
            headers={"Location": "https://diary.e-schools.by/#/preauthorized?data=preauth-uuid-77"},
        )
        r6 = _mock_response(
            200,
            json_data={"profile_id": 4201, "schools": [{"id": "sch-99"}], "kinds": ["STUDENT"]},
        )
        r7 = _mock_response(
            200,
            json_data={"auth_token": "jwt.access.student", "refresh_token": "jwt.refresh.student"},
        )

        mock_sess.get.side_effect = [r1, r2, r4, r5, r6, r7]
        mock_sess.post.return_value = r3

        tokens = login_student("ivanov", "secret123", session=mock_sess)
        self.assertEqual(tokens.access_token, "jwt.access.student")
        self.assertEqual(tokens.refresh_token, "jwt.refresh.student")
        self.assertEqual(tokens.role_hint, "student")

        step7_url = mock_sess.get.call_args_list[-1].args[0]
        qs = parse_qs(urlparse(step7_url).query)
        decoded = base64.b64decode(qs["token"][0]).decode("utf-8")
        self.assertEqual(decoded, "4201:sch-99:student")

    def test_student_invalid_credentials(self) -> None:
        mock_sess = MagicMock(spec=requests.Session)
        mock_sess.headers = {}
        r1 = _mock_response(302, headers={"Location": "https://oauth.rios.unibel.by/Account/Login"})
        r2 = _mock_response(
            200,
            text='<form><input name="Input.ReturnUrl" value="/cb"><input name="__RequestVerificationToken" value="csrf1"></form>',
        )
        r3 = _mock_response(
            200,
            text='<div class="validation-summary-errors"><ul><li>Неверное имя пользователя или пароль</li></ul></div>',
        )
        mock_sess.get.side_effect = [r1, r2]
        mock_sess.post.return_value = r3

        with self.assertRaises(InvalidCredentialsError) as ctx:
            login_student("baduser", "badpass", session=mock_sess)
        self.assertIn("Неверное имя пользователя", str(ctx.exception))

    def test_student_rejects_evil_redirect(self) -> None:
        mock_sess = MagicMock(spec=requests.Session)
        mock_sess.headers = {}
        r1 = _mock_response(302, headers={"Location": "https://evil.example.com/phish"})
        mock_sess.get.return_value = r1

        with self.assertRaises(ESchoolsAuthError):
            login_student("user", "pass", session=mock_sess)

    def test_parent_login_and_refresh(self) -> None:
        mock_sess = MagicMock(spec=requests.Session)
        mock_sess.post.return_value = _mock_response(
            200, json_data={"auth_token": "parent.tok", "refresh_token": "parent.ref"}
        )
        tokens = login_parent("123456", "pass", session=mock_sess)
        self.assertEqual(tokens.access_token, "parent.tok")
        self.assertEqual(tokens.role_hint, "parent")

        mock_sess.put.return_value = _mock_response(
            200, json_data={"auth_token": "parent.tok2", "refresh_token": "parent.ref2"}
        )
        refreshed = refresh_access_token("parent.ref", session=mock_sess)
        self.assertEqual(refreshed.access_token, "parent.tok2")
        self.assertEqual(refreshed.refresh_token, "parent.ref2")


class TestClientAndAggregation(unittest.TestCase):
    def test_parse_lesson_mark_variants(self) -> None:
        self.assertEqual(parse_lesson_mark({"mark": "9", "kind": "SINGLE"})[:3], ("9", [9.0], False))
        self.assertEqual(parse_lesson_mark({"mark": "8/10", "kind": "DOUBLE"})[:3], ("8/10", [8.0, 10.0], False))
        self.assertEqual(parse_lesson_mark({"mark": 0, "kind": "SINGLE"})[:3], ("0", [0.0], False))
        self.assertEqual(parse_lesson_mark({"mark": "н", "kind": "ABSENT"})[:3], ("н", [], True))
        self.assertEqual(parse_lesson_mark({"mark": "зачёт", "kind": "TEXT"})[:3], ("зачёт", [], False))

    def test_client_sends_raw_token_and_refreshes_on_401(self) -> None:
        updated: list[AuthTokens] = []
        client = ESchoolsClient(
            AuthTokens(access_token="old_tok", refresh_token="ref_tok"),
            on_tokens_updated=updated.append,
        )
        r_unauth = _mock_response(401, text="expired")
        r_ok = _mock_response(200, json_data={"profile_id": "10", "school_id": "20", "person_kind": "PUPIL"})

        with patch("eschools_parser.client.requests.request", side_effect=[r_unauth, r_ok]) as req_mock, patch(
            "eschools_parser.client.refresh_access_token",
            return_value=AuthTokens(access_token="new_tok", refresh_token="ref_tok2"),
        ):
            me = client.get_me()
            self.assertEqual(me["profile_id"], "10")
            self.assertEqual(len(updated), 1)
            self.assertEqual(updated[0].access_token, "new_tok")
            first_headers = req_mock.call_args_list[0].kwargs["headers"]
            second_headers = req_mock.call_args_list[1].kwargs["headers"]
            self.assertEqual(first_headers["Authorization"], "old_tok")
            self.assertEqual(second_headers["Authorization"], "new_tok")

    def test_build_diary_report_aggregation_and_finals(self) -> None:
        ctx = StudentContext(
            user_full_name="Родитель Тест",
            is_parent=True,
            profile_id="st1",
            school_id="sc1",
            student_name="Петров Пётр",
            school_name="СШ №1",
            class_uuid="cl1",
            class_label="9 «Б»",
            school_year_label="2026/2027",
            school_year_uuid="y1",
            children=[],
        )
        bundle = {
            "context": ctx,
            "time_activities": [
                {"uuid": "vac1", "type": "VACATION", "title": "Осенние каникулы", "start_date": 1_762_000_000_000},
                {"uuid": "q1", "type": "QUARTER", "title": "FIRST_QUARTER", "start_date": 1_756_700_000_000, "end_date": 1_761_800_000_000},
                {"uuid": "q2", "type": "QUARTER", "title": "SECOND_QUARTER", "start_date": 1_762_700_000_000, "end_date": 1_766_600_000_000},
            ],
            "week_activities": [
                {"uuid": "w1", "time_activity_id": "q1", "start_ts": 1_757_000_000_000, "end_ts": 1_757_500_000_000},
                {"uuid": "w2", "time_activity_id": "q2", "start_ts": 1_763_000_000_000, "end_ts": 1_763_500_000_000},
            ],
            "subjects_teachers": [
                {"id": "sub-math", "subject_title": "Математика", "teacher": "Иванова М.А."},
            ],
            "educational_subjects": [
                {"uuid": "sub-obzh", "name": "ОБЖ"},
            ],
            "final_marks": {
                "marks": {
                    "sub-math": {
                        "FIRST_QUARTER": {"mark": "9"},
                        "YEAR": {"mark": "9"},
                    },
                    "sub-obzh": {
                        "FIRST_HALF_YEAR": {"mark": "зачёт"},
                    },
                }
            },
            "lessons_by_week": {
                "w1": [
                    {
                        "day_of_week": 1,
                        "date": 1_757_100_000_000,
                        "slots": [
                            {
                                "lesson_uuid": "l1",
                                "number": 1,
                                "subject_id": "sub-math",
                                "subject_title": "Математика",
                                "lesson_mark": {"mark": "8/10", "kind": "DOUBLE", "comment": "Контрольная </script>"},
                            },
                            {
                                "lesson_uuid": "l2",
                                "number": 2,
                                "subject_id": "sub-math",
                                "subject_title": "Математика",
                                "lesson_mark": {"mark": "н", "kind": "ABSENT"},
                            },
                        ],
                    }
                ],
                "w2": [
                    {
                        "day_of_week": 2,
                        "date": 1_763_100_000_000,
                        "slots": [
                            {
                                "lesson_uuid": "l3",
                                "number": 1,
                                "subject_id": "sub-math",
                                "subject_title": "Математика",
                                "lesson_mark": {"mark": "8", "kind": "SINGLE"},
                            }
                        ],
                    }
                ],
            },
            "failed_weeks": [],
        }

        report = build_diary_report(bundle)
        self.assertEqual(len(report.subjects), 2)
        math_subj = next(s for s in report.subjects if s.name == "Математика")
        obzh_subj = next(s for s in report.subjects if s.name == "ОБЖ")

        self.assertEqual(math_subj.quarters["FIRST_QUARTER"].numeric_values, [8.0, 10.0])
        self.assertAlmostEqual(math_subj.quarters["FIRST_QUARTER"].average or 0, 9.0)
        self.assertEqual(math_subj.quarters["FIRST_QUARTER"].official_mark, "9")
        self.assertEqual(math_subj.quarters["FIRST_QUARTER"].absent_count, 1)
        self.assertEqual(math_subj.quarters["SECOND_QUARTER"].numeric_values, [8.0])
        self.assertEqual(math_subj.quarters["SECOND_QUARTER"].tens_to_next, (9, 1))
        self.assertEqual(math_subj.year_mark, "9")
        self.assertEqual(obzh_subj.extra_finals["FIRST_HALF"], "зачёт")
        self.assertIn("FIRST_HALF", report.present_extra_periods)

        html = build_html_report(report)
        self.assertNotIn("Контрольная </script>", html)
        self.assertIn("Контрольная <\\/script>", html)


class TestExportersAndWeb(unittest.TestCase):
    def test_exporters_xlsx_csv_html_json(self) -> None:
        report = build_demo_report()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            xlsx_path = export_xlsx(report, out / "grades.xlsx")
            html_path = export_html(report, out / "grades.html")
            csv_path = export_csv(report, out / "grades.csv")
            json_path = export_json(report, out / "grades.json")

            wb = openpyxl.load_workbook(BytesIO(xlsx_path.read_bytes()))
            self.assertEqual(wb.sheetnames, ["Сводка по четвертям", "Текущие оценки", "Журнал по датам"])
            ws1 = wb["Сводка по четвертям"]
            self.assertIn("Иванов Алексей", str(ws1["A1"].value))
            total_row = 5 + len(report.subjects)
            self.assertEqual(ws1.cell(total_row, 1).value, "Средний балл / Всего")
            self.assertTrue(str(ws1.cell(total_row, 2).value).startswith("=IFERROR(AVERAGE("))

            rows = list(csv.reader(csv_path.read_text(encoding="utf-8-sig").splitlines()))
            self.assertEqual(rows[0][0], "Предмет")
            self.assertEqual(len(rows), 1 + len(report.subjects))

            self.assertIn("<!DOCTYPE html>", html_path.read_text(encoding="utf-8"))
            parsed = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(len(parsed["subjects"]), len(report.subjects))

    def test_web_server_demo_and_downloads(self) -> None:
        state = _AppState()
        server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(state))
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            r_home = requests.get(f"{base}/", timeout=5)
            self.assertEqual(r_home.status_code, 200)
            self.assertIn("diary.e-schools.by", r_home.text)

            r_demo = requests.post(f"{base}/api/login", json={"demo": True}, timeout=5)
            self.assertEqual(r_demo.status_code, 200)
            payload = r_demo.json()
            self.assertTrue(payload["ok"])
            self.assertGreaterEqual(len(payload["report"]["subjects"]), 5)

            r_xlsx = requests.get(f"{base}/api/export/xlsx", timeout=5)
            self.assertEqual(r_xlsx.status_code, 200)
            wb = openpyxl.load_workbook(BytesIO(r_xlsx.content))
            self.assertEqual(len(wb.sheetnames), 3)

            r_csv = requests.get(f"{base}/api/export/csv", timeout=5)
            self.assertEqual(r_csv.status_code, 200)
            self.assertIn("Физика", r_csv.content.decode("utf-8-sig"))
        finally:
            server.shutdown()
            server.server_close()


class TestDuolingoVerdict(unittest.TestCase):
    def test_verdict_tiers_and_boundaries(self) -> None:
        self.assertEqual([t.title for t in VERDICT_TIERS], ["Ты красава", "Нормулб", "Иди доучивайся", "Ты лох"])
        self.assertIsNone(classify_average(None))
        self.assertEqual(classify_average(9.5).title, "Ты красава")  # type: ignore[union-attr]
        self.assertEqual(classify_average(8.5).title, "Ты красава")  # type: ignore[union-attr]
        self.assertEqual(classify_average(8.49).title, "Нормулб")  # type: ignore[union-attr]
        self.assertEqual(classify_average(6.5).title, "Нормулб")  # type: ignore[union-attr]
        self.assertEqual(classify_average(6.49).title, "Иди доучивайся")  # type: ignore[union-attr]
        self.assertEqual(classify_average(4.5).title, "Иди доучивайся")  # type: ignore[union-attr]
        self.assertEqual(classify_average(4.49).title, "Ты лох")  # type: ignore[union-attr]
        self.assertEqual(classify_average(0.0).title, "Ты лох")  # type: ignore[union-attr]

    def test_summarize_subject_verdicts(self) -> None:
        report = build_demo_report()
        buckets = summarize_subject_verdicts(report)
        self.assertEqual(set(buckets.keys()), {"high", "good", "mid", "low"})
        total_graded = sum(len(v) for v in buckets.values())
        expected = sum(1 for s in report.subjects if s.year_current_average is not None)
        self.assertEqual(total_graded, expected)


if __name__ == "__main__":
    unittest.main()
