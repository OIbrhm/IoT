# ADR-008: Haptic vocabulary and feedback timing

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
Two motors (one per upper-arm band) must communicate several fault types without distracting the user. Motor-learning research (the **guidance hypothesis**) finds that frequent *concurrent* feedback improves immediate performance but harms retention by creating dependence; *terminal* (post-movement) feedback better supports learning.

## Decision
| Fault | Pattern | Timing |
|---|---|---|
| #1 Elbow drift | 1 short pulse | **Concurrent** (mid-rep: immediate form break) |
| #3 Partial ROM | 2 short pulses | Terminal (end of rep) |
| #2 Swing / #4 Fast eccentric | 1 long pulse | Terminal |
| #5 Inter-arm asymmetry | Alternating left/right | Terminal |
| #6 Activation / fatigue | 1 long pulse | Between sets |

The arm at fault buzzes. Motors sit on the upper-arm bands.

## Consequences
- Patterns must be distinguishable; check this informally in the first closed-loop session.
- **Report:** present the vocabulary, its rationale, and the guidance hypothesis with citations.

## Alternatives considered
- All-concurrent feedback: maximal immediacy, worse learning, more distraction.
- DRV2605L effect library: richer patterns, more hardware/driver work.
