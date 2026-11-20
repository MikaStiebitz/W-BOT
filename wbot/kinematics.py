"""Belt kinematics and the pre-distortion that makes FluidNC's naive model exact.

Two models live here:

``TrueModel``      what the machine physically does. The belt leaves the pulley
                   *tangentially*, wraps the pulley and hangs down on the outer
                   side, so the belt length (measured to the motor) is

                       L(P) = sqrt(D^2 - r^2) + r * (pi - alpha - beta)  [+ const]
                       D = |P - A|,  alpha = atan2(v_y, v_x),  beta = acos(r / D)

                   (mirrored for the right pulley). With r = 0 this degenerates
                   to the naive model.

``FirmwareModel``  what FluidNC's WallPlotter runs: belt length = distance from
                   the anchor *centre* to the pen, no wrap term. The wrap term
                   alone moves the pen by ~13 mm across this board.

Everything the motors do depends only on *belt-length changes*. So the exact
trick is not "correct a point" but "make the firmware's belt-length change equal
the true machine's belt-length change":

    L_fw(F) = L_fw(F0) + (L_true(P) - L_true(P0)) / scale         (per belt)

``(P0, F0)`` is the *reference*: the physical pen position P0 that corresponds
to the position F0 the firmware believes it is at. Solving the two circle
equations for F gives the pre-distorted firmware coordinate for any physical
target P (``Mapping.to_firmware``) and, with a Newton solve on the true model,
the physical position for any firmware coordinate (``Mapping.to_physical``).
This also absorbs an arbitrary power-up offset: it does not matter where the
firmware thinks it starts, only that (P0, F0) is a correct pair.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import Config

ArrayLike = np.ndarray | list | tuple


class KinematicsError(RuntimeError):
    pass


def _as_pts(p: ArrayLike) -> tuple[np.ndarray, bool]:
    a = np.asarray(p, dtype=float)
    single = a.ndim == 1
    return (a.reshape(1, 2) if single else a.reshape(-1, 2)), single


def _left_len_grad(v: np.ndarray, r: float) -> tuple[np.ndarray, np.ndarray]:
    """Belt length (without constant) and gradient wrt v = P - A for the *left* pulley."""
    vx, vy = v[:, 0], v[:, 1]
    d2 = vx * vx + vy * vy
    d = np.sqrt(d2)
    if np.any(d <= r * 1.001):
        raise KinematicsError("pen too close to a pulley")
    root = np.sqrt(d2 - r * r)
    alpha = np.arctan2(vy, vx)
    beta = np.arccos(r / d)
    length = root + r * (np.pi - alpha - beta)
    # dL = (root/D) dD - r dalpha
    dd_dx, dd_dy = vx / d, vy / d
    da_dx, da_dy = -vy / d2, vx / d2
    gx = (root / d) * dd_dx - r * da_dx
    gy = (root / d) * dd_dy - r * da_dy
    return length, np.stack([gx, gy], axis=-1)


@dataclass(frozen=True)
class TrueModel:
    anchor_left: tuple[float, float]
    anchor_right: tuple[float, float]
    pulley_r: float
    pen_offset: tuple[float, float] = (0.0, 0.0)

    def _gondola(self, pen: np.ndarray) -> np.ndarray:
        return pen - np.asarray(self.pen_offset)

    def lengths_and_jac(self, pen: ArrayLike) -> tuple[np.ndarray, np.ndarray]:
        """Absolute true belt lengths (N,2) and d(L)/d(pen) (N,2,2)."""
        p, _ = _as_pts(pen)
        g = self._gondola(p)
        vl = g - np.asarray(self.anchor_left)
        vr = g - np.asarray(self.anchor_right)
        ll, gl = _left_len_grad(vl, self.pulley_r)
        # right pulley = mirror image about the vertical axis
        vr_m = np.stack([-vr[:, 0], vr[:, 1]], axis=-1)
        lr, gr_m = _left_len_grad(vr_m, self.pulley_r)
        gr = np.stack([-gr_m[:, 0], gr_m[:, 1]], axis=-1)
        return np.stack([ll, lr], axis=-1), np.stack([gl, gr], axis=1)

    def lengths(self, pen: ArrayLike) -> np.ndarray:
        p, single = _as_pts(pen)
        l, _ = self.lengths_and_jac(p)
        return l[0] if single else l

    def position(self, lengths: ArrayLike, seed: ArrayLike | None = None,
                 tol: float = 1e-9, max_iter: int = 60) -> np.ndarray:
        """Pen position for absolute true belt lengths (Newton, analytic Jacobian)."""
        lt, single = _as_pts(lengths)
        if seed is None:
            fw = FirmwareModel(self.anchor_left, self.anchor_right)
            x = fw.position(lt) + np.asarray(self.pen_offset)
        else:
            x, _ = _as_pts(seed)
            x = x.copy()
        for _ in range(max_iter):
            cur, jac = self.lengths_and_jac(x)
            res = cur - lt
            if np.max(np.abs(res)) < tol:
                return x[0] if single else x
            step = np.linalg.solve(jac, res[..., None])[..., 0]
            # trust region: never jump more than 50 mm per iteration
            n = np.linalg.norm(step, axis=-1, keepdims=True)
            step = np.where(n > 50.0, step * 50.0 / np.maximum(n, 1e-12), step)
            x = x - step
        raise KinematicsError("true-model forward kinematics did not converge")


@dataclass(frozen=True)
class FirmwareModel:
    """FluidNC WallPlotter: belt length = distance anchor-centre -> point."""
    anchor_left: tuple[float, float]
    anchor_right: tuple[float, float]

    def lengths(self, pos: ArrayLike) -> np.ndarray:
        p, single = _as_pts(pos)
        l = np.stack([np.hypot(*(p - np.asarray(self.anchor_left)).T),
                      np.hypot(*(p - np.asarray(self.anchor_right)).T)], axis=-1)
        return l[0] if single else l

    def position(self, lengths: ArrayLike) -> np.ndarray:
        """Circle-circle intersection; the solution *below* the anchors."""
        l, single = _as_pts(lengths)
        al, ar = np.asarray(self.anchor_left, float), np.asarray(self.anchor_right, float)
        base = ar - al
        d = float(np.hypot(*base))
        u = base / d
        n = np.array([u[1], -u[0]])           # points "down" for left->right anchors
        a = (l[:, 0] ** 2 - l[:, 1] ** 2 + d * d) / (2 * d)
        h2 = l[:, 0] ** 2 - a ** 2
        if np.any(h2 < -1e-9):
            raise KinematicsError("belt lengths cannot meet (too short)")
        h = np.sqrt(np.maximum(h2, 0.0))
        out = al + a[:, None] * u + h[:, None] * n
        return out[0] if single else out


class Mapping:
    """Physical pen position <-> firmware (FluidNC) coordinate, given a reference."""

    def __init__(self, true: TrueModel, fw: FirmwareModel,
                 ref_phys: tuple[float, float], ref_fw: tuple[float, float],
                 scale: tuple[float, float] = (1.0, 1.0)):
        self.true, self.fw = true, fw
        self.scale = np.asarray(scale, float)
        self.ref_phys = np.asarray(ref_phys, float)
        self.ref_fw = np.asarray(ref_fw, float)
        self._lt0 = true.lengths(self.ref_phys)
        self._lf0 = fw.lengths(self.ref_fw)

    @classmethod
    def from_config(cls, cfg: Config, ref_phys: tuple[float, float],
                    ref_fw: tuple[float, float] | None = None) -> "Mapping":
        g = cfg.geometry
        r = 0.0 if g.model == "naive" else g.pulley_pitch_radius_mm
        true = TrueModel(g.anchor_left, g.anchor_right, r, g.pen_offset_mm)
        fw = FirmwareModel(cfg.fw_anchor_left, cfg.fw_anchor_right)
        return cls(true, fw, ref_phys, ref_fw if ref_fw is not None else ref_phys,
                   (g.belt_scale_left, g.belt_scale_right))

    # --- physical -> firmware ------------------------------------------------
    def to_firmware(self, phys: ArrayLike) -> np.ndarray:
        p, single = _as_pts(phys)
        lf = self._lf0 + (self.true.lengths(p) - self._lt0) / self.scale
        out = self.fw.position(lf)
        return out[0] if single else out

    # --- firmware -> physical ------------------------------------------------
    def to_physical(self, fw_pos: ArrayLike) -> np.ndarray:
        f, single = _as_pts(fw_pos)
        lt = self._lt0 + (self.fw.lengths(f) - self._lf0) * self.scale
        out = self.true.position(lt, seed=f)
        return out[0] if single else out

    # --- paths -----------------------------------------------------------------
    def path_to_firmware(self, points: ArrayLike, tolerance: float = 0.02,
                         max_chord: float = 25.0, min_chord: float = 0.5) -> np.ndarray:
        """Pre-distort a physical polyline, adding vertices where FluidNC's straight
        chord between two pre-distorted vertices would stray more than ``tolerance``
        from the intended straight physical line."""
        pts, _ = _as_pts(points)
        if len(pts) < 2:
            return self.to_firmware(pts)
        # start: split every segment so none is longer than max_chord
        verts = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            k = max(1, int(np.ceil(np.linalg.norm(b - a) / max_chord)))
            ts = np.linspace(0.0, 1.0, k + 1)[1:]
            verts.extend(a + t * (b - a) for t in ts)
        v = np.asarray(verts)
        for _ in range(14):                      # iterative midpoint refinement (vectorised)
            a, b = v[:-1], v[1:]
            mid = (a + b) / 2
            fa, fb, fm = self.to_firmware(a), self.to_firmware(b), self.to_firmware(mid)
            err = np.linalg.norm(fm - (fa + fb) / 2, axis=1)
            length = np.linalg.norm(b - a, axis=1)
            split = np.where((err > tolerance) & (length > 2 * min_chord))[0]
            if len(split) == 0:
                break
            v = np.insert(v, split + 1, mid[split], axis=0)
        return self.to_firmware(v)

    def unreachable_points(self, rect: tuple[float, float, float, float], n: int = 9) -> list[tuple[float, float]]:
        """Points of ``rect`` (xmin, ymin, xmax, ymax) the firmware cannot be told to go to.

        Happens when the reference pair (P0, F0) is far apart: the firmware's absolute belt
        lengths then differ so much from the real ones that FluidNC's two circles no longer
        intersect for part of the board."""
        xmin, ymin, xmax, ymax = rect
        bad: list[tuple[float, float]] = []
        for x in np.linspace(xmin, xmax, n):
            for y in np.linspace(ymin, ymax, max(3, n * 2 // 3)):
                try:
                    self.to_firmware((x, y))
                except KinematicsError:
                    bad.append((float(x), float(y)))
        return bad

    def distortion_at(self, phys: ArrayLike) -> np.ndarray:
        """Firmware coordinate minus physical coordinate (how much we pre-distort)."""
        p, single = _as_pts(phys)
        d = self.to_firmware(p) - p
        return d[0] if single else d


def mapping_for(cfg: Config, ref_phys: tuple[float, float],
                ref_fw: tuple[float, float] | None = None) -> Mapping:
    return Mapping.from_config(cfg, ref_phys, ref_fw)


def uncompensated_error(cfg: Config, points: ArrayLike,
                        ref: tuple[float, float] | None = None) -> np.ndarray:
    """How far (mm) the pen would land from the target *without* pre-distortion,
    if the machine were referenced at ``ref`` (default: board centre)."""
    ref = ref or (cfg.board.width_mm / 2, cfg.board.height_mm / 2)
    m = Mapping.from_config(cfg, ref)
    p, _ = _as_pts(points)
    return np.linalg.norm(m.to_physical(p) - p, axis=1)
