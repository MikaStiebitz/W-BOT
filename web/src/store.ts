import { create } from "zustand";
import { api, ws } from "./api";
import type {
  BoardConfig, CalibrationState, Heatmap, LiveStatus, LiveStroke, Mode,
  PathData, PipelineResult, Status,
} from "./types";

interface AppStore {
  // -- connection ------------------------------------------------------
  config: BoardConfig | null;
  status: Status | null;
  connected: boolean;
  error: string | null;

  // -- board view ------------------------------------------------------
  safeArea: number[][][];
  heatmap: Heatmap | null;
  showHeatmap: boolean;
  showSafeArea: boolean;
  showTravel: boolean;
  plannedPaths: PathData[];
  drawnStrokes: LiveStroke[];

  // -- ui --------------------------------------------------------------
  mode: Mode;
  pipeline: PipelineResult | null;
  busy: boolean;

  // -- live ------------------------------------------------------------
  live: LiveStatus | null;
  liveActive: boolean;

  // -- calibration -----------------------------------------------------
  calibration: CalibrationState | null;

  // -- actions ---------------------------------------------------------
  init: () => Promise<void>;
  setMode: (mode: Mode) => void;
  setError: (error: string | null) => void;
  setBusy: (busy: boolean) => void;
  refreshStatus: () => Promise<void>;
  loadHeatmap: () => Promise<void>;
  toggleHeatmap: () => void;
  toggleSafeArea: () => void;
  toggleTravel: () => void;
  setPipeline: (result: PipelineResult | null) => void;
  setCalibration: (state: CalibrationState | null) => void;
  setPlannedPaths: (paths: PathData[]) => void;
  run: <T>(action: () => Promise<T>) => Promise<T | undefined>;
}

export const useStore = create<AppStore>((set, get) => ({
  config: null,
  status: null,
  connected: false,
  error: null,

  safeArea: [],
  heatmap: null,
  showHeatmap: false,
  showSafeArea: true,
  showTravel: true,
  plannedPaths: [],
  drawnStrokes: [],

  mode: "image",
  pipeline: null,
  busy: false,

  live: null,
  liveActive: false,

  calibration: null,

  async init() {
    try {
      const [config, status, safe] = await Promise.all([
        api.config(), api.status(), api.safeArea(),
      ]);
      set({ config, status, safeArea: safe.polygon, connected: status.connected });
    } catch (err) {
      set({ error: `Verbindung zum Backend fehlgeschlagen: ${(err as Error).message}` });
    }

    ws.on((frame) => {
      const { kind, payload } = frame;
      if (kind === "hello") {
        const hello = payload as { status: Status; safe_area: number[][][] };
        set({ status: hello.status, safeArea: hello.safe_area, connected: true });
        return;
      }
      if (kind === "status") {
        // Fold the high-rate controller report into the cached snapshot so the
        // board view has a fresh position without a REST round trip.
        const previous = get().status;
        if (!previous) return;
        const p = payload as { x: number; y: number; pen_down: boolean; color: number; feed: number };
        set({
          status: {
            ...previous,
            position: { x: p.x, y: p.y },
            pen_down: p.pen_down,
            color: p.color,
            feed: p.feed,
          },
        });
        return;
      }
      if (kind === "state" || kind === "job_started" || kind === "job_finished"
          || kind === "job_cancelled" || kind === "paused" || kind === "resumed"
          || kind === "alarm_cleared" || kind === "connected") {
        void get().refreshStatus();
        return;
      }
      if (kind === "progress") {
        const previous = get().status;
        if (previous) {
          set({
            status: {
              ...previous,
              progress: payload as unknown as Status["progress"],
            },
          });
        }
        return;
      }
      if (kind === "alarm" || kind === "job_failed" || kind === "disconnected"
          || kind === "live_error") {
        set({ error: String(payload.message ?? payload.reason ?? kind) });
        void get().refreshStatus();
        return;
      }
      if (kind === "estop") {
        set({ error: "Not-Halt ausgelöst" });
        void get().refreshStatus();
        return;
      }
      if (kind === "live_started") {
        set({ liveActive: true, live: payload as unknown as LiveStatus });
        return;
      }
      if (kind === "live_stopped") {
        set({ liveActive: false, live: payload as unknown as LiveStatus });
        return;
      }
      if (kind === "live_status") {
        set({ live: payload as unknown as LiveStatus });
        return;
      }
      if (kind === "live_blocked") {
        set({ error: `Ausserhalb des Zeichenbereichs: ${payload.reason}` });
        return;
      }
      if (kind === "live_stroke_finished") {
        void api.liveStrokes().then((r) => set({ drawnStrokes: r.strokes }));
      }
    });
    ws.connect();

    // Fallback poll: the socket carries everything, but a missed reconnect
    // must not leave the UI showing a stale machine state indefinitely.
    window.setInterval(() => {
      if (!ws.isOpen) void get().refreshStatus();
    }, 3000);
  },

  setMode: (mode) => set({ mode }),
  setError: (error) => set({ error }),
  setBusy: (busy) => set({ busy }),

  async refreshStatus() {
    try {
      const status = await api.status();
      set({ status, connected: status.connected });
    } catch {
      set({ connected: false });
    }
  },

  async loadHeatmap() {
    if (get().heatmap) return;
    try {
      set({ heatmap: await api.heatmap(25) });
    } catch (err) {
      set({ error: (err as Error).message });
    }
  },

  toggleHeatmap() {
    const next = !get().showHeatmap;
    set({ showHeatmap: next });
    if (next) void get().loadHeatmap();
  },
  toggleSafeArea: () => set({ showSafeArea: !get().showSafeArea }),
  toggleTravel: () => set({ showTravel: !get().showTravel }),

  setPipeline: (pipeline) =>
    set({ pipeline, plannedPaths: pipeline?.paths ?? [] }),
  setCalibration: (calibration) => set({ calibration }),
  setPlannedPaths: (plannedPaths) => set({ plannedPaths }),

  async run(action) {
    set({ busy: true, error: null });
    try {
      return await action();
    } catch (err) {
      set({ error: (err as Error).message });
      return undefined;
    } finally {
      set({ busy: false });
    }
  },
}));
