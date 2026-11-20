import { useEffect, useState } from "react";
import { api } from "../../api";
import { useStore } from "../../store";
import type { ServoTiming } from "../../types";

/**
 * Manual calibration for a continuous-rotation servo.
 *
 * Such a servo reads pulse width as speed, not angle, and has no feedback --
 * so the only way to learn how far a burst turns it is to run one and look.
 * The operator does the looking; this panel does the arithmetic.
 *
 * Everything shown here is an estimate, and the panel says so rather than
 * dressing dead reckoning up as a measurement.
 */
export function ServoTimingPanel() {
  const { run, busy } = useStore();
  const [state, setState] = useState<ServoTiming | null>(null);
  const [duration, setDuration] = useState(0.25);
  const [direction, setDirection] = useState(1);
  const [observed, setObserved] = useState("");
  const [lastRun, setLastRun] = useState<{ direction: number; duration: number } | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [lift, setLift] = useState(20);
  const [penTest, setPenTest] = useState<string | null>(null);

  useEffect(() => {
    void api.servoTiming().then(setState).catch(() => setState(null));
  }, []);

  const fire = () => run(async () => {
    const result = await api.servoTimingBurst(direction, duration);
    setState(result.state);
    setLastRun({ direction, duration });
    setObserved("");
    setSaved(null);
  });

  const record = () => run(async () => {
    if (!lastRun) return;
    setState(await api.servoTimingRecord(lastRun.direction, lastRun.duration, +observed));
    setObserved("");
    setLastRun(null);
    setSaved(null);
  });

  const samplesFor = (d: number) => state?.samples.filter((s) => s.direction === d) ?? [];

  // Fastest rate seen so far, used to predict what the next burst will do.
  // Without it the first burst is a guess, and on a servo that turns a full
  // revolution per second a guess is a whole rotation.
  const fastest = state?.samples.length
    ? Math.max(...state.samples.map((s) => s.deg_per_s))
    : null;

  // Rotation is edge_deg + speed * dwell, so the smallest move this servo can
  // make is the edges plus the shortest dwell worth timing. Asking for less is
  // not a small move, it is an impossible one -- worth showing plainly.
  const speedPos = state?.deg_per_s_positive ?? null;
  const edgePos = state?.edge_deg_positive ?? null;
  const smallestMove = speedPos !== null && edgePos !== null
    ? edgePos + speedPos * 0.04
    : null;

  // Have both directions been measured at two clearly different dwells?
  // Without that the edges and the speed cannot be told apart.
  const dwellsFor = (d: number) =>
    new Set(samplesFor(d).map((s) => s.duration_s.toFixed(3)));
  const needsSecondDwell = [1, -1].some(
    (d) => samplesFor(d).length > 1 && dwellsFor(d).size < 2);

  return (
    <div className="servo-timing">
      <h3>Dauerläufer-Servo einmessen</h3>
      <p className="hint">
        Dieser Servo hat keine Rückmeldung — die Pulsbreite bestimmt die
        <strong> Drehzahl</strong>, nicht den Winkel. Wie weit ein Puls dreht,
        lässt sich nur messen: Puls auslösen, Drehung ablesen, eintragen.
      </p>
      <p className="hint">
        Ein Burst dreht <code>Flanke + Tempo × Dauer</code>. Der Flankenanteil
        entsteht, weil die Achse zum Puls hin- und zurückfahren muss und der
        Servo dabei schon läuft — er ist <strong>konstant</strong>, unabhängig
        von der Dauer. Deshalb je Richtung <strong>zwei deutlich verschiedene
        Dauern</strong> messen, etwa 0,2 s und 0,5 s: nur so lassen sich die
        beiden Anteile trennen.
      </p>

      <div className="grid2">
        <label>Pulsabstand von Neutral (µs)
          <input type="number" step={10} min={10} max={500}
                 value={state?.pulse_offset_us ?? 100}
                 onChange={(e) => run(async () =>
                   setState(await api.servoTimingSettings({ pulse_offset_us: +e.target.value })))} />
        </label>
        <label>Grenze ± (Grad)
          <input type="number" step={5} min={5} max={360}
                 value={state?.budget_deg ?? 90}
                 onChange={(e) => run(async () =>
                   setState(await api.servoTimingSettings({ budget_deg: +e.target.value })))} />
        </label>
      </div>
      <p className="muted">
        Kleinerer Pulsabstand heißt langsamer und damit weniger Grad je
        Millisekunde Timing-Fehler. Er senkt <em>nicht</em> das Drehmoment —
        ein Dauerläufer drückt bei jeder Drehzahl mit fast vollem Moment.
        Unterhalb der Totzone (meist 30–50 µs) bewegt er sich gar nicht mehr;
        der brauchbare Bereich liegt knapp darüber.
      </p>
      {smallestMove !== null && (
        <p className={smallestMove > 25 ? "warnings" : "hint"}>
          Kleinste erreichbare Bewegung: <strong>{smallestMove.toFixed(0)}°</strong>.
          {smallestMove > 25
            ? " Für einen Stifthub von etwa 20° zu grob — Pulsabstand verringern, bis der Servo langsamer dreht."
            : " Fein genug für einen Stifthub."}
        </p>
      )}

      <hr />

      <h4>1 · Puls auslösen</h4>
      {fastest !== null && (
        <p className={fastest * duration > 180 ? "warnings" : "hint"}>
          Bei {fastest.toFixed(0)} °/s dreht {duration.toFixed(2)} s etwa{" "}
          <strong>{(fastest * duration).toFixed(0)}°</strong>.
          {fastest * duration > 180 && " Das ist mehr als eine halbe Umdrehung — kürzer wählen."}
        </p>
      )}
      <div className="grid2">
        <label>Richtung
          <select value={direction} onChange={(e) => setDirection(+e.target.value)}>
            <option value={1}>positiv (+)</option>
            <option value={-1}>negativ (−)</option>
          </select>
        </label>
        <label>Dauer (s)
          <input type="number" step={0.1} min={0.05} max={5}
                 value={duration} onChange={(e) => setDuration(+e.target.value)} />
        </label>
      </div>
      <div className="actions">
        <button onClick={fire} disabled={busy}>Puls fahren</button>
      </div>

      <h4>2 · Gedrehten Winkel eintragen</h4>
      {lastRun ? (
        <>
          <p className="hint">
            Gerade gefahren: {lastRun.duration.toFixed(2)} s in Richtung{" "}
            {lastRun.direction > 0 ? "+" : "−"}. Wie viele Grad hat sich das
            Horn gedreht?
          </p>
          <div className="grid2">
            <label>Beobachtete Drehung (Grad)
              <input type="number" step={1} min={1} value={observed}
                     autoFocus
                     onChange={(e) => setObserved(e.target.value)} />
            </label>
            <div className="actions" style={{ alignSelf: "end" }}>
              <button onClick={record} disabled={busy || !observed || +observed <= 0}>
                Übernehmen
              </button>
            </div>
          </div>
        </>
      ) : (
        <p className="muted">Erst einen Puls fahren, dann den Winkel eintragen.</p>
      )}

      <hr />

      <h4>Messungen</h4>
      <div className="grid2">
        {[1, -1].map((d) => (
          <div key={d}>
            <strong>Richtung {d > 0 ? "+" : "−"}</strong>
            {samplesFor(d).length === 0 ? (
              <p className="muted">noch nichts gemessen</p>
            ) : (
              <ul className="samples">
                {samplesFor(d).map((s, i) => (
                  <li key={i}>
                    {s.duration_s.toFixed(2)} s → {s.measured_deg}° ={" "}
                    <strong>{s.deg_per_s.toFixed(1)} °/s</strong>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>

      {state && (
        <table className="summary">
          <tbody>
            <tr>
              <th>Geschwindigkeit +</th>
              <td>{state.deg_per_s_positive ? `${state.deg_per_s_positive} °/s` : "–"}</td>
            </tr>
            <tr>
              <th>Geschwindigkeit −</th>
              <td>{state.deg_per_s_negative ? `${state.deg_per_s_negative} °/s` : "–"}</td>
            </tr>
            <tr>
              <th>Flankenanteil +/−</th>
              <td>
                {state.edge_deg_positive !== null
                  ? `${state.edge_deg_positive}° / ${state.edge_deg_negative}°`
                  : "–"}
              </td>
            </tr>
            <tr>
              <th>Unsicherheit</th>
              <td>±{(state.uncertainty * 100).toFixed(1)} %</td>
            </tr>
            <tr>
              <th>Reicht für</th>
              <td>
                {state.cycles_available === null
                  ? "–"
                  : `${state.cycles_available} Stift-Zyklen ohne Referenzfahrt`}
              </td>
            </tr>
          </tbody>
        </table>
      )}

      {needsSecondDwell && (
        <p className="warnings">
          Alle Läufe einer Richtung nutzen dieselbe Dauer. Damit lässt sich der
          konstante Flankenanteil nicht vom Tempo trennen — wiederhole einen
          Lauf mit deutlich anderer Dauer.
        </p>
      )}

      {state?.problems?.length ? (
        <ul className="warnings">
          {state.problems.map((p, i) => <li key={i}>{p}</li>)}
        </ul>
      ) : null}

      {state?.complete && state.cycles_available !== null && state.cycles_available < 50 && (
        <p className="warnings">
          Das trägt keine ganze Zeichnung. Koppelnavigation driftet, und danach
          verweigert die Steuerung die Bewegung, statt weiterzuraten. Damit es
          eine Zeichnung lang hält, braucht es eine Referenzfahrt gegen das
          Brett — dafür unten den Überhub setzen, aber nur wenn die
          Stiftaufnahme nachgiebig genug ist, ihn aufzunehmen.
        </p>
      )}

      <div className="grid2">
        <label>Überhub für Referenzfahrt (Grad)
          <input type="number" step={1} min={0} max={90}
                 value={state?.reference_overdrive_deg ?? 0}
                 onChange={(e) => run(async () =>
                   setState(await api.servoTimingSettings({ reference_overdrive_deg: +e.target.value })))} />
        </label>
        <div className="actions" style={{ alignSelf: "end" }}>
          <button onClick={() => run(async () => setState(await api.servoTimingClear()))}
                  disabled={busy}>
            Messungen verwerfen
          </button>
        </div>
      </div>
      <p className="muted">
        0 heißt: keine Referenzfahrt. Dann hört der Servo nach den oben
        genannten Zyklen auf — das ist beabsichtigt, nicht defekt.
      </p>

      <hr />

      <h4>Stift-Hub testen</h4>
      <p className="hint">
        Hebt den Stift und setzt ihn wieder ab — als zwei getimte Bursts. Der
        gewöhnliche Stift-Test oben fährt eine Achsposition an, was bei einem
        Dauerläufer „dreh weiter" bedeutet; er würde davonlaufen statt zu heben.
      </p>
      <div className="grid2">
        <label>Hub (Grad)
          <input type="number" step={1} min={1} max={180}
                 value={lift} onChange={(e) => setLift(+e.target.value)} />
        </label>
        <div className="actions" style={{ alignSelf: "end" }}>
          <button onClick={() => run(async () => {
                    const result = await api.servoTimingPenTest(lift);
                    setPenTest(result.bursts.map(
                      (b) => `${b.deg > 0 ? "heben" : "senken"} ${Math.abs(b.deg)}° = ${b.dwell_ms} ms`).join("  ·  "));
                  })}
                  disabled={busy || !state?.complete}>
            Hub fahren
          </button>
        </div>
      </div>
      {penTest && <p className="muted">{penTest}</p>}
      {!state?.complete && (
        <p className="muted">
          Erst beide Richtungen messen — ohne Messung lässt sich keine
          Burst-Dauer berechnen.
        </p>
      )}

      <div className="actions">
        <button onClick={() => run(async () => {
                  const result = await api.servoTimingSave();
                  setSaved(result.saved_to);
                })}
                disabled={busy || !state?.complete}>
          In calibration.yaml speichern
        </button>
      </div>
      {saved && <p className="muted">Gespeichert nach {saved} — Server neu starten.</p>}
    </div>
  );
}
