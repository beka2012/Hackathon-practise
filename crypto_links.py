"""Optional offline matching of synthetic bank and crypto CSVs, independent of risk scoring."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import io
import re

BANK_FIELDS = ("transaction_id", "timestamp", "sender_account", "receiver_account", "amount")
CRYPTO_FIELDS = ("crypto_transaction_id", "timestamp", "sender_wallet", "receiver_wallet", "amount_kzt")
WINDOW_SECONDS = 15 * 60
AMOUNT_RATE = Decimal("0.01")
AMOUNT_CAP = Decimal("1000")
MAX_ROWS = 5000
MAX_PAIRS = 10000
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}")
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}")


def parse_csv(text, fields):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("CSV пуст.")
    if len(text.encode("utf-8")) > 3_000_000:
        raise ValueError("CSV превышает 3 МБ.")
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), strict=True)
    ids, rows = set(), []
    try:
        header = reader.fieldnames or []
        if len(set(header)) != len(header):
            raise ValueError("Повторяющиеся названия столбцов.")
        missing = set(fields) - set(header)
        if missing:
            raise ValueError("Нет столбцов: " + ", ".join(sorted(missing)))
        for row in reader:
            n = reader.line_num
            if len(rows) >= MAX_ROWS:
                raise ValueError(f"Не более {MAX_ROWS} операций в одном CSV.")
            if None in row or any(row[k] is None for k in header):
                raise ValueError(f"Строка {n}: неверное число полей.")
            record = {k: row[k].strip() for k in fields}
            if any(not v for v in record.values()):
                raise ValueError(f"Строка {n}: обязательное поле пустое.")
            tid, stamp, sender, receiver, amount = (record[k] for k in fields)
            if not all(ID_PATTERN.fullmatch(v) for v in (tid, sender, receiver)):
                raise ValueError(f"Строка {n}: ID должны содержать 1–80 латинских букв, цифр или . _ : - и начинаться с буквы/цифры.")
            if tid in ids:
                raise ValueError(f"Строка {n}: дубликат ID {tid}.")
            if not DATE_PATTERN.fullmatch(stamp):
                raise ValueError(f"Строка {n}: дата YYYY-MM-DD HH:MM:SS без часового пояса.")
            try:
                dt = datetime.strptime(stamp.replace("T", " "), "%Y-%m-%d %H:%M:%S")
                # Decimal keeps exact tenge/tiyn, not binary floating-point rounding.
                if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", amount):
                    raise ValueError()
                value = Decimal(amount)
                if (not value.is_finite() or value <= 0 or value > Decimal("1e15")
                        or value != value.quantize(Decimal("0.01"))):
                    raise ValueError()
            except (ValueError, InvalidOperation, OverflowError):
                raise ValueError(f"Строка {n}: неверная дата или сумма (положительные ₸, до 2 знаков).") from None
            ids.add(tid)
            rows.append({"id": tid, "timestamp": dt.isoformat(sep=" "), "sender": sender,
                         "receiver": receiver, "amount_kzt": format(value, ".2f"),
                         "_dt": dt, "_amount": value})
    except csv.Error as exc:
        raise ValueError(f"Неверный CSV около строки {reader.line_num}: {exc}") from None
    if not rows:
        raise ValueError("CSV содержит только заголовок, нет операций.")
    return sorted(rows, key=lambda r: (r["_dt"], r["id"]))


def public(row):
    return {k: v for k, v in row.items() if not k.startswith("_")}


def match(bank_csv, crypto_csv):
    try:
        bank = parse_csv(bank_csv, BANK_FIELDS)
    except ValueError as exc:
        raise ValueError("Банковский CSV: " + str(exc)) from None
    try:
        crypto = parse_csv(crypto_csv, CRYPTO_FIELDS)
    except ValueError as exc:
        raise ValueError("Крипто CSV: " + str(exc)) from None
    times = [r["_dt"] for r in crypto]
    reverse = defaultdict(list)
    groups, pairs = [], 0
    window = timedelta(seconds=WINDOW_SECONDS)
    # Index by time. Inclusive, symmetric thresholds; no ownership inference.
    for b in bank:
        low = datetime.min if b["_dt"] - datetime.min < window else b["_dt"] - window
        high = datetime.max if datetime.max - b["_dt"] < window else b["_dt"] + window
        limit = min(b["_amount"] * AMOUNT_RATE, AMOUNT_CAP)
        candidates = []
        for c in crypto[bisect_left(times, low):bisect_right(times, high)]:
            delta = c["_amount"] - b["_amount"]
            if abs(delta) > limit:
                continue
            seconds = int((c["_dt"] - b["_dt"]).total_seconds())
            pairs += 1
            if pairs > MAX_PAIRS:
                raise ValueError(f"Более {MAX_PAIRS} возможных пар. Уменьшите исходный набор; результаты не обрезались.")
            reverse[c["id"]].append(b["id"])
            candidates.append({"crypto": public(c), "delta_amount_kzt": format(delta, ".2f"),
                               "delta_seconds": seconds})
        candidates.sort(key=lambda c: (abs(c["delta_seconds"]), abs(Decimal(c["delta_amount_kzt"])), c["crypto"]["id"]))
        groups.append({"bank": public(b), "candidates": candidates})
    counts = Counter()
    for g in groups:
        candidates = g["candidates"]
        for c in candidates:
            c["bank_candidate_ids"] = reverse[c["crypto"]["id"]]
            c["bank_candidate_count"] = len(c["bank_candidate_ids"])
        g["status"] = ("none" if not candidates else
                       "unique" if len(candidates) == 1 and candidates[0]["bank_candidate_count"] == 1
                       else "ambiguous")
        counts[g["status"]] += 1
    unmatched = [public(c) for c in crypto if not reverse[c["id"]]]
    return {"summary": {"bank": len(bank), "crypto": len(crypto), "unique": counts["unique"],
                        "ambiguous": counts["ambiguous"], "none": counts["none"],
                        "unmatched_crypto": len(unmatched), "pairs": pairs},
            "groups": groups, "unmatched_crypto": unmatched}
