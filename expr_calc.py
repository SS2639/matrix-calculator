import ast
import keyword
import sympy
import re
from dataclasses import dataclass

from sympy import (
    Matrix, diff, simplify, sqrt, exp, log, Abs,
    sin, cos, tan, asin, acos, atan,
    sinh, cosh, tanh, asinh, acosh, atanh,
    I, pi, E, Symbol, Expr, MatrixBase, oo, zoo, nan, Integer, Float, Rational,
)
from sympy.core.function import AppliedUndef
from sympy.matrices.common import NonInvertibleMatrixError
from sympy.parsing.sympy_parser import parse_expr, standard_transformations, auto_symbol
from sympy.printing.latex import LatexPrinter

from function_registry import reserved_names

ALLOWED_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Call,
    ast.Name, ast.Load, ast.Constant,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.UAdd, ast.USub
)

_SAFE_PARSE_TRANSFORMATIONS = tuple(t for t in standard_transformations if t is not auto_symbol)
_SAFE_PARSE_GLOBALS = {
    "__builtins__": {},
    "Integer": Integer,
    "Float": Float,
    "Rational": Rational,
}

_SYMBOL_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,31}$")
_NUMERIC_NAME_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
# 一覧は function_registry.py（Integer/Float/Rational は parse_expr が数値リテラルを書き換える呼び出し）
_RESERVED_SYMBOL_NAMES = frozenset(reserved_names())

# セルと val、および式バーの関数トークンで使えるスカラー関数・定数。行列関数はここへ入れない。
_SCALAR_MATH = {
    "sqrt": sqrt,
    "exp": exp,
    "log": log,
    "abs": Abs,
    "sin": sin,
    "cos": cos,
    "tan": tan,
    "asin": asin,
    "acos": acos,
    "atan": atan,
    "sinh": sinh,
    "cosh": cosh,
    "tanh": tanh,
    "asinh": asinh,
    "acosh": acosh,
    "atanh": atanh,
    "pi": pi,
    "E": E,
    "i": I,
}

_SCALAR_FUNC_NAMES = frozenset({
    "sqrt", "exp", "log", "abs", "sin", "cos", "tan", "asin", "acos", "atan",
    "sinh", "cosh", "tanh", "asinh", "acosh", "atanh",
})


def _unwrap_1x1(fn):
    """引数が 1x1 行列なら中の数にかけて、スカラーとして返す。"""
    def wrapper(arg, *rest, **kw):
        if isinstance(arg, MatrixBase) and arg.shape == (1, 1):
            arg = arg[0, 0]
        return fn(arg, *rest, **kw)
    return wrapper


def _matrix_function(name, fn):
    """スカラー関数を行列にかけたら、行列の関数 f(A) として計算する（1×1 は中の数にかける）。"""
    def undefined(reason=""):
        suffix = f"（{reason}）" if reason else ""
        return CalcInputError(
            f"この行列には {name} を計算できません{suffix}",
            code="MATRIX_FUNCTION_UNDEFINED",
            function=name,
        )

    def wrapper(arg, *rest, **kw):
        if not isinstance(arg, MatrixBase):
            return fn(arg, *rest, **kw)
        if arg.shape == (1, 1):
            return fn(arg[0, 0], *rest, **kw)
        _sq(arg)
        if rest or kw:
            return fn(arg, *rest, **kw)
        n = int(arg.rows)
        try:
            P, J = arg.jordan_form()
        except Exception:
            raise undefined("固有値を求められません")
        x = Symbol("_x_mf")
        derivs = [fn(x)]
        F = Matrix.zeros(n, n)
        i = 0
        try:
            while i < n:
                j = i
                while j + 1 < n and J[j, j + 1] == 1:
                    j += 1
                size = j - i + 1
                lam = J[i, i]
                while len(derivs) < size:
                    derivs.append(diff(derivs[-1], x))
                fact = 1
                for k in range(size):
                    if k:
                        fact *= k
                    val = derivs[k].subs(x, lam) / fact
                    if val.has(zoo, nan, oo, -oo):
                        raise undefined("固有値で関数が定義されません")
                    for r in range(size - k):
                        F[i + r, i + r + k] = val
                i = j + 1
            result = (P * F * P.inv()).applyfunc(simplify)
        except CalcInputError:
            raise
        except Exception:
            raise undefined()
        if result.has(zoo, nan, oo, -oo):
            raise undefined("固有値で関数が定義されません")
        return result
    return wrapper


_VECTOR_BINOPS ={"·": "dot", "×": "cross"}
_INFIX_PREC = {
    "+": (1, "L"),
    "-": (1, "L"),
    "*": (2, "L"),
    "/": (2, "L"),
    "·": (2, "L"),
    "×": (2, "L"),
    "**": (4, "R"),
}
_SHAPE_MESSAGE = "行列サイズが一致しないため計算できません"
_COORDINATES = ("x", "y", "z")
_TYPE_MESSAGE = "引数の種類が違います"


_ADD_RULE = "足し算・引き算は同じ形の行列どうしでのみできます"
_MUL_RULE = "掛け算は左の行列の列数と右の行列の行数が等しいときだけできます"


def _non_square_error(value):
    r, c = int(value.rows), int(value.cols)
    return CalcInputError(
        f"この演算は正方行列でのみ実行できます（渡された行列は {r}×{c}）",
        code="NON_SQUARE_MATRIX",
        shape=[r, c],
    )


def _shape_error(left, right, rule):
    a = [int(left.rows), int(left.cols)]
    b = [int(right.rows), int(right.cols)]
    return CalcInputError(
        f"{_SHAPE_MESSAGE}（{a[0]}×{a[1]} と {b[0]}×{b[1]}。{rule}）",
        code="MATRIX_SHAPE_ERROR",
        shapes=[a, b],
    )


def _addsub(a, b, subtract):
    """+ / - の評価。1×1 行列と数は数として、2×2 以上の行列と数はエラーにする。"""
    a_mat = isinstance(a, MatrixBase)
    b_mat = isinstance(b, MatrixBase)
    if a_mat != b_mat:
        m = a if a_mat else b
        if m.shape == (1, 1):
            if a_mat:
                a = a[0, 0]
            else:
                b = b[0, 0]
        else:
            r, c = int(m.rows), int(m.cols)
            raise CalcInputError(
                f"行列と数の足し算・引き算はできません（渡された行列は {r}×{c}）",
                code="MATRIX_SCALAR_ADD",
                shape=[r, c],
            )
    return a - b if subtract else a + b


class _AddSubRewriter(ast.NodeTransformer):
    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, (ast.Add, ast.Sub)):
            name = "__sub" if isinstance(node.op, ast.Sub) else "__add"
            return ast.Call(
                func=ast.Name(id=name, ctx=ast.Load()),
                args=[node.left, node.right],
                keywords=[],
            )
        return node


def _rewrite_addsub(expr):
    tree = ast.fix_missing_locations(_AddSubRewriter().visit(ast.parse(expr, mode="eval")))
    return ast.unparse(tree)


def _sq(value):
    # 正方行列でなければ NON_SQUARE_MATRIX にする（スカラーなどはそのまま通す）
    if isinstance(value, MatrixBase) and value.rows != value.cols:
        raise _non_square_error(value)
    return value


def _require_column(value):
    if not isinstance(value, MatrixBase) or int(value.cols) != 1 or int(value.rows) < 1:
        raise CalcInputError(_SHAPE_MESSAGE, code="MATRIX_SHAPE_ERROR")
    return value


def _vector_dot(left, right):
    left = _require_column(left)
    right = _require_column(right)
    if int(left.rows) != int(right.rows):
        raise CalcInputError(_SHAPE_MESSAGE, code="MATRIX_SHAPE_ERROR")
    return left.dot(right)


def _vector_cross(left, right):
    left = _require_column(left)
    right = _require_column(right)
    if int(left.rows) != 3 or int(right.rows) != 3:
        raise CalcInputError(_SHAPE_MESSAGE, code="MATRIX_SHAPE_ERROR")
    return left.cross(right)


@dataclass
class StructuredResult:
    """種類名（kind）と部品（parts）を持つ計算結果。"""
    kind: str
    parts: dict


def _factor_dict(kind, decompose, keys):
    def apply(matrix):
        parts = decompose(matrix)
        return StructuredResult(kind, {key: parts[index] for index, key in enumerate(keys)})

    return apply


def _fmt_components(kind, order):
    return lambda calc, parts: calc._component_payload(
        kind, tuple((key, parts[key]) for key in order)
    )


def _fmt_eig(calc, parts):
    basis_matrix = calc._build_eigenvector_basis_matrix(parts["eigenvectors"])
    p_values, p_latex = calc._matrix_parts(basis_matrix)
    return {
        "type": "eig",
        "eigenvalues": [calc._to_user_str(ev) for ev in parts["eigenvalues"]],
        "eigenvaluesLatex": [calc._latex_of(ev) for ev in parts["eigenvalues"]],
        "multiplicities": parts["multiplicities"],
        "eigenvectors": [calc._matrix_to_user_str(vec) for vec in parts["eigenvectors"]],
        "P": p_values,
        "PLatex": p_latex,
    }


def _fmt_basis(calc, parts):
    vecs = [calc._matrix_parts(v) for v in parts["vectors"]]
    return {
        "type": "basis",
        "kind": parts["kind"],
        "dim": len(vecs),
        "vectors": [p[0] for p in vecs],
        "vectorsLatex": [p[1] for p in vecs],
    }


