"""The single door: check, record, then answer."""


def authorize(policy, ledger, request):
    decision = policy.check(request)
    ledger.record(request, decision)  # if this raises, the caller gets no approval
    return decision