from django.db import transaction

from pos.models import PosState

MIN_COUNTER = 100000
MAX_COUNTER = 999999


def _wrap_increment(value: int) -> int:
    candidate = value + 1
    if candidate > MAX_COUNTER:
        return MIN_COUNTER
    return candidate


def next_stan_rrn() -> tuple[int, int]:
    """
    Atomically allocate the next STAN and RRN (wrapping at 999999 -> 100000).
    """
    with transaction.atomic():
        state, _ = (
            PosState.objects.select_for_update()
            .get_or_create(pk=1, defaults={"stan": MIN_COUNTER, "rrn": MIN_COUNTER})
        )
        state.stan = _wrap_increment(state.stan)
        state.rrn = _wrap_increment(state.rrn)
        state.save(update_fields=["stan", "rrn", "updated_at"])
        return state.stan, state.rrn

