import { useEffect, useState } from "react";
import { api } from "../../api";
import { useStore } from "../../store";

/**
 * The simple way to drive a continuous-rotation pen servo: two bursts, found
 * by eye.
 *
 * A pen has exactly two positions, so a model that can produce any angle is
 * more machinery than the job needs. Find a pulse and a duration that lift the
 * pen, the same for setting it down, save them. Both are judged by watching
 * the horn, which is a better check than arithmetic on a servo with no
 * feedback.
 */
export function PenBurstPanel() {
  const { run, busy } = useStore();
  const [downUs, setDownUs] = useState(-100);
  const [downS, setDownS] = useState(0.375);
  const [upUs, setUpUs] = useState(100);
  const [upS, setUpS] = useState(0.375);
  const [saved, setSaved] = useState<string | null>(null);

  useEffect(() => {
    void api.penBursts().then((state) => {
      if (state.bursts) {
        setDownUs(state.bursts.down.offset_us);
        setDownS(state.bursts.down.duration_s);
        setUpUs(state.bursts.up.offset_us);
        setUpS(state.bursts.up.duration_s);
      }
    }).catch(() => undefined);
  }, []);

  const sameSign = downUs !== 0 && upUs !== 0 && (downUs > 0) === (upUs > 0);

  return (
    <div className="servo-timing">
      <h3>Stift-Bursts</h3>
      <p className="hint">
        Der Stift braucht nur zwei Stellungen, also genügen zwei Bursts: Puls
        neben Neutral, halten, zurück auf Neutral. Such dir für jede Richtung
        eine Kombination, die sauber sitzt — beurteilt wird am Horn, nicht
        gerechnet.
      </p>

      <h4>Stift ab</h4>
      <div className="grid2">
        <label>Pulsabstand (µs)
          <input type="number" step={5} min={-500} max={500}
                 value={downUs} onChange={(e) => setDownUs(+e.target.value)} />
        </label>
        <label>Dauer (s)
          <input type="number" step={0.025} min={0.04} max={5}
                 value={downS} onChange={(e) => setDownS(+e.target.value)} />
        </label>
      </div>
      <div className="actions">
        <button onClick={() => run(() => api.penBurstTry(downUs, downS))}
                disabled={busy || downUs === 0}>
          Stift ab fahren
        </button>
      </div>

      <h4>Stift auf</h4>
      <div className="grid2">
        <label>Pulsabstand (µs)
          <input type="number" step={5} min={-500} max={500}
                 value={upUs} onChange={(e) => setUpUs(+e.target.value)} />
        </label>
        <label>Dauer (s)
          <input type="number" step={0.025} min={0.04} max={5}
                 value={upS} onChange={(e) => setUpS(+e.target.value)} />
        </label>
      </div>
      <div className="actions">
        <button onClick={() => run(() => api.penBurstTry(upUs, upS))}
                disabled={busy || upUs === 0}>
          Stift auf fahren
        </button>
      </div>

      {sameSign && (
        <p className="warnings">
          Beide Pulsabstände haben dasselbe Vorzeichen. Ab und auf müssen das
          Horn in entgegengesetzte Richtungen drehen — einer der beiden Werte
          muss negativ sein.
        </p>
      )}

      <div className="actions">
        <button
          onClick={() => run(async () => {
            const result = await api.penBurstsSave({
              down_offset_us: downUs, down_duration_s: downS,
              up_offset_us: upUs, up_duration_s: upS, save: true,
            });
            setSaved(result.saved_to ?? null);
          })}
          disabled={busy || sameSign || downUs === 0 || upUs === 0}>
          Speichern
        </button>
      </div>
      {saved && (
        <p className="muted">
          Gespeichert nach {saved} — Server neu starten, danach heben und
          senken alle Zeichnungen den Stift damit.
        </p>
      )}
    </div>
  );
}
