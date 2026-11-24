"""Generate formal Markdown & LaTeX evaluation tables for Chapter 6.2 of the Thesis.

Reads run metrics from results/ directory and aggregates across random seeds.
"""

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics


def format_mean_sd(values, decimals=2):
    if not values:
        return "N/A"
    mean_val = statistics.mean(values)
    if len(values) > 1:
        sd_val = statistics.stdev(values)
        return f"{mean_val:.{decimals}f} ± {sd_val:.{decimals}f}"
    return f"{mean_val:.{decimals}f}"


def build_tables(results_dir: Path, output_file: Path = None):
    results_dir = Path(results_dir)
    runs_by_method = {}

    # Scan for metrics.json in subfolders
    for metrics_file in sorted(results_dir.glob("**/metrics.json")):
        try:
            data = json.loads(metrics_file.read_text(encoding="utf-8"))
            method = data.get("method")
            if not method:
                continue
            runs_by_method.setdefault(method, []).append(data)
        except Exception:
            continue

    if not runs_by_method:
        print(f"No valid metrics.json found in {results_dir}")
        return

    method_display_names = {
        "persistence": "Persistence (No-learning Baseline)",
        "local": "Local GRU (Client-isolated)",
        "centralized": "Centralized GRU (Upper Bound)",
        "fedavg": "FedAvg (McMahan et al., 2017)",
        "fedprox": "FedProx (Li et al., 2020)",
        "scaffold": "SCAFFOLD (Karimireddy et al., 2020)",
        "ditto": "Ditto Personalized (Li et al., 2021)",
        "adaptive": "Adaptive Aggregation (Trọng - Proposed)",
    }

    # Reference baseline MAE for relative improvement
    persistence_runs = runs_by_method.get("persistence", [])
    base_mae = statistics.mean([r["macro_mae_kmh"] for r in persistence_runs]) if persistence_runs else None

    lines = []
    lines.append("# BẢNG TỔNG HỢP KẾT QUẢ THỰC NGHIỆM ĐỐI SÁNH (CHƯƠNG 6.2)")
    lines.append(f"> **Thời điểm xuất**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    lines.append(f"> **Tập dữ liệu**: TomTom Spatio-temporal Snapshot (82 nodes, 14 days, 15-min intervals)")
    lines.append("")
    lines.append("## 1. Bảng Đánh Giá Hiệu Năng Dự Báo & Độ Công Bằng")
    lines.append("")
    lines.append("| Phương pháp | Seeds | Macro-MAE (km/h) | Micro-MAE (km/h) | RMSE (km/h) | Worst-10% Decile MAE | Cải thiện so với Persistence |")
    lines.append("|:---|:---:|:---:|:---:|:---:|:---:|:---:|")

    latex_rows = []

    for method, runs in sorted(runs_by_method.items(), key=lambda x: statistics.mean([r["macro_mae_kmh"] for r in x[1]])):
        display = method_display_names.get(method, method.capitalize())
        num_seeds = len(runs)
        macro_maes = [r["macro_mae_kmh"] for r in runs]
        micro_maes = [r.get("micro_mae_kmh", r["macro_mae_kmh"]) for r in runs]
        rmses = [r.get("rmse_kmh", 0.0) for r in runs]
        worst_deciles = [r.get("worst_decile_mae_kmh", r.get("worst_node_mae_kmh", 0.0)) for r in runs]

        mean_macro = statistics.mean(macro_maes)
        impr_str = f"{(base_mae - mean_macro) / base_mae * 100:.1f}%" if base_mae else "—"

        macro_str = format_mean_sd(macro_maes)
        micro_str = format_mean_sd(micro_maes)
        rmse_str = format_mean_sd(rmses)
        worst_str = format_mean_sd(worst_deciles)

        lines.append(f"| **{display}** | {num_seeds} | {macro_str} | {micro_str} | {rmse_str} | {worst_str} | **{impr_str}** |")
        latex_rows.append(f"{display} & {num_seeds} & {macro_str} & {rmse_str} & {worst_str} & {impr_str} \\\\")

    lines.append("")
    lines.append("## 2. Mã Nguồn Bảng LaTeX để Chèn Vào Báo Cáo Luận Văn")
    lines.append("```latex")
    lines.append("\\begin{table}[htbp]")
    lines.append("\\centering")
    lines.append("\\caption{Bảng so sánh hiệu năng các phương pháp trên tập dữ liệu kiểm thử (82 nodes, 3 seeds)}")
    lines.append("\\label{tab:fl_traffic_comparison}")
    lines.append("\\begin{tabular}{lccccc}")
    lines.append("\\hline")
    lines.append("\\textbf{Phương pháp} & \\textbf{Seeds} & \\textbf{Macro-MAE (km/h)} & \\textbf{RMSE (km/h)} & \\textbf{Worst-10\\% MAE} & \\textbf{Cải thiện} \\\\")
    lines.append("\\hline")
    for row in latex_rows:
        lines.append(row)
    lines.append("\\hline")
    lines.append("\\end{tabular}")
    lines.append("\\end{table}")
    lines.append("```")

    content = "\n".join(lines) + "\n"
    if output_file:
        output_file = Path(output_file)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_text(content, encoding="utf-8")
        print(f"Exported evaluation tables to {output_file}")
    else:
        print(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate thesis tables")
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--output", type=Path, default=Path("results/reports/thesis_table_c62.md"))
    args = parser.parse_args()
    build_tables(args.results_dir, args.output)
