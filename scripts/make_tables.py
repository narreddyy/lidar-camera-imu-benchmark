#!/usr/bin/env python3
"""Makes the paper's result tables (CSV + LaTeX + Markdown) from the evaluation output.

Run on the LAPTOP after evaluate_all.py:
    source ~/evo_env/bin/activate
    python3 "/media/nishwanth/One Touch/RATdata/scripts/make_tables.py"

Reads  results/results_summary.csv and results/results_runs.csv
Writes results/tables/:
  table_m3dgr.*, table_ntu_viral.*   per sequence: length, ATE +- std, ATE %, RPE +- std for every algorithm
  table_summary.*                    per algorithm and dataset: runs and sequences succeeded, mean ATE, ATE %, RPE
  (.csv for spreadsheets, .tex for the paper (needs \\usepackage{booktabs}), .md for docs)
The lowest ATE of each sequence is bold. Runs started late (<seq>_start<N>s) are left out of the main tables
and listed as supplementary under the dataset table.
"""
import csv
import os
import re
import statistics
import sys

DATA = os.environ.get("RAT_DATA", "/media/nishwanth/One Touch/RATdata")  # set RAT_DATA to use another folder
RESULTS = os.path.join(DATA, "results")
OUT = os.path.join(RESULTS, "tables")
ALGS = ["fastlivo2", "gf2", "srlivo"]
ALG_NAME = {"fastlivo2": "FAST-LIVO2", "gf2": "Ground-Fusion++", "srlivo": "SR-LIVO"}
DS_NAME = {"m3dgr": "M3DGR", "ntu_viral": "NTU VIRAL"}
SEQ_ORDER = {"m3dgr": ["Dynamic01", "Dynamic02", "Occlusion01", "Occlusion02", "Varying-illu01", "Varying-illu02",
                       "Dark03", "Dark04"]}
# short failure reasons for the table notes (full reasons are in results_summary.csv)
SHORT_REASON = [
    (r"IMU initialisation failed", "IMU initialisation needs 3 s of standing still; the robot moves after about 0.6 s"),
    (r"not suitable: its LIO cuts lidar frames", "its LiDAR odometry needs a camera faster than the LiDAR "
                                                 "(both 10 Hz on NTU VIRAL); diverged by 1.9-15.9 km"),
]


def read(name):
    path = os.path.join(RESULTS, name)
    if not os.path.isfile(path):
        sys.exit(f"{path} not found. Run evaluate_all.py first.")
    with open(path) as f:
        return list(csv.DictReader(f))


def parse(v):
    """'0.055 +- 0.002' -> (0.055, 0.002); '0.142' -> (0.142, None); 'FAILED' / '' -> None"""
    m = re.match(r"\s*([0-9.]+)(?:\s*\+-\s*([0-9.]+))?", v or "")
    return (float(m.group(1)), float(m.group(2)) if m.group(2) else None) if m else None


def short_reason(text):
    for pat, short in SHORT_REASON:
        if re.search(pat, text or ""):
            return short
    return (text or "failed").split(";")[0][:90]


def start_info(seq):
    """'Dynamic01_start5s' -> ('5', 'Dynamic01')"""
    m = re.search(r"^(.*)_start(\d+)s$", seq)
    return (m.group(2), m.group(1)) if m else ("0", seq)


def pm(v, tex=False):
    if v is None:
        return ""
    mean, std = v
    if std is None:
        return f"{mean:.3f}"
    return f"{mean:.3f} $\\pm$ {std:.3f}" if tex else f"{mean:.3f} ± {std:.3f}"


