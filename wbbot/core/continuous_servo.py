"""Timed, dead-reckoned control of a continuous-rotation servo.

A continuous-rotation servo reads pulse width as **speed**, not angle: 1500 us
is stop, and anything else runs until the pulse changes. It has no feedback
potentiometer, so nothing can ask it where it is. FluidNC only ships a
positional servo driver (``RcServo`` sets a pulse and assumes the horn stays
there), which is why one of these cannot simply be configured in.

This module is the stopgap for a machine whose pen lift has the wrong servo
fitted: it converts "move the pen by N degrees" into a burst -- command an
off-neutral pulse, hold it for a measured time, return to neutral -- and keeps
track of where the horn probably is.

**It is dead reckoning, and it is honest about that.** Rather than tracking a
single estimated angle, :class:`ContinuousServo` tracks an *interval* that the
true angle is believed to lie in. Every burst widens the interval by the speed
uncertainty, because a servo with no feedback cannot report what it actually
did. A move is refused when the **pessimistic** edge of that interval would
leave the safe band -- not when the midpoint would. The estimate therefore
errs towards stopping early rather than towards driving a linkage into its
stop, which is the only bias worth having when the failure mode is broken
parts.

The interval only ever grows. :meth:`ContinuousServo.reset` collapses it, and
is the operator saying "the horn is visually at the rest position" -- the one
piece of feedback available. Without it the servo eventually refuses to move,
by design: an estimate that has drifted beyond usefulness should stop the
machine, not keep pretending.

Nothing here replaces a positional servo. It buys time until one is fitted.
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "ContinuousServoParams",
    "Burst",
    "ContinuousServo",
    "ServoTravelExhausted",
    "MIN_BURST_S",
]

#: Below this, the planner's own timing jitter dominates the burst.
#:
#: A burst is three G-code lines -- offset, dwell, neutral -- travelling over
#: serial and through FluidNC's planner. Scheduling and transport jitter is in
#: the low milliseconds, so a burst of a few tens of milliseconds carries a
#: double-digit percentage error. Refusing to plan one at all is better than
#: pretending a 15 ms dwell means anything.
MIN_BURST_S = 0.040


class ServoTravelExhausted(RuntimeError):
    """The dead-reckoned interval no longer fits inside the safe band."""


@dataclass(frozen=True)
class ContinuousServoParams:
    """Measured behaviour of one continuous-rotation servo.

    ``deg_per_s_*`` must be **measured**, not taken from a datasheet: rotation
    speed depends on the unit, its load and its supply voltage, and the two
    directions are rarely equal.
    """

    #: Pulse offset from neutral used for every burst, in microseconds.
    #: Small is better: slower rotation makes each millisecond of timing error
    #: worth fewer degrees. It does not reduce torque -- a continuous servo
    #: delivers near-stall torque at any speed -- so it does not make hitting
    #: a stop safe, only less likely.
    pulse_offset_us: float

    #: Degrees per second at ``pulse_offset_us``, one per direction.
    deg_per_s_positive: float
    deg_per_s_negative: float

    #: Degrees contributed by the two edges of a burst, one per direction.
    #:
    #: A burst is not a rectangle. The axis has to ramp to the offset pulse and
    #: back, and the servo is already turning while it does -- so every burst
    #: carries a fixed rotation on top of the dwell, whatever the dwell is.
    #: Measured on the machine: about 69 ms of edge for a 200 ms dwell, which
    #: is why a 50 ms burst turned far more than "speed x time" predicted.
    #:
    #: Rotation is therefore ``edge_deg + deg_per_s * dwell``, and the dwell
    #: for a wanted angle is ``(angle - edge_deg) / deg_per_s``.
    edge_deg_positive: float = 0.0
    edge_deg_negative: float = 0.0

    #: Fractional speed uncertainty, e.g. 0.25 for +/-25 %. This is what the
    #: interval widens by, so it should be generous rather than flattering.
    uncertainty: float = 0.25

    #: The horn may never be believed to be outside +/-this, in degrees.
    budget_deg: float = 90.0

    #: Pause after each burst so the horn has stopped before the next command.
    settle_s: float = 0.10

    #: Extra rotation commanded when driving to the physical reference, in
    #: degrees. Dead reckoning alone runs out after a handful of pen cycles
    #: (see the tests), so it has to be re-referenced against something real.
    #: A plotter has exactly one such thing: the board. Driving the pen down
    #: with a little more rotation than the geometry needs presses it against
    #: the surface and lets the mechanism define the position instead of the
    #: clock -- after which the interval can legitimately collapse.
    #:
    #: This only works if the pen mount is compliant enough to absorb the
    #: overdrive. A continuous servo delivers near-stall torque at any speed,
    #: so a rigid linkage would take the whole of it. Zero disables
    #: referencing, and then the servo simply stops working after a few
    #: cycles -- which is the correct behaviour, not a regression.
    reference_overdrive_deg: float = 0.0

    def __post_init__(self) -> None:
        if self.pulse_offset_us == 0:
            raise ValueError("pulse_offset_us must be non-zero: a neutral "
                             "pulse never moves a continuous servo")
        for name in ("deg_per_s_positive", "deg_per_s_negative"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive and measured")
        if not 0.0 <= self.uncertainty < 1.0:
            raise ValueError("uncertainty must be a fraction below 1.0")
        if self.budget_deg <= 0:
            raise ValueError("budget_deg must be positive")

    def speed(self, direction: int) -> float:
        """Nominal degrees per second in ``direction`` (+1 or -1)."""
        return (self.deg_per_s_positive if direction >= 0
                else self.deg_per_s_negative)

    def edge(self, direction: int) -> float:
        """Degrees the burst edges contribute in ``direction``."""
        return (self.edge_deg_positive if direction >= 0
                else self.edge_deg_negative)

    def smallest_move_deg(self, direction: int) -> float:
        """Smallest rotation this servo can be asked for in ``direction``.

        Nothing below the edge contribution is reachable: even a zero dwell
        still ramps out and back. Asking for less is not a small move, it is an
        impossible one.
        """
        return self.edge(direction) + self.speed(direction) * MIN_BURST_S


@dataclass(frozen=True)
class Burst:
    """One timed move: hold ``offset_us`` off neutral for ``duration_s``."""

    offset_us: float
    duration_s: float
    #: What the burst is intended to achieve, in degrees.
    nominal_deg: float
    #: Widest and narrowest rotation it could plausibly produce.
    min_deg: float
    max_deg: float

    @property
    def direction(self) -> int:
        return 1 if self.nominal_deg >= 0 else -1


@dataclass
class ContinuousServo:
    """Dead-reckoned position of a continuous-rotation servo.

    ``lo``/``hi`` bound where the horn is believed to be, in degrees from the
    rest position. They start equal and only ever spread apart.
    """

    params: ContinuousServoParams
    lo: float = 0.0
    hi: float = 0.0
    #: Bursts issued since the last reset -- useful for reporting drift.
    bursts: int = field(default=0)

    @property
    def estimate(self) -> float:
        """Midpoint of the interval. For display only; never for decisions."""
        return (self.lo + self.hi) / 2.0

    @property
    def uncertainty_deg(self) -> float:
        """How wide the interval has grown."""
        return self.hi - self.lo

    @property
    def headroom_deg(self) -> tuple[float, float]:
        """Degrees still available in each direction, worst case."""
        return (self.params.budget_deg + self.lo,
                self.params.budget_deg - self.hi)

    def reset(self) -> None:
        """Declare the horn to be at the rest position.

        This is the operator supplying the feedback the servo cannot: it
        collapses the interval to a point. Only call it having actually looked
        at the horn -- calling it to clear a refusal is how a linkage gets
        broken.
        """
        self.lo = self.hi = 0.0
        self.bursts = 0

    def plan(self, delta_deg: float) -> Burst:
        """Plan a burst that moves the horn by ``delta_deg``.

        Raises :class:`ServoTravelExhausted` if the pessimistic edge of the
        resulting interval would leave the safe band, or if the burst would be
        too short to time reliably.
        """
        if delta_deg == 0:
            raise ValueError("delta_deg must be non-zero")

        direction = 1 if delta_deg > 0 else -1
        speed = self.params.speed(direction)
        edge = self.params.edge(direction)
        # The edges turn the horn whatever the dwell is, so they come off the
        # angle before the dwell is worked out. Treating the burst as pure
        # speed x time is what made short moves overshoot wildly.
        duration = (abs(delta_deg) - edge) / speed

        if duration < MIN_BURST_S:
            floor = self.params.smallest_move_deg(direction)
            raise ServoTravelExhausted(
                f"{abs(delta_deg):.1f} deg is below this servo's smallest "
                f"reachable move of {floor:.1f} deg: the burst edges alone "
                f"turn it {edge:.1f} deg, and the dwell cannot go under "
                f"{MIN_BURST_S * 1000:.0f} ms without planner jitter dominating. "
                f"Use a smaller pulse_offset_us so the servo turns more slowly.")

        spread = self.params.uncertainty
        nominal = edge + duration * speed
        travel_min = nominal * (1.0 - spread) * direction
        travel_max = nominal * (1.0 + spread) * direction
        # Ordered by value, not by which is the "larger" rotation: for a
        # negative move the more-negative figure is the lower bound.
        low, high = sorted((travel_min, travel_max))

        new_lo, new_hi = self.lo + low, self.hi + high
        budget = self.params.budget_deg
        if new_lo < -budget or new_hi > budget:
            raise ServoTravelExhausted(
                f"after this move the horn could be anywhere in "
                f"[{new_lo:.1f}, {new_hi:.1f}] deg, which leaves the "
                f"+/-{budget:.0f} deg band. The estimate has drifted "
                f"{self.uncertainty_deg:.1f} deg wide over {self.bursts} "
                f"bursts -- check the horn by eye and reset the estimate, or "
                f"fit a positional servo.")

        return Burst(
            offset_us=self.params.pulse_offset_us * direction,
            duration_s=duration,
            nominal_deg=delta_deg,
            min_deg=low,
            max_deg=high,
        )

    def apply(self, burst: Burst) -> None:
        """Record that ``burst`` was executed."""
        self.lo += burst.min_deg
        self.hi += burst.max_deg
        self.bursts += 1

    def move(self, delta_deg: float) -> Burst:
        """Plan and record in one step."""
        burst = self.plan(delta_deg)
        self.apply(burst)
        return burst

    def plan_to_reference(self, direction: int = -1) -> Burst:
        """Drive to the physical reference and collapse the interval.

        The move is deliberately longer than the estimate needs: it goes to the
        pessimistic edge plus ``reference_overdrive_deg``, so the mechanism
        reaches its physical stop no matter where in the interval the horn
        actually was. The stop, not the clock, then defines the position --
        which is the only way this scheme survives more than a handful of
        cycles.

        The travel budget is deliberately **not** checked here. This move ends
        at a known physical position by construction, so the accumulated
        estimate it would be checked against is exactly the thing being
        discarded. Refusing it would strand the machine at the moment it is
        trying to recover.
        """
        params = self.params
        if params.reference_overdrive_deg <= 0:
            raise ServoTravelExhausted(
                "no physical reference is configured "
                "(reference_overdrive_deg is 0), so the estimate can never be "
                "re-zeroed and this servo stops working after a few cycles. "
                "Set an overdrive if the pen mount can absorb it, or fit a "
                "positional servo.")

        # Cover the whole interval: if the horn sat at the far edge, a move
        # sized for the midpoint would stop short of the reference.
        #
        # The direction is given, not inferred. The reference is a physical
        # stop that lies one particular way -- the board, for a pen -- and
        # deriving it from the sign of the estimate picks the wrong way
        # whenever the estimate happens to sit at zero, which is exactly where
        # it starts.
        edge = self.hi if direction < 0 else self.lo
        travel = abs(edge) + params.reference_overdrive_deg
        speed = params.speed(direction)
        duration = max(travel / speed, MIN_BURST_S)
        return Burst(offset_us=params.pulse_offset_us * direction,
                     duration_s=duration,
                     nominal_deg=travel * direction,
                     min_deg=0.0, max_deg=0.0)

    def reference(self, direction: int = -1) -> Burst:
        """Plan the referencing move and treat the horn as re-zeroed."""
        burst = self.plan_to_reference(direction)
        self.reset()
        return burst

    def summary(self) -> dict:
        low, high = self.headroom_deg
        return {
            "estimate_deg": round(self.estimate, 2),
            "interval_deg": [round(self.lo, 2), round(self.hi, 2)],
            "uncertainty_deg": round(self.uncertainty_deg, 2),
            "headroom_deg": [round(low, 2), round(high, 2)],
            "bursts_since_reset": self.bursts,
            "measured": False,
        }
