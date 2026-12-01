"""Number formatting shared by captions and on-screen text (standard library only)."""


def indian(n):
    """Indian digit grouping: 106725 -> '1,06,725'."""
    s = str(int(n))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head] + parts + [tail]) if head else ",".join(parts + [tail])


def trim(x, places=2):
    """5.040 -> '5.04', 5.10 -> '5.1', 5.0 -> '5'."""
    return f"{x:.{places}f}".rstrip("0").rstrip(".")
