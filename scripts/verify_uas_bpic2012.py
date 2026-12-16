"""Verifikasi kunci jawaban UAS Penambangan Data (BPI Challenge 2012) - Anggota 5.

Skrip ini menghitung ulang SEMUA angka Soal A.1-A.7, B, dan C langsung dengan
PM4Py, terpisah dari GUI, supaya angka di aplikasi bisa dicocokkan.

Pemakaian (dari root repo, .venv aktif):
    python scripts/verify_uas_bpic2012.py "C:\\path\\BPI_Challenge_2012.xes.gz"
    python scripts/verify_uas_bpic2012.py LOG.xes.gz --out-dir hasil_verifikasi

Catatan teknis penting:
- pm4py.read_xes (2.7.23.13) MENGUBAH timestamp ke UTC. Soal A.6 meminta zona
  waktu ASLI, sehingga timestamp asli dibaca langsung dari teks XML XES.
- AMOUNT_REQ di BPIC2012 adalah atribut TRACE bertipe string -> dikonversi ke float.
- BPIC2012_A.xes ditulis ke --out-dir (default: folder log asli) dan TIDAK ditimpa
  bila sudah ada, kecuali dengan --overwrite.
- Pemeriksaan soundness dijalankan di proses terpisah dengan batas waktu
  (--soundness-timeout, default 180 detik); bila lewat, statusnya N/A.
"""

from __future__ import annotations

import argparse
from datetime import datetime
import gzip
import multiprocessing as mp
from pathlib import Path
import sys
import time
from typing import Any
import warnings
import xml.etree.ElementTree as ET

warnings.filterwarnings("ignore")

import pm4py  # noqa: E402
from pm4py.objects.log.obj import EventLog, Trace  # noqa: E402

ACT = "concept:name"
TS = "time:timestamp"
LC = "lifecycle:transition"
REPORT: list[str] = []


# ---------------------------------------------------------------- utilitas
def say(line: str = "") -> None:
    print(line, flush=True)
    REPORT.append(line)


def stats(log: EventLog) -> dict[str, Any]:
    acts = {e[ACT] for t in log for e in t}
    variants = {tuple(e[ACT] for e in t) for t in log}
    return {
        "case": len(log),
        "event": sum(len(t) for t in log),
        "aktivitas_unik": len(acts),
        "variant": len(variants),
        "_acts": acts,
    }


def show_stats(label: str, log: EventLog) -> dict[str, Any]:
    s = stats(log)
    say(
        f"{label}: case={s['case']:,} | event={s['event']:,} | "
        f"aktivitas unik={s['aktivitas_unik']} | process variant={s['variant']:,}"
    )
    return s


def sublog(original: EventLog, traces: list[Trace]) -> EventLog:
    return EventLog(
        traces,
        attributes=dict(original.attributes),
        extensions=dict(original.extensions),
        omni_present=dict(original.omni_present),
        classifiers=dict(original.classifiers),
        properties=dict(original.properties),
    )


def copy_trace(trace: Trace, events: list | None = None) -> Trace:
    return Trace(list(trace) if events is None else events, attributes=dict(trace.attributes))


def case_id(trace: Trace) -> str:
    return str(trace.attributes.get(ACT))


def has_act(trace: Trace, activity: str) -> bool:
    return any(e[ACT] == activity for e in trace)


def pct(part: int, whole: int) -> str:
    return f"{100.0 * part / whole:.2f}%" if whole else "N/A (0 case)"


# ------------------------------------------- timestamp asli dari teks XML XES
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def read_original_timestamps(path: Path) -> dict[str, list[datetime]]:
    """case_id -> daftar timestamp event (urutan XES) dengan zona waktu ASLI."""
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    result: dict[str, list[datetime]] = {}
    with opener(path, "rb") as handle:
        trace_id: str | None = None
        stamps: list[datetime] = []
        depth_event = 0
        for event, elem in ET.iterparse(handle, events=("start", "end")):
            tag = _local(elem.tag)
            if event == "start":
                if tag == "trace":
                    trace_id, stamps = None, []
                elif tag == "event":
                    depth_event += 1
                continue
            if tag == "string" and depth_event == 0 and elem.get("key") == ACT:
                trace_id = elem.get("value")
            elif tag == "date" and depth_event == 1 and elem.get("key") == TS:
                stamps.append(datetime.fromisoformat(elem.get("value", "")))
            elif tag == "event":
                depth_event -= 1
            elif tag == "trace":
                if trace_id is not None:
                    result[str(trace_id)] = stamps
                elem.clear()
    return result


# ------------------------------------------------ soundness dengan batas waktu
def _soundness_worker(net, im, fm, queue) -> None:  # pragma: no cover - proses anak
    try:
        res = pm4py.check_soundness(net, im, fm)
        sound = res[0] if isinstance(res, tuple) else bool(res)
        queue.put(("Sound" if sound else "Not Sound", ""))
    except Exception as exc:  # noqa: BLE001
        queue.put(("N/A", f"{type(exc).__name__}: {exc}"))


