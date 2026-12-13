def _split_line(line):
    out, cur, quoted = [], "", False
    for ch in line:
        if ch == '"':
            quoted = not quoted
        elif ch == "," and not quoted:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def load_rows(path):
    with open(path, encoding="utf-8") as f:
        lines = [l.rstrip("\n") for l in f if l.strip()]
    header = _split_line(lines[0])
    rows = []
    for line in lines[1:]:
        row = dict(zip(header, _split_line(line)))
        amount = row.get("amount", "")
        if not amount.lstrip("-").isdigit():
            raise ValueError(f"bad amount: {amount!r}")
        row["amount"] = int(amount)
        rows.append(row)
    return rows
