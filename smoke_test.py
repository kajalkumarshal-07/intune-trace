"""Offscreen smoke test: boots the UI, runs collectors, exercises all pages."""
import os
import sys
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

failures = []


def dump(win, hub) -> None:
    analysis = getattr(win, "_analysis", None)
    print(f"records buffered : {len(hub.records)}")
    print(f"live rows shown  : {win.pages['live'].model.rowCount()}")
    if not analysis:
        print("NO ANALYSIS PRODUCED")
        return
    print(f"health           : {analysis.health_score} ({analysis.health_status})")
    print(f"changes          : {len(analysis.changes)}")
    print(f"incidents        : {len(analysis.incidents)}")
    print(f"sources          : {len(analysis.sources)}")
    by_origin, levels = {}, {}
    for r in hub.records:
        by_origin[r.origin] = by_origin.get(r.origin, 0) + 1
        levels[r.level] = levels.get(r.level, 0) + 1
    print(f"by origin        : {by_origin}")
    print(f"by level         : {levels}")
    for s in analysis.sources:
        if s.state != "ok":
            print(f"   ! {s.kind:5} {s.state:8} {s.name[:60]} :: {s.detail[:60]}")
    for ch in analysis.changes[-8:]:
        print(f"   change: {ch.timestamp:%Y-%m-%d %H:%M} [{ch.kind}] "
              f"{ch.title} ({ch.outcome})")
    for inc in analysis.incidents[:4]:
        print(f"   incident: [{inc.severity}] {inc.title} ({inc.error_count} errors)")
        for change, score in inc.causes:
            print(f"      cause {score:.2f} {change.title} @ {change.timestamp:%H:%M:%S}")


def main() -> int:
    from intune_trace.config import load_config
    from intune_trace.ui.theme import apply_theme
    from intune_trace.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    apply_theme(app)

    cfg = load_config()
    cfg.file_poll_seconds = 1
    cfg.event_poll_seconds = 5

    win = MainWindow(cfg)
    win.show()

    def exercise_pages():
        try:
            for key in ("timeline", "incidents", "diagnostics", "live", "dashboard"):
                win._set_page(key)
            app.processEvents()
        except Exception:
            failures.append(traceback.format_exc())

    def phase1():
        exercise_pages()
        win.range_box.setCurrentIndex(4)   # All time -> exercise change detection

    def phase2():
        exercise_pages()
        dump(win, win.hub)
        shot_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shots")
        os.makedirs(shot_dir, exist_ok=True)
        for key in ("dashboard", "live", "timeline", "incidents", "diagnostics"):
            win._set_page(key)
            app.processEvents()
            app.processEvents()
            pix = win.grab()
            pix.save(os.path.join(shot_dir, f"{key}.png"))
        print(f"screenshots saved to {shot_dir}")
        win.close()
        app.quit()

    QTimer.singleShot(20000, phase1)
    QTimer.singleShot(26000, phase2)
    rc = app.exec()
    for f in failures:
        print("PAGE FAILURE:\n" + f)
    return rc


if __name__ == "__main__":
    sys.exit(main())