def soundness(net, im, fm, timeout: float) -> tuple[str, str]:
    ctx = mp.get_context("spawn")
    queue = ctx.Queue()
    proc = ctx.Process(target=_soundness_worker, args=(net, im, fm, queue), daemon=True)
    proc.start()
    proc.join(timeout)
    if proc.is_alive():
        proc.terminate()
        proc.join(5)
        return "N/A", f"check_soundness melebihi {timeout:g} detik"
    return queue.get() if not queue.empty() else ("N/A", f"proses berhenti (exit {proc.exitcode})")


# ---------------------------------------------------------------- utama
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("xes", type=Path, help="BPI_Challenge_2012.xes atau .xes.gz")
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--soundness-timeout", type=float, default=180.0)
    args = parser.parse_args()

    src: Path = args.xes.resolve()
    out_dir: Path = (args.out_dir or src.parent).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_a1 = out_dir / "BPIC2012_A.xes"

    say(f"PM4Py {pm4py.__version__} | Python {sys.version.split()[0]}")
    say(f"Log asli: {src}")
    log = pm4py.read_xes(str(src), return_legacy_log_object=True)
    base = show_stats("LOG ASLI", log)

    # ---------- A.1 activity filtering (event berawalan A_) ----------
    say("\n=== A.1 Activity filtering: hanya aktivitas berawalan A_ ===")
    a1_traces = []
    for t in log:
        evs = [e for e in t if str(e[ACT]).startswith("A_")]
        if evs:
            a1_traces.append(copy_trace(t, evs))
    log_a1 = sublog(log, a1_traces)
    show_stats("Hasil A.1", log_a1)
    if out_a1.exists() and not args.overwrite:
        say(f"BPIC2012_A.xes sudah ada, TIDAK ditimpa: {out_a1}")
    else:
        pm4py.write_xes(log_a1, str(out_a1))
        say(f"Disimpan: {out_a1}")
    n_cancel = sum(1 for t in log_a1 if has_act(t, "A_CANCELLED"))
    n_cancel_ev = sum(1 for t in log_a1 for e in t if e[ACT] == "A_CANCELLED")
    say(f"JAWABAN A.1: pengajuan dibatalkan (case mengandung A_CANCELLED) = {n_cancel:,} "
        f"(jumlah event A_CANCELLED = {n_cancel_ev:,})")

    # ---------- A.2 lifecycle filtering COMPLETE ----------
    say("\n=== A.2 Lifecycle filtering: lifecycle:transition = COMPLETE ===")
    a2_traces = []
    for t in log:
        evs = [e for e in t if str(e.get(LC, "")).strip().upper() == "COMPLETE"]
        if evs:
            a2_traces.append(copy_trace(t, evs))
    log_a2 = sublog(log, a2_traces)
    s2 = show_stats("Hasil A.2", log_a2)
    gone = sorted(base["_acts"] - s2["_acts"])
    say(f"JAWABAN A.2: aktivitas yang tidak lagi muncul ({len(gone)}): {gone}")

    # ---------- A.3 case attribute AMOUNT_REQ 10000..20000 ----------
    say("\n=== A.3 Case attribute filtering: 10.000 <= AMOUNT_REQ <= 20.000 ===")
    a3_traces, skipped = [], 0
    for t in log:
        raw = t.attributes.get("AMOUNT_REQ")
        try:
            amount = float(str(raw).strip())
        except (TypeError, ValueError):
            skipped += 1
            continue
        if 10000.0 <= amount <= 20000.0:
            a3_traces.append(copy_trace(t))
    log_a3 = sublog(log, a3_traces)
    show_stats("Hasil A.3", log_a3)
    if skipped:
        say(f"(catatan: {skipped} case tanpa AMOUNT_REQ numerik dilewati)")
    n_appr = sum(1 for t in log_a3 if has_act(t, "A_APPROVED"))
    say(f"JAWABAN A.3: disetujui (A_APPROVED) = {n_appr:,} dari {len(log_a3):,} case = "
        f"{pct(n_appr, len(log_a3))}")

    # ---------- A.4 case mengandung A_APPROVED ----------
    say("\n=== A.4 Case activity filtering: case mengandung A_APPROVED (semua event) ===")
    log_a4 = sublog(log, [copy_trace(t) for t in log if has_act(t, "A_APPROVED")])
    show_stats("Hasil A.4", log_a4)
    no_acc = [case_id(t) for t in log_a4 if not has_act(t, "O_ACCEPTED")]
    say(f"JAWABAN A.4: case tanpa O_ACCEPTED = {len(no_acc)} -> case ID: {no_acc}")

    # ---------- A.5 start A_SUBMITTED & end A_DECLINED pada BPIC2012_A.xes ----------
    say("\n=== A.5 Start/end activity filtering pada BPIC2012_A.xes ===")
    log_a = pm4py.read_xes(str(out_a1), return_legacy_log_object=True)
    show_stats("BPIC2012_A.xes (dimuat ulang)", log_a)
    log_a5 = sublog(
        log_a,
        [copy_trace(t) for t in log_a
         if len(t) and t[0][ACT] == "A_SUBMITTED" and t[-1][ACT] == "A_DECLINED"],
    )
    show_stats("Hasil A.5", log_a5)
    n_pre = sum(1 for t in log_a5 if has_act(t, "A_PREACCEPTED"))
    say(f"JAWABAN A.5: case mengandung A_PREACCEPTED = {n_pre:,} dari {len(log_a5):,}")

    # ---------- A.6 time filtering, zona waktu ASLI ----------
    say("\n=== A.6 Time filtering: case dimulai November 2011 (zona waktu asli) ===")
    original_ts = read_original_timestamps(src)
    sample = next(iter(original_ts.values()), [])
    say(f"Contoh timestamp asli dari XML: {sample[0].isoformat() if sample else '-'}")
    a6_traces, after_nov, after_ids = [], 0, []
    for t in log:
        stamps = original_ts.get(case_id(t))
        if not stamps:
            continue
        first = stamps[0]
        if first.year == 2011 and first.month == 11:
            a6_traces.append(copy_trace(t))
            if any(s.year > 2011 or (s.year == 2011 and s.month == 12) for s in stamps):
                after_nov += 1
                after_ids.append(case_id(t))
    log_a6 = sublog(log, a6_traces)
    show_stats("Hasil A.6", log_a6)
    # pembanding jika (salah) memakai UTC dari pm4py
    utc_count = sum(1 for t in log if len(t) and t[0][TS].year == 2011 and t[0][TS].month == 11)
    say(f"(pembanding: dengan timestamp UTC pm4py ada {utc_count:,} case -> selisih "
        f"{utc_count - len(log_a6):+,})")
    say(f"JAWABAN A.6: case dengan event setelah November 2011 = {after_nov:,} dari "
        f"{len(log_a6):,} (contoh: {after_ids[:5]})")

    # ---------- A.7 top-5 variant ----------
    say("\n=== A.7 Variant filtering: 5 process variant tertinggi ===")
    log_a7 = pm4py.filter_variants_top_k(log, k=5)
    show_stats("Hasil A.7", log_a7)
    counts: dict[tuple, int] = {}
    for t in log_a7:
        key = tuple(e[ACT] for e in t)
        counts[key] = counts.get(key, 0) + 1
    for rank, (variant, n) in enumerate(sorted(counts.items(), key=lambda kv: -kv[1]), 1):
        say(f"  #{rank} ({n:,} case): {' -> '.join(variant)}")
    n_decl = sum(1 for t in log_a7 if has_act(t, "A_DECLINED"))
    say(f"JAWABAN A.7: ditolak (A_DECLINED) = {n_decl:,} dari {len(log_a7):,} = "
        f"{pct(n_decl, len(log_a7))}")

    # ---------- B & C pada BPIC2012_A.xes ----------
    say("\n=== B & C: discovery dan evaluasi pada BPIC2012_A.xes (parameter default PM4Py) ===")
    miners = [
        ("Alpha Miner", pm4py.discover_petri_net_alpha),
        ("Heuristics Miner", pm4py.discover_petri_net_heuristics),
        ("Inductive Miner", pm4py.discover_petri_net_inductive),
    ]
    table: dict[str, dict[str, str]] = {}
    for name, discover in miners:
        started = time.perf_counter()
        net, im, fm = discover(log_a)
        took = time.perf_counter() - started
        visible = sum(1 for tr in net.transitions if tr.label is not None)
        silent = len(net.transitions) - visible
        say(f"\n[{name}] discovery {took:.3f} s | place={len(net.places)} | "
            f"visible={visible} | silent={silent} | arc={len(net.arcs)}")
        status, note = soundness(net, im, fm, args.soundness_timeout)
        fit = pm4py.fitness_token_based_replay(log_a, net, im, fm)["log_fitness"]
        prec = pm4py.precision_token_based_replay(log_a, net, im, fm)
        gen = pm4py.generalization_tbr(log_a, net, im, fm)
        simp = pm4py.simplicity_petri_net(net, im, fm)
        table[name] = {
            "Soundness": status + (f" ({note})" if note else ""),
            "Fitness": f"{fit:.4f}",
            "Precision": f"{prec:.4f}",
            "Generalization": f"{gen:.4f}",
            "Simplicity": f"{simp:.4f}",
        }
        say(f"[{name}] " + " | ".join(f"{k}={v}" for k, v in table[name].items()))

    say("\nTABEL C")
    names = [m[0] for m in miners]
    say("| Parameter | " + " | ".join(names) + " |")
    say("|---|" + "---|" * len(names))
    for row in ("Soundness", "Fitness", "Precision", "Generalization", "Simplicity"):
        say(f"| {row} | " + " | ".join(table[n][row] for n in names) + " |")

    report = out_dir / "hasil_verifikasi_uas_bpic2012.txt"
    report.write_text("\n".join(REPORT), encoding="utf-8")
    print(f"\nLaporan disimpan: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
