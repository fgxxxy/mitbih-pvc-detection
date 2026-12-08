"""Generate the two English course-project PDFs from measured pipeline results."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.report_figures import build_figures  # noqa: E402

PDF_DIR = ROOT / "output" / "pdf"
INK = colors.HexColor("#172530")
ACCENTS = [
    colors.HexColor("#2e6860"),
    colors.HexColor("#955449"),
    colors.HexColor("#44647e"),
    colors.HexColor("#8b702f"),
]
RULE = colors.HexColor("#b7c0c2")


def styles():
    s = getSampleStyleSheet()
    s.add(ParagraphStyle(name="CoverTitleCustom", fontName="Helvetica-Bold", fontSize=22, leading=28, textColor=INK, spaceAfter=20))
    for i, accent in enumerate(ACCENTS):
        s.add(ParagraphStyle(name=f"SectionCustom{i}", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=accent, spaceBefore=14, spaceAfter=8, keepWithNext=1))
    s.add(ParagraphStyle(name="BodyCustom", fontName="Helvetica", fontSize=9.5, leading=14, textColor=INK, spaceAfter=8))
    s.add(ParagraphStyle(name="SmallCustom", fontName="Helvetica", fontSize=8, leading=11, textColor=INK, spaceAfter=6))
    s.add(ParagraphStyle(name="CaptionCustom", fontName="Helvetica", fontSize=8, leading=11, textColor=colors.HexColor("#526169"), spaceBefore=5, spaceAfter=10))
    s.add(ParagraphStyle(name="CodeCustom", fontName="Courier-Bold", fontSize=8, leading=12, textColor=INK, spaceAfter=5))
    s.add(ParagraphStyle(name="TableHeaderCustom", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=colors.black))
    s.add(ParagraphStyle(name="LabelCustom", fontName="Helvetica-Bold", fontSize=9.5, leading=14, textColor=INK, spaceAfter=4))
    return s


def p(text: str, style) -> Paragraph:
    return Paragraph(text, style)


def footer(canvas, doc):
    canvas.saveState()
    w, _ = A4
    canvas.setStrokeColor(RULE)
    canvas.line(20 * mm, 18 * mm, w - 20 * mm, 18 * mm)
    for i, accent in enumerate(ACCENTS):
        canvas.setStrokeColor(accent)
        canvas.setLineWidth(1.5)
        x = (20 + i * 11) * mm
        canvas.line(x, 18 * mm, x + 9 * mm, 18 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#596a70"))
    canvas.drawString(20 * mm, 13 * mm, "MIT-BIH ECG | Normal vs PVC")
    canvas.drawRightString(w - 20 * mm, 13 * mm, str(doc.page))
    canvas.restoreState()


def document(path: Path, story: list, title: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(path), pagesize=A4, rightMargin=20 * mm, leftMargin=20 * mm, topMargin=19 * mm, bottomMargin=24 * mm, title=title)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def heading(text: str, s) -> Paragraph:
    match = re.match(r"(\d+)\.", text)
    index = (int(match.group(1)) - 1) % len(ACCENTS) if match else (1 if text == "Abstract" else 2)
    return p(escape(text), s[f"SectionCustom{index}"])


def table(rows: list[list[str]], widths: list[int], s) -> Table:
    content = [
        [p(escape(str(cell)), s["TableHeaderCustom"] if i == 0 else s["SmallCustom"]) for cell in row]
        for i, row in enumerate(rows)
    ]
    t = Table(content, colWidths=widths, hAlign="LEFT", repeatRows=1)
    t.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 0.75, colors.black),
        ("LINEBELOW", (0, 0), (-1, 0), 1.3, colors.black),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def cover(title: str, course: str, name: str, student_id: str, repo_url: str, s) -> list:
    story = [Spacer(1, 37 * mm), p("HUAQIAO UNIVERSITY / BIOMEDICAL SIGNAL PROCESSING", s["LabelCustom"]), Spacer(1, 7 * mm), p(escape(title), s["CoverTitleCustom"]), Spacer(1, 17 * mm)]
    for label, value in [
        ("Course", course), ("Instructor", "Dr. DUAN Fang"), ("Student", name), ("Student ID", student_id),
        ("Date", date.today().strftime("%B %d, %Y")), ("Public GitHub repository", repo_url),
    ]:
        story.append(p(f"<b>{escape(label)}:</b> {escape(value)}", s["BodyCustom"]))
    story.extend([Spacer(1, 52 * mm), p("MIT-BIH Arrhythmia Database | PhysioNet version 1.0.0", s["SmallCustom"]), PageBreak()])
    return story


def pct(value: float) -> str:
    return f"{100 * value:.2f}%"


def figure(path: Path, max_width: float, max_height: float, caption: str, s) -> KeepTogether:
    image = Image(str(path))
    scale = min(max_width / image.imageWidth, max_height / image.imageHeight)
    image.drawWidth = image.imageWidth * scale
    image.drawHeight = image.imageHeight * scale
    return KeepTogether([image, p(caption, s["CaptionCustom"])])


def split_summary(results: dict) -> list[list[str]]:
    stats = {item["record"]: item for item in results["record_statistics"]}
    rows = [["Subset", "Records", "Analyzed N", "Analyzed V", "V share"]]
    for name in ("train", "validation", "test"):
        ids = results["split_records"][name]
        normal = sum(stats[record]["normal"] for record in ids)
        pvc = sum(stats[record]["pvc"] for record in ids)
        rows.append([name.title(), str(len(ids)), f"{normal:,}", f"{pvc:,}", pct(pvc / (normal + pvc))])
    return rows


def build_report(results: dict, course: str, name: str, student_id: str, repo_url: str, out: Path, figures: dict[str, Path]) -> None:
    s = styles()
    story = cover("Normal Beat and Premature Ventricular Contraction Classification from ECG", course, name, student_id, repo_url, s)
    test, val, det = results["test"], results["validation"], results["detection"]
    story += [
        heading("Abstract", s),
        p("This study tests whether a single-lead ECG signal can distinguish normal (N) beats from premature ventricular contractions (V) in unseen subjects. We analyze 44 non-paced records from the MIT-BIH Arrhythmia Database. Following band-pass filtering and automated R-peak detection, we extract waveform shape and RR-interval features. A class-weighted logistic regression model is trained on one group of subjects; a separate validation group selects the decision threshold; a held-out subject group provides the final estimate. The test set contains " + f"{test['n']:,} matched beats, including {test['pvc']:,} PVCs. PVC F1 is {pct(test['f1_pvc'])}, with precision {pct(test['precision_pvc'])} and recall {pct(test['recall_pvc'])}. These classification results are conditional on successful beat detection.", s["BodyCustom"]),
        heading("1. Research question and motivation", s),
        p("Research question: Can MLII ECG morphology and surrounding RR intervals distinguish PVC beats from normal beats in held-out MIT-BIH subjects? PVCs represent early ventricular activation and can differ from normal beats in QRS shape and timing. We use a narrow binary question so the label definition and evaluation remain explicit. This work is an offline signal-processing demonstration, not a clinical diagnostic system.", s["BodyCustom"]),
        heading("2. Dataset and acquisition", s),
        p("The public MIT-BIH Arrhythmia Database contains 48 approximately half-hour, two-lead ambulatory ECG recordings sampled at 360 Hz, with expert beat annotations [1, 2]. We exclude records 102, 104, 107, and 217 because paced beats are outside this binary study. The remaining 44 records are downloaded from PhysioNet through WFDB [3]. We use the MLII channel, including its non-first-channel position when applicable. Reference annotation symbols N and V define the two classes; other beat types are not used to train the binary classifier.", s["BodyCustom"]),
        p("To reduce subject leakage, records 201 and 202 are grouped because they come from the same individual. Group-based random splitting assigns entire subjects to train, validation, or test. The exact record lists and random seed are stored in results.json.", s["BodyCustom"]),
        table(split_summary(results), [33 * mm, 28 * mm, 36 * mm, 36 * mm, 37 * mm], s),
        p(f"Table 1. Counts are N/V beats that were detected, matched to annotations, and retained after complete-window extraction. The subject-level split contains {len(results['split_records']['train'])} training, {len(results['split_records']['validation'])} validation, and {len(results['split_records']['test'])} test records; PVC prevalence differs across subsets.", s["CaptionCustom"]),
        figure(figures["split"], 160 * mm, 48 * mm, "Figure 1. Analyzed normal and PVC beat counts by subset. The plotted totals are the denominators for the classifier, not the number of raw annotations.", s),
        PageBreak(),
        heading("3. Signal processing and classification", s),
        figure(figures["workflow"], 170 * mm, 51 * mm, "Figure 2. Processing sequence. The validation set selects the probability threshold; the test set is read only after that choice is fixed.", s),
        table([
            ["Stage", "Procedure and purpose"],
            ["Preprocessing", "Fourth-order zero-phase Butterworth band-pass, 0.5-40 Hz, suppresses baseline drift and high-frequency noise."],
            ["R-peak detection", "WFDB XQRS detects candidate peaks. Peaks are matched one-to-one to expert beat positions within 150 ms. Unmatched detections and references remain visible in detector metrics."],
            ["Segmentation", "Each detected peak receives a 0.25 s pre-R and 0.45 s post-R window. Windows crossing record edges are excluded."],
            ["Feature extraction", "Baseline-centered, amplitude-normalized shape resampled to 64 points; preceding and following RR intervals; peak, trough, range, and standard deviation in the unscaled window."],
            ["Learning", "StandardScaler and class-weighted logistic regression. Validation-set PVC F1 selects a fixed probability threshold for test evaluation."],
        ], [34 * mm, 136 * mm], s),
        Spacer(1, 7 * mm),
        p("The feature vector has 70 values: 64 normalized waveform samples, two RR intervals, and four unscaled amplitude summaries. The baseline is the median of the first 80 ms in the beat window; amplitude scaling uses the 95th percentile of absolute centered values with a 0.05 mV floor. RR values are clipped to 0-3 s. The next-RR feature uses a future beat, so this is retrospective classification rather than real-time detection.", s["BodyCustom"]),
        p("Reference positions and N/V labels establish supervision and scoring; they are not classifier inputs. The model is fitted only on training subjects. No PVC resampling is applied; inverse-frequency class weighting addresses imbalance.", s["BodyCustom"]),
        PageBreak(),
        heading("4. Beat-level ECG example", s),
        figure(figures["signal"], 170 * mm, 65 * mm, "Figure 3. Filtered MLII from held-out record 106 around an expert-labeled PVC. Markers show reference N and V positions, not model predictions; the waveform illustrates the morphology the feature extractor samples.", s),
        p("The reference markers explain how a continuous trace becomes beat-level examples: each detected R peak anchors a 0.70 s window, then matched N/V annotations supply the class. Local shape and surrounding RR timing contribute different information to the 70-value vector.", s["BodyCustom"]),
        heading("5. Evaluation protocol", s),
        p("PVC precision = TP / (TP + FP), PVC recall = TP / (TP + FN), and F1 is their harmonic mean. We also report average precision across the precision-recall curve, ROC AUC, normal specificity, balanced accuracy, and a confusion matrix. The threshold is the validation probability cutoff with the highest PVC F1; it is fixed before test scoring.", s["BodyCustom"]),
        p("Peak-detection precision and recall use all annotated beat types. N/V target-beat coverage is the fraction of N/V reference beats matched to detected peaks. Classification metrics include only matched N/V beats with complete feature windows, so they are conditional on the detector and must be read beside coverage.", s["BodyCustom"]),
        PageBreak(),
        heading("6. Results", s),
        p(f"The selected validation threshold was {results['threshold_selected_on_validation']:.4f}. The validation set contained {val['n']:,} classified beats ({val['pvc']:,} PVCs), and its PVC F1 was {pct(val['f1_pvc'])}. The held-out test set contained {test['n']:,} classified beats ({test['pvc']:,} PVCs). All test scores below use that unchanged threshold.", s["BodyCustom"]),
        table([
            ["Held-out test measure", "Result"],
            ["PVC precision", pct(test["precision_pvc"])],
            ["PVC recall", pct(test["recall_pvc"])],
            ["PVC F1", pct(test["f1_pvc"])],
            ["Average precision (PR AUC)", f"{test['average_precision']:.3f}"],
            ["ROC AUC", f"{test['roc_auc']:.3f}"],
            ["Balanced accuracy", pct(test["balanced_accuracy"])],
            ["Normal specificity", pct(test["specificity_normal"])],
            ["Test N/V detection coverage", pct(det["test_target_beat_coverage"])],
        ], [86 * mm, 84 * mm], s),
        Spacer(1, 6 * mm),
        p(f"Across all selected records, R-peak precision was {pct(det['all_beat_precision'])} and recall was {pct(det['all_beat_recall'])} against all reference beat positions. N/V target-beat matching coverage was {pct(det['target_beat_coverage'])}. These detector values are descriptive and were not used to choose the model threshold.", s["BodyCustom"]),
        figure(figures["confusion"], 102 * mm, 77 * mm, "Figure 4. Held-out test confusion matrix. Rows are expert reference classes; columns are predictions at the validation-selected threshold.", s),
        p(f"The matrix contains {test['confusion_matrix'][1][1]:,} correctly identified PVCs, {test['confusion_matrix'][1][0]:,} missed PVCs, and {test['confusion_matrix'][0][1]:,} normal beats called PVC. Thus a positive call is usually correct, but more than half of the matched PVCs are missed at this cutoff.", s["BodyCustom"]),
        PageBreak(),
        heading("7. Discussion and limitations", s),
        p(f"Subject-level splitting tests transfer across people. At the validation-selected threshold of {results['threshold_selected_on_validation']:.4f}, PVC F1 fell from {pct(val['f1_pvc'])} in validation to {pct(test['f1_pvc'])} on held-out subjects, with {test['confusion_matrix'][1][0]:,} PVCs missed. PVC share was {pct(val['pvc'] / val['n'])} in validation and {pct(test['pvc'] / test['n'])} in test, so the groups differ in composition. High average precision shows useful ranking across thresholds, while this fixed cutoff favors precision over recall.", s["BodyCustom"]),
        figure(figures["pr"], 87 * mm, 67 * mm, "Figure 5. Test precision-recall curve over probability thresholds. The dashed baseline is PVC prevalence among analyzed test beats.", s),
        p(f"Average precision is {test['average_precision']:.3f}, which summarizes ranking over thresholds. It should not be read as the recall of the deployed cutoff: that fixed operating point reaches only {pct(test['recall_pvc'])} PVC recall. The test PVC share is {pct(test['pvc'] / test['n'])}, compared with {pct(val['pvc'] / val['n'])} in validation.", s["BodyCustom"]),
        p("Several limitations remain. First, detector misses are excluded from conditional classification scores; test target-beat detection coverage should therefore be considered alongside F1. Second, annotations are used to attach labels to detected peaks, which is appropriate for evaluation but unavailable in deployment. Third, the system uses only MLII and only N versus V labels. Finally, MIT-BIH recordings are historical, so performance on modern hardware, other institutions, or clinical populations is unknown. A future study should compare an entirely external dataset and report end-to-end PVC sensitivity including missed peaks.", s["BodyCustom"]),
        p("The companion offline dashboard opens in the default browser after generation and shows 120-second filtered excerpts from held-out records 106, 208, 223, and 228 alongside the same test figures. It is an inspection aid: N/V markers are expert annotations and XQRS markers are detector outputs, not beat predictions from the logistic model.", s["BodyCustom"]),
        heading("8. Conclusion", s),
        p(f"A reproducible ECG pipeline achieved {pct(test['f1_pvc'])} PVC F1 on detected, matched beats from held-out subjects. The explicit subject split and separate peak-detection coverage make the result interpretable, while the single-dataset and offline design limit clinical generalization.", s["BodyCustom"]),
        heading("References", s),
        p("[1] Moody GB, Mark RG. The impact of the MIT-BIH Arrhythmia Database. IEEE Eng Med Biol Mag. 2001;20(3):45-50. doi:10.1109/51.932724.", s["SmallCustom"]),
        p("[2] Goldberger AL, et al. PhysioBank, PhysioToolkit, and PhysioNet. Circulation. 2000;101(23):e215-e220. doi:10.1161/01.CIR.101.23.e215.", s["SmallCustom"]),
        p("[3] PhysioNet, MIT-BIH Arrhythmia Database v1.0.0. https://physionet.org/content/mitdb/1.0.0/", s["SmallCustom"]),
    ]
    document(out, story, "Course Design Report - MIT-BIH PVC Detection")


def build_code_docs(course: str, name: str, student_id: str, repo_url: str, out: Path, figures: dict[str, Path]) -> None:
    s = styles()
    story = cover("Code Documentation and Reproducibility Guide", course, name, student_id, repo_url, s)
    story += [
        heading("1. Program and data flow", s),
        figure(figures["dashboard"], 170 * mm, 52 * mm, "Figure 1. The analysis creates JSON metrics and two plots; a separate builder embeds those outputs and four held-out ECG excerpts into one offline HTML page.", s),
        p("Run the analysis once to prepare measured results, then build the interactive dashboard and the two PDFs. The dashboard opens in the default browser after generation. Its waveform markers identify XQRS detections and expert references; they do not visualize classifier decisions.", s["BodyCustom"]),
        heading("2. Repository contents", s),
        table([
            ["Path", "Purpose"],
            ["src/mitbih_pipeline.py", "Downloads data and performs filtering, detection, feature extraction, splitting, fitting, evaluation, and figure generation."],
            ["scripts/build_dashboard.py", "Selects 120-second test-record excerpts, embeds figures and results, writes one HTML file, and opens the browser unless --no-open is set."],
            ["scripts/report_figures.py", "Draws the measured split, signal, processing, and dashboard figures included in these PDFs."],
            ["scripts/build_reports.py", "Builds this guide and the course report from measured results."],
            ["tests/test_pipeline.py", "Checks one-to-one peak matching and subject isolation for records 201/202."],
            ["output/results.json", "Machine-readable metrics, split identities, and per-record counts."],
            ["output/*.png", "Confusion matrix and precision-recall curve from the held-out test set."],
            ["output/dashboard.html", "Standalone ECG explorer and evaluation dashboard; no web server is required."],
        ], [58 * mm, 112 * mm], s),
        heading("3. Requirements and data", s),
        p("Use Python 3.11 or newer and the pinned packages in requirements.txt. The first analysis downloads 44 MIT-BIH records to data/mitdb/; the full recordings are omitted from Git. The PDF builder also reads local record 106 to draw its ECG example, so keep the downloaded files when rebuilding the PDFs. Source: https://physionet.org/content/mitdb/1.0.0/ (ODC Attribution License v1.0).", s["BodyCustom"]),
        PageBreak(),
        heading("4. Run the analysis", s),
        p("From the repository root, create a virtual environment, activate it, and run the measured pipeline. In Windows PowerShell, activation is .\\.venv\\Scripts\\Activate.ps1; on macOS or Linux it is source .venv/bin/activate.", s["BodyCustom"]),
        p("python -m venv .venv<br/>.\\.venv\\Scripts\\Activate.ps1<br/>python -m pip install -r requirements.txt<br/>python -m src.mitbih_pipeline --download<br/>python scripts/build_dashboard.py<br/>python -m pytest -q", s["CodeCustom"]),
        p("The first pipeline run downloads the recordings and processes all 44 selected records. It reports progress record by record and writes the JSON metrics and two evaluation PNGs. Later runs can omit --download. The dashboard command reads those results and the local ECG files, writes output/dashboard.html, and opens the file in the system default browser. Use --no-open to generate it without launching a browser.", s["BodyCustom"]),
        heading("5. Dashboard views and controls", s),
        table([
            ["View or control", "Meaning"],
            ["Top metrics", "Held-out test N/V beats, PVC precision, recall, F1, and target-beat detection coverage from results.json."],
            ["Record / time window", "Switch among test records 106, 208, 223, and 228; choose 5, 10, or 20 seconds within each embedded 120-second excerpt."],
            ["Timeline / PVC buttons", "Move through the excerpt or jump to previous and next expert-labeled V beat."],
            ["Marker toggles", "Show or hide XQRS R-peak detections and expert N/V reference positions; neither is a classifier prediction."],
            ["Performance charts", "Embedded held-out confusion matrix and precision-recall curve generated by the analysis pipeline."],
        ], [43 * mm, 127 * mm], s),
        p("Waveforms are filtered MLII, acquired at 360 Hz and embedded for plotting at 180 samples/s. All page data and figures are inside the HTML, so it opens offline with no server. The dashboard shows selected examples; the displayed test metrics cover all held-out N/V beats.", s["BodyCustom"]),
        PageBreak(),
        heading("6. Output and metric definitions", s),
        table([
            ["Artifact", "Contents / interpretation"],
            ["output/results.json", "Seed, record split, threshold, detector coverage, validation/test scores, confusion matrices, and per-record counts."],
            ["output/*.png", "Test confusion matrix and precision-recall curve using the validation-selected threshold where applicable."],
            ["output/dashboard.html", "Offline signal explorer with selected held-out excerpts and measured score summaries."],
            ["output/pdf/*.pdf", "Research report and this reproducibility guide, regenerated from results.json and local ECG data."],
        ], [52 * mm, 118 * mm], s),
        p("The positive class is PVC (annotation V); the negative class is normal (annotation N). The confusion matrix is ordered [[TN, FP], [FN, TP]], with reference class by row and predicted class by column. Precision, recall, and F1 refer to PVC unless stated otherwise. Average precision and ROC AUC summarize ranking across thresholds. Test detection coverage is the fraction of test N/V annotations matched to detected peaks; classification scores include only matched beats with complete windows.", s["BodyCustom"]),
        heading("7. Rebuild the PDFs", s),
        p("Replace the name and student ID in this command before submission. Both PDFs are written under output/pdf/; the ECG figure requires record 106 in data/mitdb/.", s["BodyCustom"]),
        p("python scripts/build_reports.py --name \"STUDENT NAME\" --student-id \"STUDENT ID\"", s["CodeCustom"]),
        heading("8. Reproducibility and troubleshooting", s),
        p("The seed is 42. Splitting is subject-aware, with records 201 and 202 kept together. The threshold is selected on validation only; test results must not guide retuning. Tests check one-to-one peak matching and the shared-subject split. If recordings are missing, rerun the analysis with --download. If results.json or the PNGs are missing, run the pipeline before either builder. A browser launch failure does not invalidate dashboard.html; open that file manually.", s["BodyCustom"]),
        heading("9. Ethical use and attribution", s),
        p("This exercise is for research and teaching, not patient care. MIT-BIH annotations are reference labels for benchmarking; the classifier has not been externally validated. Full recordings stay outside Git, while the dashboard embeds four short filtered excerpts. Data source: MIT-BIH Arrhythmia Database v1.0.0, PhysioNet, ODC Attribution License v1.0.", s["BodyCustom"]),
    ]
    document(out, story, "Code Documentation - MIT-BIH PVC Detection")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--course", default="Biomedical Signal Processing (Fall 2026)")
    parser.add_argument("--name", default="[STUDENT NAME]")
    parser.add_argument("--student-id", default="[STUDENT ID]")
    parser.add_argument("--repo-url", default="https://github.com/chuliu493-boop/mitbih-pvc-detection")
    parser.add_argument("--results", type=Path, default=ROOT / "output" / "results.json")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data" / "mitdb")
    args = parser.parse_args()
    results = json.loads(args.results.read_text(encoding="utf-8"))
    figures = build_figures(results, args.data_dir, PDF_DIR / "figures")
    figures["confusion"] = args.results.parent / "confusion_matrix.png"
    figures["pr"] = args.results.parent / "precision_recall.png"
    build_report(results, args.course, args.name, args.student_id, args.repo_url, PDF_DIR / "course_design_report.pdf", figures)
    build_code_docs(args.course, args.name, args.student_id, args.repo_url, PDF_DIR / "code_documentation.pdf", figures)
    print(f"Wrote PDFs to {PDF_DIR}")