def dataset_table(ds, summary):
    rows = [s for s in summary if s["dataset"] == ds]
    seqs = sorted({s["sequence"] for s in rows if "_start" not in s["sequence"]},
                  key=lambda q: (SEQ_ORDER.get(ds, []).index(q) if q in SEQ_ORDER.get(ds, []) else 99, q))
    algs = [a for a in ALGS if any(s["algorithm"] == a for s in rows)]
    get = {(s["algorithm"], s["sequence"]): s for s in rows}
    failed_all = [a for a in algs if all(parse(get[(a, q)]["ate_rmse_m"]) is None for q in seqs if (a, q) in get)]
    notes = {a: short_reason(next(get[(a, q)]["failure_reasons"] for q in seqs if (a, q) in get)) for a in failed_all}
    mark = {a: "abc"[i] for i, a in enumerate(failed_all)}

    table = []  # one dict per sequence (+ mean row)
    for q in seqs:
        length = max(float(get[(a, q)]["trajectory_length_m"]) for a in algs if (a, q) in get)  # whole path
        r = {"seq": q, "len": length, "cells": {}}
        for a in algs:
            s = get.get((a, q))
            ate = parse(s["ate_rmse_m"]) if s else None
            r["cells"][a] = None if ate is None else {
                "ate": ate, "pct": 100 * ate[0] / length, "rpe": parse(s["rpe_rmse_1m_m"]), "runs": s["successful_runs"]}
        ok = {a: c["ate"][0] for a, c in r["cells"].items() if c}
        r["best"] = min(ok, key=ok.get) if ok else None
        table.append(r)
    mean = {"seq": "Mean", "len": statistics.mean(r["len"] for r in table), "cells": {}}
    for a in algs:
        cs = [r["cells"][a] for r in table if r["cells"][a]]
        mean["cells"][a] = None if not cs else {
            "ate": (statistics.mean(c["ate"][0] for c in cs), None), "pct": statistics.mean(c["pct"] for c in cs),
            "rpe": (statistics.mean(c["rpe"][0] for c in cs), None), "runs": ""}
    okm = {a: c["ate"][0] for a, c in mean["cells"].items() if c}
    mean["best"] = min(okm, key=okm.get) if okm else None
    # only the benchmark algorithms; tuned variants and diagnosis runs (srlivo_exp_*) have their own table / none
    supp = [s for s in rows if "_start" in s["sequence"] and parse(s["ate_rmse_m"]) and s["algorithm"] in ALGS]
    return algs, table, mean, failed_all, notes, mark, supp


