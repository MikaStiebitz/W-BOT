import { useEffect } from "react";
import { api, ws } from "../../api";
import { useStore } from "../../store";

export function LivePanel() {
  const { live, liveActive, config, run, busy, status } = useStore();

  // Keys 1/2/3 change marker mid-session; space is a second e-stop.
  useEffect(() => {
    if (!liveActive) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.repeat) return;
      if (event.code === "Space") {
        event.preventDefault();
        ws.send("estop");
        return;
      }
      const index = ["Digit1", "Digit2", "Digit3"].indexOf(event.code);
      if (index >= 0 && index < (config?.colors.length ?? 0)) {
        event.preventDefault();
        ws.send("color", { index });
      }
    };
    window.addEventListener("keydown", onKey);
    const poll = window.setInterval(() => ws.send("live_snapshot"), 250);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.clearInterval(poll);
    };
  }, [liveActive, config]);

  const latencyClass = live?.latency_ok === false ? "bad" : "good";

  return (
    <div className="panel">
      <h2>Live malen</h2>

      <div className="actions">
        {!liveActive ? (
          <button className="primary"
                  onClick={() => run(() => api.liveStart())}
                  disabled={busy || status?.state !== "idle"}>
            Session starten
          </button>
        ) : (
          <button onClick={() => run(() => api.liveStop())} disabled={busy}>
            Session beenden
          </button>
        )}
      </div>

      {liveActive && (
        <>
          <p className="hint">
            Maus über dem Board bewegen: die Gondel folgt mit angehobenem Stift.
            Maustaste gedrückt halten: der Stift senkt sich und malt mit.
          </p>

          <div className="report">
            <dl>
              <dt>Zustand</dt><dd>{live?.state ?? "–"}</dd>
              <dt>Stift</dt><dd>{live?.pen_down ? "unten" : "oben"}</dd>
              <dt>Striche</dt><dd>{live?.n_strokes ?? 0}</dd>
              <dt>Latenz</dt>
              <dd className={latencyClass}>
                {live ? `${live.latency_ms.toFixed(0)} ms` : "–"}
                {live && !live.latency_ok && " (über Ziel)"}
              </dd>
              <dt>Puffer</dt><dd>{live?.queue_depth ?? 0} Blöcke</dd>
            </dl>
          </div>

          <div className="field">
            <label>Farbe (Tasten 1 / 2 / 3)</label>
            <div className="color-row">
              {config?.colors.map((color) => (
                <button
                  key={color.index}
                  className={`color-chip${live?.color === color.index ? " active" : ""}`}
                  style={{ background: color.hex }}
                  onClick={() => ws.send("color", { index: color.index })}
                  title={color.name}
                >
                  {color.index + 1}
                </button>
              ))}
            </div>
          </div>

          {live?.blocked_reason && (
            <div className="banner banner-warn">
              Cursor ausserhalb des Zeichenbereichs — Stift ist oben.
              <br />{live.blocked_reason}
            </div>
          )}

          <div className="banner banner-info">
            <b>Kein Undo.</b> Was gezeichnet ist, steht auf dem Board. Die
            Software kann Striche nicht zurücknehmen — nur der Schwamm kann das.
          </div>

          <p className="hint">
            <b>Leertaste</b> löst jederzeit den Not-Halt aus. Die blasse blaue
            Linie zeigt, was noch abgearbeitet wird: der Plotter ist langsamer
            als die Maus.
          </p>
        </>
      )}

      {!liveActive && (
        <p className="muted">
          Im Live-Modus steuert der Mauszeiger die Gondel in Echtzeit.
          Die Maschine muss dafür im Zustand „Bereit“ sein.
        </p>
      )}
    </div>
  );
}
