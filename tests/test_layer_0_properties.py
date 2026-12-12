"""Properties of Layer 0 triage and accounting over synthetic workloads."""

import math

from hypothesis import given, strategies as st

from cimf.layer_0 import (
    BayesianTriageClassifier,
    EntropyGovernanceEngine,
    Pipeline,
    UP_MIGRATION_QUERY_THRESHOLD,
    WorkloadProfile,
)


profiles = st.builds(
    WorkloadProfile,
    workload_id=st.just("sample"),
    novelty=st.floats(0, 1),
    compressibility=st.floats(0, 1),
    query_frequency=st.floats(0, 100),
    size_bytes=st.integers(0, 1_000_000),
    timestamp=st.just(0.0),
)


@given(st.lists(profiles, min_size=1, max_size=8))
def test_posterior_stays_normalized_as_priors_change(workloads):
    classifier = BayesianTriageClassifier()
    for profile in workloads:
        result = classifier.classify(profile)
        probabilities = result.posterior
        assert set(probabilities) == set(Pipeline)
        assert all(0 <= p <= 1 for p in probabilities.values())
        assert math.isclose(sum(probabilities.values()), 1.0)
        assert probabilities[result.assigned_pipeline] == max(probabilities.values())


@given(profiles, st.integers(1, 2 * UP_MIGRATION_QUERY_THRESHOLD))
def test_queries_never_reduce_burden_even_across_migration(profile, queries):
    engine = EntropyGovernanceEngine()
    engine.ingest(profile)
    previous = engine.lifetime_burden()
    assert math.isfinite(previous) and previous >= 0

    retrieved = 0.0
    for count in range(1, queries + 1):
        entry = engine.query_asset(profile.workload_id)
        total = engine.lifetime_burden()
        assert entry.query_count == count
        assert entry.migrated == (count >= UP_MIGRATION_QUERY_THRESHOLD)
        assert math.isfinite(entry.s_retrieve) and entry.s_retrieve > retrieved
        assert math.isfinite(total) and total > previous
        # Migration adds a one-off charge beyond the retrieval itself.
        charge = entry.s_retrieve - retrieved
        if count == UP_MIGRATION_QUERY_THRESHOLD:
            assert total - previous > charge
        else:
            assert math.isclose(total - previous, charge)
        previous, retrieved = total, entry.s_retrieve