def write_dataset(ds, summary):
    algs, table, mean, failed_all, notes, mark, supp = dataset_table(ds, summary)
    base = os.path.join(OUT, f"table_{ds}")
    # CSV: flat, one column per value
    with open(base + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sequence", "length_m"] + [f"{a}_{k}" for a in algs for k in ("ate_m", "ate_std_m", "ate_percent",
                                                                                     "rpe_m", "rpe_std_m", "runs")])
        for r in table + [mean]:
            line = [r["seq"], f"{r['len']:.1f}"]
            for a in algs:
                c = r["cells"][a]
                line += (["failed", "", "", "", "", ""] if c is None else
                         [f"{c['ate'][0]:.3f}", "" if c["ate"][1] is None else f"{c['ate'][1]:.3f}", f"{c['pct']:.3f}",
                          f"{c['rpe'][0]:.3f}", "" if c["rpe"][1] is None else f"{c['rpe'][1]:.3f}", c["runs"]])
            w.writerow(line)

    # Markdown
    md = [f"**{DS_NAME[ds]}**: ATE and RPE (m, mean ± std over runs), ATE % = ATE / path length × 100. "
          "Bold = lowest ATE.", ""]
    head = ["Sequence", "Length (m)"] + [f"{ALG_NAME[a]} {k}" for a in algs if a not in failed_all
                                         for k in ("ATE", "ATE %", "RPE")] + [ALG_NAME[a] for a in failed_all]
    md += ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    for r in table + [mean]:
        cells = [f"**{r['seq']}**" if r["seq"] == "Mean" else r["seq"], f"{r['len']:.1f}"]
        for a in algs:
            if a in failed_all:
                continue
            c = r["cells"][a]
            if c is None:
                cells += ["failed", "", ""]
            else:
                ate = pm(c["ate"])
                cells += [f"**{ate}**" if r["best"] == a else ate, f"{c['pct']:.3f}", pm(c["rpe"])]
        cells += [f"failed ({mark[a]})" for a in failed_all]
        md.append("| " + " | ".join(cells) + " |")
    md.append("")
    md += [f"({mark[a]}) {ALG_NAME[a]}: {notes[a]}." for a in failed_all]
    md += [f"Supplementary: {ALG_NAME[s['algorithm']]} started "
           f"{start_info(s['sequence'])[0]} s into {start_info(s['sequence'])[1]} "
           f"({s['trajectory_length_m']} m): ATE {pm(parse(s['ate_rmse_m']))} m "
           f"({s['ate_percent_of_length']} %), RPE {pm(parse(s['rpe_rmse_1m_m']))} m." for s in supp]
    open(base + ".md", "w").write("\n".join(md) + "\n")

    # LaTeX
    work = [a for a in algs if a not in failed_all]
    colspec = "lr" + "rrr" * len(work) + "c" * len(failed_all)
    t = ["\\begin{table*}[t]", "\\centering", "\\small", "\\setlength{\\tabcolsep}{4pt}",
         f"\\caption{{{DS_NAME[ds]}: ATE and RPE in metres (mean $\\pm$ std over runs); ATE\\,\\% = ATE / path "
         f"length $\\times$ 100. Bold: lowest ATE per sequence.}}", f"\\label{{tab:{ds}}}",
         f"\\begin{{tabular}}{{{colspec}}}", "\\toprule"]
    top = ["", ""] + [f"\\multicolumn{{3}}{{c}}{{{ALG_NAME[a]}}}" for a in work] + \
          [f"{ALG_NAME[a]}" for a in failed_all]
    t.append(" & ".join(top) + " \\\\")
    t.append(" ".join(f"\\cmidrule(lr){{{3 + 3 * i}-{5 + 3 * i}}}" for i in range(len(work))))
    t.append(" & ".join(["Sequence", "Length (m)"] + ["ATE", "ATE\\,\\%", "RPE"] * len(work) + [""] * len(failed_all))
             + " \\\\")
    t.append("\\midrule")
    for r in table + [mean]:
        if r["seq"] == "Mean":
            t.append("\\midrule")
        cells = [r["seq"].replace("_", "\\_"), f"{r['len']:.1f}"]
        for a in work:
            c = r["cells"][a]
            if c is None:
                cells += ["\\multicolumn{3}{c}{failed}"]
                continue
            ate = pm(c["ate"], tex=True)
            cells += [f"\\textbf{{{ate}}}" if r["best"] == a else ate, f"{c['pct']:.3f}", pm(c["rpe"], tex=True)]
        for a in failed_all:
            cells.append(f"failed$^{{{mark[a]}}}$" if r is table[0] else "")
        t.append(" & ".join(cells) + " \\\\")
    t += ["\\bottomrule", "\\end{tabular}"]
    foot = [f"$^{{{mark[a]}}}$\\,{ALG_NAME[a]}: {notes[a]}." for a in failed_all]
    foot += [f"Supplementary: {ALG_NAME[s['algorithm']]} started "
             f"{start_info(s['sequence'])[0]}\\,s into "
             f"{start_info(s['sequence'])[1]}: ATE {pm(parse(s['ate_rmse_m']), tex=True)}\\,m "
             f"({s['ate_percent_of_length']}\\,\\%)." for s in supp]
    if foot:
        t.append("\\\\[2pt]\\parbox{\\textwidth}{\\footnotesize " + " ".join(foot) + "}")
    t.append("\\end{table*}")
    open(base + ".tex", "w").write("\n".join(t) + "\n")
    print("\n".join(md))
    print(f"  -> tables/table_{ds}.csv / .tex / .md\n")


