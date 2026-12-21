"""Per-frame minimum over repeated route B host runs, summarised per 10 s chunk (600 frames).

Every run of the host does the same work frame for frame (checked: draws, vertices and import calls are
identical), so the fastest of N runs for each frame is that frame's cost with the least interference from
other programs on the machine.

    python tools/host_timing.py build/host/busy16a.json build/host/busy16b.json ...
"""
import json, statistics, sys


def main(paths):
    runs = [json.load(open(p, encoding="utf-8")) for p in paths]
    rows = [r["rows"] for r in runs]
    n = min(len(r) for r in rows)
    same = all(tuple(rows[0][i][4:7]) == tuple(r[i][4:7]) for r in rows[1:] for i in range(n))
    frame = [min(r[i][1] + r[i][3] for r in rows) for i in range(n)]       # render + swap, fastest run
    host = [min(r[i][2] for r in rows) for i in range(n)]
    draws = [rows[0][i][4] for i in range(n)]
    print(f"{len(runs)} runs, {n} frames, identical work in every run: {same}")
    out = []
    for c in range(0, n, 600):
        f = sorted(frame[c:c + 600]); h = sorted(host[c:c + 600])
        row = dict(chunk=c // 600, median=statistics.median(f), p99=f[int(len(f) * .99) - 1], max=f[-1],
                   over_16_7=sum(x > 16.667 for x in f), host_median=statistics.median(h), draws_max=max(draws[c:c + 600]))
        out.append(row)
        print("chunk {chunk}: median {median:.2f} ms, p99 {p99:.2f}, max {max:.2f}, over 16.7 ms {over_16_7}, "
              "host {host_median:.2f} ms, draws max {draws_max}".format(**row))
    return out


if __name__ == "__main__":
    main(sys.argv[1:])
