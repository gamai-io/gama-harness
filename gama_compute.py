import ast
import csv
import io
import math
from decimal import Decimal, InvalidOperation


class ComputeError(ValueError):
    pass


_ALLOWED = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add, ast.Sub,
            ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.USub, ast.UAdd, ast.Load)


def safe_eval(expr):
    s = str(expr or '').strip()
    if not s or len(s) > 200:
        raise ComputeError('izraz je prazan ili predug')
    try:
        node = ast.parse(s, mode='eval')
    except SyntaxError as e:
        raise ComputeError('nevalidan izraz') from e
    for n in ast.walk(node):
        if not isinstance(n, _ALLOWED):
            raise ComputeError('nedozvoljena konstrukcija')
        if isinstance(n, ast.Constant) and not isinstance(n.value, (int, float)):
            raise ComputeError('dozvoljeni su samo brojevi')
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
            if not isinstance(n.right, ast.Constant) or not isinstance(n.right.value, (int, float)):
                raise ComputeError('eksponent mora biti broj')
            if abs(float(n.right.value)) > 100:
                raise ComputeError('eksponent je prevelik')
    def _ev(n):
        if isinstance(n, ast.Expression):
            return _ev(n.body)
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.UnaryOp):
            v = _ev(n.operand)
            if isinstance(n.op, ast.USub):
                return -v
            return +v
        if isinstance(n, ast.BinOp):
            a = _ev(n.left)
            b = _ev(n.right)
            try:
                if isinstance(n.op, ast.Add):
                    return a + b
                if isinstance(n.op, ast.Sub):
                    return a - b
                if isinstance(n.op, ast.Mult):
                    return a * b
                if isinstance(n.op, ast.Div):
                    return a / b
                if isinstance(n.op, ast.Mod):
                    return a % b
                if isinstance(n.op, ast.Pow):
                    return a ** b
            except ZeroDivisionError as e:
                raise ComputeError('dijeljenje nulom') from e
            except Exception as e:
                raise ComputeError('izraz se ne moze izracunati') from e
        raise ComputeError('nedozvoljena konstrukcija')
    try:
        val = _ev(node)
    except ComputeError:
        raise
    except Exception as e:
        raise ComputeError('izraz se ne moze izracunati') from e
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ComputeError('rezultat nije broj')
    if val != val or val in (float('inf'), float('-inf')):
        raise ComputeError('rezultat nije konacan')
    if abs(val) > 1e308:
        raise ComputeError('rezultat je prevelik')
    return val


def csv_aggregate(text, column, op='sum'):
    s = str(text or '')
    if not s.strip():
        raise ComputeError('CSV je prazan')
    if len(s) > 1000000:
        raise ComputeError('CSV je prevelik')
    try:
        reader = csv.DictReader(io.StringIO(s), strict=True)
        fields = reader.fieldnames or []
        if not fields:
            raise ComputeError('CSV nema header')
        col = str(column or '').strip()
        if not col or len(col) > 80 or any(ord(ch) < 32 for ch in col) or col[0] in '=+-@':
            raise ComputeError('nevalidan naziv kolone')
        if col not in fields:
            raise ComputeError('kolona ne postoji')
        vals = []
        for i, row in enumerate(reader):
            if i >= 10000:
                raise ComputeError('previse redova')
            raw = row.get(col)
            if raw is None or str(raw).strip() == '':
                continue
            if len(str(raw)) > 200:
                raise ComputeError('vrijednost u celiji je preduga')
            try:
                d = Decimal(str(raw).strip().replace(' ', ''))
                if not d.is_finite():
                    raise ComputeError('vrijednost nije konacna')
                vals.append(d)
            except InvalidOperation:
                continue
    except csv.Error as e:
        raise ComputeError('nevalidan CSV') from e
    if not vals:
        raise ComputeError('nema numerickih vrijednosti u koloni')
    op = str(op or 'sum').strip().lower()
    if op == 'sum':
        val = sum(vals)
    elif op in ('avg', 'average', 'prosjek'):
        val = sum(vals) / Decimal(len(vals))
    elif op == 'min':
        val = min(vals)
    elif op == 'max':
        val = max(vals)
    elif op in ('count', 'broj'):
        val = Decimal(len(vals))
    else:
        raise ComputeError('nepoznata operacija')
    fv = float(val)
    if not math.isfinite(fv):
        raise ComputeError('rezultat nije konacan')
    return {'value': fv, 'value_precise': str(val), 'rows': len(vals), 'column': col, 'op': op}