def write_summary(summary, runs):
    seq_len = {}  # whole path per sequence = longest length any algorithm reports
    for s in summary:
        k = (s["dataset"], s["sequence"])
        seq_len[k] = max(seq_len.get(k, 0.0), float(s["trajectory_length_m"] or 0))
    rows = []
    for ds in ("m3dgr", "ntu_viral"):
        for a in ALGS:
            ss = [s for s in summary if s["dataset"] == ds and s["algorithm"] == a and "_start" not in s["sequence"]]
            rr = [r for r in runs if r["dataset"] == ds and r["algorithm"] == a and "_start" not in r["sequence"]]
            if not ss:
                continue
            ok = [s for s in ss if parse(s["ate_rmse_m"])]
            n_ok_runs = sum(r["status"] == "SUCCESS" for r in rr)
            row = {"dataset": DS_NAME[ds], "algorithm": ALG_NAME[a], "runs_ok": f"{n_ok_runs}/{len(rr)}",
                   "sequences_ok": f"{len(ok)}/{len(ss)}", "ate_m": "", "ate_percent": "", "rpe_m": "",
                   "total_length_m": f"{sum(seq_len[(ds, s['sequence'])] for s in ss):.0f}",
                   "note": "" if ok else short_reason(ss[0]["failure_reasons"])}
            if ok:
                row["ate_m"] = f"{statistics.mean(parse(s['ate_rmse_m'])[0] for s in ok):.3f}"
                row["ate_percent"] = f"{statistics.mean(100 * parse(s['ate_rmse_m'])[0] / float(s['trajectory_length_m']) for s in ok):.3f}"
                row["rpe_m"] = f"{statistics.mean(parse(s['rpe_rmse_1m_m'])[0] for s in ok):.3f}"
            rows.append(row)
    base = os.path.join(OUT, "table_summary")
    with open(base + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    head = ["Dataset", "Algorithm", "Runs succeeded", "Sequences succeeded", "Total path (m)", "Mean ATE (m)",
            "Mean ATE %", "Mean RPE (m)", "Note"]
    md = ["**Summary** (means over sequences that succeeded)", "", "| " + " | ".join(head) + " |",
          "|" + " --- |" * len(head)]
    for r in rows:
        md.append("| " + " | ".join([r["dataset"], r["algorithm"], r["runs_ok"], r["sequences_ok"],
                                     r["total_length_m"], r["ate_m"] or "failed", r["ate_percent"] or "-",
                                     r["rpe_m"] or "-", r["note"]]) + " |")
    open(base + ".md", "w").write("\n".join(md) + "\n")
    t = ["\\begin{table}[t]", "\\centering", "\\small",
         "\\caption{Summary per algorithm and dataset. ATE, ATE\\,\\% and RPE are means over the sequences that "
         "succeeded.}", "\\label{tab:summary}", "\\begin{tabular}{llrrrrr}", "\\toprule",
         "Dataset & Algorithm & Runs & Seq. & ATE (m) & ATE\\,\\% & RPE (m) \\\\", "\\midrule"]
    last = None
    for r in rows:
        if last and r["dataset"] != last:
            t.append("\\midrule")
        ds = r["dataset"] if r["dataset"] != last else ""
        last = r["dataset"]
        vals = [r["ate_m"], r["ate_percent"], r["rpe_m"]] if r["ate_m"] else ["\\multicolumn{3}{c}{failed}"]
        t.append(" & ".join([ds, r["algorithm"], r["runs_ok"], r["sequences_ok"]] + vals) + " \\\\")
    t += ["\\bottomrule", "\\end{tabular}", "\\end{table}"]
    open(base + ".tex", "w").write("\n".join(t) + "\n")
    print("\n".join(md))
    print("  -> tables/table_summary.csv / .tex / .md")


# ---------------------------------------------------------------- tuned variants (tuning/README.md)
TUNED = [("m3dgr", "srlivo_tuned", "srlivo", "init_time 0.5 s, retry fix, crash guard"),
         ("ntu_viral", "gf2_tuned", "gf2", "img_skip 0")]


def tuned_reason(text):
    m = re.search(r"ATE RMSE ([0-9.]+) m", text or "")
    if m:
        return f"diverged ({float(m.group(1)) / 1000:.1f} km)"
    return short_reason(text)


def write_tuned(summary, runs):
    """Default vs tuned, per sequence, for the two combinations that fail with the defaults."""
    rows = []
    for ds, tuned, base, change in TUNED:
        seqs = sorted({s["sequence"] for s in summary if s["dataset"] == ds and s["algorithm"] == tuned
                       and "_start" not in s["sequence"]})
        if not seqs:
            continue
        for seq in seqs:
            t = next(s for s in summary if s["algorithm"] == tuned and s["sequence"] == seq)
            d = next((s for s in summary if s["algorithm"] == base and s["sequence"] == seq), None)
            ate = parse(t["ate_rmse_m"])
            rows.append({"dataset": DS_NAME[ds], "algorithm": ALG_NAME[base], "change": change, "sequence": seq,
                         "length_m": t["trajectory_length_m"],
                         "default": "failed" if not d or not parse(d["ate_rmse_m"]) else f"{parse(d['ate_rmse_m'])[0]:.3f}",
                         "tuned_runs_ok": t["successful_runs"],
                         "tuned_ate_m": f"{ate[0]:.3f}" if ate else "",
                         "tuned_ate_percent": f"{100 * ate[0] / float(t['trajectory_length_m']):.2f}" if ate else "",
                         "tuned_rpe_m": f"{parse(t['rpe_rmse_1m_m'])[0]:.3f}" if ate else "",
                         "note": "" if ate else tuned_reason(t["failure_reasons"])})
    if not rows:
        print("  no tuned results (results/<alg>_tuned/), table_tuned skipped")
        return
    base = os.path.join(OUT, "table_tuned")
    with open(base + ".csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    head = ["Sequence", "Length (m)", "Default ATE (m)", "Tuned runs", "Tuned ATE (m)", "Tuned ATE %",
            "Tuned RPE (m)", "Note"]
    md, tex = ["**Tuned variants of the two failed combinations** (tuning/README.md)"], []
    tex += ["\\begin{table}[t]", "\\centering", "\\small",
            "\\caption{Default and tuned results of the two combinations that fail with the authors' settings "
            "(tuning/README.md). Same protocol as the main results.}", "\\label{tab:tuned}",
            "\\begin{tabular}{lrrrrrrl}", "\\toprule",
            "Sequence & Length (m) & Default & Runs & ATE (m) & ATE\\,\\% & RPE (m) & Note \\\\"]
    for ds, tuned, b, change in TUNED:
        rr = [r for r in rows if r["dataset"] == DS_NAME[ds] and r["algorithm"] == ALG_NAME[b]]
        if not rr:
            continue
        ok = [r for r in rr if r["tuned_ate_m"]]
        mean = ([f"{statistics.mean(float(r[k]) for r in ok):.3f}" if k != "tuned_ate_percent" else
                 f"{statistics.mean(float(r[k]) for r in ok):.2f}" for k in ("tuned_ate_m", "tuned_ate_percent", "tuned_rpe_m")]
                if ok else ["-", "-", "-"])
        title = f"{ALG_NAME[b]} on {DS_NAME[ds]} ({change}): {len(ok)} of {len(rr)} sequences"
        md += ["", f"*{title}*", "", "| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
        md += ["| " + " | ".join([r["sequence"], r["length_m"], r["default"], r["tuned_runs_ok"],
                                  r["tuned_ate_m"] or "failed", r["tuned_ate_percent"] or "-",
                                  r["tuned_rpe_m"] or "-", r["note"]]) + " |" for r in rr]
        md.append("| **Mean (succeeded)** | | | | " + " | ".join(f"**{m}**" for m in mean) + " | |")
        tex += ["\\midrule", f"\\multicolumn{{8}}{{l}}{{\\textit{{{title}}}}} \\\\", "\\midrule"]
        tex += [" & ".join([r["sequence"].replace("_", "\\_"), r["length_m"], r["default"], r["tuned_runs_ok"],
                            r["tuned_ate_m"] or "--", r["tuned_ate_percent"] or "--", r["tuned_rpe_m"] or "--",
                            r["note"]]) + " \\\\" for r in rr]
        tex.append(" & ".join(["Mean", "", "", ""] + mean + [""]) + " \\\\")
    tex += ["\\bottomrule", "\\end{tabular}", "\\end{table}"]
    open(base + ".md", "w").write("\n".join(md) + "\n")
    open(base + ".tex", "w").write("\n".join(tex) + "\n")
    print("\n".join(md))
    print("  -> tables/table_tuned.csv / .tex / .md")


def main():
    summary, runs = read("results_summary.csv"), read("results_runs.csv")
    if "trajectory_length_m" not in summary[0]:
        sys.exit("results_summary.csv has no trajectory length. Run the new evaluate_all.py first.")
    os.makedirs(OUT, exist_ok=True)
    for ds in ("m3dgr", "ntu_viral"):
        if any(s["dataset"] == ds for s in summary):
            write_dataset(ds, summary)
    write_summary(summary, runs)
    write_tuned(summary, runs)
    print(f"\nAll tables in {OUT}")


if __name__ == "__main__":
    main()
