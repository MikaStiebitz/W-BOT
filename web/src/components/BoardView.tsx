import { useCallback, useEffect, useRef, useState } from "react";
import { api, ws } from "../api";
import { useStore } from "../store";
import type { Point } from "../types";

/**
 * The board, drawn to a single canvas.
 *
 * Everything is one canvas rather than DOM nodes per path: a traced photo has
 * thousands of polylines and the browser would collapse trying to lay out an
 * SVG element for each. Redraws are driven by requestAnimationFrame so a
 * 12 Hz status feed and a 60 Hz mouse never queue up behind each other.
 */
export function BoardView() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 900, height: 600 });
  const cursorRef = useRef<Point | null>(null);
  const drawingRef = useRef(false);
  const frameRef = useRef(0);

  const {
    config, status, safeArea, heatmap, showHeatmap, showSafeArea, showTravel,
    plannedPaths, drawnStrokes, mode, live, liveActive,
  } = useStore();

  // -- responsive sizing -------------------------------------------------
  useEffect(() => {
    const element = wrapRef.current;
    if (!element) return;
    const observer = new ResizeObserver(() => {
      const rect = element.getBoundingClientRect();
      setSize({ width: Math.max(rect.width, 200), height: Math.max(rect.height, 150) });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const boardWidth = config?.board.width_mm ?? 1500;
  const boardHeight = config?.board.height_mm ?? 1000;

  /** Board millimetres -> canvas pixels (Y flipped: the board grows upward). */
  const transform = useCallback(() => {
    const pad = 28;
    const scale = Math.min(
      (size.width - pad * 2) / boardWidth,
      (size.height - pad * 2) / boardHeight,
    );
    const offsetX = (size.width - boardWidth * scale) / 2;
    const offsetY = (size.height - boardHeight * scale) / 2;
    return {
      scale,
      toPx: (x: number, y: number): [number, number] => [
        offsetX + x * scale,
        offsetY + (boardHeight - y) * scale,
      ],
      toMm: (px: number, py: number): [number, number] => [
        (px - offsetX) / scale,
        boardHeight - (py - offsetY) / scale,
      ],
    };
  }, [size, boardWidth, boardHeight]);

  // Keep the backing store in step with the CSS size here rather than inside
  // the animation loop: requestAnimationFrame does not fire in a hidden tab,
  // and a canvas left at its default 300x150 would be stretched and blurry the
  // moment the tab became visible again.
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(size.width * dpr);
    canvas.height = Math.round(size.height * dpr);
  }, [size]);

  // -- rendering ---------------------------------------------------------
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const render = () => {
      const dpr = window.devicePixelRatio || 1;
      if (canvas.width !== Math.round(size.width * dpr)) {
        canvas.width = Math.round(size.width * dpr);
        canvas.height = Math.round(size.height * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, size.width, size.height);

      const { scale, toPx } = transform();
      const colors = config?.colors.map((c) => c.hex) ?? ["#111", "#d33", "#15c"];

      // board
      const [bx, by] = toPx(0, boardHeight);
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(bx, by, boardWidth * scale, boardHeight * scale);
      ctx.strokeStyle = "#8a94a6";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(bx, by, boardWidth * scale, boardHeight * scale);

      // heatmap
      if (showHeatmap && heatmap) {
        const cellW = ((heatmap.x[1] ?? 25) - (heatmap.x[0] ?? 0)) * scale;
        const cellH = ((heatmap.y[1] ?? 25) - (heatmap.y[0] ?? 0)) * scale;
        for (let j = 0; j < heatmap.y.length; j++) {
          for (let i = 0; i < heatmap.x.length; i++) {
            const amp = heatmap.error_amplification[j][i];
            const tension = heatmap.min_tension[j][i];
            const feasible = heatmap.feasible[j][i];
            const [px, py] = toPx(heatmap.x[i], heatmap.y[j]);
            if (!feasible) {
              ctx.fillStyle = "rgba(220, 40, 40, 0.28)";
            } else {
              // Green = accurate and well tensioned, amber = getting worse.
              const bad = Math.min(Math.max((amp - 1) / 2.5, 0), 1);
              const slack = Math.min(Math.max((0.9 - tension) / 0.9, 0), 1);
              const severity = Math.max(bad, slack * 0.7);
              const hue = 120 - severity * 110;
              ctx.fillStyle = `hsla(${hue}, 75%, 50%, 0.30)`;
            }
            ctx.fillRect(px - cellW / 2, py - cellH / 2, cellW + 1, cellH + 1);
          }
        }
      }

      // safe area
      if (showSafeArea && safeArea.length) {
        ctx.strokeStyle = "#2e7d32";
        ctx.setLineDash([7, 5]);
        ctx.lineWidth = 1.5;
        for (const ring of safeArea) {
          ctx.beginPath();
          ring.forEach(([x, y], index) => {
            const [px, py] = toPx(x, y);
            index === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
          });
          ctx.closePath();
          ctx.stroke();
        }
        ctx.setLineDash([]);
      }

      // planned paths
      if (plannedPaths.length) {
        const strokeWidth = Math.max((config?.marker_line_width_mm ?? 2) * scale, 0.8);
        let previousEnd: Point | null = null;
        for (const path of plannedPaths) {
          if (path.points.length < 2) continue;
          if (showTravel && previousEnd) {
            ctx.strokeStyle = "rgba(120, 140, 170, 0.35)";
            ctx.lineWidth = 0.7;
            ctx.setLineDash([3, 4]);
            ctx.beginPath();
            ctx.moveTo(...toPx(previousEnd[0], previousEnd[1]));
            ctx.lineTo(...toPx(path.points[0][0], path.points[0][1]));
            ctx.stroke();
            ctx.setLineDash([]);
          }
          ctx.strokeStyle = colors[path.color] ?? "#111";
          ctx.globalAlpha = 0.5;
          ctx.lineWidth = strokeWidth;
          ctx.lineCap = "round";
          ctx.lineJoin = "round";
          ctx.beginPath();
          path.points.forEach(([x, y], index) => {
            const [px, py] = toPx(x, y);
            index === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
          });
          if (path.closed) ctx.closePath();
          ctx.stroke();
          ctx.globalAlpha = 1;
          previousEnd = path.points[path.points.length - 1];
        }
      }

      // strokes already committed to the board
      for (const stroke of drawnStrokes) {
        if (stroke.points.length < 2) continue;
        ctx.strokeStyle = colors[stroke.color] ?? "#111";
        ctx.lineWidth = Math.max((config?.marker_line_width_mm ?? 2) * scale, 1);
        ctx.lineCap = "round";
        ctx.beginPath();
        stroke.points.forEach(([x, y], index) => {
          const [px, py] = toPx(x, y);
          index === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
        });
        ctx.stroke();
      }

      // live: the queue the machine has not caught up with yet
      if (live && live.pending.length > 1) {
        ctx.strokeStyle = "rgba(30, 90, 200, 0.45)";
        ctx.lineWidth = 2;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        live.pending.forEach(([x, y], index) => {
          const [px, py] = toPx(x, y);
          index === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
        });
        ctx.stroke();
        ctx.setLineDash([]);
      }

      // the mouse cursor, so the lag against the gondola is visible
      if (liveActive && cursorRef.current) {
        const [px, py] = toPx(cursorRef.current[0], cursorRef.current[1]);
        ctx.strokeStyle = "rgba(30, 90, 200, 0.85)";
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.arc(px, py, 7, 0, Math.PI * 2);
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(px - 11, py); ctx.lineTo(px + 11, py);
        ctx.moveTo(px, py - 11); ctx.lineTo(px, py + 11);
        ctx.stroke();
      }

      // the gondola itself
      if (status) {
        const [px, py] = toPx(status.position.x, status.position.y);
        // belts
        if (config) {
          ctx.strokeStyle = "rgba(150, 160, 175, 0.55)";
          ctx.lineWidth = 1;
          for (const anchor of [config.geometry.anchor_left, config.geometry.anchor_right]) {
            const [ax, ay] = toPx(anchor[0], anchor[1]);
            ctx.beginPath();
            ctx.moveTo(ax, ay);
            ctx.lineTo(px, py);
            ctx.stroke();
            ctx.fillStyle = "#6b7280";
            ctx.beginPath();
            ctx.arc(ax, ay, 4, 0, Math.PI * 2);
            ctx.fill();
          }
        }
        const penDown = status.pen_down;
        ctx.fillStyle = penDown
          ? (config?.colors[status.color]?.hex ?? "#111")
          : "rgba(255,255,255,0.9)";
        ctx.strokeStyle = "#1f2937";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(px, py, penDown ? 7 : 9, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }

      frameRef.current = requestAnimationFrame(render);
    };

    // Paint once synchronously so the board is correct even before the first
    // animation frame, then keep going with rAF.
    render();
    return () => cancelAnimationFrame(frameRef.current);
  }, [size, transform, config, status, safeArea, heatmap, showHeatmap,
      showSafeArea, showTravel, plannedPaths, drawnStrokes, live, liveActive,
      boardWidth, boardHeight]);

  // -- pointer handling --------------------------------------------------
  const toBoard = useCallback((event: React.PointerEvent): Point => {
    const rect = canvasRef.current!.getBoundingClientRect();
    return transform().toMm(event.clientX - rect.left, event.clientY - rect.top);
  }, [transform]);

  const onPointerMove = (event: React.PointerEvent) => {
    const [x, y] = toBoard(event);
    cursorRef.current = [x, y];
    if (liveActive) ws.send("cursor", { x, y });
  };

  const onPointerDown = (event: React.PointerEvent) => {
    const [x, y] = toBoard(event);
    cursorRef.current = [x, y];
    (event.target as Element).setPointerCapture(event.pointerId);
    if (liveActive) {
      drawingRef.current = true;
      ws.send("cursor", { x, y });
      ws.send("drawing", { drawing: true });
    } else if (mode === "manual") {
      void useStore.getState().run(() => api.move(x, y));
    }
  };

  const onPointerUp = (event: React.PointerEvent) => {
    (event.target as Element).releasePointerCapture?.(event.pointerId);
    if (liveActive && drawingRef.current) {
      drawingRef.current = false;
      ws.send("drawing", { drawing: false });
    }
  };

  const onPointerLeave = () => {
    if (liveActive && drawingRef.current) {
      drawingRef.current = false;
      ws.send("drawing", { drawing: false });
    }
    cursorRef.current = null;
  };

  const cursorStyle = liveActive ? "crosshair" : mode === "manual" ? "pointer" : "default";

  return (
    <div className="board-wrap" ref={wrapRef}>
      <canvas
        ref={canvasRef}
        style={{ width: size.width, height: size.height, cursor: cursorStyle,
                 touchAction: "none" }}
        onPointerMove={onPointerMove}
        onPointerDown={onPointerDown}
        onPointerUp={onPointerUp}
        onPointerLeave={onPointerLeave}
      />
      <div className="board-overlays">
        <label>
          <input type="checkbox" checked={showSafeArea}
                 onChange={() => useStore.getState().toggleSafeArea()} />
          Sicherer Bereich
        </label>
        <label>
          <input type="checkbox" checked={showHeatmap}
                 onChange={() => useStore.getState().toggleHeatmap()} />
          Genauigkeits-Heatmap
        </label>
        <label>
          <input type="checkbox" checked={showTravel}
                 onChange={() => useStore.getState().toggleTravel()} />
          Leerfahrten
        </label>
      </div>
    </div>
  );
}
