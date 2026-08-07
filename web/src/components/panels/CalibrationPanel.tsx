import { useEffect, useState } from "react";
import { api } from "../../api";
import { useStore } from "../../store";
import type { CalibrationState } from "../../types";

export function CalibrationPanel() {
  const { calibration, setCalibration, setPlannedPaths, run, busy, config } = useStore();
  const [grid, setGrid] = useState({ x: 3, y: 3 });
  const [reference, setReference] = useState({ x: 750, y: 500, left: 0, right: 0 });
  const [measured, setMeasured] = useState<Record<number, { x: string; y: string }>>({});
  const [report, setReport] = useState<string | null>(null);
  // Servo values are edited independently of the wizard's step machine, so
  // they live here rather than being folded back into the calibration state.
  const [servo, setServo] = useState<CalibrationState["servo"] | null>(null);

  const step = calibration?.step ?? "idle";
  const targets = calibration?.pattern?.targets ?? [];

  // Load the current servo values once, so the sliders start where the
  // machine actually is rather than at a hard-coded guess.
  useEffect(() => {
    void api.calibServo({}).then(setServo).catch(() => setServo(null));
  }, []);

  const begin = () => run(async () => setCalibration(await api.calibBegin()));

  const submitReference = () => run(async () =>
    setCalibration(await api.calibReference(reference.x, reference.y,
                                            reference.left, reference.right)));

  const buildPattern = () => run(async () => {
    const state = await api.calibPattern(grid.x, grid.y);
    setCalibration(state);
    setPlannedPaths(state.paths);
  });

  const submitMeasurements = () => run(async () => {
    const payload = targets
      .filter((t) => measured[t.index]?.x && measured[t.index]?.y)
      .map((t) => ({
        index: t.index,
        x: Number(measured[t.index].x),
        y: Number(measured[t.index].y),
      }));
    setCalibration(await api.calibMeasure(payload));
  });

  return (
    <div className="panel">
      <h2>Kalibrierung</h2>
      <ol className="steps">
        <li className={step === "reference" ? "active" : ""}>Referenz messen</li>
        <li className={step === "pattern" ? "active" : ""}>Muster zeichnen</li>
        <li className={step === "measure" ? "active" : ""}>Kreuze eintragen</li>
        <li className={step === "review" || step === "saved" ? "active" : ""}>Fit &amp; speichern</li>
      </ol>

      {step === "idle" && (
        <button className="primary" onClick={begin} disabled={busy}>
          Kalibrierung starten
        </button>
      )}

      {step === "reference" && (
        <>
          <p className="hint">
            Fahre die Gondel an eine bekannte Position und miss beide
            Riemenlängen mit dem Massband. Das trennt den Riemen-Nullpunkt von
            der Ankerposition — ohne diesen Schritt sind beide nur schwach
            unterscheidbar.
          </p>
          <div className="grid2">
            <label>X (mm)<input type="number" value={reference.x}
              onChange={(e) => setReference({ ...reference, x: +e.target.value })} /></label>
            <label>Y (mm)<input type="number" value={reference.y}
              onChange={(e) => setReference({ ...reference, y: +e.target.value })} /></label>
            <label>Riemen links (mm)<input type="number" value={reference.left}
              onChange={(e) => setReference({ ...reference, left: +e.target.value })} /></label>
            <label>Riemen rechts (mm)<input type="number" value={reference.right}
              onChange={(e) => setReference({ ...reference, right: +e.target.value })} /></label>
          </div>
          <div className="actions">
            <button className="primary" onClick={submitReference} disabled={busy}>
              Übernehmen
            </button>
            <button onClick={() => run(async () => setCalibration(await api.calibSkipReference()))}
                    disabled={busy}>
              Überspringen
            </button>
          </div>
        </>
      )}

      {step === "pattern" && (
        <>
          <div className="grid2">
            <label>Spalten<input type="number" min={2} max={6} value={grid.x}
              onChange={(e) => setGrid({ ...grid, x: +e.target.value })} /></label>
            <label>Zeilen<input type="number" min={2} max={6} value={grid.y}
              onChange={(e) => setGrid({ ...grid, y: +e.target.value })} /></label>
          </div>
          <button className="primary" onClick={buildPattern} disabled={busy}>
            Muster erzeugen
          </button>
        </>
      )}

      {step === "measure" && (
        <>
          <ul className="instructions">
            {calibration?.instructions.map((line, index) => <li key={index}>{line}</li>)}
          </ul>
          <div className="actions">
            <button onClick={() => run(() => api.calibDraw())} disabled={busy}>
              Muster zeichnen
            </button>
          </div>
          <table className="measure-table">
            <thead>
              <tr><th>Nr.</th><th>Soll X</th><th>Soll Y</th><th>Ist X</th><th>Ist Y</th></tr>
            </thead>
            <tbody>
              {targets.map((target) => (
                <tr key={target.index}>
                  <td>{target.index}</td>
                  <td>{target.nominal_x.toFixed(0)}</td>
                  <td>{target.nominal_y.toFixed(0)}</td>
                  <td><input type="number" inputMode="decimal"
                             value={measured[target.index]?.x ?? ""}
                             onChange={(e) => setMeasured({
                               ...measured,
                               [target.index]: { ...(measured[target.index] ?? { x: "", y: "" }),
                                                 x: e.target.value },
                             })} /></td>
                  <td><input type="number" inputMode="decimal"
                             value={measured[target.index]?.y ?? ""}
                             onChange={(e) => setMeasured({
                               ...measured,
                               [target.index]: { ...(measured[target.index] ?? { x: "", y: "" }),
                                                 y: e.target.value },
                             })} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="actions">
            <button onClick={submitMeasurements} disabled={busy}>Messwerte speichern</button>
            <button className="primary"
                    onClick={() => run(async () => {
                      const solved = await api.calibSolve();
                      setReport(solved.report);
                    })}
                    disabled={busy || (calibration?.measurements.length ?? 0) < 4}>
              Auswerten
            </button>
          </div>
          {calibration && calibration.missing_targets.length > 0 && (
            <p className="muted">
              Fehlen noch: {calibration.missing_targets.join(", ")}
            </p>
          )}
        </>
      )}

      {report && (
        <div className="report">
          <h3>Ergebnis</h3>
          <pre>{report}</pre>
          <div className="actions">
            <button className="primary"
                    onClick={() => run(async () => {
                      const saved = await api.calibSave();
                      setReport(`${report}\n\nGespeichert: ${saved.saved_to}\n${saved.note}`);
                    })}
                    disabled={busy}>
              In calibration.yaml speichern
            </button>
          </div>
        </div>
      )}

      <hr />

      <h3>Servos einstellen</h3>
      <p className="hint">
        Der Stift muss sicher aufsetzen, aber nicht pressen. Zu viel Druck
        spreizt die Spitze und drückt die Gondel vom Board weg.
      </p>
      <div className="grid2">
        <label>Stift oben
          <input type="number" step={0.5} value={servo?.pen_up ?? 20}
                 onChange={(e) => {
                   const pen_up = +e.target.value;
                   void run(async () => setServo(await api.calibServo({ pen_up })));
                 }} />
        </label>
        <label>Stift unten
          <input type="number" step={0.5} value={servo?.pen_down ?? 0}
                 onChange={(e) => {
                   const pen_down = +e.target.value;
                   void run(async () => setServo(await api.calibServo({ pen_down })));
                 }} />
        </label>
      </div>
      <div className="actions">
        <button onClick={() => run(() => api.calibServo({ test: true }))} disabled={busy}>
          Stift-Hub testen
        </button>
      </div>
      {servo?.problems?.length ? (
        <ul className="warnings">
          {servo.problems.map((problem, index) => <li key={index}>{problem}</li>)}
        </ul>
      ) : null}

      <hr />
      <h3>FluidNC-Konfiguration</h3>
      <p className="hint">
        Vor dem Aufspielen die markierten Schlüssel gegen <code>$CD</code> auf
        dem Controller prüfen — die Namen haben sich zwischen FluidNC-Versionen
        geändert.
      </p>
      <div className="actions">
        <a className="download" href={api.fluidncUrl("3.7")} download>Schema 3.7</a>
        <a className="download" href={api.fluidncUrl("3.6")} download>Schema 3.6</a>
      </div>
      <p className="muted">
        Aktuelles Modell: {config?.geometry.kinematics_model ?? "–"}
        {config?.geometry.precompensate ? ", mit Vorverzerrung" : ""}
      </p>
    </div>
  );
}
