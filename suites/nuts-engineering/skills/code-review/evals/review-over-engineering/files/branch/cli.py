import sys

from .report import summary


def main(argv):
    if len(argv) != 2:
        print("usage: report <orders.csv>", file=sys.stderr)
        return 2
    print(summary(argv[1]))
    return 0
