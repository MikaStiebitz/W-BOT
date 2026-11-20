"""Measure a continuous-rotation servo so it can be driven by the clock.

A continuous servo has no feedback, so the only way to know how far a burst
turns it is to run one and look. This collects those observations and turns
them into :class:`~wbbot.core.continuous_servo.ContinuousServoParams`.

The spread across repeated runs **is** the uncertainty figure — it is measured
here rather than assumed, because a guessed uncertainty is what decides how
many pen cycles the machine survives before it refuses to move, and guessing
it low is the failure that ends with a broken linkage.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean, pstdev

from ..config import MachineConfig
from ..core.continuous_servo import MIN_BURST_S, ContinuousServoParams

__all__ = ["TimingSample", "ContinuousServoCalibrator"]

#: Never report an uncertainty below this, however tidy the samples look.
#: Two runs that happen to agree do not prove the servo is repeatable, and the
#: cost of being wrong here is asymmetric.
MIN_UNCERTAINTY = 0.08

#: Feed for the two edges of a burst, in axis units per minute.
#:
#: Both edges must be as close to instantaneous as the controller allows: the
#: pulse is already off neutral while the axis ramps, so a slow edge is time
#: the servo spends turning outside the dwell. This has to stay at or below
#: the servo axis ceiling in the generated FluidNC config, or the controller
#: silently clips it and the edges stretch again.
EDGE_FEED = 600000.0


@dataclass(frozen=True)
class TimingSample:
    direction: int          # +1 or -1
    duration_s: float
    measured_deg: float     # magnitude of the observed rotation

    @property
    def deg_per_s(self) -> float:
        return self.measured_deg / self.duration_s


@dataclass
class ContinuousServoCalibrator:
    """Interactive measurement of one continuous-rotation servo."""

    cfg: MachineConfig
    pulse_offset_us: float = 100.0
    budget_deg: float = 90.0
    reference_overdrive_deg: float = 0.0
    samples: list[TimingSample] = field(default_factory=list)

    # ------------------------------------------------------------------
    # driving
    # ------------------------------------------------------------------

    @property
    def us_per_axis_unit(self) -> float:
        """How many microseconds of pulse one axis unit is worth.

        FluidNC maps the axis range onto the pulse window, so commanding a
        pulse means commanding the axis value that lands on it.
        """
        pen = self.cfg.servo.pen
        span = pen.limit_max - pen.limit_min
        return (pen.max_pulse_us - pen.min_pulse_us) / span

    def axis_value(self, offset_us: float) -> float:
        """Axis value that produces ``offset_us`` away from neutral."""
        pen = self.cfg.servo.pen
        centre = (pen.limit_min + pen.limit_max) / 2.0
        return centre + offset_us / self.us_per_axis_unit

    def burst_lines(self, direction: int, duration_s: float) -> list[str]:
        """G-code for one timed burst: off neutral, hold, back to neutral."""
        if duration_s < MIN_BURST_S:
            raise ValueError(
                f"{duration_s * 1000:.0f} ms is below the "
                f"{MIN_BURST_S * 1000:.0f} ms floor where planner jitter "
                f"dominates the burst")
        pen = self.cfg.servo.pen
        sign = 1 if direction >= 0 else -1
        moving = self.axis_value(self.pulse_offset_us * sign)
        neutral = self.axis_value(0.0)
        # Deliberately NOT servo.feed_units_min. That feed is for pen moves,
        # where a gentle ramp is wanted; here it would stretch each edge of the
        # burst into a half-second slope during which the pulse is already off
        # neutral and the servo already turning. The burst has to be a
        # rectangle, so both edges run at the axis ceiling and the dwell is the
        # only part that lasts.
        return [
            f"G1 {pen.axis}{moving:.3f} F{EDGE_FEED:.0f}",
            f"G4 P{duration_s:.3f}",
            f"G1 {pen.axis}{neutral:.3f} F{EDGE_FEED:.0f}",
        ]

    # ------------------------------------------------------------------
    # measuring
    # ------------------------------------------------------------------

    def record(self, direction: int, duration_s: float,
               measured_deg: float) -> TimingSample:
        if duration_s <= 0:
            raise ValueError("duration_s must be positive")
        if measured_deg <= 0:
            raise ValueError(
                "measured_deg is the size of the rotation you observed, so it "
                "must be positive — the direction is a separate field")
        sample = TimingSample(1 if direction >= 0 else -1,
                              float(duration_s), float(measured_deg))
        self.samples.append(sample)
        return sample

    def clear(self) -> None:
        self.samples.clear()

    def _for(self, direction: int) -> list[TimingSample]:
        return [s for s in self.samples if s.direction == direction]

    def fit(self, direction: int) -> tuple[float, float] | None:
        """Least-squares ``(edge_deg, deg_per_s)`` for one direction.

        A burst turns ``edge + speed * dwell``: the edges contribute a fixed
        rotation because the axis ramps to the offset pulse and back with the
        servo already running. Two dwells that differ separate the two terms;
        samples all taken at the same dwell cannot, and then the edge is
        assumed to be zero, which is the old, wrong model.
        """
        samples = self._for(direction)
        if not samples:
            return None
        times = [s.duration_s for s in samples]
        angles = [s.measured_deg for s in samples]
        if len(samples) < 2 or max(times) - min(times) < 1e-6:
            return (0.0, mean(a / t for a, t in zip(angles, times)))
        t_bar, a_bar = mean(times), mean(angles)
        denom = sum((t - t_bar) ** 2 for t in times)
        slope = sum((t - t_bar) * (a - a_bar)
                    for t, a in zip(times, angles)) / denom
        if slope <= 0:
            # More dwell produced less rotation: the samples disagree, so fall
            # back rather than hand back a negative speed.
            return (0.0, mean(a / t for a, t in zip(angles, times)))
        return (max(a_bar - slope * t_bar, 0.0), slope)

    def speed(self, direction: int) -> float | None:
        fitted = self.fit(direction)
        return fitted[1] if fitted else None

    def edge_deg(self, direction: int) -> float | None:
        fitted = self.fit(direction)
        return fitted[0] if fitted else None

    def spread(self, direction: int) -> float | None:
        """How badly the fitted model misses the samples, relatively.

        Comparing raw deg/s figures would call a perfectly consistent servo
        inconsistent, because a short burst legitimately has a higher apparent
        rate than a long one -- the edges are a bigger share of it. The
        residual against ``edge + speed * dwell`` is the honest measure.
        """
        samples = self._for(direction)
        fitted = self.fit(direction)
        if len(samples) < 2 or fitted is None:
            return None
        edge, speed = fitted
        errors = [abs(s.measured_deg - (edge + speed * s.duration_s))
                  / s.measured_deg for s in samples if s.measured_deg]
        return pstdev(errors) + mean(errors) if errors else None

    #: An uncertainty is a fraction of the speed, so it cannot reach 1.0 --
    #: that would mean the servo might not move at all, or twice as far.
    #: Measurements that contradict each other can compute one, and it used to
    #: escape as a bare "uncertainty must be a fraction below 1.0" from the
    #: params object. Capped and reported here instead: the honest answer is
    #: "these readings disagree", not a validation error.
    MAX_UNCERTAINTY = 0.9

    @property
    def uncertainty(self) -> float:
        """Worst relative spread seen, floored — never a flattering number."""
        spreads = [s for s in (self.spread(1), self.spread(-1)) if s is not None]
        worst = max([MIN_UNCERTAINTY, *spreads]) if spreads else MIN_UNCERTAINTY
        return min(worst, self.MAX_UNCERTAINTY)

    def problems(self) -> list[str]:
        out: list[str] = []
        if self.uncertainty >= self.MAX_UNCERTAINTY:
            out.append(
                "the measurements contradict each other -- no single speed "
                "fits them all. Check each rotation was read off correctly, "
                "or clear them and start again")
        for direction, label in ((1, "positive"), (-1, "negative")):
            n = len(self._for(direction))
            if n == 0:
                out.append(f"no measurement yet in the {label} direction")
            elif n == 1:
                out.append(
                    f"only one measurement in the {label} direction — a second "
                    f"is what turns a number into an uncertainty")
            else:
                times = {round(s.duration_s, 3) for s in self._for(direction)}
                if len(times) < 2:
                    out.append(
                        f"every {label} measurement used the same dwell, so "
                        f"the fixed rotation from the burst edges cannot be "
                        f"separated from the speed — repeat one at a clearly "
                        f"different duration")
        return out

    def result(self) -> ContinuousServoParams | None:
        """Parameters, or None while a direction is still unmeasured."""
        forward, backward = self.speed(1), self.speed(-1)
        if forward is None or backward is None:
            return None
        return ContinuousServoParams(
            pulse_offset_us=self.pulse_offset_us,
            deg_per_s_positive=forward,
            deg_per_s_negative=backward,
            edge_deg_positive=self.edge_deg(1) or 0.0,
            edge_deg_negative=self.edge_deg(-1) or 0.0,
            uncertainty=self.uncertainty,
            budget_deg=self.budget_deg,
            reference_overdrive_deg=self.reference_overdrive_deg,
        )

    # ------------------------------------------------------------------
    # reporting
    # ------------------------------------------------------------------

    def cycles_available(self, lift_deg: float = 20.0) -> int | None:
        """How many pen up-down cycles fit in the budget without referencing.

        The single most useful number here: it says plainly whether dead
        reckoning can carry a job on its own. It cannot, which is why
        ``reference_overdrive_deg`` exists.
        """
        params = self.result()
        if params is None:
            return None
        from ..core.continuous_servo import (ContinuousServo,
                                             ServoTravelExhausted)
        servo, cycles = ContinuousServo(params), 0
        try:
            while cycles < 10_000:
                servo.move(lift_deg)
                servo.move(-lift_deg)
                cycles += 1
        except ServoTravelExhausted:
            pass
        return cycles

    def to_dict(self) -> dict:
        params = self.result()
        return {
            "pulse_offset_us": self.pulse_offset_us,
            "budget_deg": self.budget_deg,
            "reference_overdrive_deg": self.reference_overdrive_deg,
            "samples": [
                {"direction": s.direction, "duration_s": round(s.duration_s, 3),
                 "measured_deg": round(s.measured_deg, 1),
                 "deg_per_s": round(s.deg_per_s, 2)}
                for s in self.samples
            ],
            "deg_per_s_positive": (round(self.speed(1), 2)
                                   if self.speed(1) else None),
            "deg_per_s_negative": (round(self.speed(-1), 2)
                                   if self.speed(-1) else None),
            "edge_deg_positive": (round(self.edge_deg(1), 2)
                                  if self.edge_deg(1) is not None else None),
            "edge_deg_negative": (round(self.edge_deg(-1), 2)
                                  if self.edge_deg(-1) is not None else None),
            "uncertainty": round(self.uncertainty, 3),
            "complete": params is not None,
            "problems": self.problems(),
            "cycles_available": self.cycles_available(),
        }

    def to_yaml_dict(self) -> dict:
        """The block to merge into ``calibration.yaml``."""
        params = self.result()
        if params is None:
            raise RuntimeError("both directions must be measured first")
        return {
            "servo": {
                "pen": {
                    "continuous": {
                        "pulse_offset_us": round(params.pulse_offset_us, 1),
                        "deg_per_s_positive": round(params.deg_per_s_positive, 2),
                        "deg_per_s_negative": round(params.deg_per_s_negative, 2),
                        "edge_deg_positive": round(params.edge_deg_positive, 2),
                        "edge_deg_negative": round(params.edge_deg_negative, 2),
                        "uncertainty": round(params.uncertainty, 3),
                        "budget_deg": round(params.budget_deg, 1),
                        "reference_overdrive_deg": round(
                            params.reference_overdrive_deg, 1),
                    }
                }
            }
        }