# kind → 出力の dict を作る関数 (calculator, parts) -> dict
RESULT_KINDS = {
    "solutions": lambda calc, parts: calc._solutions_payload(parts),
    "QR": _fmt_components("QR", ("Q", "R")),
    "eig": _fmt_eig,
    "diag": _fmt_components("diag", ("P", "D")),
    "jord": _fmt_components("jord", ("J", "P")),
    "LU": _fmt_components("LU", ("L", "U")),
    "SVD": _fmt_components("SVD", ("U", "S", "V")),
    "solve": lambda calc, parts: calc._solve_payload(parts),
    "lsq": lambda calc, parts: calc._lsq_payload(parts),
    "gauss": lambda calc, parts: calc._gauss_payload(parts),
    "roots": lambda calc, parts: calc._roots_payload(parts),
    "basis": _fmt_basis,
}


def _charpoly(M):
    """特性多項式 det(λI − A) を展開した形で返す。"""
    if not isinstance(M, MatrixBase):
        raise CalcInputError("この演算は正方行列でのみ実行できます", code="NON_SQUARE_MATRIX")
    _sq(M)
    return M.charpoly(Symbol("λ")).as_expr().expand()


def _diagonalize(M):
    """A = P D P⁻¹ となる P と D を返す。"""
    if not isinstance(M, MatrixBase):
        raise CalcInputError("この演算は正方行列でのみ実行できます", code="NON_SQUARE_MATRIX")
    _sq(M)
    try:
        P, D = M.diagonalize()
    except Exception as e:
        raise CalcInputError(
            "この行列は対角化できません", code="NOT_DIAGONALIZABLE"
        ) from e
    return StructuredResult("diag", {"P": P.applyfunc(simplify), "D": D.applyfunc(simplify)})


def _null_basis(M):
    """零空間の基底（列ベクトルのリスト）。"""
    if not isinstance(M, MatrixBase):
        raise CalcInputError(_TYPE_MESSAGE, code="MATRIX_SHAPE_ERROR")
    return StructuredResult("basis", {"kind": "null", "vectors": [v.applyfunc(simplify) for v in M.nullspace()]})


def _col_basis(M):
    """列空間の基底（A のピボット列）。"""
    if not isinstance(M, MatrixBase):
        raise CalcInputError(_TYPE_MESSAGE, code="MATRIX_SHAPE_ERROR")
    _, pivots = M.rref()
    return StructuredResult("basis", {"kind": "col", "vectors": [M[:, j] for j in pivots]})


def _solve_augmented(aug):
    """拡大係数行列 [A | b] から連立一次方程式 A x = b を解く。"""
    if not isinstance(aug, MatrixBase) or aug.cols < 2:
        raise CalcInputError("拡大係数行列（2列以上）を入力してください", code="SOLVE_SHAPE")
    n = aug.cols - 1
    reduced, pivots = aug.rref()
    if n in pivots:
        return StructuredResult("solve", {"status": "none"})
    particular = Matrix.zeros(n, 1)
    for row, col in enumerate(pivots):
        particular[col, 0] = reduced[row, n]
    if len(pivots) == n:
        return StructuredResult("solve", {"status": "unique", "x": particular})
    basis = aug[:, :n].nullspace()
    return StructuredResult("solve", {"status": "infinite", "particular": particular, "basis": basis})


def _lsq_augmented(aug):
    """拡大係数行列 [A | b] の最小二乗解。正規方程式 AᵀA x = Aᵀb を解く。"""
    if not isinstance(aug, MatrixBase) or aug.cols < 2:
        raise CalcInputError("拡大係数行列（2列以上）を入力してください", code="SOLVE_SHAPE")
    n = aug.cols - 1
    A = aug[:, :n]
    b = aug[:, n:]
    normal = (A.T * A).row_join(A.T * b)
    sol = _solve_augmented(normal).parts
    x0 = sol["x"] if sol["status"] == "unique" else sol["particular"]
    diff = A * x0 - b
    residual = simplify(sum((c ** 2 for c in diff), Integer(0)))
    parts = dict(sol)
    parts["normal"] = normal
    parts["residual"] = residual
    return StructuredResult("lsq", parts)


def _order_roots(found):
    """{解: 重複度} を [(解, 重複度)] にする。実数解が先で小さい順、そのあと実数でない解。"""
    real, other = [], []
    for value, mult in found.items():
        value = simplify(value)
        try:
            num = sympy.N(value, 30)
            re_part, im_part = float(sympy.re(num)), float(sympy.im(num))
        except Exception:
            other.append((0.0, 0.0, value, mult))
            continue
        if abs(im_part) < 1e-20:
            real.append((re_part, value, mult))
        else:
            other.append((round(re_part, 12), -im_part, value, mult))
    real.sort(key=lambda t: t[0])
    other.sort(key=lambda t: (t[0], t[1]))
    return [(v, m) for _, v, m in real] + [(v, m) for _, _, v, m in other]


class _Equation:
    """「左辺 = 右辺」（solve の引数）。"""

    def __init__(self, lhs, rhs):
        self.lhs = lhs
        self.rhs = rhs


def _equation_side(value):
    if isinstance(value, MatrixBase):
        if tuple(value.shape) != (1, 1):
            raise CalcInputError("方程式の両辺は数か式にしてください", code="EQUATION_NOT_SCALAR")
        value = value[0, 0]
    if isinstance(value, (int, float, complex)):
        value = sympy.sympify(value)
    if not isinstance(value, Expr):
        raise CalcInputError("方程式の両辺は数か式にしてください", code="EQUATION_NOT_SCALAR")
    return value


def _make_equation(*args):
    if len(args) != 2:
        raise CalcInputError("括弧や式の構文が正しくありません", code="INVALID_EXPRESSION_SYNTAX")
    return _Equation(_equation_side(args[0]), _equation_side(args[1]))


class _EQ(sympy.Function):
    """行列のセルに書かれた「左辺 = 右辺」（方程式の列の 1 要素）。"""


def _is_equation_matrix(value):
    return isinstance(value, MatrixBase) and any(isinstance(c, _EQ) for c in value)


def _not_expressible():
    return CalcInputError("この方程式の解は式で表せません", code="SOLVE_NOT_EXPRESSIBLE")


def _status_of(rows, free):
    if free:
        return "infinite"
    if not rows:
        return "none"
    return "unique" if len(rows) == 1 else "finite"


def _solutions_from_matrix(aug):
    """拡大係数行列 [A | b] を solutions の形で返す。未知数は x1, x2, …。"""
    if not isinstance(aug, MatrixBase) or aug.cols < 2:
        raise CalcInputError("拡大係数行列（2列以上）を入力してください", code="SOLVE_SHAPE")
    n = int(aug.cols) - 1
    xs = [Symbol(f"x{j + 1}") for j in range(n)]
    equations = [
        (sympy.Add(*[aug[i, j] * xs[j] for j in range(n)]), aug[i, n]) for i in range(int(aug.rows))
    ]
    res = _solve_augmented(aug).parts
    base = {"equations": equations, "unknowns": xs}
    if res["status"] == "none":
        return StructuredResult("solutions", {
            **base, "status": "none", "solutions": [], "free": [], "general": None,
        })
    if res["status"] == "unique":
        return StructuredResult("solutions", {
            **base, "status": "unique", "solutions": [(list(res["x"]), 1)], "free": [],
            "general": {"particular": res["x"], "basis": []},
        })
    reduced, pivots = aug.rref()
    free_cols = [j for j in range(n) if j not in pivots]
    row = []
    for j in range(n):
        if j in free_cols:
            row.append(xs[j])
        else:
            r = list(pivots).index(j)
            row.append(reduced[r, n] - sympy.Add(*[reduced[r, k] * xs[k] for k in free_cols]))
    return StructuredResult("solutions", {
        **base, "status": "infinite", "solutions": [(row, 1)],
        "free": [xs[j].name for j in free_cols],
        "general": {"particular": res["particular"], "basis": res["basis"]},
    })


