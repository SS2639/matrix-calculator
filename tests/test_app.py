import keyword
import re
import unittest
from unittest.mock import patch
from pathlib import Path
from concurrent.futures import TimeoutError as FutureTimeoutError

import app as app_module
from app import app
from sympy import Symbol

from expr_calc import MatrixCalculator, _RESERVED_SYMBOL_NAMES, _SymbolClassLatexPrinter


class MatrixCalculatorAppTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        app_module.RATE_LIMIT_STATE.clear()

    def test_home_initial_tab_is_arithmetic(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('data-tab="arithmetic">四則演算</button>', html)
        self.assertIn('data-panel="arithmetic"', html)
        self.assertIn('data-tab="elementary">初等関数</button>', html)
        self.assertIn('data-tab="hyperbolic">双曲線関数</button>', html)
        self.assertIn('data-op="sinh"', html)
        arithmetic = html.split('data-panel="elementary"', 1)[0]
        self.assertNotIn('data-op="exp"', arithmetic)
        self.assertNotIn("変数追加", html)
        self.assertIn('class="variable-panel"', html)

    def test_meta_is_disabled_by_default(self):
        response = self.client.get("/_meta")
        self.assertEqual(response.status_code, 404)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "NOT_FOUND")

    def test_meta_is_not_exposed_even_if_flag_like_value_is_set(self):
        with patch.dict("os.environ", {"MATRIX_CALC_ENABLE_META": "1"}):
            response = self.client.get("/_meta")
        self.assertEqual(response.status_code, 404)
        data = response.get_json()
        self.assertEqual(data["code"], "NOT_FOUND")

    def test_health_returns_minimal_payload(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data, {"status": "ok"})

    def test_division_by_zero_returns_structured_error(self):
        payload = {
            "tokens": [
                {"type": "scalar", "content": "2"},
                {"type": "binary-op", "content": "/"},
                {"type": "operation-func", "content": "det("},
                {"type": "matrix", "content": "M1", "matrixId": "1"},
                {"type": "paren", "content": ")"},
            ],
            "matrices": {
                "1": {
                    "values": [["1", "2"], ["2", "4"]]
                }
            }
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "DIVISION_BY_ZERO")

    def test_invalid_matrix_cell_returns_position(self):
        payload = {
            "tokens": [
                {"type": "operation-func", "content": "det("},
                {"type": "matrix", "content": "M1", "matrixId": "1"},
                {"type": "paren", "content": ")"},
            ],
            "matrices": {
                "1": {
                    "values": [["1", "abc+*"], ["2", "4"]]
                }
            }
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "INVALID_MATRIX_CELL")
        self.assertEqual(data["matrixId"], "1")
        self.assertEqual(data["row"], 1)
        self.assertEqual(data["col"], 2)

    def test_eig_returns_square_basis_matrix_P(self):
        payload = {
            "tokens": [
                {"type": "operation-func", "content": "eig("},
                {"type": "matrix", "content": "M1", "matrixId": "1"},
                {"type": "paren", "content": ")"},
            ],
            "matrices": {
                "1": {
                    "values": [["1", "2"], ["3", "4"]]
                }
            }
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "eig")
        self.assertIn("P", data)
        self.assertEqual(len(data["P"]), 2)
        self.assertEqual(len(data["P"][0]), 2)
        self.assertTrue(all(not isinstance(cell, list) for row in data["P"] for cell in row))

    def test_invalid_payload_type_returns_400_and_code(self):
        payload = {"tokens": "not-array", "matrices": {}}
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "INVALID_PAYLOAD_TYPE")

    def test_invalid_json_returns_400_and_code(self):
        response = self.client.post(
            "/parse_tokens",
            data="not-json",
            content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "INVALID_JSON")

    def test_missing_matrix_id_returns_400_and_code(self):
        payload = {
            "tokens": [{"type": "matrix", "content": "M1"}],
            "matrices": {}
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "MISSING_MATRIX_ID")

    def test_invalid_token_item_type_returns_400_and_code(self):
        payload = {
            "tokens": ["not-dict-token"],
            "matrices": {}
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "INVALID_TOKEN_FORMAT")

    def test_runtime_dir_rejects_external_path_by_default(self):
        external_runtime = Path(app_module.PROJECT_ROOT.anchor) / "tmp_matrix_runtime"
        with patch.dict(
            "os.environ",
            {
                "MATRIX_CALC_RUNTIME_DIR": str(external_runtime),
                "MATRIX_CALC_ALLOW_EXTERNAL_RUNTIME_DIR": "0",
            },
            clear=False,
        ):
            with self.assertRaises(RuntimeError):
                app_module._resolve_runtime_dir()

    def test_runtime_dir_allows_external_path_with_explicit_opt_in(self):
        external_runtime = Path(app_module.PROJECT_ROOT.anchor) / "tmp_matrix_runtime"
        with patch.dict(
            "os.environ",
            {
                "MATRIX_CALC_RUNTIME_DIR": str(external_runtime),
                "MATRIX_CALC_ALLOW_EXTERNAL_RUNTIME_DIR": "1",
            },
            clear=False,
        ):
            resolved = app_module._resolve_runtime_dir()
        self.assertEqual(resolved, external_runtime.resolve())

    def test_value_error_message_is_sanitized(self):
        calc = MatrixCalculator(tokens=[], matrices={})
        with patch.object(calc, "tokens_to_expr", return_value="1"):
            with patch.object(calc, "check_syntax", return_value=None):
                with patch.object(calc, "build_env", return_value={}):
                    with patch.object(calc, "_process_result", side_effect=ValueError("secret detail")):
                        result = calc.evaluate()
        self.assertEqual(result["type"], "error")
        self.assertEqual(result["code"], "CALC_VALUE_ERROR")
        self.assertEqual(result["message"], "入力値に問題があります")
        self.assertNotIn("secret detail", result["message"])

    def test_calculation_timeout_returns_504_and_code(self):
        class DummyFuture:
            def result(self, timeout=None):
                raise FutureTimeoutError()

            def cancel(self):
                return True

        class DummyExecutor:
            def submit(self, *args, **kwargs):
                return DummyFuture()

        payload = {
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {"1": {"values": [["1"]]}}
        }
        with patch("app._get_calc_executor", return_value=DummyExecutor()):
            response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 504)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "CALCULATION_TIMEOUT")

    def test_concurrency_limit_returns_429_and_code(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "1"}],
            "matrices": {}
        }
        with patch.object(app_module.CALC_CONCURRENCY_GATE, "acquire", return_value=False):
            response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 429)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "SERVER_BUSY")

    def test_cancel_calc_running_future_triggers_executor_reset(self):
        class RunningFuture:
            def cancel(self):
                return False

            def done(self):
                return False

        future = RunningFuture()
        client_key = ("127.0.0.1", "")
        with patch("app._client_scope_key", return_value=client_key):
            with app_module.ACTIVE_CALCS_LOCK:
                app_module.ACTIVE_CALCS["req-1"] = future
                app_module.ACTIVE_CALC_CLIENT_MAP[(client_key, "cid-1")] = "req-1"
            with patch("app._reset_calc_executor") as reset_mock:
                response = self.client.post("/cancel_calc", json={"requestId": "cid-1"})
            with app_module.ACTIVE_CALCS_LOCK:
                app_module.ACTIVE_CALCS.clear()
                app_module.ACTIVE_CALC_CLIENT_MAP.clear()
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["cancelled"])
        reset_mock.assert_called_once()

    def test_rate_limit_window_behavior(self):
        with patch("app.RATE_LIMIT_WINDOW_S", 10), patch("app.RATE_LIMIT_MAX_REQUESTS", 2):
            with patch("app.time.time", return_value=100.0):
                limited, retry = app_module._is_rate_limited("1.2.3.4")
                self.assertFalse(limited)
                self.assertEqual(retry, 0)

                limited, retry = app_module._is_rate_limited("1.2.3.4")
                self.assertFalse(limited)
                self.assertEqual(retry, 0)

                limited, retry = app_module._is_rate_limited("1.2.3.4")
                self.assertTrue(limited)
                self.assertEqual(retry, 10)

            with patch("app.time.time", return_value=111.0):
                limited, retry = app_module._is_rate_limited("1.2.3.4")
                self.assertFalse(limited)
                self.assertEqual(retry, 0)

    def test_rate_limit_state_cleanup(self):
        app_module.RATE_LIMIT_STATE["old"] = {"window_started_at": 1.0, "count": 1}
        with patch("app.RATE_LIMIT_WINDOW_S", 10), patch("app.time.time", return_value=30.0):
            limited, retry = app_module._is_rate_limited("new")
        self.assertFalse(limited)
        self.assertEqual(retry, 0)
        self.assertNotIn("old", app_module.RATE_LIMIT_STATE)


    def test_request_without_symbols_is_empty_table(self):
        payload = {
            "tokens": [
                {"type": "matrix", "content": "M1", "matrixId": "1"},
            ],
            "matrices": {"1": {"values": [["a", "1"], ["0", "1"]]}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "UNKNOWN_SYMBOL")
        self.assertEqual(data["message"], "未宣言の独立変数です: a")
        self.assertEqual(data["matrixId"], "1")
        self.assertEqual(data["row"], 1)
        self.assertEqual(data["col"], 1)

    def test_symbol_token_without_declaration_is_unknown(self):
        payload = {
            "tokens": [{"type": "symbol", "content": "a"}],
            "matrices": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "UNKNOWN_SYMBOL")
        self.assertEqual(data["message"], "未宣言の独立変数です: a")

    def test_declared_theta_plus_one(self):
        payload = {
            "tokens": [
                {"type": "symbol", "name": "theta", "content": "theta"},
                {"type": "binary-op", "content": "+"},
                {"type": "scalar", "content": "1"},
            ],
            "matrices": {},
            "symbols": {"theta": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "scalar")
        self.assertEqual(data["value"], "theta + 1")
        self.assertEqual(data["latex"], r"\htmlClass{var-scalar}{theta} + 1")

    def test_declared_symbol_is_shared_with_matrix_cell(self):
        calc = MatrixCalculator(
            [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            {"1": {"values": [["theta"]]}},
            declared_names=("theta",),
        )
        env = calc.build_env()
        self.assertIs(env["theta"], env["__M1"][0, 0])

        payload = {
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {"1": {"values": [["2*theta+1"]]}},
            "symbols": {"theta": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "matrix")
        self.assertEqual(data["values"], [["2*theta + 1"]])

    def test_empty_symbol_table_does_not_use_allowlist(self):
        payload = {
            "tokens": [{"type": "symbol", "name": "a", "content": "a"}],
            "matrices": {},
            "symbols": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "UNKNOWN_SYMBOL")

    def test_unknown_name_in_matrix_cell_returns_position(self):
        payload = {
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {"1": {"values": [["phi", "1"], ["0", "1"]]}},
            "symbols": {"theta": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "UNKNOWN_SYMBOL")
        self.assertEqual(data["matrixId"], "1")
        self.assertEqual(data["row"], 1)
        self.assertEqual(data["col"], 1)

    def test_numeric_symbol_name_is_rejected(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "1"}],
            "matrices": {},
            "symbols": {"2.5": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertEqual(data["code"], "INVALID_SYMBOL_NAME")

    def test_reserved_symbol_name_is_rejected(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "1"}],
            "matrices": {},
            "symbols": {"det": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertEqual(data["code"], "RESERVED_SYMBOL_NAME")

    def test_non_scalar_symbol_kind_is_rejected(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "1"}],
            "matrices": {},
            "symbols": {"theta": {"kind": "matrix"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertEqual(data["code"], "SYMBOL_KIND_UNSUPPORTED")

    def test_symbol_count_limit(self):
        symbols = {f"v{i}": {"kind": "scalar"} for i in range(33)}
        payload = {
            "tokens": [{"type": "scalar", "content": "1"}],
            "matrices": {},
            "symbols": symbols,
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 422)
        data = response.get_json()
        self.assertEqual(data["code"], "SYMBOL_LIMIT_EXCEEDED")

    def test_scalar_sum_binds_before_matrix_product(self):
        payload = {
            "tokens": [
                {"type": "scalar", "content": "1+2"},
                {"type": "binary-op", "content": "*"},
                {"type": "matrix", "content": "M1", "matrixId": "1"},
            ],
            "matrices": {"1": {"values": [["3"]]}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "matrix")
        self.assertEqual(data["values"], [["9"]])

    def test_scalar_math_in_val_and_cell(self):
        scalar_cases = {
            "sin(1)": "sin(1)",
            "sqrt(4)": "2",
            "pi": "pi",
            "cos(0)+log(E)": "2",
            "sinh(0)": "0",
            "abs(-3)": "3",
            "acos(0)": "pi/2",
        }
        for content, expected in scalar_cases.items():
            with self.subTest(content=content):
                response = self.client.post("/parse_tokens", json={
                    "tokens": [{"type": "scalar", "content": content}],
                    "matrices": {},
                    "symbols": {},
                })
                self.assertEqual(response.status_code, 200)
                data = response.get_json()
                self.assertEqual(data["type"], "scalar", data)
                self.assertEqual(data["value"], expected)

        cell_response = self.client.post("/parse_tokens", json={
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {"1": {"values": [["sqrt(4)", "2*pi"], ["sin(pi/2)", "exp(0)"]]}},
            "symbols": {"theta": {"kind": "scalar"}},
        })
        self.assertEqual(cell_response.status_code, 200)
        cell_data = cell_response.get_json()
        self.assertEqual(cell_data["type"], "matrix", cell_data)
        self.assertEqual(cell_data["values"], [["2", "2*pi"], ["1", "1"]])

        mixed = self.client.post("/parse_tokens", json={
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {"1": {"values": [["sqrt(theta)"]]}},
            "symbols": {"theta": {"kind": "scalar"}},
        })
        self.assertEqual(mixed.status_code, 200)
        mixed_data = mixed.get_json()
        self.assertEqual(mixed_data["values"], [["sqrt(theta)"]])

    def test_matrix_function_inside_scalar_is_unknown(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "det(1)"}],
            "matrices": {},
            "symbols": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "UNKNOWN_SYMBOL")
        self.assertEqual(data["name"], "det")

    def test_sqrt_of_det_uses_function_tokens(self):
        payload = {
            "tokens": [
                {"type": "operation-func", "content": "sqrt"},
                {"type": "paren", "content": "("},
                {"type": "operation-func", "content": "det"},
                {"type": "paren", "content": "("},
                {"type": "matrix", "content": "A", "matrixId": "1"},
                {"type": "paren", "content": ")"},
                {"type": "paren", "content": ")"},
            ],
            "matrices": {"1": {"values": [["4"]]}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "scalar", data)
        self.assertEqual(data["value"], "2")

    def test_hyperbolic_token_evaluates(self):
        payload = {
            "tokens": [
                {"type": "operation-func", "content": "cosh"},
                {"type": "paren", "content": "("},
                {"type": "scalar", "content": "0"},
                {"type": "paren", "content": ")"},
            ],
            "matrices": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "scalar", data)
        self.assertEqual(data["value"], "1")

    def test_scalar_math_names_cannot_be_variables(self):
        for name in ("sqrt", "pi", "sin", "exp", "log", "E", "sinh", "abs", "atan"):
            with self.subTest(name=name):
                response = self.client.post("/parse_tokens", json={
                    "tokens": [{"type": "scalar", "content": "1"}],
                    "matrices": {},
                    "symbols": {name: {"kind": "scalar"}},
                })
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json()["code"], "RESERVED_SYMBOL_NAME")

    def test_undeclared_name_inside_scalar_is_unknown(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "a"}],
            "matrices": {},
            "symbols": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "UNKNOWN_SYMBOL")
        self.assertEqual(data["name"], "a")

    def test_scalar_content_over_64_is_rejected(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "1" * 65}],
            "matrices": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 422)
        data = response.get_json()
        self.assertEqual(data["code"], "TOKEN_CONTENT_TOO_LONG")

    def test_matrix_row_over_eight_is_rejected(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "1"}],
            "matrices": {
                "1": {"values": [["1"]] * 9},
            },
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 422)
        data = response.get_json()
        self.assertEqual(data["code"], "MATRIX_ROW_LIMIT_EXCEEDED")

    def test_symbol_name_keeps_capital_i(self):
        payload = {
            "tokens": [
                {"type": "symbol", "name": "I1", "content": "I1"},
                {"type": "binary-op", "content": "+"},
                {"type": "scalar", "content": "i"},
            ],
            "matrices": {},
            "symbols": {
                "I1": {"kind": "scalar"},
                "AI": {"kind": "scalar"},
            },
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "scalar")
        self.assertEqual(data["value"], "I1 + i")

        cell_payload = {
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {"1": {"values": [["AI + i"]]}},
            "symbols": {"AI": {"kind": "scalar"}},
        }
        cell_response = self.client.post("/parse_tokens", json=cell_payload)
        self.assertEqual(cell_response.status_code, 200)
        cell_data = cell_response.get_json()
        self.assertEqual(cell_data["values"], [["AI + i"]])

    def test_declared_symbol_capital_i_stays_capital(self):
        payload = {
            "tokens": [
                {"type": "symbol", "name": "I", "content": "I"},
                {"type": "binary-op", "content": "+"},
                {"type": "scalar", "content": "i"},
            ],
            "matrices": {},
            "symbols": {"I": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "scalar")
        self.assertEqual(data["value"], "I + i")
        self.assertEqual(data["latex"], r"\htmlClass{var-scalar}{I} + i")

        cell_payload = {
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {"1": {"values": [["2*I", "2*i"]]}},
            "symbols": {"I": {"kind": "scalar"}},
        }
        cell_response = self.client.post("/parse_tokens", json=cell_payload)
        self.assertEqual(cell_response.status_code, 200)
        cell_data = cell_response.get_json()
        self.assertEqual(cell_data["type"], "matrix")
        self.assertEqual(cell_data["values"], [["2*I", "2*i"]])
        self.assertEqual(
            cell_data["latex"],
            r"\begin{bmatrix}2 \htmlClass{var-scalar}{I} & 2 i\end{bmatrix}",
        )
        self.assertNotIn("htmlClass", cell_data["values"][0][0])
        self.assertNotIn("htmlClass", cell_data["values"][0][1])

    def test_imaginary_unit_name_is_reserved(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "1"}],
            "matrices": {},
            "symbols": {"i": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["code"], "RESERVED_SYMBOL_NAME")

    def test_cell_i_without_declaration_is_imaginary_unit(self):
        payload = {
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {"1": {"values": [["i"]]}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "matrix")
        self.assertEqual(data["values"], [["i"]])
        self.assertEqual(data["latex"], r"\begin{bmatrix}i\end{bmatrix}")
        self.assertNotIn("htmlClass", data["values"][0][0])

    def test_parser_helper_names_are_reserved(self):
        for name in ("Integer", "Float"):
            payload = {
                "tokens": [
                    {"type": "symbol", "name": "theta", "content": "theta"},
                    {"type": "binary-op", "content": "+"},
                    {"type": "scalar", "content": "1"},
                ],
                "matrices": {},
                "symbols": {
                    "theta": {"kind": "scalar"},
                    name: {"kind": "scalar"},
                },
            }
            response = self.client.post("/parse_tokens", json=payload)
            self.assertEqual(response.status_code, 400, name)
            self.assertEqual(response.get_json()["code"], "RESERVED_SYMBOL_NAME")

    def test_missing_matrix_with_symbols_is_unsupported_identifier(self):
        payload = {
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {},
            "symbols": {"theta": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "error")
        self.assertEqual(data["code"], "UNSUPPORTED_IDENTIFIER")

    def test_declared_det_still_evaluates(self):
        payload = {
            "tokens": [
                {"type": "operation-func", "content": "det("},
                {"type": "matrix", "content": "M1", "matrixId": "1"},
                {"type": "paren", "content": ")"},
            ],
            "matrices": {"1": {"values": [["1", "2"], ["3", "4"]]}},
            "symbols": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "scalar")
        self.assertEqual(data["value"], "-2")
        self.assertEqual(data["latex"], "-2")

    def test_imaginary_unit_scalar_latex_is_i(self):
        payload = {
            "tokens": [{"type": "scalar", "content": "i"}],
            "matrices": {},
            "symbols": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "scalar")
        self.assertEqual(data["value"], "i")
        self.assertEqual(data["latex"], "i")

    def test_matrix_latex_is_separate_from_values(self):
        payload = {
            "tokens": [{"type": "matrix", "content": "M1", "matrixId": "1"}],
            "matrices": {"1": {"values": [["theta", "1"], ["0", "1"]]}},
            "symbols": {"theta": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "matrix")
        self.assertEqual(data["values"], [["theta", "1"], ["0", "1"]])
        self.assertEqual(
            data["latex"],
            r"\begin{bmatrix}\htmlClass{var-scalar}{theta} & 1\\0 & 1\end{bmatrix}",
        )
        self._assert_plain_cells(data["values"])

    def test_printer_wraps_only_declared_symbols(self):
        printer = _SymbolClassLatexPrinter({"theta": "scalar"})
        self.assertEqual(
            printer.doprint(Symbol("theta") + 1),
            r"\htmlClass{var-scalar}{theta} + 1",
        )
        self.assertEqual(printer.doprint(Symbol("alpha")), r"\alpha")

    def test_decomposition_results_have_component_latex(self):
        matrices = {"1": {"values": [["1", "2"], ["3", "4"]]}}
        cases = (
            ("QR(", "QR", ("Q", "R")),
            ("LU(", "LU", ("L", "U")),
            ("SVD(", "SVD", ("U", "S", "V")),
            ("jord(", "jord", ("P", "J")),
            ("eig(", "eig", ("P",)),
        )
        for func, result_type, fields in cases:
            with self.subTest(func=func):
                payload = {
                    "tokens": [
                        {"type": "operation-func", "content": func},
                        {"type": "matrix", "content": "M1", "matrixId": "1"},
                        {"type": "paren", "content": ")"},
                    ],
                    "matrices": matrices,
                    "symbols": {},
                }
                response = self.client.post("/parse_tokens", json=payload)
                self.assertEqual(response.status_code, 200)
                data = response.get_json()
                self.assertEqual(data["type"], result_type, data)
                self.assertNotIn("latex", data)
                for field in fields:
                    latex_field = field + "Latex"
                    self.assertIsInstance(data[latex_field], str)
                    self.assertIn("bmatrix", data[latex_field])
                    self._assert_plain_cells(data[field])
                if result_type == "eig":
                    self.assertEqual(
                        len(data["eigenvaluesLatex"]),
                        len(data["eigenvalues"]),
                    )
                    for value in data["eigenvalues"]:
                        self.assertIsInstance(value, str)
                        self.assertNotIn("htmlClass", value)
                        self.assertNotIn("\\", value)

    def test_eig_latex_wraps_declared_symbol(self):
        payload = {
            "tokens": [
                {"type": "operation-func", "content": "eig("},
                {"type": "matrix", "content": "M1", "matrixId": "1"},
                {"type": "paren", "content": ")"},
            ],
            "matrices": {"1": {"values": [["theta", "0"], ["0", "1"]]}},
            "symbols": {"theta": {"kind": "scalar"}},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "eig")
        self.assertIn(r"\htmlClass{var-scalar}{theta}", " ".join(data["eigenvaluesLatex"]))
        self._assert_plain_cells(data["P"])
        for value in data["eigenvalues"]:
            self.assertNotIn("htmlClass", value)

    def test_vector_tab_keeps_norm_on_matrix_tab(self):
        response = self.client.get("/")
        html = response.get_data(as_text=True)
        matrix_panel = html.split('data-panel="matrix"', 1)[1].split('data-panel="vector"', 1)[0]
        vector_panel = html.split('data-panel="vector"', 1)[1]
        self.assertIn('data-tab="vector">ベクトル演算</button>', html)
        self.assertIn('data-op="norm"', matrix_panel)
        self.assertIn('data-op="norm"', vector_panel)
        self.assertIn('data-op="·"', vector_panel)
        self.assertIn('data-op="×"', vector_panel)
        for name in ("grad", "div", "rot", "laplacian"):
            self.assertIn(f'data-op="{name}"', vector_panel)

    def test_column_dot_is_scalar(self):
        payload = {
            "tokens": [
                {"type": "matrix", "content": "v", "matrixId": "1"},
                {"type": "binary-op", "content": "·"},
                {"type": "matrix", "content": "w", "matrixId": "2"},
            ],
            "matrices": {
                "1": {"values": [["1"], ["2"]]},
                "2": {"values": [["3"], ["4"]]},
            },
            "symbols": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "scalar", data)
        self.assertEqual(data["value"], "11")

    def test_cross_of_length_three_is_column(self):
        payload = {
            "tokens": [
                {"type": "matrix", "content": "v", "matrixId": "1"},
                {"type": "binary-op", "content": "×"},
                {"type": "matrix", "content": "w", "matrixId": "2"},
            ],
            "matrices": {
                "1": {"values": [["1"], ["0"], ["0"]]},
                "2": {"values": [["0"], ["1"], ["0"]]},
            },
            "symbols": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "matrix", data)
        self.assertEqual(data["values"], [["0"], ["0"], ["1"]])

    def test_mul_and_dot_associate_left(self):
        payload = {
            "tokens": [
                {"type": "matrix", "content": "a", "matrixId": "1"},
                {"type": "binary-op", "content": "*"},
                {"type": "matrix", "content": "b", "matrixId": "2"},
                {"type": "binary-op", "content": "·"},
                {"type": "matrix", "content": "c", "matrixId": "3"},
            ],
            "matrices": {
                "1": {"values": [["1", "0"], ["0", "2"]]},
                "2": {"values": [["3"], ["4"]]},
                "3": {"values": [["1"], ["1"]]},
            },
            "symbols": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "scalar", data)
        self.assertEqual(data["value"], "11")

    def test_row_and_non_column_products_are_shape_errors(self):
        cases = [
            (
                "row",
                {"1": {"values": [["1", "2"]]}, "2": {"values": [["3", "4"]]}},
                "·",
            ),
            (
                "square",
                {"1": {"values": [["1", "0"], ["0", "1"]]}, "2": {"values": [["1", "0"], ["0", "1"]]}},
                "·",
            ),
            (
                "length",
                {"1": {"values": [["1"], ["2"]]}, "2": {"values": [["1"], ["2"], ["3"]]}},
                "·",
            ),
            (
                "cross-short",
                {"1": {"values": [["1"], ["0"]]}, "2": {"values": [["0"], ["1"]]}},
                "×",
            ),
            (
                "cross-row",
                {"1": {"values": [["1", "0", "0"]]}, "2": {"values": [["0", "1", "0"]]}},
                "×",
            ),
        ]
        for name, matrices, op in cases:
            with self.subTest(name=name):
                payload = {
                    "tokens": [
                        {"type": "matrix", "content": "v", "matrixId": "1"},
                        {"type": "binary-op", "content": op},
                        {"type": "matrix", "content": "w", "matrixId": "2"},
                    ],
                    "matrices": matrices,
                    "symbols": {},
                }
                response = self.client.post("/parse_tokens", json=payload)
                self.assertEqual(response.status_code, 200)
                data = response.get_json()
                self.assertEqual(data["type"], "error", data)
                self.assertEqual(data["code"], "MATRIX_SHAPE_ERROR")

    def test_cell_times_symbol_stays_multiplication(self):
        payload = {
            "tokens": [{"type": "matrix", "content": "M", "matrixId": "1"}],
            "matrices": {"1": {"values": [["2×3"]]}},
            "symbols": {},
        }
        response = self.client.post("/parse_tokens", json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["type"], "matrix", data)
        self.assertEqual(data["values"], [["6"]])

    def _coord_symbols(self, **extra):
        symbols = {name: {"kind": "scalar"} for name in ("x", "y", "z")}
        symbols.update(extra)
        return symbols

    def _symbol_token(self, name):
        return {"type": "symbol", "name": name, "content": name}

    def _post_calc(self, tokens, matrices=None, symbols=None):
        response = self.client.post("/parse_tokens", json={
            "tokens": tokens,
            "matrices": matrices or {},
            "symbols": symbols or {},
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_grad_of_squared_coordinates_is_column(self):
        tokens = [{"type": "operation-func", "content": "grad("}]
        for index, name in enumerate(("x", "y", "z")):
            if index:
                tokens.append({"type": "binary-op", "content": "+"})
            tokens.extend([
                self._symbol_token(name),
                {"type": "binary-op", "content": "**"},
                {"type": "scalar", "content": "2"},
            ])
        tokens.append({"type": "paren", "content": ")"})
        data = self._post_calc(tokens, symbols=self._coord_symbols())
        self.assertEqual(data["type"], "matrix", data)
        self.assertEqual(data["values"], [["2*x"], ["2*y"], ["2*z"]])

    def test_div_and_rot_of_column_field(self):
        matrices = {"1": {"values": [["-y"], ["x"], ["0"]]}}
        symbols = self._coord_symbols()
        div_data = self._post_calc(
            [
                {"type": "operation-func", "content": "div("},
                {"type": "matrix", "content": "F", "matrixId": "1"},
                {"type": "paren", "content": ")"},
            ],
            matrices,
            symbols,
        )
        self.assertEqual(div_data["type"], "scalar", div_data)
        self.assertEqual(div_data["value"], "0")
        rot_data = self._post_calc(
            [
                {"type": "operation-func", "content": "rot("},
                {"type": "matrix", "content": "F", "matrixId": "1"},
                {"type": "paren", "content": ")"},
            ],
            matrices,
            symbols,
        )
        self.assertEqual(rot_data["type"], "matrix", rot_data)
        self.assertEqual(rot_data["values"], [["0"], ["0"], ["2"]])

    def test_laplacian_of_squared_coordinates_is_scalar(self):
        tokens = [{"type": "operation-func", "content": "laplacian("}]
        for index, name in enumerate(("x", "y", "z")):
            if index:
                tokens.append({"type": "binary-op", "content": "+"})
            tokens.extend([
                self._symbol_token(name),
                {"type": "binary-op", "content": "**"},
                {"type": "scalar", "content": "2"},
            ])
        tokens.append({"type": "paren", "content": ")"})
        data = self._post_calc(tokens, symbols=self._coord_symbols())
        self.assertEqual(data["type"], "scalar", data)
        self.assertEqual(data["value"], "6")

    def test_missing_coordinate_is_required(self):
        data = self._post_calc(
            [
                {"type": "operation-func", "content": "grad("},
                self._symbol_token("y"),
                {"type": "paren", "content": ")"},
            ],
            symbols={"y": {"kind": "scalar"}, "z": {"kind": "scalar"}},
        )
        self.assertEqual(data["type"], "error", data)
        self.assertEqual(data["code"], "COORDINATE_REQUIRED")
        self.assertIn("x", data["message"])

    def test_wrong_calculus_argument_type(self):
        symbols = self._coord_symbols()
        grad_data = self._post_calc(
            [
                {"type": "operation-func", "content": "grad("},
                {"type": "matrix", "content": "M", "matrixId": "1"},
                {"type": "paren", "content": ")"},
            ],
            {"1": {"values": [["1", "0"], ["0", "1"]]}},
            symbols,
        )
        self.assertEqual(grad_data["code"], "VECTOR_CALC_TYPE")
        for func in ("div", "rot"):
            with self.subTest(func=func):
                data = self._post_calc(
                    [
                        {"type": "operation-func", "content": f"{func}("},
                        {"type": "matrix", "content": "F", "matrixId": "1"},
                        {"type": "paren", "content": ")"},
                    ],
                    {"1": {"values": [["1", "0", "0"]]}},
                    symbols,
                )
                self.assertEqual(data["code"], "VECTOR_CALC_TYPE", data)

    def test_calculus_names_are_reserved(self):
        for name in ("grad", "div", "rot", "laplacian"):
            with self.subTest(name=name):
                response = self.client.post("/parse_tokens", json={
                    "tokens": [{"type": "scalar", "content": "1"}],
                    "matrices": {},
                    "symbols": {name: {"kind": "scalar"}},
                })
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json()["code"], "RESERVED_SYMBOL_NAME")

    def test_dot_and_cross_names_are_reserved(self):
        for name in ("dot", "cross"):
            with self.subTest(name=name):
                payload = {
                    "tokens": [{"type": "scalar", "content": "1"}],
                    "matrices": {},
                    "symbols": {name: {"kind": "scalar"}},
                }
                response = self.client.post("/parse_tokens", json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json()["code"], "RESERVED_SYMBOL_NAME")

    def test_client_reserved_names_match_server(self):
        source_path = Path(__file__).resolve().parents[1] / "static" / "js" / "expr" / "symbolName.js"
        source = source_path.read_text(encoding="utf-8")
        match = re.search(
            r"const RESERVED_SYMBOL_NAMES = new Set\(\[(.*?)\]\);",
            source,
            re.S,
        )
        self.assertIsNotNone(match)
        names = set(re.findall(r'"([^"]+)"', match.group(1)))
        expected = set(_RESERVED_SYMBOL_NAMES) | set(keyword.kwlist)
        self.assertEqual(names, expected)

    def _assert_plain_cells(self, rows):
        for row in rows:
            for cell in row:
                self.assertIsInstance(cell, str)
                self.assertNotIn("htmlClass", cell)
                self.assertNotIn("\\", cell)


if __name__ == "__main__":
    unittest.main()