def _solve_general(*args):
    """solve(拡大係数行列) か solve(方程式, 方程式, …, 未知数, …)。"""
    if not args:
        raise CalcInputError("引数の数が違います", code="ARGUMENT_COUNT")
    if any(_is_equation_matrix(a) for a in args):
        first = args[0]
        if (not _is_equation_matrix(first)
                or not all(isinstance(a, Symbol) for a in args[1:])):
            raise CalcInputError("引数の数が違います", code="ARGUMENT_COUNT")
        eqs = []
        for cell in first:
            if isinstance(cell, _EQ):
                eqs.append(_Equation(_equation_side(cell.args[0]), _equation_side(cell.args[1])))
            else:
                eqs.append(_Equation(_equation_side(cell), Integer(0)))
        args = tuple(eqs) + tuple(args[1:])
    elif len(args) == 1 and isinstance(args[0], MatrixBase):
        return _solutions_from_matrix(args[0])
    items = []
    for a in args:
        if isinstance(a, MatrixBase):
            if tuple(a.shape) != (1, 1):
                raise CalcInputError("引数の数が違います", code="ARGUMENT_COUNT")
            a = a[0, 0]
        items.append(a)
    end = len(items)
    while end > 1 and isinstance(items[end - 1], Symbol):
        end -= 1
    specs = []
    for s in items[end:]:
        if s not in specs:
            specs.append(s)
    equations = []
    for a in items[:end]:
        if isinstance(a, _Equation):
            equations.append((a.lhs, a.rhs))
        else:
            equations.append((_equation_side(a), Integer(0)))
    exprs = [sympy.expand(lhs - rhs) for lhs, rhs in equations]
    free = sorted({s for e in exprs for s in e.free_symbols}, key=lambda s: s.name)
    if not free:
        raise CalcInputError("独立変数を含む方程式を入力してください", code="SOLVE_NO_VARIABLE")
    for s in specs:
        if s not in free:
            raise CalcInputError(f"未知数 {s} が方程式に出てきません", code="SOLVE_BAD_UNKNOWN")
    unknowns = specs or free
    base = {"equations": equations, "unknowns": unknowns, "general": None}

    if len(exprs) == 1 and len(unknowns) == 1:
        var, e = unknowns[0], exprs[0]
        rows = None
        if e.is_polynomial(var):
            try:
                poly = sympy.Poly(e, var)
                found = sympy.roots(poly)
            except Exception:
                raise _not_expressible()
            if sum(found.values()) != poly.degree():
                raise _not_expressible()
            rows = [([v], m) for v, m in _order_roots(found)]
        else:
            try:
                res = sympy.solveset(e, var, domain=sympy.S.Complexes)
            except Exception:
                raise _not_expressible()
            if res is sympy.S.EmptySet:
                rows = []
            elif isinstance(res, sympy.FiniteSet):
                rows = [([v], m) for v, m in _order_roots({v: 1 for v in res})]
            else:
                raise _not_expressible()
        return StructuredResult("solutions", {
            **base, "status": _status_of(rows, []), "solutions": rows, "free": [],
        })

    try:
        linear = all(sympy.Poly(e, *unknowns).total_degree() <= 1 for e in exprs)
    except Exception:
        linear = False
    if linear:
        try:
            res = sympy.linsolve(exprs, unknowns)
        except Exception:
            raise _not_expressible()
        if res is sympy.S.EmptySet or len(res) == 0:
            tuples = []
        else:
            tuples = [list(next(iter(res)))]
    else:
        try:
            found = sympy.solve(exprs, unknowns, dict=True)
        except Exception:
            raise _not_expressible()
        tuples = [[d.get(v, v) for v in unknowns] for d in found]
    if any(isinstance(v, Expr) and v.has(sympy.CRootOf) for t in tuples for v in t):
        raise _not_expressible()
    free_names = []
    for t in tuples:
        for v, val in zip(unknowns, t):
            if val == v and v.name not in free_names:
                free_names.append(v.name)
    free_names.sort(key=lambda nm: [u.name for u in unknowns].index(nm))
    return StructuredResult("solutions", {
        **base, "status": _status_of(tuples, free_names),
        "solutions": [(t, 1) for t in tuples], "free": free_names,
    })


def _roots_poly(M):
    """1×1 の行列（多項式 1 つ）= 0 の解を重複度つきで求める（実数解が先、小さい順）。"""
    if not isinstance(M, MatrixBase) or tuple(M.shape) != (1, 1):
        raise CalcInputError("1×1 の行列（多項式 1 つ）を入力してください", code="ROOTS_SHAPE")
    expr = sympy.expand(M[0, 0])
    free = sorted(expr.free_symbols, key=lambda s: s.name)
    if not free:
        raise CalcInputError("独立変数を含む多項式を入力してください", code="ROOTS_NO_VARIABLE")
    if len(free) > 1:
        raise CalcInputError("独立変数が 2 つ以上あります", code="ROOTS_MULTIPLE_VARIABLES")
    var = free[0]
    if not expr.is_polynomial(var):
        raise CalcInputError("多項式ではありません", code="ROOTS_NOT_POLYNOMIAL")
    try:
        poly = sympy.Poly(expr, var)
    except Exception as e:
        raise CalcInputError("多項式ではありません", code="ROOTS_NOT_POLYNOMIAL") from e
    degree = poly.degree()
    try:
        found = sympy.roots(poly)
    except Exception:
        found = {}
    if sum(found.values()) != degree:
        raise CalcInputError("この多項式の解は式で表せません", code="ROOTS_NOT_EXPRESSIBLE")
    items = _order_roots(found)
    return StructuredResult("roots", {
        "variable": var, "poly": expr, "degree": degree, "roots": items,
    })


def _gauss(M):
    """掃き出し法（行の基本変形を 1 手ずつ記録して rref まで進める）。"""
    if not isinstance(M, MatrixBase):
        raise CalcInputError(_TYPE_MESSAGE, code="MATRIX_SHAPE_ERROR")
    cur = M.applyfunc(simplify)
    steps = []

    def is_zero(x):
        return simplify(x) == 0

    def record(op, new):
        nonlocal cur
        cur = new
        steps.append({"op": op, "matrix": new})

    r = 0
    rank = 0
    for col in range(cur.cols):
        if r >= cur.rows:
            break
        piv = next((i for i in range(r, cur.rows) if not is_zero(cur[i, col])), None)
        if piv is None:
            continue
        if piv != r:
            new = cur.copy()
            new.row_swap(piv, r)
            record({"kind": "swap", "i": r + 1, "j": piv + 1}, new)
        p = cur[r, col]
        if simplify(p - 1) != 0:
            c = simplify(1 / p)
            new = cur.copy()
            new[r, :] = (c * cur[r, :]).applyfunc(simplify)
            record({"kind": "scale", "i": r + 1, "c": c}, new)
        for i in range(cur.rows):
            if i == r or is_zero(cur[i, col]):
                continue
            c = simplify(-cur[i, col])
            new = cur.copy()
            new[i, :] = (cur[i, :] + c * cur[r, :]).applyfunc(simplify)
            record({"kind": "add", "i": i + 1, "j": r + 1, "c": c}, new)
        r += 1
        rank += 1
    return StructuredResult("gauss", {"start": M, "steps": steps, "rank": rank})


# 式に混入しがちな全角演算子・記号を半角に統一（ast.parse 用）
_OP_NORMALIZE = str.maketrans({
    "＋": "+",
    "－": "-",
    "＊": "*",
    "／": "/",
    "（": "(",
    "）": ")",
    "＝": "=",
    "×": "*",
    "÷": "/",
    "−": "-",
})


class CalcInputError(ValueError):
    def __init__(self, message, code="CALC_INPUT_ERROR", **details):
        super().__init__(message)
        self.code = code
        self.details = details


def parse_declared_symbol_names(symbol_table, *, max_count, max_name_chars):
    """変数表を検証し、正規化した名前の並びを返す。

    欠落した symbols は呼び出し側が空オブジェクトとして渡す。
    空のオブジェクトは宣言ゼロである。
    """
    if not isinstance(symbol_table, dict):
        raise CalcInputError(
            "symbols はオブジェクトで指定してください",
            code="INVALID_SYMBOL_TABLE",
        )
    if len(symbol_table) > max_count:
        raise CalcInputError(
            f"独立変数の数が上限を超えています（最大 {max_count}）",
            code="SYMBOL_LIMIT_EXCEEDED",
        )

    names = []
    seen = set()
    for raw_key, spec in symbol_table.items():
        key = raw_key.strip() if isinstance(raw_key, str) else str(raw_key).strip()
        if key in seen:
            raise CalcInputError(
                f"独立変数名が不正です: {key}",
                code="INVALID_SYMBOL_NAME",
            )
        _validate_symbol_name(key, max_name_chars=max_name_chars)
        if not isinstance(spec, dict):
            raise CalcInputError(
                f"独立変数 {key} の定義が不正です",
                code="INVALID_SYMBOL_TABLE",
            )
        kind = spec.get("kind")
        if kind == "function":
            of = spec.get("of")
            if not isinstance(of, str) or not of.strip():
                raise CalcInputError(
                    f"関数 {key} の変数（of）を文字で指定してください",
                    code="INVALID_SYMBOL_TABLE",
                )
            of = of.strip()
            _validate_symbol_name(of, max_name_chars=max_name_chars)
            if of == key:
                raise CalcInputError(
                    f"独立変数名が不正です: {key}",
                    code="INVALID_SYMBOL_NAME",
                )
            seen.add(key)
            names.append(f"{key}({of})")
            continue
        if kind != "scalar":
            raise CalcInputError(
                f"独立変数 {key} の種類は scalar か function のみです",
                code="SYMBOL_KIND_UNSUPPORTED",
            )
        seen.add(key)
        names.append(key)
    return tuple(names)


def _validate_symbol_name(name, *, max_name_chars):
    if (
        name.startswith("__")
        or name in _RESERVED_SYMBOL_NAMES
        or keyword.iskeyword(name)
    ):
        raise CalcInputError(
            f"この独立変数名は使えません: {name}",
            code="RESERVED_SYMBOL_NAME",
        )
    if (
        not name
        or _NUMERIC_NAME_RE.fullmatch(name)
        or not _SYMBOL_NAME_RE.fullmatch(name)
        or len(name) > max_name_chars
    ):
        raise CalcInputError(
            f"独立変数名が不正です: {name}",
            code="INVALID_SYMBOL_NAME",
        )


_FUNC_TYPES = frozenset({"operation-func", "analysis-func"})
_EQUATION_FUNCS = frozenset({"solve", "dsolve"})   # 引数に「=」を書ける関数
_MULTI_ARG_FUNCS = frozenset({"solve", "dsolve"})  # 引数を複数渡せる関数

# 宣言した関数 y(x) と「′」
_FUNC_DECL_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_]*)\(([A-Za-z][A-Za-z0-9_]*)\)$")
_IDENT_PRIME_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)([′″'’]*)")
_PRIME_CHARS = "′″'’"
_CONSTANT_RE = re.compile(r"^C[0-9]+$")


def _derivative_at(func, var, order):
    """order 階の微分 d^n y/dx^n を返す関数。引数が x ならそのまま、点なら x = 点 を代入する。"""
    def at(point):
        if isinstance(point, MatrixBase):
            if tuple(point.shape) != (1, 1):
                raise CalcInputError("点は数か式にしてください", code="EQUATION_NOT_SCALAR")
            point = point[0, 0]
        d = sympy.Derivative(func(var), (var, order))
        return d if point == var else d.subs(var, point)
    return at


class _SymbolClassLatexPrinter(LatexPrinter):
    """宣言された記号だけを var-{kind} で包む。"""

    def __init__(self, symbol_kinds):
        super().__init__({
            "imaginary_unit": "i",
            "mat_str": "bmatrix",
            "mat_delim": None,
        })
        self._symbol_kinds = symbol_kinds

    def _print_Symbol(self, expr):
        kind = self._symbol_kinds.get(expr.name)
        if kind is None:
            return super()._print_Symbol(expr)
        return rf"\htmlClass{{var-{kind}}}{{{expr.name}}}"


class MatrixCalculator:
    def __init__(self, tokens, matrices, declared_names=()):
        self.tokens = tokens
        self.matrices = matrices
        if declared_names is None:
            declared_names = ()
        self.declared_names = tuple(declared_names)
        # "y(x)" の形の名前は関数、それ以外は独立変数。関数の変数 x は自動で宣言する
        self._functions = {}
        scalars = []
        for name in self.declared_names:
            m = _FUNC_DECL_RE.fullmatch(name)
            if m:
                self._functions[m.group(1)] = m.group(2)
            else:
                scalars.append(name)
        for of in self._functions.values():
            if of not in scalars:
                scalars.append(of)
        scalars = [n for n in scalars if n not in self._functions]
        self._prime_orders = set()
        self._symbol_objects = {name: Symbol(name) for name in scalars}
        self._latex_printer = _SymbolClassLatexPrinter(
            {name: "scalar" for name in scalars}
        )

    def _rewrite_functions(self, text):
        """宣言した関数 y と「′」を、評価できる名前（__F_y・__Dn_y）に書き換える。"""
        funcs = self._functions

        def sub(m):
            name, primes = m.group(1), m.group(2)
            if name not in funcs:
                if primes:
                    raise CalcInputError(
                        "′ は y(x) のように宣言した関数にだけ付けられます",
                        code="PRIME_NOT_FUNCTION",
                    )
                return m.group(0)
            called = text[m.end():].lstrip().startswith("(")
            order = sum(2 if c == "″" else 1 for c in primes)
            if order == 0:
                return f"__F_{name}" if called else f"__F_{name}({funcs[name]})"
            self._prime_orders.add((name, order))
            return f"__D{order}_{name}" if called else f"__D{order}_{name}({funcs[name]})"

        out = _IDENT_PRIME_RE.sub(sub, text)
        if any(c in out for c in _PRIME_CHARS):
            raise CalcInputError(
                "′ は y(x) のように宣言した関数にだけ付けられます",
                code="PRIME_NOT_FUNCTION",
            )
        return out

    def _function_env(self):
        env = {}
        for name, of in self._functions.items():
            var = self._symbol_objects[of]
            func = sympy.Function(name)
            env[f"__F_{name}"] = func
            for fname, order in self._prime_orders:
                if fname == name:
                    env[f"__D{order}_{name}"] = _derivative_at(func, var, order)
        return env

    def _dsolve(self, *args):
        """dsolve(微分方程式, 初期条件, …)。正方行列 A なら x′ = Ax。"""
        if args and self._is_plain_matrix(args[0]):
            return self._dsolve_linear_system(*args)
        items = []
        for a in args:
            if _is_equation_matrix(a):
                for cell in a:
                    if isinstance(cell, _EQ):
                        items.append(_Equation(_equation_side(cell.args[0]), _equation_side(cell.args[1])))
                    else:
                        items.append(_Equation(_equation_side(cell), Integer(0)))
                continue
            if isinstance(a, MatrixBase):
                if tuple(a.shape) != (1, 1):
                    raise CalcInputError(
                        "y′ のように、宣言した関数の微分を含む方程式を入力してください",
                        code="DSOLVE_NOT_ODE",
                    )
                a = a[0, 0]
            items.append(a if isinstance(a, _Equation) else _Equation(_equation_side(a), Integer(0)))
        if not items:
            raise CalcInputError("引数の数が違います", code="ARGUMENT_COUNT")

        not_ode = CalcInputError(
            "y′ のように、宣言した関数の微分を含む方程式を入力してください",
            code="DSOLVE_NOT_ODE",
        )
        too_many = CalcInputError("微分方程式は 1 本だけ入力してください", code="DSOLVE_TOO_MANY")
        bad_cond = CalcInputError(
            "初期条件は y(0) = 1 や y′(0) = 0 の形で書いてください", code="DSOLVE_BAD_CONDITION"
        )
        declared = set(self._functions)

        def applied(expr):
            return [f for f in expr.atoms(AppliedUndef) if f.func.__name__ in declared]

        def deriv_funcs(expr):
            return {d.expr.func.__name__ for d in expr.atoms(sympy.Derivative)
                    if isinstance(d.expr, AppliedUndef) and d.expr.func.__name__ in declared}

        ode_l, ode_r = items[0].lhs, items[0].rhs
        ode = ode_l - ode_r
        dfs = deriv_funcs(ode)
        if not dfs:
            raise not_ode
        if len({f.func.__name__ for f in applied(ode)}) >= 2:
            raise too_many
        fname = next(iter(dfs))
        var = self._symbol_objects[self._functions[fname]]
        func = sympy.Function(fname)

        def condition_of(eq):
            """(階数, 点, 値) を返す。初期条件の形でなければ None。"""
            lhs = eq.lhs
            if isinstance(lhs, AppliedUndef) and lhs.func.__name__ in declared:
                order, name, point = 0, lhs.func.__name__, lhs.args[0] if len(lhs.args) == 1 else None
            elif isinstance(lhs, sympy.Subs) and len(lhs.variables) == 1 \
                    and isinstance(lhs.expr, sympy.Derivative) \
                    and isinstance(lhs.expr.expr, AppliedUndef) \
                    and lhs.expr.expr.func.__name__ in declared:
                d = lhs.expr
                order = sum(int(c) for _, c in d.variable_count)
                name, point = d.expr.func.__name__, lhs.point[0]
            else:
                return None
            if point is None:
                return None
            if point.atoms(AppliedUndef):
                return None
            return order, name, point

        conditions = []
        for eq in items[1:]:
            cond = condition_of(eq)
            if cond is None:
                if deriv_funcs(eq.lhs - eq.rhs):
                    raise too_many
                raise bad_cond
            order, name, point = cond
            rhs = eq.rhs
            if name != fname or point.has(var) or rhs.atoms(AppliedUndef, sympy.Derivative) or rhs.has(var):
                raise bad_cond
            conditions.append((order, point, rhs))

        # 一般解
        try:
            general = sympy.dsolve(ode, func(var))
        except CalcInputError:
            raise
        except Exception:
            raise CalcInputError("この微分方程式の解は式で表せません", code="DSOLVE_NOT_EXPRESSIBLE")
        branches = list(general) if isinstance(general, (list, tuple)) else [general]
        exprs = []
        for b in branches:
            if not isinstance(b, sympy.Equality) or b.lhs != func(var):
                raise CalcInputError("この微分方程式の解は式で表せません", code="DSOLVE_NOT_EXPRESSIBLE")
            rhs = b.rhs
            if (rhs.has(sympy.Integral) or rhs.has(sympy.CRootOf) or rhs.has(sympy.Order)
                    or rhs.atoms(AppliedUndef)):
                raise CalcInputError("この微分方程式の解は式で表せません", code="DSOLVE_NOT_EXPRESSIBLE")
            exprs.append(rhs)

        # 初期条件で任意定数を決める
        if conditions:
            narrowed = []
            for expr in exprs:
                consts = sorted(
                    (s for s in expr.free_symbols if _CONSTANT_RE.fullmatch(s.name)),
                    key=lambda s: int(s.name[1:]),
                )

                def cond_value(e, order, point):
                    d = sympy.diff(e, var, order) if order else e
                    return d.subs(var, point)

                eqs = [cond_value(expr, o, p) - r for o, p, r in conditions]
                try:
                    cands = sympy.solve(eqs, consts, dict=True) if consts else [{}]
                except Exception:
                    raise CalcInputError(
                        "この微分方程式の解は式で表せません", code="DSOLVE_NOT_EXPRESSIBLE"
                    )
                for cand in cands:
                    new = expr.subs(cand)
                    ok = True
                    for o, p, r in conditions:
                        if self._zero_state(cond_value(new, o, p) - r) is False:
                            ok = False
                            break
                    if ok and new not in narrowed:
                        narrowed.append(new)
            exprs = narrowed

        consts_left = set()
        for e in exprs:
            consts_left |= {s for s in e.free_symbols if _CONSTANT_RE.fullmatch(s.name)}
        free = [s.name for s in sorted(consts_left, key=lambda s: int(s.name[1:]))]
        return StructuredResult("solutions", {
            "equations": [(it.lhs, it.rhs) for it in items],
            "unknowns": [Symbol(fname)],
            "status": _status_of(exprs, free),
            "solutions": [([e], 1) for e in exprs],
            "free": free,
            "general": None,
        })

    @staticmethod
    def _is_plain_matrix(a):
        """「=」も宣言した関数の微分も含まない行列か。"""
        if not isinstance(a, MatrixBase) or _is_equation_matrix(a):
            return False
        for cell in a:
            if isinstance(cell, _Equation):
                return False
            if isinstance(cell, Expr) and cell.atoms(AppliedUndef, sympy.Derivative):
                return False
        return True

    def _dsolve_linear_system(self, *args):
        """dsolve(A) / dsolve(A, x0): x′ = Ax を e^{At} で解く。"""
        if len(args) > 2:
            raise CalcInputError("引数の数が違います", code="ARGUMENT_COUNT")
        A = args[0]
        if A.rows != A.cols:
            raise _non_square_error(A)
        n = int(A.rows)
        x0 = None
        if len(args) == 2:
            x0 = args[1]
            if not isinstance(x0, MatrixBase) or int(x0.cols) != 1 or int(x0.rows) != n:
                raise CalcInputError(
                    "初期値は A と同じ行数の列ベクトルにしてください", code="DSOLVE_SHAPE"
                )
        not_expr = CalcInputError("この微分方程式の解は式で表せません", code="DSOLVE_NOT_EXPRESSIBLE")

        # 固有値が根号で書けないときは式で表せない
        try:
            lam = Symbol("__lam")
            charpoly = A.charpoly(lam)
            found = sympy.roots(charpoly, lam)
            if sum(found.values()) < n:
                raise not_expr
        except CalcInputError:
            raise
        except Exception:
            raise not_expr

        t = Symbol("t", real=True)
        try:
            E_t = (A * t).exp()
        except Exception:
            raise not_expr

        def real_form(e):
            e = sympy.expand_complex(e)
            if e.has(sympy.re, sympy.im):
                return e
            s = simplify(e)
            return e if s.has(I) else s

        E_t = E_t.applyfunc(real_form)
        if E_t.has(sympy.CRootOf) or E_t.has(sympy.Integral):
            raise not_expr

        xs = [Symbol(f"x{k + 1}") for k in range(n)]
        rhs = A * Matrix(xs)
        equations = [(Symbol(f"x{k + 1}′"), rhs[k]) for k in range(n)]
        if x0 is None:
            consts = [Symbol(f"C{k + 1}") for k in range(n)]
            free = [c.name for c in consts]
            status = "infinite"
            vec = Matrix(consts)
        else:
            free = []
            status = "unique"
            vec = x0
            equations += [(Symbol(f"x{k + 1}(0)"), x0[k]) for k in range(n)]
        values = (E_t * vec).applyfunc(sympy.expand)
        return StructuredResult("solutions", {
            "equations": equations,
            "unknowns": xs,
            "status": status,
            "solutions": [([values[k] for k in range(n)], 1)],
            "free": free,
            "general": None,
            "fundamental": E_t,
        })

    def _scan_equals_commas(self):
        """「=」「,」の置き場所を調べる。式全体の「=」の位置（無ければ None）を返す。"""
        tokens = self.tokens
        stack = []  # 各要素は [関数名（関数呼び出しでなければ None）, 今の引数の「=」の数]
        top_equals = []
        multi = False
        not_allowed = False

        def account(frame):
            nonlocal multi, not_allowed
            if frame[1] >= 2:
                multi = True
            elif frame[1] == 1 and frame[0] not in _EQUATION_FUNCS:
                not_allowed = True

        for idx, token in enumerate(tokens):
            typ = token.get("type")
            content = str(token.get("content", ""))
            if typ in _FUNC_TYPES and content.endswith("("):
                stack.append([content[:-1], 0])
            elif typ == "paren" and content == "(":
                stack.append([self._call_name_before(idx), 0])
            elif typ == "paren" and content == ")":
                if stack:
                    account(stack.pop())
            elif typ == "equals":
                if stack:
                    stack[-1][1] += 1
                else:
                    top_equals.append(idx)
            elif typ == "comma":
                if not stack or stack[-1][0] is None:
                    raise CalcInputError(
                        "「,」は関数の引数の区切りにだけ使えます", code="COMMA_OUTSIDE_CALL"
                    )
                if stack[-1][0] not in _MULTI_ARG_FUNCS:
                    raise CalcInputError("引数の数が違います", code="ARGUMENT_COUNT")
                account(stack[-1])
                stack[-1][1] = 0
        for frame in stack:
            account(frame)
        if len(top_equals) >= 2 or multi:
            raise CalcInputError("「=」は 1 つの式に 1 個までです", code="EQUATION_MULTIPLE_EQUALS")
        if not_allowed:
            raise CalcInputError("ここには方程式を書けません", code="EQUATION_NOT_ALLOWED")
        return top_equals[0] if top_equals else None

    def _call_name_before(self, idx):
        """idx の「(」が関数呼び出しの括弧なら関数名、そうでなければ None。"""
        if idx == 0:
            return None
        prev = self.tokens[idx - 1]
        content = str(prev.get("content", ""))
        if prev.get("type") in _FUNC_TYPES and not content.endswith("("):
            return content
        return None

    def _rewrite_equations(self, tokens):
        """solve の引数の「左辺 = 右辺」を __eq(左辺, 右辺) に書き換えたトークン列を返す。"""
        out = []
        stack = []  # [方程式を受け取る関数か, 今の引数の始まり, 「=」の位置]
        original = self.tokens
        self.tokens = tokens
        try:
            names = {i: self._call_name_before(i) for i, t in enumerate(tokens)
                     if t.get("type") == "paren" and t.get("content") == "("}
        finally:
            self.tokens = original

        def close_arg(frame):
            if frame[2] is not None:
                out.insert(frame[1], {"type": "analysis-func", "content": "__eq("})
                out.append({"type": "paren", "content": ")"})

        for idx, token in enumerate(tokens):
            typ = token.get("type")
            content = str(token.get("content", ""))
            if typ in _FUNC_TYPES and content.endswith("("):
                out.append(token)
                stack.append([content[:-1] in _EQUATION_FUNCS, len(out), None])
            elif typ == "paren" and content == "(":
                out.append(token)
                stack.append([names.get(idx) in _EQUATION_FUNCS, len(out), None])
            elif typ == "paren" and content == ")":
                if stack:
                    frame = stack.pop()
                    if frame[0]:
                        close_arg(frame)
                out.append(token)
            elif typ == "equals" and stack and stack[-1][0] and stack[-1][2] is None:
                stack[-1][2] = len(out)
                out.append({"type": "comma", "content": ","})
            elif typ == "comma" and stack and stack[-1][0]:
                close_arg(stack[-1])
                out.append(token)
                stack[-1][1] = len(out)
                stack[-1][2] = None
            else:
                out.append(token)
        return out

    def _eval_value(self):
        """self.tokens を 1 つの式として評価し、整形前の値を返す。"""
        expr = self.tokens_to_expr()
        self.check_syntax(expr)
        self._reject_unknown_expr_names(expr)
        env = self.build_env()
        self._check_equation_columns()
        self._diag_ctx = (expr, env)
        run_env = dict(env)
        run_env["__add"] = lambda a, b: _addsub(a, b, False)
        run_env["__sub"] = lambda a, b: _addsub(a, b, True)
        # Python eval を避け、SymPy の式パーサのみで評価する
        try:
            return parse_expr(
                _rewrite_addsub(expr),
                local_dict=run_env,
                global_dict=_SAFE_PARSE_GLOBALS,
                transformations=_SAFE_PARSE_TRANSFORMATIONS,
            )
        except NameError as e:
            raise CalcInputError(
                "許可されていない識別子または関数が含まれています",
                code="UNSUPPORTED_IDENTIFIER"
            ) from e

    @staticmethod
    def _as_number_if_1x1(value):
        if isinstance(value, MatrixBase) and value.shape == (1, 1):
            return value[0, 0]
        return value

    def _check_equation(self, left_tokens, right_tokens):
        if not left_tokens or not right_tokens:
            raise CalcInputError("括弧や式の構文が正しくありません", code="INVALID_EXPRESSION_SYNTAX")
        all_tokens = self.tokens
        try:
            self.tokens = left_tokens
            lv = self._eval_value()
            self.tokens = right_tokens
            rv = self._eval_value()
        finally:
            self.tokens = all_tokens
        for v in (lv, rv):
            if not isinstance(v, (MatrixBase, int, float, complex, Expr)):
                raise CalcInputError("この式は検算できません", code="EQUATION_NOT_COMPARABLE")
        if self._contains_non_finite(lv) or self._contains_non_finite(rv):
            raise CalcInputError("0で割ることはできません", code="DIVISION_BY_ZERO")
        has_symbol = any(t.get("type") == "symbol" for t in left_tokens + right_tokens)
        for v in (lv, rv):
            if getattr(v, "free_symbols", None):
                has_symbol = True
        if has_symbol:
            raise CalcInputError(
                "独立変数を含む方程式は solve で解いてください", code="EQUATION_HAS_VARIABLES"
            )
        lv, rv = self._as_number_if_1x1(lv), self._as_number_if_1x1(rv)
        return {"type": "check", "holds": self._holds(lv, rv)}

    @staticmethod
    def _zero_state(diff_value):
        z = simplify(diff_value)
        if z == 0:
            return True
        state = z.is_zero
        if state is None:
            try:
                state = z.equals(0)
            except Exception:
                state = None
        return state

    def _holds(self, lv, rv):
        l_mat, r_mat = isinstance(lv, MatrixBase), isinstance(rv, MatrixBase)
        if l_mat != r_mat:
            return False
        if l_mat:
            if lv.shape != rv.shape:
                return False
            states = [self._zero_state(a - b) for a, b in zip(lv, rv)]
            if any(s is False for s in states):
                return False
            if all(s is True for s in states):
                return True
            return None
        return self._zero_state(sympy.sympify(lv) - sympy.sympify(rv))

    def evaluate(self):
        try:
            eq_index = self._scan_equals_commas()
            if eq_index is not None:
                return self._check_equation(self.tokens[:eq_index], self.tokens[eq_index + 1:])
            evaluated = self._eval_value()
            result = self._process_result(evaluated)
            return result
        except NonInvertibleMatrixError:
            return {"type": "error", "code": "NON_INVERTIBLE", "message": "逆行列は存在しません（行列式が0です）"}
        except ZeroDivisionError:
            return {"type": "error", "code": "DIVISION_BY_ZERO", "message": "0で割ることはできません"}
        except CalcInputError as e:
            return {
                "type": "error",
                "code": e.code,
                "message": str(e),
                **e.details
            }
        except Exception as e:
            # NonSquareMatrixError / ShapeError は ValueError の子クラスなので、先に型名で判定する
            names = {c.__name__ for c in type(e).__mro__}
            is_ns = bool(names & {"NonSquareMatrixError", "DMNonSquareMatrixError"})
            is_shape = bool(names & {"ShapeError", "DMShapeError"})
            if is_ns or is_shape:
                detail = self._diagnose_shape()
                if detail is not None:
                    return {
                        "type": "error",
                        "code": detail.code,
                        "message": str(detail),
                        **detail.details,
                    }
            if is_ns:
                return {"type": "error", "code": "NON_SQUARE_MATRIX", "message": "この演算は正方行列でのみ実行できます"}
            if is_shape:
                return {"type": "error", "code": "MATRIX_SHAPE_ERROR", "message": "行列サイズが一致しないため計算できません"}
            if isinstance(e, ValueError):
                return {"type": "error", "code": "CALC_VALUE_ERROR", "message": "入力値に問題があります"}
            return {"type": "error", "code": "CALC_UNKNOWN_ERROR", "message": "計算中にエラーが発生しました"}

    def _diagnose_shape(self):
        """失敗した式の中から、形が合わない演算（+ - * ** ）を探して詳しいエラーを作る。"""
        ctx = getattr(self, "_diag_ctx", None)
        if ctx is None:
            return None
        expr, env = ctx

        def value_of(node):
            try:
                return parse_expr(
                    ast.unparse(node),
                    local_dict=env,
                    global_dict=_SAFE_PARSE_GLOBALS,
                    transformations=_SAFE_PARSE_TRANSFORMATIONS,
                )
            except Exception:
                return None

        def post_order(node):
            for child in ast.iter_child_nodes(node):
                yield from post_order(child)
            yield node

        try:
            tree = ast.parse(expr, mode="eval")
            for node in post_order(tree):
                if not isinstance(node, ast.BinOp):
                    continue
                if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Pow)):
                    continue
                left = value_of(node.left)
                if not isinstance(left, MatrixBase):
                    continue
                if isinstance(node.op, ast.Pow):
                    if left.rows != left.cols:
                        return _non_square_error(left)
                    continue
                right = value_of(node.right)
                if not isinstance(right, MatrixBase):
                    continue
                if isinstance(node.op, ast.Mult):
                    if left.cols != right.rows:
                        return _shape_error(left, right, _MUL_RULE)
                elif left.shape != right.shape:
                    return _shape_error(left, right, _ADD_RULE)
        except Exception:
            return None
        return None

    # トークンから式文字列に変換。symbol の位置には検証済みの名前だけを出す。
    def tokens_to_expr(self):
        original = self.tokens
        self.tokens = self._rewrite_equations(original)
        try:
            if any(self._is_vector_binop(token) for token in self.tokens):
                rendered = self._render_vector_expr()
            else:
                rendered = self._join_token_parts()
        finally:
            self.tokens = original
        return rendered.translate(_OP_NORMALIZE)

    def _is_vector_binop(self, token):
        return token.get("type") == "binary-op" and token.get("content") in _VECTOR_BINOPS

    def _join_token_parts(self):
        parts = []
        for token in self.tokens:
            parts.append(self._token_atom(token))
        return " ".join(parts)

    def _token_atom(self, token):
        if token.get("type") == "matrix":
            return f"__M{token['matrixId']}"
        if token.get("type") == "symbol":
            return self._declared_symbol_token_name(token)
        if token.get("type") == "scalar":
            return self._scalar_atom(token)
        return str(token.get("content", ""))

    def _scalar_atom(self, token):
        content = token.get("content", "")
        if not isinstance(content, str):
            content = str(content)
        normalized = content.translate(_OP_NORMALIZE)
        self._parse_matrix_cell(normalized)
        return f"({self._rewrite_functions(normalized)})"

    def _render_vector_expr(self):
        node, index = self._parse_prec(0, 0)
        if index != len(self.tokens):
            raise CalcInputError(
                "括弧や式の構文が正しくありません",
                code="INVALID_EXPRESSION_SYNTAX",
            )
        return self._emit_expr(node)

    def _parse_prec(self, index, min_prec):
        node, index = self._parse_prefix(index)
        while index < len(self.tokens):
            op = self._infix_op(self.tokens[index])
            if op is None:
                break
            prec, assoc = _INFIX_PREC[op]
            if prec < min_prec:
                break
            next_min = prec + 1 if assoc == "L" else prec
            right, index = self._parse_prec(index + 1, next_min)
            node = ("bin", op, node, right)
        return node, index

    def _parse_prefix(self, index):
        if index >= len(self.tokens):
            raise CalcInputError(
                "括弧や式の構文が正しくありません",
                code="INVALID_EXPRESSION_SYNTAX",
            )
        token = self.tokens[index]
        typ = token.get("type")
        content = str(token.get("content", ""))
        if typ == "paren":
            if content != "(":
                raise CalcInputError(
                    "括弧や式の構文が正しくありません",
                    code="INVALID_EXPRESSION_SYNTAX",
                )
            node, index = self._parse_prec(index + 1, 0)
            return node, self._expect_close(index)
        if typ == "binary-op" and content in {"+", "-"}:
            node, index = self._parse_prec(index + 1, 3)
            return ("unary", content, node), index
        if typ == "binary-op":
            raise CalcInputError(
                "括弧や式の構文が正しくありません",
                code="INVALID_EXPRESSION_SYNTAX",
            )
        if typ in {"operation-func", "analysis-func"}:
            return self._parse_call(index, content)
        return ("atom", self._token_atom(token)), index + 1

    def _parse_call(self, index, content):
        glued_open = content.endswith("(")
        name = content[:-1] if glued_open else content
        next_index = index + 1
        has_open = glued_open or (
            next_index < len(self.tokens) and self._is_open_paren(self.tokens[next_index])
        )
        if not has_open:
            return ("atom", content), index + 1
        if not glued_open:
            next_index += 1
        if next_index < len(self.tokens) and self._is_close_paren(self.tokens[next_index]):
            return ("call", name, None), next_index + 1
        args = []
        while True:
            arg, after = self._parse_prec(next_index, 0)
            args.append(arg)
            if after < len(self.tokens) and self.tokens[after].get("type") == "comma":
                next_index = after + 1
                continue
            break
        return ("call", name, args), self._expect_close(after)

    def _infix_op(self, token):
        if token.get("type") != "binary-op":
            return None
        content = str(token.get("content", ""))
        if content in _INFIX_PREC:
            return content
        return None

    def _expect_close(self, index):
        if index >= len(self.tokens) or not self._is_close_paren(self.tokens[index]):
            raise CalcInputError(
                "括弧や式の構文が正しくありません",
                code="INVALID_EXPRESSION_SYNTAX",
            )
        return index + 1

    def _is_open_paren(self, token):
        return token.get("type") == "paren" and token.get("content") == "("

    def _is_close_paren(self, token):
        return token.get("type") == "paren" and token.get("content") == ")"

    def _emit_expr(self, node):
        kind = node[0]
        if kind == "atom":
            return node[1]
        if kind == "unary":
            return f"{node[1]} {self._emit_expr(node[2])}"
        if kind == "call":
            if node[2] is None:
                return f"{node[1]}()"
            return f"{node[1]}({', '.join(self._emit_expr(a) for a in node[2])})"
        op, left, right = node[1], node[2], node[3]
        if op in _VECTOR_BINOPS:
            return f"{_VECTOR_BINOPS[op]}({self._emit_expr(left)}, {self._emit_expr(right)})"
        return f"{self._emit_expr(left)} {op} {self._emit_expr(right)}"

    def _declared_symbol_token_name(self, token):
        raw = token.get("name")
        if not isinstance(raw, str) or raw.strip() == "":
            raw = token.get("content", "")
        name = raw.strip() if isinstance(raw, str) else str(raw).strip()
        if name in self._functions:
            return f"__F_{name}({self._functions[name]})"
        if name not in self._symbol_objects:
            raise CalcInputError(
                f"未宣言の独立変数です: {name}",
                code="UNKNOWN_SYMBOL",
                name=name,
            )
        return name

    def _reject_unknown_expr_names(self, expr):
        known = set(self._base_env())
        known.update(f"__M{mid}" for mid in self.matrices)
        for token in self.tokens:
            if token.get("type") == "matrix" and token.get("matrixId"):
                known.add(f"__M{token['matrixId']}")
        self._reject_unknown_names(expr, known)

    def _reject_unknown_names(self, expr, known):
        tree = ast.parse(expr, mode="eval")
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id not in known:
                raise CalcInputError(
                    f"未宣言の独立変数です: {node.id}",
                    code="UNKNOWN_SYMBOL",
                    name=node.id,
                )

    # 許可構文チェック
    def check_syntax(self, expr):
        try:
            tree = ast.parse(expr, mode="eval")
            for node in ast.walk(tree):
                if not isinstance(node, ALLOWED_NODES):
                    raise CalcInputError(
                        f"許可されていない構文: {type(node).__name__}",
                        code="UNSUPPORTED_SYNTAX"
                    )
        except SyntaxError:
            raise CalcInputError("括弧や式の構文が正しくありません", code="INVALID_EXPRESSION_SYNTAX")

    def _base_env(self):
        env = {
            "Matrix": Matrix,
            "rref": lambda M: M.rref()[0],
            "det": lambda M: _sq(M).det(),
            "rank": lambda M: Integer(M.rank()),
            "solve": _solve_general,
            "dsolve": self._dsolve,
            "__eq": _make_equation,
            "lsq": _lsq_augmented,
            "gauss": _gauss,
            "roots": _roots_poly,
            "charpoly": _charpoly,
            "diag": _diagonalize,
            "null": _null_basis,
            "col": _col_basis,
            "inv": lambda M: _sq(M).inv(),
            "t": lambda M: M.T,
            "H": lambda M: M.H,
            "tr": lambda M: _sq(M).trace(),
            "eig": lambda M: (
                lambda eigvects: StructuredResult("eig", {
                    "eigenvalues": [simplify(ev) for ev, _, _ in eigvects],
                    "multiplicities": [mult for _, mult, _ in eigvects],
                    "eigenvectors": [
                        Matrix.hstack(*[vec.applyfunc(simplify) for vec in vecs])
                        for _, _, vecs in eigvects
                    ]
                })
            )(_sq(M).eigenvects()),
            "QR": _factor_dict("QR", lambda M: M.QRdecomposition(), ("Q", "R")),
            "jord": _factor_dict("jord", lambda M: _sq(M).jordan_form(), ("P", "J")),
            "norm": lambda M: M.norm(),
            "dot": _vector_dot,
            "cross": _vector_cross,
            "grad": self._grad,
            "div": self._div,
            "rot": self._rot,
            "laplacian": self._laplacian,
            "LU": _factor_dict("LU", lambda M: M.LUdecomposition()[:2], ("L", "U")),
            "SVD": _factor_dict(
                "SVD",
                lambda M: M.singular_value_decomposition(),
                ("U", "S", "V"),
            ),
            **{
                name: (
                    _unwrap_1x1(fn) if name == "abs"
                    else _matrix_function(name, fn) if name in _SCALAR_FUNC_NAMES
                    else fn
                )
                for name, fn in _SCALAR_MATH.items()
            },
        }
        env.update(self._symbol_objects)
        env.update(self._function_env())
        return env

    def _require_coordinates(self):
        missing = [name for name in _COORDINATES if name not in self._symbol_objects]
        if missing:
            raise CalcInputError(
                f"座標が宣言されていません: {', '.join(missing)}",
                code="COORDINATE_REQUIRED",
            )
        return tuple(self._symbol_objects[name] for name in _COORDINATES)

    def _require_scalar_field(self, value):
        self._require_coordinates()
        if isinstance(value, MatrixBase) or not isinstance(value, (Expr, int, float)):
            raise CalcInputError(_TYPE_MESSAGE, code="VECTOR_CALC_TYPE")
        return value

    def _require_vector_field(self, value):
        self._require_coordinates()
        if (
            not isinstance(value, MatrixBase)
            or int(value.rows) != 3
            or int(value.cols) != 1
        ):
            raise CalcInputError(_TYPE_MESSAGE, code="VECTOR_CALC_TYPE")
        return value

    def _grad(self, expr):
        x, y, z = self._require_coordinates()
        expr = self._require_scalar_field(expr)
        return Matrix([diff(expr, x), diff(expr, y), diff(expr, z)])

    def _div(self, expr):
        x, y, z = self._require_coordinates()
        field = self._require_vector_field(expr)
        return diff(field[0, 0], x) + diff(field[1, 0], y) + diff(field[2, 0], z)

    def _rot(self, expr):
        x, y, z = self._require_coordinates()
        field = self._require_vector_field(expr)
        fx, fy, fz = field[0, 0], field[1, 0], field[2, 0]
        return Matrix([
            diff(fz, y) - diff(fy, z),
            diff(fx, z) - diff(fz, x),
            diff(fy, x) - diff(fx, y),
        ])

    def _laplacian(self, expr):
        x, y, z = self._require_coordinates()
        expr = self._require_scalar_field(expr)
        return diff(expr, x, 2) + diff(expr, y, 2) + diff(expr, z, 2)

    # 計算環境構築
    def _check_equation_columns(self):
        """方程式の列（セルに「=」を含む行列）は solve の引数の n×1 でだけ使える。"""
        toks = self.tokens
        for idx, token in enumerate(toks):
            if token.get("type") != "matrix":
                continue
            info = self._eq_cells.get(str(token.get("matrixId")))
            if info is None:
                continue
            ok = info[2][1] == 1
            if ok:
                prev = toks[idx - 1] if idx > 0 else {}
                nxt = toks[idx + 1] if idx + 1 < len(toks) else {}
                prev_content = str(prev.get("content", ""))
                prev_ok = (prev.get("type") in _FUNC_TYPES and prev_content.endswith("(")
                           and prev_content[:-1] in _EQUATION_FUNCS) \
                    or prev.get("type") == "comma" \
                    or (prev.get("type") == "paren" and prev_content == "("
                        and idx > 1 and self._call_name_before(idx - 1) in _EQUATION_FUNCS)
                next_ok = nxt.get("type") == "comma" or (
                    nxt.get("type") == "paren" and nxt.get("content") == ")")
                ok = prev_ok and next_ok
            if not ok:
                raise CalcInputError(
                    "ここには方程式を書けません",
                    code="EQUATION_NOT_ALLOWED",
                    matrixId=token.get("matrixId"),
                    row=info[0],
                    col=info[1],
                )

    def build_env(self):
        env = self._base_env()
        self._eq_cells = {}

        for mid, data in self.matrices.items():
            if not isinstance(data, dict) or "values" not in data:
                raise CalcInputError(f"行列 {mid} の形式が不正です", code="INVALID_MATRIX_FORMAT", matrixId=mid)
            values = data["values"]
            if not isinstance(values, list) or not values:
                raise CalcInputError(
                    f"行列 {mid} のサイズが不正です（空行/列があります）",
                    code="INVALID_MATRIX_SIZE",
                    matrixId=mid
                )
            if not all(isinstance(row, list) and row for row in values):
                raise CalcInputError(
                    f"行列 {mid} のサイズが不正です（空行/列があります）",
                    code="INVALID_MATRIX_SIZE",
                    matrixId=mid
                )
            col_count = len(values[0])
            if any(len(row) != col_count for row in values):
                raise CalcInputError(
                    f"行列 {mid} のサイズが不正です（行ごとの列数が一致しません）",
                    code="INVALID_MATRIX_SIZE",
                    matrixId=mid
                )
            try:
                # 行列値も parse_expr を使い、評価経路を統一して安全化する
                parsed_rows = []
                for row_index, row in enumerate(values, start=1):
                    parsed_row = []
                    for col_index, value in enumerate(row, start=1):
                        try:
                            cell = self._parse_matrix_cell(value, allow_equals=True)
                            if isinstance(cell, _EQ) and str(mid) not in self._eq_cells:
                                self._eq_cells[str(mid)] =(row_index, col_index, (len(values), col_count))
                            parsed_row.append(cell)
                        except CalcInputError as e:
                            if e.code == "EQUATION_MULTIPLE_EQUALS":
                                raise CalcInputError(
                                    str(e),
                                    code=e.code,
                                    matrixId=mid,
                                    row=row_index,
                                    col=col_index,
                                ) from e
                            if e.code == "PRIME_NOT_FUNCTION":
                                raise CalcInputError(
                                    str(e),
                                    code=e.code,
                                    matrixId=mid,
                                    row=row_index,
                                    col=col_index,
                                ) from e
                            if e.code == "UNKNOWN_SYMBOL":
                                raise CalcInputError(
                                    str(e),
                                    code="UNKNOWN_SYMBOL",
                                    matrixId=mid,
                                    row=row_index,
                                    col=col_index,
                                    name=e.details.get("name"),
                                ) from e
                            raise CalcInputError(
                                f"行列 {mid} の {row_index}行{col_index}列に不正な値があります",
                                code="INVALID_MATRIX_CELL",
                                matrixId=mid,
                                row=row_index,
                                col=col_index
                            ) from e
                        except Exception as e:
                            raise CalcInputError(
                                f"行列 {mid} の {row_index}行{col_index}列に不正な値があります",
                                code="INVALID_MATRIX_CELL",
                                matrixId=mid,
                                row=row_index,
                                col=col_index
                            ) from e
                    parsed_rows.append(parsed_row)
                env[f"__M{mid}"] = Matrix(parsed_rows)
            except Exception as e:
                if isinstance(e, CalcInputError):
                    raise
                raise CalcInputError(
                    f"行列 {mid} に不正な値があります",
                    code="INVALID_MATRIX_VALUE",
                    matrixId=mid
                ) from e
        return env

    def _parse_matrix_cell(self, value, allow_equals=False):
        if not isinstance(value, str):
            value = str(value)
        normalized = value.translate(_OP_NORMALIZE)
        if allow_equals and "=" in normalized:
            parts = normalized.split("=")
            if len(parts) > 2:
                raise CalcInputError("「=」は 1 つの式に 1 個までです", code="EQUATION_MULTIPLE_EQUALS")
            return _EQ(self._parse_matrix_cell(parts[0].strip()), self._parse_matrix_cell(parts[1].strip()))
        normalized = self._rewrite_functions(normalized.strip())
        self.check_syntax(normalized)
        cell_env = dict(_SCALAR_MATH)
        cell_env.update(self._symbol_objects)
        cell_env.update(self._function_env())
        self._reject_unknown_names(normalized, set(cell_env))
        return parse_expr(
            normalized,
            local_dict=cell_env,
            global_dict=_SAFE_PARSE_GLOBALS,
            transformations=_SAFE_PARSE_TRANSFORMATIONS,
        )

    # 虚数単位のノードだけを i にする。変数 I の表示は I のまま残す。
    def _to_user_str(self, x):
        simplified = simplify(x)
        if isinstance(simplified, Expr):
            simplified = simplified.xreplace({I: Symbol("i")})
        return str(simplified)

    def _matrix_to_user_str(self, mat):
        data = mat.tolist()
        return [[self._to_user_str(c) for c in row] for row in data]

    def _latex_of(self, expr):
        return self._latex_printer.doprint(simplify(expr))

    def _matrix_parts(self, mat):
        return self._matrix_to_user_str(mat), self._latex_of(mat)

    def _component_payload(self, result_type, items):
        values = {}
        latex = {}
        for key, matrix in items:
            text, rendered = self._matrix_parts(matrix)
            values[key] = text
            latex[f"{key}Latex"] = rendered
        return {"type": result_type, **values, **latex}

    def _build_eigenvector_basis_matrix(self, eigenvector_blocks):
        """eig() の結果から n x n の基底行列 P を構成する。"""
        if not isinstance(eigenvector_blocks, list) or not eigenvector_blocks:
            raise CalcInputError("固有ベクトルの形式が不正です", code="INVALID_EIGENVECTOR_FORMAT")

        columns = []
        row_count = None
        for block in eigenvector_blocks:
            if not isinstance(block, MatrixBase):
                raise CalcInputError("固有ベクトルの形式が不正です", code="INVALID_EIGENVECTOR_FORMAT")
            if row_count is None:
                row_count = int(block.rows)
            elif int(block.rows) != row_count:
                raise CalcInputError("固有ベクトルの次元が一致しません", code="INVALID_EIGENVECTOR_DIMENSION")

            if int(block.cols) > 0:
                columns.append(block[:, 0])

        if row_count is None or row_count <= 0:
            raise CalcInputError("固有ベクトルの形式が不正です", code="INVALID_EIGENVECTOR_FORMAT")

        if not columns:
            raise CalcInputError("固有ベクトルが取得できませんでした", code="EIGENVECTOR_NOT_FOUND")

        basis_matrix = Matrix.hstack(*columns)
        if int(basis_matrix.cols) != row_count:
            raise CalcInputError(
                "固有ベクトルが不足しているため正方行列 P を構成できません",
                code="EIGENVECTOR_BASIS_INCOMPLETE",
            )
        return basis_matrix

    def _is_non_finite_atom(self, value):
        if isinstance(value, Expr):
            # SymPy は 0除算などを例外ではなく zoo/oo/nan として返すことがある
            return bool(value.has(zoo) or value.has(oo) or value.has(nan))
        return False

    def _contains_non_finite(self, value):
        if isinstance(value, MatrixBase):
            return any(self._is_non_finite_atom(cell) for cell in value)
        if isinstance(value, StructuredResult):
            return self._contains_non_finite(value.parts)
        if isinstance(value, dict):
            return any(self._contains_non_finite(v) for v in value.values())
        if isinstance(value, (list, tuple)):
            return any(self._contains_non_finite(v) for v in value)
        return self._is_non_finite_atom(value)

    def _solve_payload(self, elem):
        status = elem["status"]
        if status == "unique":
            x_values, x_latex = self._matrix_parts(elem["x"])
            return {"type": "solve", "status": "unique", "x": x_values, "xLatex": x_latex}
        if status == "none":
            return {"type": "solve", "status": "none"}
        p_values, p_latex = self._matrix_parts(elem["particular"])
        basis = [self._matrix_parts(v) for v in elem["basis"]]
        return {
            "type": "solve",
            "status": "infinite",
            "particular": p_values,
            "particularLatex": p_latex,
            "basis": [b[0] for b in basis],
            "basisLatex": [b[1] for b in basis],
            "freeCount": len(basis),
        }

    def _plain_str(self, e):
        if isinstance(e, Expr):
            e = e.xreplace({I: Symbol("i")})
        return str(e)

    def _solutions_payload(self, p):
        general = p.get("general")
        if general is not None:
            part_v, part_l = self._matrix_parts(general["particular"])
            basis = [self._matrix_parts(v) for v in general["basis"]]
            general = {
                "particular": part_v,
                "particularLatex": part_l,
                "basis": [b[0] for b in basis],
                "basisLatex": [b[1] for b in basis],
            }
        doprint = self._latex_printer.doprint
        extra = {}
        if p.get("fundamental") is not None:
            f_values, f_latex = self._matrix_parts(p["fundamental"])
            extra = {"fundamental": f_values, "fundamentalLatex": f_latex}
        return {
            **extra,
            "type": "solutions",
            "equations": [f"{self._plain_str(l)} = {self._plain_str(r)}" for l, r in p["equations"]],
            "equationsLatex": [f"{doprint(l)} = {doprint(r)}" for l, r in p["equations"]],
            "unknowns": [u.name for u in p["unknowns"]],
            "unknownsLatex": [doprint(u) for u in p["unknowns"]],
            "status": p["status"],
            "solutions": [
                {
                    "values": [self._to_user_str(v) for v in vals],
                    "latex": [self._latex_of(v) for v in vals],
                    "multiplicity": int(m),
                }
                for vals, m in p["solutions"]
            ],
            "free": list(p["free"]),
            "general": general,
        }

    def _lsq_payload(self, elem):
        out = self._solve_payload(elem)
        out["type"] = "lsq"
        n_values, n_latex = self._matrix_parts(elem["normal"])
        out["normal"] = n_values
        out["normalLatex"] = n_latex
        out["residual"] = self._to_user_str(elem["residual"])
        out["residualLatex"] = self._latex_of(elem["residual"])
        return out

    def _roots_payload(self, elem):
        poly = elem["poly"]
        return {
            "type": "roots",
            "variable": str(elem["variable"]),
            "poly": str(poly),
            "polyLatex": self._latex_printer.doprint(poly),
            "degree": int(elem["degree"]),
            "roots": [
                {"value": self._to_user_str(v), "latex": self._latex_of(v), "multiplicity": int(m)}
                for v, m in elem["roots"]
            ],
        }

    def _gauss_op_latex(self, op):
        i = op["i"]
        if op["kind"] == "swap":
            return f"R_{{{i}}} \\leftrightarrow R_{{{op['j']}}}"
        c = op["c"]
        neg = isinstance(c, Expr) and c.could_extract_minus_sign()
        mag = -c if neg else c
        coef = "" if simplify(mag - 1) == 0 else self._latex_of(mag)
        if op["kind"] == "scale":
            return f"R_{{{i}}} \\to {'-' if neg else ''}{coef}R_{{{i}}}"
        sign = "-" if neg else "+"
        return f"R_{{{i}}} \\to R_{{{i}}} {sign} {coef}R_{{{op['j']}}}"

    def _gauss_payload(self, elem):
        s_values, s_latex = self._matrix_parts(elem["start"])
        steps = []
        for st in elem["steps"]:
            op = dict(st["op"])
            op_latex = self._gauss_op_latex(op)
            if "c" in op:
                op["c"] = self._to_user_str(op["c"])
            m_values, m_latex = self._matrix_parts(st["matrix"])
            steps.append({"op": op, "opLatex": op_latex, "matrix": m_values, "matrixLatex": m_latex})
        return {
            "type": "gauss",
            "start": s_values,
            "startLatex": s_latex,
            "steps": steps,
            "rank": int(elem["rank"]),
        }

    # 結果を typeごとに整理
    def _process_result(self, elem):
        return self.format_result(elem)

    def format_result(self, elem):
        if self._contains_non_finite(elem):
            raise CalcInputError("0で割ることはできません", code="DIVISION_BY_ZERO")

        # 単一行列
        if isinstance(elem, MatrixBase):
            values, latex = self._matrix_parts(elem)
            return {
                "type": "matrix",
                "values": values,
                "latex": latex,
            }

        # 種類名つきの結果（分解・solve・基底）
        elif isinstance(elem, StructuredResult):
            formatter = RESULT_KINDS.get(elem.kind)
            if formatter is None:
                raise ValueError(f"未知の結果の種類: {elem.kind}")
            return formatter(self, elem.parts)

        # 種類を持たない dict は推測しない
        elif isinstance(elem, dict):
            raise ValueError("結果の種類が不明です（StructuredResult を返してください）")

        # スカラー
        elif isinstance(elem, (int, float, complex, str, Symbol, Expr)):
            return {
                "type": "scalar",
                "value": self._to_user_str(elem),
                "latex": self._latex_of(elem),
            }

        # 想定外はエラー
        else:
            raise ValueError(f"予期しない計算結果の型: {type(elem).__name__}")
